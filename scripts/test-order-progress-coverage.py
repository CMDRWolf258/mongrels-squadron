"""Actual server projection into Scout, bridge, fallback HUD and advanced frame."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
import json, subprocess, sys, types
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"standalone/scout"),str(ROOT/"experiments/overlay-renderer"),str(ROOT/"downloads/mongrel-hud")]
sys.modules.setdefault("tkinter",types.ModuleType("tkinter"))
from website_feed import project
from hud_website_feed import project_hud_feed
from operations_frame import operations_frame, sanitize_mission
from mongrel_hud import MongrelHudApp
cases=json.loads(subprocess.check_output(["node","scripts/test-order-progress-coverage.mjs","--json"],cwd=ROOT))
for case in cases:
    label,p=case["label"],case["progress"]
    observed=datetime.fromisoformat(p["observedAt"].replace("Z","+00:00"))
    now=observed+timedelta(seconds=1)
    data={"viewer":{"userId":"owner","commander":"Fixture","access":"member"},"generatedAt":now.isoformat(),
        "mission":{"orderCount":1,"orders":[{"id":"test","system":"Fixture system","task":"Influence work","progress":p}],"attention":[]},
        "trade":{"routes":[]},"scout":{"jobs":[]},"alerts":[],"carriers":[]}
    manual=project(data,"owner","Fixture",now)["tabs"]["Mission Control"][0]
    status,feed=project_hud_feed(data,"owner","Fixture",now)
    assert status=="ok",label
    progress=feed["mission"]["orders"][0]["progress"]
    state={"siteFeed":feed,"siteFeedStatus":{"ok":True}}
    frame=operations_frame(state,connected=True,age=0,now=now)["mission"]
    row=frame["orders"][0]["progress"]
    assert sanitize_mission(frame,True)==frame,(label,frame,sanitize_mission(frame,True))
    app=MongrelHudApp.__new__(MongrelHudApp)
    app.scout_state=lambda:state
    old=app.site_panel_texts(now=now)["mission"]
    if label in ("healthy","recovered","genuine zero"):
        assert manual["current"]==p["current"]==progress["current"]==row["current"]
        assert row["coverageState"]=="complete"
        assert any(" / 8 " in line for line in old.splitlines()),old
    else:
        assert manual["current"] is None and "current" not in progress and "current" not in row,label
        assert row["coverageState"]==p["coverageState"],(label,row)
        assert not any(" / 8 " in line for line in old.splitlines()),old
        if label=="partial":
            assert row["recordedSubtotal"]==manual["recordedSubtotal"]==2
    # A fresh feed is not evidence of a current progress component.
    data["generatedAt"]=(now+timedelta(seconds=601)).isoformat()
    expired=project(data,"owner","Fixture",now+timedelta(seconds=601))["tabs"]["Mission Control"][0]
    assert expired["current"] is None and expired["coverage"]=="Progress read expired"
    # Older unqualified server response must be safe in updated Scout.
    data["generatedAt"]=now.isoformat()
    data["mission"]["orders"][0]["progress"]={"current":0,"target":8,"percent":0,"met":False,"unit":"INF"}
    assert project(data,"owner","Fixture",now)["tabs"]["Mission Control"][0]["current"] is None
    # Cached in-bridge response can age out before a newly generated feed does.
    state["siteFeed"]["generatedAt"]=(now+timedelta(seconds=601)).isoformat()
    aged=operations_frame(state,connected=True,age=0,now=now+timedelta(seconds=601))["mission"]["orders"][0]["progress"]
    assert aged["coverageState"]=="stale" and "current" not in aged
print("Website -> Scout manual/bridge -> legacy and advanced HUD: numeric completion only for qualified current reads, degraded and stale coverage reproduced")
