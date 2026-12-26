import { normalizeScoutCoordinates } from '../lib/scout-systems.js';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { resolveSystemWorkCycle } from '../lib/daily-order-cycle.js';
import { validatedConflictRows } from '../lib/bgs-conflict-validation.js';
import { systemSecurityDisplay } from '../lib/system-security.js';
import { applyFacilityObservationPayload, applyHostEstimates, applyHostOverrides, applyMobilePlacements, applyCarrierPlacementOverrides, estimateHostBody } from '../lib/orrery-facility-observations.js';
import { normalizeScoutFacilityObservation, recordScoutFacilityObservation, readScoutFacilityObservationPayload } from '../lib/scout-facility-observations.js';
import { normalizeScoutFacilityVisit, deriveStationHostCandidate, deriveMobileStationPlacement, diagnoseStationHostCandidate, recordScoutFacilityVisit, readScoutFacilityVisits } from '../lib/scout-facility-visits.js';
import { normalizeFacilityHostOverride, recordFacilityHostOverride, readFacilityHostOverridePayload } from '../lib/orrery-facility-host-overrides.js';
import { latestStationVisits } from '../functions/api/orrery/facility-observations.js';
import { normalizeScoutActivityBatch, systemAuthorized as activitySystemAuthorized } from '../lib/scout-activity.js';
import { mergeEventsWithResult, parseJournal } from '../lib/frontier.js';
import { readOrderProgressSnapshot } from '../functions/api/operations/order-reports.js';

const required=[
  'downloads/mongrel-scout/load.py',
  'downloads/mongrel-scout/README.md',
  'functions/api/operations/scout-tokens.js',
  'functions/api/operations/scout-ingest.js',
  'functions/api/operations/scout-activity.js',
  'lib/scout-activity.js',
  'functions/api/hud/auth.js',
  'functions/api/orrery/facility-observations.js',
  'lib/orrery-facility-observations.js',
  'lib/scout-facility-observations.js',
  'lib/scout-facility-visits.js',
  'lib/orrery-facility-host-overrides.js',
  'functions/api/orrery/host-override.js',
  'js/wolf-bgs-scout.js',
  'functions/downloads/mongrel-scout.zip.js',
];
for(const path of required)assert.ok(existsSync(path),`${path} missing`);

