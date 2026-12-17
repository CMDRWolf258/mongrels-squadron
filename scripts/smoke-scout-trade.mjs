import assert from 'node:assert/strict';
import { normalizeScoutActivityBatch } from '../lib/scout-activity.js';
import { mergeEventsWithResult, parseJournal, summarizeEvents, getEvents } from '../lib/frontier.js';
import { matchVerifiedActivity } from '../lib/order-activity.js';
import { buildRewardPreview } from '../lib/reward-rules.js';

const now=Date.parse('2026-10-08T04:00:00Z');
const source={
  event:'MarketSell',timestamp:'2026-10-08T03:55:00Z',
  system:'Diaba',systemAddress:'560820275507',
  station:'Niijima Station',stationType:'Orbis',stationFaction:'Regiment of Imperial Mongrels',
  commodity:'Gold',count:200,total:32000000,sellPrice:160000,avgPricePaid:125000,
  tradeSource:'station_market',tradeSourceVerified:true,blackMarket:false,stolenGoods:false,
};
const auth={scope:'trusted',allowedSystems:[]};
const rows=(sale,token=auth)=>normalizeScoutActivityBatch({kind:'activity_batch',events:[sale]},token,{now}).events;
const good=rows(source);
assert.equal(good.length,1);
assert.equal(good[0].profit,7000000,'7M profit = total sale minus 200 times 125K cost');
assert.equal(good[0].bgsTradeEligible,true);
assert.equal(good[0].provisional,true);
assert.equal(good[0].stationFaction,source.stationFaction);
assert.equal(good[0].sourceEvent,'MarketSell');
const bad=[
  {tradeSource:'carrier_market'}, {tradeSource:'mined'}, {tradeSource:'mixed'},
  {tradeSourceVerified:false}, {stationType:'FleetCarrier'}, {blackMarket:true},
  {stolenGoods:true}, {stationFaction:''}, {avgPricePaid:0}, {avgPricePaid:undefined},
  {total:20000000}, {count:0}, {commodity:''},
];
for(const change of bad)assert.equal(rows({...source,...change}).length,0,'Must reject '+JSON.stringify(change));
assert.equal(rows(source,{scope:'restricted',allowedSystems:['Miwae']}).length,0);
assert.equal(rows({...source,profit:1_000_000_000})[0].profit,7000000,'Client-supplied profit is untrusted');
assert.equal(rows({...source,bgsTradeEligible:true,tradeSource:'mined'}).length,0,'Client eligibility cannot override mined cargo');
assert.equal(rows({...source,tradeSourceVerified:'true'}).length,0,'Proof must be explicit boolean');

const store=new Map();let puts=0;
const env={DAILY_ORDERS:{
  async get(key,{type}={}){const raw=store.get(key);return raw===undefined?null:(type==='json'?JSON.parse(raw):raw);},
  async put(key,value){puts++;store.set(key,String(value));},
}};
const first=await mergeEventsWithResult(env,'wolf',[good[0]],[],{lastScoutActivityAt:good[0].timestamp});
assert.equal(first.added,1);
assert.ok(puts>=2,'One event and one HUD change signal should be written');
const before=puts;
const duplicate=await mergeEventsWithResult(env,'wolf',[good[0]],[],{lastScoutActivityAt:good[0].timestamp});
assert.equal(duplicate.changed,false);
assert.equal(puts,before,'Duplicate sale cannot add KV writes');
const sync={...good[0]};delete sync.provisional;delete sync.ingestSource;
const reconciled=await mergeEventsWithResult(env,'wolf',[sync]);
assert.equal(reconciled.updated,1,'Frontier confirmation replaces provisional event');
assert.equal(reconciled.events.length,1);
assert.equal(reconciled.events[0].provisional,undefined);
assert.equal(reconciled.events[0].profitKnown,true);
assert.equal(reconciled.events[0].tradeSourceVerified,true);
assert.equal(reconciled.events[0].bgsTradeEligible,true);
console.log('Scout live trade server guards, 7M calculation, deduplication and CAPI reconciliation passed');

const exact={...source,systemAddress:'123456789',timestamp:'2026-10-08T03:55:00Z'};
const ordinalRows=[rows({...exact,saleOrdinal:1})[0],rows({...exact,saleOrdinal:2})[0]];
assert.equal(ordinalRows.length,2);
assert.equal(rows({...exact,saleOrdinal:0}).length,0,'Do not allow invalid sale occurrence');
assert.equal(rows({...exact,saleOrdinal:129}).length,0,'Do not allow unbounded sale occurrence');
assert.equal(rows({...exact,saleOrdinal:'bad'}).length,0);
const raw=[
  {timestamp:'2026-10-08T03:50:00Z',event:'Docked',StarSystem:'Diaba',
    SystemAddress:123456789,StationName:'Niijima Station',StationType:'Orbis',
    StationFaction:{Name:'Regiment of Imperial Mongrels'}},
  {timestamp:'2026-10-08T03:51:00Z',event:'MarketBuy',Type:'$Gold_Name;',
    Count:400,BuyPrice:125000,TotalCost:50000000},
  ...[1,2].map(()=>({timestamp:'2026-10-08T03:55:00Z',event:'MarketSell',
    Type:'$Gold_Name;',Type_Localised:'Gold',Count:200,
    TotalSale:32000000,SellPrice:160000,AvgPricePaid:125000})),
];
const frontierRows=parseJournal(raw.map(row=>JSON.stringify(row)).join('\n'),['Diaba']).events;
assert.equal(frontierRows.length,2,'Frontier must preserve two identical same-second journal sale lines');
assert.deepEqual(frontierRows.map(row=>row.saleOrdinal),[1,2]);
assert.deepEqual(frontierRows.map(row=>row.profit),[7000000,7000000]);

