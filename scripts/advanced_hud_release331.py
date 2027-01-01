"""Owner-reviewed, one-build official return-to-service release lane.

The legacy public publisher/hold remains unconditionally blocked. This separate
lane is only for the exact retained Build 331 source, sequence and assets. It
may create an empty, nonpublic GitHub draft after the genuine approval has
passed, then verify uploaded draft assets byte for byte before publication.
No build, executable launch, antivirus bypass, late delta, or 330 alteration.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import advanced_hud_immutable_handoff as handoff
import advanced_hud_security_gate as gate
import advanced_hud_public_release as release

ROOT=Path(__file__).resolve().parents[1]
REPO=release.REPO
PLAN=ROOT/'docs/advanced-hud-immutable-stage.json'
TECHNICAL=ROOT/'docs/advanced-hud-build331-technical-review.json'
REOPEN=ROOT/'docs/advanced-hud-build331-reopen.json'
REQUEST=ROOT/'docs/advanced-hud-build331-publish-request.json'
SOURCE=gate.BUILD331_SOURCE
SEQUENCE=gate.BUILD331_SEQUENCE
TAG=release.TAG_PREFIX+SOURCE[:12]
DRAFT_NAME='Mongrel HUD Advanced build 331 — PRIVATE STAGING'
DRAFT_BODY=('Advanced HUD build sequence: 331\nAdvanced HUD commit: '+SOURCE+'\n'
            'Advanced HUD distribution: draft-staging-only\n\n'
            'Private draft. Do not install or distribute. Final publication requires exact-byte checks.')
ALLOWED_CHANGES=handoff.POST_BUILD_PATHS | {
 'scripts/advanced_hud_release331.py','scripts/test-advanced-hud-release331.py',
 'docs/advanced-hud-build331-reopen.json','docs/advanced-hud-build331-technical-review.json',
 'docs/advanced-hud-build331-publish-request.json',
 '.github/workflows/advanced-hud-final-security-qualification.yml',
}


def require(ok,msg):
    if not ok:raise ValueError('Build 331 release: '+msg)


def reviewed_context():
    # Do NOT call or alter the generic legacy release hold. Validate one exact,
    # independently authorized reopening while the generic lane remains blocked.
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME') in ('workflow_dispatch','push')
            and os.environ.get('GITHUB_REPOSITORY_ID')=='1366764438', 'official release workflow required')
    head=release.auth_environment()
    require(subprocess.run(['git','merge-base','--is-ancestor',SOURCE,head],cwd=ROOT).returncode==0,'source not in main history')
    paths=subprocess.check_output(['git','diff','--name-only','--no-renames','-z',SOURCE,head],cwd=ROOT,text=True).strip('\0').split('\0')
    require(set(filter(None,paths))<=ALLOWED_CHANGES,'unreviewed post-build source change')
    _,plan=gate.read_record(PLAN)
    measured=handoff.validate_plan(plan)
    require(measured==gate.BUILD331_MEASUREMENT,'wrong sealed measurement')
    _,technical=gate.read_record(TECHNICAL)
    release.check_review(technical,technical['scopeSHA256'])
    require(technical['reviewedRevision']==SOURCE and technical['windowsTrust']=='unsigned-and-reviewed','wrong technical review')
    evidence_raw,_=gate.read_record(gate.EVIDENCE)
    review_raw,review=gate.read_record(gate.APPROVAL)
    _,reopen=gate.read_record(REOPEN)
    expected={'schema':1,'commit':SOURCE,'sequence':SEQUENCE,'assets':measured['assets'],
              'securityReviewSHA256':gate.digest(review_raw),'evidenceSHA256':gate.digest(evidence_raw),
              'ownerApprovedExactReplacement':True,'heldBuild330RemainsHeld':True,'ordinaryPublicationAllowed':False}
    require(reopen==expected,'no separately reviewed exact-replacement reopening decision')
    evidence_sha=gate.verify_qualification(measured,SOURCE,SEQUENCE,review,evidence_raw,windows_trust=technical['windowsTrust'])
    return plan,technical,evidence_sha


def api(*args):
    return json.loads(release.gh('api',*args).stdout)


def release_history(*, existing_draft=None):
    pages=api('--paginate','--slurp',f'repos/{REPO}/releases?per_page=100')
    require(isinstance(pages,list) and pages and all(isinstance(p,list) for p in pages),'invalid release history')
    candidate=[row for page in pages for row in page if isinstance(row,dict) and row.get('tag_name')==TAG]
    if existing_draft is None:
        require(not candidate,'tag already occupied')
    else:
        require(len(candidate)==1 and candidate[0].get('id')==existing_draft,'candidate release is ambiguous or missing')
    # Existing checker requires exact held 330 identity, asset hashes, marker and
    # absence of any other higher/equal sequence. Ignore only separately verified
    # candidate draft identity when preparing the final publication.
    handoff.ensure_sequence_available([[row for row in p if not isinstance(row,dict) or row.get('tag_name')!=TAG] for p in pages])
    return candidate[0] if candidate else None


def check_tag(*, must_exist):
    rows=api(f'repos/{REPO}/git/matching-refs/tags/{TAG}')
    require(isinstance(rows,list),'invalid tag ref response')
    exact=[x for x in rows if isinstance(x,dict) and x.get('ref')=='refs/tags/'+TAG]
    if exact:
        require(len(exact)==1 and exact[0].get('object',{}).get('type')=='commit'
                and exact[0]['object'].get('sha')==SOURCE,'existing tag is not exact source commit')
    elif must_exist:
        raise ValueError('Published exact source tag missing')


def validate_draft(row, wanted, *, allow_empty=False, owner_saved=False):
    # Browser Save draft may normalize CRLF and reset draft-only target/type.
    # Only the explicitly identified, unchanged private draft can qualify;
    # restore exact source metadata prior to publication AFTER byte checks.
    require(isinstance(row,dict) and type(row.get('id')) is int and row['id']>0
            and row.get('draft') is True and row.get('tag_name')==TAG,
            'not the exact private staging draft')
    body=row.get('body')
    require(row.get('name')==DRAFT_NAME and isinstance(body,str)
            and body.replace('\r\n','\n').strip()==DRAFT_BODY.strip(),
            'staging title or notice changed')
    if owner_saved and not allow_empty:
        require(type(row.get('prerelease')) is bool
                and row.get('target_commitish') in (SOURCE,'main'),
                'unexpected saved draft target or release type')
    else:
        require(row.get('prerelease') is True and row.get('target_commitish')==SOURCE,
                'staging target or release type not exact')
    assets=row.get('assets')
    require(isinstance(assets,list),'draft assets unavailable')
    seen=release.verified_subset(assets,wanted)
    if allow_empty:
        require(not seen,'new draft unexpectedly has assets')
    else:
        require(seen==set(wanted),'draft does not contain exactly the four reviewed assets')
        require(all(type(a.get('id')) is int and a['id']>0 for a in assets)
                and len({a['id'] for a in assets})==len(assets),'asset identifiers invalid or duplicate')
    return {a['name']:a['id'] for a in assets}


def prepare():
    """Reconcile the draft already created by the first approved workflow.

    The first create command returned success but immediate list observation
    did not return the new draft. Never create a second draft on recovery.
    """
    require(not REQUEST.exists(),'publication request already recorded; refuse another draft')
    plan,_,_=reviewed_context()
    pages=api('--paginate','--slurp',f'repos/{REPO}/releases?per_page=100')
    require(isinstance(pages,list) and pages and all(isinstance(p,list) for p in pages),'invalid release history')
    rows=[x for page in pages for x in page if isinstance(x,dict)
          and (x.get('tag_name')==TAG or x.get('name')==DRAFT_NAME)]
    require(len(rows)<=1,'multiple matching release rows; stop')
    if not rows:
        # A newly created draft may be omitted from a release index. Query the
        # exact expected tag; never create another draft after a successful POST.
        try:
            rows=[api(f'repos/{REPO}/releases/tags/{TAG}')]
        except subprocess.CalledProcessError:
            raise ValueError('Existing draft did not appear in the index or exact-tag lookup. No new draft created. Owner may inspect the official Releases page.') from None
    row=rows[0]
    handoff.ensure_sequence_available([[x for x in page if not isinstance(x,dict) or x.get('id')!=row.get('id')] for page in pages])
    check_tag(must_exist=False)
    validate_draft(row,plan['measurement']['assets'],allow_empty=True)
    verified=api(f'repos/{REPO}/releases/{row["id"]}')
    validate_draft(verified,plan['measurement']['assets'],allow_empty=True)
    print('Private staging draft verified; no assets or public approval marker. Draft ID:',row['id'])
    print('Draft URL:',row.get('html_url',''))
    print('Draft edit URL:',f'https://github.com/{REPO}/releases/edit/{row.get("tag_name","")}')

def download_asset(asset_id,path,wanted):
    # The GitHub CLI handles the authenticated private asset response/redirect;
    # do not print signed URLs or interpret binary content as text.
    with path.open('xb') as out:
        subprocess.run(['gh','api',f'repos/{REPO}/releases/assets/{asset_id}','-H','Accept: application/octet-stream'],
                       stdout=out,stderr=subprocess.PIPE,check=True,timeout=300)
    require(gate.file_measure(path)==wanted,'downloaded draft asset differs from exact seal')


def release_notes(review,evidence_sha):
    return (f'Advanced HUD build sequence: {SEQUENCE}\nAdvanced HUD commit: {SOURCE}\n'
            'Advanced HUD distribution: approved\n\n'
            'Download the Windows setup executable. Third-party notices are available as a separate asset. '
            'The first installation requires acceptance of the Microsoft runtime terms included in setup; '
            'open-source software retains its own licenses.\n'
            'Windows publisher review: unsigned-and-reviewed\n'
            'This release is unsigned and does not have a verified Windows publisher. Do not bypass security warnings.\n'
            f'Exact-byte security evidence SHA-256: {evidence_sha}\n\nSource offers:\n'+'\n'.join(review['sourceOffers']))


def publish(draft_id):
    require(type(draft_id) is int and draft_id>0,'specific approved draft ID required')
    plan,technical,evidence_sha=reviewed_context()
    if os.environ.get('GITHUB_EVENT_NAME')=='push':
        _,request=gate.read_record(REQUEST)
        require(request=={'schema':1,'commit':SOURCE,'sequence':SEQUENCE,'draftId':draft_id,
                          'evidenceSHA256':evidence_sha},'exact draft publication request missing or mismatched')
    wanted=plan['measurement']['assets']
    row=release_history(existing_draft=draft_id)
    ids=validate_draft(row,wanted,owner_saved=True)
    print("Draft metadata: target exact:",row.get("target_commitish")==SOURCE,"prerelease:",row.get("prerelease"),"CRLF:", "\r\n" in row.get("body",""))
    check_tag(must_exist=False)
    uri=f'repos/{REPO}/releases/{draft_id}'
    # No candidate is executed. Read/download all files once, verify complete
    # original format and all hashes, then require actual exact-byte evidence.
    with tempfile.TemporaryDirectory(prefix='hud-release331-') as d:
        stage=Path(d)
        for name,asset_id in sorted(ids.items()):download_asset(asset_id,stage/name,wanted[name])
        receipt,measured=handoff.verify_stage(stage,plan,technical)
        require(gate.require_final_asset_security(stage,wanted,SOURCE,SEQUENCE,windows_trust=technical['windowsTrust'])==evidence_sha,
                'actual exact byte approval differs')
        require(measured==gate.BUILD331_MEASUREMENT and receipt['sequence']==SEQUENCE,'actual stage differs')
        # Re-read the remote metadata immediately before the atomic final update.
        row=release_history(existing_draft=draft_id)
        require(validate_draft(row,wanted,owner_saved=True)==ids and validate_draft(api(uri),wanted,owner_saved=True)==ids,'draft changed during inspection')
        check_tag(must_exist=False)
        # Normalize the draft-form fields only after every exact-byte and
        # technical/security check passed. Keep the draft private, then
        # independently confirm the exact original source and asset IDs.
        staging={'name':DRAFT_NAME,'body':DRAFT_BODY,'draft':True,'prerelease':True,
                 'target_commitish':SOURCE,'tag_name':TAG,'make_latest':'false'}
        result=subprocess.run(['gh','api','--method','PATCH',uri,'--input','-'],input=json.dumps(staging),text=True,
                              capture_output=True,check=True,timeout=60)
        require(validate_draft(json.loads(result.stdout),wanted)==ids and validate_draft(api(uri),wanted)==ids,
                'could not restore exact approved private draft metadata')
        check_tag(must_exist=False)
        body=release_notes(technical,evidence_sha)
        patch={'name':f'Mongrel HUD Advanced · build {SEQUENCE}','body':body,'draft':False,'prerelease':True,'make_latest':'false',
               'target_commitish':SOURCE,'tag_name':TAG}
        result=subprocess.run(['gh','api','--method','PATCH',uri,'--input','-'],input=json.dumps(patch),text=True,
                              capture_output=True,check=True,timeout=60)
        published=json.loads(result.stdout)
        confirmed=api(uri)
        for a in (published,confirmed):
            require(a.get('id')==draft_id and a.get('draft') is False and a.get('prerelease') is True
                    and a.get('tag_name')==TAG and a.get('body','').strip()==body.strip()
                    and release.verified_subset(a.get('assets',[]),wanted)==set(wanted), 'publication not verified; investigate')
        check_tag(must_exist=True)
    print('Verified exact Build 331 publication:',f'https://github.com/{REPO}/releases/tag/{TAG}')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['prepare','publish','push']);p.add_argument('--draft-id',type=int);a=p.parse_args()
    if a.mode=='prepare':
        require(a.draft_id is None,'prepare cannot target an existing draft');prepare()
    elif a.mode=='publish':publish(a.draft_id)
    else:
        require(a.draft_id is None and os.environ.get('GITHUB_EVENT_NAME')=='push','invalid push entry point')
        if REQUEST.exists():
            _,request=gate.read_record(REQUEST)
            publish(request.get('draftId'))
        else:prepare()
