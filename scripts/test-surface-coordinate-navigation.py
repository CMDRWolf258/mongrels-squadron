"""Manual surface destination scope, great-circle geometry and actual browser controls."""
from pathlib import Path
from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
from threading import RLock
import json
import math
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"downloads/mongrel-hud"), str(ROOT/"experiments/overlay-renderer")]
from mongrel_hud import (SurfaceCoordinateNavigation, surface_coordinate_solution,
                         surface_coordinate_fix, MongrelHudApp)
from frame_transport import encode, decode
from live_navigation_bridge import capture_navigation

now = datetime(2026, 12, 28, 12, tzinfo=timezone.utc).timestamp()
def stamp(offset=0):
    return datetime.fromtimestamp(now+offset, timezone.utc).isoformat()
data = {"sessionId":"PRIVATE_SESSION", "commander":"PRIVATE_COMMANDER", "system":{"address":"123","name":"Test"},
        "surfaceRead":{"state":"live","retainedFields":[]}, "surfaceDisplay":{
        "systemAddress":"123","bodyName":"Test A 1","hasLatLong":True,"latitude":0,"longitude":179.9,
        "heading":90,"planetRadius":1_000_000,"surfaceObservedAt":stamp()}}
raw = deepcopy(data)
nav = SurfaceCoordinateNavigation()
def view(state=data, connected=True, age=0):
    return nav.view(state,connected,age,now)
def set_target(**changes):
    req={"action":"set","context":view()["context"],"name":"Canyon","latitude":0,"longitude":-179.9,"arrivalRadius":25}
    nav.control({**req, **changes},data,True,0,now)
def invalid(*,state=data,changes=None,age=0,connected=True):
    req={"action":"set","context":view()["context"],"name":"Canyon","latitude":0,"longitude":-179.9,"arrivalRadius":25}
    try:
        nav.control({**req,**(changes or {})},state,connected,age,now)
    except ValueError:
        return
    raise AssertionError("invalid set was accepted")
set_target()
g=view()["guidance"]
assert g["state"]=="active" and abs(g["distance"]-math.radians(.2)*1e6)<.02 and g["bearing"]==90 and g["relative"]==0
assert raw==data
frame={"schema":1,"connected":True,"currentSystem":"Test","coordinateNavigation":g}
assert decode(encode(frame))==frame
assert "PRIVATE" not in json.dumps(frame) and "latitude" not in json.dumps(frame)
for bad in [{"currentSystem":"Elsewhere"},{"connected":False},{"presentationPanels":["mining"]}]:
    assert "coordinateNavigation" not in decode(encode({**frame,**bad}))
for bad in [{"body":"Other A 1"},{"id":"unsafe"},{"state":"arbitrary"},{"system":"Another"}]:
    assert "coordinateNavigation" not in decode(encode({**frame,"coordinateNavigation":{**g,**bad}}))
for key,value in [("latitude",True),("latitude",91),("longitude",-181),("longitude",float("nan")),("arrivalRadius",0),
                  ("arrivalRadius",float("inf")),("name","line\nbreak"),("name","x"*81),("context","stale")]:
    invalid(changes={key:value})
invalid(connected=False);invalid(age=5.01)
for change in [{"systemAddress":"999"},{"bodyName":"Test A 2"},{"hasLatLong":False},{"surfaceObservedAt":stamp(-31)},
               {"latitude":float("nan")},{"surfaceObservedAt":stamp(1)}]:
    state={**data,"surfaceDisplay":{**data["surfaceDisplay"],**change}}
    assert view(state)["guidance"] is None
    invalid(state=state)
assert view(connected=False)["guidance"] is None and view(age=5.1)["guidance"] is None
arrived=deepcopy(data);arrived["surfaceDisplay"]["longitude"]=-179.9
assert view(arrived)["guidance"]["state"]=="arrived" and view(arrived)["guidance"]["relative"] is None
for mode in ("brief_surface_gap","clock_lead_display_only"):
    held={**arrived,"surfaceRead":{"state":mode}}
    assert view(held)["guidance"]["state"]=="held" and view(held)["context"] is None
    invalid(state=held)
held={**arrived,"surfaceRead":{"state":"live","retainedFields":["planetRadius"]}}
assert view(held)["guidance"]["state"]=="held"
missing=deepcopy(data);missing["surfaceDisplay"].pop("planetRadius");missing["surfaceDisplay"].pop("heading")
assert view(missing)["guidance"]["distance"] is None and view(missing)["guidance"]["relative"] is None
assert view(missing)["guidance"]["bearing"]==90
app=MongrelHudApp.__new__(MongrelHudApp)
app.lock=RLock();app.coordinate_navigation=nav
app.snapshot=SimpleNamespace(connected=True,data={**data,"surfaceDisplay":{**data["surfaceDisplay"],
    "surfaceObservedAt":datetime.now(timezone.utc).isoformat()}})
app.last_scout_success_monotonic=time.monotonic()
assert capture_navigation(app)["coordinateNavigation"]["id"]==g["id"]
assert "coordinateNavigation" not in capture_navigation(app,coordinates=False)
other={**data,"sessionId":"NEW_SESSION"}
assert view(other)["target"] is None and view()["target"] is None
set_target();nav.control({"action":"clear"},data,False,None,now)
assert view()["target"] is None

