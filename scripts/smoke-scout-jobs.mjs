import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import {
  buildScoutJobBoard,
  claimScoutJob,
  listScoutRewardWinners,
  readScoutJobSettings,
  recordScoutObservation,
  writeScoutJobSettings,
} from '../lib/scout-jobs.js';
import { buildScoutRewardDryRun } from '../lib/scout-reward-dry-run.js';
import { resolveSystemWorkCycle } from '../lib/daily-order-cycle.js';

function fakeKv(seed={}){
  const map=new Map(Object.entries(seed).map(([key,value])=>[key,typeof value==='string'?value:JSON.stringify(value)]));
  return {
    map,
    async get(key,{type}={}){
      const value=map.get(key);
      if(value===undefined)return null;
      return type==='json'?JSON.parse(value):value;
    },
    async put(key,value){map.set(key,String(value));},
    async delete(key){map.delete(key);},
    async list({prefix=''}) {
      return {keys:[...map.keys()].filter(key=>key.startsWith(prefix)).map(name=>({name})),list_complete:true};
    },
  };
}

// Keep the history-pruning wall clock within the fixed September fixture.
// Production history retention remains unchanged.
Date.now = () => Date.parse('2026-09-23T02:05:00.000Z');

const control={
  defaults:{defaultTick:'19:00',transitionMinutes:90,lateGraceHours:3,rolloverPolicy:'safety'},
  systemSettings:{},
};
const env={DAILY_ORDERS:fakeKv({
  'wolf-bgs-control-v1':control,
  'wolf-bgs-scout-tokens-v1':{
    version:2,
    tokens:{
      a:{id:'a',label:'Scout A',hash:'x',scope:'trusted',ownerId:'A',ownerCommander:'CMDR A',lastSystem:'Test System',lastSeenAt:'2026-09-23T02:00:05.000Z',lastEventAt:'2026-09-23T02:00:00.000Z',lastCoords:{x:10,y:20,z:30}},
      b:{id:'b',label:'Scout B',hash:'y',scope:'trusted',ownerId:'B',ownerCommander:'CMDR B'},
    },
  },
})};

await writeScoutJobSettings(env,{
  defaultRewardMillions:5,
  systems:{
    'Test System':{enabled:true,bonusMillions:10,reason:'Urgent board',bonusOnce:true},
  },
},{actor:'Wolf'});

const at1300=new Date('2026-09-22T18:00:00.000Z'); // 13:00 CDT
const cycle=resolveSystemWorkCycle('Test System',control,{now:at1300});
assert.equal(cycle.tickConfiguredTime,'19:00');
assert.equal(cycle.cycleEndsAt,'2026-09-23T01:30:00.000Z','transition offset must be part of the scouting cycle boundary');

const claim=await claimScoutJob(env,{
  system:'Test System',
  ownerId:'B',
  commander:'CMDR B',
  now:new Date('2026-09-22T17:30:00.000Z'), // 12:30 CDT
});
assert.equal(claim.claim.ownerId,'B');
assert.equal(claim.claim.expiresAt,'2026-09-22T18:30:00.000Z');

const aRunner=await recordScoutObservation(env,{
  system:'Test System',
  systemAddress:123,
  ownerId:'A',
  commander:'CMDR A',
  tokenId:'a',
  tokenLabel:'Scout A',
  observedAt:'2026-09-22T18:00:00.000Z',
  receivedAt:'2026-09-22T18:00:05.000Z',
});
assert.equal(aRunner.status,'runner_up');
assert.equal(aRunner.winner,null);

let winners=await listScoutRewardWinners(env,{now:new Date('2026-09-22T18:29:00.000Z')});
assert.equal(winners.length,0,'runner-up must remain protected behind an active claim');

winners=await listScoutRewardWinners(env,{now:new Date('2026-09-22T18:31:00.000Z')});
assert.equal(winners.length,1,'earliest valid runner-up must promote after claim expiry');
assert.equal(winners[0].winner.ownerId,'A');
assert.equal(winners[0].winner.mode,'runner_up_promotion');
assert.equal(winners[0].winner.amountCredits,15_000_000);

const postBonus=await readScoutJobSettings(env);
assert.equal(postBonus.systems['Test System'].bonusMillions,0,'one-shot priority bonus must clear after the rewarded scout');

const duplicate=await recordScoutObservation(env,{
  system:'Test System',
  systemAddress:123,
  ownerId:'A',
  commander:'CMDR A',
  tokenId:'a',
  tokenLabel:'Scout A',
  observedAt:'2026-09-22T18:00:00.000Z',
  receivedAt:'2026-09-22T18:40:00.000Z',
});
assert.equal(duplicate.duplicate,true,'the same Scout board must not create a second observation');