// Community BGS rule: a *personal hold transfer* preserves the original
// station buy; carrier market purchases and unverifiable imports do not.
const transferBase=[
  {timestamp:'2026-10-08T00:00:00Z',event:'CarrierStats',CarrierID:3700000123},
  {timestamp:'2026-10-08T00:01:00Z',event:'Docked',StarSystem:'Diaba',
    SystemAddress:123456789,StationName:'Saturn Ascending',StationType:'Coriolis',
    MarketID:1280000123,StationFaction:{Name:'Regiment of Imperial Mongrels'}},
  {timestamp:'2026-10-08T00:02:00Z',event:'MarketBuy',Type:'$Palladium_Name;',
    Count:100,BuyPrice:100000,TotalCost:10000000},
  {timestamp:'2026-10-08T00:03:00Z',event:'Docked',StarSystem:'Diaba',
    SystemAddress:123456789,StationName:'Pneuma',StationType:'FleetCarrier',
    MarketID:3700000123,StationFaction:{Name:'FleetCarrier'}},
  {timestamp:'2026-10-08T00:04:00Z',event:'CargoTransfer',
    Transfers:[{Type:'$Palladium_Name;',Count:100,Direction:'tocarrier'}]},
  {timestamp:'2026-10-10T00:03:00Z',event:'CargoTransfer',
    Transfers:[{Type:'$Palladium_Name;',Count:100,Direction:'toship'}]},
  {timestamp:'2026-10-10T00:04:00Z',event:'Docked',StarSystem:'Diaba',
    SystemAddress:123456789,StationName:'Eon Blue Apocalypse',StationType:'Orbis',
    MarketID:1280000999,StationFaction:{Name:'Regiment of Imperial Mongrels'}},
  {timestamp:'2026-10-10T00:05:00Z',event:'MarketSell',Type:'$Palladium_Name;',
    Type_Localised:'Palladium',Count:100,SellPrice:172000,
    TotalSale:17200000,AvgPricePaid:100000},
];
const carrierRows=(journal)=>parseJournal(journal.map(JSON.stringify).join('\n'),['Diaba']).events;
const carrierSale=carrierRows(transferBase).find(row=>row.type==='market_sell');
assert.equal(carrierSale.profit,7200000);
assert.equal(carrierSale.tradeSource,'station_market');
assert.equal(carrierSale.bgsTradeEligible,true,'Verified private carrier storage keeps station provenance');
const matchOrders={orders:[{id:'palladium',task:'Sell goods for profit',system:'Diaba',
  faction:'Regiment of Imperial Mongrels',status:'active',reporting:{type:'trade',target:20},
  workCycle:{cycleId:'transfer-test',cycleStartedAt:'2026-10-10T00:00:00Z',
    cycleEndsAt:'2026-10-11T00:00:00Z'}}]};
const eligible=matchVerifiedActivity([carrierSale],matchOrders).orderTotals
  .reduce((sum,row)=>sum+row.contribution,0);
assert.equal(eligible,7.2,'Only the sale on the order day contributes');
const noOwner=carrierRows(transferBase.filter(row=>row.event!=='CarrierStats'))
  .find(row=>row.type==='market_sell');
assert.equal(noOwner.bgsTradeEligible,false,'Carrier identity unavailable => reject');
const foreignCarrier=carrierRows(transferBase.map(row=>
  row.event==='CarrierStats'?{...row,CarrierID:3700000999}:row))
  .find(row=>row.type==='market_sell');
assert.equal(foreignCarrier.bgsTradeEligible,false,'Foreign carrier is not owned storage');
const marketPurchase=carrierRows(transferBase.map(row=>
  row.event==='MarketBuy'?{...row,Type:'$Unknown_Name;',Count:1}:row)
  .map(row=>row.event==='CargoTransfer'?{...row,Transfers:[{Type:'$Palladium_Name;',Count:100,Direction:row.Transfers[0].Direction}]}:row))
  .find(row=>row.type==='market_sell');
assert.equal(marketPurchase.bgsTradeEligible,false,'Absent original station buy => unknown');
const carrierBuyRows=[
  transferBase[0],transferBase[3],
  {...transferBase[2],timestamp:'2026-10-08T00:03:30Z'},
  transferBase[4],transferBase[5],transferBase[6],transferBase[7]
];
assert.equal(carrierRows(carrierBuyRows).find(row=>row.type==='market_sell').bgsTradeEligible,false,
  'Carrier-market buys do not become station trade by transfer');
console.log('Carrier personal-storage trade replay, missing owner, foreign owner, carrier market and Daily Orders tests passed');

