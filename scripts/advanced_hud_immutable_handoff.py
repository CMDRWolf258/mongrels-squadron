"""Draft two-stage Advanced HUD handoff. Default CLI is read-only validation.

No rebuild, executable launch, file submission, security disposition or public
release approval. The official incident hold and exact-byte gate remain
mandatory; this draft must not be deployed before review.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

import advanced_hud_security_gate as gate
import advanced_hud_public_release as release
import advanced_install as install

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'cb8f91a5517959d04647269b02ce5280ec2db0fb'
SEQUENCE = 331
CHECKPOINT_SIZE = 332398267
CHECKPOINT_SHA = '318626a588e5631d80e9589b214289e8a0f57149cae522217ba838c5443bdee0'
PLAN = ROOT / 'docs/advanced-hud-immutable-stage.json'
# Separate publication policy and evidence may land after the original source.
# No application, updater, packaging, workflow-build or unrelated change is
# accepted by this one-time lane. Security-gate changes require their own review.
POST_BUILD_PATHS = frozenset({
    'scripts/advanced_hud_immutable_handoff.py',
    'scripts/test-advanced-hud-immutable-handoff.py',
    'scripts/advanced_hud_public_release.py',
    'scripts/advanced_hud_security_gate.py',
    'scripts/test-advanced-hud-security-gate.py',
    'scripts/advanced_hud_release_hold.py',
    'scripts/test-advanced-hud-release-hold.py',
    '.github/workflows/advanced-hud-publish-retained.yml',
    'docs/advanced-hud-immutable-stage.json',
    'docs/advanced-hud-release-approval.json',
    'docs/advanced-hud-final-security-approval.json',
    'docs/advanced-hud-final-security-evidence.json',
    'docs/advanced-hud-release-review-2026-12-31-official-replacement.md',
    'docs/advanced-hud-final-security-qualification.md',
    'docs/advanced-hud-installer-security-hold-2026-12-31.md',
    'scripts/Test-AdvancedHUDSecurityLab.ps1',
})


def require(ok, message):
    if not ok:
        raise ValueError('Immutable HUD handoff: ' + message)


def validate_plan(plan):
    gate.exact_keys(plan, {'schema','commit','sequence','windowsTrust','measurement',
                           'checkpointSHA256','status'}, 'invalid handoff plan')
    require(type(plan['schema']) is int and plan['schema'] == 1 and
            plan['commit'] == SOURCE and type(plan['sequence']) is int and
            plan['sequence'] == SEQUENCE and plan['windowsTrust'] == 'unsigned-and-reviewed' and
            plan['checkpointSHA256'] == CHECKPOINT_SHA,
            'wrong retained source, sequence, trust mode, or checkpoint')
    m = plan['measurement']
    gate.exact_keys(m, {'assets','payloadFileCount','payloadInventorySHA256','executables'},
                    'incomplete sealed measurement')
    gate.exact_keys(m['assets'], gate.ASSET_NAMES, 'invalid four-asset inventory')
    return m


def restore_checkpoint(checkpoint, destination, plan):
    """Restore just the four sealed assets; never expand executable payloads here."""
    m = validate_plan(plan)
    checkpoint, destination = Path(checkpoint), Path(destination)
    require(gate.file_measure(checkpoint) == {'size': CHECKPOINT_SIZE,
                                            'digest': 'sha256:' + CHECKPOINT_SHA},
            'checkpoint checksum or size differs')
    destination.mkdir(parents=True, exist_ok=False)
    try:
        with zipfile.ZipFile(checkpoint) as z:
            names = [i.filename for i in z.infolist()]
            require(len(names) == len(set(n.casefold() for n in names)), 'duplicate checkpoint entry')
            targets = {'release-stage/' + n for n in gate.ASSET_NAMES}
            require({n for n in names if n.startswith('release-stage/')} == targets,
                    'missing or extra checkpoint stage entry')
            for n in sorted(gate.ASSET_NAMES):
                info = z.getinfo('release-stage/' + n)
                gate.safe_member(info)
                require(info.file_size == m['assets'][n]['size'], 'checkpoint member size differs')
                with z.open(info) as src, (destination/n).open('xb') as dst:
                    require(gate.stream_hash(src, info.file_size, dst) == m['assets'][n],
                            'checkpoint member checksum differs')
        return destination
    except BaseException:
        shutil.rmtree(destination)
        raise


def validate_receipt(receipt, measured, review):
    gate.exact_keys(receipt, {'schema','commit','sequence','scopeSHA256','reviewSHA256','offer','assets'},
                    'invalid stage receipt')
    require(type(receipt['schema']) is int and receipt['schema'] == 1 and
            receipt['commit'] == SOURCE and type(receipt['sequence']) is int and
            receipt['sequence'] == SEQUENCE, 'receipt source or sequence differs')
    review = release.check_review(review, receipt['scopeSHA256'])
    require(review['reviewedRevision'] == SOURCE and review['windowsTrust'] == 'unsigned-and-reviewed' and
            release.digest(review) == receipt['reviewSHA256'], 'exact technical review differs')
    require(receipt['assets'] == {k:v for k,v in measured['assets'].items() if k != gate.RECEIPT},
            'receipt inventory differs')
    offer = receipt['offer']
    gate.exact_keys(offer, {'commit','sequence','size','sha256'}, 'invalid full-package-only offer')
    install.validate_offer(offer)
    wanted = measured['assets'][gate.PACKAGE]
    require(offer == {'commit': SOURCE, 'sequence': SEQUENCE,
                      'size': wanted['size'], 'sha256': wanted['digest'][7:]}, 'offer differs')
    return offer


def verify_stage(folder, plan, review):
    expected = validate_plan(plan)
    folder = Path(folder)
    require(not getattr(folder.lstat(), 'st_file_attributes', 0) & 0x400, 'unsafe stage reparse point')
    measured = gate.measure_stage(folder)
    require(measured == expected, 'sealed bytes or expanded payload inventory differs')
    _, receipt = gate.read_record(folder/gate.RECEIPT)
    offer = validate_receipt(receipt, measured, review)
    # Re-run the original format/manifest/proof validation in a temporary
    # folder. This is byte extraction only, never import/execute packaged code.
    with tempfile.TemporaryDirectory(prefix='hud-retained-format-') as temp:
        temp = Path(temp)
        manifest = install.extract_verified(folder/gate.PACKAGE, temp, offer)
        require(manifest['qualificationOnly'] is False, 'internal-only archive cannot be released')
        require((temp/'hud-notices/distribution-review.json').read_bytes() == release.json_bytes(review),
                'embedded exact technical review differs')
    with zipfile.ZipFile(folder/gate.NOTICES) as notices:
        require(notices.read('hud-and-setup/distribution-review.json') == release.json_bytes(review),
                'standalone notices technical review differs')
    return receipt, measured


def ensure_sequence_available(pages):
    """Reject stale/duplicate sequence including held, draft and ambiguous advanced releases."""
    require(isinstance(pages, list) and pages and all(isinstance(p, list) for p in pages),
            'release history is unavailable or malformed')
    from advanced_hud_release_hold import TAG as HELD_TAG, held_patch
    seen = set()
    held_verified = False
    for page in pages:
        for item in page:
            require(isinstance(item, dict) and isinstance(item.get('tag_name'), str), 'malformed release row')
            tag = item['tag_name']
            if not re.fullmatch(re.escape(release.TAG_PREFIX) + r'[0-9a-f]{12}', tag):
                continue
            require(tag not in seen, 'duplicate advanced tag in release history')
            seen.add(tag)
            require(tag != release.TAG_PREFIX + SOURCE[:12], 'candidate tag already occupied; review retry manually')
            notes = item.get('body')
            require(isinstance(notes, str), 'advanced release has missing notes')
            nums = re.findall(r'(?m)^Advanced HUD build sequence: ([1-9][0-9]{0,9})[ \t\r]*$', notes)
            commits = re.findall(r'(?m)^Advanced HUD commit: ([a-f0-9]{40})[ \t\r]*$', notes)
            require(len(nums) == len(commits) == 1 and commits[0].startswith(tag[-12:]),
                    'ambiguous advanced release identity')
            require(int(nums[0]) < SEQUENCE, 'candidate sequence no longer exceeds release history')
            if tag == HELD_TAG:
                require(held_patch(item) is None, 'original incident release no longer held')
                held_verified = True
    require(held_verified, 'original held release was not verified in the complete index')


def require_official_publish_context():
    from advanced_hud_release_hold import require_publication_permitted
    require_publication_permitted()  # unchanged, unconditional hold today
    require(os.environ.get('GITHUB_ACTIONS') == 'true' and
            os.environ.get('GITHUB_EVENT_NAME') == 'workflow_dispatch', 'manual official workflow required')
    head = release.auth_environment()
    require(subprocess.run(['git','merge-base','--is-ancestor',SOURCE,head], cwd=ROOT).returncode == 0,
            'retained source is not official main ancestry')
    changed = subprocess.check_output(['git','diff','--name-only','--no-renames','-z',SOURCE,head], cwd=ROOT,
                                      text=True).strip('\0').split('\0')
    require(set(filter(None,changed)) <= POST_BUILD_PATHS, 'unreviewed post-build source change')
    return head


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',type=Path, help='Existing four-asset folder, or fresh restore destination')
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--technical-review',type=Path,required=True)
    p.add_argument('--checkpoint',type=Path,help='Optionally restore the exact private checkpoint before checking')
    a = p.parse_args()
    _, plan = gate.read_record(a.plan)
    _, review = gate.read_record(a.technical_review)
    if a.checkpoint is not None:
        restore_checkpoint(a.checkpoint, a.stage, plan)
    receipt, measured = verify_stage(a.stage, plan, review)
    print(json.dumps({'commit':receipt['commit'], 'sequence':receipt['sequence'],
                      'measurement':measured, 'integrityVerified':True,
                      'securityQualified':False, 'publicationAuthorized':False},indent=2))


if __name__ == '__main__':
    main()
