"""Exercise bounded inherited-pipe transport without starting a renderer."""
from pathlib import Path
import io
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from frame_transport import LatestFrame,encode,decode,read_stream,MAX_BYTES,OFFLINE,sanitize
from host import fixtures
frame=fixtures()[0][0]
raw=encode(frame)
assert decode(raw)==frame
private={**frame,"token":"PRIVATE","navigation":{**frame["navigation"],"routeId":"PRIVATE"}}
assert "PRIVATE" not in encode(private).decode()
clock=[0.]
box=LatestFrame(lambda:clock[0])
assert box.current()==OFFLINE and box.push(raw)
assert box.current()==frame
box.current()["navigation"]["nextSystem"]="changed"
assert box.current()==frame
clock[0]=5
assert box.current()==frame
clock[0]=5.001
assert box.current()==OFFLINE
clock[0]=0
assert box.current()==OFFLINE
assert box.push(raw)
clock[0]=-1
assert box.current()==OFFLINE
clock[0]=1
assert box.push(raw)
assert not box.push(b'{"schema":2}\n') and box.current()==OFFLINE
assert box.push(raw)
assert not box.push(b"x"*(MAX_BYTES+2)) and box.current()==OFFLINE
assert box.push(raw)
assert not box.push(raw[:-1]) and box.current()==OFFLINE
assert box.push(raw)
box.close()
assert box.current()==OFFLINE and not box.push(raw)
for data in (raw,raw+b"{bad}\n",raw+b"x"*(MAX_BYTES+2),raw[:-1]):
    b=LatestFrame(lambda:0)
    read_stream(io.BytesIO(data),b)
    assert b.closed and b.current()==OFFLINE and not b.push(raw)
# Cache the sanitized canonical text once per received frame, rather than
# repeatedly serializing it for each window and callback.
from unittest.mock import patch
from frame_transport import UNIFIED_MAX_BYTES
clock=[0.]
b=LatestFrame(lambda:clock[0],limit=UNIFIED_MAX_BYTES)
with patch("frame_transport.json.dumps",wraps=json.dumps) as dumps:
    assert b.push(raw)
    assert dumps.call_count==1
    for _ in range(100):
        current=b.current()
        assert current==frame
        current["navigation"]["nextSystem"]="changed"
    assert dumps.call_count==1
    with patch("frame_transport.decode",wraps=decode) as validate:
        for i in range(100):
            clock[0]=i*.25
            assert b.push(raw)
            assert b.current()==frame
        assert validate.call_count==0
    assert dumps.call_count==1
    clock[0]+=5.001
    assert b.current()==OFFLINE
    assert b.push(raw)
    assert dumps.call_count==2
    # A change, noncanonical bytes, or invalidation must revalidate.
    changed=encode({**frame,"connected":False})
    noncanonical=json.dumps({**frame,"token":"PRIVATE"}).encode()+b"\n"
    with patch("frame_transport.decode",wraps=decode) as validate:
        assert b.push(changed) and b.current()==decode(changed)
        assert b.push(changed)
        assert b.push(noncanonical) and b.current()==frame and b.wire is None
        assert b.push(noncanonical) and validate.call_count==3
        assert b.push(raw) and validate.call_count==4
        b.invalidate()
        assert b.current()==OFFLINE and b.wire is None
        assert b.push(raw) and validate.call_count==5
        assert not b.push(raw[:-1])
        assert b.current()==OFFLINE and b.wire is None
        assert b.push(raw) and validate.call_count==7
    b.close()
    assert b.current()==OFFLINE and b.wire is None and not b.push(raw)
print("Overlay transport: bounded frames, revalidation, newest-only state, timeout, EOF, malformed input and exact repeat fast path, canonical-only cache, unchanged live receipts and fresh revalidation passed")