const next=await recordScoutObservation(env,{
  system:'Test System',
  systemAddress:123,
  ownerId:'A',
  commander:'CMDR A',
  tokenId:'a',
  tokenLabel:'Scout A',
  observedAt:'2026-09-23T02:00:00.000Z', // 21:00 CDT, after 19:00 + 90m transition
  receivedAt:'2026-09-23T02:00:05.000Z',
});
assert.equal(next.status,'winner','an unclaimed valid upload should win immediately');
assert.equal(next.winner.amountCredits,5_000_000,'next cycle should use the base reward after the one-shot bonus clears');

winners=await listScoutRewardWinners(env,{now:new Date('2026-09-23T02:01:00.000Z')});
assert.equal(winners.length,2);
assert.notEqual(winners[0].cycleId,winners[1].cycleId,'one system may earn again after its next tick-aware cycle begins');

const dry=await buildScoutRewardDryRun({winners,ledgerEntries:[]});
assert.equal(dry.summary.readyObligations,2);
assert.equal(dry.summary.wouldCreateCredits,20_000_000);
assert.ok(dry.obligations.every(row=>row.source==='scouting'&&row.readyForLive));
assert.ok(dry.obligations.every(row=>row.plannedEntry?.kind==='scouting_job'));
console.log('✓ Scout Jobs arbitrate claims, runner-ups, cycle resets, bonuses, and reward obligations');

const board=await buildScoutJobBoard(env,{
  systems:[{name:'Test System',coords:{x:10,y:20,z:30},coordsSource:'EDSM'}],
  viewer:{userId:'A',displayName:'A',commander:'CMDR A'},
  now:new Date('2026-09-23T02:05:00.000Z'),
});
assert.equal(board.jobs[0].status,'fresh');
assert.equal(board.jobs[0].winner.mine,true);
assert.equal(board.viewer.scoutBound,true);
assert.deepEqual(board.jobs[0].coords,{x:10,y:20,z:30});
assert.equal(board.jobs[0].coordinateSource,'EDSM');
assert.equal(board.summary.coordinates,1);
assert.equal(board.viewer.lastScoutLocation.system,'Test System');
assert.deepEqual(board.viewer.lastScoutLocation.coords,{x:10,y:20,z:30});
console.log('✓ Scout Board reports freshness, coordinate coverage, and the viewer last Scout location');

