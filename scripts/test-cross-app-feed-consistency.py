"""Offline integration fixture: real website projection -> Scout -> both HUDs."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
import types

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "standalone/scout"), str(ROOT / "experiments/overlay-renderer"),
                str(ROOT / "downloads/mongrel-hud")]
sys.modules.setdefault("tkinter", types.ModuleType("tkinter"))
from website_feed import project as manual_project
from hud_website_feed import project_hud_feed
from operations_frame import operations_frame
from scout_intel_frame import scout_intel_frame
from mongrel_hud import MongrelHudApp

program = """
import assert from 'node:assert/strict';
import {loadActiveMongrelSystems,normalizeScoutCoordinates} from './lib/scout-systems.js';
import {buildScoutJobBoard} from './lib/scout-jobs.js';
import {summarizeTrades,summarizeScoutBoard} from './functions/api/hud/feed.js';
const now = new Date('2026-12-25T22:30:00Z');
const invalid = [null, false, '', '0', {}, NaN, Infinity, 1000001];
for(const x of invalid) assert.equal(normalizeScoutCoordinates([x,0,0]),null);
assert.equal(normalizeScoutCoordinates([0,0]),null);
assert.equal(normalizeScoutCoordinates([0,0,0,0]),null);
assert.deepEqual(normalizeScoutCoordinates([0,-3,4]),{x:0,y:-3,z:4});
const catalog=[
  {name:'Website origin',coords:{x:0,y:0,z:0},coordsSource:'Catalog'},
  {name:'Valid target',coords:{x:-3,y:4,z:0},coordsSource:'Catalog'},
  {name:'Missing target',coords:{x:null,y:0,z:0},coordsSource:'Catalog'},
  {name:'Bad target',coords:{x:false,y:0,z:0},coordsSource:'Catalog'},
];
globalThis.fetch = async ()=>Response.json({systems:catalog});
const systems=await loadActiveMongrelSystems(new Request('https://fixture.invalid'));
assert.equal(systems[2].coords,null);
assert.equal(systems[3].coords,null);
const tokens={tokens:{a:{id:'a',ownerId:'owner',ownerCommander:'Pilot',
  lastSystem:'Website origin',lastCoords:{x:null,y:0,z:0},lastEventAt:now.toISOString()}}};
const env={DAILY_ORDERS:{async get(key){return key==='wolf-bgs-scout-tokens-v1'?tokens:null;},
  async put(){throw Error('Unexpected write in read-only fixture');}}};
const board=await buildScoutJobBoard(env,{systems,viewer:{userId:'owner'},now,timingControl:{},
  scoutSnapshots:{systems:{'Valid target':{starPos:[false,4,0]}}}});
assert.equal(board.summary.coordinates,2);
assert.equal(board.jobs.find(r=>r.system==='Valid target').coordinateSource,'Catalog');
assert.equal(board.viewer.lastScoutLocation.coordinateSource,'Catalog');
assert.deepEqual(board.viewer.lastScoutLocation.coords,{x:0,y:0,z:0});
const scout=summarizeScoutBoard(board);
assert.equal(scout.jobs.find(r=>r.system==='Missing target').coords,null);
assert.equal(scout.jobs.find(r=>r.system==='Bad target').coordinateSource,'');
assert.equal(summarizeScoutBoard({viewer:{lastScoutLocation:{system:'Bad',coords:[false,0,0]}}}).origin,null);
assert.equal(summarizeScoutBoard({jobs:[{system:'Bad',coords:[null,0,0],coordinateSource:'Live Scout'}]}).jobs[0].coords,null);
const trade=summarizeTrades([
  {title:'Zero loop',profitPerTon:80,estimatedLoopProfit:1000000,optimizer:{currentProfit:0,state:'degraded'},
    legs:[{commodity:'Gold',buyPrice:50,sellPrice:25,profitPerTon:-25,tripProfit:-250}]},
  {title:'Signed estimate',profitPerTon:-12,estimatedLoopProfit:-1200},
  {title:'Unknown estimate',profitPerTon:500,estimatedLoopProfit:1000,optimizer:{currentProfit:null},
    legs:[{commodity:'Gold',buyPrice:false,sellPrice:-1,tripProfit:'',profitPerTon:true}]},
  {title:'All unknown',profitPerTon:1e18,estimatedLoopProfit:NaN}
]);
assert.equal(trade.routes[0].loopProfit,0);
assert.equal(trade.routes[1].loopProfit,-1200);
assert.equal(trade.routes[2].loopProfit,null);
assert.deepEqual(Object.fromEntries(['buyPrice','sellPrice','tripProfit','profitPerTon'].map(k=>[k,trade.routes[2].legs[0][k]])),
  {buyPrice:null,sellPrice:null,tripProfit:null,profitPerTon:null});
