/* Explicitly requested, saved-policy strategic diagnostic. No native preview
   mutation, queue integration, storage, polling or automatic card opening. */
(() => {
  'use strict';
  const root=document.querySelector('[data-wolf-private]');
  const panel=root?.querySelector('[data-wolf-assessment]');
  if(!panel)return;
  const get=name=>panel.querySelector('[data-wa-'+name+']');
  const run=get('run'),status=get('status'),result=get('result'),stats=get('stats'),rows=get('rows');
  const search=get('search'),priority=get('priority'),sort=get('sort'),prev=get('prev'),next=get('next');
  const detail=get('detail'),open=get('open'),compare=get('compare'),full=get('full'),comparison=get('comparison');
  const heading=get('detail-heading'),inspector=get('inspector'),actions=get('detail-actions');
  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const key=value=>String(value??'').trim().toLowerCase().replace(/\s+/g,' ');
  const list=v=>Array.isArray(v)?v:[];
  const time=v=>typeof v==='string'&&/(?:Z|[+-]\d\d:\d\d)$/i.test(v)?Date.parse(v):NaN;
  const stamp=v=>Number.isFinite(time(v))?new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeStyle:'short',timeZoneName:undefined}).format(time(v)):'Unknown';
  const label={blocked:'Blocked',review:'Review',estimated:'Estimated',reference:'Reference','no-work':'No work'};
  const meanings={blocked:'No reference workload; one or more qualification or policy gates held.',
    review:'Review required; any reference workload is hypothetical.',
    estimated:'Operational estimate only; not verified observations, calibrated predictions or approved orders.',
    reference:'Base reference workload found on qualified evidence. Not approved.',
    'no-work':'No base workload found; this does not establish strategic safety.'};
  const reasonNames={
    'estimate-retrieval-unqualified':'Current coherent published retrieval not verified',
    'estimate-identity-unqualified':'System identity ambiguous or unverified',
    'estimate-source-row-unqualified':'Source row unavailable or retained after failure',
    'estimate-independent-source-disagreement':'Recent direct report disagrees with provider board',
    'estimate-board-incomplete-or-disputed':'Board incomplete, capped or disputed',
    'estimate-invalid-faction-row':'Invalid or duplicate faction record',
    'estimate-revision-unqualified':'Revision time missing, malformed or implausibly future',
    'estimate-board-not-normalized':'Faction influence sum not normalized',
    'estimate-presence-board-disagreement':'Mongrel presence and full board disagree',
    'estimate-controller-unavailable':'Reported controller absent from faction roster',
    'estimate-revision-signal-old':'No sufficiently recent materialized change signal',
    'estimate-hard-policy-or-evidence-gate':'Non-relaxable reference or policy gate persists',
    'estimate-owner-policy-disabled':'Saved selector or influence-work policy is disabled',
    'estimate-invalid-safety-rules':'Safety thresholds invalid',
    'estimate-no-clear-target-deficit':'No sufficiently clear influence shortfall',
    'estimate-control-campaign':'Controller claim or control campaign requires review',
    'estimate-faction-intent-conflict':'Faction strategy conflicts with small positive support',
    'estimate-retreat-expansion-or-conflict-risk':'Retreat, expansion or conflict risk requires review',
    'estimate-parity-margin':'Faction influence too close to parity',
    'estimate-other-faction-floor':'Other faction too close to its configured floor',
    'estimate-slider-or-state-intent-conflict':'Slider or state policy requires review',
    'estimate-workload-unavailable':'No positive bounded workload configured',
    'auto-generation-disabled':'Saved auto-generation disabled',
    'daily-orders-disabled':'Saved Daily Orders disabled',
    'conflict-specific-planner-required':'Conflict-specific planner required',
    'duplicate-or-invalid-faction':'Duplicate or invalid faction',
    'duplicate-system-identity':'Duplicate system identity',
    'provider-observation-unqualified':'Provider observation clock not qualified',
    'newer-source-review-required':'Newer trusted source requires review',
    'external-board-refresh-unverified':'External board refresh unverified',
    'faction-report-time-unqualified':'Faction report time unqualified',
    'footprint-source-not-qualified':'Presence feed not qualified',
    'future-report':'Future-dated observation',
    'incomplete-board':'Incomplete or inconsistent faction board',
    'infeasible-whole-board-target-bands':'Whole-board target bands infeasible',
    'influence-total-not-normalized':'Influence total not normalized',
    'invalid-influence':'Invalid influence value',
    'invalid-report-time':'Invalid observation time',
    'invalid-target-band':'Invalid target band',
    'invalid-work-cycle':'Invalid configured work cycle',
    'isolated-lab-or-invalid-system':'Isolated lab or invalid system',
    'mixed-or-unqualified-board-age':'Mixed-age or unqualified board',
    'mongrel-presence-unverified':'Mongrel presence unverified',
    'same-time-disagreement-or-unknown':'Same-time disagreement or unknown comparison',
    'stale-or-outside-work-cycle':'Stale or outside configured work cycle',
    'untrusted-board-source':'Manual, fallback or untrusted board source',
    'work-cycle-transition':'Configured transition window',
    'saved-policy-identity-ambiguous':'Saved system policy identity ambiguous',
    'saved-faction-identity-ambiguous':'Saved faction identity ambiguous',
    'saved-faction-not-on-board':'Saved faction missing from board',
    'asset-ownership-or-service-unverified':'Asset owner or station service unverified',
    'control-campaign-review':'Control campaign requires review',
    'control-margin-review':'Control margin requires review',
    'control-objective-review':'Control objective requires review',
    'controller-not-on-board':'Controller not found on board',
    'controller-observation-unqualified':'Controller observation unqualified',
    'expansion-phase-review':'Reported expansion phase requires review',
    'expansion-risk-review':'Expansion risk requires review',
    'influence-reaction-disabled':'Saved influence reaction disabled',
    'invalid-reference-task':'Invalid reference workload',
    'negative-slider-work-disabled':'Negative slider work disabled',
    'not-selected-for-routine-queue':'Not selected for routine queue',
    'positive-work-at-target-ceiling':'Positive work at target ceiling',
    'positive-work-conflicts-with-faction-intent':'Positive work conflicts with saved faction intent',
    'redistribution-intent-review':'Redistribution intent requires review',
    'reference-planner-warning':'Reference planner warning',
    'retreat-phase-review':'Reported retreat phase requires review',
    'retreat-reaction-disabled':'Saved retreat reaction disabled',
    'state-objective-review':'State objectives require review',
    'state-reaction-disabled':'Saved state reaction disabled',
    'voucher-eligibility-unverified':'Voucher eligibility unverified',
  };
  const reasonText=r=>reasonNames[r?.code]||('Unrecognized diagnostic: '+String(r?.code??'unknown'));
  const findText=f=>{
    const faction=f?.faction||'Faction unspecified',code=f?.code;
    if(code==='below-target'||code==='above-target')return faction+' · '+(Number.isFinite(f.points)?f.points.toFixed(2)+' pp ':'')+(code==='below-target'?'below floor':'above ceiling');
    if(code==='protected-retreat-risk')return faction+' · reported retreat risk'+(Number.isFinite(f.influence)?' ('+f.influence.toFixed(2)+'%)':'');
    if(code==='retreat-reported')return faction+' · retreat '+(f.phase||'phase unknown')+' reported';
    if(code==='conflict-phase')return faction+' · '+[...list(f.active).map(s=>'active '+s),...list(f.pending).map(s=>'pending '+s)].join(', ')+' reported';
    if(code==='desired-state-not-reported-active')return faction+' · desired '+(f.state||'state')+' not reported active';
    if(code==='avoid-state-reported')return faction+' · avoided '+(f.state||'state')+' reported';
    return reasonText(f);
  };
  const sourceName=v=>({scout:'Mongrel Scout / direct report',external:'External faction board',manual:'Manual board',fallback:'Fallback'})[v]||'Unknown source';
  const age=(observed,evaluated)=>{
    const diff=time(evaluated)-time(observed);
    if(!Number.isFinite(diff))return 'Age unknown';
    if(diff<0)return 'Future-dated';
    if(diff<3600000)return Math.floor(diff/60000)+'m old';
    if(diff<86400000)return (diff/3600000).toFixed(1)+'h old';
    return (diff/86400000).toFixed(1)+'d old';
  };
  const statusRank={blocked:0,review:1,estimated:2,reference:3,'no-work':4};
  const priorityRank={critical:0,high:1,normal:2,low:3};
  const concernRank=row=>list(row.findings).some(f=>['protected-retreat-risk','retreat-reported'].includes(f?.code))?0
    :list(row.findings).some(f=>f?.code==='conflict-phase')?1:list(row.findings).length?2:3;
  const kindName=v=>({'mission-inf':'Mission INF','trade':'Profitable trade','bounties':'Bounty vouchers','exploration':'Exploration data'})[v]||String(v||'Unknown workload');
  const PAGE=12;
  let report=null,filter='all',page=0,selected=null,allowed=false,pending=null,seq=0,changed=false,nativeRevision=0;

  function validate(body,view){
    if(body?.ok!==true||body.mode!=='read-only-reference'||body.publishable!==false||body.version!==2||body.view!==view||
      body.savedPolicyEvidence?.atomicRevision!==false||!Number.isFinite(time(body.asOf))||!Array.isArray(body.systems)||!body.sourceStatus||!body.summary)
      throw new Error('Invalid diagnostic response');
    const counts={evaluated:body.systems.length,blocked:0,review:0,estimated:0,reference:0,'no-work':0,referenceTasks:0,estimatedTasks:0};
    const normalized=body.systems.map((r,i)=>{
      if(typeof r?.system!=='string'||!r.system.trim()||typeof r.identity!=='string'||r.publishable!==false||!Object.hasOwn(label,r.status)||
        !r.observation||!Array.isArray(r.findings)||!Array.isArray(r.blockedReasons)||!Array.isArray(r.reviewReasons))throw new Error('Invalid system assessment');
      const count=view==='full'?r.referenceTasks?.length:r.referenceTaskCount;
      if(!Number.isInteger(count)||count<0||(['blocked','estimated'].includes(r.status)&&count!==0)||(view==='full'&&(!Array.isArray(r.referenceTasks)||!Array.isArray(r.board)||!r.policy||
        r.referenceTasks.some(t=>!t||typeof t.faction!=='string'||typeof t.kind!=='string'||!Number.isFinite(t.amount)||t.amount<=0))))throw new Error('Invalid reference workload');
      const estimate=r.estimate,action=estimate?.action;
      if(estimate!==null&&(!estimate||estimate.basis!=='legacy-materialized-board'||!['limited','very-limited'].includes(estimate.confidence)||
        !['limited-support','monitor','recon-or-hold'].includes(estimate.decision)||estimate.publishable!==false||estimate.calibrationEligible!==false||estimate.tickConfirmed!==false||
        !Array.isArray(estimate.reasons)||estimate.reasons.some(v=>typeof v!=='string')||
        !!action!==(estimate.decision==='limited-support')||
        (action&&(action.kind!=='mission-inf'||typeof action.faction!=='string'||!Number.isInteger(action.amount)||action.amount<1||action.amount>(estimate.confidence==='very-limited'?2:5)||action.requiresCurrentBoardCheck!==true||
          action.unit!=='mission-inf-pips'||action.scope!=='system-total-once'||typeof action.rationale!=='string'||typeof action.stop!=='string'))))throw new Error('Invalid operational estimate');
      if((r.status==='estimated')!==(estimate?.decision==='limited-support'||estimate?.decision==='monitor'))throw new Error('Inconsistent operational estimate');
      counts[r.status]++;counts.referenceTasks+=count;counts.estimatedTasks+=Number(!!action);
      return {...r,index:i,priority:view==='full'?r.policy.priority:r.priority,queueSelected:view==='full'?r.policy.queueSelected:r.queueSelected,referenceTaskCount:count};
    });
    if(Object.keys(counts).some(k=>body.summary[k]!==counts[k]))throw new Error('Inconsistent diagnostic totals');
    return {...body,systems:normalized};
  }
  function message(text,state=''){status.textContent=text;status.dataset.state=state;}
  function controls(){
    const active=allowed&&!root.hidden&&!pending;
    run.disabled=!active;detail.disabled=!active||selected===null;open.disabled=!active||selected===null;
    compare.disabled=!active||selected===null;
  }
  function clearPrivate(){
    ++seq;if(pending)pending.abort();pending=null;report=null;selected=null;changed=false;filter='all';page=0;
    result.hidden=true;stats.replaceChildren();rows.replaceChildren();get('evidence').replaceChildren();inspector.replaceChildren();
    full.replaceChildren();comparison.replaceChildren();full.hidden=true;comparison.hidden=true;actions.hidden=true;
    heading.textContent='System assessment';search.value='';priority.value='all';sort.value='attention';run.textContent='Run assessment';controls();
  }
  function revoke(){allowed=false;clearPrivate();message('Site-admin authorization is required. Return to the secure sign-in if your session expired.','error');}
  function notice(){
    if(!report)return;
    message((changed?'The native board or settings changed after this assessment. Run again to evaluate saved authority. ':'')+
      'Assessment completed '+stamp(report.asOf)+' · '+(report.view==='full'?'full details available for this snapshot.':'summary only; details on request.'));
  }
  const badge=r=>'<span class="wa-badge" data-status="'+esc(r.status)+'">'+esc(label[r.status])+'</span>';
  function renderStats(){
    const totals=report.summary;
    stats.innerHTML=[['all','Evaluated',totals.evaluated],...Object.keys(label).map(k=>[k,label[k],totals[k]])].map(([k,l,n])=>
      '<button type="button" class="wa-stat" data-wa-filter="'+k+'" aria-pressed="'+(filter===k)+'"><b>'+n+'</b><span>'+l+'</span></button>').join('');
    const src=report.sourceStatus;
    get('evidence').innerHTML='<span><strong>Evaluated:</strong> '+esc(stamp(report.asOf))+'</span><span><strong>Presence feed:</strong> '+(src.presenceSyncOk===true?'reported sync OK':'not qualified')+' · '+esc(stamp(src.presenceGeneratedAt))+'</span><span><strong>Board feed:</strong> '+(src.boardSyncOk===true?'reported sync OK':'refresh incomplete / unknown')+' · '+esc(stamp(src.boardGeneratedAt))+'</span><span><strong>Reference workloads:</strong> '+totals.referenceTasks+' (not orders)</span><span><strong>Bounded estimates:</strong> '+totals.estimatedTasks+' (not orders)</span>';
  }
  function matches(){
    const term=key(search.value),p=priority.value;
    const items=report.systems.filter(r=>(filter==='all'||r.status===filter)&&(p==='all'||r.priority===p)&&(!term||key(r.system).includes(term)));
    const tie=(a,b)=>a.system.localeCompare(b.system)||a.index-b.index;
    const pri=(a,b)=>(priorityRank[a.priority]??9)-(priorityRank[b.priority]??9);
    const oldest=r=>Number.isFinite(time(r.observation.reportedAt))?time(r.observation.reportedAt):-Infinity;
    return items.sort((a,b)=>{
      if(sort.value==='name')return tie(a,b);
      if(sort.value==='priority')return pri(a,b)||tie(a,b);
      if(sort.value==='age')return (oldest(a)<oldest(b)?-1:oldest(a)>oldest(b)?1:0)||tie(a,b);
      return concernRank(a)-concernRank(b)||statusRank[a.status]-statusRank[b.status]||pri(a,b)||tie(a,b);
    });
  }
  function renderRows(){
    const items=matches(),pages=Math.max(1,Math.ceil(items.length/PAGE));page=Math.max(0,Math.min(page,pages-1));
    const shown=items.slice(page*PAGE,(page+1)*PAGE);
    get('count').textContent=items.length+' of '+report.summary.evaluated+' systems';
    rows.innerHTML=shown.length?shown.map(r=>{
      const first=list(r.findings).length?findText(r.findings[0]):(r.blockedReasons[0]||r.reviewReasons[0])?reasonText(r.blockedReasons[0]||r.reviewReasons[0]):meanings[r.status];
      return '<button type="button" class="wa-row" data-wa-index="'+r.index+'" aria-pressed="'+(selected===r.index)+'"><span><strong>'+esc(r.system)+'</strong><small>'+esc(first)+'</small><small>'+esc(sourceName(r.observation.source))+' · '+esc(r.estimate?.retrievedAt&&!r.observation.reportedAt?'retrieved '+age(r.estimate.retrievedAt,report.asOf)+' · observation unknown':age(r.observation.reportedAt,report.asOf)+' at assessment')+'</small></span><span class="wa-row-side">'+badge(r)+'<small>'+esc(r.priority||'Priority unknown')+'</small><small>'+esc(r.estimate?.action?r.estimate.action.amount+' INF total · estimate':r.estimate?.decision==='monitor'?'Monitor · estimate':r.referenceTaskCount+' reference')+'</small></span></button>';
    }).join(''):'<p>No systems match these filters.</p>';
    get('page').textContent='Page '+(page+1)+' / '+pages;prev.disabled=page===0;next.disabled=page>=pages-1;
    stats.querySelectorAll('[data-wa-filter]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.waFilter===filter)));
  }
  const facts=entries=>'<dl class="wa-facts">'+entries.map(([l,v])=>'<div><dt>'+esc(l)+'</dt><dd>'+esc(v)+'</dd></div>').join('')+'</dl>';
  const bullets=(title,values)=>values.length?'<h4>'+esc(title)+'</h4><ul class="wa-list">'+values.map(v=>'<li>'+esc(v)+'</li>').join('')+'</ul>':'';
  const bounds=p=>(p.targetMin==null?'—':p.targetMin+'%')+' to '+(p.targetMax==null?'—':p.targetMax+'%');
  function estimateMarkup(e){
    if(!e)return '';
    const range=e.newestRevisionRangeHours;
    const possibleRange=range&&Number.isFinite(range.min)&&Number.isFinite(range.max)?range.min+'–'+range.max+' h (revision only)':'Unknown';
    const action=e.action;
    const title=action?(e.confidence==='very-limited'?'Check then act · estimated':'Limited support · estimated'):e.decision==='monitor'?'Monitor · estimated':'Review or gather a fresh board';
    const text=action?'<div class="wa-task-title"><strong>'+esc(kindName(action.kind)+' · '+action.faction)+'</strong><b>'+esc(action.amount+' mission INF pips · total for system, once')+'</b></div><p>'+esc(action.rationale)+'</p><p><b>Before acting:</b> '+esc(action.stop)+'</p>':
      e.decision==='monitor'?'<p>No clear shortfall warrants an estimated workload. Reassess on the next report.</p>':'<p>No estimated workload. Review the following limitations or gather a direct Scout report.</p>';
    return '<section class="wa-estimate"><h4>'+esc(title)+'</h4>'+text+
      '<p>'+esc(e.confidence==='very-limited'?'Very limited confidence · older revision signal':'Limited confidence · materialized board only')+'. A retrieval or revision is not a faction observation, tick or prediction of influence change.</p>'+
      facts([['Published board retrieved',stamp(e.retrievedAt)],['Board coverage',e.completeness==='connection-count-verified'?'Connection count verified':e.completeness==='likely-complete-sum-and-roster'?'Likely complete, not proven':'Unknown'],
      ['Possible newest revision age',possibleRange]])+
      bullets('Estimate limits',list(e.reasons).map(code=>reasonText({code})))+'</section>';
  }
  function renderInspector(){
    full.hidden=true;comparison.hidden=true;
    const r=selected===null?null:report.systems[selected];
    actions.hidden=!r;heading.textContent=r?r.system:'System assessment';
    if(!r){inspector.innerHTML='<p>Choose a system to inspect reported concerns, reference workloads and any limited estimate.</p>';return;}
    const o=r.observation;
    inspector.innerHTML=badge(r)+'<p>'+esc(meanings[r.status])+'</p>'+estimateMarkup(r.estimate)+facts([
      ['Observation (not a confirmed tick)',stamp(o.reportedAt)],['Clock basis',o.clockBasis==='vault-faction-observation'?'Provider faction observation':o.clockBasis==='direct-observation'?'Direct Scout observation':'Unqualified'],['Materialized revision (raw)',o.revisionAt||'Not supplied'],['Age at assessment',age(o.reportedAt,report.asOf)],['Source',sourceName(o.source)],
      ['Controller',o.controller||'Unknown'],['Controller observation',stamp(o.controllerObservedAt)],['Configured tick estimate (not confirmed)',stamp(o.estimatedTickAt)],
      ['Work-cycle phase',o.cyclePhase||'Unknown'],['Saved priority / selector',(r.priority||'Unknown')+' · '+(r.queueSelected?'Selected':'Not selected')],
      ['Reference workload count',r.referenceTaskCount],
    ])+bullets('Reported findings',r.findings.map(findText))+bullets(r.estimate?'Qualified reference / calibration limitations':'Blocking reasons',r.blockedReasons.map(reasonText))+bullets('Review reasons',r.reviewReasons.map(reasonText));
    detail.hidden=report.view==='full';detail.textContent='Refresh + load reference details';compare.hidden=report.view!=='full'||r.status==='estimated';
    // Mandalore laboratory and ambiguous system identity are never opened by this panel.
    open.hidden=key(r.system)==='mandalore'||report.systems.filter(s=>s.system===r.system).length!==1||!window.WolfBgsGetSystems?.().some(s=>s.name===r.system);
    if(report.view==='full'){
      full.hidden=false;
      full.innerHTML='<div class="wa-full-block"><h4>Headless reference · '+esc(stamp(report.asOf))+'</h4><p>Saved-policy diagnostic; per-CMDR starting amounts, not predicted BGS change.</p>'+
      (r.referenceTasks.length?r.referenceTasks.map(t=>'<article class="wa-task"><div class="wa-task-title"><strong>'+esc(kindName(t.kind)+' · '+t.faction)+'</strong><b>'+esc(t.amount+' '+t.unit+(t.optional?' · optional':''))+'</b></div>'+
       list(t.reason).map(v=>'<p>'+esc(v)+'</p>').join('')+list(t.preferences).map(v=>'<p>'+esc(v)+'</p>').join('')+
       list(t.stop).map(v=>'<p><b>Review:</b> '+esc(v)+'</p>').join('')+(t.assetNote?'<p>'+esc(t.assetNote)+'</p>':'')+'</article>').join(''):'<p>No reference workload returned for this system.</p>')+
      bullets('Reference warnings',list(r.warnings))+
      '<details><summary>Saved policy and observed faction board</summary>'+facts([['Mongrel target',bounds(r.policy)],['Control policy',r.policy.controlPolicy||'Unknown'],['Daily Orders setting',r.policy.allowDailyOrders?'Allowed':'Disabled'],['Auto-generation setting',r.policy.autoGenerateOrders?'Allowed':'Disabled'],['Desired states',list(r.policy.desiredStates).join(', ')||'None set'],['Avoid states',list(r.policy.avoidStates).join(', ')||'None set']])+
      r.board.map(f=>'<div class="wa-faction"><div class="wa-faction-title"><strong>'+esc(f.name)+'</strong><b>'+esc(Number.isFinite(f.influence)?f.influence.toFixed(2)+'%':'Unknown')+'</b></div><p>'+esc((f.state||'No active state reported')+' · Pending: '+(f.pending||'None reported')+' · Recovering: '+(f.recovering||'None reported'))+'</p><p>'+esc((f.intent||'Unknown')+' · Target '+bounds(f)+' · Control '+(f.controlObjective||'Unknown')+' · Economy '+f.economy+' · Security '+f.security)+'</p></div>').join('')+'</details>'+
      (list(r.checks).length||list(r.math).length?'<details><summary>Reference checks and calibration</summary>'+bullets('Checks',list(r.checks))+list(r.math).map(m=>'<p>'+esc((m.source||'Faction')+' · '+m.activity+' · '+(m.calibrated?'calibrated counterweight '+m.final+' mission INF':'uncalibrated')+' · '+(m.reason||''))+'</p>').join('')+'</details>':'')+'</div>';
    }
    controls();
  }
  function render(){
    result.hidden=false;run.textContent='Run new assessment';renderStats();renderRows();renderInspector();notice();
  }
  async function request(view){
    if(!allowed||root.hidden||pending)return;
    const target=selected===null?null:report?.systems[selected],id=++seq,startedRevision=nativeRevision;
    const controller=new AbortController();pending=controller;controls();
    message(view==='full'?'Re-evaluating the territory and loading full reference details…':'Evaluating all discovered managed systems against saved strategy…');
    const deadline=setTimeout(()=>controller.abort(),30000);
    try{
      const response=await fetch('/api/operations/wolf-bgs-strategic-plan'+(view==='full'?'?view=full':''),{method:'GET',credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:controller.signal});
      if(id!==seq||!allowed||root.hidden)return;
      if(response.status===401||response.status===403){revoke();return;}
      if(!response.ok)throw new Error('HTTP '+response.status);
      const data=validate(await response.json(),view);
      if(id!==seq||!allowed||root.hidden)return;
      report=data;changed=nativeRevision!==startedRevision;
      // A detailed request is a NEW whole-footprint assessment. Never mix
      // new detail with the older summary, even when timestamps coincide.
      const matching=target?data.systems.filter(r=>r.system===target.system&&r.identity===target.identity):[];
      selected=matching.length===1?matching[0].index:null;
      render();
    }catch(error){
      if(id!==seq||!allowed||root.hidden)return;
      const suffix=report?' Previous assessment retained with its original timestamp.':' No assessment data was loaded.';
      message((controller.signal.aborted?'Assessment timed out.':'Assessment unavailable. Try again.')+suffix,'error');
    }finally{clearTimeout(deadline);if(id===seq){pending=null;controls();}}
  }
  function select(index){
    if(!report||!report.systems[index]||pending)return;
    selected=index;renderRows();renderInspector();
    if(window.matchMedia('(max-width:1080px)').matches){heading.focus({preventScroll:true});heading.scrollIntoView({block:'start',behavior:'auto'});}
    else rows.querySelector('[data-wa-index="'+index+'"]')?.focus({preventScroll:true});
  }
  function readManual(){
    if(!allowed||root.hidden||!report||selected===null||report.view!=='full')return;
    const r=report.systems[selected];if(r.status==='estimated')return;
    // Inspect only an already-mounted native card. Never create/open cards,
    // ask the old generator to run, or copy data into its queue.
    const cards=[...document.querySelectorAll('[data-system-list] > .wolf-system-card[data-system]')].filter(c=>c.dataset.system===r.system&&c.dataset.bgsLab!=='true');
    const host=cards.length===1?cards[0].querySelector('[data-order-preview-output]'):null;
    comparison.hidden=false;
    if(!host||!host.querySelector('.wolf-order-preview-head')){
      comparison.innerHTML='<div class="wa-full-block"><p>No completed manual preview is mounted. Use Open manual system, review its Order preview, then return here and read it explicitly.</p></div>';return;
    }
    const actual=[...host.querySelectorAll('.wolf-order-task[data-order-kind]')].map(t=>({kind:t.dataset.orderKind,faction:t.dataset.orderFaction,amount:t.dataset.orderAmount,optional:t.dataset.orderOptional==='true'}));
    const canon=t=>JSON.stringify([key(t.kind),key(t.faction),Number(t.amount),t.optional===true]);
    const nativeKeys=actual.map(canon).sort(),refKeys=r.referenceTasks.map(canon).sort();
    const matches=JSON.stringify(nativeKeys)===JSON.stringify(refKeys);
    comparison.innerHTML='<div class="wa-full-block"><h4>Displayed manual preview · captured '+esc(stamp(new Date().toISOString()))+'</h4><p>'+esc(cards[0].querySelector('[data-order-preview-meta]')?.textContent||'Preview update time unspecified')+'</p><p>'+esc(matches?'Displayed kind, faction, amount and optional flags match this reference. This does not establish parity of evidence or authorization.':'Displayed workloads differ from the reference. Unsaved edits, a different observation, contribution alternatives or conflict post-processing may explain differences.')+'</p>'+
      bullets('Displayed workloads (not copied)',actual.map(t=>kindName(t.kind)+' · '+t.faction+' · '+t.amount+(t.optional?' · optional':'')))+
      '<p>Manual preview is the existing on-screen, possibly unsaved/post-processed result. Inspect native controls before any manual publication.</p></div>';
  }
  run.addEventListener('click',()=>request('summary'));
  detail.addEventListener('click',()=>request('full'));
  compare.addEventListener('click',readManual);
  open.addEventListener('click',()=>{if(!allowed||root.hidden||!report||selected===null||open.hidden)return;window.dispatchEvent(new CustomEvent('wolf-bgs-open-system',{detail:{system:report.systems[selected].system}}));});
  stats.addEventListener('click',e=>{const button=e.target.closest('[data-wa-filter]');if(button&&report){filter=button.dataset.waFilter;page=0;renderRows();}});
  rows.addEventListener('click',e=>{const button=e.target.closest('[data-wa-index]');if(button)select(Number(button.dataset.waIndex));});
  for(const control of [search,priority,sort])control.addEventListener(control===search?'input':'change',()=>{if(report){page=0;renderRows();}});
  prev.addEventListener('click',()=>{if(report){page--;renderRows();}});next.addEventListener('click',()=>{if(report){page++;renderRows();}});
  window.addEventListener('wolf-bgs-payload-updated',e=>{
    if(e.detail?.viewer?.access!=='site_admin'){revoke();return;}
    allowed=true;nativeRevision++;if(report){changed=true;if(!pending)notice();}else if(!pending)message('Ready. Run assessment to evaluate saved strategy; no automatic refresh.');controls();
  });
  for(const event of ['wolf-bgs-rules-updated','wolf-bgs-faction-strategy-updated','wolf-bgs-slider-objectives-updated','wolf-bgs-queue-selector-updated'])
    window.addEventListener(event,()=>{nativeRevision++;if(report){changed=true;if(!pending)notice();}});
  new MutationObserver(()=>{if(root.hidden){revoke();}else controls();}).observe(root,{attributes:true,attributeFilter:['hidden']});
  controls();
})();
