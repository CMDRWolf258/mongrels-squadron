// Pragmatic advisory lane. Neither estimates nor materialized revision clocks
// are observations, causal calibration, forecasts, orders or authority.
import { EVIDENCE_SOURCE, evidenceClock, validProviderId } from './bgs-evidence.js';
import { MONGREL } from './wolf-bgs-reference-planner.js';

const HOUR=3600000;
const key=v=>String(v??'').trim().toLowerCase().replace(/\s+/g,' ');
const pct=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=100;
const label=v=>typeof v==='string'&&v.trim()&&v.trim().length<=120&&!/[\u0000-\u001f\u007f]/.test(v);
const stateKeys=v=>Array.isArray(v)&&v.length<=32&&v.every(label)?[...new Set(v.map(key).filter(x=>x!=='none'))].sort():null;
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const KNOWN_LEGACY=new Set(['schema-unavailable','schema-partial','observation-clock-unqualified','address-not-exact']);
const RELAXABLE=new Set(['incomplete-board','provider-observation-unqualified','invalid-report-time']);
export const ESTIMATE_RULES=Object.freeze({maxRetrievalHours:6,maxRevisionSignalHours:72,unknownOffsetHours:14,
  targetMarginPP:3,parityMarginPP:5,probeFraction:0.2,maxSystemPips:5,weakProbeFraction:0.1,maxWeakSystemPips:2});

// For an unknown zone, calculate an interval of *possible revision times*,
// using wall-clock arithmetic and a generous ±14-hour offset envelope.
// This never changes the raw label or supplies an observation timestamp.
function revisionBounds(raw){
  const parsed=evidenceClock(raw);
  if(!parsed)return null;
  if(parsed.utc)return [parsed.ms,parsed.ms];
  const wall=Date.parse(parsed.key.slice('unknown:'.length)+'Z');
  if(!Number.isFinite(wall))return null;
  const span=ESTIMATE_RULES.unknownOffsetHours*HOUR;
  return [wall-span,wall+span];
}

