"""Exercise actual loopback HTTP with synthetic data; no production services."""
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from dev_bridge import Bridge

opener = build_opener(ProxyHandler({}))
bridge = Bridge()
url = bridge.start()
try:
    def request(path, token=bridge.token, headers=None, method="GET"):
        fields = {} if token is None else {"Authorization": "Bearer " + token}
        fields.update(headers or {})
        try:
            with opener.open(Request(url + path, headers=fields, method=method), timeout=4) as response:
                assert response.headers.get("Cache-Control") == "no-store"
                assert response.headers.get("Access-Control-Allow-Origin") is None
                return response.status, json.load(response)
        except HTTPError as exc:
            with exc:
                return exc.code, json.load(exc)

    assert url.startswith("http://127.0.0.1:")
    assert request("/dev/v1/state", None)[0] == 401
    assert request("/dev/v1/state", "wrong")[0] == 401
    assert request("/dev/v1/state", headers={"Host":"example.com"})[0] == 403
    assert request("/dev/v1/state", headers={"Origin":"https://example.com"})[0] == 403
    assert request("/dev/v1/state", method="POST")[0] == 405
    assert request("/v1/state")[0] == 404
    assert request("/dev/v1/state")[1]["readerStatus"] == "not_read"
    assert request("/dev/v1/state")[1]["explorationDiagnostics"]["status"] == "disabled"
    assert request("/dev/v1/state")[1]["routeRecovery"]["route"] is None
    snapshot = {"status":"observed", "unread":True,
                "observation":{"commander":"Synthetic", "system":"Diaba",
                               "timestamp":"2026-12-13T00:00:00Z", "private":"DO NOT SEND"},
                "inventory":{"ship":{"ShipName":"Synthetic ship","CargoCapacity":395},
                             "cargo":{"count":30,"items":[{"name":"steel","count":30,"missionId":123}]}},
                "secret":"DO NOT SEND"}
    bridge.publish(snapshot)
    code, state = request("/dev/v1/state")
    assert code == 200 and state["source"] == "standalone-scout-development"
    assert state["historicalOnly"] and not state["liveGalaxyVerified"] and not state["reportingEnabled"]
    assert state["recovering"] and state["system"] == "Diaba" and state["cargoCount"] == 30
    assert state["ship"]["cargoCapacity"] == 395
    assert state["cargoTotals"] == {"steel":30}
    assert state["cargoObservedAt"] == "" and state["cargoSource"] == ""
    assert state["systemObservedAt"] == ""
    bridge.publish({"status":"observed","observation":{"ship":"stale"}})
    assert request("/dev/v1/state")[1]["ship"]["type"] == ""
    bridge.publish(snapshot)
    state = request("/dev/v1/state")[1]
    assert "DO NOT SEND" not in json.dumps(state) and "items" not in json.dumps(state) and "missionId" not in json.dumps(state)
    assert request("/dev/v1/health")[1]["lastPublishedAt"] == state["lastPublishedAt"]
    bridge.publish({"status":"unavailable", "observation":snapshot["observation"]})
    state = request("/dev/v1/state")[1]
    assert not state["commander"] and not state["system"] and state["cargoCount"] is None
finally:
    bridge.close()
assert bridge._thread is None
assert Bridge().token != bridge.token
print("Standalone development bridge authentication, isolation and projection fixtures passed")


# Ensure desktop startup is opt-in and lifecycle ordering retains the lock.
import types
from unittest.mock import Mock, patch
tk = types.ModuleType("tkinter")
tk.filedialog = tk.ttk = tk.messagebox = types.SimpleNamespace()
sys.modules.setdefault("tkinter", tk)
import desktop

events = []
lock = Mock()
lock.acquire.return_value = True
lock.close.side_effect = lambda: events.append("release")
app = Mock()
app.restart_requested = False
app.executor.shutdown.side_effect = lambda **kwargs: events.append("worker")
app.close_surveyor.side_effect = lambda: events.append("surveyor")
app.tray.join.side_effect = lambda: events.append("tray")
root = Mock()
dev = Mock()
dev.start.return_value = "http://127.0.0.1:12345"
dev.close.side_effect = lambda: events.append("bridge")
with patch.object(desktop, "InstanceLock", return_value=lock), \
     patch.object(desktop, "load_preferences", return_value=(None, "missing")), \
     patch.object(desktop.tk, "Tk", return_value=root, create=True), \
     patch.object(desktop, "Desktop", return_value=app) as factory, \
     patch("dev_bridge.Bridge", return_value=dev) as bridge_factory:
    with patch.object(sys, "argv", ["desktop.py"]):
        assert desktop.main() == 0
    bridge_factory.assert_not_called()
    assert factory.call_args.kwargs["dev_bridge"] is None
    assert events == ["tray", "worker", "surveyor", "release"]
    events.clear()
    with patch.object(sys, "argv", ["desktop.py", "--dev-bridge"]):
        assert desktop.main() == 0
    bridge_factory.assert_called_once()
    assert factory.call_args.kwargs["dev_bridge"] is dev
    assert events == ["tray", "worker", "surveyor", "bridge", "release"]
print("Standalone desktop development bridge opt-in and shutdown fixtures passed")


# The ordinary token can never authorize the separate local command path.
from expedition_commands import PATH
from expedition_command_client import post
bridge=Bridge()
url=bridge.start()
try:
    assert post(url,bridge.token,{"operation":"prepare","action":"start"})[0]==401
    token=bridge.commands.enable()
    assert token!=bridge.token
    assert post(url,token,{"operation":"prepare","action":"unexpected"})[0]==400
    assert post(url,bridge.token,{"operation":"prepare","action":"start"})[0]==401
    # No desktop owner processes the queue: timeout must cancel the request.
    status,data=post(url,token,{"operation":"prepare","action":"start"})
    assert status==503 and data["error"]=="not_executed"
    assert bridge.commands.pending[2].cancelled()
    bridge.commands.disable()
    assert post(url,token,{"operation":"prepare","action":"start"})[0]==401
finally:
    bridge.close()
print("Separate local command authorization and cancelled-timeout fixtures passed")


# Production-shaped core bridge: actual HTTP, ephemeral test port only.
# Never publish historical replay, unsupported route writes, stale state or secrets.
from hud_bridge import HudBridge,ship_type
clock=[100.]
hud=HudBridge(port=0,clock=lambda:clock[0])
url=hud.start()
try:
    def hud_request(path="/v1/state",headers=None,method="GET"):
        try:
            with opener.open(Request(url+path,headers=headers or {},method=method),timeout=4) as response:
                assert response.headers.get("Cache-Control")=="no-store"
                assert response.headers.get("Access-Control-Allow-Origin") is None
                return response.status,json.load(response)
        except HTTPError as exc:
            with exc:
                return exc.code,json.load(exc)
    assert hud_request()[0]==503
    from datetime import datetime,timezone
    now=datetime.now(timezone.utc).isoformat()
    sample={"status":"observed","unread":False,"hudCompatibilityReady":True,
        "observation":{"commander":"Synthetic","system":"Diaba","timestamp":now},
        "navigationObservation":{"system":{"name":"Diaba","address":"123","coordinates":[1,2,3],"source":"Location","observedAt":now}},
        "inventory":{"ship":{"ShipName":"Test ship","type":"mediumsmuggler01","shipId":42,"CargoCapacity":100,"timestamp":now},
                     "cargo":{"count":30,"timestamp":now,"source":"journal","items":[{"name":"steel","count":20,"stolen":2},{"name":"drones","count":10}]}},
        "hudObservedStation":{"name":"Port","type":"Coriolis","market":"42","private":"DO NOT SEND"},
        "secret":"DO NOT SEND"}
    hud.publish(sample)
    code,state=hud_request()
    assert code==200 and state["sessionId"]==hud.session and state["compatibilityPartial"]
    assert state["source"]=="standalone-scout-hud-compatibility" and not state["reportingEnabled"]
    assert state["ship"]["type"]=="Copperhead" and state["ship"]["shipId"]==42
    assert state["system"]=={"name":"Diaba","address":"123","starPos":[1,2,3]}
    assert state["cargo"]["used"]==30 and state["cargo"]["free"]==70
    assert state["cargo"]["items"][0]["count"]==18 and state["cargo"]["stolenItems"][0]["count"]==2
    assert state["cargo"]["limpets"]==10 and state["station"]["name"]=="Port"
    assert state["status"] is None and state["siteFeed"] is None and "DO NOT SEND" not in json.dumps(state)
    assert "hudStateReceipt" in state["supportedCapabilities"]
    assert "materialInventory" in state["supportedCapabilities"] and "materialInventory" not in state
    assert hud_request("/v1/materials")[0]==503
    material={"status":"ready","updatedAt":now,"rows":[{"key":"iron","name":"Iron","category":"raw","grade":1,"count":21,"capacity":300}]}
    hud.publish({**sample,"materialInventory":material})
    assert hud_request("/v1/materials")== (200,{"ok":True,"sessionId":hud.session,"inventory":material})
    assert "materialInventory" not in hud_request()[1]
    assert hud_request("/v1/materials?extra=1")[0]==400
    assert hud_request("/v1/materials",headers={"Origin":"https://example.com"})[0]==403
    assert hud_request("/v1/materials",method="POST")[0]==501
    clock[0]+=6;assert hud_request("/v1/materials")[0]==503
    hud.publish({**sample,"materialInventory":material,"hudCompatibilityReady":False})
    assert hud_request("/v1/materials")[0]==503
    hud.publish(sample)
    assert hud_request("/v1/materials")[0]==503
    assert "odysseyInventory" in state["supportedCapabilities"] and "odysseyInventory" not in state
    assert hud_request("/v1/odyssey-materials")[0]==503
    material={"locker":{"status":"ready","updatedAt":now},"backpack":{"status":"waiting","updatedAt":None},"rows":[{"key":"graphene","name":"Graphene","category":"asset","locker":21,"backpack":None,"lockerMission":0,"backpackMission":None}]}
    hud.publish({**sample,"odysseyInventory":material})
    assert hud_request("/v1/odyssey-materials")== (200,{"ok":True,"sessionId":hud.session,"inventory":material})
    assert "odysseyInventory" not in hud_request()[1]
    assert hud_request("/v1/odyssey-materials?extra=1")[0]==400
    assert hud_request("/v1/odyssey-materials",headers={"Origin":"https://example.com"})[0]==403
    assert hud_request("/v1/odyssey-materials",method="POST")[0]==501
    clock[0]+=6;assert hud_request("/v1/odyssey-materials")[0]==503
    hud.publish({**sample,"odysseyInventory":material,"hudCompatibilityReady":False})
    assert hud_request("/v1/odyssey-materials")[0]==503
    hud.publish(sample)
    assert hud_request("/v1/odyssey-materials")[0]==503
    assert "engineeringTrip" in state["supportedCapabilities"] and "engineeringTrip" not in state
    assert hud_request("/v1/engineering-trip")[0]==503
    trip={"status":"active","name":"Trip","unitsDone":1,"unitsTotal":2}
    hud.publish({**sample,"engineeringTrip":trip})
    assert hud_request("/v1/engineering-trip")== (200,{"ok":True,"sessionId":hud.session,"trip":trip})
    assert "engineeringTrip" not in hud_request()[1]
    assert hud_request("/v1/engineering-trip?extra=1")[0]==400
    assert hud_request("/v1/engineering-trip",headers={"Origin":"https://example.com"})[0]==403
    assert hud_request("/v1/engineering-trip",method="POST")[0]==501
    clock[0]+=6;assert hud_request("/v1/engineering-trip")[0]==503
    hud.publish({**sample,"engineeringTrip":trip,"hudCompatibilityReady":False})
    assert hud_request("/v1/engineering-trip")[0]==503
    hud.publish(sample)
    assert hud_request("/v1/engineering-trip")[0]==503
    receipt="/v1/state-receipt"
    assert not hud.hud_receipt
    assert hud_request(receipt)[0]==400
    assert hud_request(receipt,{"X-Mongrel-HUD-Session":"f"*32})[0]==409
    headers={"X-Mongrel-HUD-Session":state["sessionId"]}
    assert hud_request(receipt,{**headers,"Origin":"https://example.com"})[0]==403
    assert hud_request(receipt,headers)[0]==200
    with hud.lock:
        assert hud.receipt_confirmed_locked()
    clock[0]+=9
    hud.publish(sample)
    with hud.lock:
        assert not hud.receipt_confirmed_locked()
    assert hud_request(receipt,headers)[0]==200
    hud.publish({**sample,"hudCompatibilityReady":False})
    with hud.lock:
        assert not hud.receipt_confirmed_locked()
    assert hud_request(receipt,headers)[0]==409
    hud.publish(sample)
    with hud.lock:
        assert not hud.receipt_confirmed_locked()
    assert hud_request("/v1/events?after=0&wait=0")[1]["events"]==[]
    assert hud_request("/v1/route",method="POST")[0]==501
    assert hud_request(headers={"Host":"example.com"})[0]==403
    assert hud_request(headers={"Origin":"https://example.com"})[0]==403
    assert hud_request(headers={"Sec-Fetch-Site":"cross-site"})[0]==403
    conflict=HudBridge(port=hud.server.server_port)
    try:
        try:
            conflict.start()
            raise AssertionError("Existing bridge port was not exclusive")
        except OSError:
            pass
    finally:
        conflict.close()
    clock[0]+=6
    assert hud_request()[0]==503
    hud.publish({**sample,"hudCompatibilityReady":False})
    assert hud_request()[0]==503
    hud.publish({**sample,"unread":True})
    assert hud_request()[0]==503
    hud.publish({**sample,"status":"unavailable"})
    assert hud_request()[0]==503
finally:
    hud.close()
assert ship_type("anaconda_mk_ii")=="Anaconda Mk II"
assert hud.thread is None
print("Standalone HUD core contract, stale-state rejection, exclusive port and read-only HTTP fixtures passed")


# Exercise the actual reader -> bridge -> old HUD event and dashboard protocol.
from tempfile import TemporaryDirectory
from datetime import timedelta
from journal_reader import JournalReader
from hud_observation import dashboard_projection
from types import SimpleNamespace

class Shadow:
    def reset(self,*args): pass
    def observe(self,*args): pass
    def snapshot(self): return {}

with TemporaryDirectory() as tmp:
    directory=Path(tmp)
    journal=directory/"Journal.2026-12-13T100000.01.log"
    initial=datetime.now(timezone.utc)-timedelta(seconds=5)
    def add(kind,when=None,**fields):
        row={"event":kind,"timestamp":(when or datetime.now(timezone.utc)).isoformat(),**fields}
        with journal.open("a",encoding="utf-8") as stream:
            stream.write(json.dumps(row)+"\n")
    add("Fileheader",initial,gameversion="4.0",part=1)
    add("LoadGame",initial,Commander="Synthetic",GameMode="Solo",Ship="mediumsmuggler01",ShipID=42)
    add("Loadout",initial,Ship="mediumsmuggler01",ShipID=42,CargoCapacity=100,
        UnladenMass=200,FuelCapacity={"Main":32,"Reserve":.5})
    add("Location",initial,StarSystem="Diaba",SystemAddress=123,Docked=True,
        StationName="Port",StationType="Coriolis",MarketID=42,StationServices=["refuel","repair"],StationFaction={"Name":"Mongrels"},
        SystemSecurity_Localised="High",SystemGovernment_Localised="Democracy",Population=0,
        SystemFaction={"Name":"Mongrels"},Factions=[{"Name":"Mongrels","Influence":.425,
        "FactionState":"Boom","Government":"Democracy","private":"not exposed"},
        {"Name":"Other","Influence":0}])
    add("CarrierStats",initial,CarrierID=123456,Callsign="ABC-123",Name="Test Carrier")
    add("Cargo",initial,Vessel="Ship",Count=0,Inventory=[])
    add("Bounty",initial,TotalReward=5000)
    add("ShipTargeted",initial,TargetLocked=True,Ship="Historical contact")
    reader=JournalReader(directory,shadow_surveyor=Shadow())
    snap=reader.poll()
    assert snap["hudObservation"]["latest"]==0
    assert not reader.reporting_evidence(snap)
    add("Cargo",Vessel="Ship",Count=0,Inventory=[])
    def current():
        _,snap=desktop.Desktop.read(reader,directory)
        return snap
    sample=current()
    assert sample["hudCompatibilityReady"]
    hud=HudBridge(port=0)
    url=hud.start()
    try:
        hud.publish(sample)
        assert hud_request()[1]["target"] is None
        assert "combatTarget" in hud_request()[1]["supportedCapabilities"]
        from system_intelligence import project_system,arrival_system
        initial_state=hud_request()[1]
        facility=initial_state["journalFacilities"][0]
        assert facility["marketId"]=="42" and facility["address"]=="123" and facility["services"]==["refuel","repair"]
        intel=initial_state["journalSystem"]
        assert intel["system"]=="Diaba" and intel["address"]=="123"
        assert intel["population"]==0 and intel["governmentLocalized"]=="Democracy"
        assert intel["factions"][0]["influence"]==42.5 and intel["factions"][1]["influence"]==0
        assert "private" not in intel["factions"][0]
        assert "journalSystem" in initial_state["supportedCapabilities"]
        location=sample["hudObservation"]["journalSystem"]
        from navigation_observation import project_navigation
        scope={"name":"Diaba","address":"123","observedAt":initial.isoformat(),"source":"Location"}
        assert project_system(location,scope)==intel
        assert project_system(location,{**scope,"address":"456"}) is None
        assert project_system(location,{**scope,"observedAt":datetime.now(timezone.utc).isoformat()}) is None
        assert project_system(location,{**scope,"name":"Other"}) is None
        assert arrival_system({"event":"FSDJump","StarSystem":"Diaba","SystemAddress":123,
            "timestamp":initial.isoformat()}, {**scope,"source":"FSDJump"}) is None
        assert hud_request("/v1/events?after=0&wait=0")[1]["events"]==[]
        add("ShipTargeted",TargetLocked=True,Ship="test",Ship_Localised="Chieftain",
            PilotName="Synthetic contact",LegalStatus="Wanted",Bounty=186000,
            GlobalBounty=180000,LocalUnconfirmedFactionFine=6000,Subsystem_Localised="Power Plant")
        hud.publish(current())
        observed=hud_request()[1]["target"]
        assert observed["ship"]=="Chieftain" and observed["locked"] is True
        assert observed["legalAmounts"]=={"GlobalBounty":180000,"LocalUnconfirmedFactionFine":6000}
        assert observed["bounty"]==186000 and observed["subsystem"]=={"name":"Power Plant"}
        from combat_observation import project_target
        assert project_target(observed,{"name":"Other","address":"123"}) is None
        assert project_target(observed,{"name":"Diaba","address":"456"}) is None
        assert project_target(observed,{"name":"Diaba","address":"123"},
                              now=datetime.now(timezone.utc)+timedelta(seconds=121)) is None
        add("ShipTargeted",TargetLocked=False)
        hud.publish(current())
        assert hud_request()[1]["target"] is None
        add("DockingGranted",StationName="Test Carrier",StationType="Fleet Carrier",MarketID=123456,LandingPad=12)
        add("Bounty",TotalReward=1234,VictimFaction="Not the issuer",Rewards=[{"Faction":"Mongrels","Reward":1000},{"Faction":"Other","Reward":234}])
        add("RedeemVoucher",Type="bounty",Amount=300,Factions=[{"Faction":"Mongrels","Amount":300}])
        add("RedeemVoucher",Type="exploration",Amount=1000)
        add("CarrierJumpRequest",CarrierID=123456,SystemName="Diaba",
            DepartureTime=(datetime.now(timezone.utc)+timedelta(minutes=15)).isoformat())
        sample=current()
        hud.publish(sample)
        code,state=hud_request()
        assert code==200 and state["ownerCarrier"]["carrierId"]=="123456"
        assert state["docking"]["landingPad"]==12
        code,batch=hud_request("/v1/events?after=0&wait=0")
        assert code==200 and batch["latestSeq"]==4
        assert [e["seq"] for e in batch["events"]]==[1,2,3,4]
        assert [e["type"] for e in batch["events"]]==["docking.granted","bounty.awarded","bounty.redeemed","carrier.jump_request"]
        assert batch["events"][0]["relationship"]=="owner"
        assert batch["events"][1]["totalReward"]==1234 and batch["events"][2]["amount"]==300
        assert batch["events"][1]["factionRewards"]==[{"faction":"Mongrels","amount":1000},{"faction":"Other","amount":234}]
        assert batch["events"][2]["factionRedemptions"]==[{"faction":"Mongrels","amount":300}]
        from hud_observation import voucher_issuers
        assert voucher_issuers({"VictimFaction":"Not the issuer"},"Rewards","Reward",100) is None
        assert voucher_issuers({"Rewards":[{"Faction":"Mongrels","Reward":99}]},"Rewards","Reward",100) is None
        assert voucher_issuers({"Faction":"Mongrels"},"Factions","Amount",300)==[{"faction":"Mongrels","amount":300}]
        assert batch["events"][3]["carrierId"]=="123456"
        hud.publish(current())
        assert hud_request("/v1/events?after=4&wait=0")[1]["events"]==[]
        assert hud_request("/v1/events?after=5&wait=0")[0]==400
        assert hud_request("/v1/events?after=bad&wait=0")[0]==400
        # Status.json is fresh and scoped after LoadGame/Loadout.
        dash_time=datetime.now(timezone.utc)
        status={"event":"Status","timestamp":dash_time.isoformat(),"Flags":(1<<24)|(1<<3),
                "Flags2":0,"Fuel":{"FuelMain":20,"FuelReservoir":.4},"Cargo":0,
                "Pips":[4,2,6],"Destination":{"Name":"Port","System":123,"Body":4},
                "private":"DO NOT SEND"}
        (directory/"Status.json").write_text(json.dumps(status),encoding="utf-8")
        sample=current()
        hud.publish(sample)
        state=hud_request()[1]
        assert state["status"]["fuelMain"]==20 and state["status"]["fuelReserve"]==.4
        assert state["status"]["pips"]==[2.,1.,3.] and state["ship"]["shieldsUp"]
        assert state["status"]["destination"]["systemAddress"]=="123"
        assert state["status"]["commanderVerified"] is False and "DO NOT SEND" not in json.dumps(state)
        assert dashboard_projection(sample,state["ship"],state["cargo"],now=dash_time+timedelta(seconds=31)) is None
        # Independent jump estimate requires matched cargo and known model.
        sample["inventory"]["ship"]["jumpModel"]={"optimalMass":500,"maxFuelPerJump":5,
            "ratingConstant":12,"powerConstant":2.15,"guardianBoost":0}
        hud.publish(sample)
        state=hud_request()[1]
        assert state["ship"]["currentMass"]==220.4 and state["ship"]["currentJumpRange"]>0
        sample["dashboard"]["cargo"]=1
        hud.publish(sample)
        assert "currentJumpRange" not in hud_request()[1]["ship"]
        # A new hull cannot inherit the earlier dashboard or target.
        add("ShipTargeted",TargetLocked=True,Ship="Other contact")
        hud.publish(current())
        assert hud_request()[1]["target"]["ship"]=="Other contact"
        add("ShipyardSwap")
        hud.publish(current())
        assert hud_request()[1]["status"] is None and hud_request()[1]["target"] is None
        add("FSDJump",StarSystem="Other",SystemAddress=456,StarPos=[1,2,3])
        hud.publish(current())
        assert hud_request()[1]["journalSystem"] is None
        assert hud_request()[1]["journalFacilities"]==[]
        add("FSDJump",StarSystem="Diaba",SystemAddress=123,StarPos=[0,0,0],
            SystemSecurity_Localised="Low",Factions=[{"Name":"Mongrels","Influence":.5}])
        hud.publish(current())
        assert hud_request()[1]["journalSystem"]["securityLocalized"]=="Low"
        assert hud_request()[1]["journalSystem"]["factions"][0]["influence"]==50
        # A journal gap invalidates the stream.
        with journal.open("a",encoding="utf-8") as stream:
            stream.write("invalid json\n")
        hud.publish(current())
        assert hud_request()[0]==503
        assert hud_request("/v1/events?after=4&wait=0")[0]==503
    finally:
        hud.close()
