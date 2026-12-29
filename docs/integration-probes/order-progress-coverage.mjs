import assert from 'node:assert/strict';
import {readOrderProgressSnapshot,buildOrderProgressForHud} from '../../functions/api/operations/order-reports.js';
import {summarizeMission} from '../../functions/api/hud/feed.js';

const now=new Date(), since=new Date(now-3600000).toISOString(), until=new Date(+now+3600000).toISOString(), at=new Date(now-1000).toISOString();
const distinct='Synthetic Faction', system='Synthetic Diaba';
const cycle={cycleId:'synthetic-cycle',cycleStartedAt:since,cycleEndsAt:until,acceptFromAt:since};
const current={cycleId:'synthetic-pub',updatedAt:since,title:'Synthetic orders',orders:[{id:'test-inf',system,faction:distinct,status:'active',task:'Influence',createdAt:since,reporting:{type:'inf',target:8},workCycle:cycle}]};
function eventsFor(id,infUnits){return {version:3,events:[{id,type:'mission_inf',timestamp:at,system,effects:[{faction:distinct,system,infUnits}]}]}}
function fixture(fail=[]){
 const kv=new Map([['frontier-account:a',{commander:'Synthetic A'}],['frontier-account:b',{commander:'Synthetic B'}],['frontier-bgs-events:a',eventsFor('event-A',2)],['frontier-bgs-events:b',eventsFor('event-B',5)]]);
 let fault=new Set(fail),reads=0;
 const env={DAILY_ORDERS:{async get(k){if(k.startsWith('frontier-bgs-events:')){reads++;if(fault.has(k.slice('frontier-bgs-events:'.length)))throw new Error('synthetic activity-store unavailable');}const v=kv.get(k);return v===undefined?null:structuredClone(v)},async put(k,v){kv.set(k,JSON.parse(v))},async list({prefix}){return {keys:[...kv.keys()].filter(k=>k.startsWith(prefix)).map(name=>({name})),list_complete:true}}}};
 return {env,kv,reads:()=>reads,recover:()=>fault.clear()};
}
async function result(f){
 const snapshot=await readOrderProgressSnapshot(f.env,current,{now});
 const hud=await buildOrderProgressForHud(f.env,current,'a');
 const projection=summarizeMission({systems:[]},current,hud).orders[0].progress;
 return {cache:snapshot.cacheStatus,verified:snapshot.verifiedSummaries['test-inf']?.contribution??null,hud:projection,reads:f.reads()};
}
const healthy=fixture(), normal=await result(healthy);
assert.equal(normal.hud.verified,7);
const broken=fixture(['b']), partial=await result(broken);
const reads=broken.reads();
broken.recover();
const recovered=await result(broken);
const bad=fixture(['a','b']), all=await result(bad);
console.log(JSON.stringify({healthy:normal,partial,recoveredStoreButCacheStillPartial:recovered,allActivityReadsFailed:all},null,2));
console.log('PROBE ONLY: inspect coverage, cache and HUD state; no production requests were made.');
