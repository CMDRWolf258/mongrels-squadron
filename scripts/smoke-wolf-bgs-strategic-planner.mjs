import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import { createSession } from '../lib/auth.js';
import { resolveSystemWorkCycle } from '../lib/daily-order-cycle.js';
import { referencePlan,MONGREL } from '../lib/wolf-bgs-reference-planner.js';
import { inspectLegacyBoard } from '../lib/wolf-bgs-estimation.js';
import { evaluateWolfBgsFootprint } from '../lib/wolf-bgs-strategic-planner.js';
import { onRequest } from '../functions/api/operations/wolf-bgs-strategic-plan.js';

const plain = v=>JSON.parse(JSON.stringify(v));
const clone = structuredClone;
const rules={
  workload:{missionInfPerCmdr:25,missionInfStretchPerCmdr:40,bountyMillionsPerCmdr:20,tradeProfitMillionsPerCmdr:20,preferredOperators:3,diversifyBuckets:true,soloDoNotMultiply:true},
  balancing:{bountyBaselineMillions:20,bountyCounterInf:15,tradeBaselineMillions:20,tradeCounterInf:null,triggerHeadroomPct:2,maxCounterweightFactions:2},
  safety:{retreatWarning:5,retreatEmergency:3,expansionWarning:67},
  economy:{explorationRoutineMillionsPerCmdr:2,explorationStrongMillionsPerCmdr:5,explorationEmergencyMillionsPerCmdr:10,negativeWorkEnabled:false},
};
const calibration={bountyPercentAdjustment:0,bountyFlatInfAdjustment:0,tradePercentAdjustment:0,tradeFlatInfAdjustment:0};
const row=(name,influence,overrides={})=>({name,influence,state:'None',pending:'',recovering:'',intent:'flexible',targetMin:null,targetMax:null,controlObjective:'none',economy:'ignore',security:'ignore',...overrides});