print("Actual journal-to-HUD event delivery, carrier ownership, dashboard and fuel fixtures passed")


# Website feed compatibility: owner verification, exact existing HUD schema,
# no route activation or unknown fields, and bounded background refresh.
from hud_website_feed import project_hud_feed,fetch_hud_feed,HudFeedWorker
from website_identity import PATH
from website_feed import FEED
from copy import deepcopy

now=datetime.now(timezone.utc)
data={"ok":True,"generatedAt":now.isoformat(),
      "viewer":{"userId":"owner","commander":"Synthetic","spokenName":"Pilot","access":"member","private":"DO NOT SEND"},
      "mission":{"orderCount":1,"attentionCount":0,"orders":[{"id":"order","system":"Diaba","task":"Trade",
          "progress":{"coverageState":"complete","observedAt":now.isoformat(),"current":10,"target":20,"percent":50,"unit":"M Cr"}}],"attention":[]},
      "trade":{"activeCount":1,"routes":[{"id":"route","title":"Cargo","legs":[{"index":1,"commodity":"Steel","profitPerTon":100}]}]},
      "scout":{"summary":{"available":1},"jobs":[{"system":"Diaba","coords":[1,2,3],"rewardMillions":1}]},
      "carriers":[{"id":"fc","name":"Test Carrier","callsign":"ABC-123","marketId":"123456","relationship":"owner"}],
      "carrierDialogue":{"fc":{"carrierId":"fc","settings":{"ambientEnabled":True},
          "voicePreferences":{"roles":{"atc":{"voiceProvider":"system","voiceId":"test"}}},
          "lines":[{"id":"line","text":"Welcome aboard","category":"docking.docked","audience":"all","weight":6,"enabled":True}]}},
      "alerts":[{"id":"alert","type":"orders","title":"New orders","acknowledged":False}],
      "navigationRoute":{"waypoints":[{"system":"Do not activate"}]},"secret":"DO NOT SEND"}
status,feed=project_hud_feed(data,"owner","Synthetic",now=now)
assert status=="ok"
assert feed["mission"]["orders"][0]["progress"]["percent"]==50
assert feed["trade"]["routes"][0]["legs"][0]["profitPerTon"]==100
assert feed["scout"]["jobs"][0]["coords"]==[1,2,3]
assert feed["carriers"][0]["marketId"]=="123456"
assert feed["carrierDialogue"]["fc"]["lines"][0]["text"]=="Welcome aboard"
assert feed["alerts"][0]["acknowledged"] is False
assert "navigationRoute" not in feed and "userId" not in feed["viewer"]
assert "DO NOT SEND" not in json.dumps(feed)
assert project_hud_feed(data,"other","Synthetic",now=now)[1] is None
assert project_hud_feed(data,"owner","Other",now=now)[1] is None
assert project_hud_feed(data,"owner","Synthetic",now=now+timedelta(minutes=6))[1] is None
malformed=deepcopy(data)
malformed["trade"]["routes"][0]["legs"]="invalid"
assert project_hud_feed(malformed,"owner","Synthetic",now=now)[1] is None
store=Mock()
store.return_value.load.return_value=("mscout_"+"x"*43,"loaded")
with patch("hud_website_feed._get",side_effect=[({"status":"ok"},{"ownerId":"owner","commander":"Synthetic"}),({"status":"ok"},data)]) as get:
    assert fetch_hud_feed(Path("."),"Synthetic",store_factory=store)[0]=="ok"
    assert [call.args[1] for call in get.call_args_list]==[PATH,FEED]
with patch("hud_website_feed._get",return_value=({"status":"ok"},{"ownerId":"owner","commander":"Other"})) as get:
    assert fetch_hud_feed(Path("."),"Synthetic",store_factory=store)==("commander_mismatch",None)
    assert get.call_count==1
store.return_value.load.return_value=(None,"missing")
with patch("hud_website_feed._get") as get:
    assert fetch_hud_feed(Path("."),"Synthetic",store_factory=store)==("credential_missing",None)
    get.assert_not_called()

clock=[100.]
fetch=Mock(return_value=("ok",feed))
worker=HudFeedWorker(Path("."),fetcher=fetch,clock=lambda:clock[0])
try:
    worker.tick(None)
    fetch.assert_not_called()
    worker.tick(("session","Synthetic"))
    worker.future.result(timeout=4)
    worker.tick(("session","Synthetic"))
    assert worker.view(now=now)[0]==feed and worker.view(now=now)[1]["ok"]
    worker.tick(("session","Synthetic"))
    assert fetch.call_count==1
    assert worker.view(now=now+timedelta(minutes=6))[0] is None
    worker.tick(None)
    assert worker.view()[0] is None
    assert fetch.call_count==1
    # A completed old-owner request must not be applied after scope changes.
    worker.tick(("session","Synthetic"))
    worker.future.result(timeout=4)
    worker.tick(("new","Other"))
    assert worker.view()[0] is None
finally:
    worker.close()

# Wire the feed into the actual local state response, with no network fixture.
hud=HudBridge(port=0,preferences_root=Path("."))
hud.feed_worker.fetcher=Mock(return_value=("ok",feed))
url=hud.start()
try:
    sample={"status":"observed","unread":False,"hudCompatibilityReady":True,
        "observation":{"commander":"Synthetic","system":"Diaba","timestamp":now.isoformat()},
        "navigationObservation":{"system":{"name":"Diaba","address":"123","coordinates":[1,2,3],
            "source":"Location","observedAt":now.isoformat()}}}
    hud.publish(sample)
    hud.feed_worker.future.result(timeout=4)
    hud.publish(sample)
    state=hud_request()[1]
    assert state["siteFeedStatus"]["ok"] and state["siteFeed"]["mission"]["orders"][0]["id"]=="order"
    assert "siteFeed" in state["supportedCapabilities"] and state["navigation"] is None
    assert hud_request("/v1/site-feed/ack",method="POST")[0]==501
    from hashlib import sha256
    authority=sha256(("mscout_"+"x"*43).encode("ascii")).hexdigest()
    hud.alert_writer=Mock(return_value={"ok":True,"acknowledged":["alert"],"acknowledgedAt":now.isoformat()})
    def alert_request(body,headers=None):
        request=Request(url+"/v1/site-feed/ack",data=json.dumps(body).encode(),
            headers={"Content-Type":"application/json",**(headers or {})},method="POST")
        try:
            with opener.open(request,timeout=5) as response:
                return response.status,json.load(response)
        except HTTPError as exc:
            return exc.code,json.load(exc)
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True):
        hud.publish(sample,mining_authority=authority)
        assert hud_request()[1]["missionSyncStatus"]["writeEnabled"]
        assert alert_request({"action":"ack","alertId":"missing"})[1]["error"]=="alert_not_current"
        assert alert_request({"action":"ack","alertId":"alert"},{"Origin":"https://example.com"})[0]==403
        hud.alert_writer.assert_not_called()
        assert alert_request({"action":"ack","alertId":"alert"})[1]["ok"]
        assert hud.alert_writer.call_args.args[1:4]==(["alert"],"Synthetic",authority)
        assert authority not in json.dumps(hud_request()[1])
        hud.invalidate_route_authority()
        assert alert_request({"action":"ack","alertId":"alert"})[0]==501
        hud.publish(sample)
        assert not hud_request()[1]["missionSyncStatus"]["writeEnabled"]
    hud.publish({**sample,"hudCompatibilityReady":False})
    assert hud_request()[0]==503
finally:
    hud.close()
print("Standalone website feed owner isolation, compatible projections, pacing and local integration passed")

# Alert acknowledgements use only the current owner's freshly authenticated
# feed, one fixed endpoint, and a confirmed receipt. No live network.
from hud_alerts import acknowledge,normalize
assert normalize({"action":"ack-all","alertIds":["alert","alert"]})==["alert"]
assert normalize({"action":"ack","alertId":"alert","token":"bad"}) is None
assert normalize({"action":"ack","alertId":"x"*501}) is None
token="mscout_"+"x"*43
store.return_value.load.return_value=(token,"loaded")
factory=Mock()
conn=factory.return_value
reply=conn.getresponse.return_value
reply.status=200
reply.getheader.return_value="application/json"
reply.read.return_value=json.dumps({"ok":True,"acknowledged":["alert"],"acknowledgedAt":now.isoformat()}).encode()
auth=({"status":"ok"},{"ownerId":"owner","commander":"Synthetic"})
with patch("hud_alerts._get",side_effect=[auth,({"status":"ok"},data)]):
    assert acknowledge(Path("."),["alert"],"Synthetic",authority,guard=lambda:True,
        store_factory=store,connection_factory=factory)["error"]=="alert_reporting_handoff_required"
    factory.assert_not_called()
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True):
        assert acknowledge(Path("."),["alert"],"Synthetic",authority,guard=lambda:True,
            store_factory=store,connection_factory=factory)["ok"]
        assert conn.request.call_args.args==("POST",FEED)
        assert json.loads(conn.request.call_args.kwargs["body"])=={"action":"ack","alertId":"alert"}
with patch("live_reporting.LIVE_RELEASE_ENABLED",True):
    with patch("hud_alerts._get",side_effect=[auth,({"status":"ok"},data)]):
        assert acknowledge(Path("."),["not-current"],"Synthetic",authority,guard=lambda:True,
            store_factory=store,connection_factory=factory)["error"]=="alert_not_current"
    with patch("hud_alerts._get",side_effect=[auth,({"status":"ok"},data)]):
        reply.read.side_effect=OSError("receipt lost")
        assert acknowledge(Path("."),["alert"],"Synthetic",authority,guard=lambda:True,
            store_factory=store,connection_factory=factory)["error"]=="alert_outcome_unknown"
    assert conn.request.call_count==2
print("Standalone alert acknowledgement explicit ownership and no automatic retry passed")


# Independent missions, read-only cross-PC restore and exact local cargo allocation.
from mission_observation import CargoMissions,MissionIntelligence,merged_requirements,cargo_needs
from hud_website_feed import fetch_mission_requirements,MISSION_SYNC_PATH
from report_delivery import prepare,classify
from urllib.parse import urlencode
now=datetime.now(timezone.utc)
def mission_event(kind,**kw):
    return {"event":kind,"timestamp":now.isoformat(),**kw}
m=CargoMissions()
m.observe(mission_event("LoadGame"))
m.observe(mission_event("MissionAccepted",MissionID=1,Name="Mission_Collect",
    LocalisedName="Collect Gold",Commodity="Gold",Count=100,Faction="Mongrels"))
m.observe(mission_event("Missions",Active=[{"MissionID":1},{"MissionID":2}]))
local=m.view()
other={**local["rows"][0],"missionId":2,"faction":"Other","count":50}
unrelated={**other,"missionId":3}
requirements=merged_requirements(local,[other,unrelated])
assert {r["missionId"] for r in requirements}=={1,2}
allocation=cargo_needs(requirements,[{"name":"gold","count":60,"missionId":1},
    {"name":"gold","count":50},{"name":"gold","count":20,"stolen":20},
    {"name":"gold","count":20,"missionId":3}])
assert [(r["faction"],r["inHold"],r["stillNeeded"]) for r in allocation]==[("Mongrels",100,0),("Other",10,40)]
priority=cargo_needs(requirements,[{"name":"gold","count":60,"missionId":1},
    {"name":"gold","count":50},{"name":"gold","count":20,"stolen":20},
    {"name":"gold","count":20,"missionId":3}],"Other")
assert [(r["faction"],r["inHold"],r["stillNeeded"]) for r in priority]==[("Other",50,0),("Mongrels",60,40)]
assert priority[0]["nextRun"] and priority[1]["missionReservedInHold"]==60
m.restore([other,unrelated])
assert set(m.rows)=={"1","2"}
e=mission_event("CargoDepot",MissionID=2,TotalItemsToDeliver=50,ItemsDelivered=25)
m.observe(e)
op=m.operation(e,"Synthetic")
route,raw=prepare("mission_sync",op)
assert route=="mission_sync" and json.loads(raw)["operations"][0]["mission"]["delivered"]==25
assert classify("mission_sync",op,200,b'{"ok":true,"accepted":1,"changed":true}').outcome=="simulated"
assert classify("mission_sync",op,200,b'{"ok":true,"accepted":true,"changed":true}').outcome=="review"
close=mission_event("MissionCompleted",MissionID=2)
m.observe(close)
assert m.operation(close,"Synthetic")["operation"]["kind"]=="closed"
assert [r["missionId"] for r in merged_requirements(m.view(),[other])]==[1]
m.observe(mission_event("Missions",Active=[{"MissionID":None}]))
assert m.view()["activeIds"] is None
assert all(r["missionId"]==1 for r in merged_requirements(m.view(),[other]))
ledger=MissionIntelligence()
ledger.observe("Synthetic",mission_event("MissionAccepted",MissionID=2**63+1,Name="Courier"),"Diaba","Port")
assert ledger.snapshot(now.timestamp())["active"][0]["id"]==str(2**63+1)
# On-foot mission identity uses explicit settlement or machine name evidence,
# never a localized title, and exact tagged stock matches the full-width ID.
from odyssey_inventory import OdysseyInventory
foot_ledger=MissionIntelligence()
mid=2**63+17
foot_ledger.observe("Synthetic",mission_event("LoadGame"))
foot_ledger.observe("Synthetic",mission_event("MissionAccepted",MissionID=mid,Name="Mission_OnFoot_Collect",LocalisedName="Recover specimen",
    DestinationSystem="Diaba",DestinationSettlement="Fixture Research",Target="Specimen",KillCount=3,Expiry=(now-timedelta(minutes=1)).isoformat()))
foot_ledger.observe("Synthetic",mission_event("MissionAccepted",MissionID=mid+1,Name="Mission_Delivery",LocalisedName="On foot delivery",DestinationStation="Settlement named station"))
foot_ledger.observe("Synthetic",mission_event("Missions",Active=[{"MissionID":mid,"Name":"Mission_OnFoot_Collect"},{"MissionID":mid+1}]))
stock=OdysseyInventory();stock.observe(mission_event("LoadGame"),"Synthetic")
stock.observe(mission_event("Backpack",Components=[],Items=[{"Name":"buildingschematic","Count":2,"MissionID":mid},{"Name":"buildingschematic","Count":9,"MissionID":mid+1}],Data=[],Consumables=[]),"Synthetic")
projected=foot_ledger.foot_view(now.timestamp(),"Diaba",backpack=stock.backpack,load_at=now.timestamp())
assert projected["activeCount"]==1 and projected["otherCount"]==1 and projected["fullBoard"]
assert projected["rows"][0]["name"]=="Recover specimen" and projected["rows"][0]["destinationSettlement"]=="Fixture Research"
assert projected["rows"][0]["taggedCarried"]==2 and projected["rows"][0]["targetCount"]==3
assert str(mid) not in json.dumps(projected) and str(mid+1) not in json.dumps(projected)
assert foot_ledger.foot_view(now.timestamp(),"Diaba",load_at=now.timestamp())["rows"][0].get("taggedCarried") is None
stock.backpack.review()
assert "taggedCarried" not in foot_ledger.foot_view(now.timestamp(),"Diaba",backpack=stock.backpack,load_at=now.timestamp())["rows"][0]
foot_ledger.observe("Synthetic",mission_event("MissionRedirected",MissionID=mid,NewDestinationSystem="Other"))
row=foot_ledger.foot_view(now.timestamp(),"Diaba",load_at=now.timestamp())["rows"][0]
assert row["destinationSystem"]=="Other" and "destinationSettlement" not in row
foot_ledger.observe("Synthetic",mission_event("MissionCompleted",MissionID=mid))
v=foot_ledger.foot_view(now.timestamp(),"Diaba",load_at=now.timestamp())
assert v["activeCount"]==0 and v["latestOutcome"]["outcome"]=="MissionCompleted"
foot_ledger.observe("Synthetic",mission_event("Missions",Active=[{"MissionID":None}]))
assert not foot_ledger.foot_view(now.timestamp(),"Diaba",load_at=now.timestamp())["fullBoard"]
foot_ledger.observe("Synthetic",mission_event("LoadGame"))
assert foot_ledger.foot_view(now.timestamp(),"Diaba",load_at=now.timestamp())=={"state":"WAITING"}
print("On-foot mission ledger: explicit identity, localized title, full-width private tagged stock, redirect, outcome, partial board and load reset passed")
store=Mock()
store.return_value.load.return_value=("mscout_"+"x"*43,"loaded")
with patch("hud_website_feed._get",side_effect=[({"status":"ok"},{"ownerId":"owner","commander":"Synthetic"}),
    ({"status":"ok"},{"ok":True,"version":1,"missions":[other]})]) as get:
    status,remote=fetch_mission_requirements(Path("."),"Synthetic",store_factory=store)
    assert status=="ok" and remote["missions"][0]["missionId"]==2 and remote["ownerKey"]
    assert get.call_args_list[1].args[1]==MISSION_SYNC_PATH+"?"+urlencode({"commander":"Synthetic"})
with patch("hud_website_feed._get",return_value=({"status":"ok"},{"ownerId":"owner","commander":"Other"})) as get:
    assert fetch_mission_requirements(Path("."),"Synthetic",store_factory=store)==("commander_mismatch",None)
    assert get.call_count==1
# Same-cycle feed + mission reads share one identity check only. Each
# protected endpoint is still requested and validates its own response.
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from hud_website_feed import WebsiteReadBatch
mission_path=MISSION_SYNC_PATH+"?"+urlencode({"commander":"Synthetic"})
store.reset_mock()
def batch_get(token,path,limit,**kwargs):
    if path==PATH:return auth
    if path==FEED:return {"status":"ok"},data
    if path==mission_path:return {"status":"ok"},{"ok":True,"version":1,"missions":[other]}
    raise AssertionError(path)
with patch("hud_website_feed._get",side_effect=batch_get) as get:
    batch=WebsiteReadBatch(Path("."),"Synthetic",store_factory=store)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first=pool.submit(fetch_hud_feed,Path("."),"Synthetic",batch=batch)
        second=pool.submit(fetch_mission_requirements,Path("."),"Synthetic",batch=batch)
        assert first.result(timeout=4)[0]==second.result(timeout=4)[0]=="ok"
    assert sorted(c.args[1] for c in get.call_args_list)==sorted([PATH,FEED,mission_path])
    assert store.return_value.load.call_count==1
    assert fetch_hud_feed(Path("."),"Other",batch=batch)==("commander_mismatch",None)
    assert get.call_count==3
    # Deliberately separate cycles reauthenticate (no TTL or cross-cycle cache).
    assert fetch_hud_feed(Path("."),"Synthetic",store_factory=store)[0]=="ok"
    assert get.call_count==5 and store.return_value.load.call_count==2
with patch("hud_website_feed._get",return_value=({"status":"invalid_or_revoked"},None)) as get:
    batch=WebsiteReadBatch(Path("."),"Synthetic",store_factory=store)
    assert fetch_hud_feed(Path("."),"Synthetic",batch=batch)==("invalid_or_revoked",None)
    assert fetch_mission_requirements(Path("."),"Synthetic",batch=batch)==("invalid_or_revoked",None)
    assert [c.args[1] for c in get.call_args_list]==[PATH]
def mixed_get(token,path,limit,**kwargs):
    if path==mission_path:return {"status":"website_unavailable"},None
    return batch_get(token,path,limit,**kwargs)
with patch("hud_website_feed._get",side_effect=mixed_get):
    batch=WebsiteReadBatch(Path("."),"Synthetic",store_factory=store)
    assert fetch_hud_feed(Path("."),"Synthetic",batch=batch)[0]=="ok"
    assert fetch_mission_requirements(Path("."),"Synthetic",batch=batch)==("website_unavailable",None)

# Stale futures cannot populate either cache after credential changes, even
# if the game session/commander remains the same. Read-success time isn't a
# failed request timestamp.
clock=[100.]
gate=Event()
worker=HudFeedWorker(Path("."),fetcher=lambda root,commander:(gate.wait(4),("ok",feed))[1],clock=lambda:clock[0])
try:
    worker.tick(("session","Synthetic","old"))
    assert worker.view()[1]["refreshing"] and not worker.view()[1]["ok"]
    old=worker.future
    worker.tick(("session","Synthetic","new"))
    gate.set()
    old.result(timeout=4)
    worker.fetcher=Mock(return_value=("credential_missing",None))
    worker.tick(("session","Synthetic","new"))
    assert worker.view()[0] is None and worker.view()[1]["updatedAt"] is None
    worker.future.result(timeout=4)
    worker.tick(("session","Synthetic","new"))
    assert worker.view()[1]["error"]=="credential_missing" and worker.view()[1]["updatedAt"] is None
finally:
    gate.set()
    worker.close()
print("Website integration: same-cycle reads 4 to 3 requests, fresh next-cycle identity, endpoint isolation and old-credential result rejection passed")

