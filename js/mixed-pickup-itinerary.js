/* Local capacity-aware procurement circuits. Selected supplier quantities stay
 * unchanged. Distances are straight-line system geometry, never plotted jumps. */
(() => {
  const MAX_MARKETS=100,MAX_TOTAL=128000000,MAX_HOLD=100000,EPS=.001,PAGE=10;
  const PRIORITY={high:0,normal:1,low:2};
  const clean=(v,max=240)=>typeof v==='string'?v.trim().slice(0,max):'';
  const key=v=>clean(v,320).toLowerCase().replace(/\s+/g,' ');
  const whole=(v,min,max)=>Number.isSafeInteger(v)&&v>=min&&v<=max;
  const coord=v=>typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=1000000;
  const valid=g=>g&&[g.x,g.y,g.z].every(coord)&&['spansh','scout','eddata'].includes(g.source);
  const dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z);
  const fmt=v=>v.toLocaleString('en-US'),ly=v=>v===null?'Unavailable':v.toLocaleString('en-US',{maximumFractionDigits:2})+' ly';
  const err=error=>({error});
  // System coordinates are shared by separate stations in the same system.
  // Use only eligible, physically reconciled market observations, and never
  // prefer one contradictory coordinate triple over another.
  function positions(stations){
    const map=new Map();
    for(const s of stations||[]){
      const name=clean(s.system),id=key(name);
      if(!id)continue;
      for(const item of s.items instanceof Map?s.items.values():s.items||[]){
        const g=item.geometry;
        if(!g)continue;
        if(!map.has(id))map.set(id,{point:null,conflict:false});
        const entry=map.get(id);
        if(!valid(g)){entry.conflict=true;continue;}
        const point={id,name,x:g.x,y:g.y,z:g.z,source:g.source,address:clean(g.address,80)};
        if(entry.point){
          if(dist(entry.point,point)>EPS||(entry.point.address&&point.address&&entry.point.address!==point.address))entry.conflict=true;
          else if(!entry.point.address&&point.address)entry.point.address=point.address;
        }else entry.point=point;
      }
    }
    return map;
  }
  function geometry(suppliers,index,hub){
    const known=new Map(),missing=[],conflict=[];
    for(const s of suppliers){
      const id=key(s.system),entry=index.get(id);
      if(entry?.conflict){if(!conflict.includes(s.system))conflict.push(s.system);}
      else if(!entry?.point){if(!missing.includes(s.system))missing.push(s.system);}
      else known.set(id,entry.point);
    }
    const hubId=key(hub.name),entry=index.get(hubId);
    if(entry?.conflict&&!conflict.includes(hub.name))conflict.push(hub.name);
    else if(entry?.point)known.set(hubId,entry.point);
    const summarize=names=>names.slice(0,3).join(', ')+(names.length>3?' and '+(names.length-3)+' more':'');
    if(conflict.length)return {reason:'Conflicting system coordinates: '+summarize(conflict)+'.'};
    const points=[...known.values()];
    for(let i=0;i<points.length;i++)for(let j=i+1;j<points.length;j++){
      if(dist(points[i],points[j])<EPS||(points[i].address&&points[i].address===points[j].address))
        return {reason:'Ambiguous system identity: '+points[i].name+' / '+points[j].name+'.'};
    }
    if(missing.length)return {reason:'Missing reliable system coordinates: '+summarize(missing)+'.'};
    const resolved=globalThis.MongrelLogisticsRoutes?.endpoint(hub,points,'Return system');
    if(!resolved?.point||resolved.error)return {reason:resolved?.error||'Return system coordinates are unknown.'};
    return {hub:resolved.point,points:known};
  }
  function distance(hub,stops){
    if(!hub)return null;
    let previous=hub,total=0;
    for(const s of stops){total+=dist(previous,s.point);previous=s.point;}
    return total+dist(previous,hub);
  }
  function optimize(hub,stops){
    if(!hub||stops.length<3)return [...stops];
    const remaining=[...stops],nearest=[];let current=hub;
    while(remaining.length){
      remaining.sort((a,b)=>dist(current,a.point)-dist(current,b.point)||a.id.localeCompare(b.id));
      const s=remaining.shift();nearest.push(s);current=s.point;
    }
    const route=distance(hub,nearest)<distance(hub,stops)?nearest:[...stops];
    // Best-improvement 2-opt with a fixed depot at both ends, bounded passes.
    for(let pass=0;pass<12;pass++){
      let best=-1e-8,from=-1,to=-1;
      for(let i=0;i<route.length-1;i++)for(let j=i+1;j<route.length;j++){
        const a=i?route[i-1].point:hub,b=route[i].point,c=route[j].point,d=j+1<route.length?route[j+1].point:hub;
        const delta=dist(a,c)+dist(b,d)-dist(a,b)-dist(c,d);
        if(delta<best){best=delta;from=i;to=j;}
      }
      if(from<0)break;
      route.splice(from,to-from+1,...route.slice(from,to+1).reverse());
    }
    return route;
  }
  function plan(proposal,hold,hub,priority,index){
    if(!whole(hold,1,MAX_HOLD)||!['loads','distance'].includes(priority))return err('Choose a valid available cargo hold and route priority.');
    const hubName=clean(hub?.name,160);
    if(!hubName)return err('Enter the system where each load will be unloaded.');
    if(!Array.isArray(proposal?.suppliers)||!proposal.suppliers.length||proposal.suppliers.length>MAX_MARKETS)return err('Pickup itineraries support 1–100 selected suppliers. Narrow the market search or split the operation.');
    let total=0,cost=0n;
    const ids=new Set(),names=new Set();
    for(const s of proposal.suppliers){
      const identity=JSON.stringify([key(s?.system),key(s?.station)]);
      if(!clean(s?.id,80)||ids.has(s.id)||names.has(identity)||!key(s.system)||!key(s.station)||!whole(s.tons,1,MAX_TOTAL)||
        !Array.isArray(s.items)||!s.items.length||s.items.length>20||new Set(s.items.map(i=>i.rowId)).size!==s.items.length)return err('Invalid or duplicate supplier allocation.');
      ids.add(s.id);names.add(identity);
      let sum=0;
      for(const i of s.items){
        if(!clean(i.rowId,100)||!clean(i.commodity,100)||!['high','normal','low'].includes(i.priority)||!whole(i.tons,1,MAX_TOTAL)||!whole(i.supply,i.tons,Number.MAX_SAFE_INTEGER)||!whole(i.price,1,2000000000))
          return err('Invalid commodity allocation in a supplier.');
        sum+=i.tons;cost+=BigInt(i.tons)*BigInt(i.price);
      }
      if(sum!==s.tons)return err('Supplier quantities do not match their allocation.');
      total+=sum;
    }
    if(total>MAX_TOTAL||total!==proposal.assigned||cost!==proposal.cost)return err('Supplier totals do not match the selected purchase proposal.');
    const geom=geometry(proposal.suppliers,index||positions(proposal.suppliers),{...hub,name:hubName});
    const geoHub=geom.hub||null;
    const full=[],residual=[];
    const stop=(supplier,items)=>({id:supplier.id,station:supplier.station,system:supplier.system,point:geom.points?.get(key(supplier.system))||null,items,tons:items.reduce((n,i)=>n+i.tons,0)});
    const batch=(stops,repeat=1)=>{const ordered=optimize(geoHub,stops);return {stops:ordered,repeat,tons:ordered.reduce((n,s)=>n+s.tons,0),distance:distance(geoHub,ordered),priority:Math.min(...ordered.flatMap(s=>s.items.map(i=>PRIORITY[i.priority])))};};
    for(const s of proposal.suppliers){
      const itemsById=new Map(s.items.map(i=>[i.rowId,i]));
      const packed=globalThis.MongrelMultiCommodityOperation?.pack(s.items.map(i=>({id:i.rowId,commodity:i.commodity,tons:i.tons,priority:i.priority})),hold);
      if(!packed||packed.error)return err('Unable to pack supplier quantities.');
      for(const b of packed.batches){
        const items=b.items.map(i=>({id:i.id,commodity:i.commodity,tons:i.tons,priority:itemsById.get(i.id).priority,price:itemsById.get(i.id).price}));
        const pickup=stop(s,items);
        if(b.tons===hold)full.push(batch([pickup],b.repeat));
        else residual.push(pickup);
      }
    }
    // Only the final partial load of each supplier is a residual. It may be
    // split between circuits, but no individual ton or repeated full load is looped.
    function combine(mode){
      const left=residual.map(s=>({...s,items:s.items.map(i=>({...i}))})),batches=[];
      while(left.length){
        let capacity=hold,previous=geoHub;const pickups=[];
        while(capacity&&left.length){
          left.sort((a,b)=>(mode==='largest'?b.tons-a.tons:0)||
            (geoHub?dist(previous,a.point)-dist(previous,b.point):0)||b.tons-a.tons||a.id.localeCompare(b.id));
          const s=left[0],quantity=Math.min(capacity,s.tons),items=[];let need=quantity;
          while(need){
            const item=s.items[0],take=Math.min(item.tons,need);
            items.push({...item,tons:take});item.tons-=take;need-=take;
            if(!item.tons)s.items.shift();
          }
          pickups.push(stop(s,items));capacity-=quantity;s.tons-=quantity;previous=s.point;
          if(!s.tons)left.shift();
        }
        batches.push(batch(pickups));
      }
      return batches;
    }
    const summarize=(method,groups)=>{
      const batches=[...full,...groups].map(b=>({...b})).sort((a,b)=>a.priority-b.priority||b.tons-a.tons||(a.distance??0)-(b.distance??0)||a.stops[0].id.localeCompare(b.stops[0].id));
      let loads=0,visits=0,tons=0,haulLy=geoHub?0:null;
      for(const b of batches){b.first=loads+1;loads+=b.repeat;b.last=loads;visits+=b.stops.length*b.repeat;tons+=b.tons*b.repeat;if(geoHub)haulLy+=b.distance*b.repeat;}
      return{method,batches,loads,visits,tons,distance:haulLy};
    };
    const shuttle=summarize('Separate supplier shuttles',residual.map(s=>batch([s])));
    const separate=shuttle,alternatives=[summarize('Combined residual pickups',combine('largest'))];
    if(geoHub)alternatives.push(summarize('Combined residual pickups',combine('nearest')));
    const rank=(a,b)=>(geoHub&&priority==='distance'?(a.distance-b.distance||a.loads-b.loads):(a.loads-b.loads||(geoHub?a.distance-b.distance:0)))||a.visits-b.visits;
    const combined=alternatives.sort(rank)[0],chosen=[separate,combined].sort(rank)[0];
    return {hubName,geometry:!!geoHub,geometryReason:geom.reason||'',hubSource:geoHub?.source||'',total,cost,hold,priority,unallocated:proposal.unallocated||0,
      separate,combined,chosen};
  }
  // Export just one load's exact allocation, even for a compressed repeated group.
  // The versioned Scout envelope is advisory and does not carry prices or custody.
  function pickupBrief(r,b,now=new Date()){
    const {briefLabel,briefKey}=globalThis.MongrelMultiCommodityOperation||{};
    if(!briefLabel||!briefKey||!r?.chosen?.batches.includes(b)||!whole(r.hold,1,MAX_HOLD)||
      !whole(b.tons,1,r.hold)||!whole(b.first,1,r.chosen.loads)||!whole(b.last,b.first,r.chosen.loads)||
      !whole(r.chosen.loads,1,MAX_TOTAL)||!Array.isArray(b.stops)||!b.stops.length||b.stops.length>MAX_MARKETS||
      !(now instanceof Date)||!Number.isFinite(now.getTime())||!briefLabel(r.hubName,160))return null;
    const totals=new Map(),stops=[],seen=new Set();
    for(const s of b.stops){
      const identity=JSON.stringify([key(s.system),key(s.station)]);
      if(!briefLabel(s.station,160)||!briefLabel(s.system,160)||seen.has(identity)||!s.items?.length||s.items.length>20)return null;
      seen.add(identity);const local=new Set(),rows=[];
      for(const i of s.items){
        const k=briefKey(i.commodity),old=totals.get(k);
        if(!k||local.has(k)||!whole(i.tons,1,b.tons)||(old&&old.commodity!==i.commodity))return null;
        local.add(k);rows.push({commodity:i.commodity,tons:i.tons});
        totals.set(k,{commodity:i.commodity,tons:(old?.tons||0)+i.tons});
      }
      if(rows.reduce((n,i)=>n+i.tons,0)!==s.tons)return null;
      stops.push({station:s.station,system:s.system,rows});
    }
    const rows=[...totals.values()],origin=stops[0].station+' / '+stops[0].system;
    if(rows.length>20||rows.reduce((n,i)=>n+i.tons,0)!==b.tons||!briefLabel(origin,320))return null;
    const title=b.first===b.last?'Pickup load '+b.first+' of '+r.chosen.loads:'Pickup loads '+b.first+'–'+b.last+' of '+r.chosen.loads+' (one per trip)';
    const envelope={kind:'mongrel-logistics-flight-brief',version:2,copiedAt:now.toISOString(),source:'selected-pickup-plan',
      mode:'direct',stage:'acquisition',title,origin,destination:r.hubName,carrier:'',plannedHold:r.hold,
      stageTotal:b.tons,loads:1,rows,firstLoad:rows,pickup:{first:b.first,last:b.last,operationLoads:r.chosen.loads,ordered:r.geometry,stops}};
    return new TextEncoder().encode(JSON.stringify(envelope)).length<=16384?envelope:null;
  }
  function connect(root,refresh){
    if(!root)return null;
    const $=s=>root.querySelector(s),el=(tag,cls,t)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(t!==undefined)e.textContent=t;return e;};
    const name=$('[data-itinerary-name]'),x=$('[data-itinerary-x]'),y=$('[data-itinerary-y]'),z=$('[data-itinerary-z]'),objective=$('[data-itinerary-priority]'),
      build=$('[data-itinerary-build]'),useReference=$('[data-itinerary-reference]'),status=$('[data-itinerary-status]'),comparison=$('[data-itinerary-comparison]'),
      groups=$('[data-itinerary-groups]'),pages=$('[data-itinerary-pages]'),prev=$('[data-itinerary-prev]'),next=$('[data-itinerary-next]'),pageStatus=$('[data-itinerary-page-status]'),
      copy=$('[data-itinerary-copy]'),copyStatus=$('[data-itinerary-copy-status]'),options=$('[data-itinerary-known-systems]');
    if(![name,x,y,z,objective,build,useReference,status,comparison,groups,pages,prev,next,pageStatus,copy,copyStatus,options].every(Boolean))return null;
    let current=null,result=null,signature='',page=0,index=null,source=null;
    const hub=()=>({name:name.value,x:x.value,y:y.value,z:z.value});
    function clear(message=''){
      result=null;page=0;comparison.replaceChildren();groups.replaceChildren();pages.hidden=copy.hidden=true;copyStatus.textContent='';status.textContent=message;
    }
    function set(value){
      if(!value?.proposal?.assigned){current=null;signature='';clear();root.hidden=true;return;}
      root.hidden=false;current=value;
      if(source!==value.stations){source=value.stations;index=positions(source);}
      build.disabled=value.running||value.proposal.suppliers.length>MAX_MARKETS;
      useReference.disabled=value.running;
      const known=new Set(value.proposal.suppliers.map(s=>s.system));
      if(index.get(key(value.near))?.point&&!index.get(key(value.near))?.conflict)known.add(value.near);
      options.replaceChildren(...[...known].slice(0,MAX_MARKETS+1).map(n=>{const o=el('option','');o.value=n;return o;}));
      const relevant=[...new Set([...value.proposal.suppliers.slice(0,MAX_MARKETS+1).map(s=>key(s.system)),key(name.value)])];
      const fingerprint=JSON.stringify([value.scope,value.running,value.hold,value.proposal.unallocated,value.proposal.suppliers.length>MAX_MARKETS?'too many':value.proposal.suppliers.map(s=>[s.id,s.system,s.station,s.items.map(i=>[i.rowId,i.tons,i.price,i.stamp,i.priority])]),relevant.map(k=>[k,index.get(k)])]);
      if(fingerprint!==signature){signature=fingerprint;clear(value.running?'Finish the current search batch.':value.proposal.suppliers.length>MAX_MARKETS?'Pickup itineraries support up to 100 suppliers. Narrow the market search or split the operation.':'Choose a return system and build the itinerary.');}
    }
    function render(){
      comparison.replaceChildren();groups.replaceChildren();pages.hidden=copy.hidden=true;
      if(!result)return;
      const a=result.chosen,metric=(label,p)=>{const e=el('article','operation-card');e.append(el('strong','',label),el('span','',fmt(p.loads)+' loads · '+fmt(p.visits)+' station pickups'),el('small','wmm-muted',p.distance===null?'Geometric distance unavailable':ly(p.distance)+' total geometric distance'));return e;};
      comparison.append(metric('Separate supplier shuttles',result.separate),metric('Combined residual pickups',result.combined));
      status.textContent=a.method+' · '+fmt(result.total)+' t · '+fmt(a.loads)+' loads · '+fmt(result.cost)+' Cr at the selected purchase prices. '+(result.unallocated?fmt(result.unallocated)+' t remains unallocated and is not included. ':'')+
        (result.geometry?'System geometry: '+ly(a.distance)+' total. Return coordinates: '+(result.hubSource==='manual'?'user-entered':result.hubSource)+'. ':result.geometryReason+' Quantity-only grouping; visit order is not optimized. ')+
        (!result.geometry&&result.priority==='distance'?'Using fewest-load priority instead. ':'')+'No jump route, station approach time or initial commute is included.';
      const last=Math.max(0,Math.ceil(a.batches.length/PAGE)-1);page=Math.min(page,last);const start=page*PAGE;
      for(const b of a.batches.slice(start,start+PAGE)){
        const card=el('article','operation-card');
        card.append(el('strong','',(b.repeat>1?'Loads '+fmt(b.first)+'–'+fmt(b.last)+' (identical)':'Load '+fmt(b.first))+' · '+fmt(b.tons)+' t/load'),
          el('small','wmm-muted',b.distance===null?'Pickup grouping only':ly(b.distance)+' geometric circuit per load'),
          el('span','','Start: '+result.hubName));
        for(const s of b.stops)card.append(el('strong','',s.station+' · '+s.system+' · '+fmt(s.tons)+' t'),el('small','wmm-muted',s.items.map(i=>i.commodity+' '+fmt(i.tons)+' t').join(' · ')));
        const handoff=el('button','btn btn-secondary','Copy load to Scout');
        handoff.type='button';handoff.dataset.itineraryScout='';
        handoff.addEventListener('click',async()=>{
          const saved=result;refresh();if(!saved||saved!==result||!saved.chosen.batches.includes(b)){copyStatus.textContent='Market data changed. Build the itinerary again before copying.';return;}
          const envelope=pickupBrief(saved,b);
          if(!envelope){copyStatus.textContent='This load exceeds Scout brief limits or contains unsupported labels. Use the displayed itinerary instead.';return;}
          try{await navigator.clipboard.writeText(JSON.stringify(envelope));if(result===saved)copyStatus.textContent='Load copied. In updated Scout, open Logistics, preview the clipboard and use the brief.';}
          catch{if(result===saved)copyStatus.textContent='Clipboard unavailable. Copy the displayed itinerary manually.';}
        });
        card.append(el('span','','Return / unload: '+result.hubName),handoff);groups.append(card);
      }
      pages.hidden=last===0;prev.disabled=page===0;next.disabled=page===last;pageStatus.textContent=(start+1)+'–'+Math.min(start+PAGE,a.batches.length)+' of '+a.batches.length+' load groups';
      copy.hidden=false;
    }
    for(const f of [name,x,y,z,objective])f.addEventListener(f===objective?'change':'input',()=>clear('Settings changed. Build the itinerary again.'));
    useReference.addEventListener('click',()=>{if(!current)return;name.value=current.near;x.value=y.value=z.value='';clear('Reference system selected as the return hub. Build the itinerary.');});
    build.addEventListener('click',()=>{
      refresh();if(!current||build.disabled)return;
      const calculated=plan(current.proposal,current.hold,hub(),objective.value,index);
      if(calculated.error){clear(calculated.error);return;}result=calculated;page=0;render();
    });
    prev.addEventListener('click',()=>{page=Math.max(0,page-1);render();});next.addEventListener('click',()=>{page++;render();});
    copy.addEventListener('click',async()=>{
      const saved=result;refresh();if(!saved||saved!==result){copyStatus.textContent='Market data changed. Build the itinerary again before copying.';return;}
      const r=result,lines=['Mongrel pickup itinerary — '+r.hubName,r.chosen.method+' · '+fmt(r.total)+' t · '+fmt(r.chosen.loads)+' loads · '+fmt(r.cost)+' Cr estimated',r.geometry?'Geometric distance: '+ly(r.chosen.distance):'Quantity-only grouping; distances and optimized order unavailable.',fmt(r.unallocated)+' t unallocated (not included).'];
      for(const b of r.chosen.batches){lines.push('Load'+(b.repeat>1?'s '+b.first+'–'+b.last+' (identical)':' '+b.first)+' · '+fmt(b.tons)+' t each · Start: '+r.hubName);for(const s of b.stops)lines.push('  '+s.station+' / '+s.system+': '+s.items.map(i=>i.commodity+' '+fmt(i.tons)+' t').join(', '));lines.push('  Return / unload: '+r.hubName);}
      lines.push('Advisory only; recheck stock, cargo, pad and access. No purchases, route activation, or custody changes.');
      try{await navigator.clipboard.writeText(lines.join('\n'));if(result===saved)copyStatus.textContent='Pickup itinerary copied.';}catch{if(result===saved)copyStatus.textContent='Clipboard unavailable. Copy the displayed itinerary manually.';}
    });
    return {set};
  }
  globalThis.MongrelMixedPickupItinerary=Object.freeze({positions,plan,optimize,pickupBrief,connect});
})();
