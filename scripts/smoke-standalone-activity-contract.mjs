// Exercise the actual production server normalizer offline, not an endpoint.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {normalizeScoutActivityBatch} from '../lib/scout-activity.js';
const preview=JSON.parse(execFileSync('python3',['scripts/standalone_activity_contract_fixture.py'],{encoding:'utf8'}));
assert.equal(preview.reportingEnabled,false);
const rows=preview.rows.filter(r=>r.offlineContractRow).map(r=>r.offlineContractRow);
assert.equal(rows.length,10);
assert(!JSON.stringify(rows).includes('DO NOT COPY'));
const result=normalizeScoutActivityBatch({kind:'activity_batch',events:rows},{scope:'trusted'},{now:Date.parse('2026-12-14T00:00:00Z')});
assert.equal(result.rejected,0);
assert.equal(result.events.length,9);
assert.equal(result.excluded.length,1);
const trades=result.events.filter(e=>e.type==='market_sell');
assert.deepEqual(trades.map(e=>[e.saleOrdinal,e.profit]),[[1,100],[2,100]]);
assert.equal(trades[0].commodity,'Gold');
assert.equal(trades[1].commodity,'Or');
assert.ok(trades.every(e=>e.commodityCode==='gold'));
assert.ok(rows.filter(r=>r.event==='MarketSell').every(e=>e.commodityCode==='gold'));
const exploration=result.events.filter(e=>e.type==='exploration_sale');
assert.deepEqual(exploration.map(e=>e.saleOrdinal),[1,2]);
const mission=result.events.find(e=>e.type==='mission_inf');
assert.deepEqual(mission.effects.map(e=>[e.system,e.infUnits,e.role]),[['Diaba',3,'source'],['Other',2,'secondary']]);
assert.equal(result.events.find(e=>e.type==='colonization_contribution').totalTons,50);
assert.equal(result.events.find(e=>e.type==='colonization_depot').resources[0].providedAmount,50);
assert.equal(result.excluded[0].type,'bounties_redeemed');
const limited=normalizeScoutActivityBatch({kind:'activity_batch',events:rows},
  {scope:'restricted',allowedSystems:['Other']},{now:Date.parse('2026-12-14T00:00:00Z')});
assert.equal(limited.events.length,1);
assert.equal(limited.events[0].effects[0].system,'Other');
console.log('Standalone historical contract rows accepted by existing server normalizer offline');


