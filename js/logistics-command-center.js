/* Member-only, advisory logistics previews. The original boards own all actions. */
(() => {
  const KEYS=['colonization','carriers','trades'];
  const PLANNER=()=>globalThis.MongrelHaulingPlanner;
  const clean=value=>typeof value==='string'?value.trim():'';
  const whole=value=>typeof value==='number'&&Number.isSafeInteger(value)&&value>=0;
  const num=value=>whole(value)?value.toLocaleString():'';
  const title=value=>clean(value).replace(/_/g,' ').replace(/\b\w/g,c=>c.toUpperCase());
  const timestamp=value=>{const raw=clean(value);if(!raw)return null;const n=Date.parse(raw);return Number.isFinite(n)?n:null;};
  const descending=(a,b)=>(b??-Infinity)-(a??-Infinity)||0;
  const dateOrder=(a,b)=>descending(timestamp(a.updatedAt),timestamp(b.updatedAt));
  const compact=values=>values.filter(Boolean).join(' · ');
  const boardTime=(value,now=Date.now())=>{
    const n=timestamp(value);
    if(n===null||n>now+60000)return 'Unknown';
    const minutes=Math.max(0,Math.floor((now-n)/60000));
    if(minutes<1)return 'Just now';
    if(minutes<60)return minutes+'m ago';
    const hours=Math.floor(minutes/60);
    return hours<48?hours+'h ago':Math.floor(hours/24)+'d ago';
  };
  const location=(system,station)=>[clean(system),clean(station)].filter(Boolean).join(' / ');
  const STATUS={
    colonization:['active','paused','completed'],
    carriers:['planned','loading','ready','in_transit','on_station','complete'],
    trades:['active','complete','expired'],
  };
  const validRows=(key,rows)=>Array.isArray(rows)&&Object.hasOwn(STATUS,key)&&rows.every(row=>row&&typeof row==='object'&&!Array.isArray(row)&&STATUS[key].includes(row.status)&&(key!=='trades'||row.status!=='active'||['squad','credits'].includes(row.category)));
  const cargoPost=post=>['loading','unloading','refuel_tritium'].includes(post.activityType)||Boolean(clean(post.commodity)||post.targetQuantity>0||post.remainingQuantity>0);
  const expiryPast=(row,now)=>/^\d{4}-\d{2}-\d{2}$/.test(clean(row.expires))&&row.expires<new Date(now).toISOString().slice(0,10);
  const line=(label,value)=>value?{label,value}:null;

  function rowsFor(key,payload,now=Date.now()){
    if(key==='colonization'){
      return (payload.jobs||[]).filter(j=>j.status==='active').map(j=>{
        const plan=PLANNER().colony(j);
        const rank=whole(plan?.remaining)&&plan.remaining>0?0:whole(j.targetTons)&&j.targetTons>0&&whole(j.squadTons)&&j.squadTons>=j.targetTons?2:1;
        const funding=j.fundingMode==='none'?'Volunteer hauling':j.fundingMode==='member'?'Member-funded post':
          j.fundingMode==='squad'?(j.fundingApprovalStatus==='pending'?'Squad funding pending':j.fundingApprovalStatus==='rejected'?'Squad funding rejected':j.fundingApprovalStatus==='approved'?'Squad funding approved':'Funding unconfirmed'):'Funding unconfirmed';
        return {title:clean(j.title)||'Construction request',meta:compact([clean(j.commodity)||'Any construction cargo',funding]),place:location(j.system,j.buildName),
          lines:[line('Posted by',clean(j.postingCommander)||clean(j.postingOwnerName))],updatedAt:j.updatedAt,plan,rank,crewCommodity:clean(j.commodity),crewStage:'construction_delivery',operationDemand:j.scope==='market'&&j.marketId&&whole(plan?.remaining)&&plan.remaining>0&&clean(j.commodity)&&clean(j.system)&&clean(j.buildName)?{kind:'construction',commodity:clean(j.commodity),target:plan.remaining,destination:location(j.system,j.buildName),snapshot:'Posted '+(clean(j.updatedAt)||'unknown update time')}:null,
          search:[j.system,j.buildName,j.commodity,j.postingCommander,j.postingOwnerName]};
      }).sort((a,b)=>a.rank-b.rank||dateOrder(a,b));
    }
    if(key==='carriers'){
      return (payload.posts||[]).filter(p=>p.status!=='complete').map(p=>{
        const cargo=cargoPost(p);
        const departure=timestamp(p.departure),eta=timestamp(p.eta);
        return {title:compact([clean(p.carrierName)||clean(p.carrierCallsign)||'Carrier',title(p.activityType)])||'Carrier operation',
          meta:compact([p.priority==='urgent'?'Urgent':null,p.official?'Squad carrier post':null,title(p.status),clean(p.commodity)]),
          place:[clean(p.currentSystem),clean(p.destination)].filter(Boolean).join(' → '),
          lines:[line('Request',clean(p.purpose)),line('Carrier',clean(p.carrierCallsign)),line('Departure',departure===null?'Not posted':new Date(departure).toISOString().slice(0,16).replace('T',' ')+' UTC'),line('ETA',eta===null?null:new Date(eta).toISOString().slice(0,16).replace('T',' ')+' UTC')],
          updatedAt:p.updatedAt,plan:cargo?PLANNER().carrier(p):null,staging:['loading','unloading'].includes(p.activityType)&&clean(p.commodity)&&(clean(p.carrierName)||clean(p.carrierCallsign))?{carrier:compact([clean(p.carrierName),clean(p.carrierCallsign)]),commodity:clean(p.commodity),activity:p.activityType,current:clean(p.currentSystem),destination:clean(p.destination),remaining:p.remainingQuantity,updated:clean(p.updatedAt)}:null,crewCommodity:clean(p.commodity),crewStage:p.activityType==='loading'?'carrier_loading':p.activityType==='unloading'?'carrier_unloading':p.activityType==='refuel_tritium'?'carrier_refuel':'carrier_cargo',cargo,urgent:p.priority==='urgent',departure,
          search:[p.carrierCallsign,p.carrierCommander,p.ownerName,p.destination,p.currentSystem,p.commodity,p.purpose]};
      }).sort((a,b)=>Number(b.cargo)-Number(a.cargo)||Number(b.urgent)-Number(a.urgent)||
        (a.departure??Infinity)-(b.departure??Infinity)||dateOrder(a,b));
    }
    if(key==='trades'){
      return (payload.routes||[]).filter(r=>r.status==='active'&&['squad','credits'].includes(r.category)).map(r=>{
        const squad=r.category==='squad',past=expiryPast(r,now),managed=Boolean(r.optimizer?.managed);
        const allocation=managed?'':whole(r.profitPerTon)&&r.profitPerTon>0?num(r.profitPerTon)+' Cr/t posted':'';
        const rows=[line('Objective',clean(r.objective)),line('Pad',clean(r.padSize)?title(r.padSize):'Unknown'),line('Posted margin',allocation),line('Listed expiry',clean(r.expires)),
          line('Market evaluation',managed?boardTime(r.optimizer?.lastEvaluatedAt,now):null)];
        return {title:clean(r.title)||clean(r.commodity)||'Trade opportunity',
          meta:compact([squad?(r.official?'Official squad support':'Squad support'):'Personal trade',clean(r.commodity),past?'Past listed expiry — verify':null]),
          place:[location(r.originSystem,r.originStation),location(r.destinationSystem,r.destinationStation)].filter(Boolean).join(' → '),
          lines:rows,updatedAt:r.updatedAt,squad,official:r.official===true,past,priority:['critical','high','standard','low'].indexOf(r.intelligence?.priority),
          search:[r.originSystem,r.originStation,r.destinationSystem,r.destinationStation,r.commodity,r.ownerName,r.objective]};
      }).sort((a,b)=>Number(b.squad)-Number(a.squad)||Number(a.past)-Number(b.past)||Number(b.official)-Number(a.official)||
        (a.priority<0?4:a.priority)-(b.priority<0?4:b.priority)||dateOrder(a,b));
    }
    return [];
  }
  function matching(rows,{query='',includeCredit=false,key}={}){
    const terms=String(query).trim().toLowerCase().split(/\s+/).filter(Boolean);
    return rows.filter(row=>{
      if(key==='trades'&&!includeCredit&&!row.squad)return false;
      const text=[row.title,row.meta,row.place,...(row.search||[])].filter(Boolean).join(' ').toLowerCase();
      return terms.every(term=>text.includes(term));
    });
  }

  function connect(root){
    if(!root||!PLANNER())throw new Error('Logistics planner unavailable');
    const datasets=new Map(),limits=new Map(),planner=PLANNER().connect(root);
    const query=root.querySelector('[data-logistics-search]'),credit=root.querySelector('[data-logistics-credit]');
    const pick=(key,selector)=>root.querySelector('[data-dashboard-feed="'+key+'"]')?.querySelector(selector);
    const element=(tag,cls,text)=>{const el=document.createElement(tag);if(cls)el.className=cls;if(text)el.textContent=text;return el;};
    planner.setAvailable(true); // Only validated feed rows are ever attached; clearing a feed removes its estimates.
    function render(key){
      if(!datasets.has(key))return;
      const all=datasets.get(key),rows=matching(all,{query:query.value,includeCredit:credit.checked,key});
      const list=pick(key,'[data-logistics-list]'),badge=pick(key,'[data-logistics-badge]'),summary=pick(key,'[data-logistics-summary]'),more=pick(key,'[data-logistics-more]');
      const limit=limits.get(key)||4;
      list.replaceChildren();
      const squad=key==='trades'?all.filter(r=>r.squad).length:0;
      badge.textContent=key==='trades'?squad+' squad · '+(all.length-squad)+' credit':all.length+' active';
      summary.textContent=all.length===0?'No active posts returned by this board.':
        rows.length===0?'No loaded posts match the current filters.':Math.min(rows.length,limit)+' of '+rows.length+' matching posts';
      rows.slice(0,limit).forEach(row=>{
        const card=element('div','logistics-opportunity');
        card.append(element('span','logistics-meta',row.meta),element('strong','logistics-title',row.title));
        if(row.place)card.append(element('p','logistics-location',row.place));
        row.lines.filter(Boolean).forEach(item=>{
          const p=element('p','logistics-detail'),label=element('span','',item.label+': ');p.append(label,document.createTextNode(item.value));card.append(p);
        });
        const time=element('small','logistics-post-age','Post updated: '+boardTime(row.updatedAt));
        if(timestamp(row.updatedAt)!==null)time.title=new Date(timestamp(row.updatedAt)).toISOString();
        card.append(time);
        if(row.plan)planner.append(card,row.plan);
        if(globalThis.MongrelCrewPlanner&&row.crewStage&&whole(row.plan?.remaining)&&row.plan.remaining>0){
          const button=element('button','btn btn-ghost','Plan crew loads');button.type='button';button.dataset.crewUseSource=key;
          button.addEventListener('click',()=>globalThis.MongrelCrewPlanner.useSource({
            kind:key,stage:row.crewStage,target:row.plan.remaining,title:compact([row.title,row.crewCommodity]),place:row.place,
            note:compact([row.plan.source,row.plan.caution]),snapshot:'Board snapshot · post updated '+boardTime(row.updatedAt)
          }));
          card.append(button);
        }
        if(row.operationDemand&&globalThis.MongrelMultiCommodityOperation){
          const button=element('button','btn btn-ghost','Add requirement to operation');button.type='button';button.dataset.operationImport='construction';
          button.addEventListener('click',()=>globalThis.MongrelMultiCommodityOperation.prepareDemand(row.operationDemand));card.append(button);
        }
        if(row.staging&&globalThis.MongrelCarrierStaging){
          const button=element('button','btn btn-ghost','Open staging planner');button.type='button';button.dataset.carrierStaging='';
          button.addEventListener('click',()=>globalThis.MongrelCarrierStaging.useBoard(row.staging));card.append(button);
        }
        list.append(card);
      });
      more.hidden=limit>=rows.length;more.textContent='Show '+Math.min(4,Math.max(0,rows.length-limit))+' more';
    }
    function rerender(){
      KEYS.forEach(key=>{limits.set(key,4);render(key);});
    }
    query.addEventListener('input',rerender);
    credit.addEventListener('change',rerender);
    KEYS.forEach(key=>pick(key,'[data-logistics-more]').addEventListener('click',()=>{limits.set(key,(limits.get(key)||4)+4);render(key);}));
    return {
      set(key,payload){
        datasets.set(key,rowsFor(key,payload));limits.set(key,4);
        const stamp=pick(key,'[data-logistics-checked]'),now=new Date();
        stamp.textContent='Board checked '+now.toLocaleTimeString([], {hour:'numeric',minute:'2-digit'});
        stamp.title=now.toISOString();render(key);
      },
      clear(key){
        if(!KEYS.includes(key))return;
        globalThis.MongrelCrewPlanner?.invalidate(key);
        if(key==='carriers')globalThis.MongrelCarrierStaging?.invalidateBoard();
        datasets.delete(key);limits.delete(key);
        const list=pick(key,'[data-logistics-list]'),more=pick(key,'[data-logistics-more]'),stamp=pick(key,'[data-logistics-checked]');
        list.replaceChildren();more.hidden=true;stamp.textContent='Board not confirmed';stamp.removeAttribute('title');
      },
    };
  }
  globalThis.MongrelLogisticsCenter=Object.freeze({connect,rowsFor,matching,validRows,boardTime});
})();