const ledger=new Map();
const makeEnv=()=>({DAILY_ORDERS:{
  async get(key,{type}={}){const raw=ledger.get(key);return raw===undefined?null:(type==='json'?JSON.parse(raw):raw);},
  async put(key,value){ledger.set(key,String(value));},
}});
const e=makeEnv();
const liveFirst=await mergeEventsWithResult(e,'wolf-chunks',ordinalRows);
assert.equal(liveFirst.added,2,'Two real chunks must each receive one credit');
assert.equal(summarizeEvents(liveFirst.events).tradeEligibleProfit,14000000);
const confirmed=await mergeEventsWithResult(e,'wolf-chunks',frontierRows);
assert.equal(confirmed.added,0,'Frontier must replace Scout rows rather than duplicate sales');
assert.equal(confirmed.events.length,2,'Scout and Frontier represent the same two sales');
assert.equal(confirmed.events.every(row=>row.provisional!==true),true);
assert.equal(summarizeEvents(confirmed.events).tradeEligibleProfit,14000000);
assert.equal((await mergeEventsWithResult(e,'wolf-chunks',frontierRows)).changed,false,'Re-sync cannot increase trade credit');
assert.equal((await mergeEventsWithResult(e,'wolf-chunks',ordinalRows)).changed,false,'Scout retry cannot overwrite confirmed Frontier');
const distinct=rows({...exact,count:199,total:31840000,saleOrdinal:1})[0];
assert.equal((await mergeEventsWithResult(e,'wolf-chunks',[distinct])).added,1,'Distinct sale volume is a distinct credit');

// Legacy Scout and CAPI records may differ solely by the timestamp format
// or the numeric vs string SystemAddress. Re-key and reconcile them in-place.
const legacy=[
  {...ordinalRows[0],saleOrdinal:undefined,systemAddress:'123456789',timestamp:'2026-10-08T03:55:00.000Z'},
  {...frontierRows[0],saleOrdinal:undefined,timestamp:'2026-10-08T03:55:00Z'},
];
ledger.set('frontier-bgs-events:wolf-legacy',JSON.stringify({events:legacy,version:3}));
const repaired=await mergeEventsWithResult(e,'wolf-legacy',[frontierRows[0]]);
assert.equal(repaired.events.length,1,'Legacy Scout/CAPI duplicate must collapse');
assert.equal(repaired.events[0].provisional!==true,true);
assert.equal(summarizeEvents(repaired.events).tradeProfit,7000000);

// If a Frontier journal has insufficient old purchase history, later
// verified Scout evidence can qualify the exact sale without adding one.
const incomplete={...frontierRows[0],tradeSource:'unknown',
  tradeSourceVerified:false,bgsTradeEligible:false,tradeEligibilityReason:'purchase_provenance_unverified'};
const f=makeEnv();
const unfounded=await mergeEventsWithResult(f,'wolf-proof',[incomplete]);
assert.equal(unfounded.added,1);
const proof=await mergeEventsWithResult(f,'wolf-proof',[ordinalRows[0]]);
assert.equal(proof.events.length,1);
assert.equal(proof.events[0].bgsTradeEligible,true);
assert.equal(proof.events[0].provisional,undefined);
assert.equal((await mergeEventsWithResult(f,'wolf-proof',[incomplete])).events[0].bgsTradeEligible,true);
console.log('Trade split-chunk ordinals, normalized Scout/CAPI IDs, legacy repair, and idempotent sync passed');

const explorationStamp='2026-10-10T02:15:00Z';
const exploration={event:'MultiSellExplorationData',timestamp:explorationStamp,system:'Diaba',
  systemAddress:'123456789',station:'Niijima Station',stationType:'Orbis',
  stationFaction:'Regiment of Imperial Mongrels',amount:5500000,saleOrdinal:1};
const exploreRows=(sale,token=auth)=>normalizeScoutActivityBatch({kind:'activity_batch',events:[sale]},token,
  {now:Date.parse('2026-10-10T03:00:00Z')}).events;
const liveExploration=exploreRows(exploration)[0];
assert.equal(liveExploration.type,'exploration_sale');
assert.equal(liveExploration.amount,5500000);
assert.equal(liveExploration.provisional,true);
assert.equal(liveExploration.stationFaction,exploration.stationFaction);
for(const invalid of [{amount:0},{amount:-1},{amount:'invalid'},{amount:1.5},
  {saleOrdinal:0},{saleOrdinal:129},{station:''},{stationFaction:''},
  {stationType:''},{stationType:'FleetCarrier'},{systemAddress:''},{event:'SellOrganicData'}]){
  assert.equal(exploreRows({...exploration,...invalid}).length,0,'Invalid Cartographics sale '+JSON.stringify(invalid));
}
assert.equal(exploreRows(exploration,{scope:'restricted',allowedSystems:['Miwae']}).length,0);
assert.equal(exploreRows({...exploration,event:'SellExplorationData'}).length,1);
const cartographicsDock={timestamp:'2026-10-10T02:00:00Z',event:'Docked',StarSystem:'Diaba',
  SystemAddress:123456789,StationName:'Niijima Station',StationType:'Orbis',
  StationFaction:{Name:'Regiment of Imperial Mongrels'}};
const cartographicsSale={timestamp:explorationStamp,event:'MultiSellExplorationData',
  TotalEarnings:5500000,BaseValue:5000000,Bonus:500000,
  Discovered:[{SystemName:'Other Sector',NumBodies:12}]};
const cartographicsJournal=[cartographicsDock,cartographicsSale,{...cartographicsSale},
  {timestamp:'2026-10-10T02:15:01Z',event:'SellExplorationData',TotalEarnings:3000000,
   BaseValue:2900000,Bonus:100000}];
const cartographics=parseJournal(cartographicsJournal.map(JSON.stringify).join('\n'),['Diaba']);
assert.equal(cartographics.events.length,3);
assert.deepEqual(cartographics.events.map(e=>e.saleOrdinal),[1,2,1]);
const archive=makeEnv();
const liveTwo=[exploreRows({...exploration,saleOrdinal:1})[0],
  exploreRows({...exploration,saleOrdinal:2})[0]];
