"""Stage 2B: exact accepted brief, local bridge, bounded frame, and actual HTML."""
import argparse
import ast
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
from threading import RLock
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
LAB=ROOT/"experiments/overlay-renderer"
sys.path[:0]=[str(ROOT/"standalone/scout"),str(LAB)]
from test_logistics_flight_brief import snapshot,example,pickup_example,NOW,iso
from logistics_brief import LogisticsWorkspace
from hud_bridge import HudBridge
from logistics_flight_frame import project_flight,sanitize_flight
from frame_transport import encode,decode
from render_dispatch import inputs
from live_navigation_bridge import capture_panels

def owner_test():
    s=snapshot()
    s["navigationObservation"]={"system":{"name":"Synthetic System","address":"123","source":"Location",
                              "coordinates":[0,0,0],"observedAt":iso(NOW)}}
    # Real bridge needs the reader's current system evidence too.
    s["observation"].update(system_timestamp=iso(NOW),system_source="Location")
    s["inventory"]["ship"].update(type="Type8",ShipName="Synthetic hauler")
    clock=[NOW]
    ws=LogisticsWorkspace(lambda:clock[0])
    good=example()
    read=lambda:json.dumps(good)
    assert ws.request("logistics_preview",s,1,0,read)
    assert ws.hud_view(s,1,0) is None
    assert ws.request("logistics_apply",s,1,0,read)
    data=ws.hud_view(s,1,0)
    assert data["firstLoadTotal"]==150 and data["stageTotal"]==350
    assert data["rows"]==[{"commodity":"Platinum","tons":150,"aboard":120}]
    assert data["observation"]["free"]==70
    assert "missionId" not in json.dumps(data) and "Synthetic Commander" not in json.dumps(data)
    assert ws.request("logistics_preview",s,1,0,lambda:json.dumps({**good,"title":"REPLACEMENT NOT ACCEPTED"}))
    assert ws.hud_view(s,1,0)==data
    assert ws.request("logistics_cancel",s,1,0,read)
    bridge=HudBridge(port=0)
    try:
        bridge.publish(s,logistics_flight=data)
        state,age=bridge.read_state()
        assert state is not None,state
        assert "logisticsFlightV1" in state["supportedCapabilities"] and state["logisticsFlight"]==data
        assert project_flight(state,True,age)==data,(state.get("status"),data)
        layout={"masterVisible":True,"panels":{"cargo":{"visible":True,"profiles":["navigation"]}}}
        app=SimpleNamespace(lock=RLock(),store=SimpleNamespace(lock=RLock(),data={"profile":"navigation"}),
            layout_snapshot=lambda:layout,snapshot=SimpleNamespace(data=state,connected=True),
            last_scout_success_monotonic=time.monotonic(),target_scan_status={})
        captured=capture_panels(app,None,selected=("cargo",),profile="navigation")
        assert captured["logisticsFlight"]==data
        wire=decode(encode(captured))
        assert wire["logisticsFlight"]==data
        assert wire.get("logistics")==None
        assert inputs("cargo",wire)!=inputs("cargo",{**wire,"logisticsFlight":None})
        assert inputs("navigation",wire)==inputs("navigation",{**wire,"logisticsFlight":None})
        assert "logisticsFlight" not in capture_panels(app,None,selected=("cargo",),profile="onfoot")
        assert "logisticsFlight" not in capture_panels(app,None,selected=("navigation",),profile="navigation")
        app.snapshot.connected=False
        assert "logisticsFlight" not in capture_panels(app,None,selected=("cargo",),profile="navigation")
        app.snapshot.connected=True
        app.target_scan_status={"phase":"capturing"}
        assert "logisticsFlight" not in capture_panels(app,None,selected=("cargo",),profile="navigation")
        app.target_scan_status={}
        assert project_flight({**state,"supportedCapabilities":[]},True,0) is None
        assert project_flight(state,False,0) is None and project_flight(state,True,6) is None
        changed={**state,"status":{**state["status"],"cargo":229}}
        v=project_flight(changed,True,0)
        assert v["observation"] is None and "aboard" not in v["rows"][0]
        for mutate in ({"version":True},{"version":2},{"copiedAt":iso(NOW-timedelta(days=2))},
                       {"firstLoadTotal":149},{"rows":[{"commodity":"Gold","tons":150},{"commodity":"Gold","tons":1}]},
                       {"title":"<b>bad</b>"},{"stage":"unknown"},{"stageTotal":True}):
            assert sanitize_flight({**data,**mutate},True,NOW) is None,mutate
        stale=sanitize_flight(data,True,NOW+timedelta(seconds=31))
        assert stale["observation"] is None and "aboard" not in stale["rows"][0]
        assert sanitize_flight({**data,"token":"private"},True,NOW)==data
        # Optional advisory is the only field dropped when the established
        # display pipe has no room. Existing cargo/Raven/navigation unchanged.
        import frame_transport as transport
        base={k:v for k,v in wire.items() if k!="logisticsFlight"}
        maximum=len(encode(base))-1
        with patch.object(transport,"MAX_BYTES",maximum):
            assert transport.decode(transport.encode(wire,maximum),maximum)==base
        # Replacing and clearing the local workspace immediately removes the
        # projection on its next normal publication, not on a background timer.
        bridge.publish(s,logistics_flight=None)
        assert "logisticsFlight" not in bridge.read_state()[0]
        changed=deepcopy(s);changed["inventory"]["cargoAwaitingSidecar"]=True
        v=ws.hud_view(changed,1,0)
        assert v and v["observation"] is None and "aboard" not in v["rows"][0]
        assert ws.hud_view(None,1,None) is None
        assert ws.hud_view(s,1,7) is None
        clock[0]=NOW+timedelta(days=2)
        assert ws.hud_view(s,1,0) is None
        clock[0]=NOW
        assert ws.hud_view(s,1,0)==data
        assert ws.hud_view(s,2,0) is None
        assert ws.hud_view(s,1,0) is None
        assert ws.request("logistics_preview",s,1,0,lambda:json.dumps(pickup_example()))
        assert ws.request("logistics_apply",s,1,0,read)
        flight,pickup=ws.hud_views(s,1,0)
        bridge.publish(s,logistics_flight=flight,logistics_pickup=pickup)
        state,age=bridge.read_state()
        assert "logisticsPickupV1" in state["supportedCapabilities"] and state["logisticsPickup"]==pickup
        assert "pickupJournal" not in state and project_flight(state,True,age)==flight
        app.snapshot.data=state
        assert "logisticsPickup" not in capture_panels(app,None,selected=("cargo",),profile="navigation")
        bridge.publish(s)
        assert "logisticsPickup" not in bridge.read_state()[0]
    finally:bridge.close()
    print("Accepted-only Scout bridge, identity, phase, frame size, comparison freshness and clear passed.")
    return data

