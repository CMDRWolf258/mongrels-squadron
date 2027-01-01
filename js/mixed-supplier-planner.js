/* Explicit, bounded combined procurement comparison. Returned markets only;
 * no route/ETA inference, purchases, reservations or custody changes. */
(() => {
  const MAX_TOTAL=128000000,MAX_HOLD=100000,MAX_ROWS=20,BATCH=4,LIMIT=100,PAGE_SIZE=20;
  const clean=(v,max=240)=>typeof v==='string'?v.trim().slice(0,max):'';
  const key=v=>clean(v,320).toLowerCase().replace(/\s+/g,' ');
  const alias=v=>{const k=clean(v,100).toLowerCase().replace(/_name;?$/,'').replace(/[^a-z0-9]/g,'');return ['limpet','limpets','drones'].includes(k)?'drones':k;};
  const whole=(v,min,max)=>Number.isSafeInteger(v)&&v>=min&&v<=max;
  const integer=(v,min,max)=>/^\d+$/.test(String(v??''))&&whole(Number(v),min,max)?Number(v):null;
  const fmt=n=>n.toLocaleString('en-US'),ly=n=>n.toLocaleString('en-US',{maximumFractionDigits:1});
  const cm=(a,b)=>a<b?-1:a>b?1:0;
  const priceOrder=(a,b)=>a.price-b.price||a.distance-b.distance||b.stamp-a.stamp||a.id.localeCompare(b.id);
  const err=error=>({error});
  function context(raw,plan,hold,dirty,radius,age){
    if(dirty)return err('Finish or cancel the commodity edit before searching.');
    if(!raw?.confirmed||!plan?.confirmed||plan.error)return err('Review and confirm the operation manifest before searching.');
    const near=clean(raw.near,140),pad=integer(raw.pad,1,3),capacity=integer(hold,1,MAX_HOLD);
    radius=integer(radius,1,500);age=integer(age,1,20160);
    if(!near||pad===null||capacity===null||radius===null||age===null)return err('Set a reference system, landing pad, available cargo capacity and search filters.');
    if(!Array.isArray(plan.rows)||!plan.rows.length||plan.rows.length>MAX_ROWS)return err('Add commodity requirements first.');
    const all=plan.rows.map(r=>alias(r.commodity));
    if(all.some(k=>!k)||new Set(all).size!==all.length)return err('Reconcile duplicate commodity names or aliases first.');
    const eligible=plan.rows.filter(r=>r.marketAllowed===true&&whole(r.missing,1,MAX_TOTAL));
    if(!eligible.length)return err('No outstanding requirements allow market purchases.');
    const rows=eligible.map(r=>({id:r.id,commodity:r.commodity,target:r.missing,priority:r.priority}));
    if(rows.reduce((n,r)=>n+r.target,0)>MAX_TOTAL)return err('The combined target exceeds the supported limit.');
    return {near,pad,hold:capacity,radius,age,rows,excluded:plan.rows.reduce((n,r)=>n+(r.marketAllowed?0:r.missing),0)};
  }
  const queryFor=(c,row)=>({commodity:row.commodity,direction:'buy',referenceSystem:c.near,radiusLy:c.radius,maxAgeMinutes:c.age,minPad:c.pad,minVolume:1,price:0,carrierMode:'exclude',priority:'standard',sort:'price',limit:LIMIT});
  function readSearch(c,row,payload,now){
    const q=payload?.query,expected=queryFor(c,row);
    if(!q||payload.ok!==true||key(q.commodity)!==key(expected.commodity)||key(q.referenceSystem)!==key(expected.referenceSystem)||
      Object.entries(expected).some(([k,v])=>!['commodity','referenceSystem'].includes(k)&&q[k]!==v))
      return {state:'Search response did not match the requested filters',candidates:[]};
    if(q.rareCommodity||q.rareSourceSearch)return {state:'Rare goods require a separate source/allocation check',candidates:[],unsupported:true};
    const checked=globalThis.MongrelCommoditySourcing?.prepare(payload,c.pad,now);
    if(!checked)return {state:'No usable market snapshot',candidates:[]};
    const limited=payload.cached||payload.partial||payload.results.length>=q.limit||
      Object.values(payload.providers||{}).some(v=>['partial','unavailable'].includes(v));
    return {state:(payload.cached?'Cache fallback':limited?'Limited/partial result':'Returned markets')+' · '+checked.candidates.length+' eligible',
      candidates:checked.candidates,limited:Boolean(limited),fetchedAt:payload.fetchedAt};
  }
  // Group only mutually consistent physical markets across commodities. A
  // conflicting market ID or conflicting IDs for one named port are excluded.
  function group(c,readings){
    const groups=new Map(),names=new Map(),conflicts=new Set();
    for(const row of c.rows)for(const r of readings.get(row.id)?.candidates||[]){
      const name=JSON.stringify([key(r.system),key(r.station)]);
      const prior=groups.get(r.id);
      if(!prior)groups.set(r.id,{id:r.id,system:r.system,station:r.station,name,pad:r.pad,distance:r.distance,minDistance:r.distance,items:new Map()});
      else if(prior.name!==name||prior.pad!==r.pad)conflicts.add(r.id);
      const station=groups.get(r.id);
      station.distance=Math.max(station.distance,r.distance);station.minDistance=Math.min(station.minDistance,r.distance);
      if(station.distance-station.minDistance>.11)conflicts.add(r.id);
      if(station.items.has(row.id))conflicts.add(r.id);
      station.items.set(row.id,{...r,commodity:row.commodity,rowId:row.id,priority:row.priority});
      if(!names.has(name))names.set(name,new Set());
      names.get(name).add(r.id);
    }
    for(const ids of names.values())if(ids.size>1)for(const id of ids)conflicts.add(id);
    return {stations:[...groups.values()].filter(s=>!conflicts.has(s.id)).sort((a,b)=>a.id.localeCompare(b.id)),conflicts:conflicts.size};
  }
  function compare(c,snapshots,now=Date.now()){
    const readings=new Map(c.rows.map(row=>{
      const entry=snapshots.get(row.id);
      return [row.id,entry?.payload?readSearch(c,row,entry.payload,now):{state:entry?.error||'Not searched',candidates:[]}];
    }));
    const {stations,conflicts}=group(c,readings);
    function proposal(mode){
      const remaining=new Map(c.rows.map(r=>[r.id,r.target])),selected=new Map();
      function take(station,item){
        const tons=Math.min(remaining.get(item.rowId),item.supply);
        if(!tons)return;
        remaining.set(item.rowId,remaining.get(item.rowId)-tons);
        if(!selected.has(station.id))selected.set(station.id,{id:station.id,station:station.station,system:station.system,distance:station.distance,pad:station.pad,items:[],tons:0,cost:0n});
        const s=selected.get(station.id),cost=BigInt(tons)*BigInt(item.price);
        s.items.push({...item,tons,cost});s.tons+=tons;s.cost+=cost;
      }
      if(mode==='price'){
        for(const row of c.rows){
          const choices=stations.filter(s=>s.items.has(row.id)).map(s=>({station:s,item:s.items.get(row.id)}));
          choices.sort((a,b)=>priceOrder(a.item,b.item));
          for(const option of choices){if(!remaining.get(row.id))break;take(option.station,option.item);}
        }
      }else{
        const unused=new Set(stations);
        while(unused.size){
          let best=null;
          for(const station of unused){
            let tons=0,count=0,cost=0n;
            for(const item of station.items.values()){
              const n=Math.min(remaining.get(item.rowId),item.supply);
              if(n){tons+=n;count++;cost+=BigInt(n)*BigInt(item.price);}
            }
            if(!tons)continue;
            const candidate={station,tons,count,cost};
            const primary=best?(mode==='diversity'?best.count-count||best.tons-tons:best.tons-tons||best.count-count):-1;
            if(!best||primary<0||(primary===0&&(cm(cost,best.cost)||station.distance-best.station.distance||station.id.localeCompare(best.station.id))<0))best=candidate;
          }
          if(!best)break;
          unused.delete(best.station);
          for(const row of c.rows){const item=best.station.items.get(row.id);if(item)take(best.station,item);}
        }
      }
      const suppliers=[...selected.values()].sort((a,b)=>a.distance-b.distance||a.id.localeCompare(b.id));
      for(const s of suppliers)s.loads=Math.ceil(s.tons/c.hold);
      const total=c.rows.reduce((n,r)=>n+r.target,0),unallocated=[...remaining.values()].reduce((a,b)=>a+b,0);
      return {suppliers,assigned:total-unallocated,unallocated,cost:suppliers.reduce((n,s)=>n+s.cost,0n),loads:suppliers.reduce((n,s)=>n+s.loads,0),
        minLoads:Math.ceil((total-unallocated)/c.hold),remaining};
    }
    const cheapest=proposal('price'),choices=[cheapest,proposal('volume'),proposal('diversity')];
    // All candidate strategies must fill the same known achievable quantities;
    // prioritize fewer distinct suppliers, then station-only loads, then cost.
    const consolidated=choices.filter(p=>c.rows.every(r=>p.remaining.get(r.id)===cheapest.remaining.get(r.id)))
      .sort((a,b)=>a.suppliers.length-b.suppliers.length||a.loads-b.loads||cm(a.cost,b.cost))[0];
    const improved=consolidated.suppliers.length<cheapest.suppliers.length||consolidated.loads<cheapest.loads;
    return {cheapest,consolidated,improved,readings,conflicts,stations};
  }
  function connect(root,getInput){
    if(!root||!globalThis.MongrelCommoditySourcing)return null;
    const $=s=>root.querySelector(s),el=(tag,cls,t)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(t!==undefined)e.textContent=t;return e;};
    const radius=$('[data-mixed-radius]'),age=$('[data-mixed-age]'),search=$('[data-mixed-search]'),stop=$('[data-mixed-stop]'),retry=$('[data-mixed-retry]'),
      status=$('[data-mixed-status]'),coverage=$('[data-mixed-coverage]'),comparison=$('[data-mixed-comparison]'),choice=$('[data-mixed-choice]'),summary=$('[data-mixed-summary]'),list=$('[data-mixed-suppliers]'),
      pages=$('[data-mixed-pages]'),prev=$('[data-mixed-prev]'),nextPage=$('[data-mixed-next]'),pageStatus=$('[data-mixed-page-status]');
    if(![radius,age,search,stop,retry,status,coverage,comparison,choice,summary,list,pages,prev,nextPage,pageStatus].every(Boolean))return null;
    root.hidden=false;
    let current=null,signature='',snapshots=new Map(),generation=0,running=false,controller=null,notice='',page=0,reportCache=null;
    const itinerary=globalThis.MongrelMixedPickupItinerary?.connect($('[data-mixed-itinerary]'),()=>{reportCache=null;sync();});
    function cancel(){generation++;controller?.abort();controller=null;running=false;}
    function sync(){
      const input=getInput(),c=context(input.raw,input.plan,input.hold,input.dirty,radius.value,age.value);
      const next=c.error?'':JSON.stringify(c);
      if(next!==signature){cancel();snapshots=new Map();reportCache=null;page=0;notice=signature?'Operation or filters changed. Search again.':'';signature=next;choice.value='consolidated';}
      current=c;
      render();
    }
    function pending(){return current?.rows?.filter(r=>!snapshots.has(r.id))||[];}
    function failed(){return current?.rows?.filter(r=>snapshots.get(r.id)?.error)||[];}
    function render(){
      coverage.replaceChildren();comparison.replaceChildren();list.replaceChildren();summary.textContent='';
      choice.parentElement.hidden=true;pages.hidden=true;stop.hidden=!running;retry.hidden=running||!failed().length;
      search.disabled=running||!current||!!current.error;
      if(!current||current.error){search.textContent='Find combined suppliers';status.textContent=current?.error||'Confirm the operation first.';itinerary?.set(null);return;}
      const remaining=pending().length;
      search.textContent=!snapshots.size?'Find combined suppliers':remaining?'Search next '+Math.min(BATCH,remaining):'Refresh supplier search';
      const total=current.rows.reduce((n,r)=>n+r.target,0);
      status.textContent=(notice?notice+' ':'')+(running?'Searching… ':'')+
        snapshots.size+'/'+current.rows.length+' commodity searches attempted · '+fmt(total)+' t eligible for market sourcing.'+
        (current.excluded?' '+fmt(current.excluded)+' t not eligible for market purchases.':'')+
        (remaining>0?' Up to '+BATCH+' explicit searches per batch.':'');
      if(!snapshots.size){itinerary?.set(null);return;}
      const report=reportCache||(reportCache=compare(current,snapshots)),p=choice.value==='price'?report.cheapest:report.consolidated;
      for(const row of current.rows){
        const read=report.readings.get(row.id),card=el('div','operation-card');
        card.append(el('strong','',row.commodity+' · '+fmt(row.target-p.remaining.get(row.id))+' / '+fmt(row.target)+' t proposed'),
          el('small','wmm-muted',read.state+(read.fetchedAt?' · fetched '+new Date(read.fetchedAt).toLocaleString():'')));
        coverage.append(card);
      }
      if(report.conflicts)status.textContent+=' '+report.conflicts+' conflicting station identities excluded.';
      itinerary?.set({proposal:p,hold:current.hold,near:current.near,stations:report.stations,running,scope:signature+'|'+choice.value});
      if(!p.assigned){comparison.append(el('p','wmm-muted','No qualifying quantities allocated from the results received so far.'));return;}
      const card=(name,plan,extra)=>{
        const e=el('article','operation-card');
        e.append(el('strong','',name),el('span','',fmt(plan.cost)+' Cr · '+plan.suppliers.length+' suppliers · '+fmt(plan.loads)+' station-only loads'),el('small','wmm-muted',extra));return e;
      };
      comparison.append(card('Lowest reported purchase cost',report.cheapest,'Baseline for the same available quantities.'),
        card('Consolidated suppliers',report.consolidated,report.improved?'Extra purchase cost: '+fmt(report.consolidated.cost-report.cheapest.cost)+' Cr.':'No improvement found over the cheapest allocation.'));
      choice.parentElement.hidden=false;
      summary.textContent=fmt(p.assigned)+' / '+fmt(total)+' t proposed · '+fmt(p.unallocated)+' t not allocated in returned results · '+fmt(p.minLoads)+' minimum shared-hold loads. Station-only loads assume one supplier per load; no route or jump count is inferred.';
      const last=Math.max(0,Math.ceil(p.suppliers.length/PAGE_SIZE)-1);page=Math.min(page,last);
      const start=page*PAGE_SIZE;
      pages.hidden=last===0;prev.disabled=page===0;nextPage.disabled=page===last;
      pageStatus.textContent=(start+1)+'–'+Math.min(start+PAGE_SIZE,p.suppliers.length)+' of '+p.suppliers.length+' suppliers';
      for(const supplier of p.suppliers.slice(start,start+PAGE_SIZE)){
        const e=el('article','operation-card');
        e.append(el('strong','',supplier.station+' · '+supplier.system),el('span','',fmt(supplier.tons)+' t · '+fmt(supplier.loads)+' station-only load(s) · '+fmt(supplier.cost)+' Cr · '+ly(supplier.distance)+' ly from '+current.near));
        for(const item of supplier.items)e.append(el('small','wmm-muted',item.commodity+': '+fmt(item.tons)+' t × '+fmt(item.price)+' Cr/t · '+fmt(item.supply)+' t reported stock · '+item.source+' · observed '+new Date(item.stamp).toLocaleString()));
        list.append(e);
      }
    }
    async function run(retrying=false){
      sync();if(running||!current||current.error)return;
      let rows=retrying?failed():pending();
      if(!rows.length&&!retrying){snapshots=new Map();reportCache=null;page=0;rows=pending();}
      if(!rows.length)return;
      rows=rows.slice(0,BATCH);
      const token=++generation,c=current;running=true;notice='';render();
      for(const row of rows){
        if(token!==generation)break;
        const request=new AbortController();controller=request;
        const timeout=setTimeout(()=>request.abort(),45000);
        let result,halt=false;
        try{
          const response=await fetch('/api/trade-market/search?'+new URLSearchParams(queryFor(c,row)),{credentials:'same-origin',cache:'no-store',signal:request.signal});
          if(!response.ok){halt=[401,403,429].includes(response.status);result={error:halt?'Access or request limit; search paused':'Market source unavailable'};}
          else {
            const payload=await response.json();
            const checked=readSearch(c,row,payload,Date.now());
            if(!checked.fetchedAt&&!checked.unsupported)result={error:checked.state};
            else result={payload};
          }
        }catch{result={error:request.signal.aborted?'Search timed out':'Market source unavailable'};}
        finally{clearTimeout(timeout);}
        if(token!==generation)break;
        snapshots.set(row.id,result);reportCache=null;page=0;controller=null;render();
        if(halt){notice='Search paused. Remaining commodities have not been searched.';break;}
      }
      if(token===generation){running=false;controller=null;render();}
    }
    radius.addEventListener('change',sync);age.addEventListener('change',sync);choice.addEventListener('change',()=>{page=0;render();});
    prev.addEventListener('click',()=>{page=Math.max(0,page-1);render();});nextPage.addEventListener('click',()=>{page++;render();});
    search.addEventListener('click',()=>run());retry.addEventListener('click',()=>run(true));
    stop.addEventListener('click',()=>{cancel();notice='Search stopped. Completed results retained.';render();});
    const timer=setInterval(()=>{if(!root.isConnected){cancel();clearInterval(timer);}else if(snapshots.size){reportCache=null;sync();}},60000);
    sync();return {sync};
  }
  globalThis.MongrelMixedSuppliers=Object.freeze({context,queryFor,readSearch,compare,connect});
})();
