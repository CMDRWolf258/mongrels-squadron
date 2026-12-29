import assert from 'node:assert/strict';
import {summarizeMission,onRequestGet} from '../functions/api/hud/feed.js';
const now=new Date(),end=new Date(+now+3600000).toISOString();
const progress={summaries:{},verifiedSummaries:{},progressCoverage:{manual:{state:'no_sources'},verified:{state:'complete'},observedAt:now.toISOString()}};
const make=(n,critical=false)=>Array.from({length:n},(_,i)=>({id:'order-'+String(i).padStart(3,'0'),system:'System '+String(i).padStart(3,'0'),task:'Task '+i,
  priority:i===n-1||critical&&i<n-1?'critical':'normal',status:'active',revision:2,
  workCycle:{cycleId:'work-'+i,cycleEndsAt:end},reporting:{type:'trade',target:10}}));
const projection=(orders,context)=>summarizeMission({systems:[]},{cycleId:'publication',orders},progress,context);
for(const n of [0,1,23,24,25,30,130,300]){
  const orders=make(n);const a=projection(orders,'System 025');
  assert.equal(a.orderCount,n);
  assert.equal(a.orders.length,Math.min(n,24));
  assert.equal(a.orderCoverage.omitted,Math.max(0,n-24));
  assert.equal(a.orderCoverage.returned,a.orders.length);
  assert.equal(a.orderCoverage.systemCount,n);
  assert.equal(a.orderCoverage.directoryComplete,n<=128);
  assert.equal(a.systems.length,Math.min(n,128));
  assert.ok(a.orders.some(o=>o.id==='order-'+String(n-1).padStart(3,'0'))||n===0);
  if(n>25)assert.ok(a.orders.some(o=>o.system==='System 025'));
  assert.deepEqual(projection([...orders].reverse(),'System 025').orders,a.orders,'publication order must not determine priority');
  assert.ok(Buffer.byteLength(JSON.stringify(a))<100*1024);
  assert.equal(orders.length,n);
}
const crowded=make(30,true);crowded[28].priority='low';
assert.ok(projection(crowded,'system 028').orders.some(o=>o.id==='order-028'),'local slot survives 29 critical orders');
const source=make(30);
source.push({id:'closed',priority:'critical',status:'completed',system:'System 025'});
const focused=projection(source,' system 025 ');
assert.equal(focused.orderCount,30);
assert.deepEqual(focused.orders.slice(0,2).map(o=>o.id),['order-029','order-025']);
assert.equal(focused.orders.find(o=>o.id==='order-025').workCycleId,'work-25');
assert.equal(focused.orders.find(o=>o.id==='order-025').workCycleEndsAt,end);
assert.equal(focused.cycleId,'publication');
const updated=projection(source.map(o=>o.id==='order-025'?{...o,revision:3,workCycle:{cycleId:'new-work',cycleEndsAt:end}}:o),'System 025');
assert.equal(updated.orders.find(o=>o.id==='order-025').revision,3);
assert.equal(updated.orders.find(o=>o.id==='order-025').workCycleId,'new-work');
assert.equal(projection(source,'bad\u0001name').orderCoverage.contextSystem,null);
const deny=await onRequestGet({request:new Request('https://fixture.invalid/api/hud/feed?missionSystem=System+025'),env:{DAILY_ORDERS:{get:async()=>null,put:async()=>{throw Error('must not write')}}}});
assert.equal(deny.status,401);
const payload={ok:true,viewer:{userId:'owner',commander:'Fixture',access:'member'},generatedAt:now.toISOString(),mission:focused,
  trade:{routes:[],activeCount:0},scout:{jobs:[],summary:{}},carriers:[],alerts:[],unacknowledgedCount:0};
if(process.argv.includes('--json'))console.log(JSON.stringify(payload));
else console.log('Order feed: deterministic priority/current-system selection, 0–300 orders, bounded system directory, cycle/revision, authorization and payload passed');
