/* Advisory commodity acquisition from the most recent explicit market search.
 * No network, persistence, stock reservation or navigation. */
(() => {
  const MAX_TARGET=128000000,MAX_HOLD=100000,MAX_RESULTS=100,MAX_PRICE=2000000000;
  const MODES=Object.freeze({price:'Lowest purchase cost',distance:'Closest to reference first',markets:'Fewest source markets',freshness:'Newest observations first'});
  const clean=(x,max=240)=>typeof x==='string'?x.trim().slice(0,max):'';
  const key=x=>clean(x).toLowerCase().replace(/\s+/g,' ');
  const whole=(x,min,max)=>typeof x==='number'&&Number.isSafeInteger(x)&&x>=min&&x<=max;
  const integer=(x,min,max)=>{const raw=String(x??'').trim();return /^\d+$/.test(raw)&&whole(Number(raw),min,max)?Number(raw):null;};
  const time=x=>typeof x==='string'?Date.parse(x):NaN;
  const number=(x,max=Number.MAX_SAFE_INTEGER)=>typeof x==='number'&&Number.isFinite(x)&&x>=0&&x<=max;
  const fmt=x=>x.toLocaleString('en-US');
  const ly=x=>x.toLocaleString('en-US',{maximumFractionDigits:2});
  const ageText=minutes=>minutes<60?Math.floor(minutes)+'m':minutes<1440?Math.floor(minutes/60)+'h '+Math.floor(minutes%60)+'m':Math.floor(minutes/1440)+'d '+Math.floor(minutes%1440/60)+'h';
  const padName=n=>({1:'Small',2:'Medium',3:'Large'})[n]||'Unknown';
  const identity=q=>key(q?.commodity)+'|'+key(q?.referenceSystem);
  function validPayload(payload,now=Date.now()){
    const q=payload?.query,t=time(payload?.fetchedAt);
    return payload?.ok===true&&q?.direction==='buy'&&q.rareSourceSearch===false&&q.rareCommodity===false&&
      q.radiusLimited===true&&clean(q.commodity)&&clean(q.referenceSystem)&&whole(q.minPad,0,3)&&whole(q.minVolume,0,MAX_PRICE)&&whole(q.price,0,MAX_PRICE)&&
      whole(q.radiusLy,1,500)&&whole(q.maxAgeMinutes,1,20160)&&whole(q.limit,1,MAX_RESULTS)&&
      Number.isFinite(t)&&t<=now+60000&&Array.isArray(payload.results)&&payload.results.length<=q.limit;
  }
  function prepare(payload,requiredPad,now=Date.now()){
    if(!validPayload(payload,now)||!whole(requiredPad,1,3))return null;
    const q=payload.query,pad=Math.max(q.minPad,requiredPad);
    // Choose the newest observation for each physical market ID before validating
    // supply. A later zero/unknown stock must never revive an older positive row.
    const byId=new Map(),reasons={};
    const exclude=reason=>{reasons[reason]=(reasons[reason]||0)+1;};
    const signature=r=>JSON.stringify([key(r.commodity),key(r.systemName),key(r.stationName),r.buyPrice,r.supply,r.carrier,r.maxLandingPadSize,r.distanceLy,key(r.distanceFromSystem),r.qualifies,r.systemCoordsSource,r.systemX,r.systemY,r.systemZ,r.systemAddress]);
    for(const r of payload.results){
      const id=clean(r?.marketId,80),stamp=time(r?.observedAt);
      if(!id){exclude('Missing market ID');continue;}
      const previous=byId.get(id);
      if(!Number.isFinite(stamp)){byId.set(id,{row:r,stamp:Infinity,conflict:true});continue;}
      if(!previous||stamp>previous.stamp)byId.set(id,{row:r,stamp,conflict:false});
      else if(stamp===previous.stamp&&signature(r)!==signature(previous.row))previous.conflict=true;
    }
    const candidates=[];
    for(const [id,{row:r,stamp,conflict}] of byId){
      if(conflict){exclude('Conflicting/invalid observations');continue;}
      if(r.qualifies!==true||key(r.commodity)!==key(q.commodity)){exclude('Nonqualifying market');continue;}
      if(r.carrier!==false||!clean(r.stationType)||/carrier|unknown/i.test(clean(r.stationType))){exclude('Carrier or unconfirmed station type');continue;}
      if(!whole(r.maxLandingPadSize,pad,3)){exclude('Pad too small or unknown');continue;}
      if(!clean(r.systemName)||!clean(r.stationName)||key(r.distanceFromSystem)!==key(q.referenceSystem)||!number(r.distanceLy,q.radiusLy+0.000001)||(r.distanceLy===0&&key(r.systemName)!==key(q.referenceSystem))){
        exclude('Unconfirmed distance/location');continue;
      }
      if(stamp>now+60000||now-stamp>q.maxAgeMinutes*60000){exclude('Outside observation age limit');continue;}
      if(!whole(r.supply,Math.max(1,q.minVolume),Number.MAX_SAFE_INTEGER)||!whole(r.buyPrice,1,MAX_PRICE)||(q.price>0&&r.buyPrice>q.price)){
        exclude('Stock/price unavailable or outside filters');continue;
      }
      candidates.push({id,system:clean(r.systemName),station:clean(r.stationName),supply:r.supply,price:r.buyPrice,pad:r.maxLandingPadSize,
        distance:r.distanceLy,arrival:number(r.distanceToArrivalLs)?r.distanceToArrivalLs:null,stamp,age:Math.max(0,(now-stamp)/60000),
        source:clean(r.source)||'Source not labeled',geometry:globalThis.MongrelLogisticsRoutes?.observationGeometry(r)||null});
    }
    // Extremely unusual alias conflict: never allocate twice to one named port.
    const names=new Map();
    for(const r of candidates){const k=key(r.system)+'|'+key(r.station);names.set(k,(names.get(k)||0)+1);}
    return {candidates:candidates.filter(r=>{if(names.get(key(r.system)+'|'+key(r.station))>1){exclude('Conflicting port IDs');return false;}return true;}),
      reasons,duplicateRows:payload.results.length-byId.size-(reasons['Missing market ID']||0),returned:payload.results.length};
  }
  function materialize(candidates,rawTarget,rawHold,allocation,mode='integrated'){
    const target=integer(rawTarget,1,MAX_TARGET),hold=integer(rawHold,1,MAX_HOLD);
    if(target===null||!Array.isArray(candidates)||candidates.length>MAX_RESULTS||!Array.isArray(allocation)||allocation.length>MAX_RESULTS)return null;
    if(candidates.some(r=>!r?.id||!whole(r.supply,1,Number.MAX_SAFE_INTEGER)||!whole(r.price,1,MAX_PRICE)||!number(r.distance)||!Number.isFinite(r.stamp))||
      new Set(candidates.map(r=>r.id)).size!==candidates.length)return null;
    const byId=new Map(candidates.map(r=>[r.id,r])),seen=new Set(),purchases=[];let remaining=target,cost=0n;
    for(const item of allocation){
      const row=byId.get(item?.id),tons=item?.tons;
      if(!row||seen.has(row.id)||!whole(tons,1,Math.min(row.supply,remaining)))return null;
      seen.add(row.id);const subtotal=BigInt(tons)*BigInt(row.price);cost+=subtotal;remaining-=tons;
      purchases.push({...row,tons,subtotal,pickups:hold===null?null:Math.ceil(tons/hold)});
    }
    const assigned=target-remaining;
    return {mode,target,hold,assigned,remaining,cost,purchases,markets:purchases.length,
      farthest:purchases.length?Math.max(...purchases.map(r=>r.distance)):null,
      minLoads:hold===null?null:Math.ceil(assigned/hold),stationPickups:hold===null?null:purchases.reduce((n,r)=>n+r.pickups,0)};
  }
  function allocate(candidates,rawTarget,rawHold,mode='price'){
    const target=integer(rawTarget,1,MAX_TARGET);
    if(target===null||!Array.isArray(candidates)||candidates.length>MAX_RESULTS||!Object.hasOwn(MODES,mode))return null;
    if(candidates.some(r=>!r?.id||!whole(r.supply,1,Number.MAX_SAFE_INTEGER)||!whole(r.price,1,MAX_PRICE)||!number(r.distance)||!Number.isFinite(r.stamp)))return null;
    const order={price:(a,b)=>a.price-b.price,distance:(a,b)=>a.distance-b.distance,markets:(a,b)=>b.supply-a.supply,freshness:(a,b)=>b.stamp-a.stamp}[mode];
    const ranked=[...candidates].sort((a,b)=>order(a,b)||a.price-b.price||a.distance-b.distance||b.stamp-a.stamp||a.id.localeCompare(b.id));
    let remaining=target;const allocation=[];
    for(const row of ranked){if(!remaining)break;const tons=Math.min(remaining,row.supply);remaining-=tons;allocation.push({id:row.id,tons});}
    return materialize(candidates,target,rawHold,allocation,mode);
  }


  function connect(root){
    if(!root)return null;
    const $=s=>root.querySelector(s),target=$('[data-sourcing-target]'),hold=$('[data-sourcing-hold]'),pad=$('[data-sourcing-pad]'),strategy=$('[data-sourcing-strategy]'),
      info=$('[data-sourcing-info]'),scope=$('[data-sourcing-scope]'),markets=$('[data-sourcing-markets]'),comparison=$('[data-sourcing-comparison]'),
      metrics=$('[data-sourcing-metrics]'),purchases=$('[data-sourcing-purchases]'),status=$('[data-sourcing-status]'),copy=$('[data-sourcing-copy]'),stageButton=$('[data-sourcing-stage]'),copyStatus=$('[data-sourcing-copy-status]');
    let payload=null,previousKey='',wing=null,excluded=new Set(),plan=null,override=null;
    const route=globalThis.MongrelLogisticsRoutes?.connect($('[data-route-planner]'),()=>{const wasApplied=Boolean(override);resetIntegrated('Route settings changed. Compare again.');if(wasApplied)renderPlan();});
    const optimizer=globalThis.MongrelIntegratedLogistics?.connect($('[data-integrated-planner]'),integratedInput,applyIntegrated,()=>{if(override){override=null;renderPlan();}});
    function resetIntegrated(message){override=null;optimizer?.invalidate(message);}
    function integratedInput(now=Date.now()){
      const prepared=current(now);
      if(!prepared||!route)return null;
      return {candidates:prepared.candidates.filter(row=>!excluded.has(row.id)),target:target.value,hold:hold.value,settings:route.settings()};
    }
    function applyIntegrated(option,settings,input){
      if(!route||option.within!==true)return false;
      const allocation=option.plan.purchases.map(r=>({id:r.id,tons:r.tons}));
      const checked=materialize(input.candidates,input.target,input.hold,allocation);
      if(!checked||checked.assigned!==option.plan.assigned||checked.cost!==option.plan.cost)return false;
      route.adopt(settings,option.route.hub.id);
      override={allocation,premium:option.premium,signature:globalThis.MongrelIntegratedLogistics.fingerprint({...input,settings:route.settings()})};
      renderPlan();
      return Boolean(override);
    }
    const el=(tag,cls,text)=>{const node=document.createElement(tag);if(cls)node.className=cls;if(text!==undefined)node.textContent=text;return node;};
    function clear(){
      route?.clear();optimizer?.clear();override=null;payload=null;plan=null;root.hidden=true;metrics.replaceChildren();purchases.replaceChildren();comparison.replaceChildren();markets.replaceChildren();copy.hidden=true;if(stageButton)stageButton.hidden=true;copyStatus.textContent='';
    }
    function set(next){
      if(!validPayload(next)){clear();return;}
      const k=identity(next.query),changed=k!==previousKey;
      if(changed){
        target.value='';hold.value='';pad.value=next.query.minPad?String(next.query.minPad):'';
        if(wing&&identity(wing)===k){
          if(wing.target)target.value=String(wing.target);
          if(wing.cargoCapacity)hold.value=String(wing.cargoCapacity);
          root.open=true;
        }
        else wing=null;
      }
      previousKey=k;payload=next;excluded=new Set();resetIntegrated('New market snapshot. Compare again.');root.hidden=false;
      if(next.query.minPad&&Number(pad.value)<next.query.minPad)pad.value=String(next.query.minPad);
      for(const opt of pad.options)opt.disabled=opt.value!==''&&Number(opt.value)<next.query.minPad;
      const limited=next.partial||next.cached||next.results.length>=next.query.limit;
      info.textContent=next.query.commodity+' · Near '+next.query.referenceSystem+' · '+next.results.length+' returned observations · '+(next.cached?'Cache fallback':next.partial?'Partial results':'Search snapshot')+
        (limited?' (not an exhaustive market list)':'')+'. Maximum observation age: '+ageText(next.query.maxAgeMinutes)+'.';
      scope.textContent=(wing&&identity(wing)===k?(wing.sourceKind==='operation'?'Operation acquisition target imported as an editable estimate; recheck the original manifest and stock. ':'Wing mining target imported as an editable estimate; recheck missions and stock. '):'')+
        'Uses only this search’s qualifying fixed stations with known distance, compatible pads and reported stock. Carrier access and rare allocations need separate confirmation.';
      renderMarkets();renderPlan();
    }
    function current(now=Date.now()){return prepare(payload,integer(pad.value,1,3),now);}
    function renderMarkets(){
      markets.replaceChildren();const prepared=current();
      if(!prepared){markets.append(el('p','sourcing-muted','Choose the smallest compatible pad for your ship.'));return;}
      const header=el('p','sourcing-muted',prepared.candidates.length+' eligible market(s) · '+prepared.duplicateRows+' duplicate observation(s) ignored.'+
        Object.entries(prepared.reasons).map(([reason,count])=>' '+count+' '+reason.toLowerCase()+'.').join(''));
      markets.append(header);
      for(const row of [...prepared.candidates].sort((a,b)=>a.price-b.price||a.id.localeCompare(b.id))){
        const label=el('label','sourcing-choice'),check=el('input','');check.type='checkbox';check.checked=!excluded.has(row.id);
        check.setAttribute('aria-label','Include '+row.station+' in '+row.system);
        const text=el('span','');text.append(el('strong','',row.station+' · '+row.system),el('small','sourcing-muted',fmt(row.supply)+' t · '+fmt(row.price)+' Cr/t · '+ly(row.distance)+' ly · '+padName(row.pad)+' pad · '+ageText(row.age)+' old'));
        check.addEventListener('change',()=>{if(check.checked)excluded.delete(row.id);else excluded.add(row.id);resetIntegrated('Market selection changed. Compare again.');renderPlan();});
        label.append(check,text);markets.append(label);
      }
    }
    function stagingLink(){
      if(!payload||!plan?.purchases.length)return null;
      return globalThis.MongrelCarrierStaging?.sourceLink({v:1,commodity:payload.query.commodity,reference:payload.query.referenceSystem,fetchedAt:payload.fetchedAt,
        maxAge:payload.query.maxAgeMinutes,target:plan.target,proposed:plan.assigned,short:plan.remaining,
        partial:Boolean(payload.partial||payload.cached||payload.results.length>=payload.query.limit),suggestion:route?.suggestion()||null,
        markets:plan.purchases.map(r=>({id:r.id,system:r.system,station:r.station,tons:r.tons,observedAt:new Date(r.stamp).toISOString()}))})||null;
    }
    function renderPlan(now=Date.now()){
      metrics.replaceChildren();comparison.replaceChildren();purchases.replaceChildren();copyStatus.textContent='';copy.hidden=true;if(stageButton)stageButton.hidden=true;plan=null;route?.set(null);
      if(!payload)return;
      const prepared=current(now);
      if(!prepared){status.textContent='Choose the required landing pad (unknown pads are excluded).';return;}
      if(integer(target.value,1,MAX_TARGET)===null){status.textContent='Enter the remaining commodity tonnage to acquire.';return;}
      if(hold.value.trim()&&integer(hold.value,1,MAX_HOLD)===null){status.textContent='Enter a valid available cargo hold or leave it blank.';return;}
      const selected=prepared.candidates.filter(row=>!excluded.has(row.id));
      let invalidated=false;
      if(override){
        const input={candidates:selected,target:target.value,hold:hold.value,settings:route.settings()};
        if(globalThis.MongrelIntegratedLogistics.fingerprint(input)===override.signature)plan=materialize(selected,target.value,hold.value,override.allocation);
        if(!plan){invalidated=true;resetIntegrated('Market eligibility changed since adoption. Select a fresh integrated plan before copying or staging.');}
      }
      if(!plan)plan=allocate(selected,target.value,hold.value,strategy.value);
      if(!plan){status.textContent='No valid proposal.';return;}
      const metric=(title,value,warn=false)=>{const node=el('div',warn?'sourcing-metric sourcing-warning':'sourcing-metric');node.append(el('span','',title),el('strong','',value));metrics.append(node);};
      metric('Target',fmt(plan.target)+' t');metric('Proposed',fmt(plan.assigned)+' t');metric('Unallocated',fmt(plan.remaining)+' t',plan.remaining>0);
      metric('Purchase cost',plan.assigned?fmt(plan.cost)+' Cr':'—');metric('Source markets',fmt(plan.markets));
      metric('Minimum cargo loads',plan.minLoads===null?'—':fmt(plan.minLoads));
      for(const [mode,label] of Object.entries(MODES)){
        const alt=allocate(selected,target.value,hold.value,mode),button=el('button','sourcing-alternative'+(!override&&mode===strategy.value?' is-selected':''));
        button.type='button';button.setAttribute('aria-pressed',String(!override&&mode===strategy.value));
        button.append(el('strong','',label),el('span','',alt.assigned?fmt(alt.cost)+' Cr · '+alt.markets+' market(s)':'No allocation'),
          el('small','sourcing-muted',(alt.farthest===null?'No distance':ly(alt.farthest)+' ly farthest')+' · '+fmt(alt.remaining)+' t short'));
        button.addEventListener('click',()=>{strategy.value=mode;resetIntegrated('Manual purchase approach selected. Compare again if needed.');renderPlan();strategy.focus();});comparison.append(button);
      }
      for(const [i,row] of plan.purchases.entries()){
        const card=el('article','sourcing-purchase'),head=el('div','sourcing-purchase-head');
        const name=el('div','');name.append(el('strong','',String(i+1)+'. '+row.station),el('small','sourcing-muted',row.system+' · '+ly(row.distance)+' ly from '+payload.query.referenceSystem));
        const qty=el('strong','sourcing-tonnage',fmt(row.tons)+' t');head.append(name,qty);
        const details=el('p','sourcing-muted',fmt(row.price)+' Cr/t · '+fmt(row.subtotal)+' Cr · '+fmt(row.supply)+' t reported supply · '+padName(row.pad)+' pad');
        const freshness=el('p','sourcing-muted',ageText(row.age)+' old · '+row.source+(row.arrival===null?' · Arrival distance unknown':' · '+fmt(row.arrival)+' ls arrival')+
          (row.pickups===null?'':' · '+row.pickups+' pickup(s) if flown separately'));
        card.append(head,details,freshness);purchases.append(card);
      }
      const stamp=new Date(now).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
      status.textContent=(plan.remaining?'Selected eligible markets leave '+fmt(plan.remaining)+' t unallocated.':'Reported supply covers the target in this proposal.')+
        ' Calculated '+stamp+' · '+selected.length+' selected eligible markets.'+(plan.stationPickups===null?'':' Separate-market pickups: '+plan.stationPickups+'.')+
         (override?' Integrated budget/route proposal applied ('+(override.premium>0n?'+':'')+fmt(override.premium)+' Cr vs. cheapest).':'')+(invalidated?' Prior integrated allocation expired; review the manual fallback before using it.':'')+' Observed stock is not reserved; check availability before travel.';
      route?.set(plan);copy.hidden=!plan.purchases.length;
      if(stageButton){stageButton.hidden=!stagingLink();if(plan.purchases.length&&stageButton.hidden)status.textContent+=' Use the copied proposal for manual staging if this handoff exceeds 20 markets or its size limit.';}
      return !invalidated;
    }
    [target,hold].forEach(node=>node.addEventListener('input',()=>{resetIntegrated('Target or hold changed. Compare again.');renderPlan();}));
    strategy.addEventListener('change',()=>{resetIntegrated('Manual purchase approach selected. Compare again.');renderPlan();});pad.addEventListener('change',()=>{resetIntegrated('Pad selection changed. Compare again.');renderMarkets();renderPlan();});
    $('[data-sourcing-recalculate]').addEventListener('click',()=>{optimizer?.invalidate('Snapshot recalculated. Compare again to update alternatives.');renderMarkets();renderPlan();});
    stageButton?.addEventListener('click',()=>{renderMarkets();if(!renderPlan())return;const link=stagingLink();if(link)location.assign(link);});
    copy.addEventListener('click',async()=>{
      renderMarkets();if(!renderPlan())return;
      if(!plan?.purchases.length)return;
      const lines=['Commodity sourcing proposal — '+payload.query.commodity+' near '+payload.query.referenceSystem,MODES[plan.mode]||'Integrated budget / route comparison',
        'Snapshot fetched '+payload.fetchedAt+'; '+(payload.cached?'cache fallback':payload.partial?'partial results':'returned results only')+'. Verify stock, price and missions in game.',
        fmt(plan.assigned)+' / '+fmt(plan.target)+' t proposed; '+fmt(plan.remaining)+' t short; '+fmt(plan.cost)+' Cr estimated.'];
      if(override)lines.push('Premium above cheapest reported allocation: '+fmt(override.premium)+' Cr. Route effort is geometric only.');
      for(const row of plan.purchases)lines.push(row.station+' / '+row.system+': '+fmt(row.tons)+' t at '+fmt(row.price)+' Cr/t · observed '+new Date(row.stamp).toISOString()+' · '+ly(row.distance)+' ly from reference.');
      lines.push('Priority order only, not a plotted route. No purchases or stock reservations recorded.');
      try{await navigator.clipboard.writeText(lines.join('\n'));copyStatus.textContent='Proposal copied.';}
      catch{copyStatus.textContent='Clipboard unavailable. Select and copy the displayed proposal.';}
    });
    clear();return {clear,set,prepareWing:value=>{wing=value;}};
  }
  globalThis.MongrelCommoditySourcing=Object.freeze({validPayload,prepare,allocate,materialize,connect});
})();
