// Stage A1: full-footprint, saved-policy evaluation. No IO, no order schema,
// no write authority. The reference planner is a workload heuristic, not a
// forecast. All output is hypothetical, including the "reference" status.
import { estimateRoutineSupport } from './wolf-bgs-estimation.js';
import { MONGREL, referencePlan } from './wolf-bgs-reference-planner.js';

export const STRATEGIC_PLANNER_VERSION = 2;
const key = v => String(v ?? '').trim().toLowerCase().replace(/\s+/g,' ');
const order = (a,b) => a < b ? -1 : a > b ? 1 : 0;
const validPercent = n => typeof n==='number' && Number.isFinite(n) && n>=0 && n<=100;
const time = v => typeof v==='string' && /(?:Z|[+-]\d\d:\d\d)$/i.test(v) ? Date.parse(v) : NaN;
const states = (f,phase) => {
  const listKey=phase==='active'?'activeStates':phase==='pending'?'pendingStates':'recoveringStates';
  const textKey=phase==='active'?'state':phase;
  return [...new Set([...(Array.isArray(f?.[listKey])?f[listKey]:[]),...String(f?.[textKey]||'').split(',')]
    .map(key).filter(v=>v&&v!=='none'))].sort(order);
};
const conflictStates = new Set(['war','civil war','election']);
const taskKinds = new Set(['mission-inf','bounties','trade','exploration']);
const has = (o,k) => Object.hasOwn(o||{},k);

function policyForSystem(map,name,issues) {
  // Match the current saved lookup exactly. A case/spacing variant is not
  // permission to drop an owner override or silently select another one.
  const matches=Object.keys(map||{}).filter(n=>key(n)===key(name));
  if(matches.length>1 || (matches.length===1 && matches[0]!==name)) {
    issues.add('saved-policy-identity-ambiguous'); return undefined;
  }
  return has(map,name)?map[name]:undefined;
}

function mapRows(rows,boardKeys,issues) {
  const matched=new Map();
  for(const row of rows||[]) {
    const k=key(row?.faction);
    if(!k || matched.has(k))issues.add('saved-faction-identity-ambiguous');
    else if(!boardKeys.has(k))issues.add('saved-faction-not-on-board');
    else matched.set(k,row);
  }
  return matched;
}

function reason(code,detail={}) { return {code,...detail}; }

