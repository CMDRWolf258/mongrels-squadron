/* Geometry-only logistics comparison. No jump route, ETA, fuel, network or storage. */
(() => {
  const MAX_MARKETS=20,MAX_TOTAL=128000000,MAX_HOLD=100000,EPS=.001;
  const clean=(x,max=160)=>typeof x==='string'?x.trim().slice(0,max):'';
  const key=x=>clean(x).toLowerCase().replace(/\s+/g,' ');
  const whole=(x,min,max)=>typeof x==='number'&&Number.isSafeInteger(x)&&x>=min&&x<=max;
  const coordinate=x=>typeof x==='number'&&Number.isFinite(x)&&Math.abs(x)<=1000000;
  const validPoint=p=>p&&coordinate(p.x)&&coordinate(p.y)&&coordinate(p.z);
  const dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z);
  const fmt=x=>x.toLocaleString('en-US');
  const ly=x=>x.toLocaleString('en-US',{maximumFractionDigits:2});
  function observationGeometry(row){
    if(!['spansh','scout','eddata'].includes(row?.systemCoordsSource))return null;
    const p={x:row.systemX,y:row.systemY,z:row.systemZ};
    return validPoint(p)?{...p,source:row.systemCoordsSource,address:clean(row.systemAddress,80)}:null;
  }
  function systemGeometry(purchases){
    if(!Array.isArray(purchases)||!purchases.length||purchases.length>MAX_MARKETS)return {error:'Route comparison supports 1–20 selected purchase markets.'};
    const map=new Map(),ids=new Set(),rows=[];let total=0;
    for(const row of purchases){
      if(!clean(row?.id,80)||ids.has(row.id)||!clean(row.system)||!clean(row.station)||!whole(row.tons,1,MAX_TOTAL))return {error:'Invalid or duplicate purchase market.'};
      ids.add(row.id);total+=row.tons;
      if(total>MAX_TOTAL)return {error:'Purchase target exceeds the supported range.'};
      if(!validPoint(row.geometry)||!['spansh','scout','eddata'].includes(row.geometry.source))return {error:'Missing reliable system coordinates for '+clean(row.station)+' · '+clean(row.system)+'. Refresh the market search or use a manual staging plan.'};
      const k=key(row.system),p={id:k,name:clean(row.system),x:row.geometry.x,y:row.geometry.y,z:row.geometry.z,address:clean(row.geometry.address,80),source:row.geometry.source};
      const existing=map.get(k);
      if(existing&&(dist(existing,p)>EPS||(existing.address&&p.address&&existing.address!==p.address)))return {error:'Conflicting coordinates or system identity for '+p.name+'.'};
      if(!existing)map.set(k,p);
      else if(!existing.address&&p.address)existing.address=p.address;
      rows.push({id:row.id,station:clean(row.station),system:clean(row.system),systemKey:k,tons:row.tons});
    }
    const systems=[...map.values()];
    for(let i=0;i<systems.length;i++)for(let j=i+1;j<systems.length;j++){
      if(dist(systems[i],systems[j])<EPS||(systems[i].address&&systems[i].address===systems[j].address))return {error:'Ambiguous identities/coordinates between '+systems[i].name+' and '+systems[j].name+'.'};
    }
    return {systems,rows:rows.map(r=>({...r,point:map.get(r.systemKey)})),total};
  }
  // A name matching a source can use its observed coordinates; other endpoints
  // require all three explicit coordinates, not a distance from a reference.
  function endpoint(raw,systems,label){
    const name=clean(raw?.name),values=[raw?.x,raw?.y,raw?.z],hasCoords=values.some(x=>String(x??'').trim()!=='');
    if(!name&&!hasCoords)return {point:null};
    if(!name)return {error:label+': enter the system name.'};
    const match=systems.find(p=>p.id===key(name));
    if(!hasCoords)return match?{point:match}:{error:label+': '+name+' is not a selected market system; enter all three known coordinates.'};
    const parts=values.map(v=>{const raw=String(v??'').trim();if(!/^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/i.test(raw))return null;const n=Number(raw);return coordinate(n)?n:null;});
    if(parts.some(x=>x===null))return {error:label+': enter complete numeric X, Y and Z coordinates.'};
    const p={id:key(name),name,x:parts[0],y:parts[1],z:parts[2],address:'',source:'manual'};
    if(match&&dist(match,p)>EPS)return {error:label+': entered coordinates conflict with the selected source system.'};
    if(systems.some(x=>x.id!==p.id&&dist(x,p)<EPS))return {error:label+': coordinates conflict with another named system.'};
    return {point:match||p};
  }
  const stop=(r,tons)=>({id:r.id,station:r.station,system:r.system,tons,point:r.point});
  function batchDistance(hub,stops){
    let previous=hub,total=0;for(const row of stops){total+=dist(previous,row.point);previous=row.point;}return total+dist(previous,hub);
  }
  // Full holds are compact repeated shuttles. Residual cargo is combined into
  // nearest-next circuits; every pickup is at most remaining free cargo space.
  function circuits(rows,hub,hold,combine){
    const batches=[];let loads=0,visits=0,distance=0,tons=0;
    function add(stops,repeat=1){
      const quantity=stops.reduce((n,r)=>n+r.tons,0),leg=batchDistance(hub,stops);
      batches.push({stops,repeat,tons:quantity,distance:leg});loads+=repeat;visits+=repeat*stops.length;distance+=repeat*leg;tons+=quantity*repeat;
    }
    const left=[];
    for(const row of rows){
      const full=Math.floor(row.tons/hold),rem=row.tons%hold;
      if(full)add([stop(row,hold)],full);
      if(rem){if(combine)left.push({...row,left:rem});else add([stop(row,rem)]);}
    }
    while(left.length){
      let available=hold,previous=hub;const stops=[];
      while(available&&left.length){
        left.sort((a,b)=>dist(previous,a.point)-dist(previous,b.point)||a.id.localeCompare(b.id));
        const r=left[0],take=Math.min(available,r.left);stops.push(stop(r,take));previous=r.point;available-=take;r.left-=take;
        if(!r.left)left.shift();
      }
      add(stops);
    }
    return {batches,loads,visits,distance,tons,method:combine?'Combined residual pickups':'Separate-market shuttles'};
  }
  function compare(purchases,hold,priority='haul',rawDestination={},rawExtraHub={}){
    if(!whole(hold,1,MAX_HOLD))return {error:'Enter available ship cargo hold in the sourcing planner.'};
    if(!['haul','loads','carrier'].includes(priority))return {error:'Choose a route comparison priority.'};
    const prepared=systemGeometry(purchases);if(prepared.error)return prepared;
    const {systems,rows,total}=prepared;
    const destination=endpoint(rawDestination,systems,'Destination');if(destination.error)return destination;
    const extra=endpoint(rawExtraHub,[...systems,...(destination.point&&!systems.some(s=>s.id===destination.point.id)?[destination.point]:[])],'Additional staging system');if(extra.error)return extra;
    if(priority==='carrier'&&!destination.point)return {error:'Carrier-distance priority requires a destination with known coordinates.'};
    const hubs=new Map(systems.map(s=>[s.id,s]));
    if(destination.point)hubs.set(destination.point.id,destination.point);
    if(extra.point)hubs.set(extra.point.id,extra.point);
    const choices=[];
    for(const hub of hubs.values()){
      const shuttle=circuits(rows,hub,hold,false),combined=circuits(rows,hub,hold,true);
      const chosen=priority==='loads'?
        (combined.loads<shuttle.loads||(combined.loads===shuttle.loads&&combined.distance<=shuttle.distance)?combined:shuttle):
        (combined.distance<shuttle.distance||(combined.distance===shuttle.distance&&combined.loads<=shuttle.loads)?combined:shuttle);
      choices.push({hub,shuttle,combined,chosen,carrierLy:destination.point?dist(hub,destination.point):null});
    }
    choices.sort((a,b)=>
      (priority==='carrier'?a.carrierLy-b.carrierLy:priority==='loads'?a.chosen.loads-b.chosen.loads:0)||
      a.chosen.distance-b.chosen.distance||a.chosen.loads-b.chosen.loads||
      ((a.carrierLy??Infinity)-(b.carrierLy??Infinity)||0)||a.hub.name.localeCompare(b.hub.name));
    return{choices,destination:destination.point,total,hold,priority};
  }
  function connect(root,onSettingsChange=()=>{}){
    if(!root)return null;
    const $=s=>root.querySelector(s),el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;};
    const priority=$('[data-route-priority]'),status=$('[data-route-status]'),candidates=$('[data-route-candidates]'),details=$('[data-route-details]'),
      selectedStatus=$('[data-route-selected]'),copy=$('[data-route-copy]'),copyStatus=$('[data-route-copy-status]');
    const read=prefix=>Object.fromEntries(['name','x','y','z'].map(k=>[k,$('[data-route-'+prefix+'-'+k+']').value]));
    let plan=null,result=null,selectedId='',selection=null;
    function clear(){plan=null;result=null;selectedId='';selection=null;root.hidden=true;for(const field of root.querySelectorAll('[data-route-input]'))field.value='';priority.value='haul';candidates.replaceChildren();details.replaceChildren();selectedStatus.textContent='';copy.hidden=true;copyStatus.textContent='';}
    function render(){
      candidates.replaceChildren();details.replaceChildren();selectedStatus.textContent='';copyStatus.textContent='';copy.hidden=true;selection=null;result=null;
      if(!plan?.purchases.length){root.hidden=true;return;}root.hidden=false;
      result=compare(plan.purchases,plan.hold,priority.value,read('destination'),read('hub'));
      if(result.error){selectedId='';status.textContent=result.error;return;}
      const recommended=result.choices[0];
      if(!result.choices.some(row=>row.hub.id===selectedId))selectedId=recommended.hub.id;
      selection=result.choices.find(row=>row.hub.id===selectedId);
      status.textContent='Recommended for selected priority: '+recommended.hub.name+' · '+fmt(result.total)+' t proposed across '+plan.purchases.length+' markets.'+
        (plan.remaining?' '+fmt(plan.remaining)+' t is still unallocated and not included.':'')+(!result.destination?' Destination coordinates not entered; carrier leg not evaluated.':'');
      for(const row of result.choices){
        const button=el('button','route-option'+(row.hub.id===selectedId?' is-selected':''));
        button.type='button';button.dataset.routeSelect=row.hub.id;button.setAttribute('aria-pressed',String(row.hub.id===selectedId));
        button.append(el('strong','',row.hub.name+(row===recommended?' · Recommended':'')),
          el('span','',ly(row.chosen.distance)+' ly hauler geometry · '+fmt(row.chosen.loads)+' loads'),
          el('small','sourcing-muted',row.carrierLy===null?'Carrier leg unknown':ly(row.carrierLy)+' ly carrier direct distance'));
        button.addEventListener('click',()=>{selectedId=row.hub.id;render();candidates.querySelector('[aria-pressed="true"]')?.focus();});candidates.append(button);
      }
      const chosen=selection.chosen,hub=selection.hub;
      selectedStatus.textContent='Selected staging: '+hub.name+' · '+chosen.method+' · '+fmt(chosen.loads)+' loads · '+fmt(chosen.visits)+' station pickups. Separate shuttles: '+ly(selection.shuttle.distance)+' ly / '+fmt(selection.shuttle.loads)+' loads. Combined: '+ly(selection.combined.distance)+' ly / '+fmt(selection.combined.loads)+' loads.';
      for(const batch of chosen.batches){
        const card=el('article','sourcing-purchase'),head=el('div','sourcing-purchase-head');
        head.append(el('strong','',batch.repeat>1?fmt(batch.repeat)+' repeated loads':'One cargo load'),el('strong','sourcing-tonnage',fmt(batch.tons)+' t/load'));
        card.append(head,el('p','sourcing-muted',hub.name+' → '+batch.stops.map(r=>r.station+' ('+r.system+', '+fmt(r.tons)+' t)').join(' → ')+' → '+hub.name),
          el('small','sourcing-muted',ly(batch.distance)+' ly geometric circuit per load'+(batch.repeat>1?' · '+ly(batch.distance*batch.repeat)+' ly across repeated loads':'')));
        details.append(card);
      }
      copy.hidden=false;
    }
    const selectFields=root.querySelectorAll('[data-route-input]');
    for(const field of selectFields)field.addEventListener('input',()=>{selectedId='';render();onSettingsChange();});
    priority.addEventListener('change',()=>{selectedId='';render();onSettingsChange();});
    copy.addEventListener('click',async()=>{
      if(!selection||!result?.hold)return;
      const s=selection,lines=['Logistics geometry proposal — '+s.hub.name,fmt(s.chosen.tons)+' t · '+fmt(s.chosen.loads)+' loads · '+ly(s.chosen.distance)+' ly direct-distance proxy.',
        'Carrier direct distance: '+(s.carrierLy===null?'unknown':ly(s.carrierLy)+' ly to '+result.destination.name)+'.'];
      for(const b of s.chosen.batches)lines.push(fmt(b.repeat)+' × '+s.hub.name+' → '+b.stops.map(r=>r.station+' / '+r.system+' ('+fmt(r.tons)+' t)').join(' → ')+' → '+s.hub.name);
      lines.push('Not a plotted jump route. Verify cargo, access, fuel, system locations and navigation separately.');
      try{await navigator.clipboard.writeText(lines.join('\n'));copyStatus.textContent='Geometry proposal copied.';}catch{copyStatus.textContent='Clipboard unavailable. Select and copy the displayed proposal.';}
    });
    return {clear,set(next){plan=next;render();},
      settings(){return {priority:priority.value,destination:read('destination'),hub:read('hub')};},
      adopt(settings,id){
        priority.value=settings.priority;
        for(const prefix of ['destination','hub'])for(const k of ['name','x','y','z'])$('[data-route-'+prefix+'-'+k+']').value=String(settings[prefix]?.[k]??'');
        selectedId=id;
      },suggestion(){if(!selection)return null;return{hub:selection.hub.name,haulLy:selection.chosen.distance,loads:selection.chosen.loads,
      method:selection.chosen.method,carrierLy:selection.carrierLy,destination:result.destination?.name||'',plannedTons:selection.chosen.tons};}};
  }
  globalThis.MongrelLogisticsRoutes=Object.freeze({observationGeometry,systemGeometry,endpoint,circuits,compare,connect});
})();
