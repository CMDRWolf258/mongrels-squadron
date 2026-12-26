"""Post-release HUD regression cases: native Frontier alert order and local state."""
from __future__ import annotations
import ast
import re
import threading
import time
import types
from pathlib import Path
from typing import Any

path=Path(__file__).resolve().parents[1]/"downloads/mongrel-hud/mongrel_hud.py"
tree=ast.parse(path.read_text(encoding="utf-8"))
names={"_survey_alert_entries","_survey_primary_alert","_render_surveyor_alert_canvas",
       "_render_surveyor_log_canvas","_survey_log_body_label","trade_route_selection","set_trade_route_selection",
       "clear_unclaimed_bounties","bounty_ledger","target_director_settings","set_target_director_settings",
       "mining_compass_mode","set_mining_compass_mode","clear_mining_compass_target"}
methods=[method for obj in tree.body if isinstance(obj,ast.ClassDef)
         for method in obj.body if isinstance(method,ast.FunctionDef) and method.name in names]
assert {method.name for method in methods}==names
scope={"Any":Any,"re":re,"time":time,"tk":types.SimpleNamespace(Canvas=object),
       "HUD_GREEN":"green","HUD_AMBER":"amber","HUD_CYAN":"cyan",
       "HUD_DIM":"dim","HUD_WHITE":"white","HUD_MUTED":"muted"}
for method in methods:
    method.decorator_list=[]
helpers=[node for node in tree.body if isinstance(node,ast.FunctionDef)
         and node.name in ("bounty_faction_scope","hud_journal_system","_normalized_target_director_settings")]
exec(compile(ast.Module(body=helpers+methods,type_ignores=[]),str(path),"exec"),scope)

class Store:
    def __init__(self):
        self.lock=threading.RLock()
        self.data={"bounty":{"unclaimed":2600000}}
        self.saved=0
    def save(self):
        self.saved+=1

class FakeHUD:
    def __init__(self):
        self.store=Store()
        self.run_bounty=4000000
        self.run_kills=5
        self.last_bounty=125000
        self.survey={}
        self.lines=[]
    def scout_state(self):
        return {"exploration":self.survey}
    def _draw_title(self,canvas,title,scale,width,color=None):
        self.lines.append(title)
        return 30
    def _draw_text(self,canvas,x,y,text,scale,font,color,*args):
        self.lines.append(str(text))
    def clip_line(self,value,width):
        return str(value)[:width]

for name in names:
    setattr(FakeHUD,name,staticmethod(scope[name]) if name=="_survey_log_body_label" else scope[name])

class Canvas:
    def create_line(self,*args,**kwargs):
        pass
    def create_rectangle(self,*args,**kwargs):
        pass

FakeHUD.discovery_log_limit=lambda self: "10"
hud=FakeHUD()
assert hud.trade_route_selection()=={"mode":"all","selectedIds":[]}
saved=hud.set_trade_route_selection("custom",["route-a","route-b","route-a"])
assert saved=={"mode":"custom","selectedIds":["route-a","route-b"]}
assert hud.trade_route_selection()==saved
try:
    hud.set_trade_route_selection("custom",["<bad>"])
    raise AssertionError("Invalid route identifiers must be rejected")
except ValueError:
    pass
assert hud.clear_unclaimed_bounties()["unclaimed"]==0
assert hud.bounty_ledger()["runEarned"]==4000000
assert hud.bounty_ledger()["runKills"]==5
assert hud.store.saved==2

system={"id":"first_discovery_system:0","kind":"first_discovery_system","name":"New System"}
body={"id":"first_discovery_body:2","kind":"first_discovery_body","name":"A 2"}
hmc={"id":"hmc_bio:3","kind":"hmc_bio","name":"A 3","biologicalSignals":4}
hud.survey={"system":{"address":"42"},"explorationAlerts":[body,hmc]}
assert hud._survey_alert_entries()[0]=="42"
assert hud._survey_primary_alert("42",[body],0)==(None,False)
assert hud._survey_primary_alert("42",[body,hmc],0)==(hmc,True)
assert hud._survey_primary_alert("42",[body,hmc],8)==(hmc,True)
# A newly identified first-discovery system interrupts lower-priority HMC only.
assert hud._survey_primary_alert("42",[body,hmc,system],9)==(system,True)
assert hud._survey_primary_alert("42",[body,hmc,system],20)==(system,True)
assert hud._survey_primary_alert("42",[body,hmc,system],21)==(hmc,True)
assert hud._survey_primary_alert("42",[body,hmc,system],33)==(hmc,False)
# A later major signal gets its own interval even after a steady cue.
hmc2={"id":"hmc_bio:4","kind":"hmc_bio","name":"A 4","biologicalSignals":2}
assert hud._survey_primary_alert("42",[body,hmc,system,hmc2],34)==(hmc2,True)
assert hud._survey_primary_alert("43",[body,hmc],40)==(hmc,True)

hud.survey={"system":{"address":"43"},"explorationAlerts":[body,hmc]}
hud.lines=[]
hud._render_surveyor_alert_canvas(Canvas(),1,True)
assert "FIRST DISCOVERY · BODY" not in hud.lines
assert "HMC + BIOLOGICAL SIGNALS" in hud.lines
hud.lines=[]
hud._render_surveyor_log_canvas(Canvas(),1,True)
assert "FIRST BODY DISCOVERIES" in hud.lines
assert "HMC + BIO SIGNALS" in hud.lines
assert "EXPLORATION DISCOVERY LOG" in hud.lines