# Actual journal->HUD projection (no network or remote cargo inventory).
with TemporaryDirectory() as tmp:
    directory=Path(tmp)
    journal=directory/"Journal.2026-12-13T100000.01.log"
    for kind,extra in [
        ("Fileheader",{"gameversion":"4.0","part":1}),
        ("LoadGame",{"Commander":"Synthetic","GameMode":"Solo","Ship":"sidewinder","ShipID":1}),
        ("Loadout",{"Ship":"sidewinder","ShipID":1,"CargoCapacity":100}),
        ("Location",{"StarSystem":"Diaba","SystemAddress":123}),
        ("MissionAccepted",{"MissionID":1,"Commodity":"Gold","Count":100,"Faction":"Mongrels"}),
        ("Missions",{"Active":[{"MissionID":1},{"MissionID":2}]})]:
        with journal.open("a",encoding="utf-8") as stream:
            stream.write(json.dumps(mission_event(kind,**extra))+"\n")
    reader=JournalReader(directory,shadow_surveyor=Shadow())
    reader.poll()
    with journal.open("a",encoding="utf-8") as stream:
        stream.write(json.dumps(mission_event("Cargo",Vessel="Ship",Count=20,
            Inventory=[{"Name":"gold","Count":20,"MissionID":1}]))+"\n")
    _,sample=desktop.Desktop.read(reader,directory)
    assert sample["hudCompatibilityReady"]
    hud=HudBridge(port=0,preferences_root=directory)
    hud.feed_worker.fetcher=Mock(return_value=("credential_missing",None))
    hud.mission_worker.fetcher=Mock(return_value=("ok",remote))
    url=hud.start()
    try:
        hud.publish(sample)
        hud.mission_worker.future.result(timeout=4)
        hud.publish(sample)
        state=hud_request()[1]
        assert state["cargo"]["used"]==20
        assert len(state["cargo"]["missionNeeds"])==2
        assert "cargoPriority" in state["supportedCapabilities"]
        assert state["cargo"]["availableFactions"]==["Mongrels","Other"]
        def priority_request(faction,headers=None):
            request=Request(url+"/v1/cargo-priority",data=json.dumps({"faction":faction}).encode(),
                headers={"Content-Type":"application/json",**(headers or {})},method="POST")
            try:
                with opener.open(request,timeout=5) as response:
                    return response.status,json.load(response)
            except HTTPError as exc:
                return exc.code,json.load(exc)
        assert priority_request("Missing")[0]==409
        assert priority_request("Other",{"Origin":"https://example.com"})[0]==403
        code,result=priority_request("other")
        assert code==200 and result["cargo"]["priorityFaction"]=="Other"
        hud.publish(sample)
        assert hud_request()[1]["cargo"]["priorityFaction"]=="Other"
        assert priority_request("auto")[1]["cargo"]["priorityMode"]=="auto"
        assert priority_request("Other")[0]==200
        assert state["missionSyncStatus"]["ok"] and not state["missionSyncStatus"]["writeEnabled"]
        assert "ownerKey" not in json.dumps(state)
        assert state["missionIntelligence"]["fullBoard"]
        restored=hud.mission_restore()
        assert restored["epoch"]==sample["hudObservation"]["epoch"]
        assert restored["commander"]=="Synthetic"
        assert restored["missions"][0]["missionId"]==2
        # Simulate atomic replacement of the protected credential; no DPAPI
        # decrypt or real token is necessary for a cache-scope test.
        from website_credentials import CredentialStore
        credentials=CredentialStore(directory)
        old_revision=credentials.revision()
        credentials.path.write_bytes(b"synthetic-protected-token")
        assert credentials.revision()!=old_revision and hud.mission_restore() is None
        hud.publish(sample)
        changed=hud_request()[1]
        assert not changed["missionSyncStatus"]["ok"] and changed["siteFeed"] is None
        assert len(changed["cargo"]["missionNeeds"])==1
        assert "synthetic-protected-token" not in json.dumps(changed)
        hud.mission_worker.future.result(timeout=4)
        hud.publish(sample)
        assert hud.mission_restore() is not None
        credentials.remove()
        assert hud.mission_restore() is None
        hud.publish(sample)
        assert not hud_request()[1]["missionSyncStatus"]["ok"]
        hud.publish(None)
        assert priority_request("Other")[0]==409
        hud.publish(sample)
        assert hud_request()[1]["cargo"]["priorityMode"]=="auto"
    finally:
        hud.close()
print("Standalone mission ledger, active-ID restore, cargo allocation, gated write contract and HUD integration passed")


# Existing Raven cart and local control protocol through the standalone bridge.
from raven_runtime import core_module,fetch as fetch_raven,read_settings
module=core_module()
now=datetime.now(timezone.utc)
data={"projects":[{"id":"build-1","name":"Port One","buildType":"Coriolis","system":"Diaba",
    "marketId":"42","complete":False,"need":{"steel":100},"maxNeed":250,"carriers":["123456"]},
    {"id":"build-2","name":"Port Two","buildType":"Outpost","system":"Diaba",
    "marketId":"43","complete":False,"need":{"steel":50},"carriers":["123456"]}],
    "primary":"","hidden":[],"stocks":{"123456":{"steel":40}},"updatedAt":now.isoformat()}
with TemporaryDirectory() as tmp:
    directory=Path(tmp)
    # Shared adapter performs only public reads in this preview.
    calls=[]
    def request(self,path,method="GET",body=None,missing=None):
        calls.append((path,method,body))
        if path.endswith("/active"):
            return [{"buildId":"build-1","buildName":"Port One","buildType":"Coriolis","systemName":"Diaba",
                "marketId":42,"complete":False,"commodities":{"steel":100},"maxNeed":250,"linkedFC":[{"marketId":123456}]}]
        if path.endswith("/primary"):
            return "build-1"
        if path.endswith("/hiddenIDs"):
            return []
        if path=="/api/fc/123456":
            return {"marketId":123456,"cargo":{"steel":40}}
        raise AssertionError("unexpected Raven read")
    with patch.object(module.RavenClient,"request",request):
        status,result=fetch_raven(directory,"Synthetic",module=module)
        assert status=="ok" and not result["offline"]
        assert result["snapshot"]["projects"][0]["maxNeed"]==250
        assert not any(path.endswith("/stats") for path,_,_ in calls)
        assert all(method=="GET" and body is None for _,method,body in calls)
    # Browser-reachable public endpoints may still fail in the installed
    # runtime. Preserve the stage and sanitized reason, not exception data.
    with patch.object(module.RavenClient,"request",side_effect=module.RavenSyncError("Network or TLS connection failed")):
        status,result=fetch_raven(directory,"Synthetic",module=module)
        assert status=="ok" and result["offline"]
        assert result["readError"]=="Raven unavailable: Active projects: Network or TLS connection failed"
        assert fetch_raven(directory,"Other",module=module)==(
            "Raven unavailable: Active projects: Network or TLS connection failed",None)
    def primary_error(self,path,method="GET",body=None,missing=None):
        if path.endswith("/primary"):
            raise module.RavenSyncError("HTTP 503")
        return request(self,path,method,body,missing)
    with patch.object(module.RavenClient,"request",primary_error):
        assert fetch_raven(directory,"Other",module=module)==(
            "Raven unavailable: Primary project: HTTP 503",None)
    with patch.object(module.RavenClient,"request",side_effect=module.RavenSyncError("private credential or URL")):
        assert fetch_raven(directory,"Other",module=module)==(
            "Raven unavailable: unexpected read failure",None)
    with patch.object(module.RavenClient,"request",request),patch.object(
            module,"_offline_requirements",side_effect=ValueError("invalid_offline_need")):
        assert fetch_raven(directory,"Other",module=module)==(
            "Raven unavailable: requirements validation — invalid material quantities or identifiers",None)
    def no_primary(self,path,method="GET",body=None,missing=None):
        return "" if path.endswith("/primary") else request(self,path,method,body,missing)
    with patch.object(module.RavenClient,"request",no_primary):
        status,result=fetch_raven(directory,"Other",module=module)
        assert status=="ok" and result["snapshot"]["primary"]==""

    # Live owner observed two active Raven projects with blank systemName.
    # Keep their construction requirements available, including offline,
    # without treating unknown locations as delivery destinations.
    def incomplete_metadata(self,path,method="GET",body=None,missing=None):
        if path.endswith("/active"):
            return request(self,path,method,body,missing)+[
                {"buildId":"unlocated-one","buildName":"Unlocated One","buildType":"Outpost",
                 "systemName":"","marketId":99,"complete":False,"commodities":{"steel":12}},
                {"buildId":"unlocated-two","buildName":"Unlocated Two","buildType":"Outpost",
                 "marketId":100,"complete":False,"commodities":{"steel":7}}]
        return "" if path.endswith("/primary") else request(self,path,method,body,missing)
    with patch.object(module.RavenClient,"request",incomplete_metadata):
        status,result=fetch_raven(directory,"MissingSystem",module=module)
        assert status=="ok" and not result["offline"]
        snapshot=result["snapshot"]
        assert [p["system"] for p in snapshot["projects"]]==["Diaba","",""]
        cart=module.cart_view(snapshot,None)
        assert len(cart["availableProjects"])==3 and cart["remaining"]==119
        cached=module.load_offline_requirements("MissingSystem",path=directory/"raven-requirements.json")
        assert cached is not None and module.offline_cart_view(cached,None)["remaining"]==119
        assert not module.matches_construction_dock(snapshot["projects"],99,"Diaba")
        contribution={"event":"ColonisationContribution","MarketID":99,
                      "Contributions":[{"Name":"Steel","Amount":1}]}
        assert module.reporting_request(snapshot["projects"],"MissingSystem",99,"Diaba",contribution,
                                        require_system=True) is None
        assert module.preview_live_event(snapshot,"MissingSystem",99,"Diaba",contribution,
                                         require_system=True) is snapshot
        assert module.report_verification_target(snapshot,snapshot,"MissingSystem",99,"Diaba",contribution,
                                                 require_system=True) is None
        # A different known project remains reportable; an additional
        # unknown-system project on its market must make it ambiguous.
        known={**contribution,"MarketID":42}
        assert module.reporting_request(snapshot["projects"],"MissingSystem",42,"Diaba",known,
                                        require_system=True) is not None
        ambiguous=snapshot["projects"]+[{**snapshot["projects"][1],"marketId":"42"}]
        assert module.reporting_request(ambiguous,"MissingSystem",42,"Diaba",known,
                                        require_system=True) is None
        # Preserve the legacy opt-in market-only matching contract, while
        # the standalone caller always requests the stricter guard.
        assert module.reporting_request(snapshot["projects"],"MissingSystem",99,"Diaba",contribution) is not None
        calls.clear()
        ledger=directory/"unknown-system-reporting.sqlite3"
        assert module.report_live_event(module.RavenClient("test-only"),"MissingSystem",99,"Diaba",
                                        contribution,ledger,require_system=True)=="ignored"
        assert calls and all(method=="GET" and body is None for _,method,body in calls)
        assert not ledger.exists()
        # The exception is limited to missing system metadata. Required
        # project IDs and quantity validation still fail closed.
        for field,value in (("id",""),("need",{"steel":-1}),("system","x"*141)):
            invalid={**snapshot,"projects":[{**snapshot["projects"][0],field:value}]}
            try:
                module._offline_requirements(invalid)
                raise AssertionError("Invalid requirements accepted")
            except ValueError:
                pass

    hud=HudBridge(port=0,preferences_root=directory,raven_enabled=True)
    hud.feed_worker.fetcher=Mock(return_value=("credential_missing",None))
    hud.raven.worker.fetcher=Mock(return_value=("ok",{"generatedAt":now.isoformat(),"snapshot":data,"offline":False}))
    url=hud.start()
    try:
        sample={"status":"observed","unread":False,"hudCompatibilityReady":True,
            "observation":{"commander":"Synthetic","system":"Diaba","timestamp":now.isoformat()},
            "navigationObservation":{"system":{"name":"Diaba","address":"123","coordinates":[1,2,3],
                "source":"Location","observedAt":now.isoformat()}},
            "inventory":{"ship":{"ShipName":"Test","type":"sidewinder","shipId":42,"CargoCapacity":100,"timestamp":now.isoformat()},
                "cargo":{"count":30,"timestamp":now.isoformat(),"source":"journal","items":[
                    {"name":"steel","count":20},{"name":"steel","count":10,"missionId":1}]}},
            "hudObservation":{"epoch":"epoch","latest":0,"events":[],"station":{"name":"Port One",
                "marketId":"42","timestamp":now.isoformat()}}}
        hud.publish(sample)
        hud.raven.worker.future.result(timeout=4)
        hud.publish(sample)
        state=hud_request()[1]
        raven=state["colonization"]
        assert raven["connected"] and not raven["reportingEnabled"]
        assert raven["remaining"]==150 and raven["toCollect"]==90
        assert raven["projects"][0]["completionPct"]==60
        assert "completionPct" not in raven["projects"][1]
        assert raven["targetRequirementsState"]=="current"
        assert len(raven["targetProjects"])==2
        assert sum(p["remaining"] for p in raven["targetProjects"])==150
        assert raven["targetProjects"][0]["completionPct"]==60
        assert "completionPct" not in raven["targetProjects"][1]
        from raven_runtime import construction_progress
        assert construction_progress({"maxNeed":216030,"need":{"aluminium":38646,"steel":41169,"titanium":4838}})==60
        assert construction_progress({"maxNeed":10,"need":{"steel":11}}) is None
        assert raven["rows"][0]["ship"]==20 and raven["rows"][0]["carrier"]==40
        assert raven["construction"] and raven["autoVisible"]
        # The same sanitized read diagnostic must reach the real HUD bridge,
        # both without a cache and with a distinctly marked offline cache.
        saved_feed,saved_error=hud.raven.worker.feed,hud.raven.worker.error
        reason="Raven unavailable: Active projects: Network or TLS connection failed"
        try:
            hud.raven.worker.feed=None
            hud.raven.worker.error=reason
            assert hud.raven.view()["error"]==reason
            hud.raven.worker.feed={**saved_feed,"offline":True,"readError":reason}
            offline=hud.raven.view()
            assert offline["offlineSnapshot"] and offline["stale"]
            assert reason in offline["error"]
        finally:
            hud.raven.worker.feed,hud.raven.worker.error=saved_feed,saved_error
        # Verify the real runtime with the same market ID but a different
        # system observation; the site match alone must not auto-show the cart.
        saved_system=hud.raven.state["system"]
        hud.raven.state["system"]={**saved_system,"name":"Other system"}
        try:
            mismatched=hud.raven.view()
            assert not mismatched["construction"] and not mismatched["autoVisible"]
        finally:
            hud.raven.state["system"]=saved_system
        def control(body,headers=None):
            req=Request(url+"/v1/colonization/control",data=json.dumps(body).encode(),
                headers={"Content-Type":"application/json",**(headers or {})},method="POST")
            try:
                with opener.open(req,timeout=4) as response:
                    return response.status,json.load(response)
            except HTTPError as exc:
                with exc:
                    return exc.code,json.load(exc)
        header={"X-Mongrel-HUD-Raven-Action":"1"}
        assert control({"action":"settings","mode":"off"})[0]==403
        assert control({"action":"settings","mode":"off"},{**header,"Origin":"https://example.com"})[0]==403
        assert control({"action":"settings","selected":["unknown"]},header)[0]==400
        assert control({"action":"report"},header)[0]==400
        code,reply=control({"action":"settings","source":"manual","selected":["build-2"],"mode":"automatic"},header)
        assert code==200 and reply["colonization"]["remaining"]==50
        assert read_settings(directory,"Synthetic")["selected"]==["build-2"]
        assert read_settings(directory,"Other")["selected"]==[]
        assert control({"action":"refresh"},header)[0]==200
        if hud.raven.worker.future is not None:
            hud.raven.worker.future.result(timeout=4)
        hud.publish(sample)
        assert hud_request()[1]["colonization"]["remaining"]==50
        hud.publish({**sample,"hudCompatibilityReady":False})
        assert control({"action":"refresh"},header)[0]==503
    finally:
        hud.close()
print("Standalone Raven shared adapter, offline requirements, tagged cargo exclusion, scoped local controls and write rejection passed")


# A real new journal contribution updates the cart immediately, using the
# dock captured at the event rather than a later undocked snapshot.
from raven_runtime import RavenRuntime,RavenWriter
from copy import deepcopy
with TemporaryDirectory() as tmp:
    directory=Path(tmp)
    journal=directory/"Journal.2026-12-13T100000.01.log"
    start=datetime.now(timezone.utc)-timedelta(seconds=5)
    def add(kind,when=None,**fields):
        with journal.open("a",encoding="utf-8") as stream:
            stream.write(json.dumps({"event":kind,"timestamp":(when or datetime.now(timezone.utc)).isoformat(),**fields})+"\n")
    add("Fileheader",start,gameversion="4.0",part=1)
    add("LoadGame",start,Commander="Synthetic",GameMode="Solo",Ship="sidewinder",ShipID=42)
    add("Location",start,StarSystem="Diaba",SystemAddress=123,Docked=True,
        StationName="Port One",StationType="Coriolis",MarketID=42)
    add("ColonisationContribution",start,MarketID=42,Contributions=[{"Name":"Steel","Amount":20}])
    reader=JournalReader(directory,shadow_surveyor=Shadow())
    assert reader.poll()["hudObservation"]["ravenLatest"]==0
    add("Cargo",Vessel="Ship",Count=0,Inventory=[])
    _,sample=desktop.Desktop.read(reader,directory)
    assert sample["hudCompatibilityReady"]
    baseline=deepcopy(data)
    baseline["updatedAt"]=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
    cached={"generatedAt":baseline["updatedAt"],"snapshot":baseline,"offline":False}
    hud=HudBridge(port=0,preferences_root=directory,raven_enabled=True)
    hud.feed_worker.fetcher=Mock(return_value=("credential_missing",None))
    hud.raven.worker.fetcher=Mock(return_value=("ok",cached))
    url=hud.start()
    try:
        hud.publish(sample)
        hud.raven.worker.future.result(timeout=4)
        hud.publish(sample)
        assert hud_request()[1]["colonization"]["remaining"]==150
        # Repeated menu opens with no change must keep real quantities and
        # completion visible, not manufacture a provisional delivery.
        for _ in range(2):
            add("ColonisationConstructionDepot",MarketID=42,ConstructionComplete=False,
                ResourcesRequired=[{"Name":"Steel","RequiredAmount":250,"ProvidedAmount":150}])
            _,sample=desktop.Desktop.read(reader,directory)
            hud.publish(sample)
            menu=hud_request()[1]["colonization"]
            assert menu["remaining"]==150 and not menu["deliveryPending"] and not menu["reportError"]
            assert not menu["stale"] and menu["projects"][0]["completionPct"]==60
            assert not hud.raven.targets and hud.raven.preview is None
            if hud.raven.worker.future is not None: hud.raven.worker.future.result(timeout=4)
            hud.publish(sample)
        try:
            hud.activate_raven_reporting("test-only",confirmed=True)
            raise AssertionError("Closed Raven release gate accepted")
        except PermissionError:
            pass
        # A partially written live record must neither publish HUD state nor
        # discard the Raven cursor, and the completed record is processed once.
        same_scope=hud.raven.scope
        cursor=hud.raven.cursor
        writer=Mock()
        hud.raven.writer=writer
        record=(json.dumps({"event":"ColonisationContribution","timestamp":datetime.now(timezone.utc).isoformat(),
            "MarketID":42,"Contributions":[{"Name":"Steel","Amount":20}]})+"\n").encode()
        with journal.open("ab") as stream: stream.write(record[:-5])
        for _ in range(2):
            _,partial=desktop.Desktop.read(reader,directory)
            assert partial["unread"] and partial["liveAppendCatchup"] and not partial["hudCompatibilityReady"]
            hud.publish(partial)
            assert hud.state is None and hud.raven.scope==same_scope and hud.raven.cursor==cursor
            assert hud.raven.writer is writer
            writer.tick.assert_not_called()
        hud.raven.writer=None
        with journal.open("ab") as stream: stream.write(record[-5:])
        add("Undocked",StationName="Port One",MarketID=42,StationType="Coriolis")
        _,sample=desktop.Desktop.read(reader,directory)
        events=[row for row in sample["hudObservation"]["ravenEvents"] if row["entry"]["event"]=="ColonisationContribution"]
        assert len(events)==1 and events[0]["market"]=="42" and events[0]["system"]=="Diaba"
        hud.publish(sample)
        raven=hud_request()[1]["colonization"]
        assert raven["remaining"]==130 and raven["deliveryPending"] and raven["localPreviewOnly"]
        assert raven["targetRequirementsState"]=="last_reported"
        assert sum(p["remaining"] for p in raven["targetProjects"])==150
        assert all("completionPct" not in p for p in raven["targetProjects"])
        assert not raven["reportError"] and not raven["stale"]
        assert not raven["reportingEnabled"] and baseline["projects"][0]["need"]["steel"]==100
        assert "ravenEvents" not in hud_request()[1]
        # Repeated publishing does not subtract the same delivery again.
        hud.publish(sample)
        assert hud_request()[1]["colonization"]["remaining"]==130
        if hud.raven.worker.future is not None:
            hud.raven.worker.future.result(timeout=4)
        hud.publish(sample)
        # Reopening the depot with the already-projected exact requirements
        # during confirmation must not restart the timer or subtract again.
        changed_at=hud.raven.preview_changed_at
        add("Docked",StationName="Port One",StationType="Coriolis",MarketID=42)
        add("ColonisationConstructionDepot",MarketID=42,ConstructionComplete=False,
            ResourcesRequired=[{"Name":"Steel","RequiredAmount":250,"ProvidedAmount":170}])
        add("Undocked",StationName="Port One",MarketID=42,StationType="Coriolis")
        _,sample=desktop.Desktop.read(reader,directory)
        hud.publish(sample)
        assert hud.raven.preview_changed_at==changed_at
        assert hud_request()[1]["colonization"]["remaining"]==130
        if hud.raven.worker.future is not None:
            hud.raven.worker.future.result(timeout=4)
        hud.publish(sample)
        # Expire the speculative cart before the server catches up. The
        # quantities revert to the last authoritative read, but the original
        # expectation survives, so later confirmation clears the warning.
        hud.raven.preview_changed_at=hud.raven.preview_started=hud.raven.clock()-61
        hud.publish(sample)
        expired=hud_request()[1]["colonization"]
        assert expired["remaining"]==150 and not expired["deliveryPending"] and expired["deliveryConfirmationExpired"]
        assert "progress unverified" in expired["reportError"]
        assert hud.raven.targets and hud.raven.writer is None
        hud.publish(sample)
        assert "progress unverified" in hud_request()[1]["colonization"]["reportError"]
        authoritative=deepcopy(baseline)
        authoritative["projects"][0]["need"]["steel"]=80
        authoritative["updatedAt"]=datetime.now(timezone.utc).isoformat()
        hud.raven.worker.fetcher.return_value=("ok",{"generatedAt":authoritative["updatedAt"],
            "snapshot":authoritative,"offline":False})
        hud.raven.worker.next_at=hud.raven.clock()
        hud.publish(sample)
        hud.raven.worker.future.result(timeout=4)
        hud.publish(sample)
        raven=hud_request()[1]["colonization"]
        assert raven["remaining"]==130 and not raven["deliveryPending"]
        assert not raven.get("reportError") and not hud.raven.targets
        assert not raven["reportingEnabled"]
        # Gated writer uses the actual captured context, never replay or retry.
        with patch("raven_runtime.RAVEN_WRITE_RELEASE_ENABLED",True),patch.object(
                hud.raven.module,"report_live_event",return_value="sent") as send:
            # An automatic restore must wait during bridge catch-up, must
            # not arm a different commander, and must preserve review markers.
            from raven_runtime import update_review_path
            marker=update_review_path(directory,"Synthetic")
            marker.parent.mkdir(parents=True,exist_ok=True)
            marker.touch()
            assert hud.resume_raven_reporting("test-only","Synthetic")=="review" and marker.exists()
            marker.unlink()
            assert hud.resume_raven_reporting("test-only","Other")=="scope_changed"
            old_state=hud.state
            hud.state=None
            claim=Mock(return_value=True)
            assert hud.resume_raven_reporting("test-only","Synthetic",claim=claim)=="waiting"
            claim.assert_not_called()
            assert hud.raven.writer is None
            hud.state=old_state
            claim.return_value=False
            assert hud.resume_raven_reporting("test-only","Synthetic",claim=claim)=="storage_failed"
            assert hud.raven.writer is None
            claim.reset_mock()
            claim.return_value=True
            assert hud.resume_raven_reporting("test-only","Synthetic",claim=claim)=="restored"
            claim.assert_called_once_with()
            hud.publish(sample)
            send.assert_not_called()
            add("Docked",StationName="Port One",StationType="Coriolis",MarketID=42)
            send.return_value="ignored"
            add("ColonisationConstructionDepot",MarketID=42,ConstructionComplete=False,
                ResourcesRequired=[{"Name":"Steel","RequiredAmount":250,"ProvidedAmount":170}])
            _,sample=desktop.Desktop.read(reader,directory)
            hud.publish(sample)
            unchanged=hud_request()[1]["colonization"]
            assert unchanged["reportingEnabled"] and not unchanged["reportError"] and not unchanged["deliveryPending"]
            assert hud.raven.writer.future.result(timeout=4)=="ignored"
            hud.publish(sample)
            send.reset_mock()
            send.return_value="sent"
            add("ColonisationContribution",MarketID=42,Contributions=[{"Name":"Steel","Amount":5}])
            _,sample=desktop.Desktop.read(reader,directory)
            hud.publish(sample)
            writer=hud.raven.writer
            assert writer.future.result(timeout=4)=="sent"
            hud.publish(sample)
            assert send.call_count==1 and send.call_args.args[1:4]==("Synthetic","42","Diaba")
            assert send.call_args.kwargs.get("require_system") is True
            send.side_effect=OSError("ambiguous")
            add("ColonisationContribution",MarketID=42,Contributions=[{"Name":"Steel","Amount":5}])
            _,sample=desktop.Desktop.read(reader,directory)
            hud.publish(sample)
            assert writer.future.result(timeout=4)=="uncertain"
            hud.publish(sample)
            assert writer.blocked and not hud_request()[1]["colonization"]["reportingEnabled"]
            hud.publish(sample)
            assert send.call_count==2
            hud.stop_raven_reporting()
    finally:
        hud.close()
