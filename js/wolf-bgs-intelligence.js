/* Owner-only read-only intelligence. Imported files are session memory only. */
(function(){
  'use strict';
  const panel=document.querySelector('[data-wolf-intelligence]'), gate=document.querySelector('[data-wolf-private]');
  const D=window.WolfBgsIntelligenceData,H=window.WolfBgsHistoryIntel;
  if(!panel||!gate||!D||!H)return;
  const $=name=>panel.querySelector('[data-wi-'+name+']'), A=name=>panel.querySelector('[data-bgs-archive-'+name+']');
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const opt=(v,label)=>'<option value="'+esc(v)+'">'+esc(label)+'</option>';
  const pct=x=>x==null?'—':x.toFixed(2)+'%';
  const pp=x=>x==null?'—':(x>0?'+':'')+x.toFixed(2)+' pp';
  const tone=x=>x>0?'wi-pos':x<0?'wi-neg':'';
  const fmt=x=>x==null?'—':typeof x==='string'?BigInt(x).toLocaleString('en-US'):x.toLocaleString('en-US');
  const stamp=x=>x==null?'—':H.displayTime(Date.parse(x));
  const metric=(label,value,foot='',cls='')=>'<div class="wi-metric"><span>'+esc(label)+'</span><strong class="'+cls+'">'+esc(value)+'</strong><small>'+esc(foot)+'</small></div>';
  const facts=(rows)=>'<div class="wi-facts">'+rows.map(([label,value])=>'<div><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div>').join('')+'</div>';
  const table=(head,rows)=>'<table class="wi-table"><thead><tr>'+head.map(t=>'<th scope="col">'+esc(t)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(c=>'<tr>'+c.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
  let granted=!gate.hidden,epoch=0,importEpoch=0,packet=null,archive=null,series=null,mode='archive',page=0,loading=false;
  const allowed=()=>granted&&!gate.hidden;
  const message=(value,error=false)=>{$('message').textContent=value;$('message').dataset.state=error?'error':'normal';};
  const gradeNames={'qualified-observation-window':'Qualified observation window','retrieval-window-only':'Retrieval window only','repeated-materialized-report':'Same materialized report'};
  const selected=()=>packet?.outcomes[Number($('outcome-select').value)]??null;
  const bytes=n=>n==null?'Not measured':n>=1048576?(n/1048576).toFixed(n%1048576?1:0)+' MiB':(n/1024).toFixed(1)+' KiB';
  function storageRow(label,limit,used,note){
    return '<div class="wi-storage'+(used!=null&&used>limit?' wi-storage-over':'')+'"><div class="wi-storage-top"><span>'+esc(label)+'</span><b>'+esc(bytes(limit))+'</b></div>'+
      (used==null?'':'<div class="wi-bar" aria-hidden="true"><i style="width:'+Math.min(100,used/limit*100)+'%"></i></div>')+
      '<small>'+esc(used==null?'Not measured':bytes(used)+' measured'+(used>limit?' · above candidate cap':''))+' · '+esc(note)+'</small></div>';
  }
  function sidebar(){
    const o=mode==='outcome'?selected():null,r=packet?.reporting,m=packet?.measurements;
    $('confidence').innerHTML=mode==='archive'?'<div class="wi-side-note">Preserved Mongrel influence only. Neither a continuous timeline nor a verified BGS tick.</div><p>No reported work is linked to these samples.</p>':
      o?'<div class="wi-side-note">'+esc(gradeNames[o.grade])+'. Activity coverage is unverified; no causal attribution or automatic orders.</div>'+
      facts([['Withdrawn rows in interval (all systems)',fmt(o.activity.withdrawnInWindowAllSystems)],['Undated rows (all systems)',fmt(o.activity.undatedRowsAllSystems)],['Unlocated components (all systems, interval)',fmt(o.activity.unlocatedComponentsAllSystems)]])+
      '<p>Matching endpoint faction names do not prove the roster throughout the interval.</p>':'<div class="wi-side-note">No comparison loaded.</div><p>Unknown is not zero activity. A verified source and interval are needed before any learning or recommendations.</p>';
    $('reporting-tag').textContent=r?'Imported snapshot':'Not connected';
    $('reporting').innerHTML=r?'<p>As of '+esc(stamp(r.capturedAt))+' · imported, not live. No historical coverage certification.</p>'+
      (r.slots.length?r.slots.map(s=>'<div class="wi-slot"><div class="wi-slot-title"><strong>Slot '+s.slot+'</strong><span class="wi-tag '+(s.gap||s.inFlight?'wi-caution':'')+'">'+esc(s.phase+(s.gap?' · gap':'')+(s.inFlight?' · in flight':''))+'</span></div>'+
      '<small>Last contact: '+esc(stamp(s.lastContactAt))+'</small><small>Last confirmed: '+esc(stamp(s.lastConfirmedAt))+'</small><small>Last event: '+esc(stamp(s.lastEventAt))+'</small><small>Last delivery: '+esc(stamp(s.lastDeliveryAt))+'</small>'+
      '<small>Pending: '+esc(s.pendingBatches==null?'Not measured':fmt(s.pendingBatches)+' batches · '+bytes(s.pendingBytes))+'</small>'+
      '<small>Source storage: '+esc(bytes(s.databaseBytes))+'</small>'+(s.lastFailureAt?'<small>Last failure: '+esc(stamp(s.lastFailureAt))+' · '+esc(s.lastFailureReason)+'</small>':'')+'</div>').join(''):'<p>No allocated slots in this snapshot.</p>'):
      '<div class="wi-side-note">No reporting status has been loaded.</div><p>Live uptime, pending work, and source coverage are unknown. This page cannot enroll or start reporting.</p>';
    const p=D.planned, reportingMeasured=r&&r.slots.every(s=>s.databaseBytes!==null)?r.directoryBytes+r.slots.reduce((n,s)=>n+(s.databaseBytes??0),0):null;
    $('storage').innerHTML=storageRow('Faction history',p.history,m?.historyBytes,'closed local database')+storageRow('Activity ledger',p.activity,m?.activityBytes,'closed local database')+
      storageRow('Reporting pilot',p.reporting,reportingMeasured,'directory + measured source databases')+(r?'<p>Directory: '+esc(bytes(r.directoryBytes))+'; source measurements may be incomplete.</p>':'')+
      '<div class="wi-budget-total"><span>Planned combined ceiling</span><b>'+bytes(p.history+p.activity+p.reporting)+'</b></div><p>3 MiB of the 16 MiB reporting allowance remains unreserved. Candidate limits only; account usage, backups and billing are not measured here. Loading a file creates no cloud storage.</p>';
  }
  function renderArchive(){
    const pts=series?D.archiveWindow(series.points,Number($('start').value),Number($('end').value)):[];
    const s=H.sampleSummary(pts);
    A('result').hidden=!s;
    if(!s){A('summary').replaceChildren();A('chart').replaceChildren();A('table').replaceChildren();return;}
    const delta=s.last.value-s.first.value;
    A('summary').innerHTML=metric('First retained',pct(s.first.value),H.shortDate(s.first.time))+
      metric('Last retained',pct(s.last.value),H.shortDate(s.last.time))+metric('Sampled change',s.delta??'—',s.count+' retained sample'+(s.count===1?' · no pair':'s'),tone(s.count>1?delta:0));
    A('chart').innerHTML=H.plot(pts,series.name,{dateOnly:true})+'<div class="wi-chart-time"><span>'+esc(H.shortDate(s.first.time))+'</span><span>'+esc(H.shortDate(s.last.time))+'</span></div>';
    A('table').innerHTML=table(['Retained (UTC)','Provider time (as supplied)','Mongrel influence','State','Source'],pts.map(p=>[esc(H.displayTime(p.time)),esc(p.reportedAt),esc(pct(p.value)),esc(p.state||'—'),'<a target="_blank" rel="noopener noreferrer" href="https://github.com/CMDRWolf258/mongrels-squadron/commit/'+p.commit+'">'+p.commit+'</a>']));
    A('status').textContent=series.name+' · '+s.count+' of '+series.points.length+' retained samples in the selected dates.';
  }
  function selectArchive(){
    if(!allowed()||!archive)return;
    series=H.archiveSeries(archive,A('system').value);
    if(!series?.points.length){A('status').textContent='Choose an exact system name from the retained archive.';series=null;renderArchive();return;}
    A('system').value=series.name;
    const dates=[...new Set(series.points.map(p=>p.time))];
    const options=dates.map(t=>opt(t,H.displayTime(t))).join('');
    $('start').innerHTML=options;$('end').innerHTML=options;
    $('start').value=String(dates[0]);$('end').value=String(dates.at(-1));renderArchive();
  }
  async function loadArchive(){
    if(!allowed()||!panel.open||mode!=='archive'||loading||archive)return;
    const e=epoch;loading=true;A('status').textContent='Loading preserved archive…';
    try{
      const a=await H.archive.load();if(e!==epoch||!allowed())return;
      archive=a;
      $('archive-meta').textContent=a.metadata.systemCount+' systems · '+a.metadata.snapshotCount+' preserved refreshes · '+H.shortDate(Date.parse(a.metadata.startAt))+' – '+H.shortDate(Date.parse(a.metadata.endAt));
      A('options').innerHTML=a.systems.map(s=>opt(s.name,s.name)).join('');
      A('system').disabled=A('view').disabled=false;
      A('system').value=a.systems.find(s=>s.name==='NGC 2546 Sector UZ-G d10-16')?.name??a.systems[0]?.name??'';
      selectArchive();
    }catch{if(e===epoch&&allowed())A('status').textContent='Archive unavailable. Reopen this workspace or select Sampled archive to retry.';}
    finally{if(e===epoch)loading=false;}
  }
  function renderWork(){
    const o=selected();if(!o)return;
    const f=$('faction-filter').value,filter=$('work-filter').value;
    const groups=D.activityRows(o,f==='all'?undefined:f==='none'?null:o.differences[Number(f.slice(2))]?.faction,filter);
    const last=Math.max(0,Math.ceil(groups.length/25)-1);page=Math.min(page,last);
    $('work-caption').textContent=groups.length?groups.length+' activity groups match the filters. Amounts are not combined across types or sources.':'No matching reported groups. This does not establish zero activity.';
    $('work').innerHTML=groups.length?table(['Faction','Work type / source','Reported amount','Components','Status'],groups.slice(page*25,page*25+25).map(g=>[
      esc(g.faction??'Unassigned'),esc(g.kind.replaceAll('-',' '))+'<small>'+esc(g.sourceGrade.replaceAll('-',' '))+'</small>',
      g.amount==null?'—':esc(fmt(g.amount)+' '+g.unit),esc(fmt(g.components)),esc(g.status.replaceAll('-',' '))])):'';
    $('work-pages').hidden=last===0;$('work-prev').disabled=page===0;$('work-next').disabled=page===last;$('work-page').textContent='Page '+(page+1)+' of '+(last+1);
  }
  function renderOutcome(){
    const o=selected();$('outcome-empty').hidden=!!o;$('outcome-result').hidden=!o;
    $('grade').textContent=o?gradeNames[o.grade]:'Not connected';
    $('holds').hidden=!packet?.holds.length;
    $('holds').innerHTML=packet?.holds.length?'<div class="wi-hold-list"><h4>Comparisons held for review</h4>'+packet.holds.map(h=>'<div class="wi-hold">'+esc(h.reason.replace(/^outcomes-/,'').replaceAll('-',' '))+'<br>System ID '+esc(h.systemId)+' · '+esc(h.fromCaptureId.slice(0,12))+' → '+esc(h.toCaptureId.slice(0,12))+'</div>').join('')+'</div>':'';
    if(!o){
      for(const k of ['window','outcome-metrics','factions','endpoints','faction-filter','work','work-caption','work-page'])$(k).replaceChildren();
      sidebar();return;
    }
    const repeated=o.grade==='repeated-materialized-report',m=o.differences.find(d=>d.faction.toLowerCase()==='regiment of imperial mongrels');
    $('window').innerHTML='<strong>'+esc(o.system)+' · '+esc(o.mode)+' capture</strong><span>'+esc(stamp(o.from))+' → '+esc(stamp(o.to))+'</span><span>'+esc(repeated?'Same materialized report: a new observation is not established.':o.grade==='retrieval-window-only'?'Retrieval times, not observation times.':'Provider observation times; tick unconfirmed.')+'</span>';
    $('outcome-metrics').innerHTML=metric('Mongrel start',pct(m?.startInfluence),'Recorded endpoint')+metric('Mongrel end',pct(m?.endInfluence),'Recorded endpoint')+
      metric('Endpoint difference',repeated?'—':pp(m?.percentagePoints),repeated?'No new report':'Not a causal estimate',tone(repeated?0:m?.percentagePoints));
    $('factions').innerHTML='<h4>Recorded faction boards</h4><p>Start (muted) / end (blue), scale 0–100%.</p>'+o.differences.map(d=>'<div class="wi-faction"><div><strong>'+esc(d.faction)+'</strong><small>'+esc(pct(d.startInfluence)+' → '+pct(d.endInfluence))+'</small><small>'+esc((d.startStates.join(', ')||'None listed')+' → '+(d.endStates.join(', ')||'None listed'))+'</small></div><div class="wi-bars" aria-hidden="true"><div class="wi-bar"><i style="width:'+d.startInfluence+'%"></i></div><div class="wi-bar"><i style="width:'+d.endInfluence+'%"></i></div></div><div class="wi-delta '+tone(repeated?0:d.percentagePoints)+'">'+esc(repeated?'—':pp(d.percentagePoints))+'</div></div>').join('');
    $('endpoints').innerHTML='<div class="wi-table-scroll">'+table(['Endpoint','Generated / received (UTC)','Provider clock (raw)','Evidence'],o.endpoints.map((e,i)=>[i?'End':'Start',esc(e.generatedAt)+'<small>'+esc(e.receivedAt)+'</small>',esc(e.reportedClock)+'<small>'+esc(e.clockBasis)+'</small>',esc(e.status)+'<small>'+esc(e.captureId.slice(0,12))+' · '+esc(e.reasons.join(', ')||'No hold reason')+'</small>']))+'</div><p>'+esc(o.uncertainty.map(s=>s.replaceAll('-',' ')).join(' · '))+'</p>';
    $('faction-filter').innerHTML=opt('all','All factions')+opt('none','Unassigned')+o.differences.map((d,i)=>opt('f:'+i,d.faction)).join('');
    $('work-filter').value='all';page=0;renderWork();sidebar();
  }
  function setMode(next){
    if(!allowed())return;
    mode=next;$('archive').hidden=next!=='archive';$('outcomes').hidden=next!=='outcome';
    panel.querySelectorAll('[data-wi-mode]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.wiMode===next)));
    if(next==='archive')loadArchive();else renderOutcome();sidebar();
  }
  function clearFile(){
    importEpoch++;packet=null;$('file').value='';$('clear').hidden=true;$('outcome-select').replaceChildren();renderOutcome();
  }
  function syncAccess(){
    $('import').disabled=!allowed();
    if(!allowed()){
      epoch++;loading=false;archive=null;series=null;clearFile();
      A('system').value='';A('options').replaceChildren();A('system').disabled=A('view').disabled=true;
      $('start').replaceChildren();$('end').replaceChildren();renderArchive();
      $('archive-meta').textContent='Load the preserved repository archive.';A('status').textContent='Open this workspace to load archived observations.';
      mode='archive';$('archive').hidden=false;$('outcomes').hidden=true;
      panel.querySelectorAll('[data-wi-mode]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.wiMode==='archive')));
      sidebar();message('Waiting for secure access. Evidence files are read locally, never uploaded.');return;
    }
    message(packet?'Private evidence file loaded in this browser session.':'Evidence files are read locally, never uploaded.');loadArchive();
  }
  panel.querySelectorAll('[data-wi-mode]').forEach(b=>b.addEventListener('click',()=>setMode(b.dataset.wiMode)));
  A('view').addEventListener('click',selectArchive);A('system').addEventListener('change',selectArchive);
  $('start').addEventListener('change',()=>{if(Number($('start').value)>Number($('end').value))$('end').value=$('start').value;renderArchive();});
  $('end').addEventListener('change',()=>{if(Number($('end').value)<Number($('start').value))$('start').value=$('end').value;renderArchive();});
  $('all-dates').addEventListener('click',selectArchive);
  $('import').addEventListener('click',()=>{if(allowed())$('file').click();});
  $('file').addEventListener('change',async()=>{
    const file=$('file').files?.[0];if(!file||!allowed())return;
    clearFile();const e=epoch,i=importEpoch;
    setMode('outcome');message('Checking local evidence file…');
    try{
      if(file.size>D.MAX_FILE)throw Error('size');
      const p=await D.parseFile(await file.text());if(e!==epoch||i!==importEpoch||!allowed())return;
      packet=p;$('clear').hidden=false;$('outcome-select').innerHTML=p.outcomes.map((o,i)=>opt(i,o.system+' · '+stamp(o.from)+' → '+stamp(o.to))).join('');
      renderOutcome();message('Local file integrity checked. Source authenticity and activity coverage are not verified.');
    }catch{if(e===epoch&&i===importEpoch&&allowed())message('File held: incompatible, damaged or over 2 MiB. No evidence was retained.',true);}
  });
  $('clear').addEventListener('click',()=>{clearFile();message('Private evidence cleared from the dashboard.');});
  $('outcome-select').addEventListener('change',renderOutcome);
  for(const k of ['faction-filter','work-filter'])$(k).addEventListener('change',()=>{page=0;renderWork();});
  $('work-prev').addEventListener('click',()=>{page=Math.max(0,page-1);renderWork();});
  $('work-next').addEventListener('click',()=>{page++;renderWork();});
  window.addEventListener('wolf-bgs-payload-updated',e=>{granted=e.detail?.viewer?.access==='site_admin';syncAccess();});
  new MutationObserver(syncAccess).observe(gate,{attributes:true,attributeFilter:['hidden']});
  panel.addEventListener('toggle',()=>{if(panel.open)loadArchive();});
  syncAccess();
})();