export function inspectLegacyBoard({presence,board,systemName,uniqueProviderId,pairUsable,retrievedAt,nowMs,independentDisagreement}){
  const reasons=new Set(),pClock=evidenceClock(retrievedAt);
  if(pairUsable!==true||!pClock?.utc||!Number.isFinite(nowMs)||pClock.ms>nowMs||
    nowMs-pClock.ms>ESTIMATE_RULES.maxRetrievalHours*HOUR)reasons.add('estimate-retrieval-unqualified');
  if(!presence||!board||key(presence.name)!==key(systemName)||key(board.name)!==key(systemName)||
    !validProviderId(board?.systemId)||uniqueProviderId!==true||key(systemName)==='mandalore'||
    presence?.lab===true||board?.lab===true||presence?.synthetic===true||board?.synthetic===true)
    reasons.add('estimate-identity-unqualified');
  if(presence?.source!==EVIDENCE_SOURCE||presence?.present!==true||presence?.formerPresence!==false||presence?.ok!==true||presence?.stale!==false||
    board?.ok!==true||board?.stale!==false)reasons.add('estimate-source-row-unqualified');
  if(independentDisagreement===true)reasons.add('estimate-independent-source-disagreement');
  const rows=Array.isArray(board?.factions)?board.factions:[],proof=board?.observationEvidence;
  const complete=proof?.contract==='vault-board-v1'&&proof.connectionComplete===true&&proof.nodeCount===rows.length&&proof.totalCount===rows.length;
  const plausibleLegacy=!proof||proof.contract==='vault-board-v1'&&proof.status==='held'&&KNOWN_LEGACY.has(proof.reason);
  if(!plausibleLegacy||rows.length<2||rows.length>12||board?.factionCount!==rows.length||rows.length===12&&!complete||
    proof&&(!Number.isInteger(proof.nodeCount)||proof.nodeCount!==rows.length||proof.totalCount!=null&&proof.totalCount!==rows.length||proof.reason==='schema-partial'&&!complete))
    reasons.add('estimate-board-incomplete-or-disputed');
  const seen=new Set(),bounds=[],states=[];
  if(!revisionBounds(board?.updatedAt))reasons.add('estimate-revision-unqualified');
  for(const f of rows){
    const n=key(f?.name),active=stateKeys(f?.activeStates),pending=stateKeys(f?.pendingStates),recovering=stateKeys(f?.recoveringStates),
      textStates=typeof f?.state==='string'&&f.state.length<=400?stateKeys(f.state.split(',').map(x=>x.trim()).filter(Boolean)):null;
    if(!label(f?.name)||seen.has(n)||!pct(f?.influence)||f?.source!==EVIDENCE_SOURCE||!active||!pending||!recovering||!textStates||!same(active,textStates))
      reasons.add('estimate-invalid-faction-row');
    seen.add(n);
    const b=revisionBounds(f?.updatedAt);
    if(!b||pClock?.utc&&b[0]>pClock.ms)reasons.add('estimate-revision-unqualified');
    else bounds.push(b);
    states.push(f?.influence);
  }
  if(states.some(v=>!pct(v))||Math.abs(states.reduce((a,b)=>a+b,0)-100)>0.15)
    reasons.add('estimate-board-not-normalized');
  const own=rows.find(f=>key(f?.name)===key(MONGREL));
  if(!own||!pct(presence?.influence)||!pct(own?.influence)||Math.abs(presence.influence-own.influence)>0.15)
    reasons.add('estimate-presence-board-disagreement');
  if(!label(presence?.control)||!seen.has(key(presence.control)))reasons.add('estimate-controller-unavailable');
  let newestRevisionRangeHours=null,revisionSignal='unknown';
  if(pClock?.utc&&bounds.length===rows.length&&bounds.length>0&&Number.isFinite(nowMs)){
    const earliest=Math.max(...bounds.map(b=>b[0])),latest=Math.min(pClock.ms,Math.max(...bounds.map(b=>b[1])));
    if(earliest<=latest){
      newestRevisionRangeHours={min:Math.max(0,Math.floor((nowMs-latest)/HOUR)),max:Math.max(0,Math.ceil((nowMs-earliest)/HOUR))};
      revisionSignal=newestRevisionRangeHours.max<=ESTIMATE_RULES.maxRevisionSignalHours?'recent':'old';
    }else reasons.add('estimate-revision-unqualified');
  }else reasons.add('estimate-revision-unqualified');
  return {eligible:reasons.size===0,reasons:[...reasons].sort(),retrievedAt:pClock?.utc||null,
    completeness:complete?'connection-count-verified':'likely-complete-sum-and-roster',
    newestRevisionRangeHours,revisionSignal,reportedController:presence?.control||null,reportedInfluence:own?.influence??null};
}