print("Standalone Raven delivery preview, captured dock, authoritative reconciliation and gated non-replaying writer passed")


# A clean Elite shutdown may suspend the healthy writer in Scout memory.
# An unverified shutdown, identity/key change or uncertain delivery must not.
for scenario in ("clean","split_header","coalesced","coalesced_delivery","different_commander",
                 "changed_key","unclean","blocked","manual_stop"):
    with TemporaryDirectory() as tmp:
        directory=Path(tmp)
        journal=directory/"Journal.2026-12-13T100000.01.log"
        start=datetime.now(timezone.utc)-timedelta(seconds=5)
        add("Fileheader",start,gameversion="4.0",part=1)
        add("LoadGame",start,Commander="Synthetic",GameMode="Solo",Ship="sidewinder",ShipID=42)
        add("Location",start,StarSystem="Diaba",SystemAddress=123,Docked=True,
            StationName="Port One",StationType="Coriolis",MarketID=42)
        reader=JournalReader(directory,shadow_surveyor=Shadow())
        reader.poll()
        add("Cargo",Vessel="Ship",Count=0,Inventory=[])
        _,sample=desktop.Desktop.read(reader,directory)
        assert sample["hudCompatibilityReady"]
        hud=HudBridge(port=0,preferences_root=directory,raven_enabled=True)
        hud.feed_worker.fetcher=Mock(return_value=("credential_missing",None))
        hud.raven.worker.fetcher=Mock(return_value=("ok",cached))
        url=hud.start()
        try:
            with patch("raven_runtime.RAVEN_WRITE_RELEASE_ENABLED",True),patch.object(
                    hud.raven.module,"report_live_event",return_value="sent") as send,patch(
                    "website_credentials.RavenCredentialStore.load",return_value=("test-only","loaded")) as credential:
                hud.publish(sample)
                hud.activate_raven_reporting("test-only",confirmed=True)
                writer=hud.raven.writer
                old_scope=hud.raven.scope
                if scenario=="blocked":
                    writer.block("Uncertain delivery")
                if scenario in ("coalesced","coalesced_delivery"):
                    if scenario=="coalesced_delivery":
                        add("ColonisationContribution",MarketID=42,Contributions=[{"Name":"Steel","Amount":5}])
                    add("Shutdown")
                elif scenario!="unclean":
                    add("Shutdown")
                    _,sample=desktop.Desktop.read(reader,directory)
                    assert sample["ravenShutdown"]["commander"]=="Synthetic"
                    assert not sample["hudCompatibilityReady"]
                    hud.publish(sample)
                    assert hud.state is None
                    if scenario=="blocked":
                        assert hud.raven.writer is None and update_review_path(directory,"Synthetic").exists()
                    else:
                        assert hud.raven.game_restart and hud.raven.writer is writer
                        assert not hud.raven.view()["reportingEnabled"]
                        hud.publish(sample)
                        assert hud.raven.game_restart and hud.raven.writer is writer
                        if scenario=="manual_stop":
                            hud.stop_raven_reporting()
                            assert hud.raven.writer is None and hud.raven.game_restart is None
                if scenario=="changed_key":
                    credential.return_value=("different-key","loaded")
                journal=directory/"Journal.2026-12-13T100100.01.log"
                if scenario=="split_header":
                    journal.touch()
                    _,sample=desktop.Desktop.read(reader,directory)
                    hud.publish(sample)
                    assert sample["unread"] and hud.raven.game_restart and hud.raven.writer is writer
                    header=(json.dumps({"event":"Fileheader","timestamp":datetime.now(timezone.utc).isoformat(),
                        "gameversion":"4.0","part":1})+"\n").encode()
                    journal.write_bytes(header[:15])
                    _,sample=desktop.Desktop.read(reader,directory)
                    hud.publish(sample)
                    assert sample["unread"] and hud.raven.game_restart and hud.raven.writer is writer
                    with journal.open("ab") as stream:stream.write(header[15:])
                else:
                    add("Fileheader",gameversion="4.0",part=1)
                if scenario in ("coalesced","coalesced_delivery"):
                    _,sample=desktop.Desktop.read(reader,directory)
                    assert sample["unread"] and sample["observation"]["shutdown_observed"]
                    hud.publish(sample)
                    if scenario=="coalesced":
                        assert hud.raven.game_restart and hud.raven.writer is writer
                    else:
                        assert hud.raven.writer is None and update_review_path(directory,"Synthetic").exists()
                add("LoadGame",Commander="Other" if scenario=="different_commander" else "Synthetic",
                    GameMode="Solo",Ship="sidewinder",ShipID=42)
                add("Location",StarSystem="Diaba",SystemAddress=123,Docked=True,
                    StationName="Port One",StationType="Coriolis",MarketID=42)
                # A historical depot event from startup must never be replayed.
                add("ColonisationContribution",MarketID=42,Contributions=[{"Name":"Steel","Amount":5}])
                _,sample=desktop.Desktop.read(reader,directory)
                hud.publish(sample)
                send.assert_not_called()
                add("Cargo",Vessel="Ship",Count=0,Inventory=[])
                _,sample=desktop.Desktop.read(reader,directory)
                assert sample["hudCompatibilityReady"]
                hud.publish(sample)
                send.assert_not_called()
                if scenario in ("clean","split_header","coalesced"):
                    assert hud.raven.writer is writer and hud.raven.game_restart is None
                    assert hud.raven.scope!=old_scope and writer.scope==hud.raven.scope
                    assert hud.raven.view()["reportingEnabled"] and hud.raven.cursor==0
                    add("ColonisationContribution",MarketID=42,Contributions=[{"Name":"Steel","Amount":5}])
                    _,sample=desktop.Desktop.read(reader,directory)
                    hud.publish(sample)
                    assert writer.future.result(timeout=4)=="sent"
                    hud.publish(sample)
                    send.assert_called_once()
                else:
                    assert hud.raven.writer is None and not hud.raven.view()["reportingEnabled"]
                    assert update_review_path(directory,"Synthetic").exists()==(scenario!="manual_stop")
                    send.assert_not_called()
        finally:
            hud.close()
print("Raven clean game restart restores only a drained same-owner writer; unsafe changes never replay a delivery")

# The existing HUD route and Surveyor panels receive qualified observations.
# No clipboard write, remote activation or completion request is made.
from hud_navigation import NavigationRuntime,active_route
from hud_exploration import exploration_state
from exploration_diagnostics import COUNTS

now=datetime.now(timezone.utc)
t0=(now-timedelta(seconds=10)).isoformat()
t1=(now-timedelta(seconds=5)).isoformat()
t2=(now-timedelta(seconds=2)).isoformat()
route={"id":"12345678-1234-1234-1234-123456789012","ship":"Test","source":"Diaba","destination":"Destination",
    "routeType":"galaxy_exact_jumps","autoCopy":True,"activatedAt":t0,
    "waypoints":[{"system":"Diaba","estimatedJumpsFromPrevious":0},
        {"system":"Fuel Stop","fuelStop":True,"estimatedJumpsFromPrevious":1},
        {"system":"Destination","estimatedJumpsFromPrevious":1}],
    "estimatedTotalJumps":2,"secret":"DO NOT SEND"}
assert active_route(route)["waypoints"][1]["fuelStop"]
assert "secret" not in active_route(route)
assert active_route({**route,"autoCopy":False}) is None
assert active_route({**route,"destination":"Other"}) is None
nav=NavigationRuntime()
state={"commander":"Synthetic","ship":{"shipId":42,"name":"Test","fuelCapacity":32},
    "updatedAt":now.isoformat(),"system":{"name":"Diaba"},"siteFeedStatus":{"ok":True},"siteFeed":{"navigationRoute":route}}
snap={"navigationObservation":{"system":{"observedAt":t0,"source":"Location"}}}
assert nav.publish(state,snap)["nextSystem"]=="Fuel Stop"
assert nav.publish(state,snap)["autoCopyEnabled"] is False
state["updatedAt"]=(now-timedelta(seconds=360)).isoformat()
stale=nav.publish(state,snap)
assert stale["active"] is False and not stale.get("nextSystem")
assert nav.index==0
state["updatedAt"]=now.isoformat()
assert nav.publish(state,snap)["nextSystem"]=="Fuel Stop"
future=(now+timedelta(days=1)).isoformat()
state["system"]["name"]="Fuel Stop"
snap["navigationObservation"]["system"]={"observedAt":future,"source":"FSDJump"}
assert not nav.publish(state,snap)["active"] and nav.index==0
state["system"]["name"]="Diaba"
snap["navigationObservation"]["system"]={"observedAt":t0,"source":"Location"}
state["siteFeed"]["navigationRoute"]={**route,"activatedAt":future}
assert not nav.publish(state,snap)["active"]
state["siteFeed"]["navigationRoute"]=route
assert nav.publish(state,snap)["nextSystem"]=="Fuel Stop"
state["system"]["name"]="Destination"
snap["navigationObservation"]["system"]={"observedAt":t1,"source":"FSDJump"}
assert nav.publish(state,snap)["reason"]=="off_route_replot_required"
state["system"]["name"]="Fuel Stop"
assert nav.publish(state,snap)["waypointIndex"]==1
assert nav.publish(state,snap)["refuelPending"]
state["status"]={"fuelMain":32,"timestamp":t0}
assert nav.publish(state,snap)["refuelPending"]
state["status"]["timestamp"]=t2
assert not nav.publish(state,snap)["refuelPending"]
state["status"]["timestamp"]=future
assert nav.publish(state,snap)["refuelPending"]
state["status"]["timestamp"]=t2
state["status"]["fuelMain"]=33
assert nav.publish(state,snap)["refuelPending"]
state["status"]["fuelMain"]=32
state["ship"]["fuelCapacity"]=0
assert nav.publish(state,snap)["refuelPending"]
state["ship"]["fuelCapacity"]=32
assert not nav.publish(state,snap)["refuelPending"]
state["system"]["name"]="Destination"
snap["navigationObservation"]["system"]["observedAt"]=t2
assert nav.publish(state,snap)["completed"]
state["siteFeedStatus"]["ok"]=False
assert nav.publish(state,snap) is None
state["siteFeedStatus"]["ok"]=True
state["ship"]["name"]="Different ship"
assert nav.publish(state,snap)["reason"]=="ship_or_location_unavailable"

detail={"name":"Diaba","address":"123","lastObservedAt":t2,"reportedBodyCount":1,
    "knownBodies":1,"personallyScannedBodies":1,"personallyMappedBodies":0,
    "potentialFirstBodies":1,"currentSystemEstimate":100000,"currentSystemValueCoverage":1,
    "bodyCountTruncated":0,"bodies":[{"bodyId":"1","systemAddress":"123","name":"Diaba 1",
        "personallyScanned":True,"currentValue":100000}]}
survey={"status":"observed","accepted":1,"eventCounts":{**dict.fromkeys(COUNTS,0),"bodyScans":1},
    "totals":{"estimatedUnsold":100000,"estimateCoverage":1},"systemContext":{"name":"Diaba","address":"123"},
    "systemDetail":detail}
snap={"shadowSurveyor":survey}
explore=exploration_state(snap,{"name":"Diaba","address":"123"})
assert explore["historicalOnly"] and explore["estimateCoverage"]=="bounded_journal_replay"
assert explore["currentSystemEstimate"]==100000 and explore["system"]["bodyCount"]==1
assert explore["unsoldEstimateStatus"]=="incomplete_sale_reconciliation"
assert exploration_state(snap,{"name":"Diaba","address":"456"}) is None
assert exploration_state({"shadowSurveyor":{**survey,"status":"limited"}},{"name":"Diaba","address":"123"}) is None

# Authenticated website feed projects only verified active admin routes.
fixture={"ok":True,"generatedAt":now.isoformat(),
    "viewer":{"userId":"owner","commander":"Synthetic","access":"site_admin"},
    "mission":{"orders":[]},"trade":{"routes":[]},"scout":{"jobs":[]},
    "carriers":[],"alerts":[],"navigationRoute":route}
status,feed=project_hud_feed(fixture,"owner","Synthetic",now=now)
assert status=="ok" and feed["navigationRoute"]["id"]==route["id"]
assert "DO NOT SEND" not in json.dumps(feed)
fixture["viewer"]["access"]="member"
assert "navigationRoute" not in project_hud_feed(fixture,"owner","Synthetic",now=now)[1]

with TemporaryDirectory() as tmp:
    hud=HudBridge(port=0,preferences_root=Path(tmp))
    hud.feed_worker.fetcher=Mock(return_value=("ok",feed))
    url=hud.start()
    try:
        sample={"status":"observed","unread":False,"hudCompatibilityReady":True,
            "observation":{"commander":"Synthetic","system":"Diaba","timestamp":t2},
            "navigationObservation":{"system":{"name":"Diaba","address":"123","coordinates":[1,2,3],
                "source":"Location","observedAt":t0}},
            "inventory":{"ship":{"ShipName":"Test","type":"sidewinder","shipId":42,"timestamp":t0}},
            "shadowSurveyor":survey}
        hud.publish(sample)
        hud.feed_worker.future.result(timeout=4)
        hud.publish(sample)
        response=hud_request()[1]
        assert response["navigation"]["nextSystem"]=="Fuel Stop"
        assert response["exploration"]["currentSystemEstimate"]==100000
        assert response["explorationStatus"]["historicalOnly"]
        assert hud_request("/v1/route",method="POST")[0]==403
        assert hud_request("/v1/exploration/control",method="POST")[0]==501
        hud.publish({**sample,"hudCompatibilityReady":False})
        assert hud_request()[0]==503
    finally:
        hud.close()
print("Standalone HUD route progression, fuel-stop guards and bounded Surveyor projection passed")


# Owner-only, replaceable ship telemetry for existing Route Director endpoint.
from ship_link import payload as ship_payload,TelemetryPublisher
from live_reporting import WebsiteTransport
from threading import Event
now=datetime.now(timezone.utc)
earlier=(now-timedelta(seconds=4)).isoformat()
later=(now-timedelta(seconds=1)).isoformat()
sample={"status":"observed","unread":False,"hudCompatibilityReady":True,
    "observation":{"commander":"Synthetic","system":"Diaba","timestamp":later},
    "navigationObservation":{"system":{"name":"Diaba","address":"123","coordinates":[1,2,3],
        "source":"Location","observedAt":earlier}},
    "inventory":{"ship":{"ShipName":"Test","type":"sidewinder","shipId":42,"source":"Loadout",
        "timestamp":earlier,"CargoCapacity":100,"UnladenMass":200,
        "FuelCapacity":{"Main":32,"Reserve":.5},"fuelScoopInstalled":True,
        "jumpModel":{"kind":"standard","optimalMass":500,"maxFuelPerJump":5,
            "ratingConstant":12,"powerConstant":2.15,"guardianBoost":0,"private":"DO NOT SEND"}},
        "cargo":{"count":10,"timestamp":earlier,"source":"journal",
                 "items":[{"name":"steel","count":10}]}},
    "hudObservation":{"loadAt":earlier,"dashboardInvalidatedAt":earlier},
    "dashboard":{"status":"observed","timestamp":later,"Flags":1<<24,"Flags2":0,
        "fuel":{"FuelMain":20,"FuelReservoir":.4},"cargo":10}}
data=ship_payload(sample,"Synthetic",now)
assert data and data["system"]=="Diaba" and data["ship"]=="Test"
assert data["fuel"]==20 and data["cargo"]==10 and data["currentJumpRange"]>0
assert data["observedAt"]==datetime.fromisoformat(later).isoformat()
assert "DO NOT SEND" not in json.dumps(data) and "commander" not in data
assert ship_payload(sample,"Other",now) is None
assert ship_payload(sample,"Synthetic",now+timedelta(seconds=31)) is None
assert ship_payload({**sample,"hudCompatibilityReady":False},"Synthetic",now) is None
wrong=deepcopy(sample)
wrong["dashboard"]["cargo"]=9
assert ship_payload(wrong,"Synthetic",now)["cargo"]==9
assert ship_payload(wrong,"Synthetic",now)["currentJumpRange"]>data["currentJumpRange"]

# Real journal shape: shipyard swap to a zero-capacity combat loadout,
# no Cargo event for the new ship, matching fresh main-ship Status.
from ship_link import evaluate as evaluate_ship
zero=deepcopy(sample)
zero["inventory"]["ship"].update(CargoCapacity=0,type="corsair",
    UnladenMass=894,FuelCapacity={"Main":32,"Reserve":.41},fuelScoopInstalled=False)
zero["inventory"].pop("cargo")
zero["dashboard"]["cargo"]=0
zero_payload,reason=evaluate_ship(zero,"Synthetic",now)
assert zero_payload["cargo"]==0 and zero_payload["currentJumpRange"]>0 and reason is None
assert "cargo" not in zero["inventory"] # don't fabricate an inventory manifest
for change,reason in (
    (lambda x:x["dashboard"].update(cargo=1),"cargo"),
    (lambda x:x["dashboard"].pop("cargo"),"cargo"),
    (lambda x:x["dashboard"].update(timestamp=earlier,Flags=0),"status"),
    (lambda x:x["dashboard"].update(Flags=1<<26),"srv"),
    (lambda x:x["dashboard"].update(Flags2=1),"on_foot"),
    (lambda x:x["inventory"]["ship"].update(timestamp=now.isoformat()),"range"),
    (lambda x:x["dashboard"].update(timestamp=(now-timedelta(seconds=31)).isoformat()),"status"),
    (lambda x:x["inventory"]["ship"].update(source="LoadGame"),"ship")):
    bad=deepcopy(zero)
    change(bad)
    value,why=evaluate_ship(bad,"Synthetic",now)
    assert value is None and why==reason,(value,why,reason)
for weight in (0,10,16):
    for awaiting in (False,True):
        empty=deepcopy(zero)
        empty["inventory"]["ship"]["CargoCapacity"]=16
        empty["inventory"]["cargoAwaitingSidecar"]=awaiting
        empty["dashboard"]["cargo"]=weight
        value,why=evaluate_ship(empty,"Synthetic",now)
        assert value and value["cargo"]==weight and why is None
        assert "cargo" not in empty["inventory"]
print("Fresh main-ship Status supplies total cargo with or without a manifest, including empty rack-equipped ships")

# Vehicle transitions are authoritative for Scout Link's *hold*, not for
# ship fuel. Simulate the system map flipping Flags to the main-ship pattern.
from hud_observation import HudObservation
from types import SimpleNamespace
context_hud=HudObservation()
context_owner=SimpleNamespace(commander="Synthetic",system="Diaba")
context_nav=SimpleNamespace(system=sample["navigationObservation"]["system"])
def context_event(kind,seconds,**fields):
    context_hud.observe({"event":kind,"timestamp":(now-timedelta(seconds=seconds)).isoformat(),**fields},
                        context_owner,context_nav,now=now)
def context_sample():
    value=deepcopy(sample)
    value["hudObservation"].update(context_hud.view())
    return value
