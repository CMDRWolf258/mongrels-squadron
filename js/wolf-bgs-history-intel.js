/* Read-only history projections. No storage, scheduler, BGS decisions or
   mutation endpoints. Archive capture dates and report dates stay separate. */
(function(root){
  'use strict';
  const trim=value=>String(value??'').trim();
  const key=value=>trim(value).toLowerCase();
  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const percent=value=>{
    if(!['number','string'].includes(typeof value)||trim(value)==='')return null;
    const n=Number(value);
    return Number.isFinite(n)&&n>=0&&n<=100?n:null;
  };
  const stamp=value=>{
    if(typeof value!=='string'||!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$/i.test(value))return null;
    const t=Date.parse(value);return Number.isFinite(t)?t:null;
  };
  const displayTime=t=>Number.isFinite(t)?new Intl.DateTimeFormat('en-US',{timeZone:'UTC',year:'numeric',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',timeZoneName:'short'}).format(t):'Unknown';
  const shortDate=t=>Number.isFinite(t)?new Intl.DateTimeFormat('en-US',{timeZone:'UTC',month:'short',day:'numeric',year:'numeric'}).format(t):'Unknown';
  const pct=value=>value===null?'—':value.toFixed(2)+'%';
  const difference=(a,b)=>{
    const delta=b-a;
    return (delta>0?'+':'')+delta.toFixed(2)+' pp';
  };
  function report(system,externalSource){
    const source=key(system?.activeSnapshotSource);
    const label=source==='scout'?(key(system.scoutSourceKind)==='frontier-capi'?'Frontier CAPI':'Live Scout')+(trim(system.scoutLabel)?' · '+trim(system.scoutLabel):'')
      :source==='manual'?'Manual board':source==='external'?(trim(externalSource)||'External board'):'Source unverified';
    const time=stamp(system?.activeSnapshotTime),value=percent(system?.influence);
    const quality=system?.boardComplete!==true?'Incomplete board':system?.boardMixedAge===true?'Mixed-age board':time===null?'Report time unknown':system?.dataCondition!=='current'?'Outside current BGS cycle':value===null?'Influence unknown':'Current complete board';
    const eligible=quality==='Current complete board'&&(source==='external'||source==='scout');
    return {time,value,label,quality,eligible,sourceKey:JSON.stringify([source,source==='external'?key(externalSource):'',source==='scout'?key(system.scoutSourceKind):'',source==='scout'?key(system.scoutLabel):''])};
  }
  function createSessionTracker({maxSystems=512,maxSamples=16}={}){
    const limit=Math.max(1,Math.min(512,Math.floor(Number(maxSystems)||512)));
    const count=Math.max(1,Math.min(16,Math.floor(Number(maxSamples)||16)));
    let samples=new Map();
    return Object.freeze({
      clear(){samples.clear();},
      ingest(systems,externalSource,comparisons){
        const next=new Map();
        for(const system of (Array.isArray(systems)?systems:[])){
          const id=key(system?.name);
          if(!id||next.has(id)||next.size>=limit)continue;
          const r=report(system,externalSource),old=samples.get(id);
          if(!r.eligible){next.set(id,{sourceKey:r.sourceKey,points:[],barrier:old?.sourceKey===r.sourceKey?old.barrier:null,reason:r.quality==='Current complete board'?'Manual or unverified source is not included in session samples.':r.quality+' · no comparable session series.'});continue;}
          const previous=old?.sourceKey===r.sourceKey?old:null;
          const point={time:r.time,value:r.value};
          if(!previous){
            next.set(id,{sourceKey:r.sourceKey,points:[point],barrier:null,reason:old?'Report source changed · new series starts here.':'One qualifying observation; a change is not established.'});continue;
          }
          const prior=previous.points.at(-1);
          const comparison=comparisons?.get?.(id)?.code;
          const newest=prior?.time??previous.barrier;
          if((newest!==null&&newest!==undefined&&r.time<newest)
            ||comparison==='older-report'||comparison==='same-time-conflict'
            ||(prior&&prior.time===r.time&&prior.value!==r.value)){
            next.set(id,{sourceKey:r.sourceKey,points:[],barrier:Math.max(newest??r.time,r.time),reason:'Conflicting or older observation · wait for a strictly newer report.'});continue;
          }
          if(previous.barrier!==null&&r.time<=previous.barrier){
            next.set(id,previous);continue;
          }
          if(prior&&prior.time===r.time){
            next.set(id,previous);continue;
          }
          const points=[...previous.points,point].slice(-count);
          next.set(id,{sourceKey:r.sourceKey,points,barrier:null,reason:points.length>=2?'Strictly newer same-source observations received in this page session.':'New series · one qualifying observation.'});
        }
        samples=next;
      },
      get(name){const current=samples.get(key(name));return current?{points:current.points.map(p=>({...p})),reason:current.reason}:{points:[],reason:'No qualifying session sample for this system.'};}
    });
  }

  function validArchive(data){
    const start=stamp(data?.metadata?.startAt),end=stamp(data?.metadata?.endAt);
    return data?.schemaVersion===1&&data.metadata?.archiveOnly===true&&start!==null&&end!==null&&start<=end&&Array.isArray(data.systems);
  }
  function archiveSeries(data,name){
    if(!validArchive(data))return null;
    const start=stamp(data.metadata.startAt),end=stamp(data.metadata.endAt);
    const row=data.systems.find(item=>key(item?.name)===key(name)&&key(name));
    if(!row)return {name:trim(name),start,end,points:[]};
    const points=(Array.isArray(row.points)?row.points:[]).flatMap(p=>{
      const time=stamp(p?.archivedAt),value=percent(p?.influence);
      if(time===null||time<start||time>end||value===null||!trim(p?.reportedAt)||!/^[0-9a-f]{12}$/.test(trim(p?.commit)))return [];
      return [{time,value,archivedAt:p.archivedAt,reportedAt:p.reportedAt,influence:value,state:p.state,commit:p.commit}];
    }).sort((a,b)=>a.time-b.time);
    return {name:row.name,start,end,points};
  }
  function createArchiveLoader(request){
    let cached=null,pending=null;
    return Object.freeze({
      peek(){return cached;},
      load(){
        if(cached)return Promise.resolve(cached);
        if(pending)return pending;
        pending=Promise.resolve().then(request).then(data=>{
          if(!validArchive(data))throw Error('Archive format is incompatible');
          cached=data;return cached;
        }).finally(()=>{pending=null;});
        return pending;
      }
    });
  }
  const archive=createArchiveLoader(async()=>{
    const response=await root.fetch('/data/bgs-archived-history.json',{credentials:'same-origin',cache:'force-cache'});
    if(!response.ok)throw Error('Archive unavailable ('+response.status+')');
    return response.json();
  });

  /* Full-scale 0–100%, strictly separate archive and page-session plots.
     Dots are reports; dashed connectors are only visual guides. */
  function plot(points,label,{dateOnly=false}={}){
    if(!Array.isArray(points)||!points.length)return '';
    const w=420,h=182,l=42,r=16,t=12,b=23;
    const first=points[0].time,last=points.at(-1).time;
    const x=time=>l+(last===first?(w-l-r)/2:((time-first)/(last-first))*(w-l-r));
    const y=value=>t+(1-value/100)*(h-t-b);
    const grid=[0,25,50,75,100].map(v=>'<line x1="'+l+'" x2="'+(w-r)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="#344857" stroke-width="0.8"/><text x="'+(l-6)+'" y="'+(y(v)+4)+'" text-anchor="end" fill="#bdcbd2" font-size="11">'+v+'%</text>').join('');
    const coordinates=points.map(p=>[x(p.time),y(p.value)]);
    const path=coordinates.map(([px,py],i)=>(i?'L':'M')+px.toFixed(1)+' '+py.toFixed(1)).join(' ');
    const dots=points.map((p,i)=>'<circle cx="'+coordinates[i][0].toFixed(1)+'" cy="'+coordinates[i][1].toFixed(1)+'" r="3.8" fill="#c6e8f0" stroke="#27617a" stroke-width="1.2"><title>'+esc(pct(p.value)+' · '+(dateOnly?shortDate(p.time):displayTime(p.time)))+'</title></circle>').join('');
    return '<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="'+esc(label+' · '+points.length+' sampled observations on a 0–100% scale')+'">'
      +grid+(points.length>1&&last>first?'<path d="'+path+'" stroke="#8ccad8" stroke-width="1.4" fill="none" stroke-dasharray="4 3"/>':'')+dots+'</svg>';
  }
  function sampleSummary(points){
    if(!points?.length)return null;
    return {count:points.length,first:points[0],last:points.at(-1),delta:points.length>1?difference(points[0].value,points.at(-1).value):null};
  }
  // Uses exactly the advisory goal evaluator's classification. No ratio of
  // progress to an arbitrary target, and no marker on unverified/invalid data.
  function targetIndicator(system,goalItem){
    if(!goalItem||goalItem.kind!=='influence'||goalItem.status==='invalid')return null;
    const settings=system?.settings||{},min=percent(settings.targetMin),max=percent(settings.targetMax);
    if(min===null&&max===null||min!==null&&max!==null&&min>max)return null;
    const verified=['in-band','below','above'].includes(goalItem.status),value=percent(system?.influence);
    let distance=null;
    if(verified&&value!==null&&goalItem.status==='below'&&min!==null)distance=(min-value).toFixed(2)+' pp below minimum';
    if(verified&&value!==null&&goalItem.status==='above'&&max!==null)distance=(value-max).toFixed(2)+' pp above maximum';
    if(verified&&goalItem.status==='in-band')distance='Inside configured bounds';
    return {min,max,bandStart:min??0,bandEnd:max??100,value:verified?value:null,distance};
  }
  root.WolfBgsHistoryIntel=Object.freeze({percent,stamp,pct,displayTime,shortDate,report,createSessionTracker,validArchive,archiveSeries,createArchiveLoader,archive,plot,sampleSummary,targetIndicator});
})(typeof window!=='undefined'?window:globalThis);
