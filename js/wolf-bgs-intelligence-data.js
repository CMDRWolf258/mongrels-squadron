/* Pure, bounded dashboard projections. Integrity hashes detect file corruption,
   not source authenticity. No network, storage, or game/order authority. */
(function(root){
  'use strict';
  const MiB=1024*1024,MAX_FILE=2*MiB,MAX_QUERIES=12,MAX_GROUPS=2000;
  const planned=Object.freeze({history:512*MiB,activity:128*MiB,reporting:13*MiB,allowance:16*MiB});
  const fail=x=>{throw new Error('intelligence-'+x)};
  const plain=x=>x&&typeof x==='object'&&!Array.isArray(x);
  const exact=(x,keys)=>plain(x)&&Object.keys(x).sort().join(',')===keys;
  const str=(x,max=140)=>typeof x==='string'&&x.trim()===x&&x.length>0&&x.length<=max&&!/[\u0000-\u001f\u007f]/.test(x);
  const n=x=>Number.isSafeInteger(x)&&x>=0;
  const digestString=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
  const uuid=x=>typeof x==='string'&&/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(x);
  const address=x=>typeof x==='string'&&/^[1-9][0-9]{0,19}$/.test(x)&&BigInt(x)<=18446744073709551615n;
  const pct=x=>typeof x==='number'&&Number.isFinite(x)&&x>=0&&x<=100;
  const norm=x=>x.trim().toLowerCase().replace(/\s+/g,' ');
  const clock=x=>{
    if(typeof x!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$/.test(x)||!Number.isFinite(Date.parse(x)))return null;
    const ms=Date.parse(x),iso=new Date(ms).toISOString();
    return iso.slice(0,-1)===x.slice(0,-4)?ms:null;
  };
  const time=x=>{
    if(typeof x!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3}|\.\d{6})?Z$/.test(x)||!Number.isFinite(Date.parse(x)))return null;
    const ms=Date.parse(x),expected=x.length===20?x.slice(0,-1)+'.000Z':x.length===27?x.slice(0,-4)+'Z':x;
    return new Date(ms).toISOString()===expected?ms:null;
  };
  const timeOrNull=x=>x===null||time(x)!==null;
  const reasons=x=>Array.isArray(x)&&x.length<=32&&x.every(v=>str(v,120));
  const stateNames=x=>Array.isArray(x)&&x.length<=32&&x.every(v=>str(v,80));
  const kinds={'mission-inf':'pips','trade-profit':'credits','trade-result':'credits','bounties-redeemed':'credits','combat-bonds-redeemed':'credits','exploration-sale':'credits','combat-award':'credits'};
  const statuses=['reported','review','unassigned','excluded','informational','identity-review','historical-roster-review'];
  const grades=['qualified-observation-window','retrieval-window-only','repeated-materialized-report'];
  async function hash(v){
    const data=new TextEncoder().encode(JSON.stringify(v));
    const value=await root.crypto.subtle.digest('SHA-256',data);
    return Array.from(new Uint8Array(value),v=>v.toString(16).padStart(2,'0')).join('');
  }
  async function validateOutcome(o){
    if(!exact(o,'activity,automaticOrdersAuthorized,boundary,calibrationEligible,differences,endpoints,from,grade,mode,previewHash,system,systemAddress,systemId,tickConfirmed,to,uncertainty,version')
      ||o.version!==1||!uuid(o.systemId)||!str(o.system)||!address(o.systemAddress)||!grades.includes(o.grade)||!['live','archive'].includes(o.mode)
      ||clock(o.from)===null||clock(o.to)===null||o.to<=o.from||clock(o.to)-clock(o.from)>48*3600000||o.boundary!=='event time (start, end]'
      ||o.tickConfirmed!==false||o.calibrationEligible!==false||o.automaticOrdersAuthorized!==false||!digestString(o.previewHash)
      ||!reasons(o.uncertainty)||!o.uncertainty.includes('activity-coverage-unverified')||!o.uncertainty.includes('no-causal-attribution')
      ||!Array.isArray(o.endpoints)||o.endpoints.length!==2||!Array.isArray(o.differences)||!o.differences.length||o.differences.length>12)fail('outcome-format');
    for(const e of o.endpoints)if(!exact(e,'captureId,clockBasis,generatedAt,reasons,receivedAt,reportId,reportedClock,status')||!digestString(e.captureId)||!digestString(e.reportId)||clock(e.generatedAt)===null||clock(e.receivedAt)===null
      ||e.receivedAt<e.generatedAt||!str(e.reportedClock,40)||!['vault-faction-observation','legacy-materialized-revision'].includes(e.clockBasis)||!['admitted','held','repeated'].includes(e.status)||!reasons(e.reasons))fail('endpoint-format');
    const [a,b]=o.endpoints;
    if(a.captureId===b.captureId||a.generatedAt>=b.generatedAt||(o.grade==='repeated-materialized-report')!==(a.reportId===b.reportId)||
      (o.grade==='qualified-observation-window'&&(o.mode!=='live'||o.endpoints.some(e=>e.clockBasis!=='vault-faction-observation'||e.reasons.length||e.status==='held')))||
      (o.grade!=='qualified-observation-window'&&(o.from!==a.generatedAt||o.to!==b.generatedAt)))fail('endpoint-window');
    const factions=new Map();
    for(const d of o.differences){
      if(!exact(d,'endInfluence,endStates,faction,percentagePoints,startInfluence,startStates')||!str(d.faction,140)||factions.has(norm(d.faction))||
        !pct(d.startInfluence)||!pct(d.endInfluence)||!Number.isFinite(d.percentagePoints)||Math.abs(d.percentagePoints-(d.endInfluence-d.startInfluence))>0.0000011||
        !stateNames(d.startStates)||!stateNames(d.endStates))fail('faction-format');
      factions.set(norm(d.faction),d.faction);
    }
    for(const k of ['startInfluence','endInfluence'])if(Math.abs(o.differences.reduce((s,d)=>s+d[k],0)-100)>0.1500001)fail('faction-total');
    if(o.grade==='repeated-materialized-report'&&o.differences.some(d=>d.startInfluence!==d.endInfluence||JSON.stringify(d.startStates)!==JSON.stringify(d.endStates)))fail('repeated-mismatch');
    const v=o.activity;
    if(!exact(v,'coverage,groups,historicalRoster,noReportedWorkIsNotZeroActivity,undatedRowsAllSystems,unlocatedComponentsAllSystems,withdrawnInWindowAllSystems')||v.coverage!=='unverified'||v.noReportedWorkIsNotZeroActivity!==true||
      v.historicalRoster!=='matching-endpoint-names-only-not-continuous-proof'||![v.undatedRowsAllSystems,v.unlocatedComponentsAllSystems,v.withdrawnInWindowAllSystems].every(n)||
      !Array.isArray(v.groups)||v.groups.length>MAX_GROUPS)fail('activity-format');
    const seen=new Set();
    for(const g of v.groups){
      if(!exact(g,'amount,components,faction,kind,sourceGrade,status,unit')||!Object.hasOwn(kinds,g.kind)||g.unit!==kinds[g.kind]||
        !['scout-provisional','reconciled-source'].includes(g.sourceGrade)||!statuses.includes(g.status)||!n(g.components)||g.components<1||g.components>6400000||
        (g.faction!==null&&(!str(g.faction)||factions.get(norm(g.faction))!==g.faction))||
        (g.status==='reported'?(!g.faction||typeof g.amount!=='string'||!/^[1-9][0-9]{0,24}$/.test(g.amount)):g.amount!==null))fail('activity-group-format');
      const key=JSON.stringify([g.faction,g.kind,g.unit,g.sourceGrade,g.status]);if(seen.has(key))fail('duplicate-group');seen.add(key);
    }
    const {previewHash,...payload}=o;if(await hash(payload)!==previewHash)fail('outcome-hash');
    return o;
  }
  function measure(x){return exact(x,'activityBytes,historyBytes')&&n(x.activityBytes)&&n(x.historyBytes)&&x.activityBytes<128*MiB&&x.historyBytes<=2*1024*MiB;}
  const healthSlot=x=>exact(x,'acknowledged,databaseBytes,drained,gap,inFlight,lastConfirmedAt,lastContactAt,lastDeliveryAt,lastEventAt,lastFailureAt,lastFailureReason,pendingBatches,pendingBytes,phase,slot,stagedThrough')&&
    [1,2,3].includes(x.slot)&&['reserved','active','paused'].includes(x.phase)&&typeof x.gap==='boolean'&&typeof x.inFlight==='boolean'&&
    [x.lastConfirmedAt,x.lastContactAt,x.lastDeliveryAt,x.lastEventAt,x.lastFailureAt].every(timeOrNull)&&(x.lastFailureReason===null||str(x.lastFailureReason,120))&&
    ([x.acknowledged,x.stagedThrough,x.pendingBatches,x.pendingBytes,x.databaseBytes].every(v=>v===null) ? x.drained===null:
      [x.acknowledged,x.stagedThrough,x.pendingBatches,x.pendingBytes,x.databaseBytes].every(n)&&x.pendingBatches===x.stagedThrough-x.acknowledged&&x.pendingBatches<=16&&x.pendingBytes<=MiB&&x.databaseBytes<4*MiB&&x.drained===(x.pendingBatches===0)&&x.phase!=='reserved');
  function validateReporting(r){
    if(r===null)return true;
    return exact(r,'capturedAt,directoryBytes,slots')&&time(r.capturedAt)!==null&&n(r.directoryBytes)&&r.directoryBytes<MiB&&Array.isArray(r.slots)&&r.slots.length<=3&&
      r.slots.every(healthSlot)&&new Set(r.slots.map(x=>x.slot)).size===r.slots.length;
  }
  // Operator adapter: copy only sanitized, relevant fields; never member ID,
  // owner HMAC, token, receipt hash, raw event, or source secret.
  function projectReporting(snapshot){
    if(!plain(snapshot)||time(snapshot.capturedAt)===null||!plain(snapshot.result))fail('reporting-snapshot-format');
    const r=snapshot.result,slots=[];
    if(r.calibrationEligible!==false||r.tickConfirmed!==false||r.productionAuthorized!==false||r.maxSlots!==3||
      !Array.isArray(r.owners)||r.owners.length!==r.allocatedSlots||r.owners.length>3||!n(r.directoryDatabaseBytes))fail('reporting-snapshot-format');
    const ownerKeys=new Set();
    for(const o of r.owners){
      if(!digestString(o.ownerKey)||ownerKeys.has(o.ownerKey)||o.coverageComplete!==false||typeof o.gapUnresolved!=='boolean'||!Object.hasOwn(o,'inFlight')||o.interruptedAttempt!==true&&o.interruptedAttempt!==false)fail('reporting-owner-format');
      ownerKeys.add(o.ownerKey);
      // A normal /status read returns detailed source status for only one
      // requested owner. Do not impute zero for every other owner.
      const source=r.source?.ownerKey===o.ownerKey?r.source:null;
      const sourceOk=source?.initialized===true&&source.coverageComplete===false;
      slots.push({slot:o.slot,phase:o.phase,gap:o.gapUnresolved,inFlight:o.inFlight!==null,
        lastContactAt:o.lastContactAt,lastConfirmedAt:o.lastConfirmedAt,lastEventAt:o.lastEventAt,lastDeliveryAt:o.lastDeliveryAt,
        lastFailureAt:o.lastFailure?.at??null,lastFailureReason:o.lastFailure?.reason??null,
        pendingBatches:sourceOk?source.pendingBatches:null,pendingBytes:sourceOk?source.pendingBytes:null,
        acknowledged:sourceOk?source.acknowledged:null,stagedThrough:sourceOk?source.stagedThrough:null,
        drained:sourceOk?source.drained:null,databaseBytes:sourceOk?source.databaseBytes:null});
    }
    const out={capturedAt:snapshot.capturedAt,directoryBytes:r.directoryDatabaseBytes,slots:slots.sort((a,b)=>a.slot-b.slot)};
    if(!validateReporting(out))fail('reporting-snapshot-format');
    return out;
  }
  async function validatePacket(p){
    if(!exact(p,'createdAt,holds,kind,measurements,outcomes,packetHash,reporting,schemaVersion,scope')||p.schemaVersion!==1||p.kind!=='mongrel-bgs-intelligence-file'||p.scope!=='operator-local-files-not-live'||
      time(p.createdAt)===null||!digestString(p.packetHash)||!measure(p.measurements)||!validateReporting(p.reporting)||!Array.isArray(p.outcomes)||!Array.isArray(p.holds)||
      p.outcomes.length+p.holds.length>MAX_QUERIES||p.outcomes.length+p.holds.length<1)fail('packet-format');
    for(const h of p.holds)if(!exact(h,'fromCaptureId,reason,systemId,toCaptureId')||!uuid(h.systemId)||!digestString(h.fromCaptureId)||!digestString(h.toCaptureId)||!str(h.reason,120))fail('hold-format');
    const {packetHash,...payload}=p;if(await hash(payload)!==packetHash)fail('packet-hash');
    const unique=new Set();
    for(const o of p.outcomes){await validateOutcome(o);const key=[o.systemId,...o.endpoints.map(e=>e.captureId)].join('/');if(unique.has(key))fail('duplicate-outcome');unique.add(key);}
    return p;
  }
  async function parseFile(raw){
    if(typeof raw!=='string'||new TextEncoder().encode(raw).length>MAX_FILE)fail('file-size');
    let p;try{p=JSON.parse(raw);}catch{fail('file-json');}
    if(p?.kind==='mongrel-bgs-intelligence-file')return validatePacket(p);
    await validateOutcome(p);
    return {kind:'standalone-outcome',createdAt:null,outcomes:[p],holds:[],measurements:null,reporting:null};
  }
  // Selection is by actual preserved retrieval timestamps. Never interpolate
  // missing samples or turn a singleton into a zero-change observation.
  function archiveWindow(points,start,end){
    if(!Array.isArray(points)||!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start>end)return [];
    return points.filter(p=>Number.isSafeInteger(p.time)&&p.time>=start&&p.time<=end);
  }
  function activityRows(outcome,faction=undefined,status='all'){
    return outcome.activity.groups.filter(g=>(faction===undefined||g.faction===faction)&&
      (status==='all'||(status==='held'?g.status!=='reported':g.status==='reported')));
  }
  root.WolfBgsIntelligenceData=Object.freeze({MAX_FILE,MAX_QUERIES,planned,hash,validateOutcome,validatePacket,projectReporting,parseFile,archiveWindow,activityRows});
})(typeof window!=='undefined'?window:globalThis);
