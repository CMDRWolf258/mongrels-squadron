"""One authoritative Advanced controller model, safe history and portable sets."""
from pathlib import Path
from types import SimpleNamespace
from threading import RLock,Lock,Event
from copy import deepcopy
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
import studio_layout as sl
import studio_opacity as so
import studio_activity as sa
import studio_library as library
from advanced_controller import view,apply,attach_ax_equipment,attach_profile_dashboard
from datetime import datetime, timezone, timedelta
from studio_supervisor import StudioSupervisor

def reject(fn,match=None):
    try:fn()
    except (ValueError,OSError,TypeError) as exc:
        if match:assert match in str(exc),exc
    else:raise AssertionError("invalid edit accepted")

with TemporaryDirectory() as tmp:
    path=Path(tmp)/"studio.json"
    original=sl.replace_panel(sl.defaults(),"combat","targetLoadout",{"visible":True,"x":.42,"scale":1.2,"appearance":"glass"})
    original=sl.replace_panel(original,"exploration","notes",{"visible":True,"x":.63})
    original["enabled"]=True
    sl.save(path,original)
    opacity=so.defaults();opacity["combat"]["targetLoadout"]=.55;so.save(path,opacity)
    activity=sa.defaults();activity["combat"]["targetLoadout"]="intelligent";sa.save(path,activity)
    old=library.current(path);old_legacy={"masterVisible":True,"panels":{"subsystems":{"visible":False},"own":{"visible":False}}}
    controls=SimpleNamespace(lock=Lock(),editor_worker=None,studio=None,editor_status="")
    app=SimpleNamespace(store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),candidate_controls=controls,layout_snapshot=lambda:old_legacy)
    s=StudioSupervisor(app,path,mode="unified");s.enabled=Event();s.retry_requested=Event();s.legacy_hidden=lambda:True
    app.candidate_supervisor=s;pending=Event()
    def get():return view(app,pending=pending)
    def action(body):return apply(app,body,pending=pending)
    def change(panel,**fields):
        cfg=get();return action({"action":"panel","profile":cfg["profile"],"revision":cfg["revision"],"panel":panel,"changes":fields})
    cfg=get();assert cfg["count"]==1 and len([p for g in cfg["groups"] for p in g["panels"]])==27
    assert cfg["legacyDisabled"] and cfg["available"] and cfg["configured"]
    assert s.desired()[0][0]=="combat" and len(s.desired()[0][1])==1
    # Legacy visibility remains untouched and is not the source of Advanced
    # selections. A second device cannot apply a stale full-profile revision.
    result=change("own",visible=True,scale=.85)
    assert result["advancedLayout"]["count"]==2
    assert library.read(library.history(path)[0])==old
    live=library.current(path)
    assert live["opacity"]==old["opacity"] and live["activity"]==old["activity"]
    assert live["layout"]["profiles"]["exploration"]==old["layout"]["profiles"]["exploration"]
    assert live["layout"]["profiles"]["combat"]["targetLoadout"]==old["layout"]["profiles"]["combat"]["targetLoadout"]
    assert old_legacy["panels"]["own"]["visible"] is False and len(s.desired()[0][1])==2
    reject(lambda:action({"action":"panel","profile":"combat","revision":cfg["revision"],"panel":"own","changes":{"visible":False}}),"advanced_layout_changed")
    reject(lambda:action({"action":"panel","profile":"surface","revision":get()["revision"],"panel":"own","changes":{"visible":False}}),"advanced_profile_changed")
    reject(lambda:change("own",visible=1));reject(lambda:change("own",scale=100));reject(lambda:change("own",x=.1))
    reject(lambda:change("unrecognized",visible=True))
    assert library.current(path)==live
    modes={p["key"]:p for g in get()["groups"] for p in g["panels"]}
    assert modes["targetLoadout"]["activitySupported"] is True and modes["own"]["activitySupported"] is False
    assert modes["surfaceNavigation"]["activitySupported"] is False
    assert modes["surfaceNavigation"]["label"]=="Surface Navigation"
    reject(lambda:change("surfaceNavigation",mode="intelligent"))
    before=get()
    result=change("targetLoadout",mode="always")
    assert result["advancedLayout"]["revision"]!=before["revision"]
    after=library.current(path)
    assert after["layout"]==live["layout"] and after["opacity"]==live["opacity"]
    assert after["activity"]["combat"]["targetLoadout"]=="always"
    assert after["activity"]["exploration"]==live["activity"]["exploration"]
    reject(lambda:change("own",mode="intelligent"))
    reject(lambda:change("targetLoadout",mode="invalid"))
    reject(lambda:change("targetLoadout",mode="intelligent",visible=False))
    reject(lambda:action({"action":"panel","profile":"combat","revision":before["revision"],"panel":"targetLoadout","changes":{"mode":"intelligent"}}),"advanced_layout_changed")
    change("targetLoadout",mode="intelligent")
    assert library.current(path)==live
    pending.set();assert get()["studioBusy"];reject(lambda:change("own",visible=False),"studio_open")
    pending.clear();controls.studio=SimpleNamespace(poll=lambda:None)
    reject(lambda:change("own",visible=False),"studio_open")
    controls.studio=None
    assert action({"action":"studio"})["advancedLayout"]["studioBusy"] and pending.is_set()
    pending.clear()
    # Cap remains per profile and backed up before a successful new revision.
    for key in [k for k in sl.PANELS if k not in ("own","targetLoadout")][:8]:change(key,visible=True)
    assert get()["count"]==10
    before=library.current(path);count=len(library.history(path))
    off=next(key for key,row in before["layout"]["profiles"]["combat"].items() if not row["visible"])
    reject(lambda:change(off,visible=True),"maximum is 10")
    assert library.current(path)==before and len(library.history(path))==count
    with patch("studio_library.backup",side_effect=OSError("disk full")):
        reject(lambda:change("own",visible=False),"disk full")
    assert library.current(path)==before
    cfg=get()
    action({"action":"renderer","profile":"combat","revision":cfg["revision"],"enabled":True})
    assert s.enabled.is_set()
    action({"action":"retry"});assert s.retry_requested.is_set()
    action({"action":"renderer","profile":"combat","revision":get()["revision"],"enabled":False})
    assert not s.enabled.is_set() and library.current(path)==before
    app.store.data["profile"]="exploration"
    assert get()["count"]==1
    for profile in ("ax","onfoot"):
        app.store.data["profile"]=profile
        assert get()["count"]==0 and get()["profile"]==profile
        assert next(p["label"] for g in get()["groups"] for p in g["panels"] if p["key"]=="targetLoadout")==("AX Equipment" if profile=="ax" else "On-foot Equipment")
        assert "targetLoadout" in library.WIDE_STARTERS[profile] and "targetLoadout" in library.COMPACT_STARTERS[profile]
        assert next(p["label"] for g in get()["groups"] for p in g["panels"] if p["key"]=="cargo")==("On-foot Backpack" if profile=="onfoot" else sl.TITLES["cargo"])
        if profile=="onfoot":assert next(p["label"] for g in get()["groups"] for p in g["panels"] if p["key"]=="mission")=="On-foot Mission Intelligence"
        if profile=="onfoot":assert "cargo" in library.WIDE_STARTERS[profile] and "cargo" in library.COMPACT_STARTERS[profile]
        previous=library.current(path)
        change("notes",visible=True)
        changed=library.current(path)
        assert changed["layout"]["profiles"][profile]["notes"]["visible"]
        assert all(changed["layout"]["profiles"][p]==previous["layout"]["profiles"][p] for p in sl.PROFILES if p!=profile)
        assert not s.enabled.is_set() and s.desired()[0][0]==profile
        change("notes",visible=False)
    app.store.data["profile"]="exploration"
    # Portable layout sets keep all six profile settings and no app data.
    named=library.named_path(path,"Serenity")
    library.write(named,before)
    assert library.named_sets(path)==[named] and library.read(named)==before
    assert set(json.loads(named.read_text()))=={"schema","layout","opacity","activity"}
    reject(lambda:library.named_path(path,"../evil"));reject(lambda:library.named_path(path,"CON"))
    clone=library.copy_profile(before,"combat","surface")
    assert clone["layout"]["profiles"]["surface"]==before["layout"]["profiles"]["combat"]
    assert clone["opacity"]["surface"]==before["opacity"]["combat"] and clone["activity"]["surface"]==before["activity"]["combat"]
    assert clone["layout"]["profiles"]["exploration"]==before["layout"]["profiles"]["exploration"]
    for profile in sl.PROFILES:
        for mode in ("wide","compact"):
            preset=library.starter_profile(before,profile,mode)
            assert 4<=len(sl.visible_keys(preset["layout"],profile))<=7
            assert preset["opacity"]==before["opacity"] and preset["activity"]==before["activity"]
            assert all(preset["layout"]["profiles"][p]==before["layout"]["profiles"][p] for p in sl.PROFILES if p!=profile)
    assert library.current(path)==before
    malformed=Path(tmp)/"invalid.json";malformed.write_text('{"schema":99}')
    reject(lambda:library.read(malformed))
    malformed.write_bytes(b"x"*(library.MAX_BYTES+1));reject(lambda:library.read(malformed),"too large")
    for _ in range(15):library.backup(path,before)
    assert len(library.history(path))==library.HISTORY_LIMIT
    assert library.read(library.history(path)[0])==before and named.exists()