const sensitive=new Set(['war','civil war','election','retreat','expansion']);
const phases=s=>String(s||'').split(',').map(key);
const contradictoryIntent=new Set(['avoid-interaction','allow-retreat','suppress']);
export function estimateRoutineSupport({system,board,policy,blockers,authority}){
  // Other unqualified source types/verified-but-stale observations are NOT
  // silently downgraded into a legacy estimate.
  const evidence=system?.planningEvidence;
  if(system?.activeSnapshotSource!=='external'||evidence?.clockBasis!=='legacy-materialized-revision')return null;
  const proof=evidence.estimateBoard;
  const reasons=new Set(proof?.reasons||['estimate-retrieval-unqualified']);
  if(proof?.eligible!==true&&reasons.size===0)reasons.add('estimate-retrieval-unqualified');
  if([...blockers].some(x=>!RELAXABLE.has(x)))reasons.add('estimate-hard-policy-or-evidence-gate');
  if(system?.boardComplete!==true||evidence?.newerOtherSource===true||evidence?.sameTimeDisagreement!==false)
    reasons.add('estimate-hard-policy-or-evidence-gate');
  if(!policy.queueSelected||!policy.allowDailyOrders||!policy.autoGenerateOrders||!policy.reactInfluence)
    reasons.add('estimate-owner-policy-disabled');
  const own=board.find(row=>key(row.name)===key(MONGREL)),others=board.filter(row=>key(row.name)!==key(MONGREL));
  const guard=ESTIMATE_RULES.targetMarginPP,parity=ESTIMATE_RULES.parityMarginPP;
  const retreat=Number(authority.rules.safety?.retreatWarning??5),expansion=Number(authority.rules.safety?.expansionWarning??67);
  if(!Number.isFinite(retreat)||retreat<0||retreat>100||!Number.isFinite(expansion)||expansion<=retreat||expansion>100)
    reasons.add('estimate-invalid-safety-rules');
  if(!own||!pct(own.influence)||!pct(policy.targetMin)||!pct(policy.targetMax)||policy.targetMax<policy.targetMin||
    policy.targetMin-own.influence<guard||policy.targetMax-own.influence<guard)
    reasons.add('estimate-no-clear-target-deficit');
  if(!['none','maintain-existing'].includes(policy.controlPolicy)||!proof?.reportedController||
    key(proof.reportedController)!==key(system.control)||!board.some(r=>key(r.name)===key(proof.reportedController))||
    board.some(r=>r.controlObjective!=='none'))reasons.add('estimate-control-campaign');
  if(!own||contradictoryIntent.has(own.intent)||others.some(r=>contradictoryIntent.has(r.intent)||r.intent==='support'&&r.targetMin===null))
    reasons.add('estimate-faction-intent-conflict');
  if(board.some(r=>[...phases(r.state),...phases(r.pending)].some(s=>sensitive.has(s)))||
    system.activeConflict||system.pendingConflict||board.some(r=>!pct(r.influence)||r.influence<=retreat+guard)||
    own&&own.influence>=expansion-guard)reasons.add('estimate-retreat-expansion-or-conflict-risk');
  if(own&&others.some(r=>Math.abs(r.influence-own.influence)<parity))
    reasons.add('estimate-parity-margin');
  if(others.some(r=>r.targetMin!==null&&(!pct(r.targetMin)||r.influence-r.targetMin<guard)))
    reasons.add('estimate-other-faction-floor');
  if(own&&([own.economy,own.security].some(v=>v==='lower'||v==='hold')||
    [...phases(own.state),...phases(own.pending)].some(v=>policy.avoidStates.map(key).includes(v))))
    reasons.add('estimate-slider-or-state-intent-conflict');
  const weak=proof?.revisionSignal==='old';
  if(proof?.revisionSignal!=='recent'&&!weak)reasons.add('estimate-revision-unqualified');
  const normal=Number(authority.rules.workload.missionInfPerCmdr);
  const amount=weak?Math.min(ESTIMATE_RULES.maxWeakSystemPips,Math.floor(normal*ESTIMATE_RULES.weakProbeFraction)):
    Math.min(ESTIMATE_RULES.maxSystemPips,Math.floor(normal*ESTIMATE_RULES.probeFraction));
  if(!Number.isFinite(normal)||amount<1)reasons.add('estimate-workload-unavailable');
  const action=reasons.size===0?{kind:'mission-inf',faction:MONGREL,amount,unit:'mission-inf-pips',scope:'system-total-once',requiresCurrentBoardCheck:true,
    rationale:weak?'Older materialized revision; if an in-game check still shows the reported shortfall and safety margins, consider a micro-workload.':'Reported Mongrel influence is materially below the saved floor; bounded support rather than a normal per-commander allocation.',
    stop:'Confirm the current in-game board, target deficit, faction floors, parity, absence of retreat/expansion/conflict and mission faction before acting. Deduct work already done this cycle; do not repeat without new information.'}:null;
  const monitor=reasons.size===1&&reasons.has('estimate-no-clear-target-deficit')&&own&&pct(policy.targetMin)&&pct(policy.targetMax)&&
    policy.targetMin<=policy.targetMax&&own.influence>=policy.targetMin-guard&&own.influence<=policy.targetMax;
  return {basis:'legacy-materialized-board',confidence:weak?'very-limited':'limited',revisionSignal:proof?.revisionSignal||'unknown',decision:action?'limited-support':monitor?'monitor':'recon-or-hold',action,
    retrievedAt:proof?.retrievedAt||null,completeness:proof?.completeness||null,newestRevisionRangeHours:proof?.newestRevisionRangeHours||null,
    reasons:[...reasons].sort(),publishable:false,calibrationEligible:false,tickConfirmed:false};
}