source=path.read_text(encoding="utf-8")
assert '"surveyor_log"' in source
assert 'if should_show and panel_id in {"surveyor_alert", "surveyor_log"}' in source
assert '"EXOBIOLOGY · DETECTED BIO SIGNALS"' in source
assert '"NONE CONFIRMED"' in source
assert 'selection["mode"] == "custom"' in source
assert 'path == "/api/bounties/clear"' in source
print("HUD refinement: alert order, timing, history, route filtering and local bounty correction PASSED")


# Historical service observations remain readable and deduplicated.
service_names={"display_text","display_service_key","display_service_labels"}
service_nodes=[node for node in tree.body if
    (isinstance(node,ast.FunctionDef) and node.name in service_names) or
    (isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and
        t.id=="DISPLAY_SERVICE_FLAGS" for t in node.targets))]
service_scope={"re":re,"Any":Any}
exec(compile(ast.Module(body=service_nodes,type_ignores=[]),str(path),"exec"),service_scope)
labels=service_scope["display_service_labels"]
assert labels(["Interstellar Factors","Interstellar Factors Contact",
               "Interstellar Factors Contact (retired in Live)","Market"])==[
    "Interstellar Factors Contact (retired in Live)","Market"]
assert labels(["Administrative Contact","Record Cleaner"])==["Administrative Contact","Record Cleaner"]

assert labels(["record cleaner", "Record Cleaner", "ADMINISTRATIVE CONTACT", "Administrative Contact"]) == ["Record Cleaner", "Administrative Contact"]
assert labels(["Interstellar Factors"]) == ["Interstellar Factors Contact (retired in Live)"]
assert labels(["Market"]) == ["Market"]
assert labels(["Unverified Service"]) == ["Unverified Service"]
assert labels(["UnderworldContact", "Record Cleaner","underworldcontact"]) == ["Record Cleaner"]
assert labels(["contacts","voucherredemption","blackmarket"]) == ["Contacts","voucherredemption","Black Market"]
assert labels(["UnderworldContactHistory"]) == ["UnderworldContactHistory"]

# Local-only preferences are saved atomically; invalid values cannot overwrite
# existing settings or mutate layout/reporting/navigation state.
director_hud=FakeHUD()
assert director_hud.target_director_settings()=={"mode":"combined","mappingCount":3,"bioCount":3,"bioSort":"value","showCompleted":False}
saved=director_hud.set_target_director_settings({"mode":"biology","mappingCount":5,"bioCount":2,"bioSort":"distance","showCompleted":True,"private":"discard"})
assert saved==director_hud.target_director_settings() and "private" not in saved
assert director_hud.store.saved==1
for bad in ({**saved,"mappingCount":True},{**saved,"bioCount":6},{**saved,"mode":"other"},{**saved,"showCompleted":"true"}):
    try:director_hud.set_target_director_settings(bad)
    except ValueError:pass
    else:raise AssertionError("invalid preferences accepted")
assert director_hud.store.saved==1 and director_hud.target_director_settings()==saved
print("Target Director preferences validation, persistence and local isolation PASSED")

# Activity settings do not alter layout, saved site selections or database.
compass=FakeHUD()
assert compass.mining_compass_mode()=="automatic"
compass.store.data.update({"layout":{"masterVisible":False},"miningBrowserPendingNavigation":{"signal":3},
                           "miningBrowserNavigation":{"signal":5},"activeMiningLocationSignal":3})
assert compass.set_mining_compass_mode("always")=="always"
for invalid in (None,False,{},["always"],"other"):
    try: compass.set_mining_compass_mode(invalid)
    except ValueError: pass
    else: raise AssertionError("invalid compass preference")
assert compass.mining_compass_mode()=="always"
compass.clear_mining_compass_target()
assert compass.store.data["miningCompassLocalIntent"] is False
assert compass.store.data["activeMiningLocationSignal"]==3 and compass.store.data["layout"]=={"masterVisible":False}
assert "miningBrowserNavigation" not in compass.store.data and "miningBrowserPendingNavigation" not in compass.store.data
print("Mining compass settings and clear target preserve saved sites and manual layout PASSED")

# Recovery links never encode pairing credentials or unusable loopback addresses.
import ipaddress
url_helper=next(node for node in tree.body if isinstance(node,ast.FunctionDef)
                and node.name=="controller_connection_urls")
url_scope={"ipaddress":ipaddress,"CONTROLLER_STABLE_URL":"http://mongrel-hud.local:43858",
           "CONTROLLER_PORT":43858,"local_ipv4":lambda:"192.168.1.20"}
exec(compile(ast.Module(body=[url_helper],type_ignores=[]),str(path),"exec"),url_scope)
controller_urls=url_scope["controller_connection_urls"]
stable="http://mongrel-hud.local:43858"
assert controller_urls()==(stable,"http://192.168.1.20:43858")
for address in ("127.0.0.1","0.0.0.0","224.0.0.1","255.255.255.255","::1","invalid"):
    assert controller_urls(address)==(stable,None)
assert controller_urls("10.0.0.28")== (stable,"http://10.0.0.28:43858")
print("Controller setup and recovery URL validation PASSED")
