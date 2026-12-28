/* Advisory plans only. No jobs, commitments, credit or reward state are changed. */
(() => {
  const trim=value=>typeof value==='string'?value.trim():'';
  const key=value=>trim(value).toLowerCase().replace(/[^a-z0-9]/g,'');
  const whole=(value,min=0,max=1000000)=>typeof value==='number'&&Number.isSafeInteger(value)&&value>=min&&value<=max;
  const integer=(value,min=0,max=1000000)=>{const s=String(value??'').trim();return /^\d+$/.test(s)&&whole(Number(s),min,max)?Number(s):null;};
  const fmt=n=>n.toLocaleString();
  const planner=()=>globalThis.MongrelHaulingPlanner;
  function manualRow(input){
    const reference=trim(input.reference),commodity=trim(input.commodity),destinationSystem=trim(input.destinationSystem),
      destinationStation=trim(input.destinationStation),count=integer(input.count,1),delivered=integer(input.delivered);
    if(!reference||reference.length>100||!key(commodity)||commodity.length>100||!destinationSystem||destinationSystem.length>140||destinationStation.length>140||
       count===null||delivered===null||delivered>=count)return null;
    return {id:reference.toLowerCase(),name:reference,commodity:key(commodity),commodityName:commodity,count,delivered,destinationSystem,destinationStation};
  }
  function candidate(row){
    if(!row||!whole(row.missionId,1,Number.MAX_SAFE_INTEGER)||!key(row.commodity)||!whole(row.count,1)||!whole(row.delivered)||row.delivered>=row.count)return null;
    return {id:String(row.missionId),name:trim(row.name)||'Wing mining mission',commodity:key(row.commodity),
      commodityName:trim(row.commodityName)||trim(row.commodity),count:row.count,delivered:row.delivered,
      destinationSystem:trim(row.destinationSystem),destinationStation:trim(row.destinationStation),updatedAt:row.updatedAt};
  }
  function groups(rows){
    const unique=new Set(),out=new Map();
    for(const row of rows){
      if(!row||!row.id||unique.has(row.id)||!row.commodity||!whole(row.count,1)||!whole(row.delivered)||row.delivered>=row.count)continue;
      unique.add(row.id);
      const g=out.get(row.commodity)||{key:row.commodity,name:row.commodityName||row.commodity,remaining:0,rows:[],destinations:new Set(),systems:new Set(),unknownDestination:false};
      g.remaining+=row.count-row.delivered;g.rows.push(row);
      if(row.destinationSystem){
        g.systems.add(row.destinationSystem);
        g.destinations.add([row.destinationSystem,row.destinationStation].filter(Boolean).join(' / '));
      }else g.unknownDestination=true;
      out.set(row.commodity,g);
    }
    return [...out.values()].map(g=>({...g,destinations:[...g.destinations],systems:[...g.systems]})).sort((a,b)=>a.name.localeCompare(b.name));
  }
  function workload(group,stock,capacity){
    const held=integer(stock,0,100000000);
    if(held===null)return {held:null,shortage:null,estimate:null,unused:null};
    const shortage=Math.max(0,group.remaining-held);
    return {held,shortage,estimate:shortage>0?planner().loads(shortage,capacity):null,unused:Math.max(0,held-group.remaining)};
  }
  function sourceUrl(group,shortage,capacity,system,pad,confirmed){
    const reference=trim(system),hold=planner().capacity(capacity);
    if(!confirmed||!whole(shortage,1,128000000)||!reference||reference.length>140||!['0','2','3'].includes(String(pad)))return null;
    const params=new URLSearchParams({wmm:'1',commodity:group.name,referenceSystem:reference,
      minVolume:'1',minPad:String(pad),targetTons:String(shortage)});
    if(hold!==null)params.set('cargoCapacity',String(hold));
    return '/trading/?'+params+'#commodity-search';
  }

  function connect(root){
    if(!root||!planner())return;
    const $=sel=>root.querySelector(sel);
    const capacity=document.querySelector('#logistics-command-center [data-hauling-capacity]');
    const mode=$('[data-wmm-mode]'),loadButton=$('[data-wmm-load]'),status=$('[data-wmm-status]'),scoutList=$('[data-wmm-scout-list]'),
      manualList=$('[data-wmm-manual-list]'),form=$('[data-wmm-manual-form]'),manualError=$('[data-wmm-manual-error]'),
      results=$('[data-wmm-groups]'),empty=$('[data-wmm-empty]'),copy=$('[data-wmm-copy]'),copyStatus=$('[data-wmm-copy-status]');
    let scout=[],manual=[],selected=new Set(),busy=false,groupViews=[];
    const prefs=new Map();
    const el=(tag,cls,text)=>{const node=document.createElement(tag);if(cls)node.className=cls;if(text!==undefined)node.textContent=text;return node;};
    const active=()=>mode.value==='scout'?scout.filter(row=>selected.has(row.id)):manual;
    const input=(label,type,value='',extra={})=>{
      const wrap=el('label','wmm-field'),caption=el('span','',label),field=el('input','');
      Object.assign(field,{type,value,...extra});wrap.append(caption,field);return {wrap,field};
    };
    function age(value){
      const n=Date.parse(value||'');
      if(!Number.isFinite(n)||n>Date.now()+300000)return 'Unknown observation time';
      const hours=Math.max(0,Math.floor((Date.now()-n)/3600000));
      return (hours<1?'Less than 1h ago':hours<48?hours+'h ago':Math.floor(hours/24)+'d ago')+' · '+new Date(n).toISOString().slice(0,16).replace('T',' ')+' UTC';
    }
    function renderScout(){
      scoutList.replaceChildren();
      for(const row of scout){
        const item=el('label','wmm-mission'),check=el('input','');check.type='checkbox';check.checked=selected.has(row.id);
        const info=el('div','');
        info.append(el('strong','',row.name+' · '+row.commodityName),
          el('span','',fmt(row.count-row.delivered)+' t remaining in snapshot · '+([row.destinationSystem,row.destinationStation].filter(Boolean).join(' / ')||'Destination unknown')),
          el('small','wmm-muted','Last mission observation: '+age(row.updatedAt)));
        check.addEventListener('change',()=>{if(check.checked)selected.add(row.id);else selected.delete(row.id);renderGroups(true);});
        item.append(check,info);scoutList.append(item);
      }
    }
    function renderManual(){
      manualList.replaceChildren();
      for(const row of manual){
        const item=el('div','wmm-mission'),info=el('div','');
        info.append(el('strong','',row.name+' · '+row.commodityName),
          el('span','',fmt(row.count-row.delivered)+' t remaining · '+[row.destinationSystem,row.destinationStation].filter(Boolean).join(' / ')));
        const button=el('button','btn btn-ghost','Remove');button.type='button';button.setAttribute('aria-label','Remove '+row.name);
        button.addEventListener('click',()=>{manual=manual.filter(r=>r.id!==row.id);renderManual();renderGroups(true);});
        item.append(info,button);manualList.append(item);
      }
    }
    function updateView(view){
      const {g,p,metrics,link,sourceNote,crewButton}=view,w=workload(g,p.stock,capacity?.value);
      const hold=planner().capacity(capacity?.value);
      metrics.replaceChildren();
      const metric=(name,value)=>{const box=el('div','');box.append(el('span','',name),el('strong','',value));metrics.append(box);};
      metric('Outstanding',fmt(g.remaining)+' t');
      metric('Still to acquire',w.shortage===null?'Unknown':fmt(w.shortage)+' t');
      metric('Acquisition loads',w.shortage===0?'0':w.estimate?fmt(w.estimate.trips):'—');
      const final=w.estimate?'Final acquisition load: '+fmt(w.estimate.finalLoad)+' t. ':'';
      sourceNote.textContent=w.shortage===null?'Enter confirmed available, legal, uncommitted cargo (0 if none).':w.shortage===0?'Entered stock covers the outstanding tonnage. Check delivery requirements.':
        final+(hold===null?'Enter available cargo in the shared hauling planner to estimate loads. ':'')+'Acquisition only; delivery destinations and market supply are not a route or reservation.';
      const href=sourceUrl(g,w.shortage,capacity?.value,p.system,p.pad,p.allowed);
      link.hidden=!href;
      if(href)link.href=href;else link.removeAttribute('href');
      crewButton.hidden=!globalThis.MongrelCrewPlanner||!Number.isSafeInteger(w.shortage)||w.shortage<=0;
      copyStatus.textContent='';
    }
    function renderGroups(resetConfirmation=false){
      if(resetConfirmation)globalThis.MongrelCrewPlanner?.invalidate('wing');
      results.replaceChildren();groupViews=[];
      const grouped=groups(active());
      empty.hidden=grouped.length>0;copy.hidden=!grouped.length;
      for(const g of grouped){
        const prefKey=mode.value+':'+g.key;
        const p=prefs.get(prefKey)||{stock:'',system:g.systems.length===1&&!g.unknownDestination?g.systems[0]:'',pad:'0',allowed:false};
        // A changed mission set invalidates prior purchase permission.
        if(resetConfirmation){p.allowed=false;if(!p.system&&g.systems.length===1&&!g.unknownDestination)p.system=g.systems[0];}
        prefs.set(prefKey,p);
        const card=el('article','wmm-group'),heading=el('div','wmm-group-heading');
        heading.append(el('h4','',g.name),el('span','wmm-muted',g.rows.length+' distinct mission'+(g.rows.length===1?'':'s')));
        const locations=el('p','wmm-destinations','Deliver to: '+(g.destinations.join(' · ')||'Unknown')+(g.unknownDestination&&g.destinations.length?' · other destination unknown':''));
        const metrics=el('div','wmm-metrics');
        const stock=input('Uncommitted cargo already held (t)','number',p.stock,{min:'0',max:'100000000',step:'1',inputMode:'numeric',placeholder:'0 if none'});
        const system=input('Search near system','text',p.system,{maxLength:140,placeholder:'Enter a reference system'});
        const padLabel=el('label','wmm-field'),padCaption=el('span','','Minimum landing pad'),pad=el('select','');
        for(const [value,label] of [['0','Any pad'],['2','Medium or large'],['3','Large']]){const option=el('option','',label);option.value=value;pad.append(option);}pad.value=p.pad;padLabel.append(padCaption,pad);
        const fields=el('div','wmm-group-fields');fields.append(stock.wrap,system.wrap,padLabel);
        const consent=el('label','wmm-check'),check=el('input','');check.type='checkbox';check.checked=p.allowed;
        consent.append(check,el('span','','I checked that every included mission accepts market-purchased cargo.'));
        const sourceNote=el('p','wmm-muted'),link=el('a','btn btn-primary','Prepare buy search (new tab)');link.hidden=true;link.target='_blank';link.rel='noopener';
        const crewButton=el('button','btn btn-ghost','Plan crew acquisition');crewButton.type='button';crewButton.hidden=true;crewButton.dataset.crewUseSource='wing';
        crewButton.addEventListener('click',()=>{
          const w=workload(g,p.stock,capacity?.value);
          globalThis.MongrelCrewPlanner?.useSource({kind:'wing',stage:'acquisition',target:w.shortage,title:g.name+' wing mission acquisition',
            place:g.destinations.join(' · ')+(g.unknownDestination?' · Destination unconfirmed':''),
            snapshot:mode.value==='scout'?'Selected Scout mission snapshot':'Manual distinct mission inputs',
            note:'Acquisition only. Net of '+fmt(w.held)+' t entered uncommitted cargo, counted once. Confirm current missions, stock and permitted acquisition methods.'});
        });
        card.append(heading,locations,metrics,fields,consent,sourceNote,link,crewButton);
        if(globalThis.MongrelMultiCommodityOperation&&g.destinations.length===1&&!g.unknownDestination&&g.rows.every(r=>r.destinationSystem&&r.destinationStation)){
          const operationButton=el('button','btn btn-ghost','Add requirement to operation');operationButton.type='button';operationButton.dataset.operationImport='wing';
          operationButton.addEventListener('click',()=>globalThis.MongrelMultiCommodityOperation.prepareDemand({kind:'wing',commodity:g.name,target:g.remaining,destination:g.destinations[0],snapshot:mode.value==='scout'?'Selected Scout mission snapshot, confirm live missions':'Distinct manual mission inputs, confirm live missions'}));card.append(operationButton);
        }
        results.append(card);
        const view={g,p,metrics,link,sourceNote,crewButton};groupViews.push(view);
        stock.field.addEventListener('input',()=>{if(p.stock!==stock.field.value)globalThis.MongrelCrewPlanner?.invalidate('wing');p.stock=stock.field.value;updateView(view);});
        system.field.addEventListener('input',()=>{p.system=system.field.value;updateView(view);});
        pad.addEventListener('change',()=>{p.pad=pad.value;updateView(view);});
        check.addEventListener('change',()=>{p.allowed=check.checked;updateView(view);});
        updateView(view);
      }
    }
    function switchMode(){
      $('[data-wmm-scout]').hidden=mode.value!=='scout';
      $('[data-wmm-manual]').hidden=mode.value!=='manual';
      renderGroups(true);
    }
    async function load(){
      if(busy)return;busy=true;loadButton.disabled=true;status.textContent='Loading your private Scout mission snapshot…';
      scout=[];selected.clear();renderScout();if(mode.value==='scout')renderGroups(true);
      const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),15000);
      try{
        const r=await fetch('/api/member/wing-mining-missions',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:controller.signal});
        const body=await r.json();
        if(!r.ok||body?.ok!==true||!['loaded','unlinked','not_found'].includes(body.state)||!Array.isArray(body.missions))throw new Error('snapshot_unavailable');
        if(body.state==='loaded'){
          scout=body.missions.map(candidate).filter(Boolean);
          status.textContent=scout.length?'Last stored snapshot: '+age(body.snapshotUpdatedAt)+'. Select only missions you have confirmed are still active and quantities current.':
            'No outstanding recognized wing mining missions in the stored snapshot. This does not verify your current missions; use manual entry.';
        }else status.textContent=body.state==='unlinked'?'No linked Frontier commander. Use manual entry or connect your own Elite account.':'No stored Scout mission snapshot for your linked commander. Use manual entry.';
        renderScout();if(mode.value==='scout')renderGroups(true);
      }catch{status.textContent='Scout snapshot unavailable. No missions loaded; retry or use manual entry.';}
      finally{clearTimeout(timeout);busy=false;loadButton.disabled=false;loadButton.textContent='Refresh my Scout missions';}
    }
    form.addEventListener('submit',event=>{
      event.preventDefault();const data=new FormData(form),row=manualRow(Object.fromEntries(data));
      if(!row){manualError.textContent='Enter distinct mission details and a delivered quantity less than its required tonnage.';return;}
      if(manual.some(m=>m.id===row.id)){manualError.textContent='That mission reference is already in this plan. Do not enter a wing-shared mission twice.';return;}
      if(manual.length>=128){manualError.textContent='This local plan supports up to 128 distinct missions.';return;}
      manual.push(row);form.reset();manualError.textContent='';renderManual();renderGroups(true);
    });
    mode.addEventListener('change',switchMode);loadButton.addEventListener('click',load);
    capacity?.addEventListener('input',()=>groupViews.forEach(updateView));
    window.addEventListener('storage',()=>groupViews.forEach(updateView));
    copy.addEventListener('click',async()=>{
      const lines=['Wing mining planning brief — confirm missions, stock and markets in game. Not an assignment or reward claim.'];
      for(const {g,p} of groupViews){const w=workload(g,p.stock,capacity?.value);
        lines.push(g.name+': '+fmt(g.remaining)+' t outstanding across '+g.rows.length+' distinct mission(s); '+(w.shortage===null?'stock unknown':fmt(w.shortage)+' t still to acquire')+(w.estimate?'; '+fmt(w.estimate.trips)+' acquisition loads':'')+'. Delivery: '+(g.destinations.join(' / ')||'unconfirmed')+(g.unknownDestination&&g.destinations.length?' / other destination unconfirmed':'')+'.');
      }
      try{await navigator.clipboard.writeText(lines.join('\n'));copyStatus.textContent='Planning brief copied.';}
      catch{copyStatus.textContent='Clipboard unavailable. Select and copy the displayed estimates.';}
    });
    switchMode();
  }
  globalThis.MongrelWingMining=Object.freeze({connect,manualRow,candidate,groups,workload,sourceUrl});
})();
