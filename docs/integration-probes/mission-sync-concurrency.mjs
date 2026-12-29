import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {onRequestGet,onRequestPost} from '../../functions/api/operations/scout-mission-sync.js';
import {missionSyncKey,mergeMissionSync} from '../../lib/scout-mission-sync.js';
const owner='synthetic-owner',commander='Synthetic Pilot',key=missionSyncKey(owner,commander);
const tokens=['mscout_synthetic_a','mscout_synthetic_b'];
const now=Date.now(), at=n=>new Date(now+n).toISOString();
const mission={missionId:123,name:'$Mission_MiningWing_name;',commodity:'gold',commodityName:'Gold',count:100,delivered:0,wing:true,faction:'Synthetic faction',destinationSystem:'Synthetic system',destinationStation:'Synthetic station',acceptedAt:at(-3000),updatedAt:at(-3000)};
const up=(m)=>({kind:'upsert',missionId:m.missionId,occurredAt:m.updatedAt,mission:m});
const closing={kind:'closed',missionId:123,occurredAt:at(-1000)};
const oldProgress=up({...mission,delivered:40,updatedAt:at(-2000)});
const seed=mergeMissionSync(null,[up(mission)],now).state;
assert.equal(mergeMissionSync(mergeMissionSync(seed,[closing],now).state,[oldProgress],now).state.records['123'].closed,true);
const kv=new Map([['wolf-bgs-scout-tokens-v1',{tokens:Object.fromEntries(tokens.map((v,i)=>['synthetic-'+i,{id:'synthetic-'+i,hash:createHash('sha256').update(v).digest('hex'),ownerId:owner,ownerCommander:commander}]))}],[key,seed]]);
let readCount=0, releaseRead, releaseClose;
const bothRead=new Promise(r=>releaseRead=r),closeWritten=new Promise(r=>releaseClose=r);
const env={DAILY_ORDERS:{
 async get(k){
  const copy=structuredClone(kv.get(k)??null);
  if(k===key&&readCount<2){if(++readCount===2)releaseRead();await bothRead;}
  return copy;
 },
 async put(k,value){
  const state=JSON.parse(value);
  if(k===key){if(state.records['123'].closed){kv.set(k,state);releaseClose();}else{await closeWritten;kv.set(k,state);}}
  else kv.set(k,state);
 }
}};
function req(token,op){return new Request('https://example.invalid/api/operations/scout-mission-sync',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify({version:1,commander,operations:[op]})})}
const result=await Promise.all([onRequestPost({request:req(tokens[0],closing),env}),onRequestPost({request:req(tokens[1],oldProgress),env})]);
const replies=await Promise.all(result.map(async r=>({status:r.status,...await r.json()})));
const read=await onRequestGet({request:new Request('https://example.invalid/api/operations/scout-mission-sync?commander='+encodeURIComponent(commander),{headers:{Authorization:'Bearer '+tokens[0]}}),env});
const visible=await read.json();
assert.deepEqual(replies.map(r=>r.accepted),[1,1]);
console.log(JSON.stringify({serialMergePreservesClosure:true,bothConcurrentUpdatesAcknowledged:replies,subsequentRead:visible},null,2));
console.log('PROBE ONLY: expected closure retained; inspect the subsequent read. No remote requests.');