print("Advanced controller: 27 keys, independent profiles/legacy, revision and Studio race guards, renderer actions, cap, backup-before-write, named/copy/preset/portable layouts and bounded history passed")

# The card and renderer share the same qualified ship-loadout projection.
now=datetime(2026,12,27,12,tzinfo=timezone.utc)
stamp=now.isoformat()
source={"source":"standalone-scout-hud-compatibility","supportedCapabilities":["axEquipment"],
    "ship":{"shipId":7,"type":"Chieftain"},"system":{"address":123},"target":{"pilotName":"Other pilot"},
    "axEquipment":{"shipId":7,"shipName":"Fixture AX","shipType":"Chieftain","observedAt":stamp,
        "groups":{"offense":[{"name":"Guardian Gauss Cannon","count":2}],"defense":[{"name":"Caustic Sink Launcher","count":1}],"special":[]}},
    "status":{"association":"current_journal_session","timestamp":stamp,"systemAddress":123,
              "flags":(1<<24)|(1<<6),"flags2":0,"hardpointsDeployed":True}}
def project(snapshot=source, profile="ax", connected=True):
    return attach_ax_equipment({"profile":profile,"connected":connected,"scout":snapshot},now=now)
fitted=project()["axEquipmentView"]
assert fitted["state"]=="FITTED" and fitted["pilotName"]=="Fixture AX"
assert fitted["groups"]["offense"][0]["count"]==2 and fitted["hardpointsDeployed"] is True
assert "shipId" not in fitted and "target" not in fitted
assert "axEquipmentView" not in project(profile="combat")
assert "axEquipmentView" not in project(profile="surface")
assert project(connected=False)["axEquipmentView"]=={"state":"OFFLINE"}
assert project({**source,"supportedCapabilities":[]})["axEquipmentView"]=={"state":"UNSUPPORTED"}
assert project({**source,"ship":{"shipId":8,"type":"Chieftain"}})["axEquipmentView"]=={"state":"WAITING"}
assert project({**source,"shipDisplay":{"assumedMothership":True}})["axEquipmentView"]=={"state":"WAITING"}
for field in ("onFoot","inSrv"):
    assert project({**source,"status":{**source["status"],field:True}})["axEquipmentView"]=={"state":"WAITING"}
