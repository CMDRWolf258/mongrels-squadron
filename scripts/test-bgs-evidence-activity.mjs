import assert from 'node:assert/strict';
import {reconcileActivityState,reconcileActivityBeforeRetention} from '../lib/frontier.js';
import {projectReconciledActivity,attributeProjectedActivity} from '../lib/bgs-evidence-activity.js';
import {syntheticPair,ID,iso,MONGREL} from './bgs-evidence-fixture.mjs';
const now=Date.parse('2026-12-28T12:00:00Z'),t=iso(now),secret='test-only-independent-activity-projection-secret',owner='private-owner-fixture';
const address='10000000000000000',target='Synthetic 0';
const scope={secret,owner};
const mission=(id,overrides={})=>({type:'mission_inf',sourceEvent:'MissionCompleted',missionId:id,timestamp:t,system:'Different delivery system',systemAddress:'999',station:'private-station',effects:[{faction:MONGREL,system:target,systemAddress:address,infUnits:3}],...overrides});
const scout=mission(123,{provisional:true,ingestSource:'scout-realtime',timestamp:t});
const capi=mission('123',{timestamp:t.replace('.000Z','Z'),effects:[{faction:MONGREL,system:target,systemAddress:address,infUnits:5}]});
const p=await projectReconciledActivity({...scope,previous:null,events:[scout,capi]});
assert.equal(p.rows.length,1);assert.equal(p.rows[0].components[0].amount,5);assert.equal(p.rows[0].components[0].systemAddress,address);
assert.equal(p.rows[0].evidence,'reconciled-source');assert.equal(p.calibrationEligible,false);
const a=await projectReconciledActivity({...scope,previous:null,events:[scout]});
assert.equal(a.rows[0].eventKey,p.rows[0].eventKey);assert.equal(a.rows[0].evidence,'scout-provisional');
assert.equal((await projectReconciledActivity({...scope,owner:'other-private-owner',previous:null,events:[capi]})).rows[0].eventKey===p.rows[0].eventKey,false);
assert(!JSON.stringify(p).includes(owner));assert(!JSON.stringify(p).includes('private-station'));assert(!JSON.stringify(p).includes('missionId'));assert(!JSON.stringify(p).includes(secret));
assert.deepEqual(await projectReconciledActivity({...scope,previous:null,events:[capi,scout]}),p);
const plain=await reconcileActivityState(null,[scout,capi],[],{});
const alt=await reconcileActivityBeforeRetention(null,[scout,capi],[],{},async(rows,retired)=>({count:rows.length,retired}));
assert.deepEqual(alt.state,plain.state);assert.deepEqual(alt.result,plain.result);assert.equal(alt.projection.count,1);
const after=await projectReconciledActivity({...scope,previous:plain.state,events:[],excluded:[capi]});
assert.deepEqual(after.rows,[]);assert.deepEqual(after.tombstones,[p.rows[0].eventKey]);
const afterAbsent=await projectReconciledActivity({...scope,previous:null,events:[],excluded:[capi]});
assert.deepEqual(afterAbsent.tombstones,[p.rows[0].eventKey]);
const many=Array.from({length:1005},(_,i)=>mission(1000+i,{timestamp:iso(now+i*1000)}));
const pr=await projectReconciledActivity({...scope,previous:null,events:many});
const retained=await reconcileActivityState(null,many,[],{});
assert.equal(pr.rows.length,1005);assert.equal(retained.state.events.length,1000);assert.equal(pr.tombstones.length,0);
const pair=syntheticPair({captureAt:now,reportAt:now-1000,systems:2});
const matched=attributeProjectedActivity(p,pair);
assert.equal(matched[0].components[0].attribution,'address-and-current-roster-match');assert.equal(matched[0].components[0].providerSystemId,ID(0));
for(const [input,reason] of [
  [{system:target,systemAddress:null,faction:MONGREL,infUnits:3},'recipient-identity-unqualified'],
  [{system:target,systemAddress:Number(address),faction:MONGREL,infUnits:3},'recipient-identity-unqualified'],
  [{system:target,systemAddress:address,faction:MONGREL,infUnits:0},'invalid-or-duplicate-mission-effect']
]){
  const row=(await projectReconciledActivity({...scope,previous:null,events:[mission(444,{effects:[input]})]})).rows[0].components[0];
  assert.equal(row.reason,reason);
}
const wrong=structuredClone(p);wrong.rows[0].components[0].system='Wrong';
assert.equal(attributeProjectedActivity(wrong,pair)[0].components[0].attribution,'disputed-identity');
const missingFaction=structuredClone(p);missingFaction.rows[0].components[0].faction='Absent faction';
assert.equal(attributeProjectedActivity(missingFaction,pair)[0].components[0].attribution,'unassigned-faction');
const duplicate=structuredClone(pair);duplicate.boards.systems['Synthetic 1'].systemAddress=address;
assert.equal(attributeProjectedActivity(p,duplicate)[0].components[0].attribution,'disputed-identity');
const base={timestamp:t,system:target,systemAddress:address,station:'Trade fixture',stationFaction:MONGREL,stationType:'Coriolis'};
const sale={...base,type:'market_sell',sourceEvent:'MarketSell',commodity:'Gold',commodityCode:'gold',count:10,sellPrice:1000,total:10000,avgPricePaid:500,costBasis:5000,profit:5000,profitKnown:true,bgsTradeEligible:true,tradeSourceVerified:true,tradeSource:'station_market',blackMarket:false,stolenGoods:false,saleOrdinal:1};
const sold=await projectReconciledActivity({...scope,previous:null,events:[sale,{...sale,timestamp:t.replace('.000Z','Z')},{...sale,saleOrdinal:2}]});
assert.equal(sold.rows.length,2);assert(sold.rows.every(r=>r.components[0].kind==='trade-profit'&&r.components[0].amount===5000));
const mined=(await projectReconciledActivity({...scope,previous:null,events:[{...sale,tradeSource:'mined',bgsTradeEligible:false}]})).rows[0].components[0];
assert.equal(mined.status,'excluded');
const voucher={...base,type:'bounties_redeemed',sourceEvent:'RedeemVoucher',amount:200,factions:[{faction:MONGREL,amount:120},{faction:'Faction B',amount:50}]};
const split=(await projectReconciledActivity({...scope,previous:null,events:[voucher]})).rows[0].components;
assert.equal(split.length,3);assert.equal(split[2].amount,30);assert.equal(split[2].status,'review');
const bad=(await projectReconciledActivity({...scope,previous:null,events:[{...voucher,factions:[{faction:MONGREL,amount:250}]}]})).rows[0].components;
assert.equal(bad[0].reason,'voucher-split-unqualified');
const award=(await projectReconciledActivity({...scope,previous:null,events:[{...base,type:'cz_bond_awarded',sourceEvent:'FactionKillBond',amount:100,awardingFaction:MONGREL}]})).rows[0].components[0];
assert.equal(award.status,'informational');assert.equal(award.reason,'not-a-confirmed-conflict-win');
console.log('✓ pre-retention actual work projection, owner-scoped opaque identity, source reconciliation, retractions, exact-address/roster matching, separate units and exclusions; legacy state/result unchanged.');