context_event("LoadGame",25,Ship="sidewinder",ShipID=42)
context_event("LaunchSRV",20,SRVType="mev_rhino",PlayerControlled=True,ID=124)
context_event("Location",19,StarSystem="Diaba")
context_event("Loadout",18,Ship="sidewinder",ShipID=42)
map_srv=context_sample()
assert evaluate_ship(map_srv,"Synthetic",now)==(None,"srv")
context_event("DockSRV",17,SRVType="mev_rhino",ID=999)
assert evaluate_ship(context_sample(),"Synthetic",now)==(None,"srv")
context_event("DockSRV",16,SRVType="mev_rhino",ID=124)
assert evaluate_ship(context_sample(),"Synthetic",now)[0]
context_event("Disembark",15,SRV=False,Taxi=False,Multicrew=False)
context_event("Location",14,StarSystem="Diaba")
map_foot=context_sample()
assert evaluate_ship(map_foot,"Synthetic",now)==(None,"on_foot")
context_event("Embark",13,SRV=True,ID=124)
assert evaluate_ship(context_sample(),"Synthetic",now)==(None,"srv")
context_event("Disembark",12,SRV=True)
context_event("Embark",11,SRV=False,Taxi=True)
assert evaluate_ship(context_sample(),"Synthetic",now)==(None,"other_vehicle")
context_event("Disembark",10,Taxi=True)
context_event("Embark",9,SRV=False,Taxi=False,Multicrew=False)
returned=context_sample()
assert evaluate_ship(returned,"Synthetic",now)[0]
# Non-player launch does not fence the pilot's ship.
context_event("LaunchSRV",8,SRVType="mev_rhino",PlayerControlled=False,ID=124)
assert evaluate_ship(context_sample(),"Synthetic",now)[0]
# Startup already in a Rhino (real journal shape), even before a mothership
# loadout, and direct on-foot startup with only Status mode evidence.
context_event("LoadGame",7,Ship="MEV_Rhino",ShipID=124)
assert evaluate_ship(context_sample(),"Synthetic",now)==(None,"srv")
context_event("LoadGame",6,Ship="sidewinder",ShipID=42)
context_hud.observe_ship_link_status({"status":"observed","Flags":0,"Flags2":1,
    "timestamp":(now-timedelta(seconds=5)).isoformat()},now)
assert evaluate_ship(context_sample(),"Synthetic",now)==(None,"on_foot")
context_event("Embark",4,SRV=False,Taxi=False,Multicrew=False)
context_hud.observe_ship_link_status({"status":"observed","Flags":0,"Flags2":1,
    "timestamp":(now-timedelta(seconds=4)).isoformat()},now)
assert evaluate_ship(context_sample(),"Synthetic",now)[0]
assert evaluate_ship({**map_srv,"hudCompatibilityReady":False},"Synthetic",now)==(None,"journal")
assert evaluate_ship(map_srv,"Other",now)==(None,"journal")

clock=[100.]
transport=Mock()
transport.commander="Synthetic"
transport.ship_snapshot.return_value="stored"
publisher=TelemetryPublisher(transport,clock=lambda:clock[0])
try:
    publisher.tick(sample)
    publisher.future.result(timeout=4)
    publisher.tick(sample)
    assert publisher.status=="stored" and publisher.last_stored_at==data["observedAt"]
    # Before the ordinary send interval elapses the UI mode changes; the
    # previous actual ship receipt is retained and no bogus map payload sent.
    clock[0]+=1
    publisher.tick(map_srv)
    assert publisher.vehicle_context=="srv" and publisher.resume_pending
    assert publisher.confirmed==data and transport.ship_snapshot.call_count==1
    clock[0]+=70
    publisher.tick(map_foot)
    assert publisher.vehicle_context=="on_foot" and transport.ship_snapshot.call_count==1
    publisher.tick(map_srv)
    assert publisher.vehicle_context=="srv" and transport.ship_snapshot.call_count==1
    # Reboard and receive an actual new Status. Same observation is never sent.
    publisher.tick(returned)
    assert publisher.vehicle_context is None and publisher.resume_pending and transport.ship_snapshot.call_count==1
    fresh_return=deepcopy(returned)
    fresh_return["dashboard"]["timestamp"]=datetime.now(timezone.utc).isoformat()
    publisher.tick(fresh_return)
    publisher.future.result(timeout=4)
    publisher.tick(fresh_return)
    assert not publisher.resume_pending and publisher.status=="stored" and transport.ship_snapshot.call_count==2
    assert publisher.last_stored_at!=data["observedAt"]
finally:
    publisher.close()
print("Scout Link journal vehicle holds, system-map contradictions, direct off-ship login and paced automatic reboard passed")

clock=[100.]
transport=Mock()
transport.commander="Synthetic"
transport.ship_snapshot.return_value="stored"
publisher=TelemetryPublisher(transport,clock=lambda:clock[0])
try:
    publisher.tick(sample)
    publisher.future.result(timeout=4)
    publisher.tick(sample)
    assert publisher.status=="stored" and transport.ship_snapshot.call_count==1
    clock[0]+=70
    publisher.tick(sample)
    assert transport.ship_snapshot.call_count==1 # same observation is never refreshed by changing the clock
    publisher.close()
    publisher.tick(sample)
    assert transport.ship_snapshot.call_count==1
finally:
    publisher.close()
factory=Mock()
conn=factory.return_value
response=conn.getresponse.return_value
response.status=200
response.getheader.return_value="application/json"
response.read.return_value=b'{"ok":true,"accepted":true,"stored":true}'
with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",
        return_value=({"status":"ok"},{"ownerId":"owner","commander":"Synthetic","access":"site_admin"})):
    owner=WebsiteTransport("mscout_"+"x"*43,"Synthetic",handoff_confirmed=True,connection_factory=factory)
    stop=Event()
    assert owner.ship_snapshot(json.dumps(data).encode(),stop=stop)=="stored"
    assert conn.request.call_args.args[:2]==("POST","/api/scout-link/ingest")
    stop.set()
    assert owner.ship_snapshot(b"{}",stop=stop)=="disabled"
    assert conn.request.call_count==1
    owner.close()
with patch("live_reporting.LIVE_RELEASE_ENABLED",True),patch("live_reporting._get",
        return_value=({"status":"ok"},{"ownerId":"member","commander":"Synthetic","access":"member"})):
    member=WebsiteTransport("mscout_"+"x"*43,"Synthetic",handoff_confirmed=True,connection_factory=factory)
    assert member.ship_snapshot(b"{}",stop=Event())=="disabled"
    assert conn.request.call_count==1
    member.close()
print("Qualified ship snapshot projection, freshness, optional owner telemetry and stop safeguards passed")


# Route Director transport: owner verification, no writes before handoff,
# fixed endpoint, sanitized response, no automatic retry.
from route_controls import normalize_request,route_request,response_projection,carrier_preview
import ssl
from hashlib import sha256
token="mscout_"+"x"*43
authority=sha256(token.encode("ascii")).hexdigest()
command=normalize_request({"action":"plot","mode":"carrier","destination":"Diaba",
    "source":"Sol","usedCapacity":1234,"tankFuel":1000,"storedTritium":200,"determineTritium":True})
assert command["usedCapacity"]==1234 and carrier_preview(command)
ship_command=normalize_request({"action":"plot","mode":"neutron","destination":"Diaba"})
check_command=normalize_request({"action":"check","routeId":"12345678-1234-1234-1234-123456789012",
    "source":"Sol","destination":"Diaba"})
assert carrier_preview(check_command)
assert not carrier_preview(normalize_request({"action":"check","routeId":check_command["routeId"]}))
assert normalize_request({"action":"check","routeId":check_command["routeId"],"source":"Sol"}) is None
assert normalize_request({"action":"start","routeId":"bad"}) is None
assert normalize_request({"action":"plot","mode":"carrier","destination":"Diaba","source":"Sol",
    "usedCapacity":25001,"tankFuel":1000,"storedTritium":200}) is None
store=Mock()
store.return_value.load.return_value=(token,"loaded")
factory=Mock()
conn=factory.return_value
response=conn.getresponse.return_value
response.status=200
response.getheader.return_value="application/json"
response.read.return_value=json.dumps({"ok":True,"id":"12345678-1234-1234-1234-123456789012",
    "status":"pending","routeType":"fleet_carrier","source":"Sol","destination":"Diaba",
    "upstream":"private-job","secret":"DO NOT SEND"}).encode()
with patch("route_controls._get",return_value=({"status":"ok"},{"ownerId":"owner","commander":"Synthetic","access":"site_admin"})):
    assert route_request(Path("."),"Synthetic",command,authority,guard=lambda:True,
        store_factory=store,connection_factory=factory)["error"]=="route_reporting_handoff_required"
    factory.assert_not_called()
    read=normalize_request({"action":"read"})
    assert route_request(Path("."),"Synthetic",read,None,guard=lambda:True,
        store_factory=store,connection_factory=factory)["ok"]
    assert conn.request.call_args.args[:2]==("GET","/api/hud/route")
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True):
        assert route_request(Path("."),"Synthetic",ship_command,"wrong",guard=lambda:True,
            store_factory=store,connection_factory=factory)["error"]=="route_reporting_handoff_required"
        assert route_request(Path("."),"Synthetic",normalize_request({"action":"start","routeId":check_command["routeId"]}),None,
            guard=lambda:True,store_factory=store,connection_factory=factory)["error"]=="route_reporting_handoff_required"
        # Explicit carrier preview needs verified site admin and current
        # protected credential, not the production writer or ship sharing.
        # Use the same verified website TLS policy as identity and reporting.
        native_context=object()
        with patch("route_controls.website_tls_context",return_value=native_context) as tls:
            reply=route_request(Path("."),"Synthetic",command,None,guard=lambda:True,
                store_factory=store,connection_factory=factory)
            tls.assert_called_once_with()
            assert factory.call_args.kwargs["context"] is native_context
        assert reply["ok"] and "upstream" not in reply and "DO NOT SEND" not in json.dumps(reply)
        assert conn.request.call_args.args[:2]==("POST","/api/hud/route")
        assert json.loads(conn.request.call_args.kwargs["body"])["mode"]=="carrier"
        assert factory.call_args.kwargs["timeout"]==40
        assert route_request(Path("."),"Synthetic",check_command,None,guard=lambda:True,
            store_factory=store,connection_factory=factory)["ok"]
        changed=json.loads(response.read.return_value);changed["source"]="Other"
        original=response.read.return_value
        response.read.return_value=json.dumps(changed).encode()
        assert route_request(Path("."),"Synthetic",check_command,None,guard=lambda:True,
            store_factory=store,connection_factory=factory)["error"]=="carrier_route_system_mismatch"
        response.read.return_value=original
        before=conn.request.call_count
        store.return_value.load.side_effect=[(token,"loaded"),(token,"loaded"),("mscout_"+"y"*43,"loaded")]
        assert route_request(Path("."),"Synthetic",command,None,guard=lambda:True,
            store_factory=store,connection_factory=factory)["error"]=="route_context_changed"
        assert conn.request.call_count==before
        store.return_value.load.side_effect=None
        assert route_request(Path("."),"Synthetic",command,authority,guard=lambda:False,
            store_factory=store,connection_factory=factory)["error"]=="route_context_changed"
        assert conn.request.call_count==before
        # A rejected certificate or inaccessible host before POST must not
        # send the bearer or submit a job; distinguish it from a lost reply.
        conn.connect.side_effect=ssl.SSLCertVerificationError("test untrusted")
        assert route_request(Path("."),"Synthetic",command,None,guard=lambda:True,
            store_factory=store,connection_factory=factory)["error"]=="route_tls_failed"
        assert conn.request.call_count==before
        conn.connect.side_effect=OSError("test offline")
        assert route_request(Path("."),"Synthetic",command,None,guard=lambda:True,
            store_factory=store,connection_factory=factory)["error"]=="route_connection_unavailable"
        assert conn.request.call_count==before
        conn.connect.side_effect=None
        conn.getresponse.side_effect=OSError("lost response")
        assert route_request(Path("."),"Synthetic",command,authority,guard=lambda:True,
            store_factory=store,connection_factory=factory)["error"]=="route_outcome_unknown"
        assert conn.request.call_count==before+1
with patch("route_controls._get",return_value=({"status":"ok"},{"ownerId":"member","commander":"Synthetic","access":"member"})):
    assert route_request(Path("."),"Synthetic",read,None,guard=lambda:True,
        store_factory=store,connection_factory=factory)["error"]=="site_admin_required"
    assert route_request(Path("."),"Synthetic",command,None,guard=lambda:True,
        store_factory=store,connection_factory=factory)["error"]=="site_admin_required"

# Exercise the actual loopback routes and owner-thread clipboard callbacks.
# All outbound route requests and clipboard actions are mocked.
from concurrent.futures import ThreadPoolExecutor
from time import sleep
now=datetime.now(timezone.utc)
earlier=(now-timedelta(seconds=4)).isoformat()
later=(now-timedelta(seconds=1)).isoformat()
sample["observation"]["timestamp"]=later
sample["navigationObservation"]["system"]["observedAt"]=earlier
sample["inventory"]["ship"]["timestamp"]=earlier
sample["inventory"]["cargo"]["timestamp"]=earlier
sample["hudObservation"].update(loadAt=earlier,dashboardInvalidatedAt=earlier)
sample["dashboard"]["timestamp"]=later
telemetry=ship_payload(sample,"Synthetic",now)
assert telemetry is not None
active={"id":"12345678-1234-1234-1234-123456789012","ship":"Test","source":"Diaba","destination":"Destination",
    "routeType":"neutron_replot_waypoints","autoCopy":True,"activatedAt":earlier,
    "waypoints":[{"system":"Diaba"},{"system":"Destination"}]}
feed={"generatedAt":now.isoformat(),"viewer":{"access":"site_admin"},"navigationRoute":active}
with TemporaryDirectory() as tmp:
    hud=HudBridge(port=0,preferences_root=Path(tmp))
    hud.feed_worker.fetcher=Mock(return_value=("ok",feed))
    hud.route_controls.requester=Mock(return_value={"ok":True,"route":None})
    url=hud.start()
    copied=Mock()
    try:
        hud.publish(sample)
        hud.feed_worker.future.result(timeout=4)
        hud.publish(sample)
        assert hud_request("/v1/route")[1]["ok"]
        assert hud_request("/v1/route",method="POST")[0]==403
        hud.process_clipboard(copied)
        copied.assert_not_called()
        auth={"credential":authority,"telemetry":telemetry}
        with patch("live_reporting.LIVE_RELEASE_ENABLED",True):
            hud.publish(sample,route_authority=auth)
            assert hud.route_ship_ready
            hud.process_clipboard(copied)
            copied.assert_called_once_with("Destination")
            hud.process_clipboard(copied)
            assert copied.call_count==1
            # Same journal observation continuously republished on a healthy
            # transport must not authorize either display or clipboard.
            stale_sample=deepcopy(sample)
            stale_sample["observation"]["timestamp"]=(now-timedelta(seconds=360)).isoformat()
            hud.publish(stale_sample,route_authority=auth)
            assert not (hud.state["navigation"] or {}).get("active")
            assert not (hud.state["navigation"] or {}).get("nextSystem")
            hud.process_clipboard(copied)
            assert copied.call_count==1
            hud.publish(sample,route_authority=auth)
            assert hud.state["navigation"]["nextSystem"]=="Destination"
            def post_route(body,header=True):
                try:
                    headers={"Content-Type":"application/json"}
                    if header:
                        headers["X-Mongrel-HUD-Route-Action"]="1"
                    with opener.open(Request(url+"/v1/route",data=json.dumps(body).encode(),headers=headers,
                            method="POST"),timeout=5) as r:
                        return r.status,json.load(r)
                except HTTPError as e:
                    with e:
                        return e.code,json.load(e)
            # The real loopback API accepts manual carrier plan previews
            # from the paired HUD even while website reporting is not armed.
            # The transport separately checks the saved admin identity.
            hud.publish(sample)
            assert hud.route_authority is None
            prior_count=hud.route_controls.requester.call_count
            assert post_route(command,False)[0]==403
            assert post_route(ship_command)[1]["error"]=="route_reporting_handoff_required"
            assert post_route({"action":"start","routeId":active["id"]})[0]==403
            assert post_route({"action":"stop"})[0]==403
            assert hud.route_controls.requester.call_count==prior_count
            assert post_route(command)[1]["ok"]
            assert hud.route_controls.requester.call_args.args[2]["mode"]=="carrier"
            assert hud.route_controls.requester.call_args.args[3] is None
            assert post_route(check_command)[1]["ok"]
            assert post_route({"action":"check","routeId":check_command["routeId"]})[0]==403
            hud.process_clipboard(copied)
            assert copied.call_count==1
            hud.publish(sample,route_authority=auth)
            from hud_bridge import _route_copy_context
            expected=_route_copy_context(hud.state)
            assert expected is not None
            copy_command={"action":"copy","routeId":expected["routeId"],"copyContext":expected}
            assert post_route({"action":"copy"},False)[0]==403
            assert post_route({"action":"copy"})[1]["error"]=="invalid_route_action"
            assert post_route({**copy_command,"routeId":"aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"})[1]["error"]=="route_context_changed"
            assert post_route({**copy_command,"copyContext":{**expected,"nextSystem":"Different"}})[1]["error"]=="route_context_changed"
            assert post_route({**copy_command,"copyContext":{**expected,"waypointIndex":1}})[1]["error"]=="route_context_changed"
            assert hud.route_pending is None
            assert copied.call_count==1
            # A cached navigation view from a different active route must not copy.
            with hud.lock:
                original_route_id=hud.state["navigation"]["routeId"]
                hud.state["navigation"]["routeId"]="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
            hud.process_clipboard(copied)
            assert copied.call_count==1
            with hud.lock:
                hud.state["navigation"]["routeId"]=original_route_id
            with ThreadPoolExecutor(max_workers=1) as worker:
                future=worker.submit(post_route,copy_command)
                for _ in range(100):
                    with hud.lock:
                        if hud.route_pending is not None:
                            break
                    sleep(.01)
                hud.process_clipboard(copied)
                assert future.result(timeout=5)[1]["ok"]
            assert copied.call_count==2
            # Advance the matching route's displayed context after the request
            # was accepted but before the owner thread writes. No copy.
            with ThreadPoolExecutor(max_workers=1) as worker:
                future=worker.submit(post_route,copy_command)
                for _ in range(100):
                    with hud.lock:
                        if hud.route_pending is not None:
                            hud.state["navigation"]["waypointIndex"]=1
                            break
                    sleep(.01)
                hud.process_clipboard(copied)
                assert future.result(timeout=5)[1]["error"]=="route_context_changed"
            assert copied.call_count==2
            hud.publish(sample,route_authority=auth)
            # Explicit request passes its initial gate, but expires before
            # the owner thread handles the queued copy.
            with ThreadPoolExecutor(max_workers=1) as worker:
                future=worker.submit(post_route,copy_command)
                for _ in range(100):
                    with hud.lock:
                        if hud.route_pending is not None:
                            hud.state["updatedAt"]=(now-timedelta(seconds=360)).isoformat()
                            break
                    sleep(.01)
                hud.process_clipboard(copied)
                assert future.result(timeout=5)[1]["error"]=="route_context_changed"
            assert copied.call_count==2
            assert not (hud_request()[1].get("navigation") or {}).get("active")
            hud.publish(sample,route_authority=auth)
            # The automatic marker includes identity without copying again for
            # each intermediate system on a single neutron waypoint leg.
            original=hud._copy_context()
            assert original is not None
            from unittest.mock import patch as copy_patch
            with copy_patch.object(hud,"_copy_context",return_value=(((*original[0][:3],"Intermediate")),*original[1:])):
                hud.process_clipboard(copied)
            assert copied.call_count==2
            with copy_patch.object(hud,"_copy_context",return_value=((original[0][0],original[0][1],999,original[0][3]),*original[1:])):
                hud.process_clipboard(copied)
            assert copied.call_count==3
            hud.process_clipboard(copied)
            assert copied.call_count==4
            stale={**auth,"telemetry":{**telemetry,"system":"Other"}}
            hud.publish(sample,route_authority=stale)
            assert not hud.route_ship_ready
            assert post_route({"action":"start","routeId":active["id"]})[1]["error"]=="ship_telemetry_stale"
            hud.publish(sample,route_authority=auth)
            assert post_route({"action":"stop"})[1]["ok"]
            hud.process_clipboard(copied)
            assert copied.call_count==4 and hud.route_hold is not None
            hud.invalidate_route_authority()
            assert post_route({"action":"stop"})[0]==403
        assert authority not in json.dumps(hud_request()[1])
    finally:
        hud.close()
print("Route Director owner-gated transport, telemetry matching and confirmed-route clipboard fixtures passed")


# Restore the exact active route's intermediate progress and never replay a
# completion after a crash or infer one from a historical destination.
from route_store import RouteStore
from hud_navigation import NavigationRuntime
now=datetime.now(timezone.utc)
t0=(now-timedelta(seconds=10)).isoformat()
t1=(now-timedelta(seconds=5)).isoformat()
t2=(now-timedelta(seconds=2)).isoformat()
route={"id":"12345678-1234-1234-1234-123456789012","ship":"Test",
    "source":"Diaba","destination":"Destination","routeType":"neutron_replot_waypoints",
    "autoCopy":True,"activatedAt":t0,"waypoints":[{"system":"Diaba"},{"system":"Destination"}]}
state={"commander":"Synthetic","ship":{"shipId":42,"name":"Test"},
    "updatedAt":now.isoformat(),"system":{"name":"Diaba"},"siteFeedStatus":{"ok":True},"siteFeed":{"navigationRoute":route}}
snap={"navigationObservation":{"system":{"name":"Diaba","address":"123","observedAt":t0,"source":"Location"}}}
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    nav=NavigationRuntime(root)
    assert nav.publish(state,snap)["nextSystem"]=="Destination"
    state["system"]["name"]="Intermediate"
    snap["navigationObservation"]["system"]={"name":"Intermediate","address":"456","observedAt":t1,"source":"FSDJump"}
    assert nav.publish(state,snap)["nextSystem"]=="Destination"
    recovered=NavigationRuntime(root)
    assert recovered.publish(state,snap)["checkpointRecovered"]
    assert recovered.last["nextSystem"]=="Destination"
    # Same route ID but a different activation cannot reuse this checkpoint.
    changed=deepcopy(state)
    changed["siteFeed"]["navigationRoute"]["activatedAt"]=t1
    assert not NavigationRuntime(root).publish(changed,snap)["active"]
    state["system"]["name"]="Destination"
    snap["navigationObservation"]["system"]={"name":"Destination","address":"789","observedAt":t2,"source":"FSDJump"}
    snap["hudObservation"]={"events":[{"journalEvent":"FSDJump","timestamp":t2,
        "commander":"Synthetic","system":"Destination","systemAddress":"789"}]}
    state["navigation"]=recovered.publish(state,snap)
    assert state["navigation"]["completed"]
    key,command=recovered.completion_request(state,now=now)
    assert command["activatedAt"]==t0 and command["system"]=="Destination"
    assert normalize_request(command)==command
    assert recovered.store.claim(key)
    assert not RouteStore(root).claim(key)
    assert recovered.completion_request(state,now=now) is None
    restarted=NavigationRuntime(root)
    state["navigation"]=restarted.publish(state,snap)
    assert state["navigation"]["completed"] and state["navigation"]["completionStatus"]=="attempted"
    assert restarted.completion_request(state,now=now) is None
    restarted.store.resolve(key,"review")
    assert RouteStore(root).completion(key)=="review"
    assert not RouteStore(root).claim(key)
    # Reaching the destination on initial replay is never a new completion.
    assert NavigationRuntime(root).publish(state,snap)["completed"]

