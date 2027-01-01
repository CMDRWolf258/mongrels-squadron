"""Routine post-331 release controls. Never authorizes the held build or reuses its evidence."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

import advanced_hud_release_hold as hold

ROOT = Path(__file__).resolve().parents[1]
REPO_ID = '1366764438'
WORKFLOW = hold.REPO + '/.github/workflows/build-overlay-candidate.yml@refs/heads/main'
FLOOR = 331
FLOOR_COMMIT = "cb8f91a5517959d04647269b02ce5280ec2db0fb"
PREFIX = 'mongrel-hud-advanced-'
MODULES = ('advanced_setup', 'advanced_delta', 'advanced_install', 'advanced_runtime_terms',
           'advanced_update', 'sidecar_install', 'studio_layout')


def sequence(env=os.environ):
    # Build 331 was reserved outside the ordinary workflow. Offset the ordinary
    # run number by one so the next normal run cannot reuse that sequence.
    raw = env.get('GITHUB_RUN_NUMBER', '')
    if not re.fullmatch(r'[1-9][0-9]{0,9}', raw):
        raise ValueError('Missing valid workflow run number')
    result = int(raw) + 1
    if not FLOOR < result <= 9999999999:
        raise ValueError('Routine release sequence must be newer than Build 331')
    return result


def authorize_environment(revision, env=os.environ):
    if (env.get('GITHUB_ACTIONS') != 'true' or env.get('GITHUB_REPOSITORY') != hold.REPO
            or env.get('GITHUB_REPOSITORY_ID') != REPO_ID or env.get('GITHUB_WORKFLOW_REF') != WORKFLOW
            or env.get('GITHUB_REF') != 'refs/heads/main'
            or env.get('GITHUB_EVENT_NAME') not in ('push', 'workflow_dispatch')
            or not re.fullmatch(r'[a-f0-9]{40}', revision) or revision != env.get('GITHUB_SHA')
            or revision == hold.COMMIT):
        raise ValueError('Only the official main-branch routine release workflow may publish')
    return sequence(env)


def check_history(pages, revision, number):
    """Refuse stale, reused or ambiguous sequences; verify the original hold."""
    if not isinstance(pages, list) or not pages or any(not isinstance(p, list) for p in pages):
        raise ValueError('Invalid GitHub release index')
    rows = [r for p in pages for r in p]
    if any(not isinstance(r, dict) for r in rows):
        raise ValueError('Invalid release row')
    held = [r for r in rows if r.get('tag_name') == hold.TAG]
    if len(held) != 1 or hold.held_patch(held[0]) is not None:
        raise ValueError('Build 330 hold missing or changed; investigate before release')
    tag = PREFIX + revision[:12]
    seen = set()
    for row in rows:
        name = row.get('tag_name')
        if not isinstance(name, str) or not re.fullmatch(PREFIX + r'[a-f0-9]{12}', name):
            continue
        body = row.get('body')
        if not isinstance(body, str):
            raise ValueError('Advanced release metadata unavailable')
        nums = re.findall(r'(?m)^Advanced HUD build sequence: ([1-9][0-9]{0,9})[ \t\r]*$', body)
        revs = re.findall(r'(?m)^Advanced HUD commit: ([a-f0-9]{40})[ \t\r]*$', body)
        if len(nums) != 1 or len(revs) != 1 or not revs[0].startswith(name[-12:]):
            raise ValueError('Ambiguous advanced release identity')
        seq = int(nums[0])
        if seq in seen:
            raise ValueError('Duplicate advanced release sequence')
        seen.add(seq)
        if seq == FLOOR and (revs[0] != FLOOR_COMMIT or row.get("draft") is not False
                or row.get("prerelease") is not True
                or len(re.findall(r"(?m)^Advanced HUD distribution: approved[ \t\r]*$",body)) != 1):
            raise ValueError("Exact public Build 331 boundary is not approved")
        if name == tag:
            if revs[0] != revision or seq != number:
                raise ValueError('Routine tag already occupied by a different build')
        elif seq >= number:
            raise ValueError('A newer or equal advanced release already exists')
    if FLOOR not in seen:
        raise ValueError('Published Build 331 boundary is missing; investigate release index')


def check_remote_history(revision, number, gh):
    pages = json.loads(gh('api', '--paginate', '--slurp', f'repos/{hold.REPO}/releases?per_page=100').stdout)
    check_history(pages, revision, number)


def check_tag(revision, gh, *, must_exist=False):
    tag = PREFIX + revision[:12]
    refs = json.loads(gh("api",f"repos/{hold.REPO}/git/matching-refs/tags/{tag}").stdout)
    if not isinstance(refs,list) or any(not isinstance(row,dict) for row in refs):
        raise ValueError("Invalid release tag response")
    exact = [row for row in refs if row.get("ref") == "refs/tags/"+tag]
    if exact:
        if len(exact)!=1 or exact[0].get("object",{}).get("type")!="commit" or exact[0]["object"].get("sha")!=revision:
            raise ValueError("Advanced release tag does not name exact reviewed source")
    elif must_exist:
        raise ValueError("Published release tag missing")


def setup_provenance(setup, revision):
    """Compare fresh frozen source and native bootloader, never execute the archive."""
    import marshal
    import PyInstaller
    from PyInstaller.archive.readers import CArchiveReader
    helper = runpy.run_path(str(ROOT/'scripts/build-advanced-hud-setup-check.py'))
    sections = runpy.run_path(str(ROOT/'scripts/audit-advanced-hud-setup-provenance.py'))['pe_sections']
    raw = Path(setup).read_bytes()
    if not 0 < len(raw) <= 128 * 1024**2:
        raise ValueError('Unexpected setup size')
    boot = Path(PyInstaller.__file__).parent/'bootloader/Windows-64bit-intel/runw.exe'
    if sections(raw)['.text'] != sections(boot.read_bytes())['.text']:
        raise ValueError('Setup bootloader code differs from installed PyInstaller wheel')
    reader = CArchiveReader(str(setup))
    if not 0 < len(reader.toc) <= 2000 or sum(row[2] for row in reader.toc.values()) > 128 * 1024**2:
        raise ValueError('Unexpected setup archive inventory')
    if any(not 0 <= row[2] <= 32 * 1024**2 for row in reader.toc.values()):
        raise ValueError('Unexpected setup archive member size')
    if reader.toc['advanced_setup'][-1] != 's' or reader.toc['PYZ.pyz'][-1] != 'z':
        raise ValueError('Missing expected setup code archive')
    pyz = reader.open_embedded_archive('PYZ.pyz')
    for name in MODULES:
        source = ROOT/'experiments/overlay-renderer'/(name+'.py')
        expected = compile(source.read_bytes(), str(source), 'exec', dont_inherit=True, optimize=0)
        actual = marshal.loads(reader.extract(name)) if name == 'advanced_setup' else pyz.extract(name)
        if not helper['match_code'](expected, actual):
            raise ValueError('Frozen setup source differs: '+name)
    return {'schema': 1, 'commit': revision, 'runId': os.environ['GITHUB_RUN_ID'],
            'setupSHA256': hashlib.sha256(raw).hexdigest(),
            'bootloaderTextMatchesInstalledWheel': True, 'firstPartyCodeMatches': list(MODULES),
            'protectedDefenderScan': 'not-performed'}


def validate_provenance(record, revision, setup_digest, env=os.environ):
    run_id = env.get('GITHUB_RUN_ID','')
    if not re.fullmatch(r'[1-9][0-9]*',run_id):
        raise ValueError('Missing routine workflow run identity')
    expected = {'schema': 1, 'commit': revision, 'runId': run_id, 'setupSHA256': setup_digest,
                'bootloaderTextMatchesInstalledWheel': True, 'firstPartyCodeMatches': list(MODULES),
                'protectedDefenderScan': 'not-performed'}
    if record != expected:
        raise ValueError('Missing fresh routine setup provenance for exact setup bytes')
    if 'sha256:'+setup_digest in {d for _, d in hold.EXPECTED.values()}:
        raise ValueError('Held asset bytes may not be republished')


def reject_held_assets(wanted):
    held = {d for _, d in hold.EXPECTED.values()}
    if any(r.get('digest') in held for r in wanted.values()):
        raise ValueError('Held Build 330 asset bytes may not be republished')


def verify_uploaded_bytes(rows, wanted, *, sha):
    """Independently download draft assets before making the release public."""
    with tempfile.TemporaryDirectory(prefix='hud-public-verify-') as temp:
        for row in rows:
            name = row['name']
            asset_id = row.get('id')
            if name not in wanted or type(asset_id) is not int or asset_id <= 0:
                raise ValueError('Invalid uploaded asset identity')
            path = Path(temp)/name
            with path.open('xb') as out:
                subprocess.run(['gh', 'api', f'repos/{hold.REPO}/releases/assets/{asset_id}',
                                '-H', 'Accept: application/octet-stream'], stdout=out,
                               stderr=subprocess.PIPE, check=True, timeout=300)
            if {'size': path.stat().st_size, 'digest': 'sha256:'+sha(path)} != wanted[name]:
                raise ValueError('Downloaded draft asset checksum mismatch: '+name)