const uploaded=await mergeEventsWithResult(archive,'cartographics',liveTwo);
assert.equal(uploaded.added,2);
assert.equal(summarizeEvents(uploaded.events).explorationSales,11000000);
const settled=await mergeEventsWithResult(archive,'cartographics',cartographics.events);
assert.equal(settled.added,1,'One new sale, two Scout confirmations');
assert.equal(settled.events.length,3);
assert.equal(settled.events.every(e=>e.provisional!==true),true);
assert.equal(summarizeEvents(settled.events).explorationSales,14000000);
assert.equal((await mergeEventsWithResult(archive,'cartographics',cartographics.events)).changed,false);
assert.equal((await mergeEventsWithResult(archive,'cartographics',liveTwo)).changed,false);
const legacyStore=makeEnv();
await mergeEventsWithResult(legacyStore,'test-legacy-exploration',[
  {...liveExploration,saleOrdinal:undefined},
  {...cartographics.events[0],saleOrdinal:undefined},
]);
const legacyRepaired=await mergeEventsWithResult(legacyStore,'test-legacy-exploration',[cartographics.events[0]]);
assert.equal(legacyRepaired.events.length,1);
const carrierCartographics=parseJournal([JSON.stringify({...cartographicsDock,StationType:'FleetCarrier'}),
  JSON.stringify(cartographicsSale)].join('\n'),['Diaba']);
assert.equal(carrierCartographics.events.length,0);
assert.equal(carrierCartographics.excluded.length,1);
const explorationOrder={orders:[{
  id:'cartographics-order',task:'Sell exploration data',system:'Diaba',
  faction:'Regiment of Imperial Mongrels',status:'active',
  reporting:{type:'exploration',target:20},
  workCycle:{cycleId:'2026-10-10-test',
    cycleStartedAt:'2026-10-10T00:00:00Z',
    cycleEndsAt:'2026-10-11T00:00:00Z'},
}]};
const progress=events=>matchVerifiedActivity(events,explorationOrder).orderTotals
  .reduce((sum,row)=>sum+row.contribution,0);
assert.equal(progress(uploaded.events),11,'Two live Cartographics pages contribute 11 M Cr');
assert.equal(progress(settled.events),14,'Frontier confirmation totals 14 M Cr without duplicate credit');
console.log('Cartographics realtime/Frontier reconciliation, exact-page sale identity and carrier exclusion passed');


// RedeemVoucher uses the same journal identity whether it came from Scout's
// realtime upload (.000Z) or a later Frontier Sync (Z). A user journal captured
// one 3,218,143 Cr bounty redemption in 10-16; before this fix, Sync doubled it.
const bountyStamp='2026-10-12T05:51:59Z';
const bountySystem='NGC 2546 Sector UZ-G d10-16';
const bountyAddress=560820275507;
const bountyFaction='Regiment of Imperial Mongrels';
const redemption={
  timestamp:bountyStamp,event:'RedeemVoucher',Type:'bounty',Amount:3218143,
  Factions:[{Faction:bountyFaction,Amount:3218143}],
};
const dock={
  timestamp:'2026-10-12T05:50:18Z',event:'Docked',StarSystem:bountySystem,
  SystemAddress:bountyAddress,StationName:'Saturn Ascending',StationType:'Coriolis',
  StationFaction:{Name:bountyFaction},
};
const bountyJournal=[dock,redemption].map(JSON.stringify).join('\n');
const confirmedBounty=parseJournal(bountyJournal,[bountySystem]).events.find(x=>x.type==='bounties_redeemed');
assert.ok(confirmedBounty,'Frontier must parse voucher redemption');
const scoutBounty=normalizeScoutActivityBatch({
  kind:'activity_batch',events:[{
    event:'RedeemVoucher',timestamp:bountyStamp,
    system:bountySystem,systemAddress:String(bountyAddress),
    station:'Saturn Ascending',stationType:'Coriolis',stationFaction:bountyFaction,
    voucherType:'bounty',amount:3218143,
    factions:[{Faction:bountyFaction,Amount:3218143}],
  }],
},auth,{now:Date.parse('2026-10-12T06:00:00Z')}).events[0];
assert.equal(scoutBounty.timestamp,'2026-10-12T05:51:59.000Z');
assert.equal(confirmedBounty.timestamp,bountyStamp);
const bountyStorage=new Map();
const bountyEnv={DAILY_ORDERS:{
  async get(key,{type}={}){const value=bountyStorage.get(key);return value==null?null:(type==='json'?JSON.parse(value):value);},
  async put(key,value){bountyStorage.set(key,String(value));},
}};
const journalBountyOrders={orders:[{
  id:'redeem-bounties',task:'Redeem bounty vouchers',system:bountySystem,
  faction:bountyFaction,reporting:{type:'bounties',target:20},workCycle:{
    cycleStartedAt:'2026-10-12T00:00:00Z',cycleEndsAt:'2026-10-13T00:00:00Z',
  },
}]};
const bountyContribution=events=>matchVerifiedActivity(events,journalBountyOrders).orderTotals
  .reduce((sum,row)=>sum+row.contribution,0);
