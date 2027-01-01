"""Offline exact candidate/draft guards. These tests never mutate remote state."""
import os
from copy import deepcopy
from unittest.mock import patch
import advanced_hud_release331 as lane
import advanced_hud_security_gate as gate
import advanced_hud_release_hold as hold

def reject(call):
    try:
        call()
    except (ValueError, RuntimeError):
        return
    raise AssertionError("Unexpected release acceptance")

wanted = gate.BUILD331_MEASUREMENT['assets']
fixture = {'id': 100, 'draft': True, 'prerelease': True,
           'tag_name': lane.TAG, 'target_commitish': lane.SOURCE,
           'name': lane.DRAFT_NAME, 'body': lane.DRAFT_BODY,
           'assets': [dict(v, name=k, id=i+1, state='uploaded')
                      for i,(k,v) in enumerate(wanted.items())]}
assert set(lane.validate_draft(fixture,wanted))==set(wanted)
owner_saved={**fixture,'target_commitish':'main','prerelease':False,'body':lane.DRAFT_BODY.replace('\n','\r\n')}
assert set(lane.validate_draft(owner_saved,wanted,owner_saved=True))==set(wanted)
reject(lambda: lane.validate_draft(owner_saved,wanted))
for key,value in (('draft',False),('target_commitish','unreviewed-branch'),('prerelease',None),
                  ('tag_name',hold.TAG),('body','Advanced HUD distribution: approved'),('name','unreviewed')):
    reject(lambda: lane.validate_draft({**owner_saved,key:value},wanted,owner_saved=True))

assert lane.validate_draft({**fixture,'assets':[]},wanted,allow_empty=True)=={}
reject(lambda: lane.validate_draft(fixture,wanted,allow_empty=True))
for key,value in (('draft',False),('prerelease',False),('tag_name',hold.TAG),
                  ('target_commitish','0'*40),('body','Advanced HUD distribution: approved'),
                  ('name','unexpected'),('id',0),('assets',[])):
    reject(lambda: lane.validate_draft({**fixture,key:value},wanted))
for key,value in (('digest','sha256:'+'0'*64),('size',1),('state','new'),('name','other')):
    changed=deepcopy(fixture)
    changed['assets'][0][key]=value
    reject(lambda: lane.validate_draft(changed,wanted))
with patch.dict(os.environ,{},clear=True), patch.object(lane,'api',side_effect=AssertionError('No remote activity allowed')):
    reject(lane.prepare)
    reject(lambda: lane.publish(100))
with patch.object(lane,'reviewed_context',side_effect=ValueError('Missing exact approval')), patch.object(lane,'api',side_effect=AssertionError('No remote activity allowed')):
    reject(lane.prepare)
    reject(lambda: lane.publish(100))
with patch.object(lane,'reviewed_context',return_value=({'measurement':{'assets':wanted}}, {}, 'a'*64)), patch.object(lane,'release_history',return_value={**fixture,'assets':[]}), patch.object(lane,'api',side_effect=AssertionError('Incomplete draft must not mutate remote')):
    reject(lambda: lane.publish(100))
reject(hold.require_publication_permitted)
print('Exact Build 331 release guard passed: no missing approval, wrong draft, altered bytes, held release or incomplete draft may publish.')