allowed={**frame,"presentationPanels":["cargo","target","cargo","private",{},1]}
assert decode(encode(allowed))["presentationPanels"]==["target","cargo"]
assert "presentationPanels" not in decode(encode({**allowed,"connected":False}))
# Renderer snapshots share one immutable decode, but never a mutable copy.
from frame_transport import RendererFrameReader
clock=[0.]
mailbox=LatestFrame(lambda:clock[0],limit=UNIFIED_MAX_BYTES)
reader=RendererFrameReader(mailbox)
assert reader.current()==OFFLINE
canonical=encode(allowed)
assert mailbox.push(canonical)
with patch("frame_transport.json.loads",wraps=json.loads) as loads:
    view=reader.current()
    for i in range(100):
        clock[0]=i*.25
        assert mailbox.push(canonical) and reader.current() is view
    assert loads.call_count==1
    assert json.dumps(view)==json.dumps(decode(canonical))
    assert view==decode(canonical)
    # Including nested list/dict mutation, in-place updates and public copies.
    for attempt in (lambda:view.update(connected=False),
                    lambda:view.__init__({"connected":False}),
                    lambda:view["presentationPanels"].__init__(["private"]),
                    lambda:view["navigation"].__setitem__("nextSystem","bad"),
                    lambda:view["presentationPanels"].append("private"),
                    lambda:view["presentationPanels"].__setitem__(0,"bad"),
                    lambda:view["presentationPanels"].__iadd__(["private"]),
                    lambda:view["navigation"].__ior__({"nextSystem":"bad"})):
        try: attempt()
        except TypeError: pass
        else: raise AssertionError("renderer view unexpectedly mutable")
    public=mailbox.current()
    public["navigation"]["nextSystem"]="changed"
    assert view["navigation"]["nextSystem"]==frame["navigation"]["nextSystem"]
    clock[0]+=5.001
    assert reader.current()==OFFLINE and reader.current() is not view
    assert mailbox.push(canonical)
    fresh=reader.current()
    assert fresh==view and fresh is not view
    assert mailbox.push(encode({**allowed,"connected":False}))
    assert reader.current()==OFFLINE and fresh["connected"] is True
    assert mailbox.push(canonical) and reader.current()==view
    mailbox.invalidate()
    assert reader.current()==OFFLINE
    assert mailbox.push(canonical) and reader.current()==view
    assert not mailbox.push(b"bad\n") and reader.current()==OFFLINE
    assert mailbox.push(canonical) and reader.current()==view
    clock[0]=-1.
    assert reader.current()==OFFLINE
    clock[0]=0.
    assert mailbox.push(canonical) and reader.current()==view
    mailbox.close()
    assert reader.closed and reader.current()==OFFLINE
print("GUI-thread read-only snapshots: one decode per distinct fresh frame, invalidation, expiry, replacement and EOF passed")

# Exercise native visibility policy without importing Qt.
from qt_live_mining import MiningPanel
from types import SimpleNamespace
class FakeWidget:
    def __init__(self): self.visible=False;self.opacity=1;self.hide_count=0
    def isVisible(self): return self.visible
    def show(self): self.visible=True
    def hide(self): self.visible=False;self.hide_count+=1
    def setWindowOpacity(self,v): self.opacity=v
panel=MiningPanel.__new__(MiningPanel)
panel.widget=FakeWidget();panel.base_opacity=.8;panel.body=None;panel.last=None
panel.presentation_allowed=False;panel.ghost=False;panel.report=lambda **r:None
panel.page=SimpleNamespace(setVisible=lambda v:None,runJavaScript=lambda *args:None)
current=[allowed];panel.box=SimpleNamespace(current=lambda:current[0])
panel.begin_presentation(allowed,"cargo",False)
panel.finish_presentation("cargo",True,("ship","hold"))
assert panel.widget.visible and not panel.ghost and panel.widget.opacity==.8
panel.begin_presentation(allowed,"cargo",True)
assert panel.widget.visible and panel.ghost
panel.finish_presentation("cargo",True,None)
assert panel.widget.visible and panel.ghost and abs(panel.widget.opacity-.16)<1e-9
panel.finish_presentation("cargo",True,("ship","hold"))
assert panel.widget.visible and not panel.ghost and panel.widget.hide_count==0
current[0]={**frame,"presentationPanels":[]}
panel.begin_presentation(current[0],"cargo",True)
assert not panel.widget.visible
panel.finish_presentation("cargo",True,None)
assert not panel.widget.visible
print("Enabled idle/cargo wait stays visible and dim, explicit disable remains hidden")