// Compare against the actual, unmodified browser preview. Only intercept
// the closure before DOM rendering/wiring; its real field collectors, rule
// resolution and workload algorithm run with the supplied synthetic card.
const script=readFileSync(new URL('../js/wolf-bgs-order-preview.js',import.meta.url),'utf8');
const mark=script.indexOf('  function taskMarkup(');
assert.ok(mark>0);
let latestController='';
const sandbox={CSS:{escape:v=>v},document:{querySelector:selector=>selector==='[data-rules-form]'?null:selector.includes('[data-status="controller"]')?{value:latestController}:null}};
runInNewContext(script.slice(0,mark)+`
  globalThis.invoke=(card,saved)=>{remote=saved;return generatePlan(card);};
})();`,sandbox);
function browserPlan(input){
  const {board,system,priority,controllerName,rules,calibration}=input;
  latestController=controllerName;
  const value=(v)=>({value:v==null?'':String(v)});
  const fieldMap=(fields,prefix)=>({querySelector:selector=>{const start='['+prefix+'="';return selector.startsWith(start)&&selector.endsWith('"]')?value(fields[selector.slice(start.length,-2)]):null;}});
  const factionRows=board.map(f=>fieldMap(f,'data-faction'));
  const strategyRows=board.map(f=>({dataset:{factionName:f.name},...fieldMap(f,'data-faction-strategy')}));
  const sliderRows=board.map(f=>({dataset:{factionName:f.name},...fieldMap({economyObjective:f.economy,securityObjective:f.security},'data-slider-objective')}));
  const own=board.find(f=>f.name===MONGREL)||{};
  const card={
    dataset:{system},
    querySelectorAll:s=>s==='[data-faction-row]'?factionRows:s==='[data-faction-strategy-row]'?strategyRows:s==='[data-slider-objective-row]'?sliderRows:[],
    querySelector:s=>s==='[data-setting="priority"]'?value(priority):s==='[data-setting="targetMin"]'?value(own.targetMin):s==='[data-setting="targetMax"]'?value(own.targetMax):null,
  };
  return plain(sandbox.invoke(card,{rules:{workload:rules.workload,balancing:rules.balancing,safety:rules.safety},economySettings:rules.economy,systemCalibrations:{[system]:calibration}}));
}
const scenarios=[
  [row(MONGREL,30,{targetMin:35,targetMax:45}),row('Other',70)],
  [row(MONGREL,40,{targetMin:30,targetMax:40,security:'raise',economy:'raise'}),row('Friendly',5,{intent:'protect-retreat',targetMin:7,targetMax:10}),row('Other',55)],
  [row(MONGREL,42,{targetMin:30,targetMax:40,economy:'raise'}),row('Other',58,{intent:'avoid-interaction'})],
  [row(MONGREL,50,{intent:'suppress',targetMin:20}),row('Friendly',30,{intent:'support'}),row('Other',20,{security:'locked'})],
  [row(MONGREL,45,{economy:'lower',security:'hold'}),row('Other',55,{intent:'maintain',targetMax:50})],
  [row(MONGREL,38,{targetMin:40,security:'raise',economy:'raise'}),row('Other',62)],
  [row(MONGREL,3,{pending:'Retreat',targetMin:15}),row('Other',97)],
  [row(MONGREL,40,{security:'raise',targetMax:40}),row('Friendly',9,{intent:'support',targetMax:10}),row('Other',51)],
  [row(MONGREL,40,{economy:'raise',targetMax:40}),row('Other',60,{state:'War'})],
];
let parity=0;
for(const board of scenarios)for(const priority of ['normal','high','critical'])for(const tradeCounterInf of [null,12]){
  const input={system:'Fixture',controllerName:board[1].name,priority,rules:clone(rules),calibration:{...calibration,bountyPercentAdjustment:15,bountyFlatInfAdjustment:-2},board};
  input.rules.balancing.tradeCounterInf=tradeCounterInf;
  const before=clone(input), server=plain(referencePlan(input)), browser=browserPlan(input);
  // Deliberate text-only deviation: do not repeat the unsupported pending-only assertion.
  for(const task of browser.tasks)task.stop=task.stop.map(s=>s==='Continue support until the pending Retreat clears; Retreat does not transition to an active state.'?'Reassess the verified Retreat phase and danger after the next trusted observation.':s);
  assert.deepEqual(server,browser,`Reference parity: ${priority}, ${JSON.stringify(board)}`);
  assert.deepEqual(input,before,'Reference must not mutate caller inputs');parity++;
}
console.log('Independent browser/reference parity fixtures:',parity);

const stamp='2026-12-27T18:00:00.000Z',asOf='2026-12-27T19:00:00.000Z';
const policy={queueSelected:true,allowDailyOrders:true,autoGenerateOrders:true,priority:'normal',controlPolicy:'none',targetMin:40,targetMax:50,protectRetreat:true,reactRetreat:true,reactConflict:true,reactExpansion:true,reactInfluence:true,reactStates:true,desiredStates:[],avoidStates:[]};
const system=(name='Fixture')=>({
  name,control:MONGREL,activeSnapshotSource:'scout',activeSnapshotTime:stamp,activeSnapshotNewestTime:stamp,
  boardComplete:true,boardMixedAge:false,boardAgeSpreadHours:0,externalBoardOk:true,dataCondition:'current',
  planningEvidence:{sameTimeDisagreement:false,controllerObservedAt:stamp,rowCountConsistent:true,observationAt:stamp,clockBasis:'direct-observation',newerOtherSource:false},
  freshnessCycle:{cycleId:'cycle',cycleStartedAt:'2026-12-27T02:30:00Z',cycleEndsAt:'2026-12-28T02:30:00Z',phase:'pre_tick'},
  settings:{...policy},factions:[{name:MONGREL,influence:30,state:'None',updatedAt:stamp},{name:'Other',influence:70,state:'None',updatedAt:stamp}],
});
const authority={rules,strategies:{},sliders:{},calibrations:{}},sourceStatus={presenceSyncOk:true,boardSyncOk:true,boardPairCoherent:true};
const evaluate=(systems,overrides={})=>evaluateWolfBgsFootprint({systems,authority,sourceStatus,asOf,...overrides});
const first=evaluate([system()]);
assert.equal(first.mode,'read-only-reference');assert.equal(first.publishable,false);
assert.equal(first.systems[0].status,'reference');assert.equal(first.systems[0].referenceTasks[0].amount,25);
assert.equal(first.systems[0].referenceTasks[0].unit,'mission-inf-pips');
assert.equal(first.systems[0].publishable,false);
assert.ok(first.systems[0].findings.some(x=>x.code==='below-target'));
assert.deepEqual(evaluate([system()]),first);
assert.equal(evaluate([system('Offscreen'),system('Fixture')]).summary.evaluated,2);
const hundred=Array.from({length:269},(_,i)=>system('Managed '+String(i).padStart(3,'0')));
assert.deepEqual(evaluate(hundred),evaluate([...hundred].reverse()),'Full footprint ordering must not depend on pagination/feed ordering');
assert.equal(evaluate(hundred).summary.referenceTasks,269);

