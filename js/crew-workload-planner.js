/* Member logistics: local, advisory distribution of one cargo workload. */
(() => {
  const MAX_TARGET=128000000,MAX_CREW=32,MAX_HOLD=100000,MAX_LOADS=10000;
  const STAGES=Object.freeze({
    acquisition:'Commodity acquisition',construction_delivery:'Construction delivery',
    carrier_loading:'Carrier loading',carrier_unloading:'Carrier unloading',
    carrier_refuel:'Carrier tritium transfer',carrier_cargo:'Carrier cargo movement',destination_delivery:'Final destination delivery',other:'Other hauling stage',
  });
  const clean=(value,max=160)=>typeof value==='string'?value.trim().slice(0,max):'';
  const nameKey=value=>clean(value,80).replace(/\s+/g,' ').toLowerCase();
  const integer=(value,min,max)=>{
    const raw=String(value??'').trim();
    if(!/^\d+$/.test(raw))return null;
    const n=Number(raw);
    return Number.isSafeInteger(n)&&n>=min&&n<=max?n:null;
  };
  const fmt=n=>n.toLocaleString();
  function commander(value){
    const name=clean(value?.name,80),ship=clean(value?.ship,100),capacity=integer(value?.capacity,1,MAX_HOLD),maxLoads=integer(value?.maxLoads,1,MAX_LOADS);
    if(!name||capacity===null||maxLoads===null)return null;
    return {id:nameKey(name),name,ship,capacity,maxLoads};
  }

  // The round model assumes that each participating ship can make at most
  // one delivery/acquisition load per round. It is not a time or route model.
  // For the minimum feasible round budget, using the largest available holds
  // first minimizes the number of loads within that budget. Binary search
  // bounds the round budget without expanding one array entry per shipload.
  function allocate(rawTarget,rawCrew,mode='rounds'){
    const target=integer(rawTarget,1,MAX_TARGET);
    if(target===null||!Array.isArray(rawCrew)||rawCrew.length>MAX_CREW||!['rounds','loads'].includes(mode))return null;
    const crew=rawCrew.map(commander);
    if(crew.some(row=>!row)||new Set(crew.map(row=>row.id)).size!==crew.length)return null;
    const totalCapacity=crew.reduce((sum,row)=>sum+row.capacity*row.maxLoads,0);
    const perRound=crew.reduce((sum,row)=>sum+row.capacity,0);
    const goal=Math.min(target,totalCapacity);
    let roundBudget=0;
    if(crew.length&&goal>0){
      let lo=1,hi=Math.max(...crew.map(row=>row.maxLoads));
      while(lo<hi){
        const mid=Math.floor((lo+hi)/2);
        const available=crew.reduce((sum,row)=>sum+Math.min(mid,row.maxLoads)*row.capacity,0);
        if(available>=goal)hi=mid;else lo=mid+1;
      }
      roundBudget=lo;
    }
    const sorted=[...crew].sort((a,b)=>b.capacity-a.capacity||a.id.localeCompare(b.id));
    let remaining=target;const byId=new Map();
    for(const row of sorted){
      const available=mode==='rounds'?Math.min(roundBudget,row.maxLoads):row.maxLoads;
      const tons=Math.min(remaining,available*row.capacity);
      const loads=tons>0?Math.ceil(tons/row.capacity):0;
      const lastLoad=loads>0?tons-(loads-1)*row.capacity:0;
      byId.set(row.id,{...row,tons,loads,lastLoad});remaining-=tons;
    }
    const assignments=crew.map(row=>byId.get(row.id));
    return {target,assigned:target-remaining,unallocated:remaining,totalCapacity,perRound,
      loads:assignments.reduce((sum,row)=>sum+row.loads,0),
      rounds:assignments.reduce((max,row)=>Math.max(max,row.loads),0),mode,assignments};
  }

  function normalizeSource(value){
    const target=integer(value?.target,1,MAX_TARGET),kind=value?.kind,stage=value?.stage;
    const allowedStages={colonization:['construction_delivery'],carriers:['carrier_loading','carrier_unloading','carrier_refuel','carrier_cargo'],wing:['acquisition'],staging:['acquisition','carrier_loading','carrier_unloading','destination_delivery'],operation:['acquisition','carrier_loading','carrier_unloading','destination_delivery']};
    if(target===null||!Object.hasOwn(allowedStages,kind)||!allowedStages[kind].includes(stage)||!clean(value.title))return null;
    return {kind,stage,target,title:clean(value.title),place:clean(value.place,320),note:clean(value.note,500),snapshot:clean(value.snapshot,200)};
  }

  let controller=null;
  function connect(root){
    if(!root)return null;
    const $=selector=>root.querySelector(selector),form=$('[data-crew-form]'),target=$('[data-crew-target]'),
      operation=$('[data-crew-operation]'),stage=$('[data-crew-stage]'),place=$('[data-crew-place]'),strategy=$('[data-crew-strategy]'),
      sourceStatus=$('[data-crew-source-status]'),sourceReset=$('[data-crew-source-reset]'),
      roster=$('[data-crew-roster]'),metrics=$('[data-crew-metrics]'),results=$('[data-crew-results]'),details=$('[data-crew-result-status]'),
      formStatus=$('[data-crew-form-status]'),save=$('[data-crew-save]'),cancel=$('[data-crew-cancel]'),
      copy=$('[data-crew-copy]'),copyStatus=$('[data-crew-copy-status]');
    const el=(tag,cls,text)=>{const node=document.createElement(tag);if(cls)node.className=cls;if(text!==undefined)node.textContent=text;return node;};
    let crew=[],editing=null,source=null,invalidated=false,plan=null;
    function updateSource(){
      const imported=Boolean(source);
      target.readOnly=imported;operation.readOnly=imported;place.readOnly=imported;stage.disabled=imported;
      sourceReset.hidden=!imported;
      sourceStatus.classList.toggle('crew-source-warning',invalidated);
      sourceStatus.textContent=invalidated?'Source changed or is unavailable. Select its current workload again or switch to a manual target.':
        imported?source.snapshot+' · '+source.note:'Manual target — enter the remaining quantity for one stage only.';
    }
    function updatePlan(){
      plan=invalidated?null:allocate(target.value,crew,strategy.value);
      metrics.replaceChildren();results.replaceChildren();copyStatus.textContent='';
      copy.hidden=!plan||!crew.length;
      if(invalidated){details.textContent='Estimates cleared until the source is reviewed again.';return;}
      if(!plan){details.textContent='Enter a positive remaining tonnage for this stage.';return;}
      const metric=(name,value,warning=false)=>{
        const item=el('div',warning?'crew-metric crew-metric-warning':'crew-metric');
        item.append(el('span','',name),el('strong','',value));metrics.append(item);
      };
      metric('Target',fmt(plan.target)+' t');
      metric('Proposed',fmt(plan.assigned)+' t');
      metric('Unallocated',fmt(plan.unallocated)+' t',plan.unallocated>0);
      metric('Total loads',fmt(plan.loads));
      metric('Planning rounds',fmt(plan.rounds));
      details.textContent=!crew.length?'Add commanders with confirmed cargo space and maximum available loads.':
        plan.unallocated>0?'The entered availability cannot cover this stage; '+fmt(plan.unallocated)+' t remains unallocated.':
        'The entered availability covers this stage in the model. Confirm the proposal with the commanders.';
      plan.assignments.forEach(row=>{
        const card=el('div','crew-allocation'),head=el('div','crew-allocation-head');
        const name=el('div','');name.append(el('strong','',row.name),el('small','wmm-muted',compact([row.ship,fmt(row.capacity)+' t/load',fmt(row.maxLoads)+' load limit'])));
        const quantity=el('strong','crew-allocation-tons',fmt(row.tons)+' t');
        head.append(name,quantity);
        const detail=el('p','wmm-muted',row.loads?fmt(row.loads)+' of '+fmt(row.maxLoads)+' loads · Final load '+fmt(row.lastLoad)+' t':'Not needed in this proposal.');
        const track=el('div','crew-load-track'),bar=el('i','');bar.style.width=(row.tons/(row.capacity*row.maxLoads)*100)+'%';track.append(bar);
        card.append(head,track,detail);results.append(card);
      });
    }
    const compact=items=>items.filter(Boolean).join(' · ');
    function resetEdit(){
      editing=null;form.reset();save.textContent='Add commander';cancel.hidden=true;formStatus.textContent='';
    }
    function renderRoster(){
      roster.replaceChildren();
      if(!crew.length){roster.append(el('p','wmm-muted','No crew added yet.'));return;}
      crew.forEach(row=>{
        const item=el('div','crew-roster-item'),name=el('div','');
        name.append(el('strong','',row.name),el('small','wmm-muted',compact([row.ship,fmt(row.capacity)+' t/load',fmt(row.maxLoads)+' load limit'])));
        const actions=el('div','crew-roster-actions'),edit=el('button','btn btn-ghost','Edit'),remove=el('button','btn btn-ghost','Remove');
        edit.type=remove.type='button';edit.setAttribute('aria-label','Edit '+row.name);remove.setAttribute('aria-label','Remove '+row.name);
        edit.addEventListener('click',()=>{
          editing=row.id;for(const key of ['name','ship','capacity','maxLoads'])form.elements.namedItem(key).value=String(row[key]);
          save.textContent='Save commander';cancel.hidden=false;formStatus.textContent='';form.elements.namedItem('name').focus();
        });
        remove.addEventListener('click',()=>{crew=crew.filter(member=>member.id!==row.id);if(editing===row.id)resetEdit();renderRoster();updatePlan();});
        actions.append(edit,remove);item.append(name,actions);roster.append(item);
      });
    }
    function useSource(raw){
      const next=normalizeSource(raw);if(!next)return false;
      source=next;invalidated=false;
      target.value=String(source.target);operation.value=source.title;stage.value=source.stage;place.value=source.place;
      updateSource();updatePlan();root.open=true;
      if(!globalThis.MongrelMemberWorkspace?.reveal(root.id))requestAnimationFrame(()=>root.scrollIntoView({block:'start',behavior:'smooth'}));return true;
    }
    function invalidate(kind){
      if(source?.kind!==kind||invalidated)return;
      invalidated=true;updateSource();updatePlan();
    }
    sourceReset.addEventListener('click',()=>{
      source=null;invalidated=false;target.value='';operation.value='';place.value='';stage.value='other';updateSource();updatePlan();target.focus();
    });
    target.addEventListener('input',updatePlan);strategy.addEventListener('change',updatePlan);
    [operation,place,stage].forEach(field=>field.addEventListener('input',()=>{copyStatus.textContent='';}));
    $('[data-crew-use-capacity]').addEventListener('click',()=>{
      const available=globalThis.MongrelHaulingPlanner?.capacity(document.querySelector('#logistics-command-center [data-hauling-capacity]')?.value);
      if(!available){formStatus.textContent='Enter a valid cargo capacity in the hauling planner first.';return;}
      form.elements.namedItem('capacity').value=String(available);formStatus.textContent='Capacity copied; confirm the space is available for this operation.';
    });
    form.addEventListener('submit',event=>{
      event.preventDefault();const row=commander(Object.fromEntries(new FormData(form)));
      if(!row){formStatus.textContent='Enter a commander, valid cargo per load and maximum available loads.';return;}
      if(crew.some(member=>member.id===row.id&&member.id!==editing)){formStatus.textContent='This commander is already included. Edit the existing entry to avoid double-counting capacity.';return;}
      if(editing!==null){crew=crew.map(member=>member.id===editing?row:member);}
      else{if(crew.length>=MAX_CREW){formStatus.textContent='This local plan supports up to 32 commanders.';return;}crew.push(row);}
      resetEdit();renderRoster();updatePlan();
    });
    cancel.addEventListener('click',resetEdit);
    copy.addEventListener('click',async()=>{
      if(!plan||invalidated||!crew.length)return;
      const lines=['Proposed Mongrel crew workload — estimates only; confirm with the commanders.',
        compact([clean(operation.value)||'Cargo operation',STAGES[stage.value],clean(place.value,320)]),
        'Source: '+(source?source.snapshot+'; '+source.note:'manual remaining quantity'),
        'Target '+fmt(plan.target)+' t; proposed '+fmt(plan.assigned)+' t; unallocated '+fmt(plan.unallocated)+' t.',
        fmt(plan.loads)+' loads / '+fmt(plan.rounds)+' planning rounds (not a travel-time estimate).'];
      for(const row of plan.assignments)lines.push(row.name+(row.ship?' ('+row.ship+')':'')+': '+fmt(row.tons)+' t / '+fmt(row.loads)+' loads'+(row.loads?' (final '+fmt(row.lastLoad)+' t)':'')+'.');
      lines.push('One stage only. No reservation, commitment, delivery, or reward is recorded.');
      try{await navigator.clipboard.writeText(lines.join('\n'));copyStatus.textContent='Crew proposal copied.';}
      catch{copyStatus.textContent='Clipboard unavailable. Select and copy the displayed proposal.';}
    });
    updateSource();renderRoster();updatePlan();
    controller={useSource,invalidate};return controller;
  }
  globalThis.MongrelCrewPlanner=Object.freeze({connect,commander,allocate,normalizeSource,
    useSource:value=>controller?.useSource(value)??false,invalidate:kind=>controller?.invalidate(kind)});
})();