def pure_module(filename, names):
    """Read independent template/verification helpers without importing Qt."""
    parsed=ast.parse((LAB/filename).read_text(encoding="utf-8"))
    nodes=[n for n in parsed.body if isinstance(n,(ast.Import,ast.ImportFrom)) and not
                  (isinstance(n,ast.ImportFrom) and n.module=="qt_live_mining")]
    nodes.extend(n for n in parsed.body if
                 isinstance(n,ast.FunctionDef) and n.name in names or
                 isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets))
    ns={}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),filename,"exec"),ns)
    return ns

def motion_test():
    src=(LAB/"ship-combat-showcase.html").read_text(encoding="utf-8")
    motion=src[src.index("let lastSilent=null;"):src.index("function ownMotion(")]
    subprocess.run(["node","-"],input="""
const assert=require("node:assert/strict");
const nodes=new Map();const $=id=>{if(!nodes.has(id))nodes.set(id,{hidden:true,animations:[],
  getAnimations(){return this.animations.slice()},animate(frames,options){let a={frames,options,cancel:()=>{this.animations=this.animations.filter(x=>x!==a)}};this.animations.push(a)}});return nodes.get(id)};
let enabled=true;const alertMotionAllowed=()=>enabled;
"""+motion+"""
const ship={name:"Triad",type:"Corsair",fuelCapacity:16},state=(s,mode="OBSERVED",craft=ship)=>shipWarnings({},craft,{silentRunning:s,massLocked:true},mode);
const chip=$("silentWarning"),lock=$("massLockWarning"),bar=$("ownWarningBar");
state(true);assert.equal(chip.hidden,false);assert.equal(lock.hidden,false);assert.equal(chip.animations.length,0);
state(false);assert.equal(chip.hidden,true);assert.equal(lock.hidden,false);assert.equal(bar.hidden,false);
state(true);const first=chip.animations[0];assert.equal(first.options.duration,2000);
for(let i=0;i<100;i++)state(true);assert.equal(chip.animations[0],first);
state(false);assert.equal(chip.animations.length,0);
state(true);assert.notEqual(chip.animations[0],first);
state(true,"MOTHERSHIP");assert.equal(bar.hidden,true);assert.equal(chip.animations.length,0);
state(true);assert.equal(chip.animations.length,0);
state(false);state(undefined);state(true);assert.equal(chip.animations.length,0);
state(false);state(true,"OBSERVED",{...ship,name:"Other"});assert.equal(chip.animations.length,0);
state(false);enabled=false;state(true);assert.equal(chip.hidden,false);assert.equal(chip.animations.length,0);
enabled=true;state(true);assert.equal(chip.animations.length,0);
""",text=True,encoding="utf-8",check=True)
    print("Silent Running one-shot edge, independent Mass Lock, stale/unknown/reduced motion passed.")

