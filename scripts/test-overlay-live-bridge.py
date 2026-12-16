"""Exercise the opt-in bridge against the HUD snapshot interface, no GUI."""
from pathlib import Path
from types import SimpleNamespace
from threading import RLock
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from live_navigation_bridge import capture_navigation
from frame_transport import encode,decode

nav={"active":True,"completed":False,"routeId":"route-test","routeType":"galaxy_exact_jumps",
     "destination":"Colonia","currentSystem":"Sol","nextSystem":"Diaba","waypointIndex":0,
     "navigationTargetCount":2,"completedTargets":0,"remainingTargets":2,"estimatedRemainingJumps":2}
route={"id":"route-test","routeType":"galaxy_exact_jumps","destination":"Colonia",
       "waypoints":[{"system":"Sol"},{"system":"Diaba"},{"system":"Colonia"}]}
state={"system":{"name":"Sol"},"navigation":nav,"updatedAt":"1970-01-01T00:01:40Z","siteFeed":{"navigationRoute":route,"token":"PRIVATE"},
       "sessionId":"PRIVATE"}
app=SimpleNamespace(lock=RLock(),snapshot=SimpleNamespace(data=state,connected=True),last_scout_success=100.)
def capture(data=state,connected=True,now=100.):
    app.snapshot=SimpleNamespace(data=data,connected=connected)
    return capture_navigation(app,lambda:now)
frame=capture()
assert frame["navigation"]["nextSystem"]=="Diaba"
assert decode(encode(frame))==frame and "PRIVATE" not in json.dumps(frame)
assert "navigation" not in capture(now=106)
assert "navigation" not in capture(now=99)
assert "navigation" not in capture(connected=False)
for changed in ({"updatedAt":"1969-12-31T23:56:39Z"},{"updatedAt":None},{"updatedAt":"1970-01-01T00:01:46Z"},{"siteFeedStatus":{"ok":False}}):
    frame=capture({**state,**changed})
    assert frame["connected"] is True and "navigation" not in frame
    assert frame["savedNavigation"]=={"destination":"Colonia","nextSystem":"Diaba"}
    assert "PRIVATE" not in json.dumps(frame)
assert capture()["navigation"]["nextSystem"]=="Diaba"
for changes in ({"id":"other"},{"destination":"Other"},{"routeType":"neutron_replot_waypoints"},
                {"waypoints":[]},{"waypoints":[{"system":"Sol"},{"system":"Wrong"}]}):
    data={**state,"siteFeed":{"navigationRoute":{**route,**changes}}}
    assert "navigation" not in capture(data)
for changes in ({"waypointIndex":True},{"waypointIndex":-1},{"waypointIndex":2},{"routeId":None}):
    assert "navigation" not in capture({**state,"navigation":{**nav,**changes}})
saved={"destination":"Saved destination","nextSystem":"Saved next"}
frame=capture({**state,"savedNavigation":saved})
assert frame["savedNavigation"]==saved and "navigation" not in frame
assert "navigation" not in capture({**state,"savedNavigation":{}})
arrived={**nav,"active":False,"completed":True,"waypointIndex":2,"currentSystem":"Colonia",
         "nextSystem":"","remainingTargets":0,"completedTargets":2}
frame=capture({**state,"system":{"name":"Colonia"},"navigation":arrived})
assert frame["navigation"]["completed"] is True
app.last_scout_success=None
assert capture()["connected"] is False
print("HUD snapshot bridge: matching active route, saved precedence, stale/disconnected/invalid context, arrival and redaction passed")

# Real HUD path uses a monotonic timestamp, never wall clock.
import time
from datetime import datetime, timezone
state["updatedAt"]=datetime.now(timezone.utc).isoformat()
app.snapshot=SimpleNamespace(data=state,connected=True)
app.last_scout_success=100.
app.last_scout_success_monotonic=time.monotonic()
assert capture_navigation(app)["connected"] is True
assert capture_navigation(app)["navigation"]["nextSystem"]=="Diaba"
app.last_scout_success_monotonic=time.monotonic()-6
assert capture_navigation(app)["connected"] is False
app.last_scout_success_monotonic=time.monotonic()+10
assert capture_navigation(app)["connected"] is False