const realtimeVoucher=await mergeEventsWithResult(bountyEnv,'bounty-reconcile',[scoutBounty]);
assert.equal(realtimeVoucher.added,1);
assert.equal(realtimeVoucher.events.length,1);
const bountySynced=await mergeEventsWithResult(bountyEnv,'bounty-reconcile',[confirmedBounty]);
assert.equal(bountySynced.added,0,'Frontier must NOT add the Scout-reported redemption twice');
assert.equal(bountySynced.events.length,1);
assert.equal(bountySynced.events[0].provisional,undefined,'Authoritative Frontier event replaces Scout version');
assert.equal(bountyContribution(bountySynced.events),3.218,'One redeemed voucher credits one rounded bounty contribution');
assert.equal((await mergeEventsWithResult(bountyEnv,'bounty-reconcile',[confirmedBounty])).changed,false,
  'Repeated Frontier Sync must be idempotent');
const bountyRetry=await mergeEventsWithResult(bountyEnv,'bounty-reconcile',[scoutBounty]);
assert.equal(bountyRetry.events.length,1,'Scout retry must not recreate a second redeemed voucher');
assert.equal(bountyRetry.changed,false,'Scout retry must not reverse Frontier confirmation');
assert.equal(bountyRetry.events[0].provisional,undefined);
// Simulate the two legacy KV records created by the old, inconsistent hash.
// The next merge must collapse the duplicate even when no new vouchers arrive.
bountyStorage.set('frontier-bgs-events:bounty-legacy',JSON.stringify({
  events:[{...scoutBounty,id:'old-live-hash'},{...confirmedBounty,id:'old-capi-hash'}],
}));
const repairedBounties=await mergeEventsWithResult(bountyEnv,'bounty-legacy',[]);
assert.equal(repairedBounties.events.length,1,'Existing double-counted voucher records must repair on next Sync');
assert.equal(repairedBounties.events[0].provisional,undefined,'Repair must prefer confirmed Frontier evidence');
assert.equal(bountyContribution(repairedBounties.events),3.218);
// Distinct voucher redemptions and combat bonds still remain independent.
const distinctVoucher={...confirmedBounty,timestamp:'2026-10-12T05:52:01Z'};
const distinctResult=await mergeEventsWithResult(bountyEnv,'bounty-reconcile',[distinctVoucher]);
assert.equal(distinctResult.events.length,2);
const combatBounty=normalizeScoutActivityBatch({
  kind:'activity_batch',events:[{
    event:'RedeemVoucher',timestamp:bountyStamp,system:bountySystem,systemAddress:String(bountyAddress),
    station:'Saturn Ascending',stationType:'Coriolis',stationFaction:bountyFaction,
    voucherType:'combatbond',amount:3218143,factions:[{Faction:bountyFaction,Amount:3218143}],
  }],
},auth,{now:Date.parse('2026-10-12T06:00:00Z')}).events[0];
const combatConfirmed=parseJournal([dock,{...redemption,Type:'combatbond'}].map(JSON.stringify).join('\n'),
  [bountySystem]).events.find(x=>x.type==='combat_bonds_redeemed');
const combatFirst=await mergeEventsWithResult(bountyEnv,'combat-bond-reconcile',[combatBounty]);
const combatSynced=await mergeEventsWithResult(bountyEnv,'combat-bond-reconcile',[combatConfirmed]);
assert.equal(combatFirst.events.length,1);
assert.equal(combatSynced.events.length,1,'Combat bond redemption must also dedupe Scout vs CAPI');
assert.equal((await mergeEventsWithResult(bountyEnv,'combat-bond-reconcile',[combatBounty])).changed,false);
console.log('Bounty + combat-bond Scout/CAPI redemption dedupe, legacy repair and idempotent sync passed');