assert project({**source,"axEquipment":None})["axEquipmentView"]=={"state":"WAITING"}
assert "hardpointsDeployed" not in project({**source,"status":{**source["status"],"timestamp":(now-timedelta(seconds=31)).isoformat()}})["axEquipmentView"]
assert "hardpointsDeployed" not in project({**source,"status":{**source["status"],"systemAddress":124}})["axEquipmentView"]
assert project({**source,"axEquipment":{**source["axEquipment"],"groups":{"offense":[],"defense":[],"special":[]}}})["axEquipmentView"]["state"]=="FITTED"
print("AX dashboard: qualified current ship, no target dependency, offline/unsupported/waiting, verified hardpoints and profile isolation passed")

# On-foot controller uses precisely the same projections as the live overlays.
from combat_frame import project_foot, project_foot_equipment
from backpack_frame import project_foot_backpack
foot_status={"association":"current_journal_session","timestamp":stamp,"systemAddress":123,
    "flags":(1<<21)|(1<<22),"flags2":1|(1<<4)|(1<<6),"onFoot":True,
    "bodyName":"Fixture A 1","latitude":-12.34,"longitude":56.78,
    "onFootStatus":{"health":0.91,"oxygen":0.25,"temperatureKelvin":250.5,"gravityG":0.5,
                    "selectedWeapon":"Fixture weapon","ammo":999}}