intent={"status":"queued","systemName":"NGC 2546 Sector UZ-G d10-16","body":"3a","signal":2,"commodity":"Platinum","private":"secret"}
bounty={"unclaimed":0,"runEarned":100000,"runKills":2,"last":50000,"private":"secret"}
queued={**frame,"miningNavigation":intent,"bounties":bounty,"presentationPanels":["mining","bounties"]}
decoded=decode(encode(queued))
assert decoded["miningNavigation"]["body"]=="NGC 2546 Sector UZ-G d10-16 3a"
assert "private" not in decoded["miningNavigation"] and decoded["bounties"]=={k:v for k,v in bounty.items() if k!="private"}
assert "miningNavigation" not in decode(encode({**queued,"miningNavigation":{**intent,"body":"Fake"}}))
assert "bounties" not in decode(encode({**queued,"bounties":{**bounty,"runKills":-1}}))
assert "miningNavigation" not in decode(encode({**queued,"connected":False}))
assert "bounties" not in decode(encode({**queued,"connected":False}))
from qt_live_mining import projection
assert projection(decoded)["miningNavigation"]["status"]=="queued"
current[0]=decoded
panel.begin_presentation(decoded,"mining",True)
panel.finish_presentation("mining",True,("body",2,"Platinum"))
assert panel.widget.visible and panel.widget.opacity==.8 and not panel.ghost
print("Queued mining destination and bounty ledger are allowlisted; selected mining stays opaque")

faction={"name":"Regiment of Imperial Mongrels","unclaimed":0,"runEarned":60000,"partial":True}
assert decode(encode({**queued,"bounties":{**bounty,"controllingFaction":{**faction,"private":"secret"}}}))["bounties"]["controllingFaction"]==faction
assert "controllingFaction" not in decode(encode({**queued,"bounties":{**bounty,"controllingFaction":{**faction,"runEarned":100001}}}))["bounties"]

# Intelligent emphasis is independent of permission and does not redraw
# validated viewport data or change the meaning of a standby ghost.
from activity_focus import FocusLatch,candidates,DIM_FACTOR
from render_dispatch import inputs
from datetime import datetime,timezone,timedelta
from studio_activity import defaults as default_activity,load as load_activity,save as save_activity,path_for as activity_path
from studio_layout import defaults as default_layout,save as save_layout
from tempfile import TemporaryDirectory
with TemporaryDirectory() as directory:
    path=Path(directory)/"layout.json"
    save_layout(path,default_layout())
    original=path.read_bytes()
    modes=default_activity()
    assert load_activity(path)==modes
    modes["combat"]["bounties"]="intelligent"
    assert save_activity(path,modes)==load_activity(path)==modes
    assert path.read_bytes()==original and modes["navigation"]["bounties"]=="always"
    activity_path(path).write_text('{"schema":1,"profiles":{"combat":{"bounties":"invalid"}}}')
    try: load_activity(path)
    except ValueError: pass
    else: raise AssertionError("invalid activity accepted")

now=datetime.now(timezone.utc)
stamp=now.isoformat()
state={"source":"standalone-scout-hud-compatibility","system":{"name":"Test","address":123},
       "supportedCapabilities":["combatTarget"],"target":None,
       "status":{"association":"current_journal_session","systemAddress":123,"timestamp":stamp,"supercruise":True,"inDanger":False}}
focus_frame={"connected":True,"currentSystem":"Test","presentationPanels":["bounties","survey","exobiology","discoveryLog","miningSession","discoveryAlerts","logistics"],
             "navigation":{"active":True},"survey":{"historicalOnly":False},
             "miningSession":{"status":"ended"}}
modes={**{key:"intelligent" for key in focus_frame["presentationPanels"]},"dss":"intelligent"}
def focus(f=focus_frame,s=state):
    return candidates(f,s,modes,0,now)
assert set(focus())=={"bounties","survey","exobiology","discoveryLog","miningSession"}
assert set(focus({**focus_frame,"survey":{"biology":{"focus":"surface","samples":2},"expedition":{"active":True}}}))=={"bounties","miningSession"}
assert set(focus(s={**state,"status":{**state["status"],"timestamp":(now-timedelta(seconds=31)).isoformat()}}))=={"miningSession"}
assert set(focus(s={**state,"status":{**state["status"],"inDanger":True}}))=={"survey","exobiology","discoveryLog","miningSession"}
assert "logistics" in focus({**focus_frame,"logistics":{"state":"CURRENT","remaining":0,"construction":False,"rows":[]}})
assert "logistics" not in focus({**focus_frame,"logistics":{"state":"REPORT UNCERTAIN","remaining":0,"construction":False,"rows":[]}})
assert not focus({**focus_frame,"connected":False})
# Fresh real mining session qualifies even without the mining panel enabled.
mining={**state,"status":{**state["status"],"supercruise":False},"miningSession":{"status":"active","system":"Test","startedAt":stamp,"lastAt":stamp,
        "elapsedSeconds":0,"refinedTons":0,"refined":[],"surfacePickups":[]}}
