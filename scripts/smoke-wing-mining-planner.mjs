import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import { createSession } from '../lib/auth.js';
import { missionSyncKey, mergeMissionSync } from '../lib/scout-mission-sync.js';
import { onRequestGet, projectWingMiningSnapshot, isWingMiningCandidate } from '../functions/api/member/wing-mining-missions.js';
import '../js/hauling-planner.js';
import '../js/wing-mining-planner.js';
if(!globalThis.crypto)globalThis.crypto=webcrypto;
const {manualRow,candidate,groups,workload,sourceUrl}=globalThis.MongrelWingMining;
const now=Date.now(),at=new Date(now-60000).toISOString();
const base={missionId:1,name:'Mission_MiningWing_name',localisedName:'Wing Mining Mission',wing:true,commodity:'gold',commodityName:'Gold',count:2000,delivered:500,acceptedAt:at,updatedAt:at,destinationSystem:'Diaba',destinationStation:'Depot'};
const op=m=>({kind:'upsert',missionId:m.missionId,occurredAt:m.updatedAt,mission:m});
assert.equal(isWingMiningCandidate(base),true);
assert.equal(isWingMiningCandidate({...base,name:'$Mission_Mining_Wing_name;'}),true);
assert.equal(isWingMiningCandidate({...base,wing:false}),false);
assert.equal(isWingMiningCandidate({...base,name:'Mission_CollectWing_name'}),false);
assert.equal(isWingMiningCandidate({...base,name:'Mission_MiningContract'}),false);
const state=mergeMissionSync(null,[
  op(base),op({...base,missionId:2,name:'Mission_CollectWing_name'}),op({...base,missionId:3,wing:false}),
  op({...base,missionId:4,delivered:2000}),op({...base,missionId:5}),{kind:'closed',missionId:5,occurredAt:at}
],now).state;
assert.deepEqual(projectWingMiningSnapshot(state,now).missions.map(m=>m.missionId),[1]);
assert.equal(projectWingMiningSnapshot(null,now).state,'not_found');
assert.throws(()=>projectWingMiningSnapshot({version:1,records:null},now));
assert.deepEqual(projectWingMiningSnapshot(state,now+91*86400000).missions,[]);
const row1=manualRow({reference:'A',commodity:'Gold',count:'2000',delivered:'500',destinationSystem:'Diaba',destinationStation:'A'});
const row2=manualRow({reference:'B',commodity:'gold',count:'1800',delivered:'300',destinationSystem:'Diaba',destinationStation:'B'});
assert.equal(manualRow({reference:'C',commodity:'Gold',count:'2000',delivered:'',destinationSystem:'Diaba'}),null);
assert.equal(manualRow({reference:'C',commodity:'Gold',count:'10',delivered:'11',destinationSystem:'Diaba'}),null);
assert.equal(manualRow({reference:'C',commodity:'Gold',count:'10',delivered:'10',destinationSystem:'Diaba'}),null);
assert.equal(candidate({...base,missionId:'1'}),null);
assert.equal(groups([row1,row2,{...row1}]).length,1);
const group=groups([row1,row2,{...row1}])[0];
assert.equal(group.rows.length,2);
assert.equal(group.remaining,3000);
assert.deepEqual(group.destinations,['Diaba / A','Diaba / B']);
assert.equal(workload(group,'',1234).shortage,null);
assert.deepEqual(workload(group,'500',1234).estimate,{trips:3,finalLoad:32});
assert.equal(workload(group,'5000',1234).shortage,0);
assert.equal(workload(group,'5000',1234).unused,2000);
assert.equal(sourceUrl(group,2500,1234,'Diaba','3',false),null);
assert.equal(sourceUrl(group,0,1234,'Diaba','3',true),null);
assert.equal(sourceUrl(group,2500,1234,'','3',true),null);
const link=new URL(sourceUrl(group,2500,1234,'Diaba','3',true),'https://example.test');
assert.equal(link.pathname,'/trading/');assert.equal(link.hash,'#commodity-search');
assert.equal(link.searchParams.get('commodity'),'Gold');assert.equal(link.searchParams.get('minVolume'),'1');assert.equal(link.searchParams.get('targetTons'),'2500');assert.equal(link.searchParams.get('cargoCapacity'),'1234');assert.equal(link.searchParams.get('minPad'),'3');
assert.equal(link.searchParams.has('missionId'),false);

// Real signed Discord sessions; only the session owner's linked Elite name can
// derive a read key. Never read another user's snapshot or write anything.
const reads=[],kv=new Map([
  ['frontier-account:member-a',{commander:'Owner CMDR'}],
  ['frontier-account:member-b',{commander:'Other CMDR'}],
  [missionSyncKey('member-a','Owner CMDR'),state],
  [missionSyncKey('member-b','Other CMDR'),mergeMissionSync(null,[op({...base,missionId:99,commodity:'silver',commodityName:'Silver'})],now).state],
]);
const env={SESSION_SECRET:'synthetic-wing-mining-test-secret',DAILY_ORDERS:{
  async get(k){reads.push(k);return structuredClone(kv.get(k)??null);},
  async put(){throw Error('must not write');},async list(){throw Error('must not enumerate');}
}};
async function get(id,access='member',extra=''){
  const token=id?await createSession(env,{id,username:'synthetic'},{access,membershipVerified:true}):null;
  const request=new Request('https://example.test/api/member/wing-mining-missions'+extra,{headers:token?{Cookie:'mongrels_session='+token}:{}});
  const response=await onRequestGet({request,env});return {status:response.status,headers:response.headers,body:await response.json()};
}
assert.equal((await get(null)).status,401);assert.equal(reads.length,0);
assert.equal((await get('member-a','no_access')).status,403);assert.equal(reads.length,0);
let result=await get('member-a','member','?ownerId=member-b&commander=Other%20CMDR');
assert.equal(result.status,200);assert.equal(result.headers.get('Cache-Control'),'no-store');
assert.deepEqual(result.body.missions.map(m=>m.missionId),[1]);
assert.deepEqual(reads,['frontier-account:member-a',missionSyncKey('member-a','Owner CMDR')]);
reads.length=0;
result=await get('member-b','site_admin','?ownerId=member-a');
assert.deepEqual(result.body.missions.map(m=>m.missionId),[99]);
assert.deepEqual(reads,['frontier-account:member-b',missionSyncKey('member-b','Other CMDR')]);
reads.length=0;
result=await get('unlinked');assert.equal(result.body.state,'unlinked');assert.deepEqual(reads,['frontier-account:unlinked']);
console.log('Wing mining planner: private owner-scoped snapshot, terminal and non-wing exclusion, unique missions, stock counted once, unknown stock and explicit market handoff passed.');