# Invalid public completion cannot be used to mutate a server route.
with TemporaryDirectory() as tmp:
    hud=HudBridge(port=0,preferences_root=Path(tmp))
    try:
        with patch("live_reporting.LIVE_RELEASE_ENABLED",True):
            assert hud.route_command(command)["error"]=="invalid_route_action"
    finally:
        hud.close()
print("Persistent navigation checkpoint, fresh destination qualification and non-replaying completion intent fixtures passed")


# Mining archive uses a fixed HTTPS origin, public GETs without credentials,
# explicit owner health, exact system IDs and no shared write side effects.
from mining_archive import read_archive,request_path,project as mining_project,HOST as ARCHIVE_HOST,TEN16
from unittest.mock import Mock,patch
from tempfile import TemporaryDirectory
assert request_path("/v1/mining/data?systemAddress=18446744073709551615")[2]=="18446744073709551615"
assert request_path("/v1/mining/data?systemAddress=18446744073709551616") is None
assert request_path("/v1/mining/data?systemAddress=1&other=2") is None
assert request_path("/v1/mining/data?systemAddress=1&systemAddress=2") is None
assert request_path("https://example.com/v1/mining/data") is None
assert request_path("/v1/mining/health?systemAddress=1") is None
row={"id":1,"systemAddress":"123","systemName":"Icy Test","body":"Icy Test A 2 a",
     "commodity":"Gold","signal":1,"latitude":12.3,"longitude":-45.0,"rigs":4,"notes":"Ridge",
     "token":"DO NOT SEND"}
data=mining_project("/v1/mining/data",[row,{**row,"systemAddress":"456"},{**row,"latitude":91}],"123")
assert data["ok"] and len(data["data"])==1 and data["data"][0]["notes"]=="Ridge"
assert "DO NOT SEND" not in json.dumps(data)
legacy={k:v for k,v in row.items() if k!="systemAddress"}
assert mining_project("/v1/mining/data",[legacy],"123")=={"ok":False,"error":"invalid_mining_payload"}
assert mining_project("/v1/mining/data",[],"123")=={"ok":True,"data":[]}
assert mining_project("/v1/mining/data",[None,{"id":1}],"123")=={"ok":False,"error":"invalid_mining_payload"}
assert mining_project("/v1/mining/centers",[{**row,"systemAddress":"456"}],"123")=={"ok":False,"error":"invalid_mining_payload"}
assert mining_project("/v1/mining/centers",[],"123")=={"ok":True,"data":[]}
assert mining_project("/v1/mining/systems",{"ok":True,"systems":[{"systemAddress":"bad"}]},TEN16)=={"ok":False,"error":"invalid_mining_directory"}
assert mining_project("/v1/mining/systems",{"ok":True,"systems":[]},TEN16)=={"ok":True,"systems":[]}
assert mining_project("/v1/mining/data",[{**row,"preferred":True}],"123")["data"][0]["preferred"] is True
assert mining_project("/v1/mining/data",[{**row,"preferred":False}],"123")["data"][0]["preferred"] is False
assert "preferred" not in mining_project("/v1/mining/data",[{**row,"preferred":"false"}],"123")["data"][0]
assert mining_project("/v1/mining/data",[legacy],TEN16)["data"][0]["systemAddress"]==TEN16
factory=Mock()
conn=factory.return_value
response=conn.getresponse.return_value
response.status=200
response.getheader.return_value="application/json"
response.read.return_value=json.dumps([row]).encode()
store=Mock()
store.return_value.load.return_value=("mscout_"+"x"*43,"loaded")
assert read_archive(Path("."),"/v1/mining/data?systemAddress=123",store_factory=store,
                    connection_factory=factory)["data"][0]["systemAddress"]=="123"
store.assert_not_called()
assert factory.call_args.args[:2]==(ARCHIVE_HOST,443)
assert conn.request.call_args.args==("GET","/api/mining?systemAddress=123")
assert "Authorization" not in conn.request.call_args.kwargs["headers"]
with patch("mining_archive.website_tls_context",return_value=object()) as native_trust:
    response.read.return_value=json.dumps([row]).encode()
    assert read_archive(Path("."),"/v1/mining/data?systemAddress=123",connection_factory=factory)["ok"]
    native_trust.assert_called_once()
    assert factory.call_args.kwargs["context"] is native_trust.return_value

response.read.return_value=json.dumps([{**row,"systemAddress":"456"}]).encode()
assert read_archive(Path("."),"/v1/mining/data?systemAddress=123",connection_factory=factory)=={"ok":False,"error":"invalid_mining_payload"}
response.read.return_value=b"[]"
assert read_archive(Path("."),"/v1/mining/data?systemAddress=123",connection_factory=factory)=={"ok":True,"data":[]}
before=conn.request.call_count
assert not read_archive(Path("."),"/v1/mining/data?systemAddress=123",guard=lambda:False,
                        connection_factory=factory)["ok"]
assert conn.request.call_count==before
with patch("mining_archive._get",return_value=({"status":"ok"},{"ownerId":"owner","commander":"Pilot","access":"member"})):
    assert read_archive(Path("."),"/v1/mining/health","Pilot",store_factory=store,
                        connection_factory=factory)["error"]=="site_admin_required"
    assert conn.request.call_count==before
with patch("mining_archive._get",return_value=({"status":"ok"},{"ownerId":"owner","commander":"Pilot","access":"site_admin"})):
    response.read.return_value=b'{"ok":true,"dbBound":true,"legacyReady":true,"multiSchemaReady":true,"sharedOffSystemReady":false,"backupVerified":true}'
    health=read_archive(Path("."),"/v1/mining/health","Pilot",store_factory=store,connection_factory=factory)
    assert health["ok"] and health["legacyReady"] and not health["sharedOffSystemReady"] and health["backupVerified"] is None
    assert conn.request.call_args.args==("GET","/api/hud/mining-multi-health")
    assert conn.request.call_args.kwargs["headers"]["Authorization"].startswith("Bearer mscout_")
with TemporaryDirectory() as tmp:
    hud=HudBridge(port=0,preferences_root=Path(tmp))
    hud.mining_reader=Mock(return_value={"ok":True,"systems":[{"systemAddress":"123","systemName":"Icy Test"}]})
    url=hud.start()
    try:
        assert hud_request("/v1/mining/systems")[1]["systems"][0]["systemAddress"]=="123"
        assert hud.mining_reader.call_args.args[1]=="/v1/mining/systems"
        assert hud_request("/v1/mining/health")[1]["error"]=="site_admin_required"
        assert hud_request("/v1/mining/report",method="POST")[0]==501
        assert hud_request("/v1/mining/center",method="POST")[0]==501
    finally:
        hud.close()
print("Standalone mining archive origin, system isolation, public reads and owner health fixtures passed")


# Explicit mining publishing uses the same active Scout credential, not
# Route Director's optional telemetry permission. No real archive requests.
from mining_archive import normalize_write,write_archive,write_receipt
from hashlib import sha256
token="mscout_"+"x"*43
authority=sha256(token.encode("ascii")).hexdigest()
kind="/v1/mining/report"
body={"system":"Icy Test","systemAddress":"123","body":"Icy Test A 2 a",
      "signal":1,"latitude":12.3,"longitude":-45.0,"commodity":"Gold","rigs":4,
      "notes":"Ridge","planetRadius":123456,"ignored":"DO NOT SEND"}
assert normalize_write(kind,body)["systemAddress"]=="123"
assert "ignored" not in normalize_write(kind,body)
assert normalize_write(kind,{**body,"latitude":91}) is None
assert normalize_write(kind,{**body,"body":"Other A 2"}) is None
assert normalize_write(kind,{**body,"systemAddress":"18446744073709551616"}) is None
assert normalize_write(kind,{**body,"systemAddress":TEN16,"body":"2a"})["body"]=="2a"
row={"id":2000000001,"systemAddress":"123","systemName":"Icy Test","body":"Icy Test A 2 a",
     "signal":1,"latitude":12.3,"longitude":-45.0,"commodity":"Gold","rigs":4}
assert write_receipt(kind,{"ok":True,"status":"approved","site":row},normalize_write(kind,body))["site"]["id"]==2000000001
assert write_receipt(kind,{"ok":True,"status":"approved","site":{**row,"systemAddress":"456"}},normalize_write(kind,body))["error"]=="mining_outcome_unknown"
store=Mock()
store.return_value.load.return_value=(token,"loaded")
factory=Mock()
conn=factory.return_value
reply=conn.getresponse.return_value
reply.status=200
reply.getheader.return_value="application/json"
reply.read.return_value=json.dumps({"ok":True,"status":"approved","site":row}).encode()
with patch("mining_archive._get",return_value=({"status":"ok"},{"ownerId":"owner","commander":"Pilot","access":"member"})):
    assert write_archive(Path("."),kind,body,"Pilot",authority,guard=lambda:True,
        store_factory=store,connection_factory=factory)["error"]=="mining_reporting_handoff_required"
    factory.assert_not_called()
    with patch("live_reporting.LIVE_RELEASE_ENABLED",True):
        assert write_archive(Path("."),kind,body,"Pilot","wrong",guard=lambda:True,
            store_factory=store,connection_factory=factory)["error"]=="mining_reporting_handoff_required"
        assert write_archive(Path("."),kind,body,"Other",authority,guard=lambda:True,
            store_factory=store,connection_factory=factory)["error"]=="mining_identity_unavailable"
        factory.assert_not_called()
        assert write_archive(Path("."),kind,body,"Pilot",authority,guard=lambda:True,
            store_factory=store,connection_factory=factory)["ok"]
        assert factory.call_args.args[:2]==(ARCHIVE_HOST,443)
        assert conn.request.call_args.args==("POST","/api/hud/mining-report")
        assert "ignored" not in json.loads(conn.request.call_args.kwargs["body"])
        before=conn.request.call_count
        reply.read.side_effect=OSError("interrupted response")
        assert write_archive(Path("."),kind,body,"Pilot",authority,guard=lambda:True,
            store_factory=store,connection_factory=factory)["error"]=="mining_outcome_unknown"
        assert conn.request.call_count==before+1
        assert write_archive(Path("."),kind,body,"Pilot",authority,guard=lambda:False,
            store_factory=store,connection_factory=factory)["error"]=="mining_context_changed"
        assert conn.request.call_count==before+1

with TemporaryDirectory() as tmp:
    hud=HudBridge(port=0,preferences_root=Path(tmp))
    hud.feed_worker.fetcher=Mock(return_value=("credential_missing",None))
    hud.mining_writer=Mock(return_value={"ok":True,"status":"pending"})
    url=hud.start()
    try:
        now=datetime.now(timezone.utc).isoformat()
        snapshot={"status":"observed","unread":False,"hudCompatibilityReady":True,
            "observation":{"commander":"Pilot","system":"Diaba","timestamp":now},
            "navigationObservation":{"system":{"name":"Diaba","address":"123","coordinates":[1,2,3],
                 "source":"Location","observedAt":now}}}
        hud.publish(snapshot)
        assert hud_request(kind,method="POST")[0]==501
        hud.publish(snapshot,mining_authority=authority)
        with opener.open(Request(url+kind,data=json.dumps(body).encode(),
                headers={"Content-Type":"application/json"},method="POST"),timeout=5) as response:
            assert json.load(response)["status"]=="pending"
        assert hud.mining_writer.call_args.args[3:5]==("Pilot",authority)
        assert "miningAutoPublishV1" in hud_request()[1]["supportedCapabilities"]
        automatic=url+"/v1/mining/auto-report"
        before=hud.mining_writer.call_count
        for wrong in ({}, {"expectedCommander":"Other"}):
            with opener.open(Request(automatic,data=json.dumps({**body,**wrong}).encode(),
                    headers={"Content-Type":"application/json"},method="POST"),timeout=5) as response:
                assert json.load(response)["error"]=="mining_context_changed"
        assert hud.mining_writer.call_count==before
        with opener.open(Request(automatic,data=json.dumps({**body,"expectedCommander":"Pilot"}).encode(),
                headers={"Content-Type":"application/json"},method="POST"),timeout=5) as response:
            assert json.load(response)["status"]=="pending"
        assert hud.mining_writer.call_args.args[1]==kind
        assert hud.mining_writer.call_count==before+1
        assert authority not in json.dumps(hud_request()[1])
        # Full reporting owner -> bridge -> actual HTTP auto-report while
        # main-ship sharing is in standby, including a deceptive main-ship
        # Status from a map. The archive transport is mocked, never live.
        from live_reporting import ReportingWorker
        reporting=ReportingWorker(Path(tmp))
        transport=Mock(admin=True,commander="Pilot",_token=token)
        reporting.capture=Mock(active=True,send_blocked=False,transport=transport)
        reporting.capture._delivery_allowed.return_value=True
        reporting.capture.summary.return_value={"reportingEnabled":True}
        reporting.telemetry=TelemetryPublisher(transport)
        try:
            for vehicle in ("srv","on_foot"):
                off=deepcopy(sample)
                off["observation"]["commander"]="Pilot"
                off["observation"]["timestamp"]=datetime.now(timezone.utc).isoformat()
                off["hudObservation"]["shipLinkContext"]=vehicle
                reporting.telemetry.tick(off)
                assert reporting.summary()["shipTelemetry"]["vehicleContext"]==vehicle
                assert reporting.summary()["shipTelemetry"]["active"]
                assert reporting.telemetry.confirmed is None and transport.ship_snapshot.call_count==0
                hud.publish(off,route_authority=reporting.route_authority(),mining_authority=reporting.mining_authority())
                assert not hud.route_ship_ready
                assert "miningAutoPublishV1" in hud_request()[1]["supportedCapabilities"]
                with opener.open(Request(automatic,data=json.dumps({**body,"expectedCommander":"Pilot"}).encode(),
                        headers={"Content-Type":"application/json"},method="POST"),timeout=5) as response:
                    assert json.load(response)["status"]=="pending"
                assert hud.mining_writer.call_args.kwargs["guard"]()
            # Disable only ship telemetry: the same archive authority still
            # exists before the next bridge publish, not just on fresh polls.
            hud.invalidate_route_authority(include_mining=False)
            assert hud.route_authority is None and hud.mining_authority==authority
            reporting.set_ship_telemetry(False)
            hud.publish(off,route_authority=reporting.route_authority(),mining_authority=reporting.mining_authority())
            assert "miningAutoPublishV1" in hud_request()[1]["supportedCapabilities"]
            with opener.open(Request(automatic,data=json.dumps({**body,"expectedCommander":"Pilot"}).encode(),
                    headers={"Content-Type":"application/json"},method="POST"),timeout=5) as response:
                assert json.load(response)["status"]=="pending"
            reporting.request_stop()
            assert reporting.mining_authority() is None
        finally:
            reporting.close()
        hud.invalidate_route_authority()
        assert hud_request(kind,method="POST")[0]==501
    finally:
        hud.close()
print("Standalone explicit shared mining submission, scope checks and uncertain-response fixtures passed")

# Actual standalone local collector, explicit opt-in and authenticated local
# endpoint. No EDMC key/database, network provider or production reports.
from tempfile import TemporaryDirectory
import time as _time
with TemporaryDirectory() as folder:
    root=Path(folder)
    journals=root/"journals";journals.mkdir()
    journal=journals/"Journal.2026-12-16T120000.01.log"
    at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    entries=[{"event":"Fileheader","gameversion":"4.0","part":1},
             {"event":"LoadGame","Commander":"PrivateSynthetic","GameMode":"Solo"},
             {"event":"Location","StarSystem":"Diaba","SystemAddress":123},
             {"event":"MarketSell","Type":"Gold","Count":3,"TotalSale":300}]
    journal.write_text("".join(json.dumps({"timestamp":at,**e})+"\n" for e in entries),encoding="utf-8")
    prefs=root/"standalone"
    hud=HudBridge(port=0,preferences_root=prefs)
    address=hud.start()
    try:
        assert hud.intelligence is None
        assert hud.configure_intelligence(journals,True,"0.1.0")
        collector=hud.intelligence.collector
        deadline=_time.monotonic()+12
        while not (collector.ready.is_set() and collector.status().get("scan",{}).get("state")=="complete" and collector.status().get("count",0)>=2):
            assert _time.monotonic()<deadline,collector.status()
            _time.sleep(.05)
        key=(prefs/"intelligence-live"/"intelligence.key").read_text()
        def intelligence_request(action,value=None,*,secret=key,extra=None):
            req=Request(address+"/v1/intelligence",data=json.dumps({"action":action,"value":value}).encode(),
                headers={"Content-Type":"application/json","X-Mongrel-Intelligence":secret,**(extra or {})},method="POST")
            try:
                with opener.open(req,timeout=4) as response:
                    return response.status,json.load(response)
            except HTTPError as exc:
                with exc: return exc.code,json.load(exc)
        assert intelligence_request("status",secret="0"*64)[0]==403
        assert intelligence_request("status",extra={"Origin":"https://example.invalid"})[0]==403
        assert intelligence_request("status")[1]["result"]["ready"]
        activity=intelligence_request("activity",{"category":"trade","query":"gold"})[1]["result"]
        assert activity["rows"][0]["details"]["TotalSale"]==300
        assert "PrivateSynthetic" not in json.dumps(activity)
        item={"address":"123","name":"Diaba","fetchedAt":_time.time(),"data":{"address":"123","name":"Diaba","population":0,"updatedAt":at}}
        assert intelligence_request("remember",item)[0]==200
        assert intelligence_request("recall",{"address":"123","name":"Diaba"})[1]["result"]["data"]["population"]==0
        assert intelligence_request("remember",{**item,"address":"456"})[0]==400
        assert intelligence_request("local_market",{})[0]==400
        local=hud.intelligence
        # Internal cached-map job uses the real collector and is not an
        # address-bearing HTTP command or a synchronous journal-poll read.
        identity={"address":"123","name":"Diaba","coordinates":[0,0,0]}
        assert intelligence_request("_map_read",[identity])[0]==400
        deadline=_time.monotonic()+8
        facts=[]
        while not facts:
            facts=local.map_observations([identity])
            assert _time.monotonic()<deadline,collector.status()
            if not facts:_time.sleep(.02)
        assert facts[0]["fields"]["population"]["value"]==0
        assert local.map_observations([{**identity,"name":"Other"}])==[]
        dock={"event":"Docked","timestamp":at,"StarSystem":"Diaba","SystemAddress":123,
              "StationName":"Port","StationType":"Coriolis","MarketID":456,"LandingPads":{"Large":1}}
        market={"event":"Market","timestamp":at,"MarketID":456,"Items":[{"Name":"$gold_name;","Stock":20,"BuyPrice":100}]}
        local.observe(journals,"Pilot",dock,"4.0")
        local.observe(journals,"Pilot",{**market,"MarketID":789},"4.0")
        query={"system":"Diaba","keys":["gold"]}
        assert intelligence_request("local_market",query)[1]["result"]==[]
        local.observe(journals,"Pilot",market,"4.0")
        rows=intelligence_request("local_market",query)[1]["result"]
        assert len(rows)==1 and rows[0]["stock"]==20 and rows[0]["maxLandingPadSize"]==3
        assert intelligence_request("local_market",{**query,"system":"Other"})[1]["result"]==[]
        local.observe(journals,"Other",{"event":"LoadGame","timestamp":at},"4.0")
        assert intelligence_request("local_market",query)[1]["result"]==[]
        assert intelligence_request("export","0.18.76")[0]==200
        assert not (root/"MongrelScout").exists()
        assert hud.configure_intelligence(journals,False,"0.1.0")
        assert intelligence_request("status")[0]==403
    finally:
        hud.close()
print("Standalone opt-in local intelligence, redacted history, authenticated directory cache and separate storage passed")

# Real adapter with synthetic HTTP replies and an isolated ledger. Same
# delivery acknowledged twice must not trip the writer or issue a second POST.
import sqlite3
from raven_runtime import core_module
raven_module=core_module()
class SyntheticRaven:
    key="fixture"
    def __init__(self):self.writes=0;self.fail=False;self.need=100
    def request(self,path,method="GET",body=None,missing=None):
        if method=="GET":
            return [{"buildId":"fixture","systemName":"Diaba","marketId":42,"commodities":{"steel":self.need},"maxNeed":250}]
        self.writes+=1
        if self.fail:raise raven_module.RavenSyncError("Network or TLS connection failed")
        return True
with TemporaryDirectory() as tmp:
    ledger=Path(tmp)/"ledger.sqlite3"
    client=SyntheticRaven()
    entry={"event":"ColonisationContribution","MarketID":42,"timestamp":datetime.now(timezone.utc).isoformat(),
           "Contributions":[{"Name":"Steel","Amount":5}]}
    def report(e,detail=True):
        return raven_module.report_live_event(client,"Pilot",42,"Diaba",e,ledger,require_system=True,distinguish_duplicate=detail)
    menu={"event":"ColonisationConstructionDepot","MarketID":42,"timestamp":entry["timestamp"],
          "ConstructionComplete":False,"ResourcesRequired":[{"Name":"Steel","RequiredAmount":250,"ProvidedAmount":150}]}
    assert report(menu)=="ignored" and client.writes==0
    assert report({**menu,"timestamp":datetime.now(timezone.utc).isoformat()})=="ignored" and client.writes==0
    assert report(entry)=="sent" and client.writes==1
    assert report(entry)=="already_sent" and client.writes==1
    assert report(entry,False)=="duplicate" and client.writes==1
    client.fail=True
    other={**entry,"Contributions":[{"Name":"Steel","Amount":6}]}
    try: report(other)
    except raven_module.RavenSyncError: pass
    else: raise AssertionError("ambiguous delivery accepted")
    assert report(other)=="pending_duplicate" and client.writes==2
    # A changed absolute depot still needs its update. A lost response
    # must remain pending even if a subsequent read now matches it.
    changed_menu={**menu,"ResourcesRequired":[{"Name":"Steel","RequiredAmount":250,"ProvidedAmount":160}]}
    try: report(changed_menu)
    except raven_module.RavenSyncError: pass
    else: raise AssertionError("ambiguous depot write accepted")
    assert client.writes==3
    client.need=90
    assert report(changed_menu)=="pending_duplicate" and client.writes==3
    client.fail=False
    changed_again={**menu,"ResourcesRequired":[{"Name":"Steel","RequiredAmount":250,"ProvidedAmount":170}]}
    assert report(changed_again)=="sent" and client.writes==4
    assert report(changed_again)=="already_sent" and client.writes==4
    from concurrent.futures import Future
    writer=RavenWriter(raven_module,("fixture","Pilot"),"fixture")
    try:
        writer.future=Future();writer.future.set_result("already_sent")
        assert writer.tick() and not writer.blocked
        writer.future=Future();writer.future.set_result("pending_duplicate")
        assert writer.tick() and writer.blocked and "unconfirmed" in writer.error
    finally:writer.close()