// Exercise actual authenticated endpoint, in-memory KV only. These synthetic
// credentials never leave the Node process; there is no real network call.
const {onRequestPost}=await import('../functions/api/operations/scout-activity.js');
const {getEvents,mergeEventsWithResult,parseJournal,summarizeEvents}=await import('../lib/frontier.js');
const {matchVerifiedActivity}=await import('../lib/order-activity.js');
const token='mscout_'+'Q'.repeat(43);
const owner='qa-synthetic-owner';
const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(token)))].map(x=>x.toString(16).padStart(2,'0')).join('');
const store=new Map([['wolf-bgs-scout-tokens-v1',JSON.stringify({tokens:{qa:{id:'qa',label:'QA fixture',hash,ownerId:owner,ownerCommander:'Synthetic Pilot',scope:'trusted'}}})]]);
const env={DAILY_ORDERS:{async get(key,{type}={}){const raw=store.get(key);return raw===undefined?null:type==='json'?JSON.parse(raw):raw;},async put(key,value){store.set(key,String(value));}}};
async function submit(row,credential=token){
  const request=new Request('https://offline.invalid/api/operations/scout-activity',{method:'POST',headers:{Authorization:'Bearer '+credential,'Content-Type':'application/json'},body:JSON.stringify({version:1,kind:'activity_batch',events:[row]})});
  const response=await onRequestPost({request,env});
  return {payload:row,status:response.status,raw:await response.text()};
}
const receipts=[];
const tradeRows=rows.filter(r=>r.event==='MarketSell');
for(const row of tradeRows)receipts.push(await submit(row));
const tradeReplay=await submit(tradeRows[0]);receipts.push(tradeReplay);
assert.equal(JSON.parse(tradeReplay.raw).changed,false);
const missionRow=rows.find(r=>r.event==='MissionCompleted');
receipts.push(await submit(missionRow),await submit(missionRow));
assert.equal(JSON.parse(receipts.at(-1).raw).changed,false);
const rejected=await submit({...tradeRows[0],tradeSource:'mined'});receipts.push(rejected);
assert.equal(JSON.parse(rejected.raw).rejected,1);
const unauth=await submit(tradeRows[0],'mscout_'+'X'.repeat(43));receipts.push(unauth);
assert.equal(unauth.status,401);
const excludedRow=rows.filter(r=>r.event==='RedeemVoucher'&&r.stationType==='FleetCarrier')[0];
assert.ok(excludedRow);
const excludedReceipt=await submit(excludedRow);receipts.push(excludedReceipt);
assert.equal(JSON.parse(excludedReceipt.raw).excluded,1);
const actual=await getEvents(env,owner);
assert.equal(actual.filter(e=>e.type==='market_sell').length,2);
assert.equal(summarizeEvents(actual).tradeEligibleProfit,200);
const cycle={cycleId:'qa-cycle',cycleStartedAt:'2026-12-13T00:00:00Z',cycleEndsAt:'2026-12-14T00:00:00Z'};
const order=(id,system,faction,type)=>({id,system,faction,status:'active',reporting:{type,target:25},workCycle:cycle});
const matched=matchVerifiedActivity(actual,{orders:[order('source','Diaba','Mongrels','inf'),order('secondary','Other','Other Faction','inf')]});
assert.equal(matched.orderTotals.find(x=>x.orderId==='source')?.contribution,3);
assert.equal(matched.orderTotals.find(x=>x.orderId==='secondary')?.contribution,2);
const classifications=JSON.parse(execFileSync('python3',['scripts/qa_activity_receipts.py'],{input:JSON.stringify(receipts),encoding:'utf8'}));
assert.deepEqual(classifications.map(x=>x.reason),['activity_normalized','activity_normalized','activity_normalized','activity_normalized','activity_normalized','activity_rejected','authorization_rejected','activity_excluded_no_reward']);
assert.deepEqual(classifications.map(x=>x.outcome),['simulated','simulated','simulated','simulated','simulated','review','review','simulated']);
console.log('Actual activity endpoint, owner-scoped KV, retry deduplication, mission INF and Scout receipt classification passed offline');

// Diagnostic only: historical colonization identity may split one journal
// delivery into two records. Do not modify paid reward history in this audit.
const contribution=rows.find(r=>r.event==='ColonisationContribution');
const receipt=await submit(contribution);
assert.equal(JSON.parse(receipt.raw).normalized,1);
const rawJournal=[
 {event:'Location',timestamp:contribution.timestamp,StarSystem:contribution.system,SystemAddress:Number(contribution.systemAddress),Docked:true,StationName:contribution.station,StationType:contribution.stationType,StationFaction:{Name:contribution.stationFaction},MarketID:Number(contribution.marketId)},
 {event:'ColonisationContribution',timestamp:contribution.timestamp,MarketID:Number(contribution.marketId),Contributions:contribution.contributions}
].map(JSON.stringify).join('\n');
const capi=parseJournal(rawJournal,[contribution.system]).events.filter(e=>e.type==='colonization_contribution');
assert.equal(capi.length,1,'Synthetic CAPI contribution must parse');
const merged=await mergeEventsWithResult(env,owner,capi);
const contributionRows=merged.events.filter(e=>e.type==='colonization_contribution');
const tons=contributionRows.reduce((sum,e)=>sum+e.totalTons,0);
console.log('QA-006 colonization cross-source identity diagnostic: '+JSON.stringify({expectedRows:1,actualRows:contributionRows.length,expectedTons:50,actualTons:tons,duplicate:contributionRows.length!==1||tons!==50}));
assert.equal(contributionRows.length,1);
assert.equal(tons,50);
assert.equal(contributionRows[0].provisional,undefined,'Frontier confirmation wins');
assert.equal((await submit(contribution)).status,200);
assert.equal((await getEvents(env,owner)).filter(e=>e.type==='colonization_contribution').length,1);
const second={...contribution,contributionOrdinal:2};
assert.equal(JSON.parse((await submit(second)).raw).normalized,1);
const repeatedJournal=rawJournal+'\n'+rawJournal.split('\n').at(-1);
const frontierRepeated=parseJournal(repeatedJournal,[contribution.system]).events.filter(e=>e.type==='colonization_contribution');
assert.deepEqual(frontierRepeated.map(e=>e.contributionOrdinal),[1,2]);
const verified=await mergeEventsWithResult(env,owner,frontierRepeated);
const deliveries=verified.events.filter(e=>e.type==='colonization_contribution');
assert.equal(deliveries.length,2);
assert.equal(deliveries.reduce((sum,e)=>sum+e.totalTons,0),100);
assert.ok(deliveries.every(e=>e.provisional!==true));
assert.equal((await mergeEventsWithResult(env,owner,frontierRepeated)).changed,false);
assert.equal((await submit(second)).status,200);
assert.equal((await getEvents(env,owner)).filter(e=>e.type==='colonization_contribution').length,2);
for(const invalid of [0,129,'bad']){
 assert.equal(normalizeScoutActivityBatch({kind:'activity_batch',events:[{...contribution,contributionOrdinal:invalid}]},{scope:'trusted'}).rejected,1);
}
// Legacy duplicate pair with different historical hashes is reconciled on
// a normal merge, not by a bulk database job.
const legacyScout=normalizeScoutActivityBatch({kind:'activity_batch',events:[contribution]},{scope:'trusted'}).events[0];
delete legacyScout.contributionOrdinal;
const legacyCapi={...capi[0]};delete legacyCapi.contributionOrdinal;
store.set('frontier-bgs-events:legacy-qa',JSON.stringify({events:[{...legacyScout,id:'old-scout'},{...legacyCapi,id:'old-frontier'}]}));
const repair=await mergeEventsWithResult(env,'legacy-qa',[]);
assert.equal(repair.events.length,1);
assert.equal(repair.events[0].totalTons,50);
assert.equal(repair.events[0].provisional,undefined);
assert.equal((await mergeEventsWithResult(env,'legacy-qa',[])).changed,false);
console.log('Construction occurrence identity: 50 not 100, two distinct deliveries preserved, legacy reconciliation and replay passed');

