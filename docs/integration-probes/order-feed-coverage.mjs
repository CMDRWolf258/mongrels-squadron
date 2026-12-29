// Diagnostic for the 2026-12-28 base, not a release test or a live request.
import {summarizeMission} from '../../functions/api/hud/feed.js';
import {execFileSync} from 'node:child_process';
const orders=Array.from({length:30},(_,i)=>({id:'order-'+i,system:'System '+i,status:'active',task:'Order '+i,priority:i===29?'critical':'normal'}));
const mission=summarizeMission({systems:[]},{orders});
const feed={ok:true,generatedAt:new Date().toISOString(),viewer:{userId:'synthetic-owner',commander:'Synthetic Pilot',access:'member'},mission,trade:{routes:[],activeCount:0},scout:{jobs:[],summary:{}},carriers:[],alerts:[]};
console.log(JSON.stringify({active:mission.orderCount,returned:mission.orders.length,criticalLastIncluded:mission.orders.some(o=>o.id==='order-29'),systems:mission.systems.length}));
const python=process.platform==='win32'?'python':'python3';
const code=`import json,sys
sys.path.insert(0,'standalone/scout')
from website_feed import project
from hud_website_feed import project_hud_feed
data=json.load(sys.stdin)
manual=project(data,'synthetic-owner','Synthetic Pilot')
status,hud=project_hud_feed(data,'synthetic-owner','Synthetic Pilot')
print(json.dumps({'manualStatus':manual.get('status'),'counts':manual.get('counts'),'omitted':manual.get('omitted'),'hudStatus':status,'hudMissionCount':(hud or {}).get('mission',{}).get('orderCount'),'hudRows':len((hud or {}).get('mission',{}).get('orders',[]))}))`;
console.log(execFileSync(python,['-c',code],{input:JSON.stringify(feed),encoding:'utf8'}).trim());
