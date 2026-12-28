(() => {
  const $ = sel => document.querySelector(sel);
  const $$ = sel => [...document.querySelectorAll(sel)];
  const safe = value => String(value ?? '').replace(/[&<>'"]/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[ch]));
  const label = value => String(value || '').replace(/_/g,' ').replace(/-/g,' ').replace(/\b\w/g,m=>m.toUpperCase());
  const fmtQty = value => Number(value || 0).toLocaleString();
  const grid = $('[data-carrier-grid]');
  if (!grid) return;
  const planner=window.MongrelHaulingPlanner?.connect($('[data-coord-board]'));
  const workspace=$('[data-carrier-workspaces]');
  const write=(selector,value)=>{const node=$(selector);if(node)node.textContent=value;};
  const show=(selector,visible)=>{const node=$(selector);if(node)node.hidden=!visible;};
  const splitRoles=value=>String(value||'').split(',').map(role=>role.trim()).filter(Boolean);
  const freshLabel=value=>({fresh:'Fresh',aging:'Aging',stale:'Stale'}[value]||'Unknown age');
  const sourceLabel=value=>value==='member'?'Member reported':value==='eddata'?'EDDN / EDData':label(value||'Reported');

  let session = null;
  let accessKnown = false;
  let carriers = [];
  let posts = [];
  let coordFilter = 'active';
  let editingCarrier = null;
  let editingPost = null;
  let carrierDirty = false;
  let coordDirty = false;
  const memberParam = new URLSearchParams(location.search).get('member') || '';
  let memberFilter = null;
  const SHARED_DIALOGUE_ID='shared:squad';
  let dialogueProfiles = {};
  let dialogueCarrierRows = [];
  let dialogueEditingId = '';
  let dialogueCanManageShared = false;

  const apiFetch = async (url, options={}) => {
    const response = await fetch(`${url}${url.includes('?')?'&':'?'}_=${Date.now()}`, {credentials:'same-origin',cache:'no-store',...options});
    let payload={}; try{payload=await response.json();}catch{}
    return {response,payload};
  };

  function timeAgo(value){
    if(!value) return 'No timestamp';
    const ms=Date.now()-new Date(value).getTime(); if(!Number.isFinite(ms)) return 'Unknown';
    const mins=Math.max(0,Math.round(ms/60000)); if(mins<60) return `${mins}m ago`;
    const hrs=Math.round(mins/60); if(hrs<48) return `${hrs}h ago`;
    return `${Math.round(hrs/24)}d ago`;
  }
  // Posted departure/ETA fields are explicitly UTC. Interpret timezone-less
  // stored values as UTC, and do not shift them to the browser's local zone.
  function utcTimestamp(value){
    if(!value)return NaN;
    const raw=String(value).trim();
    const naive=/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/.test(raw);
    return new Date(naive?raw+'Z':raw).getTime();
  }
  function toUtcInput(value){
    if(!value)return '';
    const stamp=utcTimestamp(value);
    return Number.isFinite(stamp)?new Date(stamp).toISOString().slice(0,16):String(value).slice(0,16);
  }
  function formatDateTime(value){
    if(!value)return 'TBA';
    const stamp=utcTimestamp(value);
    if(!Number.isFinite(stamp))return String(value);
    const date=new Date(stamp);
    return date.toLocaleDateString([],{month:'short',day:'numeric',timeZone:'UTC'})+' · '+date.toISOString().slice(11,16)+' UTC';
  }
  function copyText(text,button){navigator.clipboard?.writeText(text).then(()=>{const old=button.textContent;button.textContent='Copied';setTimeout(()=>button.textContent=old,1100);}).catch(()=>{});}

  function locationMarkup(c){
    if(!c.currentSystem) return `<span class="carrier-location-empty">Not reported${c.telemetryCheckedAt?` · checked ${safe(timeAgo(c.telemetryCheckedAt))}`:''}</span>`;
    const source=sourceLabel(c.locationSource);
    const freshness=freshLabel(c.locationFreshness);
    return `<div class="carrier-location-line"><span>${safe(c.currentSystem)}</span><button type="button" class="copy-system-btn" data-copy-system="${safe(c.currentSystem)}" aria-label="Copy system name">⧉</button></div><small><span class="carrier-freshness carrier-freshness-${safe(c.locationFreshness||'unknown')}">${safe(freshness)}</span> · ${safe(source)} · ${safe(timeAgo(c.locationUpdatedAt))}</small>`;
  }

  function renderSquadCarrier(){
    const section=$('[data-squad-carrier-section]');
    const target=$('[data-squad-carrier-grid]');
    if(!section||!target)return;
    const c=carriers.find(row=>row.ownershipType==='squad');
    section.hidden=!c;
    target.replaceChildren();
    if(!c)return;
    const card=document.createElement('article');
    card.className='carrier-card carrier-card-official carrier-squad-card';
    const services=(c.services||[]).map(x=>`<span>${safe(x)}</span>`).join('');
    card.innerHTML=`<div class="carrier-squad-banner"><span>REGIMENT OF IMPERIAL MONGRELS</span><strong>OFFICIAL SQUAD CARRIER</strong></div><div class="carrier-card-head"><div><p class="carrier-kicker">${safe(c.callsign)}</p><h3>${safe(c.name)}</h3><span class="carrier-owner">${safe(c.ownershipName||'Regiment of Imperial Mongrels')}</span></div><div class="carrier-card-actions"><span class="carrier-state carrier-state-${safe(c.status)}">${safe(label(c.status))}</span>${c.canEdit?'<button class="btn btn-secondary carrier-edit-btn" type="button">Manage</button>':''}</div></div><dl class="carrier-meta carrier-squad-meta"><div><dt>Ownership</dt><dd>${safe(c.ownershipName||'Regiment of Imperial Mongrels')}</dd></div><div><dt>Commander / Custodian</dt><dd>${safe(c.custodianName||c.commanderName||'Wolf258')}</dd></div><div><dt>Current Location</dt><dd>${locationMarkup(c)}</dd></div><div><dt>Primary Role</dt><dd>${safe(c.role||'Squadron Flagship')}</dd></div></dl>${c.notes?`<p class="carrier-notes">${safe(c.notes)}</p>`:''}<div class="carrier-services"><span class="carrier-label">Services</span><div>${services||'<span>Not listed</span>'}</div></div><small class="carrier-updated">Squad registry updated ${safe(timeAgo(c.updatedAt))}</small>`;
    card.querySelector('[data-copy-system]')?.addEventListener('click',e=>copyText(c.currentSystem,e.currentTarget));
    card.querySelector('.carrier-edit-btn')?.addEventListener('click',()=>openCarrierEditor(c));
    target.appendChild(card);
  }

  function renderRegistry(){
    const q=($('[data-carrier-search]')?.value||'').trim().toLowerCase();
    const role=$('[data-carrier-role]')?.value||'all';
    const status=$('[data-carrier-status]')?.value||'all';
    const owner=session?($('[data-carrier-owner-filter]')?.value||'all'):'all';
    if(workspace&&workspace.dataset.carrierRegistryState!=='ready')return;
    renderSquadCarrier();
    const filtered=carriers.filter(c=>c.ownershipType!=='squad').filter(c=>{
      const hay=[c.name,c.callsign,c.commanderName,c.currentSystem,c.role,c.status,(c.services||[]).join(' ')].join(' ').toLowerCase();
      return (!q||hay.includes(q))&&(role==='all'||splitRoles(c.role).includes(role))&&(status==='all'||c.status===status)&&(owner==='all'||(owner==='mine'?c.isMine===true:c.canEdit===true));
    });
    grid.replaceChildren();
    filtered.forEach(c=>{
      const card=document.createElement('article'); card.className=`carrier-card${c.official?' carrier-card-official':''}`;
      const services=(c.services||[]).map(x=>`<span>${safe(x)}</span>`).join('');
      card.innerHTML=`<div class="carrier-card-head"><div><p class="carrier-kicker">${safe(c.callsign)}</p><h3>${safe(c.name)}</h3><span class="carrier-owner">${c.official?'Official Squadron Carrier':safe(c.commanderName||'Mongrel Carrier')}</span></div><div class="carrier-card-actions"><span class="carrier-state carrier-state-${safe(c.status)}">${safe(label(c.status))}</span>${c.canEdit?'<button class="btn btn-secondary carrier-edit-btn" type="button">Edit</button>':''}</div></div><dl class="carrier-meta"><div><dt>Owner</dt><dd>${safe(c.commanderName||'—')}</dd></div><div><dt>Current Location</dt><dd>${locationMarkup(c)}</dd></div><div><dt>Primary Role</dt><dd>${safe(c.role||'General Logistics')}</dd></div></dl>${c.notes?`<p class="carrier-notes">${safe(c.notes)}</p>`:''}<div class="carrier-services"><span class="carrier-label">Services</span><div>${services||'<span>Not listed</span>'}</div></div><small class="carrier-updated">Registry updated ${safe(timeAgo(c.updatedAt))}</small>`;
      card.querySelector('[data-copy-system]')?.addEventListener('click',e=>copyText(c.currentSystem,e.currentTarget));
      card.querySelector('.carrier-edit-btn')?.addEventListener('click',()=>openCarrierEditor(c));
      grid.appendChild(card);
    });
    $('[data-carrier-empty]').hidden=filtered.length>0;
    write('[data-carrier-directory-status]',`${fmtQty(filtered.length)} member carrier${filtered.length===1?'':'s'} shown`);
    const flagship=carriers.find(row=>row.ownershipType==='squad');
    show('[data-carrier-flagship-preview]',Boolean(flagship));
    $$('[data-carrier-squad-jump]').forEach(link=>link.hidden=!flagship);
    if(flagship){
      write('[data-carrier-flagship-name]',`${flagship.name} · ${flagship.callsign}`);
      write('[data-carrier-flagship-location]',flagship.currentSystem?`${flagship.currentSystem} · ${freshLabel(flagship.locationFreshness)} · ${sourceLabel(flagship.locationSource)} · ${timeAgo(flagship.locationUpdatedAt)}`:'Location not reported');
    }
    $('[data-carrier-count]').textContent=carriers.length;
    $('[data-carrier-located]').textContent=carriers.filter(c=>c.currentSystem).length;
    $('[data-carrier-mine]').textContent=session?carriers.filter(c=>c.ownershipType!=='squad'&&c.isMine).length:'—';
  }

  function hydrateRoleFilter(){
    const select=$('[data-carrier-role]'); if(!select)return;
    const prior=select.value; select.innerHTML='<option value="all">All roles</option>';
    [...new Set(carriers.flatMap(c=>splitRoles(c.role)))].sort().forEach(role=>{const o=document.createElement('option');o.value=role;o.textContent=role;select.appendChild(o);});
    select.value=[...select.options].some(o=>o.value===prior)?prior:'all';
  }

  function filteredPosts(){
    return posts.filter(p=>{
      if(coordFilter==='complete') return p.status==='complete';
      if(p.status==='complete') return false;
      if(coordFilter==='mine') return p.isMine;
      if(coordFilter==='urgent') return p.priority==='urgent';
      if(coordFilter==='moves') return ['relocation','project_support','expedition_support'].includes(p.activityType);
      if(coordFilter==='cargo') return ['loading','unloading','refuel_tritium'].includes(p.activityType)||Boolean(p.commodity);
      return true;
    }).sort((a,b)=>{
      if(a.priority!==b.priority)return a.priority==='urgent'?-1:1;
      const at=utcTimestamp(a.departure),bt=utcTimestamp(b.departure);
      const ad=Number.isFinite(at)?at:Infinity,bd=Number.isFinite(bt)?bt:Infinity;
      if(ad!==bd)return ad-bd;
      return new Date(b.updatedAt)-new Date(a.updatedAt);
    });
  }

  function renderCoordination(){
    const target=$('[data-coord-grid]'); if(!target)return;
    const list=filteredPosts(); target.replaceChildren(); $('[data-coord-empty]').hidden=list.length>0;
    const active=posts.filter(p=>p.status!=='complete');
    $('[data-carrier-coordination]').textContent=session?active.length:'—';
    const urgent=active.filter(p=>p.priority==='urgent').length;
    const cargoJobs=active.filter(p=>['loading','unloading','refuel_tritium'].includes(p.activityType)||Boolean(p.commodity)).length;
    write('[data-carrier-coord-preview]',`${fmtQty(urgent)} urgent · ${fmtQty(cargoJobs)} cargo-related`);
    $('[data-carrier-coord-summary]')?.setAttribute('data-carrier-urgent',urgent>0?'true':'false');
    $$('[data-coord-filter]').forEach(btn=>btn.setAttribute('aria-pressed',String(btn.dataset.coordFilter===coordFilter)));
    write('[data-carrier-coord-count]',`${fmtQty(list.length)} post${list.length===1?'':'s'} shown`);
    list.forEach(p=>{
      const card=document.createElement('article'); card.className=`carrier-coord-card${p.priority==='urgent'?' carrier-coord-urgent':''}${p.official?' carrier-coord-official':''}`;
      const cargo=p.commodity||p.targetQuantity||p.remainingQuantity?`<div class="carrier-cargo-block"><span>Cargo Request</span><strong>${safe(p.commodity||'Cargo')}</strong><small>${p.targetQuantity?`Target ${fmtQty(p.targetQuantity)} t · `:''}${p.remainingQuantity>0?`${fmtQty(p.remainingQuantity)} t remaining`:'Remaining not confirmed'}</small></div>`:'';
      const current=p.currentSystem?`<div><span>Current</span><strong class="coord-system">${safe(p.currentSystem)} <button type="button" class="copy-system-btn" data-copy-current="${safe(p.currentSystem)}">⧉</button></strong><small>${safe(sourceLabel(p.locationSource))} · ${safe(timeAgo(p.locationUpdatedAt))}</small></div>`:'';
      const dest=p.destination?`<div><span>Destination</span><strong class="coord-system">${safe(p.destination)} <button type="button" class="copy-system-btn" data-copy-dest="${safe(p.destination)}">⧉</button></strong></div>`:'';
      card.innerHTML=`<div class="carrier-coord-head"><div><div class="project-badges"><span class="project-type ${p.official?'official':''}">${p.official?'Squad Movement':'Member Coordination'}</span>${p.priority==='urgent'?'<span class="coord-priority">Urgent</span>':''}<span class="project-status">${safe(label(p.status))}</span></div><p class="carrier-kicker">${safe(p.carrierCallsign)} · ${safe(p.carrierName)}</p><h3>${safe(label(p.activityType))}</h3></div>${p.canEdit?'<button class="btn btn-secondary coord-edit-btn" type="button">Edit</button>':''}</div><p class="carrier-coord-purpose">${safe(p.purpose)}</p>${cargo}<div class="carrier-coord-meta">${current}${dest}<div><span>Departure</span><strong>${safe(formatDateTime(p.departure))}</strong></div><div><span>ETA</span><strong>${safe(formatDateTime(p.eta))}</strong></div></div>${p.notes?`<p class="carrier-notes">${safe(p.notes)}</p>`:''}<small class="carrier-updated">Posted by ${safe(p.ownerName)} · updated ${safe(timeAgo(p.updatedAt))}</small>`;
      planner?.append(card,window.MongrelHaulingPlanner.carrier(p),card.querySelector('.carrier-updated'));
      card.querySelector('[data-copy-current]')?.addEventListener('click',e=>copyText(p.currentSystem,e.currentTarget));
      card.querySelector('[data-copy-dest]')?.addEventListener('click',e=>copyText(p.destination,e.currentTarget));
      card.querySelector('.coord-edit-btn')?.addEventListener('click',()=>openCoordEditor(p));
      target.appendChild(card);
    });
  }

  function manager(){return session&&['officer','site_admin'].includes(session.access);}
  function openCarrierEditor(c=null){
    editingCarrier=c;carrierDirty=false;$('[data-carrier-editor-shell]').hidden=false;document.body.classList.add('project-editor-open');
    $('[data-carrier-form-title]').textContent=c?(c.ownershipType==='squad'?'Manage Squad Carrier':'Edit Carrier'):'Register My Carrier'; $('[data-carrier-id]').value=c?.id||'';
    const callsign=$('[data-carrier-callsign]'); callsign.value=c?.callsign||''; callsign.disabled=Boolean(c);
    $('[data-carrier-name]').value=c?.name||''; $('[data-carrier-commander]').value=c?.commanderName||(session?.displayName||''); $('[data-carrier-role-edit]').value=c?.role||'General Logistics';
    $('[data-carrier-status-edit]').value=c?.status||'active'; $('[data-carrier-system]').value=c?.currentSystem||''; $('[data-carrier-services]').value=(c?.services||[]).join(', '); $('[data-carrier-notes]').value=c?.notes||'';
    const personality=$('[data-carrier-voice-personality]'); personality.value=c?.voicePersonality||(c?.official?'mongrels':'personal'); const mongrelsOption=[...personality.options].find(o=>o.value==='mongrels'); if(mongrelsOption)mongrelsOption.disabled=!manager();
    $('[data-carrier-official-wrap]').hidden=!manager()||c?.ownershipType==='squad'; $('[data-carrier-official]').value=c?.official?'true':'false'; $('[data-carrier-delete]').hidden=!c||c?.ownershipType==='squad'; $('[data-carrier-form-status]').textContent='';
  }
  function closeCarrierEditor(){if(carrierDirty&&!confirm('Discard unsaved carrier changes?'))return;$('[data-carrier-editor-shell]').hidden=true;document.body.classList.remove('project-editor-open');editingCarrier=null;carrierDirty=false;}
  async function saveCarrier(e){e.preventDefault();const status=$('[data-carrier-form-status]');status.textContent='Saving…';const body={resource:'carrier',id:$('[data-carrier-id]').value||undefined,callsign:$('[data-carrier-callsign]').value,name:$('[data-carrier-name]').value,commanderName:$('[data-carrier-commander]').value,role:$('[data-carrier-role-edit]').value,status:$('[data-carrier-status-edit]').value,currentSystem:$('[data-carrier-system]').value,services:$('[data-carrier-services]').value,notes:$('[data-carrier-notes]').value,voicePersonality:$('[data-carrier-voice-personality]').value,official:$('[data-carrier-official]').value==='true'};const {response,payload}=await apiFetch('/api/carriers',{method:editingCarrier?'PUT':'POST',headers:{'Content-Type':'application/json','X-Mongrels-Request':'carrier-coordination'},body:JSON.stringify(body)});if(!response.ok){status.textContent=errorMessage(payload.error);return;}carrierDirty=false;closeCarrierEditor();await loadRegistry();await loadCoordination();}
  async function deleteCarrier(){if(!editingCarrier||!confirm('Delete this carrier registration? Active coordination posts must be completed first.'))return;const {response,payload}=await apiFetch(`/api/carriers?resource=carrier&id=${encodeURIComponent(editingCarrier.id)}`,{method:'DELETE',headers:{'X-Mongrels-Request':'carrier-coordination'}});if(!response.ok){$('[data-carrier-form-status]').textContent=errorMessage(payload.error);return;}carrierDirty=false;closeCarrierEditor();await loadRegistry();await loadCoordination();}

  function eligibleCarriers(){return carriers.filter(c=>manager()||c.isMine);}
  function fillCoordCarrierSelect(selected=''){$('[data-coord-carrier]').innerHTML=eligibleCarriers().map(c=>`<option value="${safe(c.callsign)}">${safe(c.name)} · ${safe(c.callsign)}</option>`).join('');if(selected)$('[data-coord-carrier]').value=selected;}
  function openCoordEditor(p=null){
    const eligible=eligibleCarriers(); if(!p&&!eligible.length){alert('Register your carrier first before creating a coordination post.');return;}
    editingPost=p;coordDirty=false;$('[data-coord-editor-shell]').hidden=false;document.body.classList.add('project-editor-open');$('[data-coord-form-title]').textContent=p?'Edit Coordination Post':'New Coordination Post'; $('[data-coord-id]').value=p?.id||'';fillCoordCarrierSelect(p?.carrierCallsign||'');$('[data-coord-carrier]').disabled=Boolean(p);
    $('[data-coord-activity]').value=p?.activityType||'relocation';$('[data-coord-status]').value=p?.status||'planned';$('[data-coord-priority]').value=p?.priority||'normal';$('[data-coord-destination]').value=p?.destination||'';$('[data-coord-departure]').value=toUtcInput(p?.departure);$('[data-coord-eta]').value=toUtcInput(p?.eta);$('[data-coord-commodity]').value=p?.commodity||'';$('[data-coord-target]').value=p?.targetQuantity||'';$('[data-coord-remaining]').value=p?.remainingQuantity||'';$('[data-coord-purpose]').value=p?.purpose||'';$('[data-coord-notes]').value=p?.notes||'';$('[data-coord-official-wrap]').hidden=!manager();$('[data-coord-official]').value=p?.official?'true':'false';$('[data-coord-delete]').hidden=!p;$('[data-coord-form-status]').textContent='';
  }
  function closeCoordEditor(){if(coordDirty&&!confirm('Discard unsaved coordination changes?'))return;$('[data-coord-editor-shell]').hidden=true;document.body.classList.remove('project-editor-open');editingPost=null;coordDirty=false;}
  async function saveCoord(e){e.preventDefault();const status=$('[data-coord-form-status]');status.textContent='Saving…';const body={resource:'coordination',id:$('[data-coord-id]').value||undefined,carrierCallsign:$('[data-coord-carrier]').value,activityType:$('[data-coord-activity]').value,status:$('[data-coord-status]').value,priority:$('[data-coord-priority]').value,destination:$('[data-coord-destination]').value,departure:$('[data-coord-departure]').value,eta:$('[data-coord-eta]').value,commodity:$('[data-coord-commodity]').value,targetQuantity:Number($('[data-coord-target]').value)||0,remainingQuantity:Number($('[data-coord-remaining]').value)||0,purpose:$('[data-coord-purpose]').value,notes:$('[data-coord-notes]').value,official:$('[data-coord-official]').value==='true'};const {response,payload}=await apiFetch('/api/carriers',{method:editingPost?'PUT':'POST',headers:{'Content-Type':'application/json','X-Mongrels-Request':'carrier-coordination'},body:JSON.stringify(body)});if(!response.ok){status.textContent=errorMessage(payload.error);return;}coordDirty=false;closeCoordEditor();await loadCoordination();}
  async function deleteCoord(){if(!editingPost||!confirm('Delete this coordination post?'))return;const {response,payload}=await apiFetch(`/api/carriers?resource=coordination&id=${encodeURIComponent(editingPost.id)}`,{method:'DELETE',headers:{'X-Mongrels-Request':'carrier-coordination'}});if(!response.ok){$('[data-coord-form-status]').textContent=errorMessage(payload.error);return;}coordDirty=false;closeCoordEditor();await loadCoordination();}

  function errorMessage(code){return ({invalid_callsign:'Use a callsign in the format ABC-123.',callsign_already_registered:'That carrier callsign is already registered.',carrier_has_active_coordination:'Complete or remove this carrier’s active coordination posts first.',not_carrier_owner:'You can only manage your own personal carrier dialogue.',not_post_owner:'You can only edit your own coordination posts.',carrier_not_registered:'Register the carrier before posting coordination.',carrier_storage_not_configured:'Carrier storage is not connected yet.',squad_carrier_protected:'The official squad carrier is a protected squad asset and cannot be deleted.',shared_dialogue_admin_required:'Only Site Admin can edit the Squadron Shared Pool.',carrier_not_found_or_not_owned:'That carrier is not available in your dialogue manager.',member_access_required:'Mongrel member access is required.'}[code]||code||'Unable to save changes.');}



  function dialogueAdmin(){return session?.access==='site_admin';}
  function dialogueAvailable(){return Boolean(session&&(dialogueAdmin()||carriers.some(c=>c.isMine&&(c.ownershipType||'personal')==='personal')));}
  function currentDialogueCarrierRow(){const id=currentDialogueCarrierId();return dialogueCarrierRows.find(row=>row.id===id)||null;}
  function dialogueEditable(){return currentDialogueCarrierId()===SHARED_DIALOGUE_ID?dialogueCanManageShared:Boolean(currentDialogueCarrierRow()?.canEditDialogue);}
  function dialogueCategoryLabel(value){
    const option=[...($('[data-dialogue-category]')?.options||[])].find(item=>item.value===value);
    return option?.textContent||label(value);
  }
  function dialogueAudienceLabel(value){
    const option=[...($('[data-dialogue-audience]')?.options||[])].find(item=>item.value===value);
    return option?.textContent||label(value);
  }
  function currentDialogueCarrierId(){return $('[data-dialogue-carrier]')?.value||'';}
  function currentDialogueProfile(){
    const id=currentDialogueCarrierId();
    return dialogueProfiles[id]||{carrierId:id,settings:{sharedEnabled:true,ambientEnabled:true,hangarMinSeconds:120,hangarMaxSeconds:240,concourseMinSeconds:90,concourseMaxSeconds:210},lines:[]};
  }
  function resetDialogueEditor(){
    dialogueEditingId='';
    $('[data-dialogue-line-id]').value='';
    $('[data-dialogue-text]').value='';
    $('[data-dialogue-rarity]').value='common';
    $('[data-dialogue-enabled]').value='true';
    $('[data-dialogue-status]').textContent='';
  }
  const PUBLISHED_CUE_LABELS={
    'docking.requested':'Docking request','docking.granted':'Docking granted',
    'docking.docked':'Welcome aboard','docking.undocked':'Departure',
    'carrier.jump_request':'Jump scheduled','carrier.countdown_10':'10-minute countdown',
    'carrier.countdown_5':'5-minute countdown','carrier.jump_cancelled':'Jump cancelled',
    'carrier.jump':'Jump complete','carrier.cooldown_ready':'Cooldown ready',
  };
  const PUBLISHED_CUE_DEFAULTS={
    'docking.requested':[7,10,20,false],'docking.granted':[5,7,20,true],
    'docking.docked':[3,5,20,true],'docking.undocked':[4,6,20,true],
    'carrier.jump_request':[3,5,30,true],'carrier.countdown_10':[0,0,30,true],
    'carrier.countdown_5':[0,0,30,true],'carrier.jump_cancelled':[2,3,30,true],
    'carrier.jump':[8,11,30,true],'carrier.cooldown_ready':[0,0,30,true],
  };
  function hydratePublishedVoice(){
    const settings=currentDialogueProfile().voicePreferences||{};
    const roles=settings.roles||{};
    for(const role of ['announcement','atc']){
      const identity=roles[role]||{};
      $('[data-publish-'+role+'-provider]').value=identity.voiceProvider||'system';
      $('[data-publish-'+role+'-id]').value=identity.voiceId||'';
    }
    const concourse=$('[data-published-concourse-grid]');
    concourse.replaceChildren();
    for(let i=0;i<4;i++){
      const slot=(settings.concourseVoices||[])[i]||{};
      const wrapper=document.createElement('div');
      wrapper.className='carrier-dialogue-published-slot';
      const index=i+1;
      wrapper.innerHTML='<label><span>Concourse voice '+index+'</span><select data-concourse-provider="'+i+'">'+
        '<option value="system">Windows Legacy</option><option value="winrt">Windows Modern</option><option value="kokoro">Kokoro</option></select></label>'+
        '<label><span>Installed voice ID</span><input maxlength="300" data-concourse-id="'+i+'" placeholder="Optional voice ID"></label>'+
        '<label><span>Enabled</span><select data-concourse-enabled="'+i+'"><option value="true">Yes</option><option value="false">No</option></select></label>';
      concourse.appendChild(wrapper);
      wrapper.querySelector('[data-concourse-provider]').value=slot.voiceProvider||'system';
      wrapper.querySelector('[data-concourse-id]').value=slot.voiceId||'';
      wrapper.querySelector('[data-concourse-enabled]').value=slot.enabled===false||(!settings.concourseVoices?.length&&i>0)?'false':'true';
    }
    const grid=$('[data-published-cue-grid]');
    grid.replaceChildren();
    for(const [cue,label] of Object.entries(PUBLISHED_CUE_LABELS)){
      const cfg=(settings.cues||{})[cue]||{};
      const defaults=PUBLISHED_CUE_DEFAULTS[cue];
      const card=document.createElement('div');card.className='carrier-dialogue-published-cue';
      card.dataset.publishCue=cue;
      card.innerHTML='<strong>'+safe(label)+'</strong><div class="carrier-dialogue-timing-grid">'+
        '<label><span>Enabled</span><select data-publish-enabled><option value="true">Yes</option><option value="false">No</option></select></label>'+
        '<label><span>Min delay (s)</span><input data-publish-min type="number" min="0" max="60" step="0.5"></label>'+
        '<label><span>Max delay (s)</span><input data-publish-max type="number" min="0" max="60" step="0.5"></label>'+
        '<label><span>Cooldown (s)</span><input data-publish-cooldown type="number" min="0" max="300" step="0.5"></label>'+
        (cue==='carrier.cooldown_ready'?'<label><span>Ready after jump (s)</span><input data-publish-offset type="number" min="0" max="900" step="1"></label>':'')+
        '</div>';
      grid.appendChild(card);
      card.querySelector('[data-publish-enabled]').value=String(cfg.enabled??defaults[3]);
      card.querySelector('[data-publish-min]').value=String(cfg.minDelay??defaults[0]);
      card.querySelector('[data-publish-max]').value=String(cfg.maxDelay??defaults[1]);
      card.querySelector('[data-publish-cooldown]').value=String(cfg.cooldown??defaults[2]);
      if(cue==='carrier.cooldown_ready')card.querySelector('[data-publish-offset]').value=String(cfg.offsetSeconds??180);
    }
    $('[data-dialogue-publish-voice]').disabled=!dialogueEditable()||currentDialogueCarrierId()===SHARED_DIALOGUE_ID;
  }
  async function publishCarrierVoice(){
    if(!dialogueEditable()||currentDialogueCarrierId()===SHARED_DIALOGUE_ID)return;
    const status=$('[data-dialogue-footer-status]');
    const roles={};
    for(const role of ['announcement','atc']){
      roles[role]={voiceProvider:$('[data-publish-'+role+'-provider]').value,voiceId:$('[data-publish-'+role+'-id]').value.trim()};
    }
    const concourseVoices=[];
    for(let i=0;i<4;i++)concourseVoices.push({
      voiceProvider:$('[data-concourse-provider="'+i+'"]').value,
      voiceId:$('[data-concourse-id="'+i+'"]').value.trim(),
      enabled:$('[data-concourse-enabled="'+i+'"]').value==='true',
    });
    const cues={};
    for(const item of document.querySelectorAll('[data-publish-cue]')){
      const cue=item.dataset.publishCue;
      cues[cue]={enabled:item.querySelector('[data-publish-enabled]').value==='true',
        minDelay:Number(item.querySelector('[data-publish-min]').value),
        maxDelay:Number(item.querySelector('[data-publish-max]').value),
        cooldown:Number(item.querySelector('[data-publish-cooldown]').value)};
      const offset=item.querySelector('[data-publish-offset]');
      if(offset)cues[cue].offsetSeconds=Number(offset.value);
    }
    status.textContent='Publishing carrier voice preferences…';
    try{
      await dialogueMutation({action:'publish_voice',carrierId:currentDialogueCarrierId(),
        voicePreferences:{roles,concourseVoices,cues}});
      hydratePublishedVoice();
      status.textContent='Carrier voice profile published for visiting HUDs.';
    }catch(error){status.textContent=error.message||'Voice profile publish failed.';}
  }
  function hydrateDialogueSettings(){
    const shared=currentDialogueCarrierId()===SHARED_DIALOGUE_ID;
    const settings=currentDialogueProfile().settings||{};
    $('[data-dialogue-shared-enabled]').value=settings.sharedEnabled===false?'false':'true';
    $('[data-dialogue-hangar-min]').value=settings.hangarMinSeconds??120;
    $('[data-dialogue-hangar-max]').value=settings.hangarMaxSeconds??240;
    $('[data-dialogue-concourse-min]').value=settings.concourseMinSeconds??90;
    $('[data-dialogue-concourse-max]').value=settings.concourseMaxSeconds??210;
    $('[data-dialogue-ambient-enabled]').value=settings.ambientEnabled===false?'false':'true';
    const settingsBox=$('[data-dialogue-carrier-settings]');
    if(settingsBox)settingsBox.hidden=shared;
    syncDialoguePermissions();
    hydratePublishedVoice();
  }
  function syncDialoguePermissions(){
    const editable=dialogueEditable();
    for(const selector of ['[data-dialogue-text]','[data-dialogue-rarity]','[data-dialogue-enabled]','[data-dialogue-new]','[data-dialogue-save]']){
      const el=$(selector); if(el)el.disabled=!editable;
    }
    const settingsEditable=editable&&currentDialogueCarrierId()!==SHARED_DIALOGUE_ID;
    for(const selector of ['[data-dialogue-shared-enabled]','[data-dialogue-hangar-min]','[data-dialogue-hangar-max]','[data-dialogue-concourse-min]','[data-dialogue-concourse-max]','[data-dialogue-ambient-enabled]','[data-dialogue-save-settings]']){
      const el=$(selector); if(el)el.disabled=!settingsEditable;
    }
  }
  function renderDialogueLines(){
    const target=$('[data-dialogue-list]'); if(!target)return;
    const profile=currentDialogueProfile();
    const category=$('[data-dialogue-category]').value;
    const audience=$('[data-dialogue-audience]').value;
    const view=$('[data-dialogue-view]')?.value||'pool';
    const allRows=Array.isArray(profile.lines)?profile.lines:[];
    const rows=(view==='all'?allRows:allRows.filter(row=>row.category===category&&row.audience===audience))
      .slice()
      .sort((a,b)=>String(a.category||'').localeCompare(String(b.category||''))||String(a.audience||'').localeCompare(String(b.audience||''))||String(a.text||'').localeCompare(String(b.text||'')));
    $('[data-dialogue-count]').textContent=`${rows.length} line${rows.length===1?'':'s'}`;
    const poolName=currentDialogueCarrierId()===SHARED_DIALOGUE_ID?'Squadron Shared Pool':'Private Carrier Pool';
    $('[data-dialogue-pool-label]').textContent=view==='all'?`All lines · ${poolName}`:`${dialogueCategoryLabel(category)} · ${dialogueAudienceLabel(audience)} · ${poolName}`;
    target.replaceChildren();
    if(!rows.length){
      const empty=document.createElement('div'); empty.className='carrier-dialogue-empty'; empty.textContent='No lines in this pool yet.';
      target.appendChild(empty); return;
    }
    rows.forEach(row=>{
      const card=document.createElement('article'); card.className='carrier-dialogue-row'+(row.enabled===false?' is-disabled':'');
      const scopeBadges=view==='all'?'<span>'+safe(dialogueCategoryLabel(row.category))+'</span><span>'+safe(dialogueAudienceLabel(row.audience))+'</span>':'';
      const actions=dialogueEditable()?'<div class="carrier-dialogue-row-actions"><button class="btn btn-secondary" type="button" data-dialogue-edit-line>Edit</button><button class="btn btn-secondary" type="button" data-dialogue-delete-line>Delete</button></div>':'';
      card.innerHTML=`<div class="carrier-dialogue-row-main"><div class="carrier-dialogue-badges">${scopeBadges}<span>${safe(label(row.rarity))}</span><span>${row.enabled===false?'Disabled':'Enabled'}</span></div><p>${safe(row.text)}</p></div>${actions}`;
      card.querySelector('[data-dialogue-edit-line]')?.addEventListener('click',()=>{
        dialogueEditingId=row.id;
        $('[data-dialogue-line-id]').value=row.id;
        $('[data-dialogue-text]').value=row.text;
        $('[data-dialogue-rarity]').value=row.rarity||'common';
        $('[data-dialogue-enabled]').value=row.enabled===false?'false':'true';
        $('[data-dialogue-status]').textContent='Editing existing line';
        $('[data-dialogue-text]').focus();
      });
      card.querySelector('[data-dialogue-delete-line]')?.addEventListener('click',()=>deleteDialogueLine(row));
      target.appendChild(card);
    });
  }
  async function loadDialogueLibrary(){
    if(!dialogueAvailable())return false;
    const {response,payload}=await apiFetch('/api/carriers/dialogue');
    if(!response.ok){
      $('[data-dialogue-footer-status]').textContent=errorMessage(payload.error);
      return false;
    }
    dialogueCanManageShared=payload.canManageShared===true;
    dialogueProfiles=payload.profiles&&typeof payload.profiles==='object'?payload.profiles:{};
    if(payload.sharedProfile)dialogueProfiles[SHARED_DIALOGUE_ID]=payload.sharedProfile;
    dialogueCarrierRows=Array.isArray(payload.carriers)?payload.carriers:[];
    const select=$('[data-dialogue-carrier]');
    const prior=select.value;
    select.innerHTML=`<option value="${SHARED_DIALOGUE_ID}">Squadron Shared Pool${dialogueCanManageShared?' · Admin':' · Read only'}</option>`+
      dialogueCarrierRows.map(row=>`<option value="${safe(row.id)}">${safe(row.name)} · ${safe(row.callsign)}</option>`).join('');
    const validIds=new Set([SHARED_DIALOGUE_ID,...dialogueCarrierRows.map(row=>row.id)]);
    if(prior&&validIds.has(prior))select.value=prior;
    else if(dialogueCarrierRows.length)select.value=dialogueCarrierRows[0].id;
    hydrateDialogueSettings();
    renderDialogueLines();
    $('[data-dialogue-footer-status]').textContent=payload.updatedAt?`Dialogue library updated ${timeAgo(payload.updatedAt)}`:'Dialogue library ready';
    return true;
  }
  async function openDialogueManager(){
    if(!dialogueAvailable())return;
    $('[data-dialogue-editor-shell]').hidden=false; document.body.classList.add('project-editor-open');
    resetDialogueEditor();
    await loadDialogueLibrary();
  }
  function closeDialogueManager(){
    $('[data-dialogue-editor-shell]').hidden=true; document.body.classList.remove('project-editor-open'); resetDialogueEditor();
  }
  async function dialogueMutation(body){
    const {response,payload}=await apiFetch('/api/carriers/dialogue',{method:'POST',headers:{'Content-Type':'application/json','X-Mongrels-Request':'carrier-dialogue'},body:JSON.stringify(body)});
    if(!response.ok)throw new Error(errorMessage(payload.error));
    if(payload.profile)dialogueProfiles[payload.profile.carrierId]=payload.profile;
    if(payload.sharedProfile)dialogueProfiles[SHARED_DIALOGUE_ID]=payload.sharedProfile;
    dialogueCanManageShared=payload.canManageShared===true||dialogueCanManageShared;
    return payload;
  }
  async function saveDialogueLine(){
    const status=$('[data-dialogue-status]');
    if(!dialogueEditable()){status.textContent='This pool is read only for your account.';return;}
    status.textContent='Saving…';
    const text=$('[data-dialogue-text]').value.trim();
    if(!text){status.textContent='Enter a dialogue line first.';return;}
    try{
      const id=dialogueEditingId||crypto.randomUUID();
      await dialogueMutation({
        action:'upsert_line',carrierId:currentDialogueCarrierId(),
        line:{id,category:$('[data-dialogue-category]').value,audience:$('[data-dialogue-audience]').value,rarity:$('[data-dialogue-rarity]').value,enabled:$('[data-dialogue-enabled]').value==='true',text}
      });
      resetDialogueEditor(); renderDialogueLines(); hydrateDialogueSettings();
      status.textContent=currentDialogueCarrierId()===SHARED_DIALOGUE_ID?'Saved to Squadron Shared Pool.':'Saved to this carrier’s private pool.';
    }catch(error){status.textContent=error.message||'Save failed.';}
  }
  async function deleteDialogueLine(row){
    if(!dialogueEditable())return;
    if(!confirm(currentDialogueCarrierId()===SHARED_DIALOGUE_ID?'Delete this shared squad line?':'Delete this carrier-only dialogue line?'))return;
    try{
      await dialogueMutation({action:'delete_line',carrierId:currentDialogueCarrierId(),lineId:row.id});
      if(dialogueEditingId===row.id)resetDialogueEditor();
      renderDialogueLines();
    }catch(error){$('[data-dialogue-status]').textContent=error.message||'Delete failed.';}
  }
  async function saveDialogueSettings(){
    const status=$('[data-dialogue-footer-status]');
    if(!dialogueEditable()||currentDialogueCarrierId()===SHARED_DIALOGUE_ID){status.textContent='Select a carrier you can manage.';return;}
    status.textContent='Saving carrier voice settings…';
    try{
      await dialogueMutation({
        action:'settings',carrierId:currentDialogueCarrierId(),
        settings:{
          sharedEnabled:$('[data-dialogue-shared-enabled]').value==='true',
          ambientEnabled:$('[data-dialogue-ambient-enabled]').value==='true',
          hangarMinSeconds:Number($('[data-dialogue-hangar-min]').value),
          hangarMaxSeconds:Number($('[data-dialogue-hangar-max]').value),
          concourseMinSeconds:Number($('[data-dialogue-concourse-min]').value),
          concourseMaxSeconds:Number($('[data-dialogue-concourse-max]').value),
        }
      });
      hydrateDialogueSettings(); status.textContent='Carrier voice settings saved.';
    }catch(error){status.textContent=error.message||'Timing save failed.';}
  }

  function renderMemberFilter() {
    document.querySelector('[data-carrier-member-filter]')?.remove();
    if (!memberFilter) return;
    const section = document.querySelector('#carrier-directory .container');
    const head = section?.querySelector('.carrier-section-head');
    if (!section || !head) return;
    const banner = document.createElement('div');
    banner.className = 'member-filter-banner';
    banner.dataset.carrierMemberFilter = '';
    banner.innerHTML = `<div><span>Member View</span><strong>${safe(memberFilter.name)}</strong><small>Showing registered carriers owned by this CMDR.</small></div><a class="btn btn-ghost" href="../carriers/#carrier-directory">Show Everyone</a>`;
    section.insertBefore(banner, head);
  }

  function registryPresentation(state){
    if(workspace)workspace.dataset.carrierRegistryState=state;
    const ready=state==='ready',approved=ready&&Boolean(session);
    write('[data-carrier-registry-status]',ready?'Registry loaded · location ages vary':state==='loading'?'Loading carrier registry…':'Registry unavailable');
    if(!ready){
      write('[data-carrier-count]','—');write('[data-carrier-located]','—');write('[data-carrier-mine]','—');
      write('[data-carrier-directory-status]',state==='loading'?'Loading registry…':'Carrier registry unavailable. Refresh the page to retry.');
      show('[data-squad-carrier-section]',false);show('[data-carrier-flagship-preview]',false);
      $$('[data-carrier-squad-jump]').forEach(link=>link.hidden=true);
      show('[data-carrier-empty]',false);
    }
    show('[data-carrier-register]',approved);
    show('[data-carrier-owner-wrap]',approved);
    show('[data-dialogue-manage]',approved&&dialogueAvailable());
    show('[data-carrier-dialogue-note]',approved&&!dialogueAvailable());
    show('[data-carrier-management-tools]',approved);
    show('[data-carrier-management-gate]',ready&&!approved);
    show('[data-carrier-management-status]',!ready);
    write('[data-carrier-management-status]',state==='loading'?'Checking carrier access…':'Registry unavailable. Carrier ownership cannot be confirmed. Refresh to retry.');
    write('[data-carrier-manage-preview]',state==='error'?'Registry unavailable; ownership cannot be confirmed.':!ready?'Checking carrier access…':approved?'Registration, owner controls and HUD voice profiles.':'Available to approved squadron members.');
    write('[data-carrier-scope]',memberParam&&session?'Carriers in filtered registry':'Registered carriers');
  }
  function coordinationPresentation(state){
    if(workspace)workspace.dataset.carrierCoordState=state;
    const ready=state==='ready';
    show('[data-coord-board]',ready);
    show('[data-coord-signed-out]',state==='restricted');
    show('[data-coord-feed-status]',state==='loading'||state==='error');
    write('[data-coord-feed-status]',state==='loading'?'Loading member coordination…':'Coordination service unavailable. Refresh the page to retry.');
    const eligible=ready&&(!workspace||workspace.dataset.carrierRegistryState==='ready')&&eligibleCarriers().length>0;
    show('[data-coord-create]',eligible);
    show('[data-coord-create-note]',ready&&!eligible);
    if(ready&&!eligible)write('[data-coord-create-note-text]',workspace?.dataset.carrierRegistryState==='error'?'Registry unavailable; ownership cannot be confirmed.':'No eligible carriers in this registry. Register or review your carriers.');
    if(!ready){
      write('[data-carrier-coordination]','—');
      write('[data-carrier-coord-preview]',state==='restricted'?'Private member board.':state==='error'?'Coordination unavailable.':'Checking member coordination…');
      $('[data-carrier-coord-summary]')?.removeAttribute('data-carrier-urgent');
    }
    planner?.setAvailable(ready);
  }
  async function loadRegistry(){
    registryPresentation('loading');
    try{
      const memberQuery=memberParam?`&member=${encodeURIComponent(memberParam)}`:'';
      const {response,payload}=await apiFetch(`/api/carriers?resource=registry${memberQuery}`);
      if(!response.ok||!Array.isArray(payload.carriers)){registryPresentation('error');return;}
      if(Object.hasOwn(payload,'viewer')){session=payload.viewer;accessKnown=true;}
      carriers=payload.carriers;memberFilter=payload.memberFilter||null;
      const ownerField=$('[data-carrier-owner-filter]');
      const requestedOwner=new URLSearchParams(location.search).get('ownership');
      if(ownerField&&!window.__carrierOwnerFilterHandled){
        window.__carrierOwnerFilterHandled=true;
        if(session&&!memberParam&&['mine','editable'].includes(requestedOwner))ownerField.value=requestedOwner;
      }
      registryPresentation('ready');
      renderMemberFilter();hydrateRoleFilter();renderRegistry();
      if(memberParam&&memberFilter&&!window.__memberCarrierAnchorHandled){window.__memberCarrierAnchorHandled=true;requestAnimationFrame(()=>document.getElementById('carrier-directory')?.scrollIntoView({block:'start'}));}
    }catch(error){console.error('Carrier registry failed to load',error);registryPresentation('error');}
  }
  async function loadCoordination(){
    coordinationPresentation('loading');
    if(!session){coordinationPresentation(accessKnown?'restricted':'error');return;}
    try{
      const {response,payload}=await apiFetch('/api/carriers?resource=coordination');
      if(response.status===401||response.status===403){coordinationPresentation('restricted');return;}
      if(!response.ok||!Array.isArray(payload.posts)){coordinationPresentation('error');return;}
      posts=payload.posts;coordinationPresentation('ready');renderCoordination();
    }catch(error){console.error('Carrier coordination failed to load',error);coordinationPresentation('error');}
  }

  $('[data-carrier-search]')?.addEventListener('input',renderRegistry);$('[data-carrier-role]')?.addEventListener('change',renderRegistry);$('[data-carrier-status]')?.addEventListener('change',renderRegistry);$('[data-carrier-owner-filter]')?.addEventListener('change',renderRegistry);
  $('[data-carrier-register]')?.addEventListener('click',()=>openCarrierEditor());$$('[data-carrier-cancel]').forEach(x=>x.addEventListener('click',closeCarrierEditor));$('[data-carrier-form]')?.addEventListener('submit',saveCarrier);$('[data-carrier-form]')?.addEventListener('input',()=>carrierDirty=true);$('[data-carrier-delete]')?.addEventListener('click',deleteCarrier);
  $('[data-coord-create]')?.addEventListener('click',()=>openCoordEditor());$$('[data-coord-cancel]').forEach(x=>x.addEventListener('click',closeCoordEditor));$('[data-coord-form]')?.addEventListener('submit',saveCoord);$('[data-coord-form]')?.addEventListener('input',()=>coordDirty=true);$('[data-coord-delete]')?.addEventListener('click',deleteCoord);
  $('[data-dialogue-manage]')?.addEventListener('click',openDialogueManager);
  $('[data-dialogue-publish-voice]')?.addEventListener('click',publishCarrierVoice);$$('[data-dialogue-cancel]').forEach(x=>x.addEventListener('click',closeDialogueManager));$('[data-dialogue-new]')?.addEventListener('click',resetDialogueEditor);$('[data-dialogue-save]')?.addEventListener('click',saveDialogueLine);$('[data-dialogue-save-settings]')?.addEventListener('click',saveDialogueSettings);
  $('[data-dialogue-carrier]')?.addEventListener('change',()=>{resetDialogueEditor();hydrateDialogueSettings();renderDialogueLines();});$('[data-dialogue-category]')?.addEventListener('change',()=>{resetDialogueEditor();renderDialogueLines();});$('[data-dialogue-audience]')?.addEventListener('change',()=>{resetDialogueEditor();renderDialogueLines();});$('[data-dialogue-view]')?.addEventListener('change',renderDialogueLines);
  $$('[data-coord-filter]').forEach(btn=>btn.addEventListener('click',()=>{$$('[data-coord-filter]').forEach(x=>x.classList.remove('active'));btn.classList.add('active');coordFilter=btn.dataset.coordFilter;renderCoordination();}));
  window.addEventListener('beforeunload',e=>{if(carrierDirty||coordDirty){e.preventDefault();e.returnValue='';}});

  (async()=>{try{const auth=await apiFetch('/api/auth/session');if(auth.response.ok&&typeof auth.payload.authenticated==='boolean'){accessKnown=true;if(auth.payload.authenticated&&['member','officer','site_admin'].includes(auth.payload.access))session=auth.payload;}}catch(e){console.error('Carrier session check unavailable',e);}await loadRegistry();await loadCoordination();})();
})();