// Law & Disorder phase 1C: preserve our existing squad policy, not a claim
// about Frontier's actual post-update BGS attribution. Synthetic legacy-schema
// fixtures; no new journal event names or fields are assumed.
{
  const faction='Regiment of Imperial Mongrels';
  const rival='The Consortium';
  const redeemTime='2026-10-08T03:55:00Z';
  const voucher={event:'RedeemVoucher',timestamp:redeemTime,system:'Diaba',
    systemAddress:'123456789',station:'Niijima Station',stationType:'Orbis',
    stationFaction:rival,voucherType:'bounty',amount:15_000_000,
    factions:[{Faction:faction,Amount:12_000_000},{Faction:rival,Amount:3_000_000}]};
  const normalize=v=>normalizeScoutActivityBatch({kind:'activity_batch',events:[v]},auth,{now});
  const orders={orders:['Diaba','NGC 2546 Sector UZ-G d10-16'].map((system,i)=>({
    id:'bounty-policy-'+i,task:'Bounty vouchers',system,faction,status:'active',
    reporting:{type:'bounties',target:20},
    workCycle:{cycleId:'voucher-policy-'+i,cycleStartedAt:'2026-10-08T00:00:00Z',
      cycleEndsAt:'2026-10-09T00:00:00Z'}
  }))};
  const verify=events=>{
    const matched=matchVerifiedActivity(events,orders);
    assert.equal(matched.orderTotals.length,1,'Do not credit a different system or issuer');
    assert.equal(matched.orderTotals[0].orderId,'bounty-policy-0');
    assert.equal(matched.orderTotals[0].contribution,12,'Only the issuing faction share counts');
    const [preview]=buildRewardPreview(matched.orderTotals);
    assert.equal(preview.entitlementMillions,12,'Existing default bounty reward remains 1:1');
    assert.equal(preview.capMillions,30,'Existing default minimum cap remains 30M');
  };
  verify(normalize(voucher).events);
  const dock={timestamp:'2026-10-08T03:50:00Z',event:'Docked',StarSystem:'Diaba',
    SystemAddress:123456789,StationName:'Niijima Station',StationType:'Orbis',StationFaction:{Name:rival}};
  const redemption={timestamp:redeemTime,event:'RedeemVoucher',Type:'bounty',
    Amount:voucher.amount,Factions:voucher.factions};
  const parse=(d,e)=>parseJournal([d,e].map(JSON.stringify).join('\n'),['Diaba']);
  verify(parse(dock,redemption).events);
  const carrier=normalize({...voucher,stationType:'FleetCarrier',stationFaction:'FleetCarrier'});
  assert.equal(carrier.events.length,0,'Carrier voucher remains excluded');
  assert.equal(carrier.excluded.length,1);
  const capiCarrier=parse({...dock,StationType:'FleetCarrier',StationFaction:{Name:'FleetCarrier'}},redemption);
  assert.equal(capiCarrier.events.filter(e=>e.type==='bounties_redeemed').length,0);
  assert.equal(capiCarrier.excluded.filter(e=>e.type==='bounties_redeemed').length,1);
  assert.equal(matchVerifiedActivity(normalize({...voucher,voucherType:'combatbond'}).events,orders).orderTotals.length,0);
  assert.equal(matchVerifiedActivity(parse(dock,{...redemption,Type:'CombatBond'}).events,orders).orderTotals.length,0);
  assert.equal(matchVerifiedActivity(normalize({...voucher,timestamp:'2026-10-07T23:59:00Z'}).events,orders).orderTotals.length,0);
  assert.equal(matchVerifiedActivity(normalize(voucher).events,{orders:[orders.orders[1]]}).orderTotals.length,0);
  console.log('Law & Disorder policy regression: redemption system, issuer split, carrier exclusion, cycle and reward defaults');
}

// Crime reports (including payoff) and scans never redeem a voucher.
const personalEvents=['CommitCrime','CrimeVictim','CrimeConfirm','CrimeBountyPayoff','ShipTargeted'].map(event=>
  JSON.stringify({event,timestamp:'2026-12-11T00:21:00Z',Jurisdictions:[{Type:'Faction',Name:'Example',Bounty:1000000}]}));
assert.deepEqual(parseJournal(personalEvents.join('\n'),[bountySystem]).events,[]);

// Post-audit QA-A / QA-C: one journal sale, with or without localized text.
{
  const capiRaw=raw.map(row=>{const copy={...row};delete copy.Type_Localised;return copy;});
  const rawSales=parseJournal(capiRaw.map(JSON.stringify).join('\n'),['Diaba']).events;
  assert.deepEqual(rawSales.map(x=>x.saleOrdinal),[1,2]);
  for(const [i,sequence] of [[0,[ordinalRows,rawSales]],[1,[rawSales,ordinalRows]]]){
    const owner='qa-token-order-'+i;
    for(const batch of sequence)await mergeEventsWithResult(e,owner,batch);
    const final=await mergeEventsWithResult(e,owner,[]);
    assert.equal(final.events.length,2,'Two actual same-second sales, not four');
    assert.equal(summarizeEvents(final.events).tradeEligibleProfit,14000000);
    assert.equal(final.events.every(x=>x.provisional!==true),true);
  }
  ledger.set('frontier-bgs-events:qa-token-legacy',JSON.stringify({events:[
    {...ordinalRows[0],id:'scout-old'},{...rawSales[0],id:'frontier-old'},
    {...ordinalRows[1],id:'scout-second'},{...rawSales[1],id:'frontier-second'},
  ]}));
  const repaired=await mergeEventsWithResult(e,'qa-token-legacy',[]);
  assert.equal(repaired.events.length,2);
  assert.equal(repaired.removed,2);
  assert.equal(summarizeEvents(repaired.events).tradeProfit,14000000);
  const different=rows({...exact,commodity:'Silver',saleOrdinal:1})[0];
  assert.equal((await mergeEventsWithResult(e,'qa-token-legacy',[different])).events.length,3);
  const mixed=raw.map((row,index)=>index===3?{...row,Type_Localised:undefined}:row);
  assert.deepEqual(parseJournal(mixed.map(JSON.stringify).join('\n'),['Diaba']).events.map(x=>x.saleOrdinal),[1,2]);
  for(const change of [{total:36000000},{sellPrice:180000},{count:199},{avgPricePaid:1.5},
      {total:32000000.5},{total:Infinity},{sellPrice:true},{avgPricePaid:-1}]){
    assert.equal(rows({...source,...change}).length,0,'Contradictory Scout evidence: '+JSON.stringify(change));
  }
  const invalidCapi=raw.slice(0,3).map(row=>row.event==='MarketSell'?{...row,TotalSale:36000000}:row);
  assert.equal(parseJournal(invalidCapi.map(JSON.stringify).join('\n'),['Diaba']).events.length,0);
  const unknownCost=raw.slice(0,3).map(row=>row.event==='MarketSell'?{...row,AvgPricePaid:undefined}:row);
  const unknown=parseJournal(unknownCost.map(JSON.stringify).join('\n'),['Diaba']).events[0];
  assert.equal(unknown.profitKnown,false);
  assert.equal(unknown.bgsTradeEligible,false);
  const zeroCost=raw.slice(0,3).map(row=>row.event==='MarketSell'?{...row,AvgPricePaid:0}:row);
  assert.equal(parseJournal(zeroCost.map(JSON.stringify).join('\n'),['Diaba']).events[0].bgsTradeEligible,false);
}
console.log('Post-audit token identity, both source orders, historical repair, distinct sales and gross arithmetic checks passed');