const scoutJobsSource=readFileSync('lib/scout-jobs.js','utf8');
for(const pattern of [/ruleIndex=new Map/,/snapshotIndex=new Map/,/boardStateChanged/,/boardSettingsChanged/])assert.match(scoutJobsSource,pattern);
const boardSource=scoutJobsSource.slice(scoutJobsSource.indexOf('export async function buildScoutJobBoard'),scoutJobsSource.indexOf('export async function claimScoutJob'));
assert.doesNotMatch(boardSource,/resolveExpiredClaimsInState\(/,'Scout Board GET should not sweep the entire historical cycle ledger');

const ingest=readFileSync('functions/api/operations/scout-ingest.js','utf8');
for(const pattern of [/recordScoutObservation/,/hasActiveScoutClaim/,/ownerId:auth\.ownerId/,/scoutJob/])assert.match(ingest,pattern);
const tokenApi=readFileSync('functions/api/operations/scout-tokens.js','utf8');
for(const pattern of [/listFrontierAccounts/,/ownerId/,/ownerCommander/,/scout_owner_not_found/])assert.match(tokenApi,pattern);
const page=readFileSync('operations/index.html','utf8');
assert.match(page,/id="scout-jobs"/);
assert.match(page,/data-scout-jobs-summary-only/);
assert.match(page,/href="\.\.\/scout-jobs\//);
assert.match(page,/scout-jobs\.js\?v=6/);
const scoutPage=readFileSync('scout-jobs/index.html','utf8');
assert.match(scoutPage,/data-scout-jobs-board/);
assert.match(scoutPage,/Current Scout Board/);
assert.match(scoutPage,/scout-jobs\.js\?v=7/);
assert.match(scoutPage,/api\/auth\/login\?return=%2Fscout-jobs%2F/);
assert.match(scoutPage,/scout-setup-panel/);
assert.match(scoutPage,/\/mongrel-tools\/#quick-start/);
assert.match(scoutPage,/Mongrel Scout required/);
assert.match(scoutPage,/update system data and receive Scout Job rewards/);
assert.doesNotMatch(scoutPage,/Install EDMC|\/api\/downloads\/mongrel-scout/);
assert.match(scoutPage,/data-scout-distance-source/);
assert.match(scoutPage,/data-scout-jobs-sort/);
assert.match(scoutPage,/data-scout-use-last/);
assert.match(scoutPage,/Nearest first/);
assert.match(scoutPage,/Priority \+ distance/);
const scoutUi=readFileSync('js/scout-jobs.js','utf8');
assert.match(scoutPage,/data-scout-personal-reservations/);
assert.match(scoutPage,/<option value="mine">My reservations<\/option>/);
assert.match(scoutUi,/job\.claim\?\.mine===true/);
assert.match(scoutUi,/Last known reservations:/);
assert.match(scoutUi,/if\(!payload\)return/,'summary mode must render without a full job-list element');
assert.match(scoutUi,/data-scout-copy-system/);
assert.match(scoutUi,/navigator\.clipboard\.writeText\(system\)/);
assert.match(scoutUi,/priority-distance/);
assert.match(scoutUi,/Math\.sqrt/);
assert.match(scoutUi,/mongrels-scout-distance-source-v1/);
assert.match(scoutUi,/lastScoutLocation/);
assert.match(scoutUi,/routePreferencesLoaded/);
assert.match(scoutUi,/localStorage\.removeItem/);
assert.match(scoutUi,/useLast\.textContent='Use Last Scout'/);
assert.match(scoutUi,/refreshInFlight/);
assert.match(scoutUi,/consecutiveRefreshFailures/);
assert.match(scoutUi,/if\(payload\)\{/,'a failed refresh must preserve the last good Scout Board');
assert.match(scoutUi,/Live refresh delayed · showing last good board/);
assert.match(scoutUi,/scheduleAutoRefresh/);
assert.doesNotMatch(scoutUi,/setInterval\(/,'Scout Board polling must not use overlapping setInterval refreshes');
const updater=readFileSync('scripts/update_bgs.py','utf8');
for(const pattern of [/EDSM_SYSTEMS_URL/,/showCoordinates/,/systemName\[\]/,/normalize_coords/,/coordinateSystems/,/coordsSource/])assert.match(updater,pattern);
const jobsApi=readFileSync('functions/api/operations/scout-jobs.js','utf8');
for(const pattern of [/loadActiveMongrelSystems/,/syncScoutDiscordAfterAction/,/const systems=await loadActiveMongrelSystems\(request\)/])assert.match(jobsApi,pattern);
assert.doesNotMatch(jobsApi,/const \[systems,account\]=await Promise\.all/,'read-only Scout Board refresh should not fetch Frontier account data');
const scoutSystems=readFileSync('lib/scout-systems.js','utf8');
for(const pattern of [/live-bgs\.json/,/coords:normalizeCoordinates\(row\.coords\)/,/coordsSource/])assert.match(scoutSystems,pattern);
const memberUi=readFileSync('js/member-dashboard.js','utf8');
assert.match(memberUi,/honorMemberDeepLink/);
assert.match(memberUi,/addEventListener\('pageshow',restoreMemberDeepLink\)/);
assert.match(memberUi,/addEventListener\('hashchange',restoreMemberDeepLink\)/);
assert.match(memberUi,/URLSearchParams\(location\.search\)/);
assert.match(memberUi,/setTimeout\(honorMemberDeepLink,260\)/);
assert.match(memberUi,/scrollIntoView/);
assert.match(memberUi,/live-scout-setup/);
const memberPage=readFileSync('member/index.html','utf8');
assert.match(memberPage,/member-dashboard\.js\?v=\d+/);
const adminPage=readFileSync('wolf-bgs/index.html','utf8');
assert.match(adminPage,/data-scout-job-admin/);
assert.match(adminPage,/wolf-bgs-scout-jobs\.js\?v=2/);
assert.match(adminPage,/data-reset-scout-job-default/);
assert.match(adminPage,/data-scout-job-admin-search/);
assert.match(adminPage,/data-scout-job-admin-prev/);
assert.match(adminPage,/data-scout-job-admin-next/);
const adminUi=readFileSync('js/wolf-bgs-scout-jobs.js','utf8');
assert.match(adminUi,/PAGE_SIZE=10/);
assert.match(adminUi,/saveGlobal\(0,'Resetting'\)/);
console.log('✓ Scout Job member/admin surfaces and Live Scout ownership wiring are present');

console.log('\nAll Scout Job smoke checks passed.');