const blocked = (mutate,code,overrides={})=>{
  const s=system();mutate(s);const r=evaluate([s],overrides).systems[0];
  assert.equal(r.status,'blocked',code);assert.deepEqual(r.referenceTasks,[],code);
  assert.ok(r.blockedReasons.some(x=>x.code===code),JSON.stringify(r.blockedReasons));
};
blocked(s=>s.activeSnapshotSource='manual','untrusted-board-source');
blocked(s=>s.activeSnapshotSource='fallback','untrusted-board-source');
blocked(s=>s.boardComplete=false,'incomplete-board');
blocked(s=>s.planningEvidence.rowCountConsistent=false,'incomplete-board');
blocked(s=>s.boardMixedAge=true,'mixed-or-unqualified-board-age');
blocked(s=>s.planningEvidence.sameTimeDisagreement=true,'same-time-disagreement-or-unknown');
blocked(s=>{s.activeSnapshotSource='external';s.externalBoardOk=false;},'external-board-refresh-unverified');
blocked(s=>{s.activeSnapshotSource='external';s.planningEvidence.clockBasis='legacy-materialized-revision';},'provider-observation-unqualified');
blocked(s=>s.planningEvidence.newerOtherSource=true,'newer-source-review-required');
blocked(s=>s.dataCondition='stale','stale-or-outside-work-cycle');
blocked(s=>{s.activeSnapshotTime=s.activeSnapshotNewestTime=s.planningEvidence.observationAt='2026-12-27T20:00:00Z';},'future-report');
blocked(s=>s.factions[0].updatedAt=null,'faction-report-time-unqualified');
blocked(s=>s.factions[0].influence=null,'invalid-influence');
blocked(s=>s.factions[0].influence=20,'influence-total-not-normalized');
blocked(s=>s.factions[1].name=MONGREL,'duplicate-or-invalid-faction');
blocked(s=>s.factions[0].name='Former presence','mongrel-presence-unverified');
blocked(s=>s.factions[1].pendingStates=['Election'],'conflict-specific-planner-required');
blocked(s=>s.factions[0].activeStates=['Civil War'],'conflict-specific-planner-required');
blocked(s=>s.freshnessCycle.phase='transition','work-cycle-transition');
blocked(s=>s.name='Mandalore','isolated-lab-or-invalid-system');
blocked(s=>s.settings.allowDailyOrders=false,'daily-orders-disabled');
blocked(s=>s.settings.autoGenerateOrders=false,'auto-generation-disabled');
blocked(s=>s.settings.targetMin=60,'invalid-target-band');
blocked(()=>{},'infeasible-whole-board-target-bands',{authority:{...authority,strategies:{Fixture:[{faction:'Other',intent:'maintain',targetMin:70}]}}});
blocked(()=>{},'saved-policy-identity-ambiguous',{authority:{...authority,strategies:{fixture:[]}}});
blocked(()=>{},'saved-faction-not-on-board',{authority:{...authority,strategies:{Fixture:[{faction:'Missing',intent:'support'}]}}});
blocked(()=>{},'footprint-source-not-qualified',{sourceStatus:{presenceSyncOk:false}});
assert.equal(evaluate([system(),system('FIXTURE')]).summary.blocked,2);
const review=(modify,code,override={})=>{const s=system();modify(s);const r=evaluate([s],override).systems[0];assert.equal(r.status,'review');assert.ok(r.reviewReasons.some(x=>x.code===code),JSON.stringify(r.reviewReasons));return r;};
review(s=>s.settings.queueSelected=false,'not-selected-for-routine-queue');
review(s=>s.planningEvidence.controllerObservedAt=null,'controller-observation-unqualified');
review(s=>s.settings.reactInfluence=false,'influence-reaction-disabled');
review(s=>s.factions[0].pendingStates=['Retreat'],'retreat-phase-review');
review(()=>{},'asset-ownership-or-service-unverified',{authority:{...authority,sliders:{Fixture:[{faction:'Other',economyObjective:'raise'}]}}});
const denied=review(()=>{},'positive-work-conflicts-with-faction-intent',{authority:{...authority,strategies:{Fixture:[{faction:MONGREL,intent:'avoid-interaction'}]}}});
assert.ok(!denied.referenceTasks.some(t=>t.faction===MONGREL));
// Materialized revisions can differ by days without invalidating a verified
// full-board observation; missing/old actual observations still hold.
const external=system();
external.activeSnapshotSource='external';
external.planningEvidence.clockBasis='vault-faction-observation';
external.planningEvidence.revisionAt='2026-12-01T18:00:00';
external.factions[0].updatedAt='2026-12-01T18:00:00';
external.boardMixedAge=true;external.boardAgeSpreadHours=400;external.dataCondition='stale';
assert.equal(evaluate([external]).systems[0].status,'reference');
assert.equal(evaluate([external]).systems[0].observation.reportedAt,stamp);
external.planningEvidence.observationAt='2026-12-25T18:00:00Z';
assert.ok(evaluate([external]).systems[0].blockedReasons.some(r=>r.code==='stale-or-outside-work-cycle'));
const untouched=system();untouched.settings.targetMin=20;assert.equal(evaluate([untouched]).systems[0].status,'no-work');
console.log('Pure evaluator: 269 unique systems deterministically evaluated; qualification, policy and conflict gates passed.');

