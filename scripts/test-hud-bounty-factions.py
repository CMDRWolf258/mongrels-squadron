"""Issuer attribution, cursor deduplication, partial data and commander scope."""
from pathlib import Path
import sys
import types
import threading
from types import SimpleNamespace

root=Path(__file__).resolve().parents[1]
sys.modules.setdefault("tkinter",types.ModuleType("tkinter"))
sys.path.insert(0,str(root/"downloads/mongrel-hud"))
import mongrel_hud as hud
state={"commander":"Wolf","system":{"address":"123","name":"Fixture"},
    "journalSystem":{"address":"123","system":"Fixture","timestamp":"2026-01-01T00:00:00Z","controllingFaction":"Mongrels"}}
app=SimpleNamespace(store=SimpleNamespace(lock=threading.RLock(),data={"bounty":{"unclaimed":400}},save=lambda:None),
    scout_state=lambda:state,run_bounty=0,run_kills=0,last_bounty=0,run_faction_bounties={},run_faction_commander="",run_faction_partial=False,
    _observe_carrier_live_event=lambda e:None,_observe_carrier_journey_event=lambda e:None,handle_voice_event=lambda e:None)
for name in ("process_scout_event","bounty_ledger","clear_unclaimed_bounties"):
    setattr(app,name,getattr(hud.MongrelHudApp,name).__get__(app))
def event(seq,kind,**fields):
    app.process_scout_event({"type":kind,"commander":"Wolf",**fields},cursor={"sessionId":"test","seq":seq})
def faction():
    return app.bounty_ledger()["controllingFaction"]
award=[{"faction":"Mongrels","amount":1000},{"faction":"Elsewhere","amount":234}]
event(1,"bounty.awarded",totalReward=1234,factionRewards=award)
assert faction()=={"name":"Mongrels","unclaimed":1000,"runEarned":1000,"partial":True}
event(1,"bounty.awarded",totalReward=1234,factionRewards=award)
assert app.bounty_ledger()["runEarned"]==1234
event(2,"bounty.redeemed",amount=300,factionRedemptions=[{"faction":"Mongrels","amount":300}])
assert faction()["unclaimed"]==700 and faction()["runEarned"]==1000
state["journalSystem"]["controllingFaction"]="Elsewhere"
assert faction()["unclaimed"]==234 and faction()["runEarned"]==234
state["commander"]="Another"
assert faction()["unclaimed"]==0 and faction()["runEarned"]==0
state["commander"]="Wolf"
event(3,"bounty.redeemed",amount=100)
assert faction()["unclaimed"]==0 and faction()["partial"]
event(4,"ship.died")
assert app.bounty_ledger()["unclaimed"]==0 and faction()["unclaimed"]==0
assert faction()["runEarned"]==234
event(5,"bounty.awarded",totalReward=1234,factionRewards=award)
assert faction()["unclaimed"]==234
def fail():
    raise OSError("simulated save failure")
app.store.save=fail
try:
    event(6,"bounty.awarded",totalReward=1234,factionRewards=award)
except OSError:
    pass
else:
    raise AssertionError("expected save failure")
assert faction()["unclaimed"]==234 and faction()["runEarned"]==468
assert app.store.data["eventCursor"]["seq"]==5
app.store.save=lambda:None
event(6,"bounty.awarded",totalReward=1234,factionRewards=award)
assert faction()["unclaimed"]==468 and faction()["runEarned"]==702
app.clear_unclaimed_bounties()
assert faction()["unclaimed"]==0 and faction()["runEarned"]==702
state["system"]["address"]="456"
assert "controllingFaction" not in app.bounty_ledger()
print("Faction bounty awards, redemption, unknown entries, duplicate cursor, failed save, death, reset and system/commander scope passed")