const plugin=readFileSync('downloads/mongrel-scout/load.py','utf8');
const runtimeVersion = plugin.match(/^PLUGIN_VERSION = "(\d+\.\d+\.\d+)"$/m);
const releaseVersion = readFileSync('downloads/mongrel-scout/README.md','utf8').match(/^## Scout (\d+\.\d+\.\d+) — .+/);
assert.ok(runtimeVersion && releaseVersion, 'Scout version metadata missing');
assert.equal(runtimeVersion[1], releaseVersion[1], 'Scout runtime and release notes disagree');
for(const pattern of [
  /def plugin_start3/,
  /def plugin_prefs/,
  /def prefs_changed/,
  /def journal_entry/,
  /def dashboard_entry/,
  /destinationBodyId/,
  /lastDestination/,
  /facility_visit/,
  /_build_station_visit_payload/,
  /distanceToArrivalLs/,
  /Station context recorded:/,
  /Host verified:/,
  /FSDJump/,
  /Location/,
  /CarrierJump/,
  /Market/,
  /ApproachSettlement/,
  /ShipTargeted/,
  /Subsystem_Localised/,
  /SubsystemHealth/,
  /HullDamage/,
  /combat\.target/,
  /_update_hud_status/,
  /planetRadius/,
  /_build_market_payload/,
  /_build_facility_payload/,
  /Market updated:/,
  /Facility mapped:/,
  /HUD_BRIDGE_HOST = "127\.0\.0\.1"/,
  /HUD_BRIDGE_PORT = 43857/,
  /DockingRequested/,
  /DockingGranted/,
  /DockingDenied/,
  /DockingCancelled/,
  /DockingTimeout/,
  /Docked/,
  /Undocked/,
  /CarrierStats/,
  /CarrierJumpRequest/,
  /CarrierJumpCancelled/,
  /carrier\.jump_request/,
  /carrier\.jump_cancelled/,
  /SupercruiseEntry/,
  /SupercruiseExit/,
  /docking\.granted/,
  /carrier\.stats/,
  /ThreadingHTTPServer/,
  /\/v1\/health/,
  /\/v1\/state/,
  /\/v1\/events/,
  /\/v1\/site-feed\/ack/,
  /\/v1\/mining\/report/,
  /\/v1\/mining\/center/,
  /\/v1\/mining\/data/,
  /\/v1\/mining\/centers/,
  /HUD_SITE_FEED_REFRESH_SECONDS = 30\.0/,
  /HUD_SITE_FEED_SAFETY_REFRESH_SECONDS = 600\.0/,
  /def _hud_site_manifest_endpoint/,
  /def _refresh_hud_site_manifest_once/,
  /def _hud_manifest_signature/,
  /invalid_hud_manifest/,
  /Compatibility fallback/,
  /HUD_MINING_REPORT_ENDPOINT/,
  /HUD_MINING_CENTER_ENDPOINT/,
  /HUD_MINING_DATA_ENDPOINT/,
  /HUD_MINING_DATA_ENDPOINT = "https:\/\/ten16-archive\.pages\.dev\/api\/mining"/,
  /HUD_MINING_CENTERS_ENDPOINT/,
  /FSD_OPTIMAL_MASS/,
  /GUARDIAN_FSD_BOOST/,
  /def _extract_jump_model/,
  /def _update_current_jump_range_locked/,
  /def _refresh_hud_site_feed_once/,
  /def _submit_hud_mining_request/,
  /def _fetch_hud_mining_resource/,
  /def plugin_stop/,
  /def _publish_hud_event/,
  /def _update_hud_system_context/,
  /def _restore_last_system_context/,
  /def _normalize_hud_event/,
  /MongrelScoutOwnerCarrier/,
  /MongrelScoutLastSystem/,
  /monitor\.is_live_galaxy/,
  /timeout_session\.new_session/,
  /threading\.Thread/,
  /event_generate/,
  /Regiment of Imperial Mongrels/,
  /Authorization/,
  /Bearer/,
  /MongrelScoutToken/,
  /^PLUGIN_VERSION = "\d+\.\d+\.\d+"$/m,
  /HUD_BRIDGE_VERSION = 9/,
  /MongrelScoutCargoMissionCache/,
  /def _update_cargo_missions_from_journal/,
  /def _recover_cargo_missions_from_recent_journals/,
  /MissionAccepted/,
  /Journal\*\.log/,
  /def _build_local_cargo_state/,
  /CargoJSON/,
  /missionNeeds/,
  /MongrelScoutCargoPriorityFaction/,
  /\/v1\/cargo-priority/,
  /def _apply_cargo_priority/,
  /"faction": str\(entry\.get\("Faction"\)/,
  /stolenItems/,
  /limpets/,
  /StarPos/,
  /Not assigned:/,
  /Scout rate limit reached/,
  /BGS upload/,
  /detail_text/,
  /DEFAULT_ACTIVITY_ENDPOINT/,
  /ACTIVITY_BATCH_DELAY_SECONDS = 8\.0/,
  /MongrelScoutActivityMissionOrigins/,
  /def _remember_activity_mission_origin/,
  /def _build_realtime_activity_payload/,
  /def _queue_realtime_activity/,
  /def _send_activity_batch/,
  /MissionCompleted/,
  /ColonisationContribution/,
  /ColonisationConstructionDepot/,
  /activity_batch/,
])assert.match(plugin,pattern);
assert.doesNotMatch(plugin,/"cmdr"\s*:/i,'Scout payload must not transmit commander name');
assert.doesNotMatch(plugin, /_build_station_visit_payload[\s\S]{0,900}station_type\.casefold\(\)[\s\S]{0,120}fleetcarrier/i, 'Scout must not discard Fleet Carrier station visits');
assert.match(plugin,/Commander name[\s\S]{0,260}cargo inventory, credit balance/i);
assert.match(plugin,/history are not transmitted/i);
assert.match(plugin,/commodity prices, supply and demand/i,'Scout privacy copy should disclose market fields');
assert.match(plugin,/facility market ID, host body ID\/name, latitude and longitude/i,'Scout privacy copy should disclose facility placement fields');
assert.match(plugin,/local-only bridge state/i,'Scout privacy copy should distinguish local HUD identity from cloud uploads');
assert.match(plugin,/curated 10-16 mining archive/i,'Scout privacy copy should disclose explicit HUD mining submissions');
assert.match(plugin,/near-real-time Mission Control and Colonization progress/i,'Scout privacy copy should disclose realtime activity uploads');
assert.match(plugin,/MissionCompleted faction\/influence effects/i);
assert.match(plugin,/event-driven rather than continuously polled/i);
assert.match(plugin,/Intentionally no Access-Control-Allow-Origin header/,'Local bridge must not opt arbitrary web pages into CORS');
assert.doesNotMatch(plugin,/send_header\("Access-Control-Allow-Origin"/,'Local HUD bridge must not emit a permissive CORS header');
assert.match(plugin,/_publish_hud_event\(cmdr, system, station, entry\)[\s\S]*token = \(config\.get_str\(KEY_TOKEN\)/,'Local HUD events must publish before cloud token checks');
assert.doesNotMatch(plugin,/"cmdr"\s*:/i,'Market payload must not transmit commander name');

const tokenApi=readFileSync('functions/api/operations/scout-tokens.js','utf8');
for(const pattern of [
  /site_admin_required/,
  /crypto\.randomUUID/,
  /crypto\.getRandomValues/,
  /sha256Hex/,
  /mscout_/,
  /lastSeenAt/,
  /lastSystem/,
  /onRequestPatch/,
  /onRequestDelete/,
  /restricted_systems_required/,
  /normalizeAllowedSystems/,
  /scope/,
  /allowedSystems/,
  /DEFAULT_RATE_LIMIT_PER_HOUR = 120/,
])assert.match(tokenApi,pattern);
assert.doesNotMatch(tokenApi,/state\.tokens\[id\]\s*=\s*\{[^}]*token,/s,'Raw Scout token must not be persisted');

const hudAuth=readFileSync('functions/api/hud/auth.js','utf8');
for(const pattern of [/wolf-bgs-scout-tokens-v1/,/Authorization/,/Bearer/,/sha256Hex/,/constantTimeEqual/,/site_admin/])assert.match(hudAuth,pattern);
assert.doesNotMatch(hudAuth,/token\s*:/i,'HUD auth response must not expose the raw Scout token');

const activityEndpoint=readFileSync('functions/api/operations/scout-activity.js','utf8');
for(const pattern of [/mergeEventsWithResult/,/normalizeScoutActivityBatch/,/lastScoutActivityAt/,/scout_owner_not_bound/,/scout_rate_limit_reached/])assert.match(activityEndpoint,pattern);

const ingest=readFileSync('functions/api/operations/scout-ingest.js','utf8');
for(const pattern of [
  /Authorization/,
  /Bearer/,
  /sha256Hex/,
  /constantTimeEqual/,
  /mongrels_not_present/,
  /wolf-bgs-scout-snapshots-v1/,
  /factionWonDays|wonDays/,
  /FSDJump/,
  /Location/,
  /CarrierJump/,
  /handleMarketSnapshot/,
  /recordScoutMarketSnapshot/,
  /handleFacilityObservation/,
  /handleFacilityVisitObservation/,
  /handleFacilityHostObservation/,
  /recordScoutFacilityObservation/,
  /recordScoutFacilityVisit/,
  /deriveStationHostCandidate/,
  /ApproachSettlement/,
  /facility_visit/,
  /StationHost/,
  /trade_storage_not_configured/,
  /systemAuthorized/,
  /system_not_authorized/,
  /scout_rate_limit_reached/,
  /RATE_KEY_PREFIX/,
  /DEFAULT_RATE_LIMIT_PER_HOUR = 120/,
  /Retry-After/,
  /expirationTtl:7200/,
  /starPos:normalizeCoordinates/,
  /lastCoords:snapshot\.starPos/,
])assert.match(ingest,pattern);

const ingestFactory=new Function('normalizeCoordinates',
  ingest.replace(/^import[^\n]+\n/gm,'').replace(/\bexport\s+/g,'')+
  '; return {normalizeSnapshot,systemAuthorized,normalizeAllowedSystems,normalizeScope,normalizeCoordinates,consumeRateLimit,isFacilityPayload,isFacilityVisitPayload,isFacilityHostPayload,DEFAULT_RATE_LIMIT_PER_HOUR};'
);
const ingestHelpers=ingestFactory(normalizeScoutCoordinates);
const boardInput={event:'Location',timestamp:'2026-12-11T00:19:18Z',system:'LP 45-128',
  security:'$GALAXY_MAP_SECURITY_high_criminal;',securityLocalized:'Translated',
  government:'$government_Anarchy;',governmentLocalized:'Translated government',
  factions:[{name:'LP 45-128 Jet Syndicate',government:'Anarchy'}]};
const ingested=ingestHelpers.normalizeSnapshot(boardInput);
for(const key of ['security','securityLocalized','government','governmentLocalized']){
  assert.equal(ingested[key],boardInput[key]);
}
assert.equal(ingested.factions[0].government,'Anarchy');
assert.equal(ingested.factions[0].influence,null);
for(const [input,expected] of [[null,null],[undefined,null],['',null],[' ',null],[false,null],[-0.1,null],[101,null],[0,0],[0.005,0.5],[0.42,42],[1,100],[42,42]]){
  const result=ingestHelpers.normalizeSnapshot({...boardInput,factions:[{name:'Regiment of Imperial Mongrels',influence:input,state:'Boom',activeStates:['Boom','Civil Liberty']}]});
  assert.equal(result.factions[0].influence,expected,`Scout ingest influence ${String(input)}`);
  assert.deepEqual(result.factions[0].activeStates,['Boom','Civil Liberty']);
}
assert.equal(ingestHelpers.normalizeSnapshot({...boardInput,government:undefined}).government,'');
assert.equal(ingestHelpers.systemAuthorized({scope:'trusted',allowedSystems:[]},'Anywhere'),true);
assert.equal(ingestHelpers.systemAuthorized({scope:'restricted',allowedSystems:['Baldur','Miwae']},'  baldur  '),true);
assert.equal(ingestHelpers.systemAuthorized({scope:'restricted',allowedSystems:['Baldur','Miwae']},'Diaba'),false);
assert.equal(ingestHelpers.DEFAULT_RATE_LIMIT_PER_HOUR,120);
assert.equal(ingestHelpers.isFacilityPayload({event:'ApproachSettlement'}),true);
assert.equal(ingestHelpers.isFacilityPayload({kind:'facility'}),true);
assert.equal(ingestHelpers.isFacilityVisitPayload({kind:'facility_visit'}),true);
assert.equal(ingestHelpers.isFacilityHostPayload({event:'StationHost'}),true);
assert.equal(ingestHelpers.isFacilityHostPayload({kind:'facility_host'}),true);

const activityNow=Date.parse('2026-10-06T18:00:00Z');
assert.equal(activitySystemAuthorized({scope:'restricted',allowedSystems:['NGC 2546 Sector UZ-G d10-16']},'ngc 2546 sector uz-g d10-16'),true);
const realtime=normalizeScoutActivityBatch({
  kind:'activity_batch',
  events:[
    {
      event:'MissionCompleted',
      timestamp:'2026-10-06T17:55:00Z',
      system:'NGC 2546 Sector UZ-G d10-16',
      systemAddress:'560820275507',
      station:'Eon Blue Apocalypse',
      missionId:8123,
      faction:'Wolf 258 Dynasty',
      missionOrigin:{
        missionId:'8123',
        acceptedAt:'2026-10-06T17:20:00Z',
        originSystem:'NGC 2546 Sector OQ-H b38-0',
        originSystemAddress:'111111111111',
        originStation:'Test Port',
        sourceFaction:'Wolf 258 Dynasty',
        destinationSystem:'NGC 2546 Sector UZ-G d10-16',
      },
      factionEffects:[
        {Faction:'Wolf 258 Dynasty',Reputation:'++',Influence:[{SystemAddress:'111111111111',Influence:'+++++'}]},
        {Faction:'The Consortium',Reputation:'+',Influence:[{SystemAddress:'560820275507',Influence:'++++'}]},
      ],
    },
    {
      event:'RedeemVoucher',timestamp:'2026-10-06T17:56:00Z',
      system:'NGC 2546 Sector UZ-G d10-16',systemAddress:'560820275507',
      station:'Eon Blue Apocalypse',stationType:'Orbis',stationFaction:'Regiment of Imperial Mongrels',
      voucherType:'bounty',amount:12000000,
      factions:[{Faction:'Regiment of Imperial Mongrels',Amount:12000000}],
    },
    {
      event:'ColonisationContribution',timestamp:'2026-10-06T17:57:00Z',
      system:'NGC 2546 Sector UZ-G d10-16',systemAddress:'560820275507',
      station:'Construction Site',marketId:'1234567890',
      contributions:[{Name:'$Steel_Name;',Name_Localised:'Steel',Amount:384}],
    },
    {
      event:'ColonisationConstructionDepot',timestamp:'2026-10-06T17:57:05Z',
      system:'NGC 2546 Sector UZ-G d10-16',systemAddress:'560820275507',
      station:'Construction Site',marketId:'1234567890',constructionProgress:0.72,
      resourcesRequired:[{Name:'$Steel_Name;',Name_Localised:'Steel',RequiredAmount:2000,ProvidedAmount:1400,Payment:1000}],
    },
  ],
},{scope:'trusted',allowedSystems:[]},{now:activityNow});
assert.equal(realtime.events.length,4);
const realtimeMission=realtime.events.find(row=>row.type==='mission_inf');
assert.equal(realtimeMission.provisional,true);
assert.deepEqual(realtimeMission.effects.map(row=>[row.faction,row.system,row.infUnits]),[
  ['Wolf 258 Dynasty','NGC 2546 Sector OQ-H b38-0',5],
  ['The Consortium','NGC 2546 Sector UZ-G d10-16',4],
]);
assert.equal(realtime.events.find(row=>row.type==='bounties_redeemed').amount,12000000);
assert.equal(realtime.events.find(row=>row.type==='colonization_contribution').totalTons,384);
assert.equal(realtime.events.find(row=>row.type==='colonization_depot').resources[0].providedAmount,1400);
const carrierVoucher=normalizeScoutActivityBatch({
  kind:'activity_batch',
  events:[{event:'RedeemVoucher',timestamp:'2026-10-06T17:58:00Z',system:'Diaba',systemAddress:'42',station:'Carrier',stationType:'FleetCarrier',voucherType:'bounty',amount:5000000}],
},{scope:'trusted',allowedSystems:[]},{now:activityNow});
assert.equal(carrierVoucher.events.length,0);
assert.equal(carrierVoucher.excluded.length,1,'Fleet Carrier voucher redemption must remain excluded like Frontier sync');

// Realtime Scout and later Frontier reconciliation share the same event identity.
const eventStore=new Map();
let eventPutCount=0;
const mergeEnv={DAILY_ORDERS:{
  async get(key,{type}={}){const raw=eventStore.get(key);return raw===undefined?null:(type==='json'?JSON.parse(raw):raw);},
  async put(key,value){eventPutCount+=1;eventStore.set(key,String(value));},
}};
const provisionalBounty=realtime.events.find(row=>row.type==='bounties_redeemed');
const firstMerge=await mergeEventsWithResult(mergeEnv,'wolf-user',[provisionalBounty],[],{lastScoutActivityAt:provisionalBounty.timestamp});
assert.equal(firstMerge.eventChanged,true);
assert.equal(firstMerge.added,1);
const putsAfterFirst=eventPutCount;
const duplicateMerge=await mergeEventsWithResult(mergeEnv,'wolf-user',[provisionalBounty],[],{lastScoutActivityAt:provisionalBounty.timestamp});
assert.equal(duplicateMerge.changed,false,'Identical Scout activity must not rewrite KV or touch the HUD signal');
assert.equal(eventPutCount,putsAfterFirst,'Duplicate Scout activity must produce zero additional KV writes');
const frontierConfirmed={...provisionalBounty};
delete frontierConfirmed.provisional;
delete frontierConfirmed.ingestSource;
const reconciliation=await mergeEventsWithResult(mergeEnv,'wolf-user',[frontierConfirmed]);
assert.equal(reconciliation.eventChanged,true);
assert.equal(reconciliation.updated,1,'Frontier confirmation should replace the provisional record, not add a duplicate');
assert.equal(reconciliation.events.length,1);
assert.equal(reconciliation.events[0].provisional,undefined);

const progressStore=new Map();
let progressCacheWrites=0,progressListCalls=0;
const progressEnv={DAILY_ORDERS:{
  async get(key,{type}={}){
    const raw=progressStore.get(key);
    if(raw===undefined)return null;
    return type==='json'?JSON.parse(raw):raw;
  },
  async put(key,value){
    if(String(key).startsWith('order-progress-cache-v1:'))progressCacheWrites+=1;
    progressStore.set(String(key),String(value));
  },
  async list({prefix=''}){progressListCalls+=1;return{keys:[...progressStore.keys()].filter(key=>key.startsWith(prefix)).map(name=>({name})),list_complete:true};},
  async delete(key){progressStore.delete(String(key));},
}};
const progressCurrent={cycleId:'test-cycle',updatedAt:'2026-10-07T12:00:00Z',orders:[]};
const firstProgress=await readOrderProgressSnapshot(progressEnv,progressCurrent,{now:new Date('2026-10-07T12:01:00Z')});
assert.equal(firstProgress.cacheStatus,'miss');
assert.equal(progressCacheWrites,1);
const listCallsAfterFirst=progressListCalls;
const secondProgress=await readOrderProgressSnapshot(progressEnv,progressCurrent,{now:new Date('2026-10-07T12:02:00Z')});
assert.equal(secondProgress.cacheStatus,'hit','Unchanged Mission Control progress should use one derived snapshot instead of rereading every source record');
assert.equal(progressCacheWrites,1);
assert.equal(progressListCalls,listCallsAfterFirst,'Cache hit must not relist report/account records');
progressStore.set('hud-change-signal-v1:mission-progress',JSON.stringify({version:1,channel:'mission-progress',token:'changed|1',updatedAt:'2026-10-07T12:02:30Z'}));
const signaledProgress=await readOrderProgressSnapshot(progressEnv,progressCurrent,{now:new Date('2026-10-07T12:03:00Z')});
assert.equal(signaledProgress.cacheStatus,'miss','Mission-progress signal changes must invalidate the derived snapshot immediately');
assert.equal(progressCacheWrites,2);
const revisedProgress=await readOrderProgressSnapshot(progressEnv,{...progressCurrent,updatedAt:'2026-10-07T12:04:00Z'},{now:new Date('2026-10-07T12:04:10Z')});
assert.equal(revisedProgress.cacheStatus,'miss','Order/cycle fingerprint changes must invalidate the derived snapshot even without another signal');
assert.equal(progressCacheWrites,3);

const rewardRuntime=readFileSync('lib/reward-engine-runtime.js','utf8');
assert.match(rewardRuntime,/filter\(event=>event\?\.provisional!==true\)/,'Provisional realtime activity must never issue payouts before Frontier confirmation');

assert.deepEqual(ingestHelpers.normalizeCoordinates([-12.5,4,99.25]),{x:-12.5,y:4,z:99.25});
assert.deepEqual(ingestHelpers.normalizeCoordinates({x:1,y:2,z:3}),{x:1,y:2,z:3});
assert.equal(ingestHelpers.normalizeCoordinates(['bad',2,3]),null);
for(const input of [[null,2,3],[false,2,3],['',2,3],[1000001,2,3]]){
  assert.equal(ingestHelpers.normalizeSnapshot({...boardInput,starPos:input}).starPos,null);
}
assert.deepEqual(ingestHelpers.normalizeSnapshot({...boardInput,starPos:[0,-2,3]}).starPos,{x:0,y:-2,z:3});


const rateStore=new Map();
const rateEnv={DAILY_ORDERS:{
  async get(key){return rateStore.has(key)?JSON.parse(rateStore.get(key)):null;},
  async put(key,value){rateStore.set(key,value);},
}};
let lastRate;
for(let i=0;i<121;i++)lastRate=await ingestHelpers.consumeRateLimit(rateEnv,'test-token');
assert.equal(lastRate.allowed,false,'121st Scout request in one hour should be rate-limited');

const rawStationVisit={
  kind:'facility_visit',
  event:'DockingRequested',
  timestamp:'2026-10-03T01:15:00Z',
  system:'NGC 2546 Sector UZ-G d10-16',
  systemAddress:'668059324240760',
  stationName:'Rivers Hub',
  stationType:'Outpost',
  marketId:'4391607555',
  currentBody:{name:'NGC 2546 Sector UZ-G d10-16 9 a',bodyId:61,bodyType:'Planet'},
  journalBody:{name:'',bodyId:null,bodyType:''},
  dashboard:{
    timestamp:'2026-10-03T01:14:59Z',
    bodyName:'NGC 2546 Sector UZ-G d10-16 9 a',
    destination:{name:'Rivers Hub',bodyId:61,systemAddress:'668059324240760'},
    lastDestination:{name:'Rivers Hub',bodyId:61,systemAddress:'668059324240760',observedAt:'2026-10-03T01:14:59Z'},
  },
  context:{
    ApproachBody:{timestamp:'2026-10-03T01:14:20Z',system:'NGC 2546 Sector UZ-G d10-16',systemAddress:'668059324240760',bodyName:'NGC 2546 Sector UZ-G d10-16 9 a',bodyId:61,bodyType:'Planet'},
    SupercruiseExit:{timestamp:'2026-10-03T01:14:58Z',system:'NGC 2546 Sector UZ-G d10-16',systemAddress:'668059324240760',bodyName:'Rivers Hub',bodyId:90,bodyType:'Station'},
  },
};
const normalizedVisit=normalizeScoutFacilityVisit(rawStationVisit);
assert.equal(normalizedVisit.marketId,'4391607555');
assert.equal(normalizedVisit.destination.bodyId,61);
assert.equal(normalizedVisit.currentBody.bodyId,61);
assert.deepEqual(deriveStationHostCandidate(normalizedVisit),{
  bodyJournalId:61,
  bodyName:'NGC 2546 Sector UZ-G d10-16 9 a',
  evidence:['destination_body','edmc_current_body','dashboard_body_name'],
},'Three agreeing independent signals may resolve a station host');

assert.equal(deriveStationHostCandidate(normalizeScoutFacilityVisit({
  ...rawStationVisit,
  currentBody:{name:'NGC 2546 Sector UZ-G d10-16 9 b',bodyId:62,bodyType:'Planet'},
  dashboard:{...rawStationVisit.dashboard,bodyName:'NGC 2546 Sector UZ-G d10-16 9 b'},
})),null,'A closer/wrong nearby moon must not be promoted when it disagrees with Destination.Body');
assert.equal(diagnoseStationHostCandidate(normalizeScoutFacilityVisit({
  ...rawStationVisit,
  currentBody:{name:'Rivers Hub',bodyId:90,bodyType:'Station'},
  dashboard:{...rawStationVisit.dashboard,bodyName:'Rivers Hub'},
})).reason,'current_body_is_station');

assert.equal(deriveStationHostCandidate(normalizeScoutFacilityVisit({
  ...rawStationVisit,
  dashboard:{...rawStationVisit.dashboard,bodyName:'NGC 2546 Sector UZ-G d10-16 9 b'},
})),null,'Dashboard/body disagreement must block stale EDMC body state');

assert.equal(deriveStationHostCandidate(normalizeScoutFacilityVisit({
  ...rawStationVisit,
  dashboard:{...rawStationVisit.dashboard,destination:{name:'Another Station',bodyId:61,systemAddress:'668059324240760'}},
})),null,'Changing targets before docking must block automatic host resolution');

assert.equal(deriveStationHostCandidate(normalizeScoutFacilityVisit({
  ...rawStationVisit,
  dashboard:{...rawStationVisit.dashboard,destination:{name:'Rivers Hub',bodyId:null,systemAddress:'668059324240760'}},
})),null,'Missing Destination.Body must remain unresolved');

assert.equal(deriveStationHostCandidate(normalizeScoutFacilityVisit({
  ...rawStationVisit,
  currentBody:{name:'Rivers Hub',bodyId:90,bodyType:'Station'},
  dashboard:{...rawStationVisit.dashboard,bodyName:'Rivers Hub',destination:{name:'Rivers Hub',bodyId:90,systemAddress:'668059324240760'}},
})),null,'A station reported as the current Body must never become its own host');

assert.equal(deriveStationHostCandidate(normalizeScoutFacilityVisit({
  ...rawStationVisit,
  dashboard:{...rawStationVisit.dashboard,destination:{name:'Rivers Hub',bodyId:61,systemAddress:'999'}},
})),null,'Destination system mismatch must block host resolution');

assert.ok(deriveStationHostCandidate(normalizeScoutFacilityVisit({
  ...rawStationVisit,
  currentBody:{name:'NGC 2546 Sector UZ-G d10-16 A',bodyId:0,bodyType:'Star'},
  dashboard:{...rawStationVisit.dashboard,bodyName:'NGC 2546 Sector UZ-G d10-16 A',destination:{name:'Rivers Hub',bodyId:0,systemAddress:'668059324240760'}},
})),'A fixed station orbiting a star remains resolvable');

assert.equal(deriveStationHostCandidate(normalizeScoutFacilityVisit({
  ...rawStationVisit,
  stationType:'MegaShip',
})),null,'Mobile megaships must never receive an automatic permanent host');

const asteroidVisit=normalizeScoutFacilityVisit({
  ...rawStationVisit,
  stationName:'New Asteroid Exchange',
  stationType:'AsteroidBase',
  marketId:'4999999001',
  currentBody:{name:'New Asteroid Exchange',bodyId:190,bodyType:'Station'},
  dashboard:{
    ...rawStationVisit.dashboard,
    bodyName:'New Asteroid Exchange',
    destination:{name:'New Asteroid Exchange',bodyId:190,systemAddress:'668059324240760'},
  },
  context:{
    ApproachBody:{timestamp:'2026-10-03T01:10:00Z',system:'NGC 2546 Sector UZ-G d10-16',systemAddress:'668059324240760',bodyName:'NGC 2546 Sector UZ-G d10-16 9 a',bodyId:61,bodyType:'Planet'},
    SupercruiseExit:{timestamp:'2026-10-03T01:14:40Z',system:'NGC 2546 Sector UZ-G d10-16',systemAddress:'668059324240760',bodyName:'New Asteroid Exchange',bodyId:190,bodyType:'Station'},
  },
});
assert.deepEqual(deriveStationHostCandidate(asteroidVisit),{
  bodyJournalId:61,
  bodyName:'NGC 2546 Sector UZ-G d10-16 9 a',
  evidence:['recent_approach_body','supercruise_exit_station'],
},'AsteroidBase may recover a host from a recent unbroken approach-to-station chain');
assert.equal(diagnoseStationHostCandidate(asteroidVisit).reason,'verified_approach_chain');
assert.equal(deriveStationHostCandidate(normalizeScoutFacilityVisit({
  ...asteroidVisit,
  context:{
    ...asteroidVisit.context,
    LeaveBody:{timestamp:'2026-10-03T01:12:00Z',system:'NGC 2546 Sector UZ-G d10-16',systemAddress:'668059324240760',bodyName:'NGC 2546 Sector UZ-G d10-16 9 a',bodyId:61,bodyType:'Planet'},
  },
})),null,'Leaving the approached body invalidates AsteroidBase host recovery');

const rawCarrierVisit={
  ...rawStationVisit,
  stationName:'TBG-B0G',
  stationType:'FleetCarrier',
  marketId:'3701258240',
  dashboard:{
    ...rawStationVisit.dashboard,
    destination:{name:'TBG-B0G',bodyId:61,systemAddress:'668059324240760'},
    lastDestination:{name:'TBG-B0G',bodyId:61,systemAddress:'668059324240760',observedAt:'2026-10-03T01:14:59Z'},
  },
};
assert.deepEqual(deriveMobileStationPlacement(normalizeScoutFacilityVisit(rawCarrierVisit)),{
  bodyJournalId:61,
  bodyName:'NGC 2546 Sector UZ-G d10-16 9 a',
  evidence:['destination_body','edmc_current_body','dashboard_body_name'],
},'A fleet carrier may receive a dated observed placement without creating a permanent host');

const carrierWithClearedDestination=normalizeScoutFacilityVisit({
  ...rawCarrierVisit,
  timestamp:'2026-10-03T01:15:20Z',
  dashboard:{
    ...rawCarrierVisit.dashboard,
    timestamp:'2026-10-03T01:15:20Z',
    destination:{name:'',bodyId:null,systemAddress:'668059324240760'},
    lastDestination:{name:'TBG-B0G',bodyId:61,systemAddress:'668059324240760',observedAt:'2026-10-03T01:14:59Z'},
  },
});
assert.deepEqual(deriveMobileStationPlacement(carrierWithClearedDestination)?.evidence,[
  'recent_destination_body','edmc_current_body','dashboard_body_name',
],'A recently cleared carrier target may use the timestamped last destination as transient evidence');

const visitStore=new Map();
const visitEnv={DAILY_ORDERS:{
  async get(key){return visitStore.has(key)?JSON.parse(visitStore.get(key)):null;},
  async put(key,value){visitStore.set(key,value);},
}};
const visitWrite=await recordScoutFacilityVisit(visitEnv,rawStationVisit);
assert.equal(visitWrite.stored,true);
const duplicateVisitWrite=await recordScoutFacilityVisit(visitEnv,rawStationVisit);
assert.equal(duplicateVisitWrite.stored,false);
const savedVisits=await readScoutFacilityVisits(visitEnv,'668059324240760');
assert.equal(savedVisits.visits.length,1);
assert.equal(savedVisits.visits[0].context.SupercruiseExit.bodyType,'Station');
assert.doesNotMatch(JSON.stringify(savedVisits),/commander|cargo|credits|materials|missions/i,'Raw host evidence must remain sanitized');

const aggregatedVisits=latestStationVisits([
  {...normalizedVisit,event:'Docked',observedAt:'2026-10-07T05:20:10Z',distanceToArrivalLs:null},
  {...normalizedVisit,event:'DockingRequested',observedAt:'2026-10-07T05:20:00Z',distanceToArrivalLs:123.25},
]);
assert.equal(aggregatedVisits.length,1);
assert.equal(aggregatedVisits[0].observedAt,'2026-10-07T05:20:10Z','Newest visit remains the public summary event');
assert.equal(aggregatedVisits[0].distanceToArrivalLs,123.25,'Newest finite station distance survives a thinner companion visit');
assert.equal(aggregatedVisits[0].distanceObservedAt,'2026-10-07T05:20:00Z');
const unknownDistanceVisit=latestStationVisits([
  {...normalizedVisit,event:'Docked',observedAt:'2026-10-07T05:21:00Z',distanceToArrivalLs:null},
]);
assert.equal(unknownDistanceVisit[0].distanceToArrivalLs,null,'Unknown station distance must remain null, never numeric zero');


const orrerySystem=JSON.parse(readFileSync('data/orrery/ngc-2546-uz-g-d10-16.json','utf8'));
const targetFacility=orrerySystem.locations.find(item=>String(item.marketId)==='4374918915');
assert.ok(targetFacility,'Expected 10-16 settlement fixture must exist');
assert.equal(targetFacility.latitude,null);
const targetBody=orrerySystem.bodies.find(item=>item.id===targetFacility.bodyId);
assert.ok(targetBody&&Number.isInteger(targetBody.bodyId));
const observedAt=new Date(Date.now()-60000).toISOString();
const rawFacilityObservation={
  event:'ApproachSettlement',
  system:orrerySystem.name,
  systemAddress:String(orrerySystem.id64),
  facilityName:targetFacility.name,
  marketId:String(targetFacility.marketId),
  bodyId:targetBody.bodyId,
  bodyName:targetBody.name,
  latitude:21.123456,
  longitude:-44.654321,
  timestamp:observedAt,
};
const normalizedFacility=normalizeScoutFacilityObservation(rawFacilityObservation);
assert.equal(normalizedFacility.systemId64,String(orrerySystem.id64),'64-bit system address stays exact decimal text');
assert.equal(normalizedFacility.marketId,String(targetFacility.marketId));
assert.equal(normalizedFacility.bodyJournalId,targetBody.bodyId);
assert.equal(normalizedFacility.source,'Mongrel Scout / EDMC');

const facilityStore=new Map();
const facilityEnv={DAILY_ORDERS:{
  async get(key){return facilityStore.has(key)?JSON.parse(facilityStore.get(key)):null;},
  async put(key,value){facilityStore.set(key,value);},
}};
const firstFacilityWrite=await recordScoutFacilityObservation(facilityEnv,rawFacilityObservation);
assert.equal(firstFacilityWrite.stored,true);
const olderFacilityWrite=await recordScoutFacilityObservation(facilityEnv,{...rawFacilityObservation,timestamp:new Date(Date.parse(observedAt)-60000).toISOString(),latitude:1});
assert.equal(olderFacilityWrite.stored,false,'Older facility coordinates cannot replace a newer Scout observation');
const facilityEnvelope=await readScoutFacilityObservationPayload(facilityEnv,String(orrerySystem.id64));
assert.equal(facilityEnvelope.observations.length,1);
assert.equal(facilityEnvelope.observations[0].latitude,21.123456);
assert.doesNotMatch(JSON.stringify(facilityEnvelope),/scoutToken|ownerId|commander/i,'Public facility feed must not expose Scout identity');

const facilityOverlay=applyFacilityObservationPayload(orrerySystem,facilityEnvelope);
assert.equal(facilityOverlay.applied,1);
const upgraded=facilityOverlay.system.locations.find(item=>item.id===targetFacility.id);
assert.equal(upgraded.bodyId,targetFacility.bodyId);
assert.equal(upgraded.latitude,21.123456);
assert.equal(upgraded.longitude,-44.654321);
assert.equal(upgraded.coordinatesKnown,true);
assert.equal(upgraded.positionObservation.event,'ApproachSettlement');
assert.equal(upgraded.source.reference,targetFacility.source.reference,'Scout placement must preserve imported facility provenance');

const unplacedStation=orrerySystem.locations.find(item=>item.name==='Rivers Hub');
assert.ok(unplacedStation&&unplacedStation.bodyId===null,'Rivers Hub fixture should start unplaced');
const hostOnlyRaw={
  event:'StationHost',
  kind:'facility_host',
  system:orrerySystem.name,
  systemAddress:String(orrerySystem.id64),
  facilityName:unplacedStation.name,
  marketId:String(unplacedStation.marketId),
  bodyName:targetBody.name,
  timestamp:observedAt,
};
const normalizedHostOnly=normalizeScoutFacilityObservation(hostOnlyRaw);
assert.equal(normalizedHostOnly.hostOnly,true);
assert.equal(normalizedHostOnly.bodyJournalId,null);
assert.equal(normalizedHostOnly.bodyName,targetBody.name);
const hostOnlyEnvelope={
  schemaVersion:1,
  systemId64:String(orrerySystem.id64),
  observations:[{
    event:'StationHost',
    hostOnly:true,
    marketId:String(unplacedStation.marketId),
    facilityName:unplacedStation.name,
    bodyJournalId:null,
    bodyName:targetBody.name,
    latitude:null,
    longitude:null,
    observedAt,
    source:'Mongrel Scout / EDMC',
  }],
};
const hostOverlay=applyFacilityObservationPayload(orrerySystem,hostOnlyEnvelope);
assert.equal(hostOverlay.applied,1,'Host-only Scout observation should place an unassociated orbital station');
const hostUpgraded=hostOverlay.system.locations.find(item=>item.id===unplacedStation.id);
assert.equal(hostUpgraded.bodyId,targetBody.id);
assert.equal(hostUpgraded.latitude,null);
assert.equal(hostUpgraded.longitude,null);
assert.equal(hostUpgraded.coordinatesKnown,false);
assert.equal(hostUpgraded.positionKnown,true);
assert.equal(hostUpgraded.positionObservation.event,'StationHost');

const newAsteroidMarket='4999999001';
const asteroidEnvelope={
  schemaVersion:1,
  systemId64:String(orrerySystem.id64),
  observations:[{
    event:'StationHost',
    hostOnly:true,
    marketId:newAsteroidMarket,
    facilityName:'New Asteroid Exchange',
    bodyJournalId:targetBody.bodyId,
    bodyName:targetBody.name,
    latitude:null,
    longitude:null,
    observedAt,
    source:'Mongrel Scout / EDMC',
  }],
  stationVisits:[{
    marketId:newAsteroidMarket,
    stationName:'New Asteroid Exchange',
    stationType:'AsteroidBase',
    observedAt,
  }],
  hostOverrides:[],
};
const discoveredAsteroid=applyFacilityObservationPayload(orrerySystem,asteroidEnvelope);
assert.equal(discoveredAsteroid.discoveredApplied,1,'A Scout visit may materialize a facility missing from the imported station snapshot');
const asteroidBase=discoveredAsteroid.system.locations.find(item=>String(item.marketId)===newAsteroidMarket);
assert.ok(asteroidBase,'Scout-discovered asteroid base must be added to the Orrery model');
assert.equal(asteroidBase.kind,'station');
assert.equal(asteroidBase.type,'AsteroidBase');
assert.equal(asteroidBase.bodyId,targetBody.id);
assert.equal(asteroidBase.discoveredByScout,true);
assert.equal(asteroidBase.positionObservation.event,'StationHost');
assert.equal(asteroidBase.latitude,null,'Orbital asteroid base must not fabricate surface coordinates');

const recoveredAsteroidMarket='4999999002';
const recoveredAsteroid=applyFacilityObservationPayload(orrerySystem,{
  schemaVersion:1,
  systemId64:String(orrerySystem.id64),
  observations:[],
  stationVisits:[{
    marketId:recoveredAsteroidMarket,
    stationName:'Recovered Asteroid Exchange',
    stationType:'AsteroidBase',
    observedAt,
    distanceToArrivalLs:targetBody.distanceToArrivalLs,
    hostPlacement:{
      bodyJournalId:targetBody.bodyId,
      bodyName:targetBody.name,
      observedAt,
      evidence:['recent_approach_body','supercruise_exit_station'],
    },
  }],
  hostOverrides:[],
});
const recoveredBase=recoveredAsteroid.system.locations.find(item=>String(item.marketId)===recoveredAsteroidMarket);
assert.ok(recoveredBase,'A stored Scout visit can materialize a missing AsteroidBase without a new visit');
assert.equal(recoveredBase.bodyId,targetBody.id);
assert.equal(recoveredBase.positionObservation.event,'StationHost');
assert.deepEqual(recoveredBase.positionObservation.evidence,['recent_approach_body','supercruise_exit_station']);
assert.equal(recoveredBase.distanceToArrivalLs,targetBody.distanceToArrivalLs);

const asteroidDistanceEstimate=estimateHostBody(orrerySystem,{
  type:'AsteroidBase',
  distanceToArrivalLs:123.25,
});
assert.equal(asteroidDistanceEstimate?.body?.id,'body-3','AsteroidBase distance estimate should prefer the nearby ring-bearing parent over its non-ringed moons');
assert.ok(asteroidDistanceEstimate?.confidenceScore>=0.78);
const roundedAsteroidEstimate=estimateHostBody(orrerySystem,{
  type:'AsteroidBase',
  distanceToArrivalLs:124,
});
assert.equal(roundedAsteroidEstimate?.body?.id,'body-3','Whole-light-second AsteroidBase distance rounding must still resolve the isolated ring-bearing parent');
assert.ok(roundedAsteroidEstimate?.confidenceScore>=0.78);
assert.equal(estimateHostBody(orrerySystem,{type:'AsteroidBase',distanceToArrivalLs:130}),null,'AsteroidBase estimate must still reject a station too far from the nearest ring-bearing body');
assert.equal(estimateHostBody(orrerySystem,{type:'AsteroidBase',distanceToArrivalLs:null}),null,'Null arrival distance must never estimate a star host');
const misreportedOrbital=estimateHostBody(orrerySystem,{
  type:'SurfaceStation',
  distanceToArrivalLs:123,
  sourceUpdatedAt:'2026-10-07T05:57:30Z',
  surfaceEvidence:{hasLatLong:false,latitude:null,longitude:null,planetRadius:null,observedAt:'2026-10-07T05:57:20Z'},
});
assert.equal(misreportedOrbital?.body?.id,'body-3','Fresh no-surface evidence allows a journal-misreported SurfaceStation to use ring-body estimation');
assert.equal(estimateHostBody(orrerySystem,{
  type:'SurfaceStation',
  distanceToArrivalLs:123,
  sourceUpdatedAt:'2026-10-07T05:57:30Z',
  surfaceEvidence:{hasLatLong:true,latitude:1,longitude:2,planetRadius:6000000,observedAt:'2026-10-07T05:57:20Z'},
}),null,'A genuine surface position must block orbital ring-body inference');
assert.equal(estimateHostBody(orrerySystem,{
  type:'SurfaceStation',
  distanceToArrivalLs:123,
  sourceUpdatedAt:'2026-10-07T05:59:30Z',
  surfaceEvidence:{hasLatLong:false,latitude:null,longitude:null,planetRadius:null,observedAt:'2026-10-07T05:57:20Z'},
}),null,'Stale no-surface evidence must not reclassify a SurfaceStation');

const staticCarrier=orrerySystem.locations.find(item=>item.kind==='carrier'&&item.bodyId);
assert.ok(staticCarrier,'Expected a carrier with a dated static body association');
const carrierTargetBody=orrerySystem.bodies.find(item=>item.kind!=='barycentre'&&item.id!==staticCarrier.bodyId&&Number.isInteger(item.bodyId));
const mobileOverlay=applyMobilePlacements(orrerySystem,[{
  marketId:String(staticCarrier.marketId),
  stationName:staticCarrier.name,
  stationType:'FleetCarrier',
  observedAt,
  mobilePlacement:{
    bodyJournalId:carrierTargetBody.bodyId,
    bodyName:carrierTargetBody.name,
    observedAt,
    evidence:['destination_body','edmc_current_body','dashboard_body_name'],
  },
}]);
assert.equal(mobileOverlay.applied,1);
const movedCarrier=mobileOverlay.system.locations.find(item=>item.id===staticCarrier.id);
assert.equal(movedCarrier.bodyId,carrierTargetBody.id,'Latest verified Scout visit must override a dated carrier snapshot for display');
assert.equal(movedCarrier.positionObservation.event,'MobileStationVisit');
assert.equal(movedCarrier.positionObservation.temporary,true);
assert.equal(movedCarrier.latitude,null);
assert.equal(movedCarrier.longitude,null);

const ambiguousMobile=applyMobilePlacements(orrerySystem,[{
  marketId:String(staticCarrier.marketId),
  stationName:staticCarrier.name,
  stationType:'FleetCarrier',
  observedAt:'2026-10-07T07:20:00Z',
  distanceToArrivalLs:123,
}]);
const unresolvedCarrier=ambiguousMobile.system.locations.find(item=>item.id===staticCarrier.id);
assert.equal(unresolvedCarrier.bodyId,null,'A fresh unresolved carrier visit must clear a stale imported host instead of leaving it on the old body');
assert.equal(unresolvedCarrier.distanceToArrivalLs,123);
assert.equal(unresolvedCarrier.positionKnown,false);
assert.equal(unresolvedCarrier.positionObservation.status,'unresolved');
assert.equal(unresolvedCarrier.positionObservation.event,'MobileStationVisit');

const isolatedCarrierTarget=orrerySystem.bodies.find(body=>{
  if(body.kind==='barycentre'||!Number.isInteger(body.bodyId)||!Number.isFinite(body.distanceToArrivalLs))return false;
  const estimate=estimateHostBody(orrerySystem,{type:'FleetCarrier',distanceToArrivalLs:body.distanceToArrivalLs});
  return estimate?.body?.id===body.id;
});
assert.ok(isolatedCarrierTarget,'Expected at least one body with an unambiguous arrival-distance carrier estimate');
const estimatedMobile=applyMobilePlacements(orrerySystem,[{
  marketId:String(staticCarrier.marketId),
  stationName:staticCarrier.name,
  stationType:'FleetCarrier',
  observedAt:'2026-10-07T07:21:00Z',
  distanceToArrivalLs:isolatedCarrierTarget.distanceToArrivalLs,
}]);
const estimatedCarrier=estimatedMobile.system.locations.find(item=>item.id===staticCarrier.id);
assert.equal(estimatedCarrier.bodyId,isolatedCarrierTarget.id,'A fresh carrier visit may use a high-confidence geometric host estimate');
assert.equal(estimatedCarrier.positionObservation.status,'estimated');
assert.equal(estimatedCarrier.positionObservation.temporary,true);
assert.equal(estimatedCarrier.positionObservation.event,'MobileStationVisit');

const temporaryCarrierOverride=normalizeFacilityHostOverride({
  systemId64:String(orrerySystem.id64),
  marketId:String(staticCarrier.marketId),
  facilityName:staticCarrier.name,
  bodyJournalId:carrierTargetBody.bodyId,
  bodyName:carrierTargetBody.name,
  placementMode:'temporary_mobile',
},{updatedAt:'2026-10-07T07:22:00Z',updatedBy:'Officer'});
assert.equal(temporaryCarrierOverride.placementMode,'temporary_mobile');
assert.equal(temporaryCarrierOverride.temporary,true);

const manuallyPlacedCarrier=applyCarrierPlacementOverrides(ambiguousMobile.system,[temporaryCarrierOverride]);
assert.equal(manuallyPlacedCarrier.applied,1);
const manualCarrier=manuallyPlacedCarrier.system.locations.find(item=>item.id===staticCarrier.id);
assert.equal(manualCarrier.bodyId,carrierTargetBody.id,'Officer current-placement override should restore a temporary carrier marker');
assert.equal(manualCarrier.positionObservation.event,'MobileStationOverride');
assert.equal(manualCarrier.positionObservation.status,'confirmed');
assert.equal(manualCarrier.positionObservation.temporary,true);

const newerScoutPlacement=applyCarrierPlacementOverrides(mobileOverlay.system,[{
  ...temporaryCarrierOverride,
  updatedAt:'2026-10-07T00:00:00Z',
}]);
const newerScoutCarrier=newerScoutPlacement.system.locations.find(item=>item.id===staticCarrier.id);
assert.equal(newerScoutCarrier.positionObservation.event,'MobileStationVisit','Newer good Scout placement must beat an older manual carrier placement');
assert.equal(newerScoutPlacement.applied,0);

const riversStation=orrerySystem.locations.find(item=>item.name==='Rivers Hub');
assert.ok(riversStation&&riversStation.bodyId===null);
const riversEstimate=estimateHostBody(orrerySystem,riversStation);
assert.equal(riversEstimate?.body?.bodyId,92,'Rivers Hub should strongly estimate body 12 h');
assert.ok(riversEstimate.confidenceScore>=0.78);
const estimatedRivers=applyHostEstimates(orrerySystem,[{
  marketId:String(riversStation.marketId),
  stationName:riversStation.name,
  observedAt:'2026-10-03T02:31:24Z',
}]);
assert.equal(estimatedRivers.applied,1);
const riversPlaced=estimatedRivers.system.locations.find(item=>item.id===riversStation.id);
assert.equal(riversPlaced.bodyId,'body-92');
assert.equal(riversPlaced.positionObservation.status,'estimated');
assert.equal(riversPlaced.positionObservation.event,'StationHostEstimate');

const ambiguousStation=orrerySystem.locations.find(item=>item.name==='Arkwright Vista');
assert.ok(ambiguousStation&&ambiguousStation.bodyId===null);
assert.equal(estimateHostBody(orrerySystem,ambiguousStation),null,'Tied nearby moons must remain unresolved');

const overrideRaw={
  systemId64:String(orrerySystem.id64),
  marketId:String(riversStation.marketId),
  facilityName:riversStation.name,
  bodyJournalId:87,
  bodyName:orrerySystem.bodies.find(item=>item.bodyId===87).name,
};
const normalizedOverride=normalizeFacilityHostOverride(overrideRaw,{updatedAt:'2026-10-03T03:00:00Z',updatedBy:'Officer'});
assert.equal(normalizedOverride.bodyJournalId,87);
const corrected=applyHostOverrides(estimatedRivers.system,[{
  marketId:String(riversStation.marketId),
  facilityName:riversStation.name,
  bodyJournalId:87,
  bodyName:normalizedOverride.bodyName,
  updatedAt:'2026-10-03T03:00:00Z',
}]);
assert.equal(corrected.applied,1);
const correctedRivers=corrected.system.locations.find(item=>item.id===riversStation.id);
assert.equal(correctedRivers.bodyId,'body-87');
assert.equal(correctedRivers.positionObservation.status,'verified');
assert.equal(correctedRivers.positionObservation.event,'StationHostOverride');

const overrideStore=new Map();
const overrideEnv={DAILY_ORDERS:{
  async get(key){return overrideStore.has(key)?JSON.parse(overrideStore.get(key)):null;},
  async put(key,value){overrideStore.set(key,value);},
}};
const overrideWrite=await recordFacilityHostOverride(overrideEnv,overrideRaw,{updatedAt:'2026-10-03T03:00:00Z',updatedBy:'Officer'});
assert.equal(overrideWrite.stored,true);
const overridePayload=await readFacilityHostOverridePayload(overrideEnv,String(orrerySystem.id64));
assert.equal(overridePayload.overrides.length,1);
assert.equal(overridePayload.overrides[0].verified,true);


const wrongBody=orrerySystem.bodies.find(item=>item.kind!=='barycentre'&&item.id!==targetFacility.bodyId);
const conflictEnvelope={...facilityEnvelope,observations:[{...facilityEnvelope.observations[0],bodyJournalId:wrongBody.bodyId,bodyName:wrongBody.name}]};
const conflicted=applyFacilityObservationPayload(orrerySystem,conflictEnvelope);
assert.equal(conflicted.applied,0,'A Scout body mismatch must not move an imported facility');
assert.equal(conflicted.system.locations.find(item=>item.id===targetFacility.id).latitude,null);
assert.throws(()=>applyFacilityObservationPayload(orrerySystem,{...facilityEnvelope,systemId64:'999'}),/system\/schema mismatch/);

const hostOverrideLib=readFileSync('lib/orrery-facility-host-overrides.js','utf8');
for(const pattern of [/temporary_mobile/,/Mongrel Officer current placement/,/placementMode/])assert.match(hostOverrideLib,pattern);
const hostOverrideApiSource=readFileSync('functions/api/orrery/host-override.js','utf8');
for(const pattern of [/temporary_mobile/,/placementMode/])assert.match(hostOverrideApiSource,pattern);
const publicFacilityApi=readFileSync('functions/api/orrery/facility-observations.js','utf8');
assert.match(publicFacilityApi,/production\+preview-overrides/);
for(const pattern of [/systemId64/,/readScoutFacilityObservationPayload/,/readScoutFacilityVisits/,/deriveStationHostCandidate/,/deriveMobileStationPlacement/,/readFacilityHostOverridePayload/,/stationVisits/,/hostPlacement/,/mobilePlacement/,/distanceToArrivalLs/,/hostOverrides/,/PRODUCTION_HOST/,/isPagesPreview/,/X-Orrery-Observation-Source/,/placementIsCurrent/,/10\*60\*1000/,/headers\(5\)/,/public, max-age=\$\{maxAge\}/])assert.match(publicFacilityApi,pattern);
const hostOverrideApi=readFileSync('functions/api/orrery/host-override.js','utf8');
for(const pattern of [/readSession/,/officer/,/site_admin/,/orrery-host-editor/,/recordFacilityHostOverride/])assert.match(hostOverrideApi,pattern);
const orreryApp=readFileSync('js/orrery/app.js','utf8');
for(const pattern of [/Host confidence/,/Estimated/,/Verified/,/buildHostEditor/,/buildCarrierPlacementEditor/,/temporary_mobile/,/Set current placement/,/api\/orrery\/host-override/,/Confirm host/])assert.match(orreryApp,pattern);
console.log('✓ Scout station visits retain raw evidence, reject edge-case guesses, and only promote verified hosts');


const bgsApi=readFileSync('functions/api/operations/wolf-bgs.js','utf8');
for(const pattern of [
  /SCOUT_SNAPSHOTS_KEY/,
  /readScoutSnapshots/,
  /normalizeScoutFactions/,
  /scoutConflictScore/,
  /scoutPresenceRow/,
  /activeSnapshotSource: activeSource/,
  /scoutActiveCount/,
  /directSnapshotSourceLabel/,
  /Frontier CAPI/,
])assert.match(bgsApi,pattern);

const bgsFactory=new Function(
  'resolveSystemWorkCycle',
  'validatedConflictRows',
  'systemSecurityDisplay',
  bgsApi.replace(/^import[^\n]+\n/gm,'').replace(/\bexport\s+/g,'')+
  '; return {buildPayload,DEFAULTS,SYSTEM_DEFAULTS};'
);
const bgs=bgsFactory(resolveSystemWorkCycle,validatedConflictRows,systemSecurityDisplay);
const control={
  defaults:{...bgs.DEFAULTS},
  systemDefaults:{...bgs.SYSTEM_DEFAULTS},
  systemSettings:{},
  manualSnapshots:{},
  alertEpisodes:{},
  conflictDayOverrides:{},
  globalUpdatedAt:null,
  globalUpdatedBy:null,
  systemDefaultsUpdatedAt:null,
  systemDefaultsUpdatedBy:null,
};
const scoutSnapshot={
  system:'Scout Test',
  updatedAt:'2026-09-19T12:00:00Z',
  receivedAt:'2026-09-19T12:00:02Z',
  scoutLabel:'CMDR Test',
  systemFaction:{name:'Regiment of Imperial Mongrels',state:'War'},
  security:'High',
  population:12345,
  factions:[
    {name:'Regiment of Imperial Mongrels',influence:42,state:'War',activeStates:['War'],pendingStates:[],recoveringStates:[]},
    {name:'Opponent Faction',influence:41,state:'War',activeStates:['War'],pendingStates:[],recoveringStates:[]},
  ],
  conflicts:[{
    type:'War',status:'Active',
    faction1:{name:'Opponent Faction',stake:'',wonDays:0},
    faction2:{name:'Regiment of Imperial Mongrels',stake:'',wonDays:1},
  }],
};
let payload=bgs.buildPayload(
  {systems:[],source:'test'},
  {systems:{},syncOk:true,successfulSystems:0,requestedSystems:0},
  control,
  {displayName:'Wolf',access:'site_admin'},
  {systems:{'Scout Test':scoutSnapshot}}
);
assert.equal(payload.systems.length,1,'Scout-only Mongrel system should surface immediately');
assert.equal(payload.systems[0].activeSnapshotSource,'scout');
assert.equal(payload.systems[0].influence,42);
assert.equal(payload.systems[0].conflictScore.factionWonDays,1,'Mongrel score must be normalized to the left side');
assert.equal(payload.systems[0].conflictScore.opponentWonDays,0);
assert.equal(payload.systems[0].conflictScore.opponentFaction,'Opponent Faction');

// Selected EDDN 4.5.0.0 Location evidence. The localization and faction
// identity below are synthetic probes for CAPI parity and Mongrel presence.
const event4={event:'Location',timestamp:'2026-12-11T00:19:18Z',StarSystem:'LP 45-128',
  SystemSecurity:'$GALAXY_MAP_SECURITY_high_criminal;',SystemSecurity_Localised:'Translated',
  SystemGovernment:'$government_Anarchy;',SystemGovernment_Localised:'Criminal',Population:555680271,
  Factions:[{Name:'Regiment of Imperial Mongrels',Government:'Anarchy',Influence:0.42}]};
const [directBoard]=parseJournal(JSON.stringify(event4),[event4.StarSystem]).boardSnapshots;
assert.equal(directBoard.security,event4.SystemSecurity);
assert.equal(directBoard.securityLocalized,'Translated');
assert.equal(directBoard.government,event4.SystemGovernment);
assert.equal(directBoard.governmentLocalized,'Criminal');
const reportFor=(board,external={})=>bgs.buildPayload(
  {systems:[{name:board.system,present:true,...external}]},{systems:{}},control,{access:'site_admin'},
  {systems:{[board.system]:board}}).systems[0];
const journalReport=reportFor(directBoard);
assert.equal(journalReport.securityDisplay.label,'High Criminal');
assert.equal(journalReport.securitySource,'Frontier CAPI');
assert.equal(journalReport.securitySourceUpdated,directBoard.updatedAt);
for(const [input,expected] of [[null,null],[undefined,null],['',null],[' ',null],[false,null],[-0.1,null],[101,null],[0,0],[0.005,0.5],[0.42,42],[1,100],[42,42]]){
  const [board]=parseJournal(JSON.stringify({...event4,Factions:[{Name:'Regiment of Imperial Mongrels',Influence:input,FactionState:'Boom',ActiveStates:[{State:'Boom'},{State:'Civil Liberty'}]}]}),[event4.StarSystem]).boardSnapshots;
  assert.equal(board.factions[0].influence,expected,`Frontier influence ${String(input)}`);
  const report=reportFor(board,{influence:47,sourceUpdated:'2026-12-10T00:00:00Z'});
  assert.equal(report.influence,expected,`Selected detailed board influence ${String(input)}`);
  assert.deepEqual(report.activeStates,['Boom','Civil Liberty']);
  if(expected===null){
    assert.equal(report.dataCondition,'stale');
    assert.equal(report.boardComplete,false);
    assert.equal(report.retreatRisk,false);
  }
}
const partialBoard={...directBoard,factions:[{name:'Different Faction',influence:100,state:'Boom',activeStates:['Boom']}]};
const missingMongrels=reportFor(partialBoard,{influence:47,state:'War',sourceUpdated:'2026-12-10T00:00:00Z'});
assert.equal(missingMongrels.activeSnapshotSource,'scout');
assert.equal(missingMongrels.influence,null);
assert.equal(missingMongrels.state,'');
assert.equal(missingMongrels.dataCondition,'stale');
const duplicateBoard={...directBoard,factions:[...directBoard.factions,...directBoard.factions]};
assert.equal(reportFor(duplicateBoard).boardComplete,false);
console.log('BGS journal and detailed board parity: invalid/missing vs zero, low percentage and source isolation passed');
assert.equal(journalReport.factions[0].government,'Anarchy');
assert.equal(journalReport.government,'$government_Anarchy;');
const fromCommunity=reportFor({...directBoard,security:'',securityLocalized:''},
  {source:'EliteHub Vault / EDDN',security:'Anarchy',population:0,
   sourceUpdated:'2026-12-11T03:00:00Z',systemReportedAt:'2026-12-10T00:00:00Z'});
assert.equal(fromCommunity.securityDisplay.label,'Un-policed (legacy report)');
assert.equal(fromCommunity.securitySource,'EliteHub Vault / EDDN');
assert.equal(fromCommunity.securitySourceUpdated,'2026-12-10T00:00:00.000Z');
assert.equal(fromCommunity.governmentSource,'Frontier CAPI');
assert.equal(fromCommunity.activeSnapshotSource,'scout');
const futureReport=reportFor(directBoard,{security:'Low',systemReportedAt:'2026-12-12T00:00:00Z'});
assert.equal(futureReport.securityDisplay.label,'Low Security');
assert.equal(futureReport.securityLocalized,'');
assert.equal(futureReport.activeSnapshotSource,'scout');
assert.equal(reportFor({...directBoard,security:'',securityLocalized:'Medium Criminal'}).securityDisplay.label,'Medium Criminal');
assert.equal(reportFor({...directBoard,security:'$synthetic_unknown;'}).securityDisplay.classificationKnown,false);
assert.equal(reportFor({...directBoard,security:'',securityLocalized:''},{security:'Low',systemReportedAt:null,sourceUpdated:event4.timestamp}).securitySourceUpdated,null);

const mixedExternalBoard={
  name:'Scout Test',
  updatedAt:'2026-09-22T01:05:48.298000',
  factions:[
    {name:'Regiment of Imperial Mongrels',influence:44,state:'Boom',activeStates:['Boom'],pendingStates:[],recoveringStates:[],updatedAt:'2026-09-21T18:18:24.737000'},
    {name:'Opponent Faction',influence:56,state:'None',activeStates:[],pendingStates:[],recoveringStates:[],updatedAt:'2026-09-22T01:05:48.298000'},
  ],
  ok:true,
};
payload=bgs.buildPayload(
  {systems:[{name:'Scout Test',influence:44,control:'Regiment of Imperial Mongrels',state:'Boom',sourceUpdated:'2026-09-21T18:18:24.737000',present:true}],source:'test'},
  {systems:{'Scout Test':mixedExternalBoard},syncOk:true,successfulSystems:1,requestedSystems:1},
  control,
  {displayName:'Wolf',access:'site_admin'},
  {systems:{}}
);
assert.equal(payload.systems[0].externalBoardNewestAt,'2026-09-22T01:05:48.298Z');
assert.equal(payload.systems[0].externalBoardOldestAt,'2026-09-21T18:18:24.737Z');
assert.equal(payload.systems[0].activeSnapshotTime,'2026-09-21T18:18:24.737Z');
assert.equal(payload.systems[0].boardMixedAge,true);
assert.ok(payload.systems[0].boardAgeSpreadHours>6);
console.log('✓ Mixed-age external boards expose complete-board freshness instead of newest-row freshness');

const newerScout={
  ...scoutSnapshot,
  updatedAt:'2026-09-21T23:00:00Z',
  receivedAt:'2026-09-21T23:00:02Z',
  factions:[
    {name:'Regiment of Imperial Mongrels',influence:51,state:'Boom',activeStates:['Boom'],pendingStates:[],recoveringStates:[]},
    {name:'Opponent Faction',influence:49,state:'None',activeStates:[],pendingStates:[],recoveringStates:[]},
  ],
};
payload=bgs.buildPayload(
  {systems:[{name:'Scout Test',influence:44,control:'Regiment of Imperial Mongrels',state:'Boom',sourceUpdated:'2026-09-21T18:18:24.737000',present:true}],source:'test'},
  {systems:{'Scout Test':mixedExternalBoard},syncOk:true,successfulSystems:1,requestedSystems:1},
  control,
  {displayName:'Wolf',access:'site_admin'},
  {systems:{'Scout Test':newerScout}}
);
assert.equal(payload.systems[0].activeSnapshotSource,'scout','Scout must win while any required external faction row is older than the Scout board');
assert.equal(payload.systems[0].activeSnapshotTime,'2026-09-21T23:00:00.000Z');
assert.equal(payload.systems[0].influence,51);
console.log('✓ Coherent Scout board stays active until the whole external board is newer');

const allExternalNewer={
  ...mixedExternalBoard,
  updatedAt:'2026-09-22T01:05:48.298000',
  factions:mixedExternalBoard.factions.map((row,index)=>({
    ...row,
    updatedAt:index===0?'2026-09-22T00:30:00.000000':'2026-09-22T01:05:48.298000',
  })),
};
payload=bgs.buildPayload(
  {systems:[{name:'Scout Test',influence:44,control:'Regiment of Imperial Mongrels',state:'Boom',sourceUpdated:'2026-09-22T00:30:00.000000',present:true}],source:'test'},
  {systems:{'Scout Test':allExternalNewer},syncOk:true,successfulSystems:1,requestedSystems:1},
  control,
  {displayName:'Wolf',access:'site_admin'},
  {systems:{'Scout Test':newerScout}}
);
assert.equal(payload.systems[0].activeSnapshotSource,'external','External may replace Scout only after every faction row is newer');
assert.equal(payload.systems[0].activeSnapshotTime,'2026-09-22T00:30:00.000Z');
console.log('✓ External board takes over only when the complete board is newer than Scout');

const manualControl={
  ...control,
  manualSnapshots:{
    'Scout Test':{
      updatedAt:'2026-09-19T12:05:00Z',
      updatedBy:'Wolf',
      controller:'Regiment of Imperial Mongrels',
      factions:[
        {name:'Regiment of Imperial Mongrels',influence:55,state:'War',pending:'',recovering:''},
        {name:'Opponent Faction',influence:40,state:'War',pending:'',recovering:''},
      ],
    },
  },
};
payload=bgs.buildPayload(
  {systems:[],source:'test'},
  {systems:{},syncOk:true,successfulSystems:0,requestedSystems:0},
  manualControl,
  {displayName:'Wolf',access:'site_admin'},
  {systems:{'Scout Test':scoutSnapshot}}
);
assert.equal(payload.systems[0].activeSnapshotSource,'manual','Newer Wolf manual snapshot must remain authoritative');
assert.equal(payload.systems[0].influence,55);

payload=bgs.buildPayload(
  {systems:[{
    name:'Scout Test',present:false,formerPresence:true,
    sourceUpdated:'2026-09-20T12:00:00Z',lastSeen:'2026-09-20T12:00:00Z',
  }],source:'test'},
  {systems:{},syncOk:true,successfulSystems:0,requestedSystems:0},
  control,
  {displayName:'Wolf',access:'site_admin'},
  {systems:{'Scout Test':scoutSnapshot}}
);
assert.equal(payload.systems.length,0,'Newer external former-presence data must retire an older Scout snapshot');

const frontierSource=readFileSync('lib/frontier.js','utf8');
assert.match(frontierSource,/boardSnapshots:newestBoardSnapshots/,'Frontier journal parser must return faction-board snapshots');
assert.match(frontierSource,/journalBoardSnapshot/,'Frontier journal parser must recognize Location/FSDJump/CarrierJump faction boards');
const frontierSyncSource=readFileSync('functions/api/frontier/sync.js','utf8');
assert.match(frontierSyncSource,/mergeFrontierBoardSnapshots/,'Frontier sync must merge direct faction boards into BGS snapshots');
assert.match(frontierSyncSource,/Frontier CAPI Journal/,'Frontier direct BGS snapshots must retain source identity');

const memberPage=readFileSync('member/index.html','utf8');
for(const pattern of [/Elite Connection/,/data-frontier-card-connect/,/Connect Elite Account/,/Account & Activity/,/Mongrel Tools/,/\/mongrel-tools\//,/View Rewards Owed/,/rewards\/#outstanding-rewards/,/member-dashboard\.js\?v=\d+/])assert.match(memberPage,pattern);
const memberUi=readFileSync('js/member-dashboard.js','utf8');
for(const pattern of [/Recent verified activity/,/data-frontier-activity-count/,/data-frontier-card-connect/,/Mongrel Tools Setup/,/live-scout-setup/,/data-frontier-sync/,/data-frontier-disconnect/])assert.match(memberUi,pattern);
const operationsPage=readFileSync('operations/index.html','utf8');
assert.match(operationsPage,/Mongrel Tools/);
assert.match(operationsPage,/\/mongrel-tools\//);
new Function(memberUi);

const page=readFileSync('wolf-bgs/index.html','utf8');
for(const pattern of [/Scout Network/,/data-scout-network/,/Restricted Scout/,/Trusted Scout/,/data-scout-create-systems/,/\/mongrel-tools\/#quick-start/,/wolf-bgs-scout\.js/])assert.match(page,pattern);

const client=readFileSync('js/wolf-bgs-scout.js','utf8');
for(const pattern of [/Generate Scout Token|Generating one-time scout token/,/COPY TOKEN|copied/i,/EDIT ACCESS/,/REVOKE/,/PATCH/,/restricted/,/trusted/,/allowedSystems/,/WolfBgsRefresh/,/AUTO_REFRESH_MS=30000/,/visibilitychange/,/panelIsOpen/,/scheduleAutoRefresh/])assert.match(client,pattern);
assert.doesNotMatch(client,/setInterval\(\(\)=>load\(\),30000\)/,'Scout Network must not poll continuously while its panel or tab is hidden');
new Function(client);

const scoutCss=readFileSync('css/wolf-bgs.css','utf8');
for(const pattern of [
  /\.wolf-bgs-page \.wolf-scout-system-checks input\[type="checkbox"\]/,
  /overflow-x:hidden/,
  /text-transform:none/,
  /word-break:normal/,
])assert.match(scoutCss,pattern);

const baseClient=readFileSync('js/wolf-bgs.js','utf8');
for(const pattern of [/wolf-scout-source-chip/,/Active board/,/Refresh with Scout:/,/Frontier CAPI/,/jump out and back in/,/activeSnapshotSource === 'scout'/,/window\.WolfBgsRefresh/,/window\.WolfBgsGetSystems/,/parsedTime/])assert.match(baseClient,pattern);
assert.doesNotMatch(baseClient,/External board newest/);
assert.doesNotMatch(baseClient,/External board oldest/);
assert.doesNotMatch(baseClient,/Mixed \/ Stale/);
new Function(baseClient);


const zipSource=readFileSync('functions/downloads/mongrel-scout.zip.js','utf8');
new Function(zipSource.replace(/\bexport\s+/g,''));
for(const pattern of [/MongrelScout\/load\.py/,/path:'README\.md'/,/application\/zip/,/Content-Disposition/,/crc32/,/buildStoredZip/])assert.match(zipSource,pattern);
assert.doesNotMatch(zipSource,/path:'MongrelScout\/README\.md'/);
const zipFactory=new Function(zipSource.replace(/\bexport\s+/g,'')+'; return {buildStoredZip};');
const zipBytes=zipFactory().buildStoredZip([{name:'MongrelScout/load.py',data:new TextEncoder().encode('print("ok")')}]);
assert.equal(zipBytes[0],0x50);
assert.equal(zipBytes[1],0x4b);
assert.match(Buffer.from(zipBytes).toString('latin1'),/MongrelScout\/load\.py/);

const apiZipSource=readFileSync('functions/api/downloads/mongrel-scout.js','utf8');
assert.match(apiZipSource,/path:'README\.md'/);
assert.doesNotMatch(apiZipSource,/path:'MongrelScout\/README\.md'/);
// Both the member portal and legacy download route must ship every module
// that Surveyor imports. A load.py-only archive starts EDMC but silently loses
// Surveyor functionality, making a valid version label misleading.
for (const endpoint of [zipSource,apiZipSource]) {
  for (const file of ['load.py','surveyor.py','surveyor_history.py',
                      'surveyor_intel.py','surveyor_edd_bridge.py','mission_sync.py','raven_colonization.py','intelligence.py']) {
    assert.ok(endpoint.includes("source:'/downloads/mongrel-scout/"+file+"'"),
      'ZIP route missing static source '+file);
    assert.ok(endpoint.includes("path:'MongrelScout/"+file+"'"),
      'ZIP route missing EDMC plugin file '+file);
  }
  assert.ok(endpoint.includes("path:'THIRD_PARTY_NOTICES.md'"));
  assert.ok(endpoint.includes("path:'licenses/Apache-2.0.txt'"));
  const handler = new Function(endpoint.replace(/\bexport\s+/g,'')+';return onRequestGet;')();
  const version = runtimeVersion[1];
  const requestedPaths = [];
  const env = {ASSETS:{fetch:async request=>{
    const path = new URL(request.url).pathname;
    requestedPaths.push(path);
    return new Response(readFileSync('.'+path));
  }}};
  const response = await handler({request:new Request('https://example.invalid/api/downloads/mongrel-scout?v='+version),env});
  assert.equal(response.status,200);
  assert.equal(response.headers.get('X-Mongrel-Scout-Version'),version);
  assert.match(response.headers.get('Cache-Control'),/no-store/);
  assert.ok(response.headers.get('Content-Disposition').includes('MongrelScout-'+version+'.zip'));
  const bytes = Buffer.from(await response.arrayBuffer());
  assert.ok(bytes.includes(Buffer.from('PLUGIN_VERSION = "'+version+'"')));
  assert.ok(bytes.includes(Buffer.from('MongrelScout/raven_colonization.py')));
  // Verify both real archives offline, including each module, README, license and CRC.
  const verifyArchive = input => execFileSync(process.platform==='win32'?'python':'python3',
    ['scripts/verify_mongrel_downloads.py','scout-stdin'],{input,stdio:['pipe','pipe','pipe']});
  verifyArchive(bytes);
  const bad = Buffer.from(bytes);
  bad[bad.indexOf('PLUGIN_VERSION = "') + 'PLUGIN_VERSION = "'.length] = 0;
  assert.throws(()=>verifyArchive(bad), /Bad CRC|Stale or corrupt/);
  assert.ok(requestedPaths.includes('/downloads/mongrel-scout/raven_colonization.py'));
  const stale = await handler({request:new Request('https://example.invalid/api/downloads/mongrel-scout?v=0.0.0'),env});
  assert.equal(stale.status,409);
  assert.equal(stale.headers.get('Cache-Control'),'no-store');
}
const scoutReadme=readFileSync('downloads/mongrel-scout/README.md','utf8');
assert.match(scoutReadme,/Private cross-PC mission cargo synchronization/);

for(const pattern of [/Short version:/,/Plugins → Open/,/real plugin folder/,/MongrelScout/,/Enable Mongrel Scout/,/Armed/,/Market updated: <station>/,/Facility mapped: <facility>/,/Host verified: <station> → <body>/,/Updating Scout/,/Privacy/,/member\/#mongrel-scout-setup/,/TECHNICAL_NOTES\.md/])assert.match(scoutReadme,pattern);
assert.doesNotMatch(scoutReadme,/127\.0\.0\.1:43857|docking\.granted|CarrierStats|galactic X\/Y\/Z coordinates/,'Member README should stay non-technical');
const scoutTechnicalNotes=readFileSync('downloads/mongrel-scout/TECHNICAL_NOTES.md','utf8');
for(const pattern of [/galactic X\/Y\/Z coordinates/,/straight-line distance/,/Local HUD \/ voice bridge/,/127\.0\.0\.1:43857/,/docking\.granted/,/CarrierStats/,/relationship: owner/])assert.match(scoutTechnicalNotes,pattern);
assert.doesNotMatch(zipSource,/TECHNICAL_NOTES\.md/,'Technical notes stay in Git and out of the member Scout ZIP');
assert.doesNotMatch(apiZipSource,/TECHNICAL_NOTES\.md/,'Technical notes stay in Git and out of the member Scout ZIP');

const hudReadme=readFileSync('downloads/mongrel-hud/README.md','utf8');
for(const pattern of [/Short version:/,/MongrelHUD\.exe/,/Private networks/,/mongrel-hud\.local:43858/,/UNLOCK LAYOUT/,/Updating the HUD/,/Install Voice Pack/,/Privacy/,/member\/#mongrel-tools/,/TECHNICAL_NOTES\.md/])assert.match(hudReadme,pattern);
assert.doesNotMatch(hudReadme,/sherpa-onnx|SHA-256|combat\.target|CarrierStats/,'Member HUD README should stay non-technical');
const hudTechnicalNotes=readFileSync('downloads/mongrel-hud/TECHNICAL_NOTES.md','utf8');
for(const pattern of [/sherpa-onnx/,/SHA-256/,/Carrier Dialogue Manager/,/Local Neural · Kokoro/,/CarrierStats/])assert.match(hudTechnicalNotes,pattern);
const hudBuildWorkflow=readFileSync('.github/workflows/build-mongrel-hud-windows.yml','utf8');
const hudBuildRequirementsPath='downloads/mongrel-hud/build-requirements-windows.txt';
const hudBuildRequirements=readFileSync(hudBuildRequirementsPath,'utf8').split(/\r?\n/).map(line=>line.trim()).filter(line=>line&&!line.startsWith('#'));
const hudBuildDependencyNames=new Set();
for(const requirement of hudBuildRequirements){
  const pinned=requirement.match(/^([a-z0-9][a-z0-9._-]*)==([0-9][a-z0-9.!+_-]*)$/i);
  assert.ok(pinned,'Windows build dependency must have an exact version: '+requirement);
  const name=pinned[1].toLowerCase().replace(/[-_.]+/g,'-');
  assert.ok(!hudBuildDependencyNames.has(name),'Duplicate Windows dependency: '+name);
  hudBuildDependencyNames.add(name);
}
for(const name of ['pyinstaller','pyinstaller-hooks-contrib','pillow','rapidocr-onnxruntime','onnxruntime','numpy','opencv-python','zeroconf','certifi','truststore']){
  assert.ok(hudBuildDependencyNames.has(name),'Missing required Windows build dependency: '+name);
}
for(const workflow of [hudBuildWorkflow,readFileSync('.github/workflows/surveyor-test-artifacts.yml','utf8')]){
  assert.ok(workflow.includes('pip install --disable-pip-version-check -r '+hudBuildRequirementsPath),'Windows builds must share pinned dependencies');
  assert.match(workflow,/python -m pip check/);
}

assert.match(hudBuildWorkflow,/Copy-Item downloads\/mongrel-hud\/README\.md package\/README\.md/);
assert.doesNotMatch(hudBuildWorkflow,/TECHNICAL_NOTES/,'Technical notes stay in Git and out of the member HUD ZIP');

for(const path of ['functions/api/operations/scout-tokens.js','functions/api/operations/scout-ingest.js','functions/api/operations/wolf-bgs.js']){
  const source=readFileSync(path,'utf8').replace(/^import[^\n]+\n/gm,'').replace(/\bexport\s+/g,'');
  new Function(source);
}

console.log('✓ Mongrel Scout cloud uplink, local HUD event contract, privacy boundary, token security, and BGS integration are wired');


// Every authenticated Scout owner, not only ADMIN_USER_ID, must see shared
// Mission Control verified progress. The progress helper already scopes
// viewer-specific report details; the previous admin guard returned zeroes.
const tradeHudFeedSource = readFileSync('functions/api/hud/feed.js', 'utf8');
assert.match(tradeHudFeedSource,/const orderProgress=await buildOrderProgressForHud\(env,currentOrders,auth\.ownerId\)/);
assert.doesNotMatch(tradeHudFeedSource,/const orderProgress=access==='site_admin'/);
assert.match(readFileSync('downloads/mongrel-hud/controller.html','utf8'),/LIVE TRADE PROFIT DIAGNOSTICS/);
assert.match(readFileSync('downloads/mongrel-scout/load.py','utf8'),/server_rejected/);

// Synthetic SQLite, worker and journal checks. The collector has no network client.
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_scout_intelligence.py'], {stdio:'inherit'});
// Exercise the actual private ZIP builder on every Scout smoke run.
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/package-scout-test.py'], {stdio:'inherit'});
// Independent Scout foundation must work without EDMC or provider access.
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_scout_journal.py'], {stdio:'inherit'});
  execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_scout_mining_productivity.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_shadow_intelligence.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_shadow_surveyor.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_ship_model.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_scout_desktop.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_scout_lifecycle.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_scout_tray.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_scout_startup.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_scout_diagnostics.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_scout_dev_bridge.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_scout_hud_comparison.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_scout_comparison_ui.py'], {stdio:'inherit'});
execFileSync(process.platform==='win32'?'python':'python3', ['scripts/test_standalone_scout_hud_integration.py'], {stdio:'inherit'});
assert.doesNotMatch(readFileSync('downloads/mongrel-scout/intelligence.py','utf8'), /https?:|import (?:requests|urllib|socket|http)/);

// Actual cross-language receiver and receipt regression, synthetic KV only.
execFileSync(process.execPath,['scripts/test-scout-receipt-contract.mjs'],{stdio:'inherit'});
