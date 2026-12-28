/* One commodity, one carrier, advisory custody accounting. No network or persistence. */
(() => {
  const MAX_TARGET=128000000,MAX_HOLD=100000,MAX_MARKETS=20,MAX_FRAGMENT=18000;
  const clean=(x,max=160)=>typeof x==='string'?x.trim().slice(0,max):'';
  const key=x=>clean(x).toLowerCase().replace(/\s+/g,' ');
  const fmt=x=>x.toLocaleString('en-US');
  const whole=(x,min,max)=>typeof x==='number'&&Number.isSafeInteger(x)&&x>=min&&x<=max;
  const integer=(x,min,max)=>{const v=String(x??'').trim();return /^\d+$/.test(v)&&whole(Number(v),min,max)?Number(v):null;};
  const time=x=>typeof x==='string'?Date.parse(x):NaN;
  const PHASES=Object.freeze({unknown:'Location unconfirmed',origin:'At loading location',transit:'In transit',destination:'At destination'});
  function calculate(raw){
    const target=integer(raw?.target,1,MAX_TARGET),origin=integer(raw?.originStock,0,MAX_TARGET),aboard=integer(raw?.aboard,0,MAX_HOLD),
      staged=integer(raw?.destinationStock,0,MAX_TARGET),delivered=integer(raw?.delivered,0,MAX_TARGET);
    const free=integer(raw?.free,0,MAX_HOLD),desired=integer(raw?.desired,1,MAX_HOLD),phase=raw?.phase;
    if(target===null||[origin,aboard,staged,delivered].some(x=>x===null)||!Object.hasOwn(PHASES,phase))
      return {error:'Enter the total target and all four separate cargo quantities (enter 0 only when confirmed).'};
    if((String(raw.free??'').trim()&&free===null)||(String(raw.desired??'').trim()&&desired===null))return {error:'Enter valid free carrier capacity and optional lift target.'};
    const accounted=origin+aboard+staged+delivered;
    if(accounted>target)return {error:'Cargo quantities exceed the operation target. Reconcile the four custody quantities; count each ton once.'};
    const toAcquire=target-accounted,carrierNeed=target-delivered-staged,toLoad=carrierNeed-aboard,finalNeed=target-delivered;
    let lift=null;
    if(phase==='origin'&&free!==null){
      const limit=Math.min(carrierNeed,aboard+free);
      if(aboard+free>MAX_HOLD)return {error:'Aboard cargo plus free space exceeds the supported capacity limit.'};
      if(desired!==null&&(desired<aboard||desired>limit))return {error:'Desired lift must fit carrier space, include cargo already aboard and not exceed the remaining carrier requirement.'};
      lift=desired??limit;
    }else if(phase==='transit'||phase==='destination')lift=aboard;
    const loadNow=phase==='origin'&&raw.access===true&&lift!==null?Math.min(origin,lift-aboard):0;
    const toLoadThisLift=phase==='origin'&&lift!==null?lift-aboard:null;
    const later=lift===null?null:carrierNeed-lift;
    const departureReview=phase==='origin'&&raw.access===true&&raw.departure===true&&lift!==null&&lift>0&&aboard===lift;
    const unloadNow=phase==='destination'&&raw.access===true?aboard:0;
    const deliverNow=raw.finalAccess===true?staged:0;
    return{target,origin,aboard,staged,delivered,accounted,toAcquire,toLoad,carrierNeed,finalNeed,free,lift,toLoadThisLift,later,loadNow,unloadNow,deliverNow,departureReview,phase};
  }
  // Explicit fragment-only handoff, never treated as acquired cargo.
  function normalizeSourcing(raw){
    if(raw?.v!==1||!clean(raw.commodity)||!clean(raw.reference)||!Number.isFinite(time(raw.fetchedAt))||
      !whole(raw.maxAge,1,20160)||!whole(raw.target,1,MAX_TARGET)||!whole(raw.proposed,1,raw.target)||
      !whole(raw.short,0,raw.target)||raw.proposed+raw.short!==raw.target||!Array.isArray(raw.markets)||!raw.markets.length||raw.markets.length>MAX_MARKETS)return null;
    const markets=[],ids=new Set();let total=0;
    for(const r of raw.markets){
      const id=clean(r?.id,80),system=clean(r?.system),station=clean(r?.station);
      if(!id||ids.has(id)||!system||!station||!whole(r.tons,1,MAX_TARGET)||!Number.isFinite(time(r.observedAt)))return null;
      ids.add(id);total+=r.tons;markets.push({id,system,station,tons:r.tons,observedAt:r.observedAt});
    }
    if(total!==raw.proposed)return null;
    // Geometry suggestions are advisory only; don't allow a malformed optional
    // suggestion to invalidate a valid purchase proposal.
    const r=raw.suggestion;
    const boundedDistance=x=>typeof x==='number'&&Number.isFinite(x)&&x>=0&&x<=Number.MAX_SAFE_INTEGER;
    const suggestion=r&&clean(r.hub)&&boundedDistance(r.haulLy)&&whole(r.loads,1,raw.proposed)&&r.plannedTons===raw.proposed&&
      ['Combined residual pickups','Separate-market shuttles'].includes(r.method)&&
      (r.carrierLy===null||(boundedDistance(r.carrierLy)&&clean(r.destination)))?
      {hub:clean(r.hub),haulLy:r.haulLy,loads:r.loads,method:r.method,carrierLy:r.carrierLy,destination:clean(r.destination),plannedTons:r.plannedTons}:null;
    return {v:1,commodity:clean(raw.commodity,100),reference:clean(raw.reference),fetchedAt:raw.fetchedAt,maxAge:raw.maxAge,target:raw.target,
      proposed:raw.proposed,short:raw.short,partial:raw.partial===true,markets,...(suggestion?{suggestion}:{})};
  }
  function sourceLink(raw){
    const s=normalizeSourcing(raw);if(!s)return null;const fragment=encodeURIComponent(JSON.stringify(s));
    return fragment.length<=MAX_FRAGMENT?'/member/#carrier-staging='+fragment:null;
  }
  function decodeSource(hash){
    if(typeof hash!=='string'||!hash.startsWith('#carrier-staging='))return null;
    const fragment=hash.slice('#carrier-staging='.length);if(fragment.length>MAX_FRAGMENT)return null;
    try{return normalizeSourcing(JSON.parse(decodeURIComponent(fragment)));}catch{return null;}
  }
  function normalizeBoard(raw){
    if(!raw||!['loading','unloading'].includes(raw.activity)||!clean(raw.carrier)||!clean(raw.commodity))return null;
    return {carrier:clean(raw.carrier),commodity:clean(raw.commodity,100),activity:raw.activity,current:clean(raw.current),destination:clean(raw.destination),
      remaining:whole(raw.remaining,1,MAX_TARGET)?raw.remaining:null,updated:clean(raw.updated,100)};
  }
  let controller=null;
  function connect(root){
    if(!root)return null;
    const $=s=>root.querySelector(s),el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;};
    const form=$('[data-stage-form]'),fields=Object.fromEntries(['carrier','commodity','originSystem','destinationSystem','target','originStock','aboard','destinationStock','delivered','free','desired','phase','access','departure','finalAccess'].map(k=>[k,form.elements.namedItem(k)]));
    const source=$('[data-stage-source]'),boardStatus=$('[data-stage-board]'),boardClear=$('[data-stage-board-clear]'),marketStatus=$('[data-stage-market-status]'),
      marketList=$('[data-stage-markets]'),useTarget=$('[data-stage-use-target]'),routeInfo=$('[data-stage-route-info]'),useHub=$('[data-stage-use-hub]'),sourceClear=$('[data-stage-source-clear]'),metrics=$('[data-stage-metrics]'),
      timeline=$('[data-stage-timeline]'),status=$('[data-stage-status]'),copy=$('[data-stage-copy]'),copyStatus=$('[data-stage-copy-status]');
    let board=null,boardStale=false,sourcing=null,plan=null,importError=false;
    const read=()=>Object.fromEntries(Object.entries(fields).map(([k,x])=>[k,x.type==='checkbox'?x.checked:x.value]));
    const invalidateCrew=()=>globalThis.MongrelCrewPlanner?.invalidate('staging');
    const reveal=()=>{root.open=true;if(!globalThis.MongrelMemberWorkspace?.reveal(root.id))requestAnimationFrame(()=>root.scrollIntoView({block:'start',behavior:'smooth'}));};
    function resetChecks(){fields.access.checked=false;fields.departure.checked=false;fields.finalAccess.checked=false;}
    function renderSources(){
      boardClear.hidden=!board;
      boardStatus.textContent=board?('Carrier board context: '+board.carrier+' · '+board.activity+' '+board.commodity+
        (board.remaining===null?' · quantity unconfirmed':' · '+fmt(board.remaining)+' t posted remaining for this activity')+
        ' · post updated '+(board.updated||'unknown')+(boardStale?' · Board changed/unavailable; select current post or detach.':' · Not an operation total or cargo confirmation.')):'Manual carrier context. Enter current information from the owner/game.';
      boardStatus.classList.toggle('stage-warning',boardStale);
      source.hidden=!sourcing&&!importError;sourceClear.hidden=!sourcing&&!importError;
      useTarget.hidden=!sourcing||Boolean(fields.target.value.trim());marketList.replaceChildren();
      const suggested=sourcing?.suggestion;
      routeInfo.hidden=!suggested;useHub.hidden=!suggested||Boolean(fields.originSystem.value.trim());
      routeInfo.textContent=suggested?'Geometry suggestion: '+suggested.hub+' · '+fmt(suggested.haulLy)+' ly estimated geometric pickup distance · '+fmt(suggested.loads)+' loads'+(suggested.carrierLy===null?' · carrier leg unknown':' · '+fmt(suggested.carrierLy)+' ly direct to '+suggested.destination)+'. Compare only; not a plotted route or confirmed carrier location.':'';
      if(!sourcing){marketStatus.textContent=importError?'Imported proposal was invalid or exceeded the supported size.':'';return;}
      marketStatus.textContent='Imported purchase proposal: '+fmt(sourcing.proposed)+' / '+fmt(sourcing.target)+' t planned · '+fmt(sourcing.short)+' t short · '+sourcing.commodity+
        ' · snapshot '+new Date(time(sourcing.fetchedAt)).toLocaleString()+(sourcing.partial?' · partial/cache/capped results':'')+'. Proposed purchases are NOT counted as acquired cargo.';
      const now=Date.now();
      for(const r of sourcing.markets){
        const age=now-time(r.observedAt),old=age>sourcing.maxAge*60000||age< -60000;
        marketList.append(el('li','',r.station+' · '+r.system+' — '+fmt(r.tons)+' t proposed · observed '+new Date(time(r.observedAt)).toLocaleString()+(old?' · Recheck: outside search age limit':'')));
      }
    }
    function readyIdentity(v){return clean(v.carrier)&&clean(v.commodity)&&clean(v.originSystem)&&clean(v.destinationSystem);}
    function sendStage(kind,quantity,title,place){
      if(!plan||boardStale||!quantity)return;const v=read();if(!readyIdentity(v))return;
      globalThis.MongrelCrewPlanner?.useSource({kind:'staging',stage:kind,target:quantity,title:clean(v.commodity)+' · '+title+' · '+clean(v.carrier),place,
        snapshot:'Manual carrier staging inputs',note:'One stage only; '+fmt(quantity)+' t based on entered custody and availability, not a reservation or verified delivery.'});
    }
    function render(){
      renderSources();metrics.replaceChildren();timeline.replaceChildren();copyStatus.textContent='';copy.hidden=true;plan=null;
      const v=read(),calc=calculate(v);
      if(!readyIdentity(v)){status.textContent='Enter carrier, commodity, loading system and destination system.';return;}
      if(boardStale){status.textContent='Carrier context changed; reselect a current post or detach it before using the staging proposal.';return;}
      if(board&&(key(v.carrier)!==key(board.carrier)||key(v.commodity)!==key(board.commodity))){status.textContent='Carrier or commodity differs from the selected board context. Detach it or reconcile inputs.';return;}
      if(sourcing&&key(v.commodity)!==key(sourcing.commodity)){status.textContent='Imported sourcing proposal is for a different commodity. Detach it or correct the commodity.';return;}
      if(calc.error){status.textContent=calc.error;return;}
      plan=calc;
      const metric=(name,value,warn=false)=>{const item=el('div',warn?'crew-metric crew-metric-warning':'crew-metric');item.append(el('span','',name),el('strong','',value));metrics.append(item);};
      metric('Operation target',fmt(plan.target)+' t');metric('Delivered',fmt(plan.delivered)+' t');metric('Awaiting acquisition',fmt(plan.toAcquire)+' t',plan.toAcquire>0);
      metric('Current lift',plan.lift===null?'Unknown':fmt(plan.lift)+' t');metric('Needs later lift(s)',plan.later===null?'Unknown':fmt(plan.later)+' t',plan.later>0);
      const stage=(name,quantity,note,action=null)=>{
        const card=el('article','stage-card'),head=el('div','crew-allocation-head');head.append(el('strong','',name),el('strong','crew-allocation-tons',quantity));card.append(head,el('p','wmm-muted',note));
        if(action&&action.quantity>0&&globalThis.MongrelCrewPlanner){
          const button=el('button','btn btn-ghost','Plan crew workload');button.type='button';button.dataset.stageCrew=action.kind;
          button.addEventListener('click',()=>sendStage(action.kind,action.quantity,name,action.place));card.append(button);
        }
        timeline.append(card);
      };
      stage('Acquire remaining cargo',fmt(plan.toAcquire)+' t',fmt(plan.origin)+' t entered at loading location, not yet aboard. Proposed purchases are not stock.',{kind:'acquisition',quantity:plan.toAcquire,place:clean(v.originSystem)});
      stage('Load current lift',plan.toLoadThisLift===null?'Not planned':fmt(plan.toLoadThisLift)+' t still to load',
        fmt(plan.toLoad)+' t still needs loading across the operation. '+(plan.phase!=='origin'?'Carrier not confirmed at loading location.':plan.free===null?'Confirm free carrier space.':!v.access?'Confirm current docking/transfer access.':fmt(plan.loadNow)+' t can be loaded now from entered acquired stock.'),
        {kind:'carrier_loading',quantity:plan.loadNow,place:clean(v.originSystem)});
      stage('Carrier transfer',plan.departureReview?'Ready for owner review':PHASES[plan.phase],fmt(plan.aboard)+' t entered aboard. '+
        (plan.departureReview?'Entered lift target met; owner independently confirms departure.':plan.phase==='origin'?'Requires planned lift loaded, access, and owner fuel/schedule confirmation.':'No movement or ETA inferred.')+' '+clean(v.originSystem)+' → '+clean(v.destinationSystem)+'.');
      stage('Unload at destination',fmt(plan.unloadNow)+' t available now',fmt(plan.carrierNeed)+' t still needs the carrier leg; '+fmt(plan.aboard)+' t aboard. '+
        (plan.phase==='destination'&&v.access?'Entered carrier location and transfer access confirmed.':'Confirm arrival and destination transfer access.'),{kind:'carrier_unloading',quantity:plan.unloadNow,place:clean(v.destinationSystem)});
      stage('Final delivery',fmt(plan.finalNeed)+' t outstanding',fmt(plan.staged)+' t entered at destination awaiting final delivery. '+
        (v.finalAccess?fmt(plan.deliverNow)+' t ready for proposed final-delivery work.':'Confirm receiving delivery point.'),{kind:'destination_delivery',quantity:plan.deliverNow,place:clean(v.destinationSystem)});
      status.textContent=plan.finalNeed===0?'Entered delivery target is met; independent in-game/board verification still required.':
        'Custody balances: '+fmt(plan.accounted)+' t accounted for; '+fmt(plan.toAcquire)+' t not acquired. Consecutive stage quantities are not additive.';
      copy.hidden=false;
    }
    form.addEventListener('submit',e=>e.preventDefault());
    form.addEventListener('input',e=>{
      const name=e.target.name;
      if(['carrier','commodity','originSystem','destinationSystem','phase'].includes(name))resetChecks();
      else if(['target','originStock','aboard','destinationStock','delivered','free','desired'].includes(name))fields.departure.checked=false;
      invalidateCrew();render();
    });
    function useBoard(raw){
      const next=normalizeBoard(raw);if(!next)return false;reveal();
      if((clean(fields.commodity.value)&&key(fields.commodity.value)!==key(next.commodity))||(clean(fields.carrier.value)&&key(fields.carrier.value)!==key(next.carrier))){
        status.textContent='Selected post differs from this staging plan. Clear the plan or reconcile the carrier and commodity first.';return false;
      }
      board=next;boardStale=false;fields.carrier.value=next.carrier;fields.commodity.value=next.commodity;
      if(!fields.originSystem.value&&next.activity==='loading')fields.originSystem.value=next.current;
      if(!fields.destinationSystem.value)fields.destinationSystem.value=next.destination;
      resetChecks();invalidateCrew();render();return true;
    }
    function invalidateBoard(){if(board&&!boardStale){boardStale=true;resetChecks();invalidateCrew();render();}}
    boardClear.addEventListener('click',()=>{board=null;boardStale=false;resetChecks();invalidateCrew();render();});
    sourceClear.addEventListener('click',()=>{sourcing=null;importError=false;invalidateCrew();render();});
    useHub.addEventListener('click',()=>{if(!sourcing?.suggestion||fields.originSystem.value.trim())return;fields.originSystem.value=sourcing.suggestion.hub;resetChecks();invalidateCrew();render();});
    useTarget.addEventListener('click',()=>{if(!sourcing||fields.target.value.trim())return;fields.target.value=String(sourcing.target);invalidateCrew();render();});
    $('[data-stage-reset]').addEventListener('click',()=>{form.reset();board=null;boardStale=false;sourcing=null;importError=false;resetChecks();invalidateCrew();render();});
    copy.addEventListener('click',async()=>{
      if(!plan)return;const v=read();
      const lines=['Carrier staging proposal — '+clean(v.commodity)+' · '+clean(v.carrier),clean(v.originSystem)+' → '+clean(v.destinationSystem)+' · '+PHASES[plan.phase],
        'Operation target '+fmt(plan.target)+' t; delivered '+fmt(plan.delivered)+' t; at origin '+fmt(plan.origin)+' t; aboard '+fmt(plan.aboard)+' t; destination stock '+fmt(plan.staged)+' t; to acquire '+fmt(plan.toAcquire)+' t.',
        'Current lift '+(plan.lift===null?'unknown':fmt(plan.lift)+' t')+'; later carrier requirement '+(plan.later===null?'unknown':fmt(plan.later)+' t')+'.',
        'Currently available: load '+fmt(plan.loadNow)+' t; unload '+fmt(plan.unloadNow)+' t; final delivery '+fmt(plan.deliverNow)+' t.',
        'Departure '+(plan.departureReview?'ready for owner review':'not confirmed')+'. Estimates from manually entered cargo; no confirmed deliveries, commitments, purchases, fuel estimate or navigation.'];
      try{await navigator.clipboard.writeText(lines.join('\n'));copyStatus.textContent='Staging proposal copied.';}
      catch{copyStatus.textContent='Clipboard unavailable. Select and copy the displayed proposal.';}
    });
    if(location.hash.startsWith('#carrier-staging=')){
      sourcing=decodeSource(location.hash);history.replaceState(history.state,'',location.pathname+location.search+'#carrier-staging');root.open=true;
      if(sourcing)fields.commodity.value=sourcing.commodity;else importError=true;
    }
    render();controller={useBoard,invalidateBoard};return controller;
  }
  globalThis.MongrelCarrierStaging=Object.freeze({calculate,normalizeBoard,normalizeSourcing,sourceLink,decodeSource,connect,
    useBoard:x=>controller?.useBoard(x)??false,invalidateBoard:()=>controller?.invalidateBoard()});
})();
