/* Read-only, browser-local workload planning shared by the two member logistics boards. */
(() => {
  const key='mongrel-hauling-capacity-v1';
  const fmt=n=>n.toLocaleString();
  const whole=(n)=>typeof n==='number'&&Number.isSafeInteger(n)&&n>=0;
  function capacity(value){
    const raw=String(value??'').trim();
    if(!/^\d+$/.test(raw))return null;
    const n=Number(raw);
    return whole(n)&&n>0&&n<=100000?n:null;
  }
  function loads(remaining,hold){
    if(!whole(remaining)||remaining===0||capacity(hold)===null)return null;
    const trips=Math.ceil(remaining/hold);
    return {trips,finalLoad:remaining-(trips-1)*hold};
  }
  function colony(job){
    if(job?.status!=='active')return null;
    const source='Posted target minus attributed, verified deliveries';
    if(!whole(job.targetTons)||!whole(job.squadTons))return {source,note:'Verified progress unavailable; refresh before planning.'};
    if(job.targetTons===0)return {source,note:'Open-ended job; no posted tonnage target.'};
    if(job.squadTons>=job.targetTons)return {source,note:'Posted target met; confirm actual construction needs.'};
    const caution=job.scope==='market'&&!job.marketId?'Depot not yet linked. Confirm the correct construction site.':
      job.ambiguousEvents>0?'Some deliveries need arbitration; remaining posted target may change.':'Check the construction depot before hauling.';
    return {source,remaining:job.targetTons-job.squadTons,caution};
  }
  function carrier(post){
    if(!post||!['planned','loading','ready','in_transit','on_station'].includes(post.status))return null;
    if(!['loading','unloading','refuel_tritium'].includes(post.activityType)&&!post.commodity&&!post.targetQuantity&&!post.remainingQuantity)return null;
    const source='Remaining cargo reported on carrier post';
    if(!whole(post.remainingQuantity)||post.remainingQuantity===0)return {source,note:'Remaining cargo not confirmed. Ask the carrier owner before planning.'};
    return {source,remaining:post.remainingQuantity,caution:'Confirm the current quantity, docking access and timing with the carrier owner.'};
  }
  function connect(root){
    const field=root?.querySelector('[data-hauling-capacity]'),status=root?.querySelector('[data-hauling-capacity-status]');
    if(!field||!status)return {append(){},setAvailable(){}};
    const plans=new WeakMap();
    let available=false;
    try{const saved=capacity(localStorage.getItem(key));if(saved!==null)field.value=String(saved);}catch{}
    function paint(element,plan){
      element.replaceChildren();
      const source=document.createElement('small');source.className='hauling-source';source.textContent=plan.source;element.append(source);
      if(!available){const note=document.createElement('p');note.textContent='Job data not confirmed. Refresh before planning.';element.append(note);return;}
      if(plan.note){const note=document.createElement('p');note.textContent=plan.note;element.append(note);return;}
      const hold=capacity(field.value),estimate=loads(plan.remaining,hold);
      const metrics=document.createElement('div');metrics.className='hauling-metrics';
      const metric=(label,value)=>{const m=document.createElement('div'),l=document.createElement('span'),v=document.createElement('strong');l.textContent=label;v.textContent=value;m.append(l,v);metrics.append(m);};
      metric('Remaining',fmt(plan.remaining)+' t');
      metric('Shiploads',estimate?fmt(estimate.trips):'—');
      metric('Final load',estimate?fmt(estimate.finalLoad)+' t':'—');
      element.append(metrics);
      const note=document.createElement('p');note.textContent=plan.caution;element.append(note);
    }
    function update(){
      const hold=capacity(field.value);
      field.setAttribute('aria-invalid',String(field.validity.badInput||(field.value!==''&&hold===null)));
      status.textContent=field.validity.badInput||(field.value!==''&&hold===null)?'Enter a whole number from 1 to 100,000 t.':
        hold!==null?'Using '+fmt(hold)+' t available cargo per delivery.':'Enter available cargo to estimate shiploads.';
      root.querySelectorAll('[data-hauling-result]').forEach(el=>{const plan=plans.get(el);if(plan)paint(el,plan);});
    }
    field.addEventListener('input',()=>{
      try{const hold=capacity(field.value);if(hold!==null)localStorage.setItem(key,String(hold));else localStorage.removeItem(key);}catch{}
      update();
    });
    window.addEventListener('storage',event=>{if(event.key===key){field.value=capacity(event.newValue)===null?'':event.newValue;update();}});
    update();
    return {
      append(card,plan,before=null){
        if(!plan)return;
        const element=document.createElement('div');element.className='hauling-result';element.dataset.haulingResult='';
        plans.set(element,plan);paint(element,plan);card.insertBefore(element,before);
      },
      setAvailable(value){available=Boolean(value);update();},
    };
  }
  globalThis.MongrelHaulingPlanner=Object.freeze({capacity,loads,colony,carrier,connect});
})();