function assess(system,authority,nowMs,sourceStatus,duplicate) {
  const blockers=new Set(), review=new Set(), findings=[];
  const name=String(system?.name??'').trim(), source=system?.activeSnapshotSource;
  const settings=system?.settings||{}, factions=Array.isArray(system?.factions)?system.factions:[];
  const evidence=system?.planningEvidence||{}, external=source==='external';
  const observedAt=time(evidence.observationAt), newestAt=external?observedAt:time(system?.activeSnapshotNewestTime);
  const cycle=system?.freshnessCycle||{}, start=time(cycle.cycleStartedAt), end=time(cycle.cycleEndsAt);
  const controllerAt=time(system?.planningEvidence?.controllerObservedAt);
  const policy={
    queueSelected:settings.queueSelected===true, allowDailyOrders:settings.allowDailyOrders===true,
    autoGenerateOrders:settings.autoGenerateOrders===true, priority:settings.priority||'normal',
    controlPolicy:settings.controlPolicy||'maintain-existing', targetMin:settings.targetMin??null,
    targetMax:settings.targetMax??null, protectRetreat:settings.protectRetreat===true,
    avoidExpansion:settings.avoidExpansion===true, emergencyOverride:settings.emergencyOverride===true,
    reactRetreat:settings.reactRetreat===true, reactConflict:settings.reactConflict===true,
    reactExpansion:settings.reactExpansion===true, reactInfluence:settings.reactInfluence===true,
    reactStates:settings.reactStates===true,
    desiredStates:Array.isArray(settings.desiredStates)?[...settings.desiredStates]:[],
    avoidStates:Array.isArray(settings.avoidStates)?[...settings.avoidStates]:[],
  };
  if(!name||key(name)==='mandalore'||system?.lab===true||system?.synthetic===true) blockers.add('isolated-lab-or-invalid-system');
  if(duplicate)blockers.add('duplicate-system-identity');
  if(sourceStatus.presenceSyncOk!==true)blockers.add('footprint-source-not-qualified');
  if(!['scout','external'].includes(source))blockers.add('untrusted-board-source');
  if(system?.boardComplete!==true||system?.planningEvidence?.rowCountConsistent!==true)blockers.add('incomplete-board');
  if(!external&&(system?.boardMixedAge!==false || typeof system?.boardAgeSpreadHours!=='number' || system.boardAgeSpreadHours>=1))
    blockers.add('mixed-or-unqualified-board-age');
  if(external&&(system?.externalBoardOk!==true||sourceStatus.boardSyncOk!==true||sourceStatus.boardPairCoherent!==true))blockers.add('external-board-refresh-unverified');
  if(external&&evidence.clockBasis!=='vault-faction-observation'||source==='scout'&&evidence.clockBasis!=='direct-observation')blockers.add('provider-observation-unqualified');
  if(evidence.newerOtherSource===true)blockers.add('newer-source-review-required');
  if(system?.planningEvidence?.sameTimeDisagreement!==false)blockers.add('same-time-disagreement-or-unknown');
  if(!Number.isFinite(observedAt)||!Number.isFinite(newestAt)||newestAt<observedAt)blockers.add('invalid-report-time');
  if(observedAt>nowMs||newestAt>nowMs)blockers.add('future-report');
  if(!Number.isFinite(start)||!Number.isFinite(end)||start>end||!cycle.cycleId||nowMs<start||nowMs>=end) blockers.add('invalid-work-cycle');
  if(!external&&system?.dataCondition!=='current'||observedAt<start||newestAt>=end)blockers.add('stale-or-outside-work-cycle');
  if(cycle.phase==='transition')blockers.add('work-cycle-transition');
  if(!Number.isFinite(controllerAt)||controllerAt<start||controllerAt>nowMs)review.add('controller-observation-unqualified');
  if(!policy.allowDailyOrders)blockers.add('daily-orders-disabled');
  if(!policy.autoGenerateOrders)blockers.add('auto-generation-disabled');
  if(!policy.queueSelected)review.add('not-selected-for-routine-queue');

  const keys=new Set();
  let sum=0;
  for(const f of factions) {
    const k=key(f?.name);
    if(!k||keys.has(k))blockers.add('duplicate-or-invalid-faction');
    keys.add(k);
    if(!validPercent(f?.influence))blockers.add('invalid-influence');
    else sum+=f.influence;
    const t=time(f?.updatedAt);
    if(!external&&(!Number.isFinite(t)||t<start||t>nowMs||t<observedAt||t>newestAt))blockers.add('faction-report-time-unqualified');
  }
  // Existing normalized board marks completeness by valid row fields, not
  // necessarily total influence; do not plan against an obviously partial board.
  if(!factions.length||Math.abs(sum-100)>0.15)blockers.add('influence-total-not-normalized');
  if(!keys.has(key(MONGREL)))blockers.add('mongrel-presence-unverified');
  if(!keys.has(key(system?.control)))review.add('controller-not-on-board');

  const strategies=mapRows(policyForSystem(authority.strategies,name,blockers),keys,blockers);
  const sliders=mapRows(policyForSystem(authority.sliders,name,blockers),keys,blockers);
  const calibration=policyForSystem(authority.calibrations,name,blockers)||{};
  const board=factions.map(f=>{
    const strat=strategies.get(key(f.name))||{}, slider=sliders.get(key(f.name))||{}, own=key(f.name)===key(MONGREL);
    return {
      name:f.name,influence:f.influence,
      state:states(f,'active').join(', '),pending:states(f,'pending').join(', '),recovering:states(f,'recovering').join(', '),
      intent:strat.intent||'flexible',targetMin:(own?policy.targetMin:strat.targetMin)??null,
      targetMax:(own?policy.targetMax:strat.targetMax)??null,controlObjective:strat.controlObjective||'none',
      economy:slider.economyObjective||'ignore',security:slider.securityObjective||'ignore',
    };
  }).sort((a,b)=>(b.influence??-1)-(a.influence??-1)||a.name.localeCompare(b.name));

  let mins=0,maxs=0,allMax=true;
  for(const row of board) {
    const {targetMin:min,targetMax:max,influence:inf}=row;
    if((min!==null&&!validPercent(min))||(max!==null&&!validPercent(max))||(min!==null&&max!==null&&min>max))
      blockers.add('invalid-target-band');
    mins+=min??0;
    if(max===null)allMax=false; else maxs+=max;
    if(validPercent(inf)&&min!==null&&inf<min)findings.push(reason('below-target',{faction:row.name,points:Number((min-inf).toFixed(2))}));
    if(validPercent(inf)&&max!==null&&inf>max)findings.push(reason('above-target',{faction:row.name,points:Number((inf-max).toFixed(2))}));
    const active=row.state.split(', ').filter(Boolean), pending=row.pending.split(', ').filter(Boolean);
    if([...active,...pending].some(v=>conflictStates.has(v))) {
      findings.push(reason('conflict-phase',{faction:row.name,active:active.filter(v=>conflictStates.has(v)),pending:pending.filter(v=>conflictStates.has(v))}));
      blockers.add('conflict-specific-planner-required');
    }
    if(active.includes('retreat')||pending.includes('retreat')) {
      findings.push(reason('retreat-reported',{faction:row.name,phase:active.includes('retreat')?'active':'pending'}));
      review.add('retreat-phase-review');
    }
    if(validPercent(inf)&&inf<=authority.rules.safety.retreatWarning&&(row.intent==='protect-retreat'||(key(row.name)===key(MONGREL)&&policy.protectRetreat)))
      findings.push(reason('protected-retreat-risk',{faction:row.name,influence:inf}));
    if(row.intent==='allow-retreat'||row.intent==='suppress')review.add('redistribution-intent-review');
    if(row.economy==='lower'||row.security==='lower')review.add('negative-slider-work-disabled');
    if(row.controlObjective==='prefer-control'||row.controlObjective==='avoid-control')review.add('control-objective-review');
    if(key(row.name)===key(MONGREL)){
      if(active.includes('expansion')||pending.includes('expansion'))review.add('expansion-phase-review');
      if(policy.avoidExpansion&&validPercent(inf)&&inf>=authority.rules.safety.expansionWarning)review.add('expansion-risk-review');
      for(const wanted of policy.desiredStates)if(!active.includes(key(wanted)))findings.push(reason('desired-state-not-reported-active',{state:wanted,faction:row.name}));
      for(const unwanted of policy.avoidStates)if(active.includes(key(unwanted))||pending.includes(key(unwanted)))findings.push(reason('avoid-state-reported',{state:unwanted,faction:row.name}));
    }
  }
  if(mins>100.0001||(allMax&&maxs<99.9999))blockers.add('infeasible-whole-board-target-bands');
  if(policy.controlPolicy==='gain'||policy.controlPolicy==='allow-transfer')review.add('control-campaign-review');
  if(policy.desiredStates.length||policy.avoidStates.length)review.add('state-objective-review');
  if(system?.activeConflict||system?.pendingConflict)blockers.add('conflict-specific-planner-required');

  let referenceTasks=[],warnings=[],checks=[],math=[];
  if(!blockers.size){
    const raw=referencePlan({system:name,controllerName:system.control,priority:policy.priority,rules:authority.rules,calibration,board});
    warnings=raw.warnings; checks=raw.checks; math=raw.math;
    const byName=new Map(board.map(row=>[key(row.name),row]));
    for(const task of raw.tasks) {
      if(!taskKinds.has(task.kind)||!Number.isFinite(task.amount)||task.amount<=0||!byName.has(key(task.faction))){
        review.add('invalid-reference-task'); continue;
      }
      const target=byName.get(key(task.faction));
      // Explicit owner intent takes precedence over reference workload logic,
      // even when the legacy prototype offers an incompatible manual preview.
      if(['avoid-interaction','allow-retreat','suppress'].includes(target.intent)){
        review.add('positive-work-conflicts-with-faction-intent');continue;
      }
      if(task.kind==='mission-inf'&&!policy.reactInfluence)review.add('influence-reaction-disabled');
      if(task.kind!=='mission-inf'&&!policy.reactStates)review.add('state-reaction-disabled');
      if(task.assetNote)review.add('asset-ownership-or-service-unverified');
      if(task.kind==='bounties')review.add('voucher-eligibility-unverified');
      if(target.targetMax!==null&&target.influence>=target.targetMax)review.add('positive-work-at-target-ceiling');
      if(key(task.faction)!==key(system.control)&&policy.controlPolicy==='maintain-existing')review.add('control-margin-review');
      referenceTasks.push({
        referenceId:JSON.stringify([key(name),key(task.faction),task.kind]),
        faction:task.faction,kind:task.kind,amount:task.amount,
        unit:task.kind==='mission-inf'?'mission-inf-pips':'MCr',
        scope:'per-commander-starting-workload',
        optional:task.optional===true,tier:task.tier??null,reason:task.reason,
        stop:task.stop,preferences:task.preferences||[],assetNote:task.assetNote??null,
      });
    }
    if(warnings.length)review.add('reference-planner-warning');
    if(board.some(row=>row.intent==='protect-retreat'||row.pending.includes('retreat'))&&!policy.reactRetreat)review.add('retreat-reaction-disabled');
    // No task is an approved recommendation, even if the baseline finds a
    // positive workload. Stage C is responsible for policy and feasibility.
  }
  const estimate=estimateRoutineSupport({system,board,policy,blockers,authority});
  const status=estimate?.action||estimate?.decision==='monitor'?'estimated':blockers.size?'blocked':review.size?'review':referenceTasks.length?'reference':'no-work';
  return {
    system:name,identity:key(name),status,publishable:false,policy,
    observation:{source:source||null,reportedAt:evidence.observationAt||null,latestAt:external?evidence.observationAt||null:system?.activeSnapshotNewestTime||null,
      clockBasis:evidence.clockBasis||null,revisionAt:evidence.revisionAt||null,
      controller:system?.control||null,controllerObservedAt:system?.planningEvidence?.controllerObservedAt||null,
      cycleId:cycle.cycleId||null,estimatedTickAt:cycle.estimatedTickAt||null,cyclePhase:cycle.phase||null},
    blockedReasons:[...blockers].sort(order).map(code=>reason(code)),reviewReasons:[...review].sort(order).map(code=>reason(code)),
    findings,board,referenceTasks,estimate,warnings,checks,math,
  };
}

