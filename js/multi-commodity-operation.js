/* Local, advisory multi-commodity manifest and capacity packing. No automatic persistence,
 * stock reservation, game movement, route/ETA inference, or delivery credit. */
(() => {
  const MAX_TOTAL=128000000,MAX_HOLD=100000,MAX_ROWS=20;
  const clean=(v,max=160)=>typeof v==='string'?v.trim().slice(0,max):'';
  const key=v=>clean(v,320).toLowerCase().replace(/[^a-z0-9]/g,'');
  const locationKey=v=>clean(v,320).toLowerCase().replace(/\s+/g,' ');
  const whole=(v,min,max)=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=min&&v<=max;
  const integer=(v,min,max)=>{const s=String(v??'').trim();return /^\d+$/.test(s)&&whole(Number(s),min,max)?Number(s):null;};
  const fmt=v=>v.toLocaleString('en-US');
  const PRIORITY={high:0,normal:1,low:2};
  const STAGES={acquisition:'Acquire missing cargo',loading:'Load confirmed origin stock',unloading:'Unload carrier at destination',direct:'Deliver from origin',delivery:'Deliver staged destination stock'};
  const CREW_STAGES={acquisition:'acquisition',loading:'carrier_loading',unloading:'carrier_unloading',direct:'destination_delivery',delivery:'destination_delivery'};
  const normalizeRow=raw=>{
    const commodity=clean(raw?.commodity,100),id=key(commodity),priority=raw?.priority;
    const target=integer(raw?.target,1,MAX_TOTAL),origin=integer(raw?.origin,0,MAX_TOTAL),aboard=integer(raw?.aboard,0,MAX_HOLD),
      staged=integer(raw?.staged,0,MAX_TOTAL),delivered=integer(raw?.delivered,0,MAX_TOTAL);
    if(!id||!Object.hasOwn(PRIORITY,priority)||target===null||[origin,aboard,staged,delivered].some(v=>v===null))return {error:'Enter commodity, priority, target and all four confirmed quantities (0 if none).'};
    if(origin+aboard+staged+delivered>target)return {error:commodity+': entered cargo exceeds the target; each ton can occupy only one custody stage.'};
    return {id,commodity,target,origin,aboard,staged,delivered,priority,marketAllowed:raw.marketAllowed===true,source:clean(raw.source,320),sourceDestination:clean(raw.sourceDestination,320)};
  };
  const order=(a,b)=>PRIORITY[a.priority]-PRIORITY[b.priority]||a.id.localeCompare(b.id);
  function calculate(raw,manifest){
    if(!['direct','carrier'].includes(raw?.mode)||!['unknown','origin','transit','destination'].includes(raw?.phase)||!['ready','priority'].includes(raw?.strategy))return {error:'Choose operation mode, location and loading priority.'};
    if(!Array.isArray(manifest)||!manifest.length||manifest.length>MAX_ROWS)return {error:'Add 1–20 distinct commodity requirements.'};
    const rows=manifest.map(normalizeRow);
    if(rows.some(r=>r.error))return rows.find(r=>r.error);
    if(new Set(rows.map(r=>r.id)).size!==rows.length)return {error:'Duplicate commodity — reconcile the combined requirement in one line.'};
    if(rows.some(r=>r.sourceDestination&&locationKey(r.sourceDestination)!==locationKey(raw.destination)))return {error:'An imported requirement belongs to a different destination. Restore the destination or explicitly detach the copied source after reviewing the target.'};
    rows.sort(order);const sum=(field)=>rows.reduce((n,r)=>n+r[field],0);
    const total=sum('target'),aboard=sum('aboard');
    if(total>MAX_TOTAL||aboard>MAX_HOLD)return {error:'Combined target or aboard cargo exceeds the supported limit.'};
    if(raw.mode==='direct'&&aboard>0)return {error:'Direct delivery cannot include cargo aboard a Fleet Carrier. Reconcile custody or switch to carrier transport.'};
    const free=integer(raw.free,0,MAX_HOLD),desired=integer(raw.desired,1,MAX_HOLD);
    if(raw.mode==='carrier'&&((String(raw.free??'').trim()&&free===null)||(String(raw.desired??'').trim()&&desired===null)))return {error:'Enter valid confirmed free carrier space and optional lift target.'};
    if(raw.mode==='carrier'&&free!==null&&aboard+free>MAX_HOLD)return {error:'Operation cargo aboard plus confirmed free space exceeds the supported carrier limit.'};
    const originKnown=Boolean(clean(raw.origin,320)),destinationKnown=Boolean(clean(raw.destination,320)),carrierKnown=Boolean(clean(raw.carrier));
    const confirmed=raw.confirmed===true,context=confirmed&&originKnown&&destinationKnown&&carrierKnown;
    for(const r of rows){
      r.missing=r.target-r.origin-r.aboard-r.staged-r.delivered;
      r.carrierNeed=r.target-r.staged-r.delivered;
      r.loadNeed=r.carrierNeed-r.aboard;
      r.lift=null;r.loadNow=0;r.unloadNow=0;r.directNow=0;r.deliverNow=0;r.later=null;
    }
    let lift=null;
    if(raw.mode==='carrier'&&context&&raw.phase==='origin'&&free!==null){
      const limit=Math.min(sum('carrierNeed'),aboard+free);
      if(desired!==null&&(desired<aboard||desired>limit))return {error:'The optional lift must include all aboard operation cargo, fit free carrier space and not exceed remaining carrier need.'};
      lift=desired??limit;
      let left=lift-aboard;for(const r of rows)r.lift=r.aboard;
      const distribute=(field)=>{for(const r of rows){const take=Math.min(left,field(r));r.lift+=take;left-=take;}};
      if(raw.strategy==='ready')distribute(r=>Math.min(r.origin,r.loadNeed));
      distribute(r=>r.loadNeed-(r.lift-r.aboard));
      for(const r of rows)r.loadNow=raw.transferAccess===true?Math.min(r.origin,r.lift-r.aboard):0;
    }else if(raw.mode==='carrier'&&context&&['transit','destination'].includes(raw.phase)){
      lift=aboard;
      for(const r of rows){r.lift=r.aboard;r.unloadNow=raw.phase==='destination'&&raw.transferAccess===true?r.aboard:0;}
    }
    for(const r of rows){
      r.later=r.lift===null?null:r.carrierNeed-r.lift;
      r.directNow=raw.mode==='direct'&&confirmed&&originKnown&&destinationKnown&&raw.transferAccess===true&&raw.finalAccess===true?r.origin:0;
      r.deliverNow=confirmed&&destinationKnown&&raw.finalAccess===true?r.staged:0;
    }
    const stages={
      acquisition:rows.map(r=>({...r,tons:r.missing})),
      loading:rows.map(r=>({...r,tons:r.loadNow})),
      unloading:rows.map(r=>({...r,tons:r.unloadNow})),
      direct:rows.map(r=>({...r,tons:r.directNow})),
      delivery:rows.map(r=>({...r,tons:r.deliverNow}))
    };
    return {rows,total,origin:sum('origin'),aboard,staged:sum('staged'),delivered:sum('delivered'),missing:sum('missing'),
      remaining:total-sum('delivered'),free:raw.mode==='carrier'?free:null,lift,toLoadThisLift:lift===null?null:lift-aboard,
      later:lift===null?null:sum('carrierNeed')-lift,carrierNeed:sum('carrierNeed'),
      departureReview:raw.mode==='carrier'&&context&&raw.phase==='origin'&&raw.transferAccess===true&&raw.departure===true&&lift!==null&&lift>0&&lift===aboard,
      confirmed,mode:raw.mode,phase:raw.phase,stages};
  }
  // Fill each shared hold in priority order. Repeated homogeneous loads are
  // compressed; no per-ton or per-full-load loop even for huge targets.
  function pack(rows,rawHold){
    const hold=integer(rawHold,1,MAX_HOLD);
    if(hold===null||!Array.isArray(rows)||rows.length>MAX_ROWS||rows.some(r=>!r?.id||!Object.hasOwn(PRIORITY,r.priority)||!whole(r.tons,0,MAX_TOTAL))||
      new Set(rows.map(r=>r.id)).size!==rows.length)return {error:'Enter available ship cargo space and a valid stage manifest.'};
    const total=rows.reduce((n,r)=>n+r.tons,0);
    if(total>MAX_TOTAL)return {error:'Stage exceeds the supported target limit.'};
    const batches=[];let partial=[],used=0,loads=0,separate=0;
    const add=(items,tons,repeat=1)=>{batches.push({items,tons,repeat});loads+=repeat;};
    const part=(r,tons)=>({id:r.id,commodity:r.commodity,tons});
    for(const r of [...rows].sort(order)){
      let left=r.tons;separate+=Math.ceil(left/hold);
      if(used&&left){const n=Math.min(left,hold-used);partial.push(part(r,n));left-=n;used+=n;if(used===hold){add(partial,used);partial=[];used=0;}}
      const full=Math.floor(left/hold);if(full){add([part(r,hold)],hold,full);left-=full*hold;}
      if(left){partial.push(part(r,left));used+=left;}
    }
    if(used)add(partial,used);
    return {hold,total,loads,separate,batches};
  }
  function normalizeDemand(value){
    if(!['construction','wing'].includes(value?.kind)||!key(value.commodity)||!whole(value.target,1,MAX_TOTAL)||
      !clean(value.destination,320))return null;
    return {commodity:clean(value.commodity,100),target:value.target,destination:clean(value.destination,320),
      source:(value.kind==='construction'?'Construction board':'Wing mission group')+' · '+clean(value.snapshot,240)+' · Net outstanding target at copy time; previous credited deliveries are already excluded. Recheck source.'};
  }
  function sourceUrl(row,near,pad,hold,confirmed){
    const reference=clean(near,140),capacity=integer(hold,1,MAX_HOLD);
    if(!confirmed||row?.marketAllowed!==true||!whole(row.missing,1,MAX_TOTAL)||!key(row.commodity)||!reference||!['1','2','3'].includes(String(pad)))return null;
    const params=new URLSearchParams({operation:'1',commodity:row.commodity,referenceSystem:reference,minVolume:'1',minPad:String(pad),targetTons:String(row.missing)});
    if(capacity!==null)params.set('cargoCapacity',String(capacity));
    return '/trading/?'+params+'#commodity-search';
  }
  // Scout's v1 clipboard envelope. Exports only the already-calculated stage
  // and first packed load, never the underlying manifest or source identifiers.
  const BRIEF_STAGES={direct:['acquisition','direct','delivery'],carrier:['acquisition','loading','unloading','delivery']};
  const briefLabel=(value,max,allowEmpty=false)=>{
    if(typeof value!=='string'||value.length>max||value!==value.trim()||
       /[\p{C}\p{Zl}\p{Zp}<>\\]/u.test(value)||/:\/\/|^\/|^[a-z]:/i.test(value)||(!allowEmpty&&!value))return null;
    return value;
  };
  const briefKey=value=>{
    // The same English journal-key normalization used by Scout, including
    // $..._Name; and limpets. Refuse uncertain/non-ASCII aliases at export.
    if(!briefLabel(value,100)||!/^[-a-z0-9 $._'();+&]+$/i.test(value))return null;
    let item=value;if(item.startsWith('$')&&item.endsWith(';'))item=item.slice(1,-1);
    let k=item.replace(/_name$/i,'').toLowerCase().replace(/[^a-z0-9]/g,'');
    if(['limpet','limpets','drones'].includes(k))k='drones';
    return k.length>0&&k.length<=64?k:null;
  };
  function flightBrief(raw,plan,packed,now=new Date()){
    if(!raw||raw.confirmed!==true||plan?.confirmed!==true||plan.mode!==raw.mode||
       !Object.hasOwn(BRIEF_STAGES,raw.mode)||!BRIEF_STAGES[raw.mode].includes(raw.stage)||!whole(packed?.hold,1,MAX_HOLD)||
       !whole(packed?.total,1,MAX_TOTAL)||!whole(packed?.loads,1,MAX_TOTAL)||
       !(now instanceof Date)||!Number.isFinite(now.getTime())||
       !['title','origin','destination','carrier'].every(k=>raw[k]===undefined||typeof raw[k]==='string'))return null;
    const title=briefLabel((raw.title||'').trim()||'Untitled operation',160);
    const origin=briefLabel((raw.origin||'').trim(),320,true);
    const destination=briefLabel((raw.destination||'').trim(),320,true);
    const carrier=briefLabel(raw.mode==='carrier'?(raw.carrier||'').trim():'',160,true);
    const rows=plan.stages?.[raw.stage],batch=packed.batches?.[0];
    if([title,origin,destination,carrier].includes(null)||!Array.isArray(rows)||!Array.isArray(batch?.items))return null;
    const stageRows=rows.filter(r=>r.tons>0).map(r=>({commodity:r.commodity,tons:r.tons}));
    const firstLoad=batch.items.map(r=>({commodity:r.commodity,tons:r.tons}));
    const totals=new Map();
    function validate(items,subset){
      if(!items.length||items.length>MAX_ROWS)return null;
      const seen=new Set();let sum=0;
      for(const r of items){
        const k=briefKey(r.commodity);
        if(!k||seen.has(k)||!whole(r.tons,1,MAX_TOTAL)||
           (subset&&(!totals.has(k)||totals.get(k).commodity!==r.commodity||totals.get(k).tons<r.tons)))return null;
        seen.add(k);if(!subset)totals.set(k,r);sum+=r.tons;
      }
      return sum;
    }
    if(validate(stageRows,false)!==packed.total||validate(firstLoad,true)!==Math.min(packed.hold,packed.total)||
       packed.loads!==Math.ceil(packed.total/packed.hold))return null;
    const envelope={kind:'mongrel-logistics-flight-brief',version:1,copiedAt:now.toISOString(),source:'confirmed-local-plan',
      mode:raw.mode,stage:raw.stage,title,origin,destination,carrier,plannedHold:packed.hold,
      stageTotal:packed.total,loads:packed.loads,rows:stageRows,firstLoad};
    return new TextEncoder().encode(JSON.stringify(envelope)).length<=16384?envelope:null;
  }
  // Portable, explicitly saved planning data, never a live cargo or access assertion.
  const DRAFT_KIND='mongrel-logistics-operation-draft',DRAFT_MAX_BYTES=65536;
  const draftFields=['mode','title','origin','destination','carrier','desired','strategy','near','pad','stage'];
  const rowFields=['commodity','target','origin','aboard','staged','delivered','priority','marketAllowed','source','sourceDestination'];
  const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
  const draftText=(v,max)=>typeof v==='string'&&v===v.trim()&&v.length<=max&&!/[\x00-\x1f\x7f-\x9f]/.test(v);
  const draftError=error=>({error});
  const reviewContext=context=>({...context,phase:'unknown',free:'',confirmed:false,transferAccess:false,finalAccess:false,departure:false});
  function validateDraft(value){
    if(!exact(value,['kind','version','savedAt','context','rows'])||value.kind!==DRAFT_KIND||value.version!==1)
      return draftError('This is not a supported Mongrel operation draft.');
    if(typeof value.savedAt!=='string'||!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(value.savedAt)||
       !Number.isFinite(Date.parse(value.savedAt))||new Date(value.savedAt).toISOString()!==value.savedAt)
      return draftError('The saved date is invalid.');
    const c=value.context;
    if(!exact(c,draftFields)||!['carrier','direct'].includes(c.mode)||!['ready','priority'].includes(c.strategy)||
       !['','1','2','3'].includes(c.pad)||!(c.mode==='carrier'?['acquisition','loading','unloading','delivery']:['acquisition','direct','delivery']).includes(c.stage)||
       !draftText(c.title,160)||!draftText(c.origin,320)||!draftText(c.destination,320)||!draftText(c.carrier,160)||!draftText(c.near,140)||
       typeof c.desired!=='string'||(c.desired!==''&&(integer(c.desired,1,MAX_HOLD)===null||String(Number(c.desired))!==c.desired)))
      return draftError('The saved operation settings are invalid.');
    if(!Array.isArray(value.rows)||!value.rows.length||value.rows.length>MAX_ROWS)
      return draftError('A draft must contain 1–20 commodity requirements.');
    const rows=[];
    for(const r of value.rows){
      if(!exact(r,rowFields)||!draftText(r.commodity,100)||!draftText(r.source,320)||!draftText(r.sourceDestination,320)||
         Boolean(r.source)!==Boolean(r.sourceDestination)||typeof r.marketAllowed!=='boolean'||!['high','normal','low'].includes(r.priority)||
         !whole(r.target,1,MAX_TOTAL)||!whole(r.aboard,0,MAX_HOLD)||['origin','staged','delivered'].some(k=>!whole(r[k],0,MAX_TOTAL)))
        return draftError('The saved commodity requirements are invalid.');
      const normalized=normalizeRow(r);if(normalized.error)return normalized;rows.push(normalized);
    }
    const raw=reviewContext(c),plan=calculate(raw,rows);
    if(plan.error)return draftError(plan.error);
    return {savedAt:value.savedAt,context:raw,rows,total:plan.total};
  }
  function readDraft(text){
    if(typeof text!=='string'||text.length>DRAFT_MAX_BYTES||new TextEncoder().encode(text).length>DRAFT_MAX_BYTES)
      return draftError('The operation draft exceeds the 64 KiB size limit.');
    try{return validateDraft(JSON.parse(text));}catch{return draftError('The operation draft is not valid JSON.');}
  }
  function writeDraft(raw,manifest,now=new Date()){
    if(!(now instanceof Date)||!Number.isFinite(now.getTime())||!Array.isArray(manifest)||manifest.length>MAX_ROWS)return draftError('Unable to create operation draft.');
    const context=Object.fromEntries(draftFields.map(k=>[k,typeof raw[k]==='string'?raw[k].trim():raw[k]]));
    if(context.desired!==''){const desired=integer(context.desired,1,MAX_HOLD);if(desired===null)return draftError('Enter a valid optional lift target.');context.desired=String(desired);}
    const rows=manifest.map(r=>Object.fromEntries(rowFields.map(k=>[k,r[k]])));
    const text=JSON.stringify({kind:DRAFT_KIND,version:1,savedAt:now.toISOString(),context,rows},null,2);
    const checked=readDraft(text);
    return checked.error?checked:{text};
  }
  let controller=null;
  function connect(root){
    if(!root)return null;
    const $=s=>root.querySelector(s),el=(tag,cls,t)=>{const node=document.createElement(tag);if(cls)node.className=cls;if(t!==undefined)node.textContent=t;return node;};
    const context=$('[data-operation-context]'),fields=Object.fromEntries(['mode','title','origin','destination','carrier','phase','free','desired','strategy','confirmed','transferAccess','finalAccess','departure','near','pad','stage'].map(k=>[k,context.elements.namedItem(k)]));
    const form=$('[data-operation-row-form]'),rf=Object.fromEntries(['commodity','target','priority','origin','aboard','staged','delivered','marketAllowed'].map(k=>[k,form.elements.namedItem(k)]));
    const roster=$('[data-operation-rows]'),metrics=$('[data-operation-metrics]'),status=$('[data-operation-status]'),formStatus=$('[data-operation-form-status]'),draftStatus=$('[data-operation-draft]'),
      cargo=$('[data-operation-cargo]'),manifestList=$('[data-operation-batches]'),stageStatus=$('[data-operation-stage-status]'),copy=$('[data-operation-copy]'),copyBrief=$('[data-operation-copy-brief]'),copyStatus=$('[data-operation-copy-status]'),
      crew=$('[data-operation-crew]'),cancel=$('[data-operation-cancel]'),save=$('[data-operation-save]'),carrierFields=$('[data-operation-carrier-fields]');
    const hold=document.querySelector('#logistics-command-center [data-hauling-capacity]');
    let manifest=[],editing=null,draft=null,plan=null,packed=null,suppliers=null;
    const read=set=>Object.fromEntries(Object.entries(set).map(([k,v])=>[k,v.type==='checkbox'?v.checked:v.value]));
    const reveal=()=>{root.open=true;if(!globalThis.MongrelMemberWorkspace?.reveal(root.id))requestAnimationFrame(()=>root.scrollIntoView({block:'start',behavior:'smooth'}));};
    const invalidate=()=>globalThis.MongrelCrewPlanner?.invalidate('operation');
    const dirty=()=>Boolean(editing||draft||rf.marketAllowed.checked||rf.priority.value!=='normal'||rf.commodity.value.trim()||rf.target.value.trim()||[rf.origin,rf.aboard,rf.staged,rf.delivered].some(x=>x.value.trim()));
    function resetDraft(){form.reset();editing=null;draft=null;draftStatus.textContent='';save.textContent='Add commodity';cancel.hidden=true;formStatus.textContent='';suppliers?.sync();}
    function clearConfirmations(){fields.confirmed.checked=false;fields.transferAccess.checked=false;fields.finalAccess.checked=false;fields.departure.checked=false;}
    function changed(){invalidate();render();}
    function resetStageOptions(){
      const carrier=fields.mode.value==='carrier';carrierFields.hidden=!carrier;
      const prior=fields.stage.value,keys=carrier?['acquisition','loading','unloading','delivery']:['acquisition','direct','delivery'];
      fields.stage.replaceChildren(...keys.map(k=>{const o=el('option','',STAGES[k]);o.value=k;return o;}));
      fields.stage.value=keys.includes(prior)?prior:keys[0];
    }
    function renderRows(){
      roster.replaceChildren();
      for(const row of [...manifest].sort(order)){
        const card=el('article','operation-card'),top=el('div','operation-row-head');
        const title=el('div','');title.append(el('strong','',row.commodity+' · '+fmt(row.target)+' t'),el('small','wmm-muted',row.priority+' priority'));
        const actions=el('div','crew-roster-actions'),edit=el('button','btn btn-ghost','Edit'),remove=el('button','btn btn-ghost','Remove');
        edit.type=remove.type='button';edit.setAttribute('aria-label','Edit '+row.commodity+' manifest');remove.setAttribute('aria-label','Remove '+row.commodity+' manifest');
        edit.addEventListener('click',()=>{if(dirty()){formStatus.textContent='Finish or cancel the current draft first.';cancel.hidden=false;return;}editing=row.id;draft=null;for(const [k,v] of Object.entries(rf))if(v.type==='checkbox')v.checked=row[k]===true;else v.value=String(row[k]??'');save.textContent='Save changes';cancel.hidden=false;draftStatus.textContent=row.source||'';formStatus.textContent='';rf.commodity.focus();suppliers?.sync();});
        remove.addEventListener('click',()=>{manifest=manifest.filter(r=>r.id!==row.id);if(editing===row.id)resetDraft();clearConfirmations();renderRows();changed();});
        actions.append(edit,remove);top.append(title,actions);card.append(top,el('small','wmm-muted','Origin '+fmt(row.origin)+' t · Aboard '+fmt(row.aboard)+' t · Staged '+fmt(row.staged)+' t · Delivered '+fmt(row.delivered)+' t'));
        if(row.source){card.append(el('small','wmm-muted',row.source+' · '+row.sourceDestination));const detach=el('button','btn btn-ghost','Detach copied source');detach.type='button';detach.addEventListener('click',()=>{if(dirty()){formStatus.textContent='Finish or cancel the current draft first.';return;}manifest=manifest.map(r=>r.id===row.id?{...r,source:'',sourceDestination:''}:r);clearConfirmations();renderRows();changed();});card.append(detach);}roster.append(card);
      }
    }
    function render(){
      metrics.replaceChildren();cargo.replaceChildren();manifestList.replaceChildren();copyStatus.textContent='';copy.hidden=crew.hidden=true;if(copyBrief)copyBrief.hidden=true;packed=null;
      const raw=read(fields);plan=calculate(raw,manifest);suppliers?.sync();
      if(plan.error){status.textContent=plan.error;stageStatus.textContent='';return;}
      const metric=(title,value)=>{const e=el('div','crew-metric');e.append(el('span','',title),el('strong','',typeof value==='number'?fmt(value)+' t':value));metrics.append(e);};
      metric('Target',plan.total);metric('Awaiting acquisition',plan.missing);metric('Origin stock',plan.origin);metric('Aboard carrier',plan.aboard);metric('Destination stock',plan.staged);metric('Delivered',plan.delivered);
      if(raw.mode==='carrier'){metric('Current lift',plan.lift===null?'Unknown':plan.lift);metric('Later lifts',plan.later===null?'Unknown':plan.later);}
      status.textContent=(plan.remaining?'Remaining final delivery: '+fmt(plan.remaining)+' t. ':'Target fully delivered in entered manifest. ')+
        (!raw.confirmed?'Review current cargo and check manifest confirmation before using transfer actions or a sourcing/crew handoff. ':'' )+
        (raw.mode==='carrier'&&plan.lift===null?'Carrier lift unknown until location, origin/destination and carrier are confirmed and free space is entered at loading. ':plan.departureReview?'Entered current lift is aboard; reviewed for departure only. ':'')+
        'No quantities have been moved or verified by the planner.';
      for(const row of plan.rows){
        const card=el('div','operation-card');card.append(el('strong','',row.commodity+' · '+fmt(row.missing)+' t to acquire'));
        if(raw.mode==='carrier')card.append(el('small','wmm-muted','Current lift: '+(row.lift===null?'unknown':fmt(row.lift)+' t')+' · Load now: '+fmt(row.loadNow)+' t · Later lift(s): '+(row.later===null?'unknown':fmt(row.later)+' t')));
        const href=sourceUrl(row,raw.near,raw.pad,hold?.value,raw.confirmed);
        if(href){const link=el('a','btn btn-ghost','Prepare '+row.commodity+' buy search (new tab)');link.href=href;link.target='_blank';link.rel='noopener';link.dataset.operationSearch='';card.append(link);}
        else if(row.missing>0)card.append(el('small','wmm-muted',row.marketAllowed?'Confirm manifest, reference system and pad to prepare a buy search.':'Market purchase not confirmed for this commodity.'));
        cargo.append(card);
      }
      const stage=raw.stage,rows=plan.stages[stage]||[],tons=rows.reduce((n,r)=>n+r.tons,0);
      packed=pack(rows,hold?.value);
      if(packed.error){stageStatus.textContent=STAGES[stage]+': '+fmt(tons)+' t. '+packed.error;return;}
      stageStatus.textContent=STAGES[stage]+': '+fmt(packed.total)+' t · '+fmt(packed.loads)+' shared-hold load(s) vs. '+fmt(packed.separate)+' separate-commodity load(s). '+(stage==='acquisition'?'Packing estimate only; different source stations may require additional trips.':'Only currently confirmed/actionable quantities at this stage. Separate routes and access must be checked.')+
        (raw.confirmed?'':' Manifest not confirmed; estimate only.');
      for(const batch of packed.batches){
        const item=el('article','operation-card');item.append(el('strong','',fmt(batch.repeat)+' × '+fmt(batch.tons)+' t load'),el('small','wmm-muted',batch.items.map(r=>r.commodity+' '+fmt(r.tons)+' t').join(' · ')));manifestList.append(item);
      }
      copy.hidden=!raw.confirmed||!packed.total;if(copyBrief)copyBrief.hidden=copy.hidden;crew.hidden=copy.hidden||!globalThis.MongrelCrewPlanner||!clean(raw.title);
    }
    context.addEventListener('submit',e=>e.preventDefault());
    form.addEventListener('submit',e=>{
      e.preventDefault();const raw=read(rf),old=manifest.find(r=>r.id===editing);
      const source=draft&&key(draft.commodity)===key(raw.commodity)&&draft.target===integer(raw.target,1,MAX_TOTAL)?draft.source:
        old&&key(old.commodity)===key(raw.commodity)&&old.target===integer(raw.target,1,MAX_TOTAL)?old.source:'';
      const sourceDestination=source?(draft?.destination||old?.sourceDestination||''):'';
      const row=normalizeRow({...raw,source,sourceDestination});
      if(row.error){formStatus.textContent=row.error;return;}
      if(row.sourceDestination&&locationKey(row.sourceDestination)!==locationKey(fields.destination.value)){formStatus.textContent='Restore the copied requirement destination or cancel the draft.';return;}
      if(manifest.some(x=>x.id===row.id&&x.id!==editing)){formStatus.textContent='Commodity already in manifest; edit the existing combined requirement.';return;}
      const next=[...manifest.filter(r=>r.id!==editing),row];
      if(next.length>MAX_ROWS||next.reduce((n,r)=>n+r.target,0)>MAX_TOTAL||next.reduce((n,r)=>n+r.aboard,0)>MAX_HOLD){formStatus.textContent='Combined manifest exceeds supported operation limits.';return;}
      manifest=next;resetDraft();clearConfirmations();renderRows();changed();
    });
    form.addEventListener('input',()=>{cancel.hidden=!dirty();suppliers?.sync();});
    form.addEventListener('change',()=>suppliers?.sync());
    cancel.addEventListener('click',resetDraft);
    for(const name of ['mode','title','origin','destination','carrier','phase']){
      const f=fields[name];f.addEventListener(f.tagName==='SELECT'?'change':'input',()=>{clearConfirmations();if(name==='mode')resetStageOptions();changed();});
    }
    for(const name of ['free','desired','near'])fields[name].addEventListener('input',()=>{if(name!=='near')fields.departure.checked=false;changed();});
    for(const name of ['strategy','confirmed','transferAccess','finalAccess','departure','pad','stage'])fields[name].addEventListener('change',()=>{if(['strategy','confirmed','transferAccess'].includes(name))fields.departure.checked=false;changed();});
    hold?.addEventListener('input',changed);
    // The shared hauling planner updates its field before this listener (it connects first).
    // Refresh derived packing and invalidate crew handoffs on another tab's actual capacity change.
    window.addEventListener('storage',event=>{if(event.key==='mongrel-hauling-capacity-v1'&&event.oldValue!==event.newValue)changed();});
    copy.addEventListener('click',async()=>{
      render();if(!plan||plan.error||!packed?.total||!fields.confirmed.checked)return;
      const raw=read(fields),lines=['Multi-commodity operation — '+(clean(raw.title)||'Untitled'),STAGES[raw.stage]+' · '+fmt(packed.total)+' t · '+fmt(packed.loads)+' shared-hold loads',
        'Origin: '+(clean(raw.origin,320)||'unconfirmed')+'; destination: '+(clean(raw.destination,320)||'unconfirmed')+(raw.mode==='carrier'?'; carrier: '+(clean(raw.carrier)||'unconfirmed'):'')];
      for(const b of packed.batches)lines.push(fmt(b.repeat)+' × '+fmt(b.tons)+' t: '+b.items.map(r=>r.commodity+' '+fmt(r.tons)+' t').join(' + '));
      lines.push('Packing proposal only; verify stock, source stations, cargo, routes and access. No cargo moved or reserved.');
      try{await navigator.clipboard.writeText(lines.join('\n'));copyStatus.textContent='Stage manifest copied.';}catch{copyStatus.textContent='Clipboard unavailable; copy the displayed loads manually.';}
    });
    copyBrief?.addEventListener('click',async()=>{
      render();
      if(dirty()){copyStatus.textContent='Save or cancel the commodity draft first.';return;}
      const brief=flightBrief(read(fields),plan,packed);
      if(!brief){copyStatus.textContent='Scout brief unavailable. Check confirmed stage, English commodity names, distinct aliases and plain location labels.';return;}
      try{await navigator.clipboard.writeText(JSON.stringify(brief));copyStatus.textContent='Scout flight brief copied. Open Scout → Logistics → Preview clipboard brief.';}
      catch{copyStatus.textContent='Clipboard unavailable. Your existing stage manifest has not changed.';}
    });
    crew.addEventListener('click',()=>{
      render();const raw=read(fields);if(!packed?.total||!plan?.confirmed||!clean(raw.title))return;
      globalThis.MongrelCrewPlanner?.useSource({kind:'operation',stage:CREW_STAGES[raw.stage],target:packed.total,title:clean(raw.title)+' · '+STAGES[raw.stage],
        place:raw.stage==='loading'?clean(raw.origin,320):raw.stage==='acquisition'?'Multiple sources; verify separately':clean(raw.destination,320),
        snapshot:'Manually confirmed local multi-commodity manifest',note:'Aggregate tonnage for this stage only; crew estimates do not assign individual commodities or confirm stock, routes or delivery.'});
    });
    function prepareDemand(raw){
      const demand=normalizeDemand(raw);reveal();
      if(!demand){formStatus.textContent='Source requirement is not a single confirmed destination and commodity.';return false;}
      if(dirty()){formStatus.textContent='Finish or cancel the current commodity draft before importing another.';return false;}
      if(manifest.some(r=>r.id===key(demand.commodity))){formStatus.textContent='Commodity already entered. Reconcile the total manually; the imported requirement was not added.';return false;}
      if(fields.destination.value.trim()&&locationKey(fields.destination.value)!==locationKey(demand.destination)){formStatus.textContent='Different delivery destination. Keep this operation separate; no requirement imported.';return false;}
      if(!fields.destination.value.trim()){fields.destination.value=demand.destination;clearConfirmations();changed();}
      draft=demand;rf.commodity.value=demand.commodity;rf.target.value=String(demand.target);cancel.hidden=false;
      draftStatus.textContent=demand.source+' Enter actual custody separately; previous mission stock and proposed purchases are not imported.';
      formStatus.textContent='Review target and enter all confirmed custody quantities before adding.';rf.origin.focus();suppliers?.sync();return true;
    }
    // Old cached member markup does not have the file controls yet. Keep its planner working.
    function connectDraftFiles(){
      const draftSave=$('[data-operation-file-save]'),draftOpen=$('[data-operation-file-open]'),draftInput=$('[data-operation-file-input]'),
        draftPreview=$('[data-operation-file-preview]'),draftSummary=$('[data-operation-file-summary]'),draftApply=$('[data-operation-file-apply]'),
        draftCancel=$('[data-operation-file-cancel]'),fileStatus=$('[data-operation-file-status]');
      if(![draftSave,draftOpen,draftInput,draftPreview,draftSummary,draftApply,draftCancel,fileStatus].every(Boolean))return;
      let pendingFile=null,fileGeneration=0;
      function dismissFile(){fileGeneration++;pendingFile=null;draftPreview.hidden=true;draftSummary.textContent='';}
      function rowDraftBlocked(){if(!dirty())return false;fileStatus.textContent='Finish or cancel the current commodity edit first.';return true;}
      draftSave.addEventListener('click',()=>{
        if(rowDraftBlocked())return;
        const result=writeDraft(read(fields),manifest);
        if(result.error){fileStatus.textContent=result.error;return;}
        let url,link;
        try{
          url=URL.createObjectURL(new Blob([result.text],{type:'application/json'}));
          link=el('a','');link.href=url;link.download='Mongrel-operation-draft.json';
          document.body.append(link);link.click();fileStatus.textContent='Draft download requested. Save the file somewhere you can find it later.';
        }catch{fileStatus.textContent='Unable to download draft in this browser. Your plan is unchanged.';}
        finally{link?.remove();if(url)setTimeout(()=>URL.revokeObjectURL(url),10000);}
      });
      draftOpen.addEventListener('click',()=>{if(!rowDraftBlocked())draftInput.click();});
      draftInput.addEventListener('change',async()=>{
        const file=draftInput.files?.[0];draftInput.value='';
        dismissFile();const generation=fileGeneration;
        if(!file)return;
        if(file.size>DRAFT_MAX_BYTES){fileStatus.textContent='The operation draft exceeds the 64 KiB size limit.';return;}
        fileStatus.textContent='Reading local draft…';
        let result;
        try{result=readDraft(await file.text());}catch{result=draftError('Unable to read this draft file.');}
        if(generation!==fileGeneration)return;
        if(result.error){fileStatus.textContent=result.error+' Current plan unchanged.';return;}
        pendingFile=result;
        draftSummary.textContent=(result.context.title||'Untitled operation')+' · '+result.rows.length+' commodities · '+fmt(result.total)+' t · Saved '+new Date(result.savedAt).toLocaleString();
        draftPreview.hidden=false;fileStatus.textContent='Draft ready for review. Current plan unchanged.';
      });
      draftCancel.addEventListener('click',()=>{dismissFile();fileStatus.textContent='Draft restore canceled. Current plan unchanged.';});
      draftApply.addEventListener('click',()=>{
        if(!pendingFile||rowDraftBlocked())return;
        const restored=pendingFile;
        for(const [k,v] of Object.entries(restored.context)){
          if(k==='stage')continue;
          if(fields[k].type==='checkbox')fields[k].checked=v===true;else fields[k].value=v;
        }
        resetStageOptions();fields.stage.value=restored.context.stage;
        manifest=restored.rows;resetDraft();clearConfirmations();dismissFile();renderRows();changed();
        fileStatus.textContent='Draft restored. Saved quantities and purchase eligibility are not current confirmations. Recheck cargo, location, free space and access before planning actions.';
      });
    }
    connectDraftFiles();resetStageOptions();resetDraft();renderRows();
    suppliers=globalThis.MongrelMixedSuppliers?.connect($("[data-mixed-sourcing]"),()=>({raw:read(fields),plan:calculate(read(fields),manifest),hold:hold?.value,dirty:dirty()}));
    render();controller={prepareDemand};return controller;
  }
  globalThis.MongrelMultiCommodityOperation=Object.freeze({normalizeRow,calculate,pack,normalizeDemand,sourceUrl,flightBrief,briefLabel,briefKey,readDraft,writeDraft,connect,prepareDemand:v=>controller?.prepareDemand(v)??false});
})();