foot_equipment={"name":"Fixture <loadout>","observedAt":stamp,
    "suit":{"slot":"Suit","name":"Maverick","grade":3,"mods":["Extra Backpack Capacity"]},
    "weapons":[{"slot":"Primary 1","name":"Karma <fixture>","grade":2,"mods":None}],
    "privateId":"do-not-copy"}
foot_backpack={"observedAt":stamp,"totals":[{"category":kind,"count":qty,"missionCount":mission}
    for kind,qty,mission in (("asset",4,0),("good",2,1),("data",0,0),("consumable",1,0))],
    "items":[{"category":"asset","name":"Graphene","count":4,"missionCount":0},
             {"category":"good","name":"Fixture <specimen>","count":2,"missionCount":1},
             {"category":"consumable","name":"Energy cell","count":1,"missionCount":0}],
    "itemsOmitted":0,"locker":{"private":999}}
foot_source={**source,"supportedCapabilities":["footEquipment","footBackpack"],"system":{"address":123,"name":"Fixture system"},
             "status":foot_status,"footEquipment":foot_equipment,"footBackpack":foot_backpack}
def foot_dashboard(snapshot=foot_source, connected=True, profile="onfoot"):
    return attach_profile_dashboard({"profile":profile,"connected":connected,"scout":snapshot},now=now)
d=foot_dashboard()["onFootDashboard"]
assert d["state"]=="OBSERVED" and d["observedAt"]==stamp
assert d["vitals"]==project_foot(foot_source,now) and d["equipment"]==project_foot_equipment(foot_source,now)
assert d["backpack"]==project_foot_backpack(foot_source,now)
assert d["position"]=={"latitude":-12.34,"longitude":56.78} and d["danger"] is True
assert d["system"]=="Fixture system" and d["body"]=="Fixture A 1"
assert d["vitals"]["lowOxygen"] is True and "ammo" not in d["vitals"]
assert "privateId" not in d["equipment"] and "locker" not in d["backpack"]
for profile in ("combat","ax","navigation","surface","exploration"):
    assert "onFootDashboard" not in foot_dashboard(profile=profile)