assert "bounties" in focus({**focus_frame,"navigation":None,"miningSession":None},mining)
assert "bounties" not in focus({**focus_frame,"navigation":None,"miningSession":None},
    {**mining,"miningSession":{**mining["miningSession"],"system":"Other"}})
# Docked, approaching, station foot travel and surface work are explicit contexts.
def location(**flags):
    return {**state,"status":{**state["status"],"supercruise":False,**flags}}
for status in (location(docked=True),location(onFootInStation=True),
               {**location(),"docking":{"status":"granted","timestamp":stamp}}):
    assert {"bounties","survey"}<=set(focus(s=status))
    assert "survey" not in focus({**focus_frame,"survey":{"expedition":{"active":True}}},status)
for status in (location(landed=True),location(inSrv=True),location(onFootOnPlanet=True)):
    assert set(focus(s=status))=={"bounties","miningSession"}
# Unknown/contradictory locations, stale reports and uncertain targets stay prominent.
assert set(focus(s=location(docked=True,supercruise=True)))=={"miningSession"}
assert set(focus(s=location(docked=True,systemAddress=456)))=={"miningSession"}
assert set(focus(s=location(docked=True,inDanger=None)))=={"miningSession"}
assert "bounties" not in focus(s={**location(docked=True),"target":{"locked":True}})
assert "bounties" not in focus(s={**location(docked=True),"supportedCapabilities":[]})
assert set(focus({**focus_frame,"navigation":None}))=={"bounties","miningSession"}
assert candidates(focus_frame,state,modes,6,now)==()
assert candidates(focus_frame,state,{},0,now)==()
latch=FocusLatch()
assert latch.update(("bounties",),"A",0)==[]
assert latch.update(("bounties",),"A",1)==[]
assert latch.update(("bounties",),"A",1.99)==[]
assert latch.update(("bounties",),"A",2)==["bounties"]
assert latch.update((),"A",2.1)==[]
assert latch.update(("bounties",),"A",3)==[]
assert latch.update(("bounties",),"B",6)==[]
assert latch.update(("bounties",),"B",7)==[]
assert latch.update(("bounties",),"B",8)==["bounties"]
assert latch.update(("bounties",),"B",10)==[] # interrupted observation
assert latch.update(("bounties",),"B",11)==[]
assert latch.update(("bounties",),"B",12)==["bounties"]
assert latch.update(("bounties",),"B",11.5)==[] # clock rollback
latch.reset()
assert latch.update(("bounties",),"B",20)==[]
assert latch.update(("bounties",),None,21)==[]
focused=decode(encode({**queued,"activityFocus":["bounties","own","discoveryAlerts","bounties",{"secret":1}]}))
assert focused["activityFocus"]==["bounties"]
assert "activityFocus" not in decode(encode({**focused,"connected":False}))
assert inputs("bounties",focused)!=inputs("bounties",decoded)
assert inputs("miningCompass",focused)==inputs("miningCompass",decoded)
events=[];panel.report=lambda **r:events.append(r)
current[0]=decoded
panel.begin_presentation(decoded,"bounties",True)
panel.finish_presentation("bounties",True,("ledger",))
current[0]=focused
panel.begin_presentation(focused,"bounties",False)
assert panel.widget.visible and not panel.ghost and abs(panel.widget.opacity-.8*DIM_FACTOR)<1e-9
assert events[-1]["dimmed"] is True
current[0]=decoded
panel.begin_presentation(decoded,"bounties",False)
assert panel.widget.visible and panel.widget.opacity==.8 and events[-1]["dimmed"] is False
current[0]={**decoded,"presentationPanels":[]}
panel.begin_presentation(current[0],"bounties",False)
panel.finish_presentation("bounties",True,("ledger",))
assert not panel.widget.visible
print("Intelligent emphasis: validated inputs, opt-in profile persistence, debounce, immediate recovery, protected alerts and manual disable passed")