// Legacy estimation is intentionally a different lane from verified history.
// Reported 30% vs 40–50 target, uncertain revision zone; not a predicted change.
const sourceName='EliteHub Vault / EDDN';
const legacyRows=[{name:MONGREL,influence:30},{name:'Other',influence:70}].map(f=>({...f,state:'None',updatedAt:'2026-12-27T17:00:00',activeStates:[],pendingStates:[],recoveringStates:[],source:sourceName}));
const rawPresence={name:'Fixture',source:sourceName,present:true,formerPresence:false,ok:true,stale:false,influence:30,control:MONGREL};
const rawBoard={name:'Fixture',systemId:'00000000-0000-4000-8000-000000000001',updatedAt:'2026-12-27T17:00:00',factionCount:2,
  ok:true,stale:false,factions:legacyRows,observationEvidence:{contract:'vault-board-v1',status:'held',nodeCount:2,totalCount:null,connectionComplete:false,reason:'schema-unavailable'}};
const inspected=overrides=>inspectLegacyBoard({presence:clone(rawPresence),board:clone(rawBoard),systemName:'Fixture',uniqueProviderId:true,pairUsable:true,retrievedAt:stamp,nowMs:Date.parse(asOf),independentDisagreement:false,...overrides});
const proof=inspected();
assert.equal(proof.eligible,true,JSON.stringify(proof.reasons));assert.equal(proof.newestRevisionRangeHours.max,16);
assert.equal(proof.newestRevisionRangeHours.min,1);
const estimated=()=>{const s=system();s.activeSnapshotSource='external';s.planningEvidence={sameTimeDisagreement:false,controllerObservedAt:null,observationAt:null,
  clockBasis:'legacy-materialized-revision',revisionAt:rawBoard.updatedAt,rowCountConsistent:false,newerOtherSource:false,estimateBoard:clone(proof)};return s;};