def browser_test(data):
    from playwright.sync_api import sync_playwright
    cargo=pure_module("qt_live_cargo_mining.py",{"instrument_html","LISTS","FIELDS","expected_flight","qty","FLIGHT_STAGES"})
    own=pure_module("qt_live_combat.py",{"combat_html"})
    example_frame={"schema":1,"connected":True,"cargo":{"verifiedShipHold":True,"used":230,"capacity":300,
                   "free":70,"limpets":10,"items":[{"name":"Platinum","count":120},{"name":"Gold","count":100}],
                   "missionNeeds":[],"stolenItems":[]},"logisticsFlight":data}
    art=Path(os.environ.get("MONGREL_FLIGHT_SCREENSHOTS",str(ROOT/"evidence"/"stage2b")))
    art.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("MONGREL_CHROMIUM") or None,args=["--no-sandbox"])
        for width,height in ((460,650),(300,550)):
            page=browser.new_page(viewport={"width":width,"height":height},reduced_motion="no-preference")
            errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            page.set_content(cargo["instrument_html"](ROOT,"cargo"))
            def draw(f):
                out=json.loads(page.evaluate("f=>window.renderFittedInstrument(f)",f))
                shown=len(out["flight"]["rows"])
                assert out["flight"]==cargo["expected_flight"](f.get("logisticsFlight"),shown),out
                assert out["fits"],out
                return out
            out=draw(example_frame)
            assert out["flight"]["warning"]=="true" and out["hold"]=="230 / 300 t"
            page.screenshot(path=str(art/f"flight-{width}.png"),omit_background=True)
            assert out["flight"]["visible"] and out["flight"]["rows"],(width,height,out)
            waiting={**data,"observation":None,"rows":[{"commodity":"Platinum","tons":150}]}
            out=draw({**example_frame,"logisticsFlight":waiting})
            assert out["flight"]["warning"]=="false" and "unavailable" in out["flight"]["hold"]
            assert not draw({k:v for k,v in example_frame.items() if k!="logisticsFlight"})["flight"]["visible"]
            assert not draw({"schema":1,"connected":False})["flight"]["visible"]
            assert not errors,errors
            page.close()
        page=browser.new_page(viewport={"width":460,"height":480},reduced_motion="no-preference")
        errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.set_content(own["combat_html"](ROOT,"own"))
        frame={"schema":1,"connected":True,"own":{"verifiedShip":True,"telemetryMode":"OBSERVED",
               "ship":{"name":"Triad","type":"Corsair","fuelCapacity":16,"shieldsUp":False},
               "status":{"fuelMain":10,"fuelReserve":.5,"pips":[2,2,2],"massLocked":True,"silentRunning":False}}}
        def draw_own(s):page.evaluate("f=>window.renderShipCombat(f,true)",s)
        draw_own(frame)
        assert page.locator("#massLockWarning").is_visible() and not page.locator("#silentWarning").is_visible()
        frame["own"]["status"]["silentRunning"]=True
        draw_own(frame)
        chip=page.locator("#silentWarning")
        assert chip.is_visible() and chip.evaluate("e=>e.getAnimations().length")==1
        assert page.locator("#massLockWarning").is_visible()
        draw_own(frame)
        assert chip.evaluate("e=>e.getAnimations().length")==1
        page.wait_for_timeout(2100)
        assert chip.evaluate("e=>e.getAnimations().length")==0
        assert chip.evaluate("e=>getComputedStyle(e).backgroundColor")=="rgb(181, 31, 49)"
        page.screenshot(path=str(art/"silent-running.png"),omit_background=True)
        frame["own"]["status"]["silentRunning"]=False;draw_own(frame)
        assert not chip.is_visible()
        page.emulate_media(reduced_motion="reduce")
        frame["own"]["status"]["silentRunning"]=True;draw_own(frame)
        assert chip.is_visible() and chip.evaluate("e=>e.getAnimations().length")==0
        draw_own({"schema":1,"connected":False})
        assert not chip.is_visible() and not page.locator("#massLockWarning").is_visible()
        assert not errors,errors
        browser.close()
    print("Actual Chromium isolated HUD HTML: compact and desktop fit, clear, static red, no repeated pulse, reduced motion passed.")

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--browser",action="store_true");args=parser.parse_args()
    brief=owner_test();motion_test()
    if args.browser:browser_test(brief)