print("Raven acknowledged duplicates continue; pending duplicates remain blocked without replay")

# Law & Disorder emits Hunter/Unknown with actual bounty amounts; old raw
# statuses alone were misleading. The global total already includes UCBs.
from combat_observation import target_event,project_target
now=datetime.now(timezone.utc)
system={"name":"Synthetic","address":"123"}
for raw,stage,extra,expected,total in [
    ("Hunter",2,{"LocalUnconfirmedFactionBounty":0,"LocalUnconfirmedFactionFine":0},"Scan pending",None),
    ("Hunter",3,{"GlobalBounty":70000,"GlobalFine":0,"LocalUnconfirmedFactionBounty":0,"LocalUnconfirmedFactionFine":0},"Warrant",70000),
    ("Hunter",3,{"GlobalBounty":70000,"GlobalFine":0,"LocalUnconfirmedFactionBounty":10000,"LocalUnconfirmedFactionFine":0},"Wanted",70000),
    ("Hunter",2,{"LocalUnconfirmedFactionBounty":10000},"Wanted",None),
    ("Unknown",2,{"LocalUnconfirmedFactionBounty":0,"LocalUnconfirmedFactionFine":0},"Scan pending",None),
    ("Unknown",3,{"GlobalBounty":0,"GlobalFine":0,"LocalUnconfirmedFactionBounty":0,"LocalUnconfirmedFactionFine":0},"Clean",0),
    ("Unknown",3,{"GlobalBounty":0,"GlobalFine":1000,"LocalUnconfirmedFactionBounty":0,"LocalUnconfirmedFactionFine":0},"Fined",0),
    ("Unknown",3,{"GlobalBounty":0},"Scan pending",0),
    ("Wanted",3,{"Bounty":70000},"Wanted",70000),
]:
    result=target_event({"Ship":"eagle","TargetLocked":True,"timestamp":now.isoformat(),
        "ScanStage":stage,"LegalStatus":raw,**extra},system,live_append=True,now=now)
    assert result["legalStatus"]==expected and result.get("bounty")==total,(raw,stage,expected,result)
    assert project_target(result,system,now)==result
print("Actual Law & Disorder field shapes classified with complete scan evidence and no double-counted amounts")

# The public HUD reads compass coordinates on every /state poll, NOT on the
# slower journal/reporting publish. Exercise two real HTTP responses in the
# same journal publication, plus explicit loss of fix and scope transitions.
from journal_reader import status_snapshot
with TemporaryDirectory() as tmp:
    directory=Path(tmp)
    now=datetime.now(timezone.utc)
    past=(now-timedelta(seconds=2)).isoformat()
    observed=(now-timedelta(seconds=1)).isoformat()
    path=directory/"Status.json"
    status_file={"event":"Status","timestamp":observed,"Flags":(1<<24)|(1<<21),
        "BodyName":"Diaba A 1","Latitude":-22.0,"Longitude":-41.0,
        "Heading":20,"Altitude":1500,"PlanetRadius":1000000,"Cargo":0}
    def write_status(**changes):
        path.write_text(json.dumps({**status_file,**changes}),encoding="utf-8")
    write_status()
    surface_snapshot={"status":"observed","unread":False,"hudCompatibilityReady":True,
        "observation":{"commander":"Synthetic","system":"Diaba","timestamp":observed},
        "navigationObservation":{"system":{"name":"Diaba","address":"123","coordinates":[1,2,3],
            "source":"Location","observedAt":past}},
        "inventory":{"ship":{"ShipName":"Test","type":"sidewinder","shipId":42,
            "source":"Loadout","timestamp":past,"CargoCapacity":100}},
        "hudObservation":{"loadAt":past,"dashboardInvalidatedAt":past,"epoch":"surface-test","latest":0},
        "dashboard":status_snapshot(directory)}
    fake_clock=[100.]
    hud=HudBridge(port=0,clock=lambda:fake_clock[0])
    url=hud.start()
    try:
        hud.publish(surface_snapshot,surface_directory=directory)
        old_state=deepcopy(hud.state)
        published=hud.published
        first=hud_request()[1]
        assert first["status"]["heading"]==20 and first["status"]["hasLatLong"]
        # Elite may write multiple fixes with the same UTC timestamp.
        write_status(Heading=90,Latitude=-21.8,Longitude=-40.9,Cargo=40)
        second=hud_request()[1]
        assert second["status"]["heading"]==90 and second["status"]["latitude"]==-21.8
        assert second["status"]["longitude"]==-40.9 and second["status"]["cargo"]==0
        assert hud.state==old_state and hud.published==published
        assert first["seq"]==second["seq"] and first["updatedAt"]==second["updatedAt"]
        # The actual Build 90 compass projection consumes the new bearing
        # and relative turn immediately, with no legacy canvas redraw.
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments"/"overlay-renderer"))
        from mining_frame import target_projection
        row={"latitude":-21.0,"longitude":-40.7,"body":"Diaba A 1","signal":3}
        selection={"systemName":"Diaba","systemAddress":"123","body":"Diaba A 1","signal":3,
            "center":row,"deposit":{**row,"commodity":"Monazite","longitude":-40.6}}
        a=target_projection(first,selection,connected=True,age=0,browser=True)["mining"]
        b=target_projection(second,selection,connected=True,age=0,browser=True)["mining"]
        assert all(a[k]["nav"]["relative"]!=b[k]["nav"]["relative"] and a[k]["nav"]["distance"]!=b[k]["nav"]["distance"]
            for k in ("center","deposit"))
        path.write_text("{",encoding="utf-8")
        assert hud_request()[1]["status"]["heading"]==90
        fake_clock[0]+=.7
        assert "heading" not in hud_request()[1]["status"]
        write_status(Flags=1<<24)
        cleared=hud_request()[1]["status"]
        assert not cleared["hasLatLong"] and "heading" not in cleared and "latitude" not in cleared
        write_status(BodyName="Diaba A 2")
        assert "bodyName" not in hud_request()[1]["status"]
        write_status(timestamp=past)
        assert not hud_request()[1]["status"]["hasLatLong"]
        write_status(timestamp=(now+timedelta(seconds=60)).isoformat())
        assert not hud_request()[1]["status"]["hasLatLong"]
        write_status(Heading=180)
        assert hud_request()[1]["status"]["heading"]==180
        # A journal scope switch during a file read cannot publish the old
        # body's position or extend the compatibility state's lifetime.
        def change_scope_during_read(folder):
            hud.publish({**surface_snapshot,"hudCompatibilityReady":False},surface_directory=directory)
            return status_snapshot(folder)
        with patch("hud_bridge.status_snapshot",side_effect=change_scope_during_read):
            assert hud_request()[0]==503
        hud.publish(surface_snapshot,surface_directory=directory)
        fake_clock[0]+=6
        assert hud_request()[0]==503
        hud.publish({**surface_snapshot,"hudCompatibilityReady":False},surface_directory=directory)
        assert hud_request()[0]==503 and hud.surface_scope is None
    finally:
        hud.close()
print("Fast live surface compass HTTP updates, same-second fixes, scope and reporting isolation passed")

# Stationary Status.json is not rewritten by Elite. Keep the surface
# presentation in the fresh, journal-qualified scope even after dashboard
# authority is 30+ seconds old. Neither cargo nor route authority is refreshed.
with TemporaryDirectory() as tmp:
    directory=Path(tmp)
    now=datetime.now(timezone.utc)
    old=(now-timedelta(minutes=8)).isoformat()
    loaded=(now-timedelta(minutes=9)).isoformat()
    raw={"event":"Status","timestamp":old,"Flags":(1<<26)|(1<<21),"BodyName":"Diaba A 1",
         "Latitude":-22.0,"Longitude":-41.0,"Heading":20,"PlanetRadius":1000000}
    (directory/"Status.json").write_text(json.dumps(raw),encoding="utf-8")
    snap={**surface_snapshot,"dashboard":status_snapshot(directory),
        "hudObservation":{"loadAt":loaded,"dashboardInvalidatedAt":loaded,"surfaceInvalidatedAt":loaded}}
    hud=HudBridge(port=0)
    url=hud.start()
    try:
        hud.publish(snap,surface_directory=directory)
        state=hud_request()[1]
        assert state["status"] is None and hud.state["status"] is None
        assert state["surfaceDisplay"]["heading"]==20
        assert state["surfaceMining"]==state["surfaceDisplay"]
        assert target_projection(state,selection,connected=True,age=0,browser=True)["mining"]["deposit"]["nav"]["relative"] is not None
        hud.publish(snap,surface_directory=directory)
        assert hud_request()[1]["surfaceDisplay"]["heading"]==20
        # The 1s journal poll can encounter a rewrite while the fast read
        # remains healthy. Preserve the scoped display and direct capture.
        for status in ("changing","invalid","missing","unavailable"):
            hud.publish({**snap,"dashboard":{"status":status}},surface_directory=directory)
            state=hud_request()[1]
            assert state["surfaceDisplay"]["heading"]==20 and state["surfaceMining"]==state["surfaceDisplay"]
            assert state["status"] is None
        # A partial actual fast-file read retains a qualified *display* only.
        path=directory/"Status.json"
        path.write_text("{",encoding="utf-8")
        state=hud_request()[1]
        assert state["surfaceDisplay"]["heading"]==20 and state["surfaceMining"] is None
        path.write_text(json.dumps(raw),encoding="utf-8")
        state=hud_request()[1]
        assert state["surfaceMining"]["heading"]==20
        # Explicit loss of coordinates, contradictory body, or supercruise
        # prevents saving even if there was an earlier qualified fix.
        for changed in ({**raw,"Flags":1<<26},{**raw,"BodyName":"Diaba A 2"},{**raw,"Flags":(1<<21)|(1<<4)}):
            path.write_text(json.dumps(changed),encoding="utf-8")
            assert hud_request()[1]["surfaceMining"] is None
        path.write_text(json.dumps(raw),encoding="utf-8")
        assert hud_request()[1]["surfaceMining"] is not None
        hud.publish({**snap,"hudObservation":{**snap["hudObservation"],
            "surfaceInvalidatedAt":now.isoformat()}},surface_directory=directory)
        state=hud_request()[1]
        assert state["surfaceDisplay"] is None and state["surfaceMining"] is None and "mining" not in target_projection(state,selection,connected=True,age=0,browser=True)
    finally:
        hud.close()