const advisory=evaluate([estimated()]);
const e=advisory.systems[0];assert.equal(e.status,'estimated',JSON.stringify(e.estimate));
assert.equal(e.observation.reportedAt,null);assert.equal(e.observation.clockBasis,'legacy-materialized-revision');
assert.equal(e.referenceTasks.length,0);assert.equal(e.estimate.action.amount,5);assert.equal(e.estimate.action.scope,'system-total-once');
assert.equal(e.estimate.publishable,false);assert.equal(e.estimate.calibrationEligible,false);assert.equal(e.estimate.tickConfirmed,false);
assert.equal(advisory.summary.estimated,1);assert.equal(advisory.summary.estimatedTasks,1);
assert.ok(e.blockedReasons.some(r=>r.code==='provider-observation-unqualified'));
const monitor=estimated();monitor.settings.targetMin=30;assert.equal(evaluate([monitor]).systems[0].estimate.decision,'monitor');
const restricted=(mutate,reason,overrides={})=>{const s=estimated();mutate(s);const r=evaluate([s],overrides).systems[0];
  assert.equal(r.status,'blocked',reason);assert.equal(r.estimate.action,null,reason);assert.ok(r.estimate.reasons.includes(reason),JSON.stringify(r.estimate.reasons));};
restricted(s=>s.settings.queueSelected=false,'estimate-owner-policy-disabled');
restricted(s=>s.settings.autoGenerateOrders=false,'estimate-owner-policy-disabled');
restricted(s=>s.settings.reactInfluence=false,'estimate-owner-policy-disabled');
restricted(s=>s.settings.controlPolicy='gain','estimate-control-campaign');
restricted(s=>s.freshnessCycle.phase='transition','estimate-hard-policy-or-evidence-gate');
restricted(s=>s.planningEvidence.sameTimeDisagreement=true,'estimate-hard-policy-or-evidence-gate');
restricted(s=>s.factions[1].pendingStates=['Election'],'estimate-retreat-expansion-or-conflict-risk');
restricted(s=>s.factions[0].pendingStates=['Retreat'],'estimate-retreat-expansion-or-conflict-risk');
restricted(s=>{s.factions[0].influence=49;s.factions[1].influence=51;s.settings.targetMin=60;s.settings.targetMax=65;},'estimate-parity-margin');
restricted(s=>{},'estimate-other-faction-floor',{authority:{...authority,strategies:{Fixture:[{faction:'Other',intent:'maintain',targetMin:69}]}}});
restricted(s=>{},'estimate-faction-intent-conflict',{authority:{...authority,strategies:{Fixture:[{faction:MONGREL,intent:'suppress'}]}}});
restricted(s=>{},'estimate-slider-or-state-intent-conflict',{authority:{...authority,sliders:{Fixture:[{faction:MONGREL,economyObjective:'lower'}]}}});
restricted(s=>{},'estimate-hard-policy-or-evidence-gate',{sourceStatus:{...sourceStatus,presenceSyncOk:false}});
const rawHeld=(alter,reason)=>{const inputs={presence:clone(rawPresence),board:clone(rawBoard),systemName:'Fixture',uniqueProviderId:true,pairUsable:true,
  retrievedAt:stamp,nowMs:Date.parse(asOf),independentDisagreement:false};alter(inputs);const r=inspectLegacyBoard(inputs);
  assert.equal(r.eligible,false,reason);assert.ok(r.reasons.includes(reason),JSON.stringify(r.reasons));};