# Great-circle distance is symmetric and bounded; course is not
# generally reciprocal on a sphere (do not assert planar reversal).
rng=random.Random(258)
for _ in range(5000):
    a,b,c,d=rng.uniform(-90,90),rng.uniform(-180,180),rng.uniform(-90,90),rng.uniform(-180,180)
    h=rng.uniform(0,360)
    p=surface_coordinate_solution(a,b,c,d,1e6,h)
    q=surface_coordinate_solution(c,d,a,b,1e6,h)
    assert abs(p["distance"]-q["distance"])<1e-7
    assert 0<=p["distance"]<=math.pi*1e6 and 0<=p["bearing"]<360 and -180<=p["relative"]<180
for a,b,c,d in [(0,0,0,0),(90,0,90,145),(0,0,0,180)]:
    assert surface_coordinate_solution(a,b,c,d,1e6,0)["bearing"] is None
assert surface_coordinate_solution(0,0,1,0,1e6,359)["relative"]==1
print("5,000 randomized great-circle cases and scoped target, arrival, hold, transport, replacement and clear checks passed.")

if "--browser" in sys.argv:
    from playwright.sync_api import sync_playwright
    import os
    with sync_playwright() as pw:
        # CI installs Chromium through Playwright; local Linux may use system Chromium.
        local=os.environ.get("SURFACE_TEST_CHROMIUM")
        browser=pw.chromium.launch(executable_path=local, args=["--no-sandbox"] if local else [])
        page=browser.new_page(viewport={"width":440,"height":340})
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.set_content((ROOT/"experiments/overlay-renderer/navigation.html").read_text())
        route={"schema":1,"connected":True,"currentSystem":"Test","navigation":{
            "active":True,"completed":False,"nextSystem":"Diaba","destination":"Colonia",
            "routeType":"galaxy_exact_jumps","navigationTargetCount":2,"completedTargets":0,"remainingTargets":2}}
        def render(f):
            page.evaluate("(f)=>window.renderOverlay(f)",f)
        render(route)
        assert page.locator("#state").inner_text()=="ROUTE ACTIVE"
        for width in (280,340,440):
            page.set_viewport_size({"width":width,"height":340})
            render({**route,"coordinateNavigation":g})
            assert page.locator("#surfaceFace").is_visible() and not page.locator("#routeFace").is_visible()
            assert page.locator("#surfaceBearing").inner_text()=="090°"
            assert page.locator("#surfaceDistance").inner_text()=="3.49 km"
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth && document.querySelector('.shell').getBoundingClientRect().bottom<=innerHeight")
        render({**route,"coordinateNavigation":{**g,"relative":179}})
        render({**route,"coordinateNavigation":{**g,"relative":-179}})
        angle=page.locator("#surfacePointer").evaluate("(e)=>e.style.transform")
        assert angle=="rotate(181deg)",angle
        render({**route,"coordinateNavigation":{**g,"state":"held"}})
        assert page.locator("#state").inner_text()=="POSITION HELD"
        render({**route,"coordinateNavigation":{**g,"state":"arrived","relative":None,"bearing":None,"distance":0}})
        assert page.locator("#surfaceCheck").is_visible() and page.locator("#state").inner_text()=="ARRIVED"
        render(route)
        assert not page.locator("#surfaceFace").is_visible() and page.locator("#state").inner_text()=="ROUTE ACTIVE"

        # Exercise the actual Controller card and its embedded handlers with a
        # fake HTTP endpoint, including a body change in the middle of entry.
        src=(ROOT/"downloads/mongrel-hud/controller.html").read_text()
        card=src[src.index('<div class="card" id="coordinateNavigationCard">'):src.index('<p class="layout-hint">Copy a system name on your PC')]
        js=src[src.index('var coordinateContext=null'):src.index('el("routePlot").onclick=')]
        page=browser.new_page(viewport={"width":440,"height":800})
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.set_content(card)
        page.evaluate("""() => {
          window.el=id=>document.getElementById(id);window.sent=[];
          window.state={coordinateNavigation:{context:"bodyA",body:"Test A 1",target:null}};
          window.api=async(path,body)=>{sent.push({path,body});return {ok:true}};
          window.load=async()=>{};
        }""")
        page.add_script_tag(content=js)
        page.evaluate("renderCoordinateNavigation()")
        page.locator("#coordinateLat").fill("12.3")
        page.locator("#coordinateLon").fill("-45.6")
        page.evaluate('state.coordinateNavigation={context:"bodyB",body:"Test A 2",target:null};renderCoordinateNavigation()')
        assert page.locator("#coordinateSet").is_disabled()
        page.locator("#coordinateReset").click()
        assert page.locator("#coordinateLat").input_value()==""
        page.locator("#coordinateLat").fill("12.3")
        page.locator("#coordinateLon").fill("-45.6")
        page.locator("#coordinateSet").click()
        page.wait_for_function("sent.length===1")
        assert page.evaluate("sent[0].body.context")== "bodyB"
        assert page.evaluate("sent[0].body.latitude")==12.3
        page.evaluate("""state.coordinateNavigation.target={name:"Canyon",body:"Test A 2",latitude:12.3,longitude:-45.6,arrivalRadius:25};renderCoordinateNavigation()""")
        page.locator("#coordinateClear").click()
        page.wait_for_function("sent.length===2")
        assert page.evaluate("sent[1].body.action")=="clear"
        assert not errors,errors
        browser.close()
    print("Browser: surface display, three widths, shortest turn, held/arrived, route restoration, body-change form fence, set and clear passed.")