// Inputs are normalized, saved server values only. No caller-supplied draft,
// requested system list, browser selector or time-dependent global access.
export function evaluateWolfBgsFootprint({systems,authority,sourceStatus,asOf}) {
  const nowMs=time(asOf);
  if(!Array.isArray(systems)||!authority?.rules?.workload||!authority.rules.balancing||!authority.rules.safety||!authority.rules.economy||!sourceStatus||!Number.isFinite(nowMs))throw new TypeError('Missing authoritative evaluation inputs');
  const counts=new Map();
  for(const s of systems)counts.set(key(s?.name),(counts.get(key(s?.name))||0)+1);
  const results=systems.map(s=>assess(s,authority,nowMs,sourceStatus,counts.get(key(s?.name))>1))
    .sort((a,b)=>order(a.identity,b.identity)||order(a.system,b.system));
  const summary={evaluated:results.length,blocked:0,review:0,reference:0,estimated:0,'no-work':0,referenceTasks:0,estimatedTasks:0};
  for(const result of results){summary[result.status]++;summary.referenceTasks+=result.referenceTasks.length;summary.estimatedTasks+=Number(!!result.estimate?.action);}
  return {version:STRATEGIC_PLANNER_VERSION,mode:'read-only-reference',publishable:false,asOf,sourceStatus,summary,systems:results};
}
