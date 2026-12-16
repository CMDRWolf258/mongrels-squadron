"""Offline contract tests for the experimental navigation overlay projection."""
from pathlib import Path
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from frame_contract import navigation_frame
from host import fixtures, script_for

# Match the production Scout navigation observation keys; synthetic identities.
nav={"active":True,"completed":False,"currentSystem":"Sol","nextSystem":"Diaba",
     "destination":"Colonia","routeType":"galaxy_exact_jumps","navigationTargetCount":8,
     "completedTargets":3,"remainingTargets":5,"estimatedRemainingJumps":5,
     "refuelPending":True,"routeId":"PRIVATE","autoCopyEnabled":True}
state={"system":{"name":"Sol","address":12345},"navigation":nav,"commander":"PRIVATE",
       "token":"PRIVATE","siteFeed":{"credentials":"PRIVATE"}}
def project(value=state,**kw):
    return navigation_frame(value,**{"connected":True,"age":0,**kw})
frame=project()
assert frame["navigation"]["remainingTargets"]==5 and frame["navigation"]["refuelPending"] is True
assert frame["currentSystem"]=="Sol" and frame["connected"] is True
assert "PRIVATE" not in json.dumps(frame) and "autoCopyEnabled" not in json.dumps(frame)
assert project(age=5)["connected"] is True
for age in (None,True,-1,5.01,float("inf"),float("nan"),10**400):
    f=project(age=age)
    assert f["connected"] is False and "navigation" not in f and f["currentSystem"] is None
assert "navigation" not in project(connected=False)
assert "navigation" not in project(connected=1)
for changes in ({"currentSystem":"Wrong"},{"active":True,"completed":True},{"nextSystem":""},
                {"routeType":["invalid"]},{"destination":None},{"active":1},
                {"nextSystem":"A"*181},{"nextSystem":"Invalid\nName"}):
    assert "navigation" not in project({**state,"navigation":{**nav,**changes}})
for changes in ({"remainingTargets":8},{"completedTargets":True},{"navigationTargetCount":0},
                {"completedTargets":8,"remainingTargets":0}):
    result=project({**state,"navigation":{**nav,**changes}})["navigation"]
    assert "remainingTargets" not in result and "navigationTargetCount" not in result
assert "estimatedRemainingJumps" not in project({**state,"navigation":{**nav,"estimatedRemainingJumps":False}})["navigation"]
arrival={**nav,"currentSystem":"Colonia","active":False,"completed":True,"completedTargets":8,"remainingTargets":0}
assert "navigation" not in project({**state,"navigation":arrival})
assert project({**state,"system":{"name":"Colonia"},"navigation":arrival})["navigation"]["remainingTargets"]==0
saved={"nextSystem":"Saved Next","destination":"Saved Dest","waypoints":[{"token":"PRIVATE"}]}
offline=project({**state,"savedNavigation":saved},connected=False)
assert offline["savedNavigation"]=={"nextSystem":"Saved Next","destination":"Saved Dest"}
assert "navigation" not in offline and "PRIVATE" not in json.dumps(offline)
assert project(None)["currentSystem"] is None
assert "navigation" not in project({"navigation":nav})
for frame,expected,percent in fixtures():
    assert len(script_for(frame))<20000
print("Overlay frame contract: connection freshness, active/arrival context, counts, saved plan and redaction passed")