// R2: run the real Python ActivityPreview against the exact mixed-sale
// sequence from the independent audit, then merge each arrival order.
{
 const timestamp='2026-12-13T10:00:00Z',system='Diaba',faction='Mongrels';
 const begin=[{event:'Location',timestamp,StarSystem:system,SystemAddress:123,Docked:true,StationName:'Port',StationType:'Orbis',StationFaction:{Name:faction},MarketID:42},
 {event:'Cargo',timestamp,Count:0},{event:'MarketBuy',timestamp,Type:'gold',Count:400,BuyPrice:125000,TotalCost:50000000}];
 const sale={event:'MarketSell',timestamp,Type:'gold',Type_Localised:'Or',Count:200,SellPrice:160000,TotalSale:32000000,AvgPricePaid:125000};
 for(const mixed of [true,false]){
   const journal=[...begin,mixed?{...sale,BlackMarket:true}:sale,sale];
   const shaped=JSON.parse(execFileSync('python3',['-B','-c',
     'import sys,json;sys.path.insert(0,"standalone/scout");from activity_preview import ActivityPreview;p=ActivityPreview();[p.observe("Pilot",e) for e in json.load(sys.stdin)];print(json.dumps([r["offlineContractRow"] for r in p.rows if "offlineContractRow" in r]))'
   ],{input:JSON.stringify(journal),encoding:'utf8'}));
   assert.deepEqual(shaped.map(e=>e.saleOrdinal),mixed?[2]:[1,2]);
   const normalized=normalizeScoutActivityBatch({kind:'activity_batch',events:shaped},{scope:'trusted'},{now:Date.parse(timestamp)}).events;
   const frontier=parseJournal(journal.map(JSON.stringify).join('\n'),[system]).events;
   for(const [i,batches] of [[0,[normalized,frontier]],[1,[frontier,normalized]]]){
     const id='mixed-'+mixed+'-'+i;
     for(const batch of [...batches,normalized,frontier])await mergeEventsWithResult(env,id,batch);
     const events=await getEvents(env,id);
     assert.equal(events.length,2);
     assert(events.every(e=>e.provisional!==true));
     assert.equal(summarizeEvents(events).tradeEligibleProfit,mixed?7000000:14000000);
   }
 }
}
console.log('Independent mixed and ordinary sale repro: correct occurrence ordinals and verified totals in both orders');
