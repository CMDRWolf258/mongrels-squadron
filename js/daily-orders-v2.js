(() => {
  // CZ result reports are atomic squad-result records; matching wing reports count once server-side.
  const section=document.querySelector('[data-daily-orders]');
  const list=section?.querySelector('[data-orders-list]');
  const memberPanel=section?.querySelector('[data-orders-member]');
  const frontierConnect=section?.querySelector('[data-orders-frontier-connect]');
  const frontierSync=section?.querySelector('[data-orders-frontier-sync]');
  const frontierStatus=section?.querySelector('[data-orders-frontier-status]');
  if(!section||!list)return;

  const WEIGHTS={low:1,medium:1.3,high:1.6};
  const REPORT_TYPES=new Set(['cz','inf','bounties','trade','exploration']);
  const CREDIT_TYPES=new Set(['bounties','trade','exploration']);
  let refreshTimer=null;
  let cycleTimer=null;
  let cycleReloadKey='';
  let ordersPayloadCache=null;
  let loadSequence=0;
  let reportsPayloadCache=null;
  let frontierPayloadCache=null;
  let frontierReadAt=null;
  let jumpHandled=false;
  let jumpObserver=null;
  let jumpFrame=null;

  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const n=value=>Number.isFinite(Number(value))?Number(value):0;
  const fmt=value=>Number.isInteger(n(value))?String(n(value)):n(value).toFixed(1);
  const active=order=>!['complete','completed','closed','cancelled','canceled','inactive'].includes(String(order?.status||'').trim().toLowerCase());

  function frontierTime(value){
    const date=new Date(value||'');
    if(Number.isNaN(date.getTime()))return'never';
    return new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}).format(date);
  }
  function setFrontierStatus(text,warning=false){
    if(!frontierStatus)return;
    frontierStatus.hidden=false;
    frontierStatus.textContent=text;
    frontierStatus.classList.toggle('is-warning',Boolean(warning));
  }
  function renderFrontierControl(data={}){
    if(!frontierConnect||!frontierSync)return;
    if(!data?.configured){
      frontierConnect.hidden=true;
      frontierSync.hidden=true;
      if(frontierStatus)frontierStatus.hidden=true;
      return;
    }
    const reauthDue=Boolean(data.requiresReauthorization||data.account?.autoSyncReauthRequired||(data.account?.reauthDueAt&&Date.parse(data.account.reauthDueAt)<=Date.now()));
    if(!data.connected||reauthDue){
      frontierConnect.hidden=false;
      frontierConnect.textContent=reauthDue?'Reconnect Elite':'Connect Elite';
      frontierConnect.classList.add('is-attention');
      frontierSync.hidden=true;
      setFrontierStatus(reauthDue?'Elite connection needs re-authorization.':'Connect Elite to sync verified progress.',true);
      return;
    }
    frontierConnect.hidden=true;
    frontierSync.hidden=false;
    frontierSync.classList.remove('is-attention');
    const cooldown=data.cooldown||{};
    if(cooldown.ready===false){
      const seconds=Math.max(1,Number(cooldown.remainingSeconds)||0);
      frontierSync.disabled=true;
      frontierSync.textContent='Sync in '+(seconds<60?seconds+'s':Math.ceil(seconds/60)+'m');
    }else{
      frontierSync.disabled=false;
      frontierSync.textContent='Sync Activity';
    }
    setFrontierStatus((data.account?.commander||'Elite CMDR')+' · last sync '+frontierTime(data.account?.lastSyncAt),false);
  }
  async function syncFrontierActivity(){
    if(!frontierSync||frontierSync.disabled)return;
    frontierSync.disabled=true;
    frontierSync.textContent='Syncing…';
    setFrontierStatus('Syncing Frontier activity and verified order progress…',false);
    try{
      const response=await fetch('/api/frontier/sync',{
        method:'POST',
        credentials:'same-origin',
        cache:'no-store',
        headers:{Accept:'application/json','X-Mongrels-Request':'mongrel-frontier'},
      });
      const payload=await response.json().catch(()=>({}));
      if(['frontier_not_connected','frontier_reauthorization_required'].includes(payload.error)){
        setFrontierStatus('Opening Frontier to connect your Elite account…');
        location.assign('/api/frontier/login');
        return;
      }
      if(response.status===429){
        await load();
        return;
      }
      if(!response.ok||!payload.ok)throw new Error(payload.error||'Elite sync failed');
      setFrontierStatus('Sync complete · '+Number(payload.newEvents||0).toLocaleString()+' new verification event'+(Number(payload.newEvents||0)===1?'':'s')+'.',false);
      await load();
    }catch(error){
      console.error('Daily Orders Frontier sync failed',error);
      setFrontierStatus(String(error.message||error).includes('reauthorization')?'Reconnect Elite before syncing.':'Sync failed. Try again shortly.',true);
      frontierSync.disabled=false;
      frontierSync.textContent='Sync Activity';
    }
  }

  function cycleFor(order){return order?.workCycle&&typeof order.workCycle==='object'?order.workCycle:null;}
  function timerTarget(cycle){return cycle?.phase==='transition'?cycle?.cycleEndsAt:cycle?.estimatedTickAt;}
  function countdown(value){
    const target=Date.parse(value||'');
    if(!Number.isFinite(target))return'—';
    const total=Math.max(0,Math.floor((target-Date.now())/1000));
    const hours=Math.floor(total/3600),minutes=Math.floor((total%3600)/60),seconds=total%60;
    return String(hours).padStart(2,'0')+':'+String(minutes).padStart(2,'0')+':'+String(seconds).padStart(2,'0');
  }
  function utcStamp(value){
    const date=new Date(value||'');if(Number.isNaN(date.getTime()))return'—';
    return new Intl.DateTimeFormat('en-GB',{timeZone:'UTC',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(date)+' UTC';
  }
  function localStamp(value){
    const date=new Date(value||'');if(Number.isNaN(date.getTime()))return'—';
    return new Intl.DateTimeFormat(undefined,{hour:'numeric',minute:'2-digit',timeZoneName:'short'}).format(date);
  }
  function timingLabel(cycle){return cycle?.phase==='transition'?'TRANSITION':'EST TICK';}
  function timedOrder(order){
    const priority=String(order?.priority||'').trim().toLowerCase();
    const status=String(order?.status||'').trim().toLowerCase();
    return !['low','optional'].includes(priority)&&status!=='optional';
  }
  function updateCycleTimers(){
    let expiredKey='';
    document.querySelectorAll('[data-progress-observed-at]').forEach(node=>{
      const age=Date.now()-Date.parse(node.dataset.progressObservedAt);
      if(!Number.isFinite(age)||age>600000||age<-5000){
        node.removeAttribute('data-progress-observed-at');
        const head=node.querySelector('.mc-report-head');
        if(head){head.querySelector('strong').textContent='PROGRESS READ EXPIRED';head.querySelector('b').textContent='Refresh to update';}
        node.querySelector('.mc-progress-track')?.remove();
        const line=node.querySelector('.mc-progress-coverage');
        if(line){line.textContent='Progress read expired · refresh Mission Control';line.classList.add('is-incomplete');}
        node.querySelectorAll('.mc-progress-sources span').forEach(el=>{el.textContent='Source read expired';});
        clearManualComparison(node);
      }
    });
    document.querySelectorAll('[data-personal-read-at]').forEach(node=>{
      const readAt=Number(node.dataset.personalReadAt);
      if(!recentPersonalRead(readAt)){
        node.removeAttribute('data-personal-read-at');
        const line=node.querySelector('.mc-verified-progress');
        if(line)line.remove();
        clearManualComparison(node);
      }
    });
    document.querySelectorAll('[data-cycle-target]').forEach(node=>{
      const target=node.dataset.cycleTarget||'';
      node.textContent=countdown(target);
      const ms=Date.parse(target);
      if(Number.isFinite(ms)&&Date.now()>=ms)expiredKey=target;
    });
    if(expiredKey&&cycleReloadKey!==expiredKey){
      cycleReloadKey=expiredKey;
      setTimeout(load,1200);
    }
  }
  function ensureCycleTimer(){
    if(cycleTimer)return;
    cycleTimer=setInterval(updateCycleTimers,1000);
  }
  function cycleOverview(orders){
    const rows=orders.map(order=>({order,cycle:cycleFor(order)})).filter(row=>row.cycle);
    if(!rows.length)return null;
    rows.sort((a,b)=>Date.parse(timerTarget(a.cycle)||'')-Date.parse(timerTarget(b.cycle)||''));
    const next=rows[0],target=timerTarget(next.cycle);
    const el=document.createElement('aside');el.className='mc-cycle-overview';
    el.innerHTML='<div><span>PER-SYSTEM DAILY CYCLES</span><strong>'+esc(next.cycle.phase==='transition'?'Tick transition in '+next.cycle.system:'Next estimated tick · '+next.cycle.system)+'</strong><small>'+esc(utcStamp(next.cycle.estimatedTickAt))+' · '+esc(localStamp(next.cycle.estimatedTickAt))+' · progress resets independently after each system transition window</small></div><div class="mc-cycle-overview-clock"><span>'+esc(timingLabel(next.cycle))+'</span><b data-cycle-target="'+esc(target||'')+'">'+esc(countdown(target))+'</b></div>';
    return el;
  }
  function systemTickHtml(order){
    const cycle=cycleFor(order);if(!cycle)return'';
    const target=timerTarget(cycle);
    return '<span class="mc-system-tick '+(cycle.phase==='transition'?'is-transition':'')+'"><small>'+esc(timingLabel(cycle))+'</small><b>'+esc(utcStamp(cycle.estimatedTickAt))+'</b><em>'+esc(localStamp(cycle.estimatedTickAt))+'</em><strong data-cycle-target="'+esc(target||'')+'">'+esc(countdown(target))+'</strong></span>';
  }

  function shortTitle(order){
    const s=spec(order), amount=s.target!==null?fmt(s.target):'';
    if(s.type==='inf')return amount?amount+' INF':'Mission INF';
    if(s.type==='bounties')return amount?amount+'M Cr Bounties':'Bounty Vouchers';
    if(s.type==='trade')return amount?amount+'M Cr Trade Profit':'Profitable Trade';
    if(s.type==='exploration')return amount?amount+'M Cr Exploration Data':'Exploration Data';
    if(s.type==='cz')return amount?amount+' CZ pts':'Conflict Zones';
    return order?.task||'Operational task';
  }

  function targetHint(order){
    const s=spec(order);
    if(s.type==='inf')return 'MISSION REWARD POINTS · +++++ = 5 INF';
    if(s.type==='bounties')return 'REDEEMED BOUNTY VOUCHER VALUE';
    if(s.type==='trade')return 'PROFIT · NOT GROSS SALES';
    if(s.type==='exploration')return 'UNIVERSAL CARTOGRAPHICS SALE VALUE';
    return '';
  }

  function rewardPolicyHtml(order,policy){
    if(!policy)return'';
    if(policy.eligible===false){
      return '<div class="mc-order-reward is-none"><span>REWARD</span><strong>No credit reward configured</strong></div>';
    }
    const target=Number(policy.target);
    const hasTarget=Number.isFinite(target)&&target>=0;
    const goal=Number(policy.goalRewardMillions)||0;
    const cap=Number(policy.capMillions)||0;
    let rate='';
    if(policy.type==='inf'){
      const before=Number(policy.rewardPerInfBeforeGoalMillions)||0;
      const after=Number(policy.rewardPerInfAfterGoalMillions)||0;
      rate=fmt(before)+'M Cr per INF';
      if(after!==before)rate+=' · '+fmt(after)+'M/INF after target';
    }else if(policy.type==='trade'){
      rate=fmt(policy.rewardPerBlockMillions)+'M Cr per '+fmt(policy.profitBlockMillions)+'M Cr profit';
    }else if(policy.type==='bounties'){
      rate=fmt(policy.rewardPerRedeemedMillion)+'M Cr per 1M Cr redeemed';
    }
    const targetText=hasTarget
      ? 'At '+fmt(target)+' '+label(policy.type)+': '+fmt(goal)+'M Cr'
      : '';
    const capText=cap>0?'Personal cap '+fmt(cap)+'M Cr':'';
    const details=[rate,targetText,capText].filter(Boolean).join(' · ');
    return '<div class="mc-order-reward"><span>PERSONAL REWARD</span><strong>'+esc(rate||('Up to '+fmt(cap)+'M Cr'))+'</strong>'+(details?'<small>'+esc([targetText,capText].filter(Boolean).join(' · '))+'</small>':'')+'</div>';
  }


  function factionDisplay(name){
    const value=String(name||'').trim();
    if(/^Regiment of Imperial Mongrels$/i.test(value))return'MONGRELS';
    return value||'SQUAD-WIDE';
  }

  function briefingCopy(order){
    const s=spec(order);
    if(s.type==='inf')return'Complete missions and choose Influence rewards.';
    if(s.type==='bounties')return'Redeem bounty vouchers.';
    if(s.type==='trade')return'Run profitable trade; report profit, not gross sales.';
    if(s.type==='exploration')return'Sell exploration data through Universal Cartographics.';
    if(s.type==='cz')return'Fight the configured conflict and report completed CZ results.';
    return order?.task||'Execute the order as briefed.';
  }

  function systemFocus(items){
    const required=items.filter(order=>String(order?.status||'').toLowerCase()!=='optional');
    const source=required.length?required:items;
    const groups=new Map();
    for(const order of source){
      const faction=factionDisplay(order?.faction);
      if(!groups.has(faction))groups.set(faction,[]);
      const title=shortTitle(order);
      if(title&&!groups.get(faction).includes(title))groups.get(faction).push(title);
    }
    return [...groups.entries()].slice(0,2).map(([faction,tasks],index)=>{
      const shown=tasks.slice(0,2);
      const more=tasks.length>2?' +'+(tasks.length-2)+' more':'';
      return '<span class="mc-focus-line"><b>'+(index?'SUPPORT':'FOCUS')+'</b><strong>'+esc(faction)+'</strong><small>'+esc(shown.join(' · ')+more)+'</small></span>';
    }).join('');
  }

  function priorityClass(value){
    return String(value||'').trim().toLowerCase().replace(/[^a-z0-9]+/g,'-');
  }

  function priorityLabel(value){
    const key=String(value||'').trim().toLowerCase();
    if(key==='high')return'HIGH PRIORITY';
    if(key==='medium')return'MEDIUM PRIORITY';
    if(key==='low')return'LOW PRIORITY';
    return String(value||'ACTIVE').toUpperCase();
  }

  function spec(order){
    const explicit=order?.reporting||{};
    let type=REPORT_TYPES.has(explicit.type)?explicit.type:'';
    const text=[order?.task,order?.detail].filter(Boolean).join(' ');
    if(!type&&/\b(?:CZ|Conflict Zones?)\b/i.test(text))type='cz';
    if(!type&&/\bINF\b/i.test(text))type='inf';
    if(!type&&/\bbount(?:y|ies)\b[^.]{0,80}\bvouchers?\b|\bbounty vouchers?\b/i.test(text))type='bounties';
    if(!type&&/\bexploration data\b/i.test(text))type='exploration';
    if(!type&&/\bprofitable trade\b|\btrade profit\b/i.test(text))type='trade';
    const explicitTarget=explicit.target===null||explicit.target===undefined||explicit.target===''?null:Number(explicit.target);
    let target=Number.isFinite(explicitTarget)?explicitTarget:null;
    if(target===null&&type==='cz'){const m=text.match(/([0-9]+(?:\.[0-9]+)?)\s*(?:CZ\s*)?(?:points?|pts?)\b/i);if(m)target=Number(m[1]);}
    if(target===null&&type==='inf'){const m=text.match(/([0-9]+(?:\.[0-9]+)?)\s*INF\b/i);if(m)target=Number(m[1]);}
    if(target===null&&CREDIT_TYPES.has(type)){const m=text.match(/([0-9]+(?:\.[0-9]+)?)\s*M\s*Cr\b/i);if(m)target=Number(m[1]);}
    return{type,target,blitz:Boolean(explicit.blitz||/\bBLITZ\b/i.test(text))};
  }

  async function load(){
    const sequence=++loadSequence;
    try{
      const ordersRes=await fetch('/api/operations/orders?_='+Date.now(),{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'}});
      if(!ordersRes.ok)return;
      const ordersPayload=await ordersRes.json();
      const [reportsRes,frontierRes]=await Promise.all([
        fetch('/api/operations/order-reports?coverage=1&_='+Date.now(),{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'}}).catch(()=>null),
        fetch('/api/frontier/status?_='+Date.now(),{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'}}).catch(()=>null),
      ]);
      const rawReports=reportsRes?.ok?await reportsRes.json().catch(()=>null):null;
      const reportsPayload=rawReports&&typeof rawReports==='object'?rawReports:{summaries:{},reports:[],progressCoverage:null};
      const frontierPayload=frontierRes?.ok?await frontierRes.json().catch(()=>null):null;
      if(sequence!==loadSequence)return;
      ordersPayloadCache=ordersPayload;
      if(reportsPayload.cycleId!==ordersPayload.cycleId){reportsPayload.summaries={};reportsPayload.verifiedSummaries={};reportsPayload.reports=[];reportsPayload.progressCoverage=null;}
      reportsPayloadCache=reportsPayload;
      frontierPayloadCache=frontierPayload;
      frontierReadAt=frontierPayload?Date.now():null;
      render(ordersPayload,reportsPayload,frontierPayload);
    }catch(error){console.error('Mission Control structured order view failed',error);}
  }

  function applyReportMutation(data){
    if(!ordersPayloadCache||!data||typeof data!=='object'||data.cycleId!==ordersPayloadCache.cycleId)return false;
    ++loadSequence;
    reportsPayloadCache={
      ...(reportsPayloadCache||{}),
      ...data,
      summaries:data.summaries||reportsPayloadCache?.summaries||{},
      progressCoverage:{...(reportsPayloadCache?.progressCoverage||{}),manual:data.manualCoverage||null},
      reports:Array.isArray(data.reports)?data.reports:(reportsPayloadCache?.reports||[]),
    };
    render(ordersPayloadCache,reportsPayloadCache,frontierPayloadCache);
    return true;
  }

  // A preview link is a request to read an exact authorized order, never
  // an assignment, route activation, or report. Do not match a reused ID.
  function linkedOrder(payload,orders){
    if(jumpHandled||location.hash!=='#daily-orders')return null;
    const params=new URLSearchParams(location.search);
    if(!params.has('order'))return null;
    const id=params.get('order'),cycle=params.get('cycle'),rev=params.get('rev');
    const valid=/^[A-Za-z0-9_-]{1,80}$/.test(id||'')&&/^[A-Za-z0-9_-]{1,100}$/.test(cycle||'')
      &&/^[1-9][0-9]*$/.test(rev||'')&&Number.isSafeInteger(Number(rev));
    const matches=valid&&payload.configured&&payload.cycleId===cycle
      ?orders.filter(order=>order.id===id&&String(Number(order.revision||1))===rev):[];
    return {order:matches.length===1?matches[0]:null};
  }

  function stopLinkedReveal(){
    jumpObserver?.disconnect();jumpObserver=null;
    if(jumpFrame!==null)cancelAnimationFrame(jumpFrame);
    jumpFrame=null;
  }

  function finishLinkedOrder(target){
    stopLinkedReveal();
    if(!target)return;
    // The authorized order render and the page's workspace gate can complete
    // in either order. Commit the one-shot jump only after focusing the
    // current connected target, never while a replacement is pending.
    const visible=()=>target.isConnected&&!target.closest('[hidden],[data-mc-inactive]')&&target.getClientRects().length;
    const reveal=()=>{
      if(location.hash!=='#daily-orders'||!target.isConnected){
        stopLinkedReveal();return;
      }
      if(!visible()||jumpFrame!==null)return;
      jumpFrame=requestAnimationFrame(()=>{
        jumpFrame=null;
        if(location.hash!=='#daily-orders'||!target.isConnected){stopLinkedReveal();return;}
        if(!visible())return;
        target.focus({preventScroll:true});
        target.scrollIntoView({block:'start',behavior:'instant'});
        jumpHandled=true;
        stopLinkedReveal();
      });
    };
    jumpObserver=new MutationObserver(reveal);
    for(const gate of [section,memberPanel,section.closest('[data-mission-control-private]')]){
      if(gate)jumpObserver.observe(gate,{attributes:true,attributeFilter:['hidden','data-mc-inactive']});
    }
    reveal();
  }

  function render(payload,reportPayload,frontierPayload){
    renderFrontierControl(frontierPayload||{});
    const openSystems=new Set([...list.querySelectorAll('.mc-system-order-card[open]')].map(card=>card.dataset.system));
    const orders=(Array.isArray(payload.orders)?payload.orders:[]).filter(active);
    const jump=linkedOrder(payload,orders);
    const notice=section.querySelector('[data-orders-link-status]');
    if(jump&&notice){
      notice.hidden=Boolean(jump.order);
      notice.textContent=jump.order?'':'That order is no longer current or available. Review the current Daily Orders.';
    }
    if(!orders.length){
      if(jump)finishLinkedOrder(notice);
      return;
    }
    let jumpTarget=null;
    const groups=new Map();
    for(const order of orders){
      const key=order.system||'Squad-wide';
      if(!groups.has(key))groups.set(key,[]);
      groups.get(key).push(order);
    }
    list.classList.add('mc-orders-v2');
    list.replaceChildren();
    const overview=cycleOverview(orders);
    if(overview)list.append(overview);
    ensureCycleTimer();
    updateCycleTimers();
    const noteCard=section.querySelector('[data-orders-officer-note]');
    const noteText=section.querySelector('[data-orders-officer-note-text]');
    if(noteCard&&noteText&&/^Published from Wolf BGS Control\.?$/i.test(noteText.textContent.trim()))noteCard.hidden=true;
    let index=0;
    for(const [system,items] of groups){
      index+=1;
      const card=document.createElement('details');
      card.className='mc-system-order-card';
      card.dataset.system=system;
      card.open=openSystems.has(system)||Boolean(jump?.order&&items.includes(jump.order));
      const priorities=items.map(x=>x.priority).filter(Boolean);
      const priority=priorities[0]||'Active';
      const priorityKey=priorityClass(priority);
      card.innerHTML='<summary><span class="mc-order-index">'+String(index).padStart(2,'0')+'</span><span class="mc-system-summary"><span class="mc-system-name-line"><strong>'+esc(system)+'</strong>'+(system!=='Squad-wide'?'<button type="button" class="mc-copy-system" title="Copy system name" aria-label="Copy '+esc(system)+'">⧉</button>':'')+'<em aria-live="polite"></em></span></span><span class="mc-system-focus">'+systemFocus(items)+'</span>'+systemTickHtml(items[0])+'<span class="mc-system-tags"><b class="mc-priority-pill is-'+esc(priorityKey)+'">'+esc(priorityLabel(priority))+'</b><b class="mc-order-count">'+items.length+' ORDER'+(items.length===1?'':'S')+'</b></span><span class="mc-expand-mark" aria-hidden="true"><span class="mc-expand-closed">VIEW ORDERS ▾</span><span class="mc-expand-open">HIDE ORDERS ▴</span></span></summary><div class="mc-system-order-body"><div class="mc-order-pairs"></div></div>';
      const pairs=card.querySelector('.mc-order-pairs');
      const copyButton=card.querySelector('.mc-copy-system');
      if(copyButton)bindSystemCopy(copyButton,card.querySelector('.mc-system-name-line em'),system);
      items.forEach((order,i)=>{
        const pair=document.createElement('div');pair.className='mc-order-pair';
        if(order===jump?.order){
          pair.tabIndex=-1;
          jumpTarget=pair;
        }
        pair.append(orderBrief(order,i,payload?.rewardPolicies?.[order.id]||null));
        if(spec(order).type){
          const evidence=personalOrderEvidence(order,payload.cycleId,frontierPayload,frontierReadAt);
          const verified=evidence?.total||null;
          const verifiedSquad=reportPayload?.verifiedSummaries?.[order.id]||null;
          const summary=reportPayload.summaries?.[order.id];
          const relevant=summary?.workCycleId===(cycleFor(order)?.cycleId||payload.cycleId)
            &&summary?.revision===Math.max(1,Math.floor(Number(order.revision)||1));
          pair.append(reportBlock(order,relevant?summary:null,relevant?reportPayload.reports||[]:[],verified,relevant?verifiedSquad:null,relevant?reportPayload.progressCoverage:null,evidence));
        }
        else{const empty=document.createElement('div');empty.className='mc-no-report';empty.innerHTML='<span>REPORTING</span><strong>No report requested</strong><p>Complete this order as briefed.</p>';pair.append(empty);}
        pairs.append(pair);
      });
      list.append(card);
    }
    if(jump)finishLinkedOrder(jumpTarget||notice);
  }

  function bindSystemCopy(button,out,system){
    button.addEventListener('click',async event=>{
      event.preventDefault();event.stopPropagation();
      try{await navigator.clipboard.writeText(system);out.textContent='Copied';}
      catch{out.textContent='Copy failed';}
      setTimeout(()=>out.textContent='',1200);
    });
  }

  function orderBrief(order,index,rewardPolicy=null){
    const el=document.createElement('article');el.className='mc-order-brief';
    const status=order.status&&String(order.status).toLowerCase()!=='active'?'<b>'+esc(order.status)+'</b>':'';
    const copy=briefingCopy(order);
    const cycle=cycleFor(order),target=timerTarget(cycle);
    const timer=cycle&&timedOrder(order)?'<b class="mc-order-reset-pill '+(cycle.phase==='transition'?'is-transition':'')+'">'+esc(cycle.phase==='transition'?'TRANSITION':'TICK IN')+' <span data-cycle-target="'+esc(target||'')+'">'+esc(countdown(target))+'</span></b>':'';
    const hint=targetHint(order);
    const title=shortTitle(order);
    const published=[String(order.task||'').trim(),String(order.detail||'').trim()]
      .filter((value,index,values)=>value&&value!==title&&value!==copy&&values.indexOf(value)===index);
    const system=String(order.system||'').trim();
    const destination=system&&system!=='Squad-wide'?'<div class="mc-order-destination"><strong>'+esc(system)+'</strong><button type="button" class="mc-order-copy-system" aria-label="Copy system name '+esc(system)+'">Copy system</button><span aria-live="polite"></span></div>':'';
    const instructions=published.length?'<div class="mc-published-instructions"><strong>Published instructions</strong>'+published.map(value=>'<p>'+esc(value)+'</p>').join('')+'</div>':'';
    el.innerHTML='<div class="mc-order-brief-top"><span>ORDER '+(index+1)+'</span>'+(order.priority?'<b>'+esc(order.priority)+'</b>':'')+status+timer+'</div><div class="mc-order-brief-main"><div class="mc-order-target"><strong>'+esc(factionDisplay(order.faction))+'</strong><h3>'+esc(shortTitle(order))+'</h3>'+(hint?'<small class="mc-order-target-hint">'+esc(hint)+'</small>':'')+'</div><div class="mc-order-copy"><p>'+esc(copy)+'</p></div></div>'+destination+instructions+rewardPolicyHtml(order,rewardPolicy);
    const copyButton=el.querySelector('.mc-order-copy-system');
    if(copyButton)bindSystemCopy(copyButton,el.querySelector('.mc-order-destination span'),system);
    return el;
  }

  function recentPersonalRead(readAt,now=Date.now()){
    return Number.isFinite(readAt)&&Number.isFinite(now)&&now-readAt>=-5000&&now-readAt<=600000;
  }

  // Use only the signed-in commander's already-returned personal status.
  // Same order/cycle is evidence of co-presence, NEVER of a duplicate action.
  function personalOrderEvidence(order,publishedCycleId,payload,readAt,now=Date.now()){
    const workCycleId=cycleFor(order)?.cycleId||publishedCycleId;
    const type=spec(order).type,unit=type==='inf'?'INF':CREDIT_TYPES.has(type)?'M Cr':null;
    const revision=Math.max(1,Math.floor(Number(order?.revision)||1));
    if(!unit||!order?.id||!publishedCycleId||!workCycleId||payload?.connected!==true||
       payload.orderCycleId!==publishedCycleId||!recentPersonalRead(readAt,now))return null;
    const same=row=>row?.orderId===order.id&&row.sourceCycleId===workCycleId&&row.revision===revision&&
      row.type===type&&row.unit===unit&&Number.isFinite(row.contribution)&&row.contribution>0;
    const totals=(Array.isArray(payload.verifiedOrders)?payload.verifiedOrders:[]).filter(same);
    if(totals.length!==1)return null;
    const recent=[];
    for(const event of (Array.isArray(payload.recentEvents)?payload.recentEvents:[]).slice(0,20)){
      const matches=(Array.isArray(event?.orderMatches)?event.orderMatches:[]).filter(same);
      const at=Date.parse(event?.timestamp||'');
      if(!matches.length||!Number.isFinite(at)||at>now+5000)continue;
      // A total can include several faction effects in a single journal event.
      // No occurrence IDs or other-member data are exposed by this view.
      const contribution=matches.reduce((sum,row)=>sum+row.contribution,0);
      if(Number.isFinite(contribution)&&contribution>0)recent.push({timestamp:new Date(at).toISOString(),contribution});
    }
    recent.sort((a,b)=>b.timestamp.localeCompare(a.timestamp));
    return {total:totals[0],workCycleId,readAt,recent:recent.slice(0,5),recentMore:Math.max(0,recent.length-5)};
  }

  function manualComparison(order,summary,reports,evidence,manual){
    if(!evidence||!['complete','partial'].includes(manual)||summary?.workCycleId!==evidence.workCycleId||summary?.revision!==evidence.total.revision)return null;
    const type=spec(order).type;
    const rows=reports.filter(r=>r?.orderId===order.id&&r.workCycleId===evidence.workCycleId&&
      r.reportType===type&&Number.isFinite(r.score)&&r.score>0);
    if(!rows.length)return null;
    const total=rows.reduce((sum,r)=>sum+r.score,0);
    if(!Number.isFinite(total)||total<=0)return null;
    return {manualTotal:total,...evidence};
  }

  function preciseAmount(value,unit){
    return new Intl.NumberFormat(undefined,{maximumFractionDigits:6}).format(value)+' '+unit;
  }

  function comparisonMarkup(review){
    if(!review)return '';
    const unit=review.total.unit;
    const rows=review.recent.map(row=>'<li><span>'+esc(reportStamp(row.timestamp))+'</span><b>'+esc(preciseAmount(row.contribution,unit))+'</b></li>').join('');
    return '<aside class="mc-manual-comparison"><strong>Possible overlap · review your reports</strong>'+
      '<div class="mc-compare-values"><span>Manual records shown <b>'+esc(preciseAmount(review.manualTotal,unit))+'</b></span>'+
      '<span>Scout verified <b>'+esc(preciseAmount(review.total.contribution,unit))+'</b></span></div>'+
      '<small>Same order and work cycle · Scout read '+esc(localStamp(new Date(review.readAt).toISOString()))+'</small>'+
      '<p>These may be separate actions. Compare the evidence before editing or deleting a manual report; no contribution or reward was changed.</p>'+
      (rows?'<details class="mc-comparison-events"><summary>Recent matching Scout activity</summary><ul>'+rows+'</ul>'+
       '<small>'+(review.recentMore?'Showing 5 of '+(5+review.recentMore)+' matches in the recent list. ':'')+
       'Recent activity is limited, not a complete journal history.</small></details>':
       '<small>No matching details in the recent activity list; totals are not proof of overlap.</small>')+
      '</aside>';
  }

  function clearManualComparison(node){
    node.querySelector('.mc-manual-comparison')?.remove();
    const hint=node.querySelector('.mc-manual-review-hint');
    if(hint){hint.textContent='Only report work Scout did not capture';hint.classList.remove('mc-manual-review-hint');}
  }

  function reportBlock(order,summary,reports=[],verified=null,verifiedSquad=null,coverage=null,evidence=null){
    const s=spec(order),squad=summary?.squad||{},viewer=summary?.viewer||{},manualScore=n(squad.score),mine=n(viewer.score),target=s.target;
    const scoutScore=n(verifiedSquad?.contribution);
    const trackedScore=manualScore+scoutScore;
    const age=Date.now()-Date.parse(coverage?.observedAt||'');
    const fresh=Number.isFinite(age)&&age>=-5000&&age<=600000;
    const manual=fresh?coverage?.manual?.state||'unavailable':'unavailable',scout=fresh?coverage?.verified?.state||'unavailable':'unavailable';
    const complete=['complete','no_sources'].includes(manual)&&scout==='complete';
    const known=manual==='complete'||manual==='partial'||scout==='complete'||scout==='partial';
    const qualification=complete?'All known stores read · not full journal coverage':
      scout==='no_sources'?'No linked Scout sources':known?'Incomplete source coverage':'Progress unavailable';
    const stateText=complete?'TRACKED ':known?'RECORDED SUBTOTAL ':'PROGRESS UNAVAILABLE';
    const sourceTime=coverage?.observedAt?localStamp(coverage.observedAt):'';

    const host=document.createElement('section');host.className='mc-report-block';host.dataset.orderId=order.id;if(fresh)host.dataset.progressObservedAt=coverage.observedAt;
    if(s.blitz)host.classList.add('is-blitz');
    const progress=target&&target>0?Math.max(0,Math.min(100,(trackedScore/target)*100)):0;
    const status=!complete?qualification:s.blitz?'OPEN · CONTINUE PUSHING':target!==null&&trackedScore>=target?'TARGET MET':target!==null?fmt(Math.max(0,target-trackedScore))+' remaining':'Reporting open';
    const verifiedLine=verified
      ? '<div class="mc-verified-progress"><span>YOUR SCOUT VERIFIED</span><strong>'+esc(fmt(verified.contribution)+' '+(verified.unit||''))+'</strong>'+(verified.rewardEligible?'<small>Reward preview '+esc(fmt(verified.entitlementMillions))+'M / '+esc(fmt(verified.capMillions))+'M Cr cap · preview only</small>':'<small>Verified contribution · reward rule not active</small>')+'</div>'
      : '';
    const mineReports=reports.filter(report=>String(report.orderId)===String(order.id));
    const review=manualComparison(order,summary,mineReports,evidence,manual);
    if(evidence)host.dataset.personalReadAt=String(evidence.readAt);
    const manualSummary=mineReports.length
      ? mineReports.length+' YOUR REPORT'+(mineReports.length===1?'':'S')
      : 'OPEN IF NEEDED';
    const sourceMeta='<div class="mc-progress-meta mc-progress-sources"><span>Scout verified squad <b>'+(['complete','partial'].includes(scout)?fmt(scoutScore)+' '+label(s.type):'—')+'</b> · '+esc(scout==='no_sources'?'No linked sources':scout==='partial'?'Partial read':scout==='complete'?'Known stores read':'Unavailable')+'</span><span>Manual fallback <b>'+(['complete','partial','no_sources'].includes(manual)?fmt(manualScore)+' '+label(s.type):'—')+'</b> · '+esc(manual==='partial'?'Partial read':manual==='unavailable'?'Unavailable':n(squad.reportCount)+' reports')+'</span></div>';
    const coverageLine='<small class="mc-progress-coverage'+(complete?'':' is-incomplete')+'">'+esc(qualification+(sourceTime?' · '+(coverage?.cacheStatus==='hit'?'Cached Scout read ':'Scout read ')+sourceTime:''))+'</small>';
    host.innerHTML='<div class="mc-report-head"><strong>'+stateText+((complete||known)?fmt(trackedScore)+(target!==null?' / '+fmt(target):'')+' '+label(s.type):'')+'</strong><b>'+esc(status)+'</b></div>'+(complete&&target!==null?'<div class="mc-progress-track"><i style="width:'+progress+'%"></i></div>':'')+coverageLine+sourceMeta+verifiedLine+'<details class="mc-manual-report"><summary><span><strong>MANUAL REPORTING</strong><small'+(review?' class="mc-manual-review-hint"':'')+'>'+(review?'Possible overlap · compare your records':'Only report work Scout did not capture')+'</small></span><b>'+esc(manualSummary)+' <i aria-hidden="true">▾</i></b></summary><div class="mc-manual-report-body">'+comparisonMarkup(review)+'<div class="mc-report-form"></div><div class="mc-report-status" aria-live="polite"></div></div></details>';
    const form=host.querySelector('.mc-report-form');
    let editor=null;
    if(s.type==='cz')editor=czForm(order);
    else if(s.type==='inf')editor=infForm(order);
    else if(CREDIT_TYPES.has(s.type))editor=creditForm(order,s.type);
    if(editor)form.append(editor);
    if(editor&&mineReports.length)form.append(reportHistory(order,editor,s.type,mineReports));
    return host;
  }

  function label(type){
    if(type==='cz')return'CZ pts';
    if(type==='inf')return'INF';
    if(type==='bounties')return'M Cr bounties';
    if(type==='trade')return'M Cr profit';
    if(type==='exploration')return'M Cr exploration';
    return'units';
  }

  function counter(name,labelText){
    const el=document.createElement('div');el.className='mc-counter';el.dataset.counter=name;
    el.innerHTML='<span>'+esc(labelText)+'</span><div><button type="button" data-delta="-1" aria-label="Subtract one '+esc(labelText)+'">−</button><b data-count>0</b><button type="button" data-delta="1" aria-label="Add one '+esc(labelText)+'">+</button></div>';
    el.addEventListener('click',e=>{const b=e.target.closest('[data-delta]');if(!b)return;const v=el.querySelector('[data-count]');v.textContent=String(Math.max(0,n(v.textContent)+n(b.dataset.delta)));updateDraft(el.closest('.mc-inf-form,.mc-cz-form,.mc-credit-form'));});
    return el;
  }

  function czForm(order){
    const wrap=document.createElement('div');wrap.className='mc-cz-form mc-cz-results-form';
    wrap.innerHTML='<div class="mc-report-mode"><button type="button" data-mode="solo" class="is-active">Solo</button><button type="button" data-mode="wing">Wing</button></div><div class="mc-form-label"><strong>REPORT CZ VICTORY</strong><small>Tap one result after each completed instance. Low = 1.0 · Medium = 1.3 · High = 1.6 CZ points.</small></div><div class="mc-cz-result-grid" data-cz-wins></div><div class="mc-cz-wing-note"><strong>Wing mode:</strong> one shared CZ victory counts once for squad progress. Matching wing reports within 3 minutes are joined as participants instead of adding points again.</div><details class="mc-failures"><summary>Report a loss / disconnect</summary><div class="mc-failure-grid"><div><strong>Lost / abandoned</strong><div class="mc-cz-result-grid" data-cz-losses></div></div><div><strong>Full-instance disconnect</strong><div class="mc-cz-result-grid" data-cz-disconnects></div></div></div><small>If one wingmate disconnects but another Mongrel remains and the wing wins, report the shared result as a win — not a disconnect.</small></details><div class="mc-cz-evidence-note">Combat Bonds are supporting Frontier evidence and personal contribution data; they do not determine squad CZ points.</div>';
    const makeButton=(intensity,outcome)=>{
      const points=WEIGHTS[intensity]||0;
      const button=document.createElement('button');
      button.type='button';
      button.className='mc-cz-result-button';
      button.dataset.czResult=outcome;
      button.dataset.czIntensity=intensity;
      const signed=outcome==='win'?'+':'−';
      button.innerHTML='<strong>'+esc(intensity.charAt(0).toUpperCase()+intensity.slice(1))+' '+esc(outcome==='win'?'Win':outcome==='loss'?'Loss':'Disconnect')+'</strong><small>'+signed+fmt(points)+' CZ pts</small>';
      button.addEventListener('click',()=>submitCzResult(order,wrap,outcome,intensity,button));
      return button;
    };
    ['low','medium','high'].forEach(intensity=>wrap.querySelector('[data-cz-wins]').append(makeButton(intensity,'win')));
    ['low','medium','high'].forEach(intensity=>wrap.querySelector('[data-cz-losses]').append(makeButton(intensity,'loss')));
    ['low','medium','high'].forEach(intensity=>wrap.querySelector('[data-cz-disconnects]').append(makeButton(intensity,'disconnect')));
    wrap.querySelectorAll('[data-mode]').forEach(btn=>btn.addEventListener('click',()=>{wrap.querySelectorAll('[data-mode]').forEach(x=>x.classList.toggle('is-active',x===btn));}));
    return wrap;
  }

  function infForm(order){
    const wrap=document.createElement('div');wrap.className='mc-inf-form';
    wrap.innerHTML='<div class="mc-report-entry-layout"><div class="mc-entry-controls"><div class="mc-form-label mc-form-label-compact"><strong>REPORT INF</strong><small>Tap the reward received.</small></div><div class="mc-inf-rewards"></div></div><aside class="mc-report-action-panel"><div class="mc-action-panel-head"><span>THIS REPORT</span><button type="button" class="mc-reset-report">Reset</button></div><strong data-draft>0 INF</strong><button type="button" class="mc-cancel-edit" hidden>Cancel edit</button><button type="button" class="btn btn-primary mc-submit-report">Submit Report</button></aside></div>';
    const rewards=wrap.querySelector('.mc-inf-rewards');
    [['inf2','+2 INF'],['inf3','+3 INF'],['inf4','+4 INF'],['inf5','+5 INF']].forEach(([k,l])=>rewards.append(counter(k,l)));
    wrap.querySelector('.mc-reset-report').addEventListener('click',()=>resetReport(wrap));
    wrap.querySelector('.mc-cancel-edit').addEventListener('click',()=>cancelEdit(wrap));
    wrap.querySelector('.mc-submit-report').addEventListener('click',()=>submit(order,wrap,'inf'));
    return wrap;
  }

  function creditForm(order,type){
    const copy={
      bounties:{title:'REPORT BOUNTIES',note:'Redeemed voucher value.'},
      trade:{title:'REPORT TRADE',note:'Profit, not gross sales.'},
      exploration:{title:'REPORT EXPLORATION',note:'Universal Cartographics sale value.'},
    }[type];
    const wrap=document.createElement('div');wrap.className='mc-credit-form';wrap.dataset.reportType=type;
    wrap.innerHTML='<div class="mc-report-entry-layout mc-credit-layout"><div class="mc-entry-controls"><div class="mc-form-label"><strong>'+esc(copy.title)+'</strong><small>'+esc(copy.note)+'</small></div><div class="mc-credit-controls"><label class="mc-credit-entry"><span>Amount</span><div><input type="number" min="0" max="100000" step="0.1" value="0" inputmode="decimal" data-credit-amount><b>M Cr</b></div></label><div class="mc-credit-quick"><button type="button" data-credit-delta="-5">−5M</button><button type="button" data-credit-delta="-1">−1M</button><button type="button" data-credit-delta="1">+1M</button><button type="button" data-credit-delta="5">+5M</button><button type="button" data-credit-delta="10">+10M</button></div></div></div><aside class="mc-report-action-panel"><div class="mc-action-panel-head"><span>THIS REPORT</span><button type="button" class="mc-reset-report">Reset</button></div><strong data-draft>0 M Cr</strong><button type="button" class="mc-cancel-edit" hidden>Cancel edit</button><button type="button" class="btn btn-primary mc-submit-report">Submit Report</button></aside></div>';
    const input=wrap.querySelector('[data-credit-amount]');
    wrap.querySelector('.mc-reset-report').addEventListener('click',()=>resetReport(wrap));
    wrap.querySelector('.mc-cancel-edit').addEventListener('click',()=>cancelEdit(wrap));
    input.addEventListener('input',()=>updateDraft(wrap));
    wrap.querySelector('.mc-credit-quick').addEventListener('click',e=>{const btn=e.target.closest('[data-credit-delta]');if(!btn)return;input.value=String(Math.max(0,Math.round((n(input.value)+n(btn.dataset.creditDelta))*10)/10));updateDraft(wrap);});
    wrap.querySelector('.mc-submit-report').addEventListener('click',()=>submit(order,wrap,type));
    return wrap;
  }

  function reportHistory(order,editor,type,reports){
    const details=document.createElement('details');details.className='mc-my-reports';
    details.innerHTML='<summary><span>MY SUBMITTED REPORTS</span><b>'+reports.length+'</b></summary><div class="mc-my-report-list"></div>';
    const list=details.querySelector('.mc-my-report-list');
    reports.slice().sort((a,b)=>String(b.updatedAt||'').localeCompare(String(a.updatedAt||''))).forEach(report=>{
      const row=document.createElement('div');row.className='mc-my-report-row';
      const legacyNote=report.legacy&&Number(report.submissions||1)>1?' · combined prior total':'';
      const participantNote=report.czResult&&Array.isArray(report.participants)&&report.participants.length>1?' · '+report.participants.length+' wing reporters':'';
      const stamp=report.czResult?(report.createdAt||report.updatedAt):(report.updatedAt||report.createdAt);
      row.innerHTML='<div><strong>'+esc(reportAmount(report))+'</strong><small>'+esc(reportStamp(stamp))+esc(participantNote)+esc(legacyNote)+'</small></div><div class="mc-my-report-actions">'+(report.canEdit?'<button type="button" data-edit-report>Edit</button>':'')+(report.canDelete?'<button type="button" data-delete-report>Delete</button>':'')+'</div>';
      row.querySelector('[data-edit-report]')?.addEventListener('click',()=>beginEdit(editor,type,report));
      row.querySelector('[data-delete-report]')?.addEventListener('click',()=>deleteSubmittedReport(report,editor.closest('.mc-report-block')));
      list.append(row);
    });
    return details;
  }

  function reportAmount(report){
    if(report.reportType==='inf')return fmt(report.score)+' INF';
    if(CREDIT_TYPES.has(report.reportType))return fmt(report.score)+' M Cr';
    if(report.reportType==='cz'&&report.czResult){
      const intensity=String(report.czResult.intensity||'').toLowerCase();
      const outcome=String(report.czResult.outcome||'').toLowerCase();
      const label=(intensity?intensity.charAt(0).toUpperCase()+intensity.slice(1):'CZ')+' '+(outcome==='win'?'win':outcome==='loss'?'loss':'disconnect');
      return label+' · '+(report.score>0?'+':'')+fmt(report.score)+' CZ pts'+(report.mode==='wing'?' · Wing':'');
    }
    if(report.reportType==='cz')return fmt(report.score)+' CZ pts';
    return fmt(report.score)+' units';
  }

  function reportStamp(value){
    if(!value)return'Report submitted';
    const date=new Date(value);
    if(Number.isNaN(date.getTime()))return'Report submitted';
    return date.toLocaleString([],{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
  }

  function beginEdit(form,type,report){
    resetReport(form);
    form.dataset.editReportId=report.id;
    if(type==='inf'){
      for(const key of ['inf2','inf3','inf4','inf5']){
        const value=form.querySelector('[data-counter="'+key+'"] [data-count]');
        if(value)value.textContent=String(n(report.counts?.[key]));
      }
    }else if(CREDIT_TYPES.has(type)){
      const input=form.querySelector('[data-credit-amount]');
      if(input)input.value=String(n(report.counts?.millions));
    }else if(type==='cz'){
      for(const key of ['low','medium','high','lossLow','lossMedium','lossHigh','disconnectLow','disconnectMedium','disconnectHigh']){
        const value=form.querySelector('[data-counter="'+key+'"] [data-count]');
        if(value)value.textContent=String(n(report.counts?.[key]));
      }
      form.querySelectorAll('[data-mode]').forEach(btn=>btn.classList.toggle('is-active',btn.dataset.mode===(report.mode==='wing'?'wing':'solo')));
      const bonds=form.querySelector('.mc-bonds');
      if(bonds){bonds.setAttribute('aria-pressed',String(Boolean(report.bondsRedeemed)));bonds.textContent=report.bondsRedeemed?'✓ Combat Bonds redeemed':'Combat Bonds not redeemed';}
    }
    setEditUi(form,true);
    updateDraft(form);
    form.scrollIntoView({behavior:'smooth',block:'nearest'});
  }

  function setEditUi(form,editing){
    const submitButton=form.querySelector('.mc-submit-report');
    const cancel=form.querySelector('.mc-cancel-edit');
    const labelNode=form.querySelector('.mc-action-panel-head>span');
    if(submitButton)submitButton.textContent=editing?'Save Changes':'Submit Report';
    if(cancel)cancel.hidden=!editing;
    if(labelNode)labelNode.textContent=editing?'EDITING REPORT':'THIS REPORT';
    if(!editing)delete form.dataset.editReportId;
  }

  function cancelEdit(form){
    setEditUi(form,false);
    resetReport(form);
  }

  async function deleteSubmittedReport(report,block){
    if(!window.confirm('Delete this submitted report? Squad progress will be recalculated immediately.'))return;
    const status=block.querySelector('.mc-report-status');
    status.textContent='Deleting report…';status.dataset.state='working';
    try{
      const response=await fetch('/api/operations/order-reports',{method:'DELETE',credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json','Content-Type':'application/json','X-Mongrels-Request':'daily-order-report'},body:JSON.stringify({reportId:report.id})});
      const data=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(data.error||'report_delete_failed');
      status.textContent='Report deleted. Squad progress updated.';status.dataset.state='success';
      if(!applyReportMutation(data))setTimeout(load,180);
    }catch(error){
      console.error(error);status.textContent='Could not delete report. Please try again.';status.dataset.state='error';
    }
  }

  function resetReport(form){
    form.querySelectorAll('[data-count]').forEach(value=>{value.textContent='0';});
    const input=form.querySelector('[data-credit-amount]');
    if(input)input.value='0';
    form.querySelectorAll('[data-mode]').forEach(btn=>btn.classList.toggle('is-active',btn.dataset.mode==='solo'));
    const bonds=form.querySelector('.mc-bonds');
    if(bonds){bonds.setAttribute('aria-pressed','false');bonds.textContent='Combat Bonds not redeemed';}
    updateDraft(form);
  }

  function collect(form,type){
    const value=name=>n(form.querySelector('[data-counter="'+name+'"] [data-count]')?.textContent);
    if(type==='inf')return{inf:{inf2:value('inf2'),inf3:value('inf3'),inf4:value('inf4'),inf5:value('inf5')}};
    if(CREDIT_TYPES.has(type))return{millions:Math.max(0,n(form.querySelector('[data-credit-amount]')?.value))};
    return{mode:form.querySelector('[data-mode].is-active')?.dataset.mode||'solo',bondsRedeemed:form.querySelector('.mc-bonds')?.getAttribute('aria-pressed')==='true',cz:{low:value('low'),medium:value('medium'),high:value('high'),lossLow:value('lossLow'),lossMedium:value('lossMedium'),lossHigh:value('lossHigh'),disconnectLow:value('disconnectLow'),disconnectMedium:value('disconnectMedium'),disconnectHigh:value('disconnectHigh')}};
  }

  function updateDraft(form){
    if(!form)return;const draft=form.querySelector('[data-draft]');if(!draft)return;
    const failureBadge=form.querySelector('[data-failure-total]');
    if(form.classList.contains('mc-inf-form')){
      const x=collect(form,'inf').inf;draft.textContent=(x.inf2*2+x.inf3*3+x.inf4*4+x.inf5*5)+' INF';return;
    }
    if(form.classList.contains('mc-credit-form')){
      const type=form.dataset.reportType, amount=collect(form,type).millions;
      draft.textContent=fmt(amount)+' M Cr';return;
    }
    const c=collect(form,'cz').cz;
    const score=(c.low-c.lossLow-c.disconnectLow)*WEIGHTS.low+(c.medium-c.lossMedium-c.disconnectMedium)*WEIGHTS.medium+(c.high-c.lossHigh-c.disconnectHigh)*WEIGHTS.high;
    draft.textContent=(Math.round(score*10)/10).toFixed(1)+' net CZ pts';
    if(failureBadge)failureBadge.textContent=String(c.lossLow+c.lossMedium+c.lossHigh+c.disconnectLow+c.disconnectMedium+c.disconnectHigh);
  }

  async function submitCzResult(order,form,outcome,intensity,button){
    const block=form.closest('.mc-report-block'),status=block?.querySelector('.mc-report-status');
    if(!block||!status)return;
    const mode=form.querySelector('[data-mode].is-active')?.dataset.mode||'solo';
    const buttons=[...form.querySelectorAll('[data-cz-result]')];
    buttons.forEach(node=>node.disabled=true);
    status.textContent='Recording '+intensity+' CZ '+outcome+'…';status.dataset.state='working';
    try{
      const response=await fetch('/api/operations/order-reports',{
        method:'POST',credentials:'same-origin',cache:'no-store',
        headers:{Accept:'application/json','Content-Type':'application/json','X-Mongrels-Request':'daily-order-report'},
        body:JSON.stringify({orderId:order.id,mode,czResult:{outcome,intensity}}),
      });
      const data=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(data.error||'report_failed');
      if(data.action==='joined-wing-result'){
        status.textContent='Matched the shared wing CZ. You were added as a participant; squad points counted once.';
      }else if(data.action==='duplicate-result'){
        status.textContent='That CZ result already appears to be reported. No additional squad points were added.';
      }else{
        const points=WEIGHTS[intensity]||0,sign=outcome==='win'?'+':'−';
        status.textContent=(intensity.charAt(0).toUpperCase()+intensity.slice(1))+' CZ '+outcome+' recorded · '+sign+fmt(points)+' squad points.';
      }
      status.dataset.state='success';
      if(!applyReportMutation(data))setTimeout(load,180);
    }catch(error){
      console.error(error);
      status.textContent='Could not save CZ result. Please try again.';
      status.dataset.state='error';
      buttons.forEach(node=>node.disabled=false);
      if(button)button.focus();
    }
  }

  async function submit(order,form,type){
    const block=form.closest('.mc-report-block'),status=block.querySelector('.mc-report-status'),button=form.querySelector('.mc-submit-report');
    const reportId=form.dataset.editReportId||'';
    const editing=Boolean(reportId);
    button.disabled=true;status.textContent=editing?'Saving changes…':'Submitting report…';status.dataset.state='working';
    try{
      const body={orderId:order.id,...collect(form,type),...(editing?{reportId}:{})};
      const response=await fetch('/api/operations/order-reports',{method:editing?'PATCH':'POST',credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json','Content-Type':'application/json','X-Mongrels-Request':'daily-order-report'},body:JSON.stringify(body)});
      const data=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(data.error||'report_failed');
      status.textContent=editing?'Report updated. Squad progress recalculated.':'Report added to squad progress.';status.dataset.state='success';
      setEditUi(form,false);resetReport(form);
      if(!applyReportMutation(data))setTimeout(load,180);
    }catch(error){console.error(error);status.textContent=error.message==='empty_report'?'Add a result before saving.':'Could not save report. Please try again.';status.dataset.state='error';button.disabled=false;}
  }

  frontierSync?.addEventListener('click',syncFrontierActivity);
  function schedule(){clearTimeout(refreshTimer);refreshTimer=setTimeout(load,80);}
  window.addEventListener('hashchange',()=>{
    if(location.hash!=='#daily-orders'&&(jumpObserver||jumpFrame!==null)){stopLinkedReveal();jumpHandled=true;}
  });
  window.addEventListener('pagehide',()=>{if(cycleTimer)clearInterval(cycleTimer);cycleTimer=null;stopLinkedReveal();});
  window.addEventListener('mongrels:orders-loaded',event=>{if(event.detail?.authenticated)schedule();});
  // The legacy controller owns access and the first orders read. Do not
  // race that read; only recover an already-authorized render if its event
  // fired before this script finished loading.
  if(memberPanel&&!memberPanel.hidden)schedule();
})();