# Drive at repeated fast-poll cadence with partial Status writes and
# a slow journal publication interleaved. The same snapshot drives the
# controller's surface position, both compasses, and mining intelligence.
with TemporaryDirectory() as tmp:
    from hud_bridge import SURFACE_DISPLAY_GRACE
    folder=Path(tmp)
    path=folder/"Status.json"
    now=datetime.now(timezone.utc)
    loaded=(now-timedelta(seconds=30)).isoformat()
    fake_clock=[200.]
    raw={"event":"Status","timestamp":(now-timedelta(seconds=1)).isoformat(),
         "Flags":(1<<26)|(1<<21),"BodyName":"Diaba A 1",
         "Latitude":-22.0,"Longitude":-41.0,"Heading":20,"PlanetRadius":1000000}
    def put(raw):
        path.write_text(json.dumps(raw),encoding="utf-8")
    def omit(raw,*keys):
        return {k:v for k,v in raw.items() if k not in keys}
    put(raw)
    snap={**surface_snapshot,"dashboard":{"status":"changing"},
          "hudObservation":{"loadAt":loaded,"dashboardInvalidatedAt":loaded,
                            "surfaceInvalidatedAt":loaded,"epoch":"moving-srv","latest":0}}
    hud=HudBridge(port=0,clock=lambda:fake_clock[0])
    url=hud.start()
    try:
        # Startup during a slow-reader rewrite no longer waits for another
        # journal tick before the fast direct read acquires the exact body.
        hud.publish(snap,surface_directory=folder)
        state=hud_request()[1]
        assert state["surfaceDisplay"]["heading"]==20 and state["surfaceMining"]["heading"]==20
        expected=None
        for i in range(24):
            fake_clock[0]+=.1
            live={**raw,"Latitude":-22.0+i*.004,"Heading":20+i}
            put(live)
            hud.publish({**snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
            state=hud_request()[1]
            assert state["surfaceDisplay"]["latitude"]==live["Latitude"]
            assert state["surfaceMining"]["latitude"]==live["Latitude"]
            expected=state["surfaceDisplay"]
            # Alternate truncated data, valid incomplete JSON, missing
            # BodyName, and transient loss of HasLatLong while still in SRV.
            for mode in range(4):
                fake_clock[0]+=.1
                if mode==0:path.write_text("{",encoding="utf-8")
                elif mode==1:put(omit(live,"Latitude","Longitude"))
                elif mode==2:put(omit(live,"BodyName"))
                else:put({**live,"Flags":1<<26})
                if i%2==0:
                    hud.publish({**snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
                state=hud_request()[1]
                assert state["surfaceMining"] is None and state["surfaceRead"]["state"]=="brief_surface_gap",(i,mode,state["surfaceRead"])
                assert state["surfaceDisplay"]==expected
                frame=target_projection(state,selection,connected=True,age=0,browser=True)
                assert all(frame["mining"][k]["nav"]["relative"] is not None for k in ("center","deposit"))
            # Valid new coordinates must not wait for the debounce interval;
            # a missing optional reading is held only for display.
            fake_clock[0]+=.1
            new_heading=live["Heading"]
            put(omit({**live,"Latitude":live["Latitude"]+.001},"Heading","PlanetRadius"))
            state=hud_request()[1]
            assert state["surfaceDisplay"]["latitude"]==live["Latitude"]+.001
            assert state["surfaceDisplay"]["heading"]==new_heading
            assert "Heading" not in state["surfaceMining"] and "heading" not in state["surfaceMining"]
            assert set(state["surfaceRead"]["retainedFields"])=={"heading","planetRadius"}
        # Missing heading/radius cannot acquire a rolling lease simply
        # because lat/long remain valid and keep updating.
        fake_clock[0]+=SURFACE_DISPLAY_GRACE+.01
        put(omit(raw,"Heading","PlanetRadius"))
        state=hud_request()[1]
        assert state["surfaceDisplay"] is not None and state["surfaceMining"] is not None
        assert "heading" not in state["surfaceDisplay"] and "planetRadius" not in state["surfaceDisplay"]
        # Neither repeated partial updates nor a parked file can extend
        # an incomplete-display lease. A true stationary full sample works.
        put(omit(raw,"BodyName","Latitude","Longitude"))
        fake_clock[0]+=SURFACE_DISPLAY_GRACE+.01
        state=hud_request()[1]
        assert state["surfaceDisplay"] is None and state["surfaceMining"] is None
        put(raw)
        state=hud_request()[1];assert state["surfaceMining"] is not None
        # Mild positive Elite/Windows clock skew affects the display only;
        # a future timestamp cannot authorize an actual capture.
        fixed_utc=datetime.now(timezone.utc)
        with patch("hud_bridge.datetime",wraps=datetime) as bridge_time:
            bridge_time.now.return_value=fixed_utc
            future={**raw,"timestamp":(fixed_utc+timedelta(seconds=1)).isoformat()}
            put(future)
            hud.publish({**snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
            state=hud_request()[1]
            assert state["surfaceDisplay"] is not None and state["surfaceMining"] is None
            assert state["surfaceRead"]["state"]=="clock_lead_display_only"
            put({**raw,"timestamp":(fixed_utc+timedelta(seconds=20)).isoformat()})
            state=hud_request()[1];assert state["surfaceDisplay"] is None and state["surfaceMining"] is None
        # Explicit mode transitions or contradictory body identity never hold
        # an earlier pointer, even within the grace interval.
        for changed in ({**raw,"Flags":(1<<26)|(1<<21)|(1<<4)},
                        {**raw,"BodyName":"Diaba A 2"},
                        {**raw,"Flags":1<<24}):
            put(raw)
            hud.publish({**snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
            assert hud_request()[1]["surfaceDisplay"] is not None
            put(changed)
            state=hud_request()[1]
            assert state["surfaceDisplay"] is None and state["surfaceMining"] is None
        # Even a clearing + re-acquisition of the identical journal tuple
        # while a fast file read is in progress cannot publish its old fix.
        put(raw)
        hud.publish({**snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
        assert hud_request()[1]["surfaceDisplay"] is not None
        def leave_and_return(directory):
            old=status_snapshot(directory)
            hud.publish({**snap,"hudCompatibilityReady":False},surface_directory=folder)
            hud.publish({**snap,"dashboard":old},surface_directory=folder)
            return old
        with patch("hud_bridge.status_snapshot",side_effect=leave_and_return):
            state=hud_request()[1]
            assert state["surfaceDisplay"] is None and state["surfaceMining"] is None
        assert hud_request()[1]["surfaceMining"] is not None
    finally:
        hud.close()
print("Moving SRV: repeated complete/partial reads, slow publisher, optional fields, bounded clock lead, no stale capture and generation fence passed")

# Actual Rhino journal shape: no Ship Cargo event after ship swap, two
# transfers of 67 and 68 and SRV-only Cargo events. Replaying those entries
# reconstructs the observed 135t without pretending the earlier hold was empty.
from inventory import ShipInventory
from hud_bridge import project_state
inv=ShipInventory()
when=datetime.now(timezone.utc)-timedelta(minutes=3)
def observe_rhino(kind,**fields):
    global when
    when+=timedelta(seconds=1)
    inv.observe({"timestamp":when.isoformat(),"event":kind,**fields},"Synthetic")
observe_rhino("LoadGame",Ship="Corsair",ShipID=114)
load=when.isoformat()
observe_rhino("Cargo",Vessel="Ship",Count=0,Inventory=[])
observe_rhino("ShipyardSwap",ShipID=122)
observe_rhino("Loadout",Ship="anacondamkii",ShipID=122,ShipName="Test",CargoCapacity=480,
    UnladenMass=2047.7,MaxJumpRange=34.32,FuelCapacity={"Main":64,"Reserve":1.08})
observe_rhino("LaunchSRV",SRVType="mev_rhino",PlayerControlled=True)
for n in (67,68):
    observe_rhino("MiningRefined",Type="monazite")
    observe_rhino("Cargo",Vessel="SRV",Count=n)
    observe_rhino("CargoTransfer",Transfers=[{"Type":"monazite","Count":n,"Direction":"toship"}])
    observe_rhino("Cargo",Vessel="SRV",Count=0)
assert inv.cargo is None and inv.snapshot()["mothershipCargo"]["items"]=={"monazite":135}
snap={**surface_snapshot,"inventory":inv.snapshot(),"dashboard":{"status":"observed",
    "timestamp":when.isoformat(),"Flags":1<<26,"cargo":0},
    "hudObservation":{"loadAt":load,"dashboardInvalidatedAt":load}}
state=project_state(snap,"test")
assert state["cargo"] is None and state["cargoDisplay"]["used"]==135
assert state["cargoDisplay"]["partial"] and state["cargoDisplay"]["free"] is None
assert state["shipDisplay"]["mothership"] and state["shipDisplay"]["cargo"]==135
from cargo_mining_frame import cargo_mining_frame
from combat_frame import combat_frame
assert cargo_mining_frame(state,connected=True,age=0)["cargo"]["partial"] is True
assert combat_frame(state,connected=True,age=0,own=state["ship"],status=state["status"])["own"]["status"]["cargoPartial"]
observe_rhino("DockSRV")
observe_rhino("Cargo",Vessel="Ship",Count=135,Inventory=[{"Name":"monazite","Count":135}])
assert inv.cargo["count"]==135 and inv.snapshot()["mothershipCargo"] is None
observe_rhino("LaunchSRV",SRVType="mev_rhino",PlayerControlled=True)
observe_rhino("CargoTransfer",Transfers=[{"Type":"monazite","Count":10,"Direction":"toship"}])
assert inv.snapshot()["mothershipCargo"]=={"timestamp":when.isoformat(),"items":{"monazite":145},"partial":False}
assert inv.cargo is None
observe_rhino("CargoTransfer",Transfers=[{"Type":"monazite","Count":5,"Direction":"tosrv"}])
assert inv.snapshot()["mothershipCargo"]["items"]=={"monazite":140}
observe_rhino("ShipyardSwap",ShipID=123)
assert inv.snapshot()["mothershipCargo"] is None
print("Parked compass, Rhino transfer replay, full/partial hold and authority isolation passed")

# Restart persistence is only a private, scope-matched display observation.
# No saved cargo, current mass or route authority can be restored from it.
with TemporaryDirectory() as tmp:
    directory=Path(tmp)
    now=datetime.now(timezone.utc)
    stamp_=(now-timedelta(seconds=1)).isoformat()
    base={"commander":"Synthetic","system":{"address":"123"},"ship":{"shipId":122,
        "timestamp":stamp_,"fuelCapacity":64,"fuelReserveCapacity":1.08},
        "shipDisplay":{"timestamp":stamp_,"fuelMain":61,"fuelReserve":.4,"pips":[2,4,0],
                       "cargo":123,"currentMass":999,"shieldsUp":True}}
    snap={"hudObservation":{"loadAt":stamp_}}
    hud=HudBridge(port=0,preferences_root=directory)
    hud.retain_mothership_readings(snap,base,directory)
    hud.close()
    restarted=HudBridge(port=0,preferences_root=directory)
    try:
        detached={**base,"shipDisplay":{"timestamp":stamp_,"mothership":True,"cargo":135}}
        restarted.retain_mothership_readings(snap,detached,directory)
        assert detached["shipDisplay"]["fuelMain"]==61 and detached["shipDisplay"]["cargo"]==135
        assert "currentMass" not in detached["shipDisplay"]
        other={**base,"ship":{**base["ship"],"shipId":123},"shipDisplay":{"timestamp":stamp_,"mothership":True}}
        restarted.retain_mothership_readings(snap,other,directory)
        assert "fuelMain" not in other["shipDisplay"]
    finally:
        restarted.close()
print("Private mothership reading cache survives restart without restoring authority")

# Same-body cockpit flight following an SRV dock uses the same bounded
# display stability as the Rhino, not the shorter legacy flight lease.
with TemporaryDirectory() as tmp:
    folder=Path(tmp);path=folder/"Status.json"
    now=datetime.now(timezone.utc);loaded=(now-timedelta(seconds=40)).isoformat()
    docked=(now-timedelta(seconds=2)).isoformat()
    raw={"event":"Status","timestamp":(now-timedelta(seconds=1)).isoformat(),
         "Flags":(1<<24)|(1<<21),"BodyName":"Diaba A 1","Latitude":-22.0,"Longitude":-41.0,"Heading":70,"PlanetRadius":1000000}
    fake_clock=[500.]
    def put(value):path.write_text(json.dumps(value),encoding="utf-8")
    put({**raw,"Flags":(1<<26)|(1<<21),"timestamp":loaded,"Heading":20})
    snap={**surface_snapshot,"hudObservation":{"loadAt":loaded,"dashboardInvalidatedAt":loaded,
          "surfaceInvalidatedAt":loaded,"epoch":"ship-return","latest":0}}
    hud=HudBridge(port=0,clock=lambda:fake_clock[0]);url=hud.start()
    try:
        hud.publish({**snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
        assert hud_request()[1]["surfaceDisplay"]["heading"]==20
        # Journal dock invalidates the SRV fix, even if the slow Status
        # sample is from before docking. The fast reader may reacquire.
        ship_snap={**snap,"hudObservation":{**snap["hudObservation"],"dashboardInvalidatedAt":docked}}
        hud.publish({**ship_snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
        assert hud_request()[1]["surfaceDisplay"] is None
        put(raw)
        state=hud_request()[1];assert state["surfaceDisplay"]["heading"]==70 and state["surfaceMining"]["heading"]==70
        for i in range(12):
            fake_clock[0]+=.1
            current={**raw,"Heading":70+i,"Latitude":-22.0+i*.01}
            put(current);hud.publish({**ship_snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
            live=hud_request()[1];assert live["surfaceDisplay"]["heading"]==70+i
            for gap in ({k:v for k,v in current.items() if k not in ("BodyName","Latitude","Longitude")},
                        {**current,"Flags":1<<24},None):
                fake_clock[0]+=.3
                if gap is None:path.write_text("{")
                else:put(gap)
                hud.publish({**ship_snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
                state=hud_request()[1]
                assert state["surfaceDisplay"]==live["surfaceDisplay"] and state["surfaceMining"] is None,state["surfaceRead"]
                assert target_projection(state,selection,connected=True,age=0,browser=True)["mining"]["deposit"]["nav"]["relative"] is not None
        fake_clock[0]+=SURFACE_DISPLAY_GRACE+.01
        assert hud_request()[1]["surfaceDisplay"] is None
        put(raw);hud.publish({**ship_snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
        assert hud_request()[1]["surfaceMining"] is not None
        # Transition into SRV without coordinates cannot reuse ship pose;
        # explicit departure and contradictory body remain hard clears.
        for changed in ({**raw,"Flags":1<<26},{**raw,"Flags":(1<<24)|(1<<4)},
                        {**raw,"BodyName":"Diaba A 2"}):
            put(raw);hud.publish({**ship_snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
            assert hud_request()[1]["surfaceDisplay"] is not None
            put(changed);state=hud_request()[1]
            assert state["surfaceDisplay"] is None and state["surfaceMining"] is None
        put(raw);hud.publish({**ship_snap,"dashboard":status_snapshot(folder)},surface_directory=folder)
        fixed=datetime.now(timezone.utc)
        with patch("hud_bridge.datetime",wraps=datetime) as clock:
            clock.now.return_value=fixed
            put({**raw,"timestamp":(fixed+timedelta(seconds=1)).isoformat()})
            state=hud_request()[1]
            assert state["surfaceDisplay"] is not None and state["surfaceMining"] is None
    finally:hud.close()
print("Flying main-ship surface continuity following Rhino dock, bounded display-only hold and transition/clock guards passed")

# Real bridge + desktop reader: a short incomplete ore-collection append
# must not become a visible disconnect if the complete record settles in
# this poll. This synthetic fixture uses no private journal or live services.
with TemporaryDirectory() as tmp:
    directory=Path(tmp)
    journal=directory/"Journal.2026-12-13T100000.01.log"
    def ore_row(kind,**fields):
        return (json.dumps({"event":kind,"timestamp":datetime.now(timezone.utc).isoformat(),**fields})+"\n").encode()
    def ore_append(raw):
        with journal.open("ab") as stream:stream.write(raw)
    ore_append(ore_row("Fileheader",gameversion="4.5.0.2",part=1)+
        ore_row("LoadGame",Commander="Synthetic",GameMode="Solo",Ship="sidewinder",ShipID=42)+
        ore_row("Location",StarSystem="Example",SystemAddress=123)+
        ore_row("Loadout",Ship="sidewinder",ShipID=42,CargoCapacity=20)+
        ore_row("LaunchSRV",SRVType="mev_rhino",PlayerControlled=True))
    reader=JournalReader(directory,shadow_surveyor=Shadow())
    reader.poll()
    ore_append(ore_row("Cargo",Vessel="SRV",Count=0,Inventory=[]))
    _,sample=desktop.Desktop.read(reader,directory)
    assert sample["hudCompatibilityReady"]
    hud=HudBridge(port=0)
    url=hud.start()
    try:
        hud.publish(sample)
        initial=hud_request()[1]
        assert initial["sessionId"]
        for count in range(1,5):
            row=ore_row("MiningRefined",Type="$monazite_name;",Type_Localised="Monazite")
            ore_append(row[:-5])
            with patch("journal_reader.sleep",side_effect=lambda _:ore_append(row[-5:]),create=True) as settle:
                _,sample=desktop.Desktop.read(reader,directory)
            hud.publish(sample)
            code,state=hud_request()
            assert code==200 and state["sessionId"]==initial["sessionId"], "Short live ore append disconnected the HUD"
            settle.assert_called_once()
            assert sample["miningSession"]["refinedTons"]==count
            assert reader.mining.snapshot(None,datetime.now(timezone.utc).timestamp())["refinedTons"]==count
        # A record that does not settle must still invalidate the bridge,
        # even when the preceding state was good. No fake freshness.
        row=ore_row("MiningRefined",Type="monazite")
        ore_append(row[:-5])
        with patch("journal_reader.sleep",create=True) as settle:
            _,sample=desktop.Desktop.read(reader,directory)
        assert settle.call_count<=3 and sample["liveAppendCatchup"] and sample["unread"]
        assert not sample["hudCompatibilityReady"]
        hud.publish(sample)
        assert hud_request()[0]==503
        ore_append(row[-5:])
        _,sample=desktop.Desktop.read(reader,directory)
        hud.publish(sample)
        assert hud_request()[0]==200 and sample["miningSession"]["refinedTons"]==5
        # A short-settled journal record can also be a real shutdown.
        # Never retain the previous frame as a substitute for reading it.
        row=ore_row("Shutdown")
        ore_append(row[:-5])
        with patch("journal_reader.sleep",side_effect=lambda _:ore_append(row[-5:]),create=True):
            _,sample=desktop.Desktop.read(reader,directory)
        hud.publish(sample)
        assert sample["observation"]["shutdown_observed"] and hud_request()[0]==503
    finally:
        hud.close()
print("Short live ore append settles with real HUD HTTP continuity; incomplete tails and shutdown fail closed")

# Elite restart directly into a Rhino: use a durable, scoped display-only
# baseline and replay signed transfers; never mutate raw identity/cargo.
from mothership_continuity import MothershipContinuity
from copy import deepcopy
from mining_session import hold_from_inventory
with TemporaryDirectory() as tmp:
    root_=Path(tmp);journal=root_/"journal";journal.mkdir()
    observed=datetime.now(timezone.utc)-timedelta(minutes=5)
    def at(n):return (observed+timedelta(seconds=n)).isoformat()
    def ev(inv,n,kind,**fields):
        inv.observe({"timestamp":at(n),"event":kind,**fields},"Synthetic")
    def publication(inv,loaded,n,*,system="123",commander="Synthetic",dash=None):
        snap={**surface_snapshot,"observation":{"commander":commander,"system":"Diaba","timestamp":at(n)},
              "inventory":inv.snapshot(),"navigationObservation":{"system":{"source":"Location","name":"Diaba",
                 "address":system,"coordinates":[1,2,3],"observedAt":at(n)}},
              "hudObservation":{"loadAt":at(loaded),"dashboardInvalidatedAt":at(loaded)},"dashboard":dash or {"status":"missing"}}
        # Project via actual Scout compatibility bridge; cover no route mutation.
        state=project_state(snap,"new-local-session")
        assert state is not None
        return snap,state
    def save(cache,inv,loaded,n,**kwargs):
        snap,state=publication(inv,loaded,n,**kwargs)
        authority=(deepcopy(state["ship"]),deepcopy(state["cargo"]),deepcopy(state["status"]))
        cache.apply(snap,state,journal)
        assert (state["ship"],state["cargo"],state["status"])==authority
        return state
    before=ShipInventory()
    ev(before,0,"LoadGame",Ship="anacondamkii",ShipID=122)
    ev(before,1,"Loadout",Ship="anacondamkii",ShipID=122,ShipName="Test mothership",CargoCapacity=480,
       FuelCapacity={"Main":64,"Reserve":1.08},MaxJumpRange=34.32)
    ev(before,2,"Cargo",Vessel="Ship",Count=110,Inventory=[{"Name":"monazite","Count":100},{"Name":"drones","Count":10}])
    cache=MothershipContinuity(root_,lambda:500)
    live=save(cache,before,0,3,dash={"status":"observed","timestamp":at(3),"Flags":(1<<24)|(1<<3),
        "Flags2":0,"cargo":110,"fuel":{"FuelMain":61,"FuelReservoir":.4},"pips":[2,4,0]})
    assert live["cargo"]["used"]==110 and live["shipDisplay"]["fuelMain"]==61
    assert (root_/"last-ship-hold-display.json").is_file()
    ev(before,4,"LaunchSRV",SRVType="mev_rhino",PlayerControlled=True,ID=700)
    ev(before,5,"CargoTransfer",Transfers=[{"Type":"monazite","Count":20,"Direction":"toship"}])
    parked=save(cache,before,0,6)
    assert parked["cargo"] is None and parked["cargoDisplay"]["used"]==130
    cache.apply({"status":"observed","unread":False,"observation":{"commander":"Synthetic","shutdown_observed":True},
                 "inventory":before.snapshot()},None,journal)
    # Separate persisted copy: a bare same-ship cockpit restart keeps metadata
    # and hold; a newly observed count discards the obsolete breakdown.
    cockpit_root=root_/"cockpit";cockpit_root.mkdir()
    (cockpit_root/"last-ship-hold-display.json").write_bytes((root_/"last-ship-hold-display.json").read_bytes())
    cockpit=ShipInventory();ev(cockpit,10,"LoadGame",Ship="anacondamkii",ShipID=122)
    cockpit_cache=MothershipContinuity(cockpit_root,lambda:550)
    bare=save(cockpit_cache,cockpit,10,11)
    assert bare["shipDisplay"]["retainedShip"]["cargoCapacity"]==480
    assert bare["cargoDisplay"]["used"]==130 and bare["cargoDisplay"]["lastObserved"]
    count=save(cockpit_cache,cockpit,10,12,dash={"status":"observed","timestamp":at(12),
        "Flags":1<<24,"Flags2":0,"cargo":44})
    assert count["cargoDisplay"]["used"]==44 and "items" not in count["cargoDisplay"]
    # Malformed/oversize local state cannot prevent a qualified publication.
    corrupt_root=root_/"corrupt";corrupt_root.mkdir()
    for payload in (b"not JSON",b" "*65537):
        (corrupt_root/"last-ship-hold-display.json").write_bytes(payload)
        result=save(MothershipContinuity(corrupt_root,lambda:560),cockpit,10,12)
        assert not (result.get("shipDisplay") or {}).get("retainedShip")
    # New Elite session has only Rhino identity. New Scout instance restores.
    def rhino(loaded,transfers):
        inv=ShipInventory()
        ev(inv,loaded,"LoadGame",Ship="MEV_Rhino",ShipID=700)
        for sec,items in transfers:
            ev(inv,sec,"CargoTransfer",Transfers=items)
        return inv
    steps=[(12,[{"Type":"drones","Count":4,"Direction":"tosrv"}]),
           (13,[{"Type":"monazite","Count":25,"Direction":"toship"}])]
    direct=rhino(10,steps)
    assert direct.ship_id==700 and direct.cargo is None and hold_from_inventory(direct.snapshot()) is None
    restored=save(MothershipContinuity(root_,lambda:600),direct,10,14)
    assert restored["ship"]["shipId"]==700 and restored["cargo"] is None and restored["status"] is None
    assert restored["shipDisplay"]["mothership"] and restored["shipDisplay"]["assumedMothership"]
    assert restored["shipDisplay"]["retainedShip"]["name"]=="Test mothership"
    assert restored["shipDisplay"]["retainedShip"]["fuelCapacity"]==64
    assert restored["shipDisplay"]["fuelMain"]==61 and restored["shipDisplay"]["cargo"]==151
    assert restored["cargoDisplay"]["lastObserved"] and restored["cargoDisplay"]["used"]==151
    assert restored["cargoDisplay"]["capacity"]==480 and restored["cargoDisplay"]["limpets"]==6
    assert restored["cargoDisplay"]["items"]==[{"key":"monazite","name":"monazite","count":145}]
    assert "currentMass" not in restored["shipDisplay"] and "currentJumpRange" not in restored["shipDisplay"]
    frame_=combat_frame(restored,connected=True,age=0,own=restored["ship"],status=restored["status"])
    assert frame_["own"]["ship"]["name"]=="Test mothership" and frame_["own"]["assumedMothership"]
    assert frame_["own"]["status"]["cargo"]==151
    frame_c=cargo_mining_frame(restored,connected=True,age=0)["cargo"]
    assert frame_c["lastObserved"] and frame_c["used"]==151 and "missionNeeds" not in frame_c
    # Repeat exact replay, including another Scout process, must NOT add 21 again.
    for i in range(2):
        replay=save(MothershipContinuity(root_,lambda:700+i),rhino(10,steps),10,14)
        assert replay["cargoDisplay"]["used"]==151 and replay["cargoDisplay"]["limpets"]==6
    second=rhino(20,[(21,[{"Type":"monazite","Count":9,"Direction":"toship"}])])
    cache2=MothershipContinuity(root_,lambda:800)
    assert save(cache2,second,20,22)["cargoDisplay"]["used"]==160
    # Actual Cargo observation supersedes assumptions, including an empty hold.
    ev(second,23,"Cargo",Vessel="Ship",Count=0,Inventory=[])
    empty=save(cache2,second,20,24)
    assert empty["cargoDisplay"]["used"]==0
    ev(second,25,"CargoTransfer",Transfers=[{"Type":"monazite","Count":12,"Direction":"toship"}])
    assert save(cache2,second,20,26)["cargoDisplay"]["used"]==12
    # An invalid transfer leaves a last-known hold, not a negative or invented count.
    ev(second,27,"CargoTransfer",Transfers=[{"Type":"monazite","Count":999,"Direction":"tosrv"}])
    assert save(cache2,second,20,28)["cargoDisplay"]["used"]==12
    # Different commander, folder, system or Rhino never borrows this ship.
    for kwargs in ({"commander":"Different"},{"system":"456"}):
        other=save(MothershipContinuity(root_,lambda:900),rhino(30,[]),30,31,**kwargs)
        assert not (other.get("shipDisplay") or {}).get("assumedMothership")
    other_inv=ShipInventory();ev(other_inv,30,"LoadGame",Ship="MEV_Rhino",ShipID=701)
    assert not (save(MothershipContinuity(root_,lambda:900),other_inv,30,31).get("shipDisplay") or {}).get("assumedMothership")
    snap,wrong=publication(rhino(30,[]),30,31);MothershipContinuity(root_,lambda:900).apply(snap,wrong,root_/"other")
    assert not (wrong.get("shipDisplay") or {}).get("assumedMothership")
    # Explicit return to same ship with no new manifest restores the last hold
    # only for display. A different observed ship drops the old hold.
    ev(second,29,"DockSRV",SRVType="mev_rhino",ID=700)
    ev(second,30,"Loadout",Ship="anacondamkii",ShipID=122,ShipName="Test mothership",CargoCapacity=480,
       FuelCapacity={"Main":64,"Reserve":1.08},MaxJumpRange=34.32)
    returned=save(cache2,second,20,31)
    assert returned["ship"]["shipId"]==122 and returned["cargo"] is None
    assert returned["cargoDisplay"]["used"]==12 and returned["cargoDisplay"]["lastObserved"]
    ev(second,32,"Cargo",Vessel="Ship",Count=3,Inventory=[{"Name":"silver","Count":3}])
    assert save(cache2,second,20,33)["cargo"]["used"]==3
    ev(second,34,"ShipyardSwap",ShipID=222)
    ev(second,35,"Loadout",Ship="Corsair",ShipID=222,ShipName="New ship",CargoCapacity=100)
    new=save(cache2,second,20,36)
    assert new["ship"]["name"]=="New ship" and new["cargoDisplay"] is None
    # A persisted shipyard/death fence with no state also invalidates the cache.
    ev(second,37,"Died")
    cache2.apply({"status":"observed","unread":False,"observation":{"commander":"Synthetic"},
                  "inventory":second.snapshot()},None,journal)
    assert not (save(cache2,rhino(40,[]),40,41).get("shipDisplay") or {}).get("assumedMothership")
print("Cross-Elite/Scout Rhino restart: retained identity, capacity, fuel, signed transfers, no replay duplication, absolute/zero replacement and authority isolation passed")

# AX equipment is sourced from the exact active Loadout tracker, not
# imported plans, target scans, prior ships or the retained mothership.
from combat_frame import project_ax_equipment
from ax_equipment import classify
ax_inv=ShipInventory()
ax_start=datetime.now(timezone.utc)-timedelta(seconds=20)
def ax_at(n):return (ax_start+timedelta(seconds=n)).isoformat()
def ax_event(n,kind,**kwargs):
    ax_inv.observe({"timestamp":ax_at(n),"event":kind,**kwargs},"Synthetic")
ax_event(0,"LoadGame",Commander="Synthetic",Ship="typex",ShipID=88)
ax_modules=[
    {"Slot":"MediumHardpoint1","Item":"$Hpt_Guardian_GaussCannon_Fixed_Medium;"},
    {"Slot":"MediumHardpoint2","Item":"hpt_guardian_gausscannon_fixed_medium"},
    {"Slot":"LargeHardpoint1","Item":"hpt_atmulticannon_fixed_large_v2"},
    {"Slot":"LargeHardpoint2","Item":"hpt_multicannon_fixed_large"},
    {"Slot":"TinyHardpoint1","Item":"hpt_causticsinklauncher_turret_tiny"},
    {"Slot":"TinyHardpoint2","Item":"hpt_antiunknownshutdown_tiny"},
    {"Slot":"TinyHardpoint3","Item":"hpt_xenoscanner_basic_tiny"},
    {"Slot":"Slot01_Size3","Item":"int_repairer_size3_class5"},
    {"Slot":"Slot02_Size3","Item":"int_guardianmodulereinforcement_size3_class1"},
    {"Slot":"TinyHardpoint4","Item":"hpt_atmulticannon_fake_unknown"},
]
ax_event(1,"Loadout",Ship="typex",ShipID=88,ShipName="AX test ship",CargoCapacity=12,Modules=ax_modules)
def ax_snapshot(n,**changes):
    return {**surface_snapshot,"observation":{"commander":"Synthetic","timestamp":ax_at(n),"system":"Diaba"},
        "inventory":ax_inv.snapshot(),"shipEngineering":ax_inv.ship_engineering.snapshot(),
        "hudObservation":{"loadAt":ax_at(0),"dashboardInvalidatedAt":ax_at(0)},
        "dashboard":{"status":"observed","timestamp":ax_at(n),"Flags":(1<<24)|(1<<6),"Flags2":0},
        **changes}
ax_snap=ax_snapshot(2)
ax_state=project_state(ax_snap,"ax-test")
fitted=ax_state["axEquipment"]
assert fitted["shipId"]==88 and fitted["shipName"]=="AX test ship"
assert fitted["groups"]=={
    "offense":[{"name":"Enhanced AX Multi-cannon","count":1},{"name":"Guardian Gauss Cannon","count":2}],
    "defense":[{"name":"Caustic Sink Launcher","count":1},{"name":"Guardian Module Reinforcement","count":1},
               {"name":"Shutdown Field Neutraliser","count":1}],
    "special":[{"name":"Auto Field-Maintenance Unit","count":1},{"name":"Xeno Scanner","count":1}]}
assert "shipEngineering" not in ax_state and "rows" not in fitted
bridge_ax=HudBridge(port=0)
ax_url=bridge_ax.start()
try:
    bridge_ax.publish(ax_snap)
    from urllib.request import urlopen
    with urlopen(ax_url+"/v1/state",timeout=2) as reply:
        public_ax=json.load(reply)
    assert public_ax["axEquipment"]==fitted and "shipEngineering" not in public_ax
finally:
    bridge_ax.close()

ax_frame=project_ax_equipment(ax_state)
assert ax_frame["mode"]=="AX" and ax_frame["state"]=="FITTED" and ax_frame["hardpointsDeployed"] is True
assert ax_frame["groups"]==fitted["groups"] and "shipId" not in ax_frame
# Losing a live Status does not clear the still-qualified fitted loadout.
assert "hardpointsDeployed" not in project_ax_equipment({**ax_state,"status":None})
stale={**ax_state,"status":{**ax_state["status"],"timestamp":(ax_start-timedelta(minutes=5)).isoformat()}}
assert "hardpointsDeployed" not in project_ax_equipment(stale)
wrong={**ax_state,"status":{**ax_state["status"],"systemAddress":"456"}}
assert "hardpointsDeployed" not in project_ax_equipment(wrong)
assert project_ax_equipment({**ax_state,"ship":{**ax_state["ship"],"shipId":89}}) is None
assert project_ax_equipment({**ax_state,"source":"edmc"}) is None
for field,value in (("shipId",99),("hull","anaconda"),("status","review")):
    source={**ax_snap["shipEngineering"],field:value}
    assert project_state({**ax_snap,"shipEngineering":source},"ax-test")["axEquipment"] is None
assert project_state({**ax_snap,"shipEngineering":None},"ax-test")["axEquipment"] is None
assert project_state({**ax_snap,"inventory":{**ax_snap["inventory"],"inSrv":True}},"ax-test")["axEquipment"] is None
assert classify("hpt_atmulticannon_fake_unknown") is None
ax_event(3,"ModuleSell",Slot="MediumHardpoint1",SellItem="hpt_guardian_gausscannon_fixed_medium")
assert project_state(ax_snapshot(4),"ax-test")["axEquipment"] is None
# New complete loadout restores current fitted equipment, including no
# recognized AX equipment; an absent loadout remains unknown instead.
ax_event(5,"Loadout",Ship="typex",ShipID=88,Modules=[{"Slot":"MediumHardpoint1","Item":"hpt_multicannon_fixed_medium"}])
none=project_state(ax_snapshot(6),"ax-test")["axEquipment"]
assert none is not None and all(not v for v in none["groups"].values())
ax_event(7,"ShipyardSwap",ShipID=89)
assert project_state(ax_snapshot(8),"ax-test")["axEquipment"] is None
print("AX fitted loadout: exact known equipment, active ship, live hardpoint association, zero fittings, invalidation and local-only projection passed")