// QA-A: raw identity is independent of presentation language. A distinct
// commodity with the same amount, timestamp and ordinal still survives.
{
  const localized=rows({...exact,commodity:'Or',commodityCode:'$Gold_Name;',saleOrdinal:1})[0];
  const localized2=rows({...exact,commodity:'Or',commodityCode:'gold',saleOrdinal:2})[0];
  const french=parseJournal(raw.map(r=>JSON.stringify({...r,Type_Localised:r.event==='MarketSell'?'Or':r.Type_Localised})).join('\n'),['Diaba']).events;
  assert.deepEqual(french.map(x=>[x.commodityCode,x.saleOrdinal]),[['gold',1],['gold',2]]);
  for(const [i,sequence] of [[0,[[localized,localized2],frontierRows]],[1,[french,ordinalRows]],[2,[frontierRows,[localized,localized2]]]]){
    const owner='qa-localization-'+i;
    for(const batch of sequence)await mergeEventsWithResult(e,owner,batch);
    const result=await mergeEventsWithResult(e,owner,[]);
    assert.equal(result.events.length,2);
    assert.equal(summarizeEvents(result.events).tradeEligibleProfit,14000000);
    const silver=rows({...exact,commodity:'Argent',commodityCode:'silver',saleOrdinal:1})[0];
    assert.equal((await mergeEventsWithResult(e,owner,[silver])).events.length,3);
  }
  for(const code of ['',false,'bad code!','a'.repeat(129)])assert.equal(rows({...exact,commodityCode:code}).length,0);
}
console.log('Raw journal commodity code survives localized display changes and preserves distinct same-second sales');

// Independent re-audit: only missing origin is enrichable, not exclusion.
{
  const parseSale=(changes,buyChanges={})=>parseJournal(raw.slice(0,3).map(r=>JSON.stringify(
    r.event==='MarketSell'?{...r,...changes}:r.event==='MarketBuy'?{...r,...buyChanges}:r
  )).join('\n'),['Diaba']).events[0];
  const noBuy=changes=>parseJournal([raw[0],{...raw[2],...changes}].map(JSON.stringify).join('\n'),['Diaba']).events[0];
  const denied=[
    noBuy({BlackMarket:true}),noBuy({StolenGoods:true}),parseSale({AvgPricePaid:0}),
    parseSale({AvgPricePaid:160000}),noBuy({AvgPricePaid:undefined}),
    {...frontierRows[0],tradeSource:'mined',tradeSourceVerified:false,bgsTradeEligible:false,tradeEligibilityReason:'purchase_provenance_unverified'},
    {...frontierRows[0],tradeSource:'carrier_market',tradeSourceVerified:false,bgsTradeEligible:false,tradeEligibilityReason:'purchase_provenance_unverified'},
    {...frontierRows[0],tradeSource:'mixed',tradeSourceVerified:false,bgsTradeEligible:false,tradeEligibilityReason:'purchase_provenance_unverified'},
    noBuy({AvgPricePaid:130000}),
    {...incomplete,blackMarket:undefined,stolenGoods:undefined}
  ];
  for(const [i,authoritative] of denied.entries()){
    assert.equal(authoritative.bgsTradeEligible,false);
    for(const [j,batches] of [[0,[[ordinalRows[0]],[authoritative]]],[1,[[authoritative],[ordinalRows[0]]]]]){
      const owner='qa-explicit-exclusion-'+i+'-'+j;
      for(const batch of batches)await mergeEventsWithResult(e,owner,batch);
      const after=await mergeEventsWithResult(e,owner,[ordinalRows[0]]);
      assert.equal(after.events.length,1);
      assert.equal(after.events[0].bgsTradeEligible,false,'Explicit exclusion or contradictory evidence must survive: '+i);
      assert.equal(after.events[0].provisional,undefined);
      assert.equal(summarizeEvents(after.events).tradeEligibleProfit,0);
    }
  }
  assert.equal(rows({...exact,stationFaction:'FleetCarrier'}).length,0);
  const validMissing=noBuy({});
  assert.equal(validMissing.tradeEligibilityReason,'purchase_provenance_unverified');
  const first=await mergeEventsWithResult(e,'qa-eligible-origin',[validMissing]);
  assert.equal(first.events[0].bgsTradeEligible,false);
  const enriched=await mergeEventsWithResult(e,'qa-eligible-origin',[ordinalRows[0]]);
  assert.equal(enriched.events[0].bgsTradeEligible,true);
  assert.equal(enriched.events[0].profit,7000000);
  assert.equal(enriched.events[0].provisional,undefined);
}
console.log('Re-audit: confirmed trade exclusion precedence, cost conflicts and voucher retry confirmation passed');