# User-facing names must stay consistent across producer and receiving frames,
# without changing names chosen by commanders, numerical values or qualification.
from copy import deepcopy
from commodity_labels import commodity_display, REFERENCE
from game_labels import ship_display, SHIP_TYPES, enum_display, security_display
from logistics_frame import project_logistics
assert commodity_display("liquidoxygen")=="Liquid Oxygen"
assert commodity_display("futureCommodity")=="Future Commodity"
assert commodity_display("Équipement médical")=="Équipement médical"
assert commodity_display("CMM Composite")=="CMM Composite"
for key,_ in REFERENCE:
    shown=commodity_display(key)
    assert shown and commodity_display(shown)==shown,(key,shown)
for key,value in SHIP_TYPES.items():
    assert ship_display(key)==value and ship_display(value)==value
assert ship_display("$panthermkii_name;")=="Panther Clipper Mk II"
assert ship_display("Éclaireur expérimental")=="Éclaireur expérimental"
assert enum_display("civilLiberty","state")=="Civil Liberty"
assert security_display("$SYSTEM_SECURITY_high_criminal;")=="High (Criminal)"
assert security_display("High (Criminal)")=="High (Criminal)"
assert security_display("$SYSTEM_SECURITY_new_unknown;") is None
assert security_display("$SYSTEM_SECURITY_new_unknown;","Haute")=="Haute"

system="NGC 2546 Sector UZ-G d10-16"
names_frame={"schema":1,"connected":True,"currentSystem":system,
    "own":{"verifiedShip":True,"telemetryMode":"OBSERVED","ship":{"name":"Leaf on the Wind","type":"$caspianexplorer_name;","fuelCapacity":16},"status":{"fuelMain":0}},
    "target":{"verifiedTarget":True,"ship":"type9_military","pilotName":"CMDR lowerCase","bounty":0},
    "targetLoadout":{"state":"READY","ship":"type9_military","pilotName":"CMDR lowerCase"},
    "mining":{"verifiedBody":True,"body":system+" 3 A","localOnly":False,"signal":2,
              "deposit":{"commodity":"lowtemperaturediamond","nav":{"distance":0,"bearing":0,"relative":0}}},
    "miningNavigation":{**intent,"commodity":"liquidoxygen"},
    "miningIntel":{"body":system+" 3 A","total":1,"signal":2,"rows":[{"commodity":"lowtemperaturediamond","selected":True,"preferred":False,"distance":0,"rigs":2,"note":"Keep my lowercase note"}]},
    "trade":{"state":"CURRENT","routes":[{"title":"my chosen route","loopProfit":-500,"legs":[{"commodity":"liquidoxygen","sourceSystem":system,"destinationSystem":"Other"}]}]},
    "localIntel":{"verifiedSystem":True,"system":system,"timestamp":stamp,"security":"$SYSTEM_SECURITY_high_criminal;","government":"$government_anarchy;","economy":"$economy_HighTech;","controllingFaction":"myFaction","factions":[{"name":"myFaction","state":"civilLiberty","influence":0}]},
    "scoutBoard":{"state":"CURRENT","jobs":[{"system":"Other","coordinateSource":"journal","rewardMillions":0}]}}
names_frame["logistics"]=project_logistics({"enabled":True,"projects":[{"name":"my chosen port","system":system}],"showShip":True,"showCarrier":True,"remaining":12,
    "rows":[{"name":"powertransferconduits","key":"powertransferconduits","category":"Technology","need":12,"ship":0,"carrier":None,"fulfilled":False}],"deliveryPending":True,"pendingCommodityKeys":["powertransferconduits"]},True)