assert foot_dashboard(connected=False)["onFootDashboard"]=={"state":"OFFLINE","equipment":{"state":"OFFLINE"},"backpack":{"state":"OFFLINE"},"missions":{"state":"OFFLINE"}}
for change in ({"association":"old_session"},{"systemAddress":124},{"timestamp":(now-timedelta(seconds=31)).isoformat()},
               {"timestamp":(now+timedelta(seconds=1)).isoformat()},{"onFoot":False},{"flags2":0},{"flags":1<<26}):
    bad=foot_dashboard({**foot_source,"status":{**foot_status,**change}})["onFootDashboard"]
    assert bad=={"state":"WAITING","equipment":{"state":"WAITING"},"backpack":{"state":"WAITING"},"missions":{"mode":"FOOT","state":"UNSUPPORTED"}},bad
for change in ({"latitude":91},{"longitude":float("nan")},{"flags":1<<22}):
    bad=foot_dashboard({**foot_source,"status":{**foot_status,**change}})["onFootDashboard"]
    assert bad["state"]=="OBSERVED" and "position" not in bad
unknown=foot_dashboard({**foot_source,"status":{**foot_status,"onFootStatus":{"health":0}}})["onFootDashboard"]
assert unknown["vitals"]["health"]==0 and "oxygen" not in unknown["vitals"]
partial=foot_dashboard({**foot_source,"footEquipment":None})["onFootDashboard"]
assert partial["equipment"]=={"state":"WAITING"} and partial["backpack"]["state"]=="OBSERVED"
partial=foot_dashboard({**foot_source,"unsupportedCapabilities":["footBackpack"]})["onFootDashboard"]
assert partial["equipment"]["state"]=="FITTED" and partial["backpack"]=={"state":"UNSUPPORTED"}
partial=foot_dashboard({**foot_source,"supportedCapabilities":[]})["onFootDashboard"]
assert partial["state"]=="OBSERVED" and partial["equipment"]==partial["backpack"]=={"state":"UNSUPPORTED"}
empty={**foot_backpack,"totals":[{**r,"count":0,"missionCount":0} for r in foot_backpack["totals"]],"items":[]}
assert foot_dashboard({**foot_source,"footBackpack":empty})["onFootDashboard"]["backpack"]["state"]=="OBSERVED"
assert foot_dashboard({**foot_source,"footBackpack":None})["onFootDashboard"]["backpack"]=={"state":"WAITING"}
print("On-foot dashboard: shared projections, signed GPS, unknown/zero vitals, independently supported gear/backpack, empty/stale/ship/disconnect clearing and isolation passed")

from foot_mission_frame import project_foot_missions
mission_source={"state":"OBSERVED","currentSystem":"Fixture system","observedAt":stamp,"fullBoard":True,"activeCount":1,"otherCount":2,"rowsOmitted":0,"backpackObservedAt":stamp,"rows":[{"name":"Recover specimen","destinationSystem":"Fixture system","destinationSettlement":"Research Settlement","expiry":(now+timedelta(minutes=90)).isoformat(),"taggedCarried":1}]}
with_mission={**foot_source,"supportedCapabilities":[*foot_source["supportedCapabilities"],"footMissions"],"footMissions":mission_source}
m=foot_dashboard(with_mission)["onFootDashboard"]["missions"]
assert m==project_foot_missions(with_mission,now) and m["rows"][0]["local"] and m["rows"][0]["minutesRemaining"]==90 and m["rows"][0]["taggedCarried"]==1
ship=foot_dashboard({**with_mission,"status":{**foot_status,"onFoot":False}})["onFootDashboard"]
assert ship["state"]=="WAITING" and ship["missions"]["state"]=="OBSERVED" and "taggedCarried" not in ship["missions"]["rows"][0]
assert foot_dashboard({**with_mission,"footMissions":{**mission_source,"currentSystem":"Different"}})["onFootDashboard"]["missions"]["state"]=="WAITING"
assert foot_dashboard({**with_mission,"footMissions":None})["onFootDashboard"]["missions"]["state"]=="WAITING"
print("On-foot mission dashboard: shared projection, deadline, current-system, ship travel and scope fences passed")