rawHeld(v=>v.pairUsable=false,'estimate-retrieval-unqualified');
rawHeld(v=>v.retrievedAt='2026-12-26T19:00:00Z','estimate-retrieval-unqualified');
rawHeld(v=>v.uniqueProviderId=false,'estimate-identity-unqualified');
rawHeld(v=>v.board.stale=true,'estimate-source-row-unqualified');
rawHeld(v=>v.independentDisagreement=true,'estimate-independent-source-disagreement');
rawHeld(v=>v.presence.influence=35,'estimate-presence-board-disagreement');
rawHeld(v=>v.board.observationEvidence.reason='connection-incomplete','estimate-board-incomplete-or-disputed');
rawHeld(v=>v.board.observationEvidence.nodeCount=3,'estimate-board-incomplete-or-disputed');
rawHeld(v=>v.board.factions[0].activeStates=null,'estimate-invalid-faction-row');
rawHeld(v=>v.board.factions[0].updatedAt='2026-12-29T00:00:00Z','estimate-revision-unqualified');
const older=clone(rawBoard);older.updatedAt='2026-11-20T00:00:00';older.factions.forEach(f=>f.updatedAt=older.updatedAt);
const oldProof=inspected({board:older});assert.equal(oldProof.eligible,true);assert.equal(oldProof.revisionSignal,'old');
const weak=estimated();weak.planningEvidence.estimateBoard=oldProof;
const weaker=evaluate([weak]).systems[0];assert.equal(weaker.status,'estimated');
assert.equal(weaker.estimate.confidence,'very-limited');assert.equal(weaker.estimate.action.amount,2);
assert.equal(weaker.estimate.action.requiresCurrentBoardCheck,true);
assert.equal(weaker.observation.reportedAt,null);
assert.equal(weaker.referenceTasks.length,0);
const confirmed=estimated();confirmed.planningEvidence.clockBasis='vault-faction-observation';
assert.equal(evaluate([confirmed]).systems[0].estimate,null,'Do not downgrade an invalid qualified-source claim');
const manyEstimates=Array.from({length:291},(_,i)=>({...estimated(),name:'Estimated '+i}));
assert.equal(evaluate(manyEstimates).summary.estimatedTasks,291);
assert.deepEqual(evaluate(manyEstimates),evaluate([...manyEstimates].reverse()));
console.log('Legacy advisory: bounded support, monitor, 24+ negative cases, no fabricated observation, and 291-system deterministic aggregate.');