// R1 exact independent audit fixture: localized replay after paid 10M
// plus the malformed historical 36M gross correction. No ledger writes.
{
 const timestamp='2026-10-08T03:55:00Z',system='Diaba',faction='Mongrels';
 const event=(event,fields)=>({event,timestamp,...fields});
 const begin=[event('Location',{StarSystem:system,SystemAddress:123,Docked:true,StationName:'Port',StationType:'Orbis',StationFaction:{Name:faction},MarketID:42}),event('Cargo',{Count:0}),event('MarketBuy',{Type:'gold',Count:400,BuyPrice:110000,TotalCost:44000000})];
 const sale=event('MarketSell',{Type:'gold',Type_Localised:'Or',Count:200,SellPrice:160000,TotalSale:32000000,AvgPricePaid:110000});
 const parse=(sale,head=begin)=>parseJournal([...head,sale].map(JSON.stringify).join('\n'),[system]).events[0];
 const fresh=parse(sale);
 const old={...fresh,id:'2605c716c-old',commodity:'Or'};
 delete old.commodityCode;delete old.blackMarket;delete old.stolenGoods;
 const {matchVerifiedActivityHistory}=await import('../lib/order-activity.js');
 const {buildRewardDryRun}=await import('../lib/reward-dry-run.js');
 const {DEFAULT_REWARD_SETTINGS}=await import('../lib/reward-rules.js');
 const current={cycleId:'one',orders:[{id:'sale',logicalKey:'sale-key',revision:1,task:'Sell goods for profit',system,faction,status:'active',reporting:{type:'trade',target:20},workCycle:{cycleId:'one',cycleStartedAt:'2026-10-08T00:00:00Z',cycleEndsAt:'2026-10-09T00:00:00Z'}}]};
 const historyRecords=[{state:'applied',cycleId:'one',after:current,appliedAt:'2026-10-08T00:00:00Z',publicationId:'pub',afterHash:'test'}];
 const paid=Object.freeze({kind:'verified_order',sourceCycleId:'one',ownerId:'pilot',sourceLogicalKey:'sale-key',amountCredits:10000000,status:'paid'});
 const dry=async events=>(await buildRewardDryRun({current,historyRecords,accounts:[{userId:'pilot',matched:matchVerifiedActivityHistory(events.filter(x=>x.provisional!==true),current,{depth:7})}],ledgerEntries:[paid],rewardSettings:DEFAULT_REWARD_SETTINGS})).summary;
 ledger.set('frontier-bgs-events:qa-paid-upgrade',JSON.stringify({events:[old]}));
 assert.equal((await dry(await getEvents(e,'qa-paid-upgrade'))).wouldCreateCredits,0);
 const replay=await mergeEventsWithResult(e,'qa-paid-upgrade',[fresh]);
 assert.equal(replay.events.length,1);
 assert.equal(replay.events[0].commodityCode,'gold');
 assert.equal(summarizeEvents(replay.events).tradeEligibleProfit,10000000);
 assert.equal((await dry(replay.events)).wouldCreateCredits,0);
 assert.equal((await mergeEventsWithResult(e,'qa-paid-upgrade',[fresh])).changed,false);
 assert.equal(paid.amountCredits,10000000);
 // Two identical same-second transactions survive by ordinal.
 ledger.set('frontier-bgs-events:qa-two-old',JSON.stringify({events:[old,{...old,saleOrdinal:2}]}));
 const two=await mergeEventsWithResult(e,'qa-two-old',[fresh,{...fresh,saleOrdinal:2}]);
 assert.equal(two.events.length,2);
 assert.equal(summarizeEvents(two.events).tradeEligibleProfit,20000000);
 // Different label with otherwise identical economics is not evidence of a
 // translation. Preserve both, exclude them from automatic reward matching.
 ledger.set('frontier-bgs-events:qa-ambiguous',JSON.stringify({events:[{...old,commodity:'Unknown historical label'}]}));
 const uncertain=await mergeEventsWithResult(e,'qa-ambiguous',[fresh]);
 assert.equal(uncertain.events.length,2);
 assert(uncertain.events.every(r=>r.tradeReviewReason==='ambiguous_legacy_trade_identity'));
 assert.equal(matchVerifiedActivity(uncertain.events,current).orderTotals.length,0);
 assert.equal((await mergeEventsWithResult(e,'qa-ambiguous',[fresh])).changed,false);
 // Already-existing duplicate pair must be guarded even without resync.
 ledger.set('frontier-bgs-events:qa-read-pair',JSON.stringify({events:[old,fresh]}));
 assert.equal((await getEvents(e,'qa-read-pair')).length,1);
 assert.equal((await dry(await getEvents(e,'qa-read-pair'))).wouldCreateCredits,0);
 const corrected=parse({...sale,AvgPricePaid:125000},[...begin.slice(0,2),{...begin[2],BuyPrice:125000,TotalCost:50000000}]);
 const malformed={...corrected,total:36000000,profit:11000000};
 ledger.set('frontier-bgs-events:qa-malformed',JSON.stringify({events:[malformed]}));
 assert.equal(matchVerifiedActivity(await getEvents(e,'qa-malformed'),current).orderTotals.length,0);
 const rejected=parseJournal([...begin,{...sale,TotalSale:36000000}].map(JSON.stringify).join('\n'),[system]).events;
 assert.equal(rejected.length,0);
 const repaired=await mergeEventsWithResult(e,'qa-malformed',[corrected]);
 assert.equal(repaired.events.length,2,'Malformed historic evidence retained for review');
 assert.equal(repaired.events.find(r=>r.total===36000000).tradeReviewReason,'historical_trade_arithmetic_invalid');
 assert.equal(summarizeEvents(repaired.events).tradeEligibleProfit,7000000);
 assert.equal(matchVerifiedActivity(repaired.events,current).orderTotals[0].contribution,7);
}
console.log('R1: historical localized replay produces no new paid entitlement; malformed and ambiguous history withheld');