assert.equal(trade.routes[3].loopProfit,null);
assert.equal(trade.routes[3].profitPerTon,null);
console.log(JSON.stringify({ok:true,viewer:{userId:'owner',commander:'Pilot',access:'member'},
  generatedAt:now.toISOString(),mission:{orders:[],attention:[],orderCount:0},trade,scout,carriers:[],alerts:[]}));
"""
result = subprocess.run(["node", "--input-type=module", "-e", program], cwd=ROOT,
                        check=True, capture_output=True, text=True)
data = json.loads(result.stdout)
now = datetime(2026, 12, 25, 22, 30, tzinfo=timezone.utc)
manual = manual_project(data, "owner", "Pilot", now)
manual_routes = manual["tabs"]["Trade"]
assert [(r["loopProfit"], r["profitPerTon"]) for r in manual_routes] == [
    (0, 80), (-1200, -12), (None, 500), (None, None)]
status, feed = project_hud_feed(data, "owner", "Pilot", now)
assert status == "ok"
assert "loopProfit" not in feed["trade"]["routes"][2]
assert "profitPerTon" not in feed["trade"]["routes"][3]
assert "userId" not in feed["viewer"]
assert project_hud_feed(data, "other", "Pilot", now)[1] is None
assert project_hud_feed(data, "owner", "Pilot", now + timedelta(minutes=6))[1] is None

# Missing local coordinates must never label the different fallback system.
state = {"siteFeed":feed, "siteFeedStatus":{"ok":True},
         "system":{"name":"Different local system","starPos":[None,0,0]}}
advanced = operations_frame(state, connected=True, age=0, now=now)["trade"]["routes"]
assert advanced[0]["loopProfit"] == 0
assert advanced[0]["legs"][0]["tripProfit"] == -250
assert advanced[1]["loopProfit"] == -1200
assert "loopProfit" not in advanced[2] and advanced[2]["profitPerTon"] == 500
assert "profitPerTon" not in advanced[3]
nearby = scout_intel_frame(state, connected=True, age=0, now=now)["scoutNearby"]
assert nearby["origin"] == "Website origin"
assert [(r["system"],r["distanceLy"]) for r in nearby["jobs"]] == [("Valid target",5.0)]
stale = operations_frame(state, connected=True, age=0, now=now+timedelta(minutes=6))
assert "loopProfit" not in stale["trade"]["routes"][0]
assert "scoutNearby" not in scout_intel_frame(state,connected=True,age=0,now=now+timedelta(minutes=6))

# Actual fallback renderer, with inert draw methods instead of a native window.
app = MongrelHudApp.__new__(MongrelHudApp)
app.scout_state = lambda: state
app.trade_route_selection = lambda: {"mode":"all"}
app._draw_title = lambda *args: 0
app._draw_site_feed_status = lambda *args: 0
drawn = []
app._draw_text = lambda canvas,x,y,text,*args: drawn.append(text)
assert "Zero loop · 0 CR/LOOP" in app.site_panel_texts()["trade"]
assert "Signed estimate · -1K CR/LOOP" in app.site_panel_texts()["trade"]
assert "Unknown estimate · 500 CR/T" in app.site_panel_texts()["trade"]
app._render_trade_canvas(None,1)
assert "0 CR/LOOP" in drawn and "-250 CR/TRIP" in drawn and "500 CR/T" in drawn
drawn.clear()
app._render_scoutnearby_canvas(None,1)
assert "FROM Website origin" in drawn and "5.00 LY" in drawn
assert "Valid target" in drawn and "Missing target" not in drawn and "Bad target" not in drawn
print("Website, Scout and both HUDs agree on signed/zero/unknown estimates, units, coordinate provenance and nearest jobs")