// Real endpoint: session verification + actual readers and board assembly.
// Only fetch and KV get are mocked; every write path is fatal.
const env={SESSION_SECRET:'test-only-strategic-planner-secret'};
let reads=[],writes=0,fetches=[],failKey=null,failFeed=false,snapshotSource='cloudflare-kv';
const wall=new Date();
const cycle=resolveSystemWorkCycle('Fixture',{defaults:{transitionMinutes:0}},{now:wall});
const reportTime=new Date(Math.max(Date.parse(cycle.cycleStartedAt),wall.getTime()-3000)).toISOString();
const liveRows=Array.from({length:43},(_,i)=>({name:'Fixture '+i,control:MONGREL,influence:30,present:true,formerPresence:false,ok:true,stale:false,source:sourceName,sourceUpdated:reportTime,systemReportedAt:reportTime}));
const factions=[{name:MONGREL,influence:30,state:'None',activeStates:[],pendingStates:[],recoveringStates:[],source:sourceName,updatedAt:reportTime},{name:'Other',influence:70,state:'None',activeStates:[],pendingStates:[],recoveringStates:[],source:sourceName,updatedAt:reportTime}];
const common={source:sourceName,faction:MONGREL,requestedSystems:43,successfulSystems:43,syncOk:true,generatedAt:reportTime};
const live={...common,systems:liveRows};
const boards={...common,systems:Object.fromEntries(liveRows.map((r,i)=>[r.name,{name:r.name,systemId:'00000000-0000-4000-8000-'+String(i).padStart(12,'0'),systemAddress:String(1000+i),factionsObservedAt:reportTime,observationEvidence:{contract:'vault-board-v1',status:'qualified',connectionComplete:true,nodeCount:2,totalCount:2},ok:true,stale:false,factionCount:2,updatedAt:reportTime,factions:clone(factions)}])),syncOk:true,generatedAt:reportTime,sourcePresenceGeneratedAt:reportTime};
const documents={
  'wolf-bgs-control-v1':{defaults:{transitionMinutes:0},systemDefaults:{targetMin:40,targetMax:50,controlPolicy:'none'},systemSettings:{'Fixture 42':{queueSelected:true}}},
  'wolf-bgs-rules-v1':{rules:{workload:{missionInfPerCmdr:33}},systemFactionStrategies:{}},
  'wolf-bgs-slider-objectives-v1':{systemSliderObjectives:{}},
  'wolf-bgs-economy-rules-v1':{settings:{}},
  'wolf-bgs-scout-snapshots-v1':{systems:{}},
};
env.DAILY_ORDERS={
  async get(k){reads.push(k);if(k===failKey)throw Error('synthetic read outage');return clone(documents[k]??null);},
  async put(){writes++;throw Error('unexpected write');},
  async delete(){writes++;throw Error('unexpected delete');},
};
const originalFetch=globalThis.fetch;
globalThis.fetch=async url=>{
  const path=new URL(url).pathname;fetches.push(path);
  if(failFeed)throw Error('synthetic feed outage');
  if(path==='/data/live-bgs.json')return Response.json(live,{headers:{'X-BGS-Snapshot-Source':snapshotSource}});
  if(path==='/data/live-bgs-boards.json')return Response.json(boards,{headers:{'X-BGS-Snapshot-Source':snapshotSource}});
  throw Error('unexpected network request '+path);
};
const cookie=async access=>'mongrels_session='+await createSession(env,{id:'fixture-owner',username:'fixture'},{access,membershipVerified:true});
const req=(token,method='GET',query='')=>new Request('https://test.invalid/api/operations/wolf-bgs-strategic-plan'+query,{method,headers:token?{Cookie:token}:{}});
try{
  const owner=await cookie('site_admin'), member=await cookie('member'), officer=await cookie('officer');
  assert.equal((await onRequest({request:req(),env})).status,401);
  for(const token of [member,officer,await cookie('no_access')])assert.equal((await onRequest({request:req(token),env})).status,403);
  for(const method of ['PUT','POST','PATCH','DELETE','OPTIONS','HEAD'])assert.equal((await onRequest({request:req(owner,method),env})).status,405);
  assert.deepEqual(reads,[]);assert.deepEqual(fetches,[]);
  const before=clone(documents);
  // Query parameters can neither select one rendered page nor override saved policy.
  const response=await onRequest({request:req(owner,'GET','?system=Fixture+0&limit=1&missionInfPerCmdr=99&draft=true&view=full'),env});
  assert.equal(response.status,200);
  assert.match(response.headers.get('cache-control'),/no-store/);
  assert.match(response.headers.get('vary'),/Cookie/i);
  const data=await response.json();
  assert.equal(data.publishable,false);assert.equal(data.savedPolicyEvidence.atomicRevision,false);
  assert.equal(data.summary.evaluated,43);
  const last=data.systems.find(r=>r.system==='Fixture 42');
  assert.equal(last.status,'review',JSON.stringify(last.blockedReasons));
  assert.ok(last.reviewReasons.some(r=>r.code==='controller-observation-unqualified'));
  assert.equal(last.observation.controllerObservedAt,null,'generic systemReportedAt is not a controller observation');
  assert.equal(last.referenceTasks[0].amount,33);
  assert.equal(last.policy.queueSelected,true);assert.deepEqual(documents,before);
  assert.equal(reads.length,5);assert.equal(new Set(reads).size,5);
  assert.deepEqual(fetches.sort(),['/data/live-bgs-boards.json','/data/live-bgs.json']);
  const compact=await (await onRequest({request:req(owner),env})).json();
  assert.equal(compact.view,'summary');assert.equal(compact.summary.evaluated,43);assert.deepEqual(compact.summary,data.summary);
  assert.equal(compact.systems.find(r=>r.system==='Fixture 42').referenceTaskCount,1);
  assert.ok(!Object.hasOwn(compact.systems[0],'board')&&!Object.hasOwn(compact.systems[0],'referenceTasks'));
  // Even if revision time looks recent, missing proof cannot qualify.
  const native=boards.systems['Fixture 42'];
  const savedProof=native.observationEvidence;delete native.observationEvidence;
  const unqualified=(await (await onRequest({request:req(owner),env})).json()).systems.find(r=>r.system==='Fixture 42');
  assert.ok(unqualified.blockedReasons.some(r=>r.code==='provider-observation-unqualified'));
  assert.equal(unqualified.observation.reportedAt,null);assert.equal(unqualified.referenceTaskCount,0);
  assert.equal(unqualified.status,'estimated',JSON.stringify(unqualified.estimate));
  assert.equal(unqualified.estimate.action.amount,5);
  assert.equal(unqualified.estimate.action.scope,'system-total-once');
  snapshotSource='bundled-fallback';
  const fallback=(await (await onRequest({request:req(owner),env})).json()).systems.find(r=>r.system==='Fixture 42');
  assert.equal(fallback.status,'blocked');assert.equal(fallback.estimate.action,null);assert.ok(fallback.estimate.reasons.includes('estimate-retrieval-unqualified'));
  snapshotSource='cloudflare-kv';
  const originalInfluence=native.factions[0].influence;native.factions[0].influence=34;native.factions[1].influence=66;
  const discrepancy=(await (await onRequest({request:req(owner),env})).json()).systems.find(r=>r.system==='Fixture 42');
  assert.equal(discrepancy.status,'blocked');assert.ok(discrepancy.estimate.reasons.includes('estimate-presence-board-disagreement'));
  native.factions[0].influence=originalInfluence;native.factions[1].influence=70;
  native.observationEvidence=savedProof;
  // A verified same-query address alone must not become a reference observation.
  const oldAddress=native.systemAddress,oldClock=native.factionsObservedAt;
  native.systemAddress=null;native.factionsObservedAt=null;
  native.observationEvidence={...savedProof,status:'held',reason:'observation-clock-unqualified'};
  native.identityEvidence={contract:'vault-board-identity-v1',status:'verified',systemId:native.systemId,name:native.name,systemAddress:oldAddress,nodeCount:2};
  const withIdentity=(await (await onRequest({request:req(owner),env})).json()).systems.find(r=>r.system==='Fixture 42');
  assert.equal(withIdentity.status,'estimated');assert.equal(withIdentity.referenceTaskCount,0);assert.equal(withIdentity.observation.reportedAt,null);
  native.identityEvidence.systemAddress=boards.systems['Fixture 0'].systemAddress;
  const colliding=(await (await onRequest({request:req(owner),env})).json()).systems;
  assert.equal(colliding.find(r=>r.system==='Fixture 42').status,'blocked');
  assert(colliding.find(r=>r.system==='Fixture 42').estimate.reasons.includes('estimate-identity-unqualified'));
  assert.equal(colliding.find(r=>r.system==='Fixture 0').referenceTaskCount,0);
  native.identityEvidence.systemAddress=1000;
  const invalidIdentity=(await (await onRequest({request:req(owner),env})).json()).systems.find(r=>r.system==='Fixture 42');
  assert.equal(invalidIdentity.status,'blocked');assert(invalidIdentity.estimate.reasons.includes('estimate-identity-unqualified'));
  delete native.identityEvidence;native.systemAddress=oldAddress;native.factionsObservedAt=oldClock;native.observationEvidence=savedProof;
  // Same-time, cross-source disagreement cannot become qualified work.
  documents['wolf-bgs-scout-snapshots-v1'].systems['Fixture 42']={system:'Fixture 42',systemFaction:{name:MONGREL},updatedAt:reportTime,factions:[{name:MONGREL,influence:35,state:'None'},{name:'Other',influence:65,state:'None'}]};
  const conflicting=await (await onRequest({request:req(owner),env})).json();
  const held=conflicting.systems.find(r=>r.system==='Fixture 42');
  assert.ok(held.blockedReasons.some(r=>r.code==='same-time-disagreement-or-unknown'));
  assert.equal(held.referenceTaskCount,0);
  const savedError=console.error;let expectedErrors=0;
  console.error=(...args)=>{if(String(args[0]).includes('read-only strategy evaluation unavailable'))expectedErrors++;else savedError(...args);};
  try{
  for(const k of Object.keys(documents)){
    failKey=k;assert.equal((await onRequest({request:req(owner),env})).status,503,'must not substitute defaults on saved input failure '+k);
  }
  failKey=null;failFeed=true;assert.equal((await onRequest({request:req(owner),env})).status,503);failFeed=false;
  const savedRules=documents['wolf-bgs-rules-v1'];
  documents['wolf-bgs-rules-v1']={rules:[]};
  assert.equal((await onRequest({request:req(owner),env})).status,503,'malformed saved rules fail closed');
  documents['wolf-bgs-rules-v1']=savedRules;
  assert.equal(expectedErrors,7);
  }finally{console.error=savedError;}
  assert.equal(writes,0);
}finally{globalThis.fetch=originalFetch;}
console.log('Owner-only route: 43 full-footprint records, five saved-document reads, two snapshot reads, zero writes; failed reads fail closed.');