unchanged=deepcopy(names_frame)
shown=decode(encode(names_frame,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)
assert names_frame==unchanged
assert shown["own"]["ship"]["type"]=="Caspian Explorer" and shown["own"]["ship"]["name"]=="Leaf on the Wind"
assert shown["own"]["status"]["fuelMain"]==0 and shown["target"]["bounty"]==0
assert shown["target"]["ship"]==shown["targetLoadout"]["ship"]=="Type-10 Defender"
assert shown["target"]["pilotName"]=="CMDR lowerCase"
assert shown["mining"]["deposit"]["commodity"]=="Low Temperature Diamonds"
assert shown["mining"]["deposit"]["nav"]["distance"]==0
assert shown["miningNavigation"]["commodity"]=="Liquid Oxygen"
assert shown["miningIntel"]["rows"][0]=={"commodity":"Low Temperature Diamonds","selected":True,"preferred":False,"distance":0,"rigs":2,"note":"Keep my lowercase note"}
assert shown["trade"]["routes"][0]["title"]=="my chosen route"
assert shown["trade"]["routes"][0]["loopProfit"]==-500
assert shown["trade"]["routes"][0]["legs"][0]["commodity"]=="Liquid Oxygen"
assert shown["logistics"]["projects"][0]["name"]=="my chosen port"
assert shown["logistics"]["rows"][0]["name"]=="Power Transfer Bus"
assert shown["logistics"]["rows"][0]["pending"] is True and shown["logistics"]["rows"][0]["ship"]==0
assert shown["localIntel"]["security"]=="High (Criminal)" and shown["localIntel"]["government"]=="Criminal"
assert shown["localIntel"]["economy"]=="High Tech"
assert shown["localIntel"]["factions"]==[{"name":"myFaction","state":"Civil Liberty","influence":0}]
assert shown["scoutBoard"]["jobs"][0]["coordinateSource"]=="Journal"
assert shown["scoutBoard"]["jobs"][0]["rewardMillions"]==0
assert decode(encode(shown,UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)==shown
offline=decode(encode({**shown,"connected":False},UNIFIED_MAX_BYTES),UNIFIED_MAX_BYTES)
assert not any(key in offline for key in ("own","target","targetLoadout","mining","miningIntel","miningNavigation","trade","localIntel","scoutBoard"))
print("Display names: catalog aliases, preserved names/localization, quantities, pending state and fail-closed transport passed")

# Race guidance is a bounded display slice, available only by explicit
# Surface Navigation selection, with independent age qualification.
from race_guidance_frame import sanitize_race_guidance
import time
now=time.time()
race={"runId":"b"*32,"phase":"running","state":"live","lap":1,"laps":2,"index":2,"count":5,
      "vehicle":"Ship","system":"Canyon","body":"Canyon 1","datum":"radius","gateRadius":70,"elapsed":3.1,
      "distance":680,"bearing":90,"relative":22,"heightError":35,"observedAt":now,
      "notes":"DO NOT COPY","scopeToken":"PRIVATE","gate":{"latitude":0}}
frame={"schema":1,"connected":True,"currentSystem":"Canyon","presentationPanels":["surfaceNavigation"],"raceGuidance":race}
clean=sanitize(frame)
assert clean["raceGuidance"]["relative"]==22 and "notes" not in clean["raceGuidance"] and "gate" not in clean["raceGuidance"]
assert "raceGuidance" not in sanitize({**frame,"presentationPanels":[]})
assert "raceGuidance" not in sanitize({k:v for k,v in frame.items() if k!="presentationPanels"})
assert "raceGuidance" not in sanitize({**frame,"connected":False})
assert "raceGuidance" not in sanitize({**frame,"currentSystem":"Other"})
assert "raceGuidance" not in sanitize({**frame,"raceGuidance":{**race,"index":6}})
assert "raceGuidance" not in sanitize({**frame,"raceGuidance":{**race,"state":"finished"}})
assert sanitize_race_guidance(race,frame,now=now+2.01)["state"]=="waiting"
assert "distance" not in sanitize_race_guidance(race,frame,now=now+2.01)
assert sanitize_race_guidance({**race,"heightError":None},frame,now=now)["state"]=="height"
assert sanitize_race_guidance({**race,"relative":None},frame,now=now)["state"]=="heading"
assert sanitize_race_guidance({**race,"vehicle":"SRV","datum":"horizontal","heightError":100},frame,now=now)["heightError"] is None
assert inputs("surfaceNavigation",clean)!=inputs("surfaceNavigation",sanitize({**frame,"raceGuidance":{**race,"relative":-30}}))
assert inputs("navigation",clean)==inputs("navigation",sanitize({**frame,"raceGuidance":{**race,"relative":-30}}))
print("Race guidance: transport permission, scope, age, signed deltas, and isolated dispatch passed")
