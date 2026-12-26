"""Cross-application fixture for the optional squadron BGS read projection."""
import json
import subprocess
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"standalone/scout"))
sys.path.insert(0,str(ROOT/"downloads/mongrel-hud"))
sys.modules.setdefault("tkinter",types.ModuleType("tkinter"))
from hud_website_feed import project_scout_bgs,scope_scout_bgs,project_hud_feed
import mongrel_hud as hud

now=datetime.now(timezone.utc)
old=(now-timedelta(days=6)).isoformat()
recent=(now-timedelta(days=1)).isoformat()
latest=(now-timedelta(minutes=2)).isoformat()
future=(now+timedelta(minutes=2)).isoformat()
# Capture actual server module output, not a reimplementation of its schema.
fixture={"systems":{
    "Test":{"event":"FSDJump","system":"Test","systemAddress":123,"updatedAt":recent,
            "population":6350000000,"governmentLocalized":"Democracy","securityLocalized":"Low Security",
            "systemFaction":{"name":"Regiment of Imperial Mongrels"},"scoutLabel":"PRIVATE-REPORTER","scoutTokenId":"PRIVATE-TOKEN",
            "factions":[{"name":"Regiment of Imperial Mongrels","influence":71.5,"activeStates":["Boom"],"pendingStates":[],"recoveringStates":[]},
                        {"name":"Other","influence":28.5,"activeStates":[],"pendingStates":[],"recoveringStates":[]}]},
    "Remote":{"event":"Location","system":"Remote","systemAddress":456,"updatedAt":recent,"population":0,
             "factions":[{"name":"Regiment of Imperial Mongrels","influence":100,"activeStates":[],"pendingStates":[],"recoveringStates":[]}]},
    "Outside":{"event":"Location","system":"Outside","systemAddress":789,"updatedAt":recent,"population":100,
             "factions":[{"name":"Other","influence":100,"activeStates":[],"pendingStates":[],"recoveringStates":[]}]},
    "Future":{"event":"Location","system":"Future","systemAddress":444,"updatedAt":future,"population":9,
             "factions":[{"name":"Regiment of Imperial Mongrels","influence":100,"activeStates":[],"pendingStates":[],"recoveringStates":[]}]}}}
js="""import {summarizeScoutBgs} from './lib/scout-bgs-display.js';
let input='';for await(const part of process.stdin)input+=part;
console.log(JSON.stringify(summarizeScoutBgs(JSON.parse(input))));"""
server=json.loads(subprocess.check_output(["node","--input-type=module","-e",js],input=json.dumps(fixture).encode(),cwd=ROOT))
assert {r["name"] for r in server}=={"Test","Remote"}
assert "PRIVATE" not in json.dumps(server)
assert next(r for r in server if r["name"]=="Test")["population"]==6350000000
feed={"ok":True,"generatedAt":now.isoformat(),"viewer":{"userId":"owner","commander":"Pilot","access":"member"},
      "mission":{"orders":[],"attention":[]},"trade":{"routes":[]},"scout":{"jobs":[]},"carriers":[],"alerts":[],
      "bgsIntelligence":server}
status,view=project_hud_feed(feed,"owner","Pilot",now)
assert status=="ok" and "userId" not in view["viewer"] and len(view["bgsIntelligence"])==2
assert project_hud_feed(feed,"wrong","Pilot",now)[1] is None
assert project_hud_feed(feed,"owner","Pilot",now+timedelta(minutes=6))[1] is None
assert project_scout_bgs([{**server[0],"updatedAt":future}],now)==[]
scope={"system":{"name":"Test","address":"123"},"status":{"destination":{"name":"Remote","systemAddress":"456"}}}
scoped=scope_scout_bgs(view,scope)
assert {r["name"] for r in scoped["bgsIntelligence"]}=={"Test","Remote"}
assert len(view["bgsIntelligence"])==2
assert not scope_scout_bgs(view,{"system":{"name":"Wrong","address":"123"}})["bgsIntelligence"]
state={**scope,"siteFeed":scoped,"siteFeedStatus":{"ok":True}}
base=hud.display_system_dump({"id64":"123","name":"Test","date":old,"population":6256103320,
    "factions":[{"name":"Regiment of Imperial Mongrels","influence":.67},{"name":"Other","influence":.33}],
    "timestamps":{"factions":old},"stations":[{"name":"Port","type":"Orbis","marketId":123}]},"Test","123")
response={"status":"available","source":"Spansh","data":base,"address":"123","name":"Test"}
selected=hud.project_display_bgs(response,state,"Test","123",False)
assert selected["data"]["population"]==6350000000
assert selected["data"]["bgsFields"]["population"]["source"]=="Squadron Scout"
assert selected["data"]["factions"][0]["influence"]==71.5
assert selected["data"]["stations"]==base["stations"]
assert response["data"]["population"]==6256103320
local={**state,"journalSystem":{"system":"Test","address":"123","timestamp":latest,"population":6400000000}}
assert hud.project_display_bgs(response,local,"Test","123",False)["data"]["population"]==6400000000
assert hud.project_display_bgs(response,{**state,"siteFeedStatus":{"ok":False}},"Test","123",False)["data"]["population"]==6256103320
assert hud.squad_display_bgs(state,"Wrong","123") is None
remote=hud.project_display_bgs({"status":"unavailable","data":None,"address":"456","name":"Remote"},local,"Remote","456",True)
assert remote["source"]=="Squadron Scout" and remote["data"]["partial"] and remote["data"]["population"]==0
print("Squad BGS: website to Scout to HUD, identity, redaction, scope, dated precedence, partial fallback and no mutation passed")
