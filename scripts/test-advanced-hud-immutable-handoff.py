"""Private draft tests: no public repository call, binary execution or real approval."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import zipfile
import advanced_hud_immutable_handoff as h
import advanced_hud_release_hold as hold
import advanced_hud_public_release as r
import advanced_hud_security_gate as g


def reject(fn):
    try:
        fn()
    except (ValueError,RuntimeError,OSError,zipfile.BadZipFile):
        return
    raise AssertionError('unsafe or inconsistent handoff accepted')


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    plan = json.loads((root/'docs/advanced-hud-immutable-stage.json').read_text())
    review = json.loads((root/'docs/advanced-hud-build331-technical-review.json').read_text())
    measured = h.validate_plan(plan)
    receipt = {'schema':1,'commit':h.SOURCE,'sequence':h.SEQUENCE,'scopeSHA256':review['scopeSHA256'],
               'reviewSHA256':r.digest(review),'offer':{'commit':h.SOURCE,'sequence':h.SEQUENCE,
                'size':measured['assets'][g.PACKAGE]['size'],'sha256':measured['assets'][g.PACKAGE]['digest'][7:]},
               'assets':{k:v for k,v in measured['assets'].items() if k!=g.RECEIPT}}
    assert h.validate_receipt(receipt,measured,review)==receipt['offer']
    for k,v in (('sequence',330),('commit','a'*40),('reviewSHA256','f'*64),('scopeSHA256','f'*64),('schema',True)):
        reject(lambda:h.validate_receipt({**receipt,k:v},measured,review))
    bad=deepcopy(receipt);bad['offer']['size']+=1
    reject(lambda:h.validate_receipt(bad,measured,review))
    bad=deepcopy(receipt);bad['offer']['delta']={}
    reject(lambda:h.validate_receipt(bad,measured,review))
    reject(lambda:h.validate_receipt(receipt,measured,{**review,'publisherReviewPassed':False}))
    reject(lambda:h.validate_plan({**plan,'checkpointSHA256':'f'*64}))
    with TemporaryDirectory() as d:
        d=Path(d); fake=d/'not-a-real-checkpoint.zip';fake.write_bytes(b'not a checkpoint')
        reject(lambda:h.restore_checkpoint(fake,d/'stage',plan));assert not (d/'stage').exists()
    def row(seq,commit='a'*40,draft=False):
        return {'tag_name':r.TAG_PREFIX+commit[:12], 'draft':draft,
                'body':f'Advanced HUD build sequence: {seq}\nAdvanced HUD commit: {commit}\n'}
    held={'id':hold.RELEASE_ID,'tag_name':hold.TAG,'target_commitish':hold.COMMIT,
          'draft':False,'prerelease':True,'name':hold.HELD_TITLE,
          'body':f'Advanced HUD build sequence: 330\nAdvanced HUD commit: {hold.COMMIT}\n{hold.HELD}\n{hold.NOTICE}',
          'assets':[{'name':n,'state':'uploaded','size':v[0],'digest':v[1]} for n,v in hold.EXPECTED.items()]}
    h.ensure_sequence_available([[held,row(329)],[]])
    for pages in (None, [], [[]], [[row(329)]], [[held,row(331)]], [[held,row(332,'b'*40,True)]], [[held,row(330,h.SOURCE)]],
                  [[held,row(329),row(329)]], [[held,{'tag_name':r.TAG_PREFIX+'f'*12,'body':''}]],
                  [[{**held,'name':hold.TITLE}]]):
        reject(lambda:h.ensure_sequence_available(pages))
    with patch.object(r,'gh',side_effect=AssertionError('unexpected live GitHub operation')) as gh:
        reject(h.require_official_publish_context)
        gh.assert_not_called()
    print('PASS: exact plan, receipt, review, held/stale sequence, invalid checkpoint, and fail-closed legacy publication path')
