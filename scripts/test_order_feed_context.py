"""Real website projection -> Scout manual/Command Deck -> both HUD display scopes."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import json,sys,subprocess,types,time
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"standalone/scout"),str(ROOT/"experiments/overlay-renderer"),str(ROOT/"downloads/mongrel-hud")]
sys.modules.setdefault("tkinter",types.ModuleType("tkinter"))
from website_feed import project,feed_path
from website_identity import _get
from hud_website_feed import project_hud_feed,HudFeedWorker
from command_deck_credentials import bounded_feed
from operations_frame import operations_frame,sanitize_mission
from mongrel_hud import mission_order_view,mission_hidden_label,mission_read_current
payload=json.loads(subprocess.check_output(["node","scripts/test-order-feed-context.mjs","--json"],cwd=ROOT))
now=datetime.fromisoformat(payload["generatedAt"].replace("Z","+00:00"))
manual=project(payload,"owner","Fixture",now)
assert manual["counts"]["Mission Control"]==30 and manual["omitted"]["Mission Control"]==6
assert manual["missionCoverage"]["contextSystem"]=="system 025"
section=bounded_feed(manual)["sections"][0]
assert section["count"]==30 and len(section["rows"])==6 and section["omitted"]==24
assert section["rows"][0]["priority"]=="critical"
assert section["rows"][1]["system"]=="System 025" and section["rows"][1]["remaining"]==10
assert section["rows"][1]["coverage"]=="Known stores read" and section["rows"][1]["revision"]==2
status,feed=project_hud_feed(payload,"owner","Fixture",now)
assert status=="ok" and len(feed["mission"]["systems"])==30
assert feed["mission"]["orders"][1]["workCycleId"]=="work-25"
state={"siteFeed":feed,"siteFeedStatus":{"ok":True},"system":{"name":"System 025"}}
def advanced(state=state,selected="all",at=now):
    return operations_frame(state,connected=True,age=0,mission_filter=selected,now=at)["mission"]
f=advanced()
assert f["total"]==30 and f["omitted"]==25 and len(f["orders"])==5
assert f["orders"][0]["priority"]=="critical" and f["orders"][1]["system"]=="System 025"
assert sanitize_mission(f,True,now)==f
# A named system that was not returned is not "zero orders".
missing=next(name for name in feed["mission"]["systems"] if name not in {r["system"] for r in feed["mission"]["orders"]})
filtered=advanced(selected=missing)
assert filtered["total"]==1 and filtered["orders"]==[] and filtered["omitted"]==1
assert sanitize_mission(filtered,True,now)==filtered
stable,total,selected=mission_order_view(feed["mission"],missing,"System 025")
assert stable==[] and total==1 and selected==missing
assert mission_hidden_label(total,0,0)=="1 MORE ORDERS · WEBSITE MISSION CONTROL"
# Jump: local sorting applies instantly to the returned rows, without
# masquerading a prior request context as the current system.
other=next(r["system"] for r in feed["mission"]["orders"][2:])
jump={**state,"system":{"name":other}}
assert advanced(jump)["orders"][1]["system"]==other
assert mission_order_view(feed["mission"],"all",other)[0][1]["system"]==other
# Old server's total is still trustworthy; its per-system counts are not.
legacy={**payload,"mission":{k:v for k,v in payload["mission"].items() if k!="orderCoverage"}}
assert project(legacy,"owner","Fixture",now)["omitted"]["Mission Control"]==6
_,old=project_hud_feed(legacy,"owner","Fixture",now)
oldstate={**state,"siteFeed":old}
unknown=advanced(oldstate,missing)
assert unknown["total"] is None and unknown["coverageUnknown"] and unknown["orders"]==[]
assert mission_order_view(old["mission"],missing)[1] is None
assert advanced(oldstate)["omitted"]==25
broken={**legacy,"mission":{**legacy["mission"],"orderCount":1}}
assert project(broken,"owner","Fixture",now)["omitted"]["Mission Control"] is None
assert project(payload,"other","Fixture",now)["status"]=="feed_identity_mismatch"
assert project(payload,"owner","Fixture",now+timedelta(minutes=6))["status"]=="feed_timestamp_unverified"
stale=advanced(at=now+timedelta(minutes=6))
assert stale["state"]=="STALE / UNVERIFIED" and "progress" not in stale["orders"][0]
# Under a new feed with an ended work cycle, progress is unqualified even
# though the aggregate and generated timestamp themselves are still recent.
expired=json.loads(json.dumps(payload));expired["mission"]["orders"][0]["workCycleEndsAt"]=(now-timedelta(seconds=1)).isoformat()
assert project(expired,"owner","Fixture",now)["tabs"]["Mission Control"][0]["current"] is None
_,expired_feed=project_hud_feed(expired,"owner","Fixture",now)
assert "current" not in expired_feed["mission"]["orders"][0]["progress"]
assert advanced({**state,"siteFeed":expired_feed})["orders"][0]["progress"]["coverageState"]=="stale"
assert not mission_read_current(feed,{"ok":True},feed["mission"]["orders"][0]["progress"],now=now,cycle_end=expired["mission"]["orders"][0]["workCycleEndsAt"])
# The explicit current-system parameter is the only new read path. No arbitrary
# URL, report, carrier mutation or additional requests are authorized.
assert feed_path("System 025")=="/api/hud/feed?missionSystem=System+025"
assert feed_path("bad\nname")=="/api/hud/feed"
for path in ("/api/hud/feed?ownerCarrierId=1234","/api/hud/feed?missionSystem=x&ownerCarrierId=1234","https://evil.invalid/api/hud/feed?missionSystem=x","/api/hud/feed?missionSystem=x&missionSystem=y"):
    status,_=_get("mscout_"+"a"*43,path,100,connection_factory=lambda *a,**kw: (_ for _ in ()).throw(AssertionError("network called")))
    assert status["status"]=="invalid_request"
class Response:
    status=200
    def getheader(self,*a):return "application/json"
    def read(self,n):return b'{"ok":true}'
# Inert HTTP path fixture: the independently qualified native trust policy
# requires Windows' optional truststore dependency, but this fake transport
# makes no TLS/network connection. Only substitute the context in this test.
from unittest.mock import patch
fake_context=object()
class Connection:
    def __init__(self,*a,**kw):assert kw["context"] is fake_context
    def request(self,method,path,**kw):assert method=="GET" and path==feed_path("System 025")
    def getresponse(self):return Response()
    def close(self):pass
with patch("website_identity.website_tls_context",return_value=fake_context):
    assert _get("mscout_"+"a"*43,feed_path("System 025"),100,connection_factory=Connection)[0]["status"]=="ok"
clock=[0];calls=[]
def fetch(root,commander,*,context_system=None):
    calls.append(context_system)
    return "ok",feed
worker=HudFeedWorker(ROOT,fetcher=fetch,clock=lambda:clock[0])
scope=("session","Fixture",1)
try:
    worker.tick(scope,context_system="System 025")
    worker.future.result(timeout=5)
    worker.tick(scope,context_system=other)
    assert calls==["System 025"] and worker.view(now)[0] is feed
    for i in range(1,60):
        clock[0]=i
        worker.tick(scope,context_system=other)
    assert len(calls)==1,"jump does not accelerate polling"
    clock[0]=60;worker.tick(scope,context_system=other);worker.future.result(timeout=5)
    worker.tick(scope,context_system=other)
    assert calls==["System 025",other]
    worker.tick(None)
    assert worker.view(now)[0] is None
finally:worker.close()
print("Order context: manual and bounded Deck counts, both HUD scopes, unknown vs empty, current-system jump, mixed versions, expired cycle, auth and unchanged pacing passed")
if "--browser" in sys.argv:
    from playwright.sync_api import sync_playwright
    import shutil
    projected=bounded_feed(manual)
    model={"schema":1,"mode":"read-only-preview","health":"OBSERVED","tone":"good","commander":"Fixture",
           "connections":{"websiteVerified":True,"feedStatus":"feed_ready","feedMessage":"Verified squadron snapshot available.","feed":projected},
           "location":{"name":"System 025"}}
    errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,executable_path=None,args=["--no-sandbox"])
        for width,height in [(1440,900),(1000,700),(820,1050),(390,844)]:
            page=browser.new_page(viewport={"width":width,"height":height})
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.add_init_script("window.pywebview={api:{request:async function(action){window.lastAction=action;return true}}};")
            page.goto((ROOT/"standalone/scout/command_deck.html").as_uri())
            page.evaluate("(m)=>window.renderScout(m)",model)
            page.get_by_role("button",name="Squadron",exact=True).click()
            assert page.locator("#squadron-feed").is_visible()
            assert "24 additional rows omitted" in page.locator("#feed-meta").inner_text()
            assert page.locator(".order-brief").count()==6
            assert "Task 29" in page.locator(".order-brief").first.inner_text()
            assert "System 025" in page.locator(".order-brief").nth(1).inner_text()
            assert page.locator(".order-brief progress").count()==6
            page.get_by_role("button",name="Open Mission Control",exact=True).click()
            assert page.evaluate("window.lastAction")=="open_mission_control"
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            if width==1000:
                (ROOT/"scout-dashboard-screenshots").mkdir(exist_ok=True)
                page.screenshot(path=str(ROOT/"scout-dashboard-screenshots/order-context-scout.png"))
            page.close()
        browser.close()
    assert not errors,errors
    print("Chromium: Squadron navigation, six cards, coverage, qualified progress, fixed website handoff and four responsive widths passed")
