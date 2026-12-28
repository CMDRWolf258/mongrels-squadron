import assert from 'node:assert/strict';
import '../js/hauling-planner.js';
import '../js/logistics-command-center.js';
const {rowsFor,matching,validRows,boardTime}=globalThis.MongrelLogisticsCenter;
const now=Date.parse('2026-12-28T12:00:00Z');
assert.equal(boardTime('2026-12-28T11:45:00Z',now),'15m ago');
assert.equal(boardTime('2026-12-28T09:00:00Z',now),'3h ago');
assert.equal(boardTime('',now),'Unknown');
assert.equal(boardTime('bad',now),'Unknown');
assert.equal(boardTime('2027-01-01T00:00:00Z',now),'Unknown');
assert.equal(validRows('colonization',[{status:'active'},null]),false);
assert.equal(validRows('carriers',[{status:'unknown'}]),false);
assert.equal(validRows('trades',[]),true);
const base={status:'active',targetTons:5000,squadTons:2000,scope:'system'};
const construction=rowsFor('colonization',{jobs:[
  {...base,title:'Met',squadTons:5000},
  {...base,title:'Open',targetTons:0,fundingMode:'squad',fundingApprovalStatus:'pending'},
  {...base,title:'Finite Steel',system:'Diaba',commodity:'Steel'},
  {...base,title:'Paused',status:'paused'},
  {...base,title:'Unknown',squadTons:null},
  {...base,title:'Archived',status:'completed'}
]},now);
assert.equal(construction.length,4);
assert.equal(construction[0].title,'Finite Steel');
assert.equal(construction[0].plan.remaining,3000);
assert.equal(construction.at(-1).title,'Met');
assert.match(construction.find(x=>x.title==='Open').meta,/pending/);
assert.match(construction.find(x=>x.title==='Unknown').plan.note,/unavailable/);
assert.deepEqual(matching(construction,{query:'diaba STEEL'}).map(x=>x.title),['Finite Steel']);
const carriers=rowsFor('carriers',{posts:[
  {status:'planned',activityType:'relocation',carrierName:'Move',priority:'urgent'},
  {status:'loading',activityType:'loading',carrierName:'Normal',remainingQuantity:1500,targetQuantity:2000},
  {status:'planned',activityType:'refuel_tritium',carrierName:'Urgent',priority:'urgent',remainingQuantity:0},
  {status:'complete',activityType:'unloading',carrierName:'Archive'}
]},now);
assert.equal(carriers.length,3);
assert.match(carriers[0].title,/Urgent/);assert.match(carriers[0].plan.note,/not confirmed/);
assert.equal(carriers[1].plan.remaining,1500);
assert.equal(carriers[2].plan,null);
const trades=rowsFor('trades',{routes:[
  {status:'active',category:'credits',title:'Profit',profitPerTon:10000},
  {status:'active',category:'squad',title:'Old',expires:'2026-12-01',official:true},
  {status:'active',category:'squad',title:'Support',official:true,originSystem:'Diaba',destinationSystem:'Diatre'},
  {status:'expired',category:'squad',title:'Expired'},
  {status:'active',category:'squad',title:'Managed',optimizer:{managed:true,lastEvaluatedAt:'2026-12-28T11:45:00Z'},profitPerTon:20000}
]},now);
assert.equal(trades[0].title,'Support');
assert.equal(matching(trades,{key:'trades'}).length,3);
assert.equal(matching(trades,{key:'trades',includeCredit:true}).length,4);
assert.match(trades.find(x=>x.title==='Old').meta,/Past listed expiry/);
assert.equal(trades.find(x=>x.title==='Managed').lines.filter(Boolean).find(x=>x.label==='Market evaluation').value,'15m ago');
assert.equal(trades.find(x=>x.title==='Managed').lines.filter(Boolean).some(x=>x.label==='Posted margin'),false);
console.log('Logistics Command Center: actionable statuses, source age, target/unknown distinctions, search, priority, trade filtering and expiry passed.');

const operationCandidates=rowsFor('colonization',{jobs:[
  {...base,title:'Linked Steel',system:'Diaba',buildName:'Depot',commodity:'Steel',scope:'market',marketId:'1234'},
  {...base,title:'Unlinked Steel',system:'Diaba',buildName:'Depot',commodity:'Steel',scope:'market'},
  {...base,title:'Any Depot Steel',system:'Diaba',buildName:'Depot',commodity:'Steel',scope:'system'}
]});
assert.deepEqual(operationCandidates.find(x=>x.title==='Linked Steel').operationDemand,{kind:'construction',commodity:'Steel',target:3000,destination:'Diaba / Depot',snapshot:'Posted unknown update time'});
assert.equal(operationCandidates.find(x=>x.title==='Unlinked Steel').operationDemand,null);
assert.equal(operationCandidates.find(x=>x.title==='Any Depot Steel').operationDemand,null);
