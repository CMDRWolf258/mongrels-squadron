(() => {
  const gate=document.querySelector('[data-escort-gate]');
  const gateStatus=document.querySelector('[data-escort-gate-status]');
  const app=document.querySelector('[data-escort-app]');
  const form=document.querySelector('[data-escort-form]');
  const formStatus=document.querySelector('[data-escort-form-status]');
  const submit=document.querySelector('[data-escort-submit]');
  const board=document.querySelector('[data-escort-board]');
  const empty=document.querySelector('[data-escort-empty]');
  const discordState=document.querySelector('[data-escort-discord-state]');
  const discordTitle=document.querySelector('[data-escort-discord-title]');
  const discordCopy=document.querySelector('[data-escort-discord-copy]');
  const filters=[...document.querySelectorAll('[data-escort-filter]')];
  const refresh=document.querySelector('[data-escort-refresh]');
  const refreshStatus=document.querySelector('[data-escort-refresh-status]');
  const count=document.querySelector('[data-escort-view-count]');
  const emptyTitle=document.querySelector('[data-escort-empty-title]');
  const emptyCopy=document.querySelector('[data-escort-empty-copy]');

  let state={items:[],viewer:null,discord:{},filter:'open'};
  let busy=false;

  const esc=value=>String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const urgencyLabel=value=>({routine:'Routine',priority:'Priority',immediate:'Immediate'})[value]||'Routine';
  const statusLabel=value=>({open:'Open',complete:'Complete',cancelled:'Cancelled'})[value]||value;

  async function api(method='GET',body=null){
    const response=await fetch('/api/combat-escort'+(method==='GET'?'?_='+Date.now():''),
      {
        method,
        credentials:'same-origin',
        cache:'no-store',
        headers:{
          Accept:'application/json',
          ...(body?{'Content-Type':'application/json','X-Mongrels-Request':'mongrels-combat-escort'}:{}),
        },
        ...(body?{body:JSON.stringify(body)}:{}),
      }
    );
    const data=await response.json().catch(()=>({}));
    if(!response.ok)throw Object.assign(new Error(data.error||'escort_request_failed'),{status:response.status,data});
    return data;
  }

  function setFormStatus(message='',tone=''){
    formStatus.textContent=message;
    formStatus.dataset.tone=tone;
  }

  function renderDiscord(){
    if(!discordState)return;
    if(state.discord?.configured){
      discordState.dataset.tone='ok';
      discordTitle.textContent='Escort Discord integration ready';
      discordCopy.textContent='New requests and responder changes will update the live Discord card.';
    }else{
      discordState.dataset.tone='warning';
      discordTitle.textContent='Website board active';
      discordCopy.textContent='Discord delivery is not configured yet; website requests will still save normally.';
    }
  }

  function actionButton(label,action,extra=''){
    return '<button class="btn '+extra+'" type="button" data-escort-action="'+action+'">'+label+'</button>';
  }

  function renderCard(item){
    const responders=item.responses||{available:[],onMyWay:[],total:0,current:''};
    const responderHtml=[
      ...responders.onMyWay.map(name=>'<span class="escort-response-chip on-my-way">🚀 '+esc(name)+'</span>'),
      ...responders.available.map(name=>'<span class="escort-response-chip">🛡️ '+esc(name)+'</span>'),
    ].join('')||'<span class="escort-response-chip">No escorts checked in yet</span>';

    let actions='';
    if(item.status==='open'){
      if(!item.isMine){
        actions+=actionButton('🛡️ I Can Help','available',responders.current==='available'?'btn-primary':'btn-ghost');
        actions+=actionButton('🚀 On My Way','on_my_way',responders.current==='on_my_way'?'btn-primary':'btn-ghost');
        if(responders.current)actions+=actionButton('↩️ Stand Down','withdraw','btn-ghost');
      }
      if(item.canManage){
        actions+=actionButton('✓ Complete','complete','btn-secondary');
        actions+=actionButton('Cancel','cancel','btn-ghost');
      }
    }

    return '<article class="escort-card" id="request-'+esc(item.id)+'" data-request-id="'+esc(item.id)+'" data-status="'+esc(item.status)+'" data-urgency="'+esc(item.urgency)+'">'+
      '<div class="escort-card-head"><div><span class="escort-requester">Requested by '+esc(item.ownerName)+'</span><h3>'+esc(item.title)+'</h3></div>'+
      '<div class="escort-card-meta"><span class="escort-badge status-'+esc(item.status)+'">'+esc(statusLabel(item.status))+'</span><span class="escort-badge urgency-'+esc(item.urgency)+'">'+esc(urgencyLabel(item.urgency))+'</span></div></div>'+
      '<div class="escort-detail-grid">'+
        '<div class="escort-detail"><span>System</span><strong>'+esc(item.system)+'</strong></div>'+
        '<div class="escort-detail"><span>Timing</span><strong>'+esc(item.timing)+'</strong></div>'+
        '<div class="escort-detail"><span>Destination / Area</span><strong>'+esc(item.destination||'—')+'</strong></div>'+
      '</div>'+
      '<p class="escort-objective"><strong>Objective:</strong> '+esc(item.objective)+'</p>'+
      (item.notes?'<p class="escort-notes">'+esc(item.notes)+'</p>':'')+
      '<div class="escort-responders"><strong>Escort Response</strong><div class="escort-response-row">'+responderHtml+'</div></div>'+
      (actions?'<div class="escort-card-actions">'+actions+'<span class="escort-card-status" data-escort-card-status></span></div>':'')+
    '</article>';
  }

  function visibleItems(){
    const urgency={immediate:0,priority:1,routine:2};
    return state.items.filter(item=>{
      if(state.filter==='all')return true;
      if(item.status!=='open')return false;
      if(state.filter==='mine')return item.isMine===true;
      if(state.filter==='responding')return item.isMine!==true&&['available','on_my_way'].includes(item.responses?.current);
      return true;
    }).sort((a,b)=>{
      const open=Number(b.status==='open')-Number(a.status==='open');
      if(open)return open;
      if(a.status==='open'){
        const rank=(urgency[a.urgency]??3)-(urgency[b.urgency]??3);
        if(rank)return rank;
      }
      return (Date.parse(b.updatedAt)||0)-(Date.parse(a.updatedAt)||0);
    });
  }

  function setFilter(value){
    state.filter=value;
    filters.forEach(button=>{
      const selected=button.dataset.escortFilter===value;
      button.classList.toggle('is-active',selected);
      button.setAttribute('aria-pressed',String(selected));
    });
  }

  function setBusy(value){
    busy=value;
    refresh.disabled=busy;
    submit.disabled=busy;
    board.querySelectorAll('[data-escort-action]').forEach(button=>button.disabled=busy);
  }

  function render(){
    const items=visibleItems();
    board.innerHTML=items.map(renderCard).join('');
    empty.hidden=items.length>0;
    count.textContent=items.length+(items.length===1?' request':' requests');
    const messages={
      responding:['No open escort responses.','Use Open to find another Mongrel’s call for support.'],
      mine:['No open requests of your own.','Use Request Escort if you need support.'],
      all:['No escort requests here.','When a Mongrel calls for support, it will appear here.'],
      open:['No open escort requests.','When a Mongrel calls for support, it will appear here.'],
    };
    [emptyTitle.textContent,emptyCopy.textContent]=messages[state.filter]||messages.open;
    board.querySelectorAll('[data-escort-action]').forEach(button=>{
      button.addEventListener('click',onAction);
      button.disabled=busy;
    });
  }

  async function onAction(event){
    const button=event.currentTarget;
    const card=button.closest('[data-request-id]');
    const id=card?.dataset.requestId;
    const action=button.dataset.escortAction;
    const cardStatus=card?.querySelector('[data-escort-card-status]');
    if(!id||!action||busy)return;

    if((action==='complete'||action==='cancel')&&!confirm(action==='complete'?'Mark this escort request complete?':'Cancel this escort request?'))return;
    setBusy(true);
    if(cardStatus)cardStatus.textContent='Updating…';
    try{
      const body={id};
      if(['available','on_my_way','withdraw'].includes(action)){body.action='respond';body.state=action;}
      else body.action=action;
      const data=await api('PUT',body);
      const index=state.items.findIndex(item=>item.id===id);
      if(index>=0)state.items[index]=data.item;
      render();
    }catch(error){
      if(cardStatus)cardStatus.textContent=messageFor(error);
    }finally{
      setBusy(false);
    }
  }

  function messageFor(error){
    const code=error?.data?.error||error?.message||'';
    const map={
      system_required:'System is required.',
      objective_required:'Objective is required.',
      requester_cannot_respond:'You created this request, so you do not need to volunteer as your own escort.',
      escort_request_closed:'That request is already closed.',
      escort_request_manage_required:'Only the requester or leadership can close this request.',
      request_validation_failed:'Secure request validation failed. Reload the page and try again.',
    };
    return map[code]||'Could not update the escort request.';
  }

  async function createRequest(event){
    event.preventDefault();
    if(busy)return;
    const fd=new FormData(form);
    const payload={
      title:fd.get('title'),
      system:fd.get('system'),
      destination:fd.get('destination'),
      timing:fd.get('timing'),
      urgency:fd.get('urgency'),
      objective:fd.get('objective'),
      notes:fd.get('notes'),
    };
    setBusy(true);
    setFormStatus('Posting escort request…');
    try{
      const data=await api('POST',payload);
      state.items=[data.item,...state.items.filter(item=>item.id!==data.item.id)];
      form.reset();
      form.elements.timing.value='As soon as available';
      form.elements.urgency.value='routine';
      setFilter('open');
      render();
      const launcherWarning=data.discord?.launcher?.error||'';
      if(data.discord?.ok===false){
        setFormStatus('Request posted. Discord delivery needs attention, but the website request is live.','error');
      }else if(launcherWarning){
        setFormStatus('Escort request posted. '+launcherWarning,'error');
      }else{
        setFormStatus('Escort request posted.','ok');
      }
    }catch(error){
      setFormStatus(messageFor(error),'error');
    }finally{
      setBusy(false);
    }
  }

  async function load({manual=false}={}){
    if(busy)return;
    setBusy(true);
    if(manual){
      refreshStatus.hidden=false;
      refreshStatus.dataset.tone='';
      refreshStatus.textContent='Refreshing requests…';
    }
    try{
      const data=await api();
      if(data.ok!==true||!Array.isArray(data.items)||!data.viewer)throw new Error('invalid_escort_board');
      state.items=data.items;
      state.viewer=data.viewer||null;
      state.discord=data.discord||{};
      gate.hidden=true;
      app.hidden=false;
      renderDiscord();
      render();
      if(manual){
        refreshStatus.textContent='Requests refreshed.';
      }
      if(!manual&&location.hash==='#request-form'){
        requestAnimationFrame(()=>{
          document.getElementById('request-form')?.scrollIntoView({behavior:'smooth',block:'start'});
          setTimeout(()=>form?.elements?.system?.focus({preventScroll:true}),250);
        });
      }
    }catch(error){
      if(error.status===401||error.status===403){
        state.items=[];state.viewer=null;
        render();
        gate.hidden=false;
        app.hidden=true;
        gateStatus.textContent=error.status===401?'Sign in with Discord to continue.':'This Discord account does not currently have member website access.';
      }else if(manual){
        refreshStatus.dataset.tone='error';
        refreshStatus.textContent='Could not refresh. Showing last loaded requests.';
      }else{
        gateStatus.textContent='Combat Escort Network is temporarily unavailable.';
      }
    }finally{
      setBusy(false);
    }
  }

  form?.addEventListener('submit',createRequest);
  filters.forEach(filter=>filter.addEventListener('click',()=>{
    setFilter(filter.dataset.escortFilter||'open');
    render();
  }));

  refresh.addEventListener('click',()=>load({manual:true}));
  load();
})();