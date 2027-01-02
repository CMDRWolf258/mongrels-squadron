(() => {
  const dashboard = document.querySelector('[data-auth-profile]');
  if (!dashboard) return;
  const $ = sel => document.querySelector(sel);
  const officerPanel = $('[data-dashboard-officer]');
  const officerLink = $('[data-dashboard-officer-link]');
  const siteAdminLinks = document.querySelectorAll('[data-dashboard-site-admin]');
  const count = $('[data-dashboard-orders-count]');
  const summary = $('[data-dashboard-orders-summary]');
  const preview = $('[data-dashboard-orders-preview]');
  const projectCount = $('[data-dashboard-projects-count]');
  const projectSummary = $('[data-dashboard-projects-summary]');
  const projectPreview = $('[data-dashboard-projects-preview]');
  const carrierCount = $('[data-dashboard-carriers-count]');
  const carrierSummary = $('[data-dashboard-carriers-summary]');
  const carrierPreview = $('[data-dashboard-carriers-preview]');
  const tradeCount = $('[data-dashboard-trades-count]');
  const tradeSummary = $('[data-dashboard-trades-summary]');
  const tradePreview = $('[data-dashboard-trades-preview]');
  const bountyCount = $('[data-dashboard-bounty-count]');
  const bountySummary = $('[data-dashboard-bounty-summary]');
  const bountyPreview = $('[data-dashboard-bounty-preview]');
  const rewardsBadge = $('[data-dashboard-rewards-badge]');
  const rewardsSummary = $('[data-dashboard-rewards-summary]');
  const rewardsPreview = $('[data-dashboard-rewards-preview]');
  const onboarding = $('[data-new-member-onboarding]');
  const onboardingBadge = $('[data-onboarding-badge]');
  const onboardingIntro = $('[data-onboarding-intro]');
  const onboardingResult = $('[data-onboarding-result]');
  const onboardingDismiss = $('[data-onboarding-dismiss]');
  const onboardingProfile = $('[data-onboarding-profile]');

  const fetchJson = url => fetch(`${url}${url.includes('?') ? '&' : '?'}_=${Date.now()}`, {credentials:'same-origin',headers:{Accept:'application/json'},cache:'no-store'}).then(async response=>({response,payload:await response.json().catch(()=>({}))}));
  const renderOrders = payload => {
    // Match Mission Control's definition of an outstanding order.
    const orders=payload.configured?payload.orders:[];
    const outstanding=orders.filter(order=>!['complete','completed','closed','cancelled','canceled','inactive'].includes(String(order?.status||'').trim().toLowerCase()));
    if(count)count.textContent=outstanding.length? `${outstanding.length} Outstanding` : 'No Outstanding Tasks';
    if(summary){
      const status=!payload.configured?'No Daily Orders have been posted yet.':outstanding.length?'Current squadron objectives.':orders.length?'No outstanding tasks in the current orders.':'A briefing is posted with no structured tasks.';
      summary.textContent=payload.configured&&payload.briefing?`${status} ${payload.briefing}`:status;
    }
    if(!preview)return;
    preview.replaceChildren();
    outstanding.slice(0,3).forEach(o=>{
      // Current-cycle identity prevents a stale link from opening a reused task ID.
      const revision=Number(o.revision||1);
      const linked=typeof o.id==='string'&&/^[A-Za-z0-9_-]{1,80}$/.test(o.id)
        &&typeof payload.cycleId==='string'&&/^[A-Za-z0-9_-]{1,100}$/.test(payload.cycleId)
        &&Number.isSafeInteger(revision)&&revision>0;
      const row=document.createElement(linked?'a':'div');row.className='member-order-preview-row';
      if(linked)row.href='../operations/?'+new URLSearchParams({order:o.id,cycle:payload.cycleId,rev:String(revision)})+'#daily-orders';
      const meta=document.createElement('span');meta.textContent=[o.priority,o.system,o.status].filter(Boolean).join(' · ')||'Operational Task';
      const task=document.createElement('strong');task.textContent=o.task||'Operational task';
      row.append(meta,task);preview.appendChild(row);
    });
    if(outstanding.length>3){
      const more=document.createElement('small');more.textContent=`+${outstanding.length-3} more outstanding task${outstanding.length-3===1?'':'s'}`;preview.appendChild(more);
    }
  };
  const formatDate=value=>{if(!value)return'';const d=new Date(`${value}T12:00:00`);return Number.isNaN(d.getTime())?value:d.toLocaleDateString(undefined,{month:'short',day:'numeric'});};
  const projectScore=item=>{let score=0;if(item.official)score+=1000;if(item.kind==='event'&&item.deadline){const days=(new Date(`${item.deadline}T12:00:00`).getTime()-Date.now())/86400000;if(days>=-1&&days<=30)score+=800-Math.max(0,days)*10;}if(item.status==='active')score+=300;if(item.isMine)score+=120;score+=Math.min(100,Number(item.progress)||0);return score;};
  const renderProjects=payload=>{
    const open=payload.items.filter(item=>['active','planning'].includes(item?.status));
    if(projectCount)projectCount.textContent=open.length?`${open.length} Open`:'No Open Posts';
    if(projectSummary)projectSummary.textContent=open.length?'Active and planned projects and events.':'No active or planned projects or events are posted right now.';
    if(!projectPreview)return;
    projectPreview.replaceChildren();
    open.sort((a,b)=>projectScore(b)-projectScore(a)).slice(0,3).forEach(item=>{
      const linked=typeof item.id==='string'&&/^[A-Za-z0-9_-]{1,100}$/.test(item.id);
      const row=document.createElement(linked?'a':'div');row.className='member-order-preview-row';
      if(linked)row.href=item.kind==='event'?`../projects/?view=events#event-${item.id}`:`../projects/#project-${item.id}`;
      const meta=document.createElement('span');meta.textContent=[item.status==='planning'?'Planned':'Active',item.kind==='event'?'Event':(item.official?'Squad Project':item.category),item.system,item.deadline?formatDate(item.deadline):''].filter(Boolean).join(' · ');
      const title=document.createElement('strong');title.textContent=item.title;
      row.append(meta,title);projectPreview.appendChild(row);
    });
    if(open.length>3){
      const more=document.createElement('small');more.textContent=`+${open.length-3} more open post${open.length-3===1?'':'s'}`;projectPreview.appendChild(more);
    }
  };
  let logistics=null;
  const LOGISTICS_KEYS=['colonization','carriers','trades'];
  const renderLogistics=(key,payload)=>{
    if(!logistics)throw new Error('logistics_unavailable');
    logistics.set(key,payload);
  };
  const renderBounties=payload=>{const items=Array.isArray(payload?.bounties)?payload.bounties:[];const active=items.filter(i=>i.status==='active');if(bountyCount)bountyCount.textContent=active.length?`${active.length} Active`:'No Active Bounties';if(bountySummary)bountySummary.textContent=active.length?'Current member-posted in-game PvP contracts are shown below.':'No active in-game bounty contracts are posted right now.';if(!bountyPreview)return;bountyPreview.replaceChildren();active.slice(0,3).forEach(i=>{const row=document.createElement('div');row.className='member-bounty-preview-row';const target=document.createElement('strong');target.className='member-bounty-target';target.textContent=i.target;const reward=document.createElement('strong');reward.className='member-bounty-reward';reward.textContent=i.reward;const meta=document.createElement('span');meta.textContent=i.system||'PvP Contract';row.append(target,reward,meta);bountyPreview.appendChild(row);});};
  const renderRewards=payload=>{
    const s=payload?.summary||{};
    const owed=Number(s.unsettledCredits??s.owedCredits)||0;
    const paid=Number(s.paidCredits)||0;
    const entries=Array.isArray(payload?.entries)?payload.entries:[];
    if(rewardsBadge)rewardsBadge.textContent=owed?owed.toLocaleString()+' Cr Owed':'0 Cr Owed';
    if(rewardsSummary)rewardsSummary.textContent=entries.length
      ? `Your reward ledger currently shows ${owed.toLocaleString()} Cr owed and ${paid.toLocaleString()} Cr settled.`
      : 'No reward ledger entries yet. Verified Daily Order, Colonization, and Scout Job rewards appear here after leadership creates the OWED ledger entry.';
    if(!rewardsPreview)return;
    rewardsPreview.replaceChildren();
    entries.slice(0,3).forEach(entry=>{
      const row=document.createElement('div');row.className='member-order-preview-row';
      const meta=document.createElement('span');
      meta.textContent=[entry.status==='paid'?'Paid':entry.status==='payment_sent'?'Payment Sent':'Owed',entry.createdAt?new Date(entry.createdAt).toLocaleDateString():null].filter(Boolean).join(' · ');
      const title=document.createElement('strong');
      const amount=Number(entry.amountCredits)||0;
      title.textContent=`${amount>=0?'+':''}${amount.toLocaleString()} Cr · ${entry.reason||'Squad reward'}`;
      row.append(meta,title);rewardsPreview.appendChild(row);
    });
  };


  function setOnboardingRow(name, complete) {
    const row = document.querySelector(`[data-onboarding-row="${name}"]`);
    if (!row) return;
    row.classList.toggle('member-onboarding-complete', Boolean(complete));
  }

  function renderOnboarding(payload) {
    if (!onboarding) return;
    if (!payload?.eligible) {onboarding.hidden=true;return;}
    onboarding.hidden = false;
    const tasks = payload.tasks || {};
    const inGame = document.querySelector('[data-onboarding-task="inGameConfirmed"]');
    const tasking = document.querySelector('[data-onboarding-task="reviewedTasking"]');
    if (inGame) inGame.checked = Boolean(tasks.inGameConfirmed);
    if (tasking) tasking.checked = Boolean(tasks.reviewedTasking);
    if (onboardingProfile) onboardingProfile.checked = Boolean(tasks.profileCreated);
    setOnboardingRow('inGameConfirmed', tasks.inGameConfirmed);
    setOnboardingRow('profileCreated', tasks.profileCreated);
    setOnboardingRow('reviewedTasking', tasks.reviewedTasking);

    if (payload.complete) {
      if (onboardingBadge) onboardingBadge.textContent = 'Complete';
      if (onboardingIntro) onboardingIntro.textContent = 'Your new-member setup is complete. You can keep this checklist visible for reference or dismiss it from the Member Portal.';
      if (onboardingDismiss) onboardingDismiss.hidden = false;
      if (onboardingResult) onboardingResult.textContent = 'All onboarding items complete.';
    } else {
      if (onboardingBadge) onboardingBadge.textContent = 'Getting Started';
      if (onboardingIntro) onboardingIntro.textContent = 'Your Discord access is active. Finish these last setup items so your in-game and website membership are fully squared away.';
      if (onboardingDismiss) onboardingDismiss.hidden = true;
      if (onboardingResult) onboardingResult.textContent = 'Checklist progress saves automatically.';
    }
  }

  async function saveOnboardingTask(task, completed, input) {
    if (input) input.disabled = true;
    if (onboardingResult) onboardingResult.textContent = 'Saving checklist…';
    try {
      const response = await fetch('/api/member/onboarding', {
        method:'POST', credentials:'same-origin', cache:'no-store',
        headers:{'Content-Type':'application/json','X-Mongrels-Request':'member-onboarding',Accept:'application/json'},
        body:JSON.stringify({action:'set_task',task,completed}),
      });
      const data = await response.json().catch(()=>({}));
      if (!response.ok || !data.ok) throw new Error(data.error || `Save failed (${response.status})`);
      const refreshed = await fetchJson('/api/member/onboarding');
      if (refreshed.response.ok) renderOnboarding(refreshed.payload);
    } catch (error) {
      console.error('Could not save onboarding task', error);
      if (input) input.checked = !completed;
      if (onboardingResult) onboardingResult.textContent = 'Could not save that checklist item. Try again.';
    } finally {
      if (input) input.disabled = false;
    }
  }

  document.querySelectorAll('[data-onboarding-task]').forEach(input => {
    input.addEventListener('change', () => saveOnboardingTask(input.dataset.onboardingTask, input.checked, input));
  });

  onboardingDismiss?.addEventListener('click', async () => {
    onboardingDismiss.disabled = true;
    if (onboardingResult) onboardingResult.textContent = 'Completing onboarding…';
    try {
      const response = await fetch('/api/member/onboarding', {
        method:'POST', credentials:'same-origin', cache:'no-store',
        headers:{'Content-Type':'application/json','X-Mongrels-Request':'member-onboarding',Accept:'application/json'},
        body:JSON.stringify({action:'dismiss'}),
      });
      const data = await response.json().catch(()=>({}));
      if (!response.ok || !data.ok) throw new Error(data.error || `Request failed (${response.status})`);
      onboarding.hidden = true;
    } catch (error) {
      console.error('Could not complete onboarding', error);
      if (onboardingResult) onboardingResult.textContent = 'Could not complete onboarding. Make sure every checklist item is finished.';
      onboardingDismiss.disabled = false;
    }
  });

  // Qualified dashboard reads are independent. Never let a slow or failed
  // unrelated service delay a valid card, and never use missing data as zero.
  const DASHBOARD_READ_TIMEOUT=15000;
  const memberAccess=session=>session?.authenticated&&['member','officer','site_admin'].includes(session.access);
  const object=value=>value!==null&&typeof value==='object'&&!Array.isArray(value);
  const money=value=>typeof value==='number'&&Number.isFinite(value);
  const logisticsAccess=p=>['member','officer','site_admin'].includes(p.viewer?.access);
  const validLogistics=(key,rows)=>Boolean(window.MongrelLogisticsCenter?.validRows(key,rows));
  const feeds={
    orders:{url:'/api/operations/orders',badge:count,summary,preview,label:'Daily Orders',render:renderOrders,valid:p=>Array.isArray(p.orders)&&typeof p.configured==='boolean'},
    projects:{url:'/api/projects',badge:projectCount,summary:projectSummary,preview:projectPreview,label:'Projects & Events',render:renderProjects,valid:p=>Array.isArray(p.items)},
    colonization:{url:'/api/colonization-jobs',manual:true,badge:$('[data-dashboard-colonization-count]'),summary:$('[data-dashboard-colonization-summary]'),preview:$('[data-dashboard-colonization-preview]'),label:'Construction jobs',render:p=>renderLogistics('colonization',p),valid:p=>logisticsAccess(p)&&validLogistics('colonization',p.jobs)},
    carriers:{url:'/api/carriers?resource=coordination',badge:carrierCount,summary:carrierSummary,preview:carrierPreview,label:'Carrier Coordination',render:p=>renderLogistics('carriers',p),valid:p=>logisticsAccess(p)&&validLogistics('carriers',p.posts)},
    trades:{url:'/api/trades',badge:tradeCount,summary:tradeSummary,preview:tradePreview,label:"Trader's Outpost",render:p=>renderLogistics('trades',p),valid:p=>p.configured===true&&logisticsAccess(p)&&validLogistics('trades',p.routes)},
    bounties:{url:'/api/bounties',badge:bountyCount,summary:bountySummary,preview:bountyPreview,label:'PvP bounties',render:renderBounties,valid:p=>Array.isArray(p.bounties)},
    rewards:{url:'/api/rewards/status',badge:rewardsBadge,summary:rewardsSummary,preview:rewardsPreview,label:'Rewards',render:renderRewards,valid:p=>Array.isArray(p.entries)&&object(p.summary)&&money(p.summary.unsettledCredits??p.summary.owedCredits)&&money(p.summary.paidCredits)},
    onboarding:{url:'/api/member/onboarding',label:'New member checklist',render:renderOnboarding,valid:p=>typeof p.eligible==='boolean'&&(!p.eligible||object(p.tasks))},
    frontier:{url:'/api/frontier/status',label:'Elite account connection',render:renderFrontierScout,valid:p=>typeof p.configured==='boolean'&&typeof p.connected==='boolean'&&(!p.connected||(object(p.account)&&object(p.summary)&&Array.isArray(p.recentEvents)&&Array.isArray(p.verifiedOrders)))},
  };
  const pendingFeeds=new Set();
  let dashboardMember=false;

  async function readDashboardFeed(url) {
    const controller=new AbortController();
    let timer;
    const deadline=new Promise((_,reject)=>{
      timer=setTimeout(()=>{controller.abort();reject(new Error('timeout'));},DASHBOARD_READ_TIMEOUT);
    });
    try {
      return await Promise.race([
        fetch(`${url}${url.includes('?')?'&':'?'}_=${Date.now()}`,{
          credentials:'same-origin',headers:{Accept:'application/json'},cache:'no-store',signal:controller.signal,
        }).then(async response=>{
          if(!response.ok)throw Object.assign(new Error('HTTP '+response.status),{status:response.status});
          return response.json();
        }),deadline,
      ]);
    } finally {clearTimeout(timer);}
  }

  function updateOverviewConnection(label,state){
    const card=$('[data-overview-connection]'),text=$('[data-overview-connection-status]');
    if(card)card.dataset.connectionState=state;
    if(text)text.textContent=label;
  }
  function setFeedState(key,state,reason='') {
    const feed=feeds[key],card=$(`[data-dashboard-feed="${key}"]`);
    const retries=document.querySelectorAll(`[data-feed-retry="${key}"]`);
    if(card){card.dataset.feedState=state;card.setAttribute('aria-busy',String(state==='loading'));}
    const isLogistics=LOGISTICS_KEYS.includes(key);
    retries.forEach(button=>{
      button.disabled=state==='loading';
      if(isLogistics){
        button.hidden=false;
        button.textContent=state==='loading'?'Loading…':state==='error'?'Retry':state==='idle'?'Load jobs':'Refresh';
      }else{
        if(state==='ready'&&document.activeElement===button)card?.querySelector('a.btn:not([hidden])')?.focus();
        button.hidden=state==='ready'||(state==='loading'&&button.hidden);
      }
    });
    if(isLogistics&&state!=='ready')logistics?.clear(key);
    if(key==='onboarding'){
      const notice=$('[data-onboarding-unavailable]'),status=$('[data-onboarding-status]');
      if(notice)notice.hidden=state==='ready'||(state==='loading'&&notice.hidden);
      if(status)status.textContent=state==='loading'?'Checking new member checklist…':reason;
      if(state==='error'&&onboarding)onboarding.hidden=true;
    }
    if(key==='frontier'){
      if(state==='ready')return;
      renderDockMarkets(null);
      renderDockMarkets(null,'equipment');
      const badge=$('[data-frontier-card-badge]'),detail=$('[data-frontier-card-status]');
      const panelBadge=$('[data-frontier-badge]'),result=$('[data-frontier-result]');
      const label=state==='loading'?'Checking…':'Unavailable';
      updateOverviewConnection(label,state==='loading'?'checking':'unknown');
      if(badge)badge.textContent=label;
      if(panelBadge){panelBadge.textContent=label;panelBadge.dataset.feedState=state;}
      if(detail)detail.textContent=state==='loading'?'Checking Elite account connection…':reason;
      if(result)result.textContent=state==='loading'?'Checking your Frontier connection status.':reason;
      const connection=$('[data-frontier-connection]'),scope=$('[data-frontier-system]');
      if(connection)connection.textContent=state==='loading'?'Checking Frontier integration…':'Connection status unknown';
      if(scope)scope.textContent='Verification scope not available';
      for(const selector of ['[data-frontier-card-connect]','[data-frontier-connect]','[data-frontier-sync]','[data-frontier-disconnect]','[data-frontier-kpis]','.frontier-scout-activity','[data-frontier-diagnostics]']){
        const element=$(selector);if(element)element.hidden=true;
      }
      for(const selector of ['[data-frontier-events]','[data-frontier-order-matches]','[data-frontier-diagnostic-events]']){
        const element=$(selector);if(element)element.replaceChildren();
      }
      if(frontierCooldownTimer){clearInterval(frontierCooldownTimer);frontierCooldownTimer=null;}
      return;
    }
    if(state==='ready')return;
    if(feed.badge)feed.badge.textContent=state==='loading'?'Checking…':'Unavailable';
    if(feed.summary)feed.summary.textContent=state==='loading'?`Loading ${feed.label}…`:reason;
    if(feed.preview)feed.preview.replaceChildren();
  }

  async function loadDashboardFeed(key) {
    if(!dashboardMember||!Object.hasOwn(feeds,key)||pendingFeeds.has(key))return false;
    const feed=feeds[key];
    pendingFeeds.add(key);setFeedState(key,'loading');
    try{
      const payload=await readDashboardFeed(feed.url);
      if(!object(payload)||payload.ok!==true||!feed.valid(payload))throw new Error('invalid_response');
      feed.render(payload);setFeedState(key,'ready');
      return true;
    }catch(error){
      const reason=error.status===401||error.status===403
        ? `${feed.label}: member access unavailable. Sign in again if your session expired.`
        : `${feed.label} could not be loaded. Try again.`;
      setFeedState(key,'error',reason);
      return false;
    }finally{pendingFeeds.delete(key);}
  }

  const init=async()=>{
    try{
      // auth-ui retries accepted Discord callbacks before resolving. No new
      // member session cache; the promise exists only in this document.
      const session=window.MongrelsMemberSession
        ? await window.MongrelsMemberSession
        : await readDashboardFeed('/api/auth/session');
      if(!memberAccess(session))return;
      dashboardMember=true;
      // A failed optional logistics UI must not prevent the rest of the portal.
      try{logistics=window.MongrelLogisticsCenter?.connect($('#logistics-command-center'))||null;}
      catch(error){console.error('Could not initialize logistics center',error);}
      try{window.MongrelWingMining?.connect($('#wing-mining-planner'));}
      catch(error){console.error('Could not initialize wing mining planner',error);}
      try{window.MongrelCrewPlanner?.connect($('#crew-workload-planner'));}
      catch(error){console.error('Could not initialize crew workload planner',error);}
      try{window.MongrelCarrierStaging?.connect($('#carrier-staging'));}
      catch(error){console.error('Could not initialize carrier staging planner',error);}
      try{window.MongrelMultiCommodityOperation?.connect($('#multi-commodity-operation'));}
      catch(error){console.error('Could not initialize multi-commodity operation planner',error);}
      const isOfficer=['officer','site_admin'].includes(session.access);
      if(officerPanel)officerPanel.hidden=!isOfficer;
      if(officerLink)officerLink.hidden=!isOfficer;
      siteAdminLinks.forEach(link=>{link.hidden=session.access!=='site_admin';});
      installFrontierScoutUi();
      bindFrontierActions();
      document.querySelectorAll('[data-feed-retry]').forEach(button=>{
        button.addEventListener('click',()=>loadDashboardFeed(button.dataset.feedRetry));
      });
      const workspaceReady=window.MongrelMemberWorkspace?.connect(dashboard,{canOfficer:isOfficer});
      if(!workspaceReady){
        restoreMemberDeepLink();
        window.addEventListener('pageshow',restoreMemberDeepLink);
        window.addEventListener('hashchange',restoreMemberDeepLink);
      }
      // Dispatch all eligible feeds without awaiting the slowest one.
      await Promise.all(Object.keys(feeds).filter(key=>!feeds[key].manual).map(loadDashboardFeed));
    }catch(error){console.error('Could not initialize member dashboard',error);}
  };

  function honorMemberDeepLink() {
    let id;
    try{id=decodeURIComponent(location.hash.slice(1));}catch{return;}
    if(!['mongrel-scout','mongrel-scout-setup','live-scout-setup','member-operations','logistics-command-center','wing-mining-planner','crew-workload-planner','carrier-staging','multi-commodity-operation','logistics-colonization','carrier-coordination','traders-outpost','member-personal','member-connections','member-officer-tools','daily-orders','member-rewards','my-pathway','mongrel-pursuits','mongrel-tools'].includes(id))return;
    const target=document.getElementById(id);
    if(!target||dashboard.hidden||target.hidden)return;
    if(target.tagName==='DETAILS')target.open=true;
    requestAnimationFrame(()=>requestAnimationFrame(()=>target.scrollIntoView({block:'start',behavior:'auto'})));
  }
  function restoreMemberDeepLink(){
    if(window.MongrelMemberWorkspace?.restore())return;
    const requested=new URLSearchParams(location.search).get('section');
    if(requested==='live-scout-setup'&&location.hash!=='#live-scout-setup')history.replaceState(history.state,'',location.pathname+location.search+'#live-scout-setup');
    if(!location.hash)return;
    honorMemberDeepLink();
    window.setTimeout(honorMemberDeepLink,80);
    window.setTimeout(honorMemberDeepLink,260);
  }

  function installFrontierScoutUi() {
    const card = document.querySelector('#mongrel-scout');
    const panel = document.querySelector('#mongrel-scout-setup');
    if (!card || !panel) return null;

    if (!document.querySelector('#frontier-scout-styles')) {
      const style = document.createElement('style');
      style.id = 'frontier-scout-styles';
      style.textContent = `
        .frontier-scout-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:18px 0}
        .frontier-scout-box{padding:14px;border:1px solid rgba(98,220,255,.16);background:rgba(0,0,0,.14)}
        .frontier-scout-box strong{display:block;margin-bottom:5px}
        .frontier-scout-box span,.frontier-scout-meta{color:var(--muted,#aab5bf);line-height:1.45}
        .frontier-scout-actions{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}
        .frontier-scout-kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:16px 0}
        .frontier-scout-kpi{padding:12px;border:1px solid rgba(98,220,255,.14);background:rgba(98,220,255,.035)}
        .frontier-scout-kpi span{display:block;color:var(--muted,#aab5bf);font-size:.82rem;text-transform:uppercase;letter-spacing:.06em}
        .frontier-scout-kpi strong{display:block;margin-top:4px;font-size:1.05rem}
        .frontier-scout-events{display:grid;gap:8px;margin-top:14px}
        .frontier-scout-event{padding:10px 12px;border-left:2px solid rgba(98,220,255,.4);background:rgba(255,255,255,.018)}
        .frontier-scout-event strong{display:block}.frontier-scout-event small{color:var(--muted,#aab5bf)}
        .frontier-scout-activity{margin:16px 0;border:1px solid rgba(98,220,255,.14);background:rgba(0,0,0,.12)}.frontier-scout-activity>summary{display:flex;justify-content:space-between;gap:12px;align-items:center;padding:12px 14px;cursor:pointer;list-style:none}.frontier-scout-activity>summary::-webkit-details-marker{display:none}.frontier-scout-activity>summary strong,.frontier-scout-activity>summary small{display:block}.frontier-scout-activity>summary small{margin-top:2px;color:var(--muted,#aab5bf);font-size:.78rem}.frontier-scout-activity>summary b{color:#9fdde5;font-size:.72rem;white-space:nowrap}.frontier-scout-activity-body{padding:0 12px 12px}
        @media(max-width:700px){.frontier-scout-grid,.frontier-scout-kpis{grid-template-columns:1fr}}
      `;
      document.head.appendChild(style);
    }

    const badge = card.querySelector('.member-command-badge');
    if (badge) badge.textContent = 'Checking…';


    panel.innerHTML = `
      <div class="member-panel-heading"><div><p class="eyebrow">Elite Account</p><h3>Connection & Verified Activity</h3></div><span data-frontier-badge>Checking…</span></div>
      <p><strong>Connect Elite</strong> for reward verification. Authorized Mongrel Scout reporting supplies live faction boards and visited-station market data to the squadron.</p>
      <div class="frontier-scout-grid">
        <div class="frontier-scout-box"><strong>Elite connection</strong><span data-frontier-connection>Checking Frontier integration…</span></div>
        <div class="frontier-scout-box"><strong>Verification scope</strong><span data-frontier-system>Waiting for Daily Orders, Colonization Jobs, or claim tracking…</span></div>
      </div>
      <div class="frontier-scout-actions">
        <a class="btn btn-primary" href="/api/frontier/login" data-frontier-connect hidden>Connect Elite Account</a>
        <button class="btn btn-primary" type="button" data-frontier-sync hidden>Sync Activity</button>
        <button class="btn btn-ghost" type="button" data-frontier-disconnect hidden>Disconnect</button>
      </div>
      <p class="member-scout-note" data-frontier-result role="status">Checking your Frontier connection status.</p>
      <p class="member-scout-note">Sync Activity retrieves verified journal activity. Station prices update separately through Scout's direct panel observations or the optional docking lookups below. <a href="/mongrel-tools/#community-data">Configure public EDDN and automatic prices</a>.</p>
      <button class="btn btn-ghost member-feed-retry" type="button" data-feed-retry="frontier" hidden>Retry connection status</button>
      <section class="frontier-scout-box" data-dock-markets hidden>
        <strong>Station prices on docking</strong>
        <p class="member-scout-note">With Scout website reporting active, let the squadron website check your docked location with Frontier and share station prices, stock and demand in Trader’s Outpost. This setting is separate from public EDDN sharing.</p>
        <div class="frontier-scout-actions">
          <button class="btn btn-ghost" type="button" data-dock-toggle hidden>Enable automatic prices</button>
          <button class="btn btn-ghost" type="button" data-dock-refresh>Refresh status</button>
        </div>
        <p class="member-scout-note" data-dock-result role="status" style="overflow-wrap:anywhere"></p>
      </section>

      <section class="frontier-scout-box" data-dock-public hidden>
        <strong>Public EDDN prices on docking</strong>
        <p class="member-scout-note">Requires a current standalone Scout with website reporting and Community data (EDDN) enabled. At eligible docks, Frontier prices, stock, demand and the station and observation time can be shared publicly with EDDN without opening the market. Your Frontier key and commander profile are not shared. Disable here to stop these automatic lookups; a request already sent may finish.</p>
        <div class="frontier-scout-actions">
          <button class="btn btn-ghost" type="button" data-public-toggle hidden>Enable public EDDN on docking</button>
          <button class="btn btn-ghost" type="button" data-public-refresh>Refresh status</button>
        </div>
        <p class="member-scout-note" data-public-result role="status" style="overflow-wrap:anywhere"></p>
      </section>

      <section class="frontier-scout-box" data-dock-equipment hidden>
        <strong>Shipyard and outfitting on docking</strong>
        <p class="member-scout-note">With Scout website reporting active, let the website check Frontier when you dock and share the station’s ships and modules with squad members. Your own fleet and loadout stay private. This is separate from automatic prices and public EDDN sharing.</p>
        <div class="frontier-scout-actions">
          <button class="btn btn-ghost" type="button" data-equipment-toggle hidden>Enable inventory reports</button>
          <button class="btn btn-ghost" type="button" data-equipment-refresh>Refresh status</button>
          <a href="/trading/#station-stock" class="btn btn-ghost">Find ships and modules</a>
        </div>
        <p class="member-scout-note" data-equipment-result role="status" style="overflow-wrap:anywhere"></p>
      </section>

      <div class="frontier-scout-actions" id="live-scout-setup">
        <a class="btn btn-ghost" href="/mongrel-tools/#quick-start">Mongrel Tools Setup</a>
        <a class="btn btn-ghost" href="/scout-jobs/">Scout Jobs</a>
      </div>

      <div class="frontier-scout-kpis" data-frontier-kpis hidden>
        <div class="frontier-scout-kpi"><span>BGS INF Effects</span><strong data-frontier-inf>0</strong></div>
        <div class="frontier-scout-kpi"><span>Bounties Redeemed</span><strong data-frontier-bounties>0 Cr</strong></div>
        <div class="frontier-scout-kpi"><span>Combat Bonds Redeemed</span><strong data-frontier-bonds>0 Cr</strong></div>
        <div class="frontier-scout-kpi"><span>CZ Bonds Awarded</span><strong data-frontier-cz>0 Cr</strong></div>
        <div class="frontier-scout-kpi"><span>BGS Trade Profit</span><strong data-frontier-trade>0 Cr</strong></div>
        <div class="frontier-scout-kpi"><span>Exploration Sold</span><strong data-frontier-exploration>0 Cr</strong></div>
        <div class="frontier-scout-kpi"><span>Colonization Delivered</span><strong data-frontier-colonization>0 t</strong></div>
        <div class="frontier-scout-kpi"><span>System Claims Seen</span><strong data-frontier-claims>0</strong></div>
      </div>

      <details class="frontier-scout-activity" hidden>
        <summary><span><strong>Recent verified activity</strong><small>Frontier journal entries and Daily Order matches</small></span><b data-frontier-activity-count>0 items ▾</b></summary>
        <div class="frontier-scout-activity-body">
          <div class="frontier-scout-events" data-frontier-events></div>
          <div class="frontier-scout-events" data-frontier-order-matches hidden></div>
        </div>
      </details>

      <p class="member-scout-note"><strong>Privacy:</strong> the server parses the Frontier journal in memory and keeps only BGS-relevant verification events for active Daily Order or Colonization Job systems plus colonization system-claim/release events. It does not retain your complete journal, credit balance, ship build, materials, or unrelated travel history.</p>
      <details class="member-scout-note" data-frontier-diagnostics hidden>
        <summary><strong>Admin diagnostic journal trace</strong></summary>
        <p>This temporary test view shows timestamped event names and a small whitelist of safe fields from active Daily Order or Colonization Job systems, plus system-claim events from the connected CMDR, so we can diagnose verification behavior without retaining the full journal.</p>
        <div class="frontier-scout-events" data-frontier-diagnostic-events></div>
      </details>
    `;
    return panel;
  }

  const frontierMoney = value => `${Math.round(Number(value)||0).toLocaleString()} Cr`;
  const frontierDate = value => {
    if (!value) return 'Not yet';
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? value : d.toLocaleString();
  };
  let frontierCooldownTimer=null;
  function frontierCooldownText(seconds){
    const total=Math.max(0,Math.ceil(Number(seconds)||0));
    const m=Math.floor(total/60),s=total%60;
    return `Sync available in ${m}:${String(s).padStart(2,'0')}`;
  }
  function applyFrontierCooldown(cooldown){
    const button=document.querySelector('[data-frontier-sync]');
    if(!button)return;
    if(frontierCooldownTimer){clearInterval(frontierCooldownTimer);frontierCooldownTimer=null;}
    const next=Date.parse(cooldown?.nextSyncAt||'');
    const update=()=>{
      const remaining=Number.isFinite(next)?Math.max(0,Math.ceil((next-Date.now())/1000)):0;
      if(remaining>0){
        button.disabled=true;
        button.textContent=frontierCooldownText(remaining);
      }else{
        const canSync=button.dataset.claimTracking!=='false';
        button.disabled=!canSync;
        button.textContent=canSync?'Sync Activity':'Sync unavailable';
        if(frontierCooldownTimer){clearInterval(frontierCooldownTimer);frontierCooldownTimer=null;}
      }
    };
    update();
    if(Number.isFinite(next)&&next>Date.now())frontierCooldownTimer=setInterval(update,1000);
  }
  function frontierEventLabel(event) {
    if (event.type === 'mission_inf') {
      const effects=Array.isArray(event.effects)?event.effects:[];
      const parts=effects.map(effect=>{
        const faction=effect.faction||'Faction';
        const inf=Number(effect.infUnits)||0;
        const rep=Number(effect.repUnits)||0;
        const system=effect.system? ` @ ${effect.system}` : '';
        const infText=inf ? ` +${inf} INF${system}` : '';
        const repText=rep ? ` · REP ${rep>0?'+':''}${rep}` : '';
        return `${faction}${infText}${repText}`;
      }).filter(Boolean);
      return parts.length ? `Mission · ${parts.join(' · ')}` : 'Mission completed';
    }
    if (event.type === 'bounties_redeemed') {
      const split=(event.factions||[]).map(x=>`${x.faction}: ${frontierMoney(x.amount)}`).join(' · ');
      return `Bounties redeemed · ${frontierMoney(event.amount)}${split ? ` · ${split}` : ''}`;
    }
    if (event.type === 'combat_bonds_redeemed') {
      const split=(event.factions||[]).map(x=>`${x.faction}: ${frontierMoney(x.amount)}`).join(' · ');
      return `Combat bonds redeemed · ${frontierMoney(event.amount)}${split ? ` · ${split}` : ''}`;
    }
    if (event.type === 'cz_bond_awarded') return `CZ bond awarded · ${frontierMoney(event.amount)}`;
    if (event.type === 'market_sell') {
      const qty=Number(event.count||0).toLocaleString();
      const commodity=event.commodity||'commodity';
      const faction=event.stationFaction ? ` · ${event.stationFaction}` : '';
      if (event.profitKnown === true && Number.isFinite(Number(event.profit))) {
        const eligibility=event.bgsTradeEligible===true
          ? ' · BGS trade verified'
          : event.tradeEligibilityReason
            ? ` · not reward eligible: ${String(event.tradeEligibilityReason).replaceAll('_',' ')}`
            : '';
        return `Market sale · ${frontierMoney(event.profit)} profit · ${frontierMoney(event.total)} revenue · ${qty} t ${commodity}${faction}${eligibility}`;
      }
      return `Market sale · profit pending re-sync · ${frontierMoney(event.total)} revenue · ${qty} t ${commodity}${faction}`;
    }
    if (event.type === 'exploration_sale') return `Exploration data sold · ${frontierMoney(event.amount)}`;
    if (event.type === 'colonization_system_claim') return 'Colonization system claim recorded';
    if (event.type === 'colonization_system_claim_release') return 'Colonization system claim released';
    if (event.type === 'colonization_depot') {
      const progress=Number.isFinite(Number(event.constructionProgress))
        ? ` · ${Math.max(0,Math.min(100,Number(event.constructionProgress)*100)).toFixed(1)}% complete`
        : '';
      return `Construction site observed${progress}`;
    }
    if (event.type === 'colonization_contribution') {
      const parts=(event.contributions||[]).map(item=>`${Number(item.amount||0).toLocaleString()} t ${item.commodity||item.commodityCode||'commodity'}`).join(' · ');
      return `Colonization delivery · ${Number(event.totalTons||0).toLocaleString()} t${parts?` · ${parts}`:''}`;
    }
    if (event.type === 'npc_text') {
      const text = event.messageLocalised || event.message || 'NPC journal message';
      return event.possibleReputation ? `Reputation diagnostic · ${text}` : `NPC journal text · ${text}`;
    }
    return String(event.sourceEvent || event.type || 'Journal event');
  }
  function renderFrontierScout(payload) {
    const badge=document.querySelector('[data-frontier-badge]');
    const connection=document.querySelector('[data-frontier-connection]');
    const result=document.querySelector('[data-frontier-result]');
    const connect=document.querySelector('[data-frontier-connect]');
    const sync=document.querySelector('[data-frontier-sync]');
    const disconnect=document.querySelector('[data-frontier-disconnect]');
    const cardConnect=document.querySelector('[data-frontier-card-connect]');
    const kpis=document.querySelector('[data-frontier-kpis]');
    const events=document.querySelector('[data-frontier-events]');
    const orderMatches=document.querySelector('[data-frontier-order-matches]');
    const activityCount=document.querySelector('[data-frontier-activity-count]');
    const scope=document.querySelector('[data-frontier-system]');
    const recentCount=Array.isArray(payload?.recentEvents)?Math.min(8,payload.recentEvents.length):0;
    const matchCount=Array.isArray(payload?.verifiedOrders)?payload.verifiedOrders.length:0;
    const activityItems=recentCount+matchCount;
    if(activityCount)activityCount.textContent=`${activityItems} item${activityItems===1?'':'s'} ▾`;
    if (!badge) return;
    renderDockMarkets(payload.connected?payload.dockMarkets:null);
    renderDockMarkets(payload.connected?payload.dockEquipment:null,'equipment');
    renderDockMarkets(payload.connected?payload.dockPublic:null,'public');
    const cardBadge=$('[data-frontier-card-badge]'),cardStatus=$('[data-frontier-card-status]');
    const showActivity=$('.frontier-scout-activity');
    badge.dataset.feedState='ready';
    const setCard=(label,message)=>{
      if(cardBadge)cardBadge.textContent=label;
      if(cardStatus)cardStatus.textContent=message;
      updateOverviewConnection(label,label==='Connected'?'connected':'attention');
    };
    if(showActivity)showActivity.hidden=!payload.connected;

    if (!payload?.configured) {
      badge.textContent='Setup Required';
      setCard('Setup required','Frontier integration is not configured on the website.');
      if(connection) connection.textContent='Frontier developer client is not configured on the site yet.';
      if(result) result.textContent='The Scout UI is installed. Add the Frontier Client ID in Cloudflare after Frontier approves the application, then this button will become active.';
      if(connect){connect.setAttribute('aria-disabled','true');connect.classList.add('is-disabled');connect.removeAttribute('href');}
      if(cardConnect){cardConnect.setAttribute('aria-disabled','true');cardConnect.classList.add('is-disabled');cardConnect.removeAttribute('href');}
      if(sync) sync.hidden=true;if(disconnect)disconnect.hidden=true;if(kpis)kpis.hidden=true;
      return;
    }
    const reauth=Boolean(payload.requiresReauthorization||payload.account?.autoSyncReauthRequired||
      (payload.account?.reauthDueAt&&Date.parse(payload.account.reauthDueAt)<=Date.now()));
    if (!payload.connected||reauth) {
      badge.textContent=reauth?'Reconnect Required':'Not Connected';
      setCard(reauth?'Reconnect required':'Not connected',reauth?'Frontier authorization expired or was revoked. Reconnect to resume activity sync.':'Connect Elite for reward verification.');
      if(connection) connection.textContent=reauth?'Elite account connected previously; authorization needs renewal.':'No Elite account connected to this website member yet.';
      if(result) result.textContent=reauth?'Reconnect Elite to resume verified activity sync. Your retained history is not deleted.':'Connect once through Frontier. Mongrel Scout will then use refresh tokens between sessions until Frontier requires re-authorization.';
      if(connect){connect.textContent=reauth?'Reconnect Elite':'Connect Elite Account';connect.href='/api/frontier/login';connect.hidden=false;connect.removeAttribute('aria-disabled');connect.classList.remove('is-disabled');}
      if(cardConnect){cardConnect.textContent=reauth?'Reconnect Elite':'Connect Elite Account';cardConnect.href='/api/frontier/login';cardConnect.hidden=false;cardConnect.removeAttribute('aria-disabled');cardConnect.classList.remove('is-disabled');}
      if(sync)sync.hidden=true;if(disconnect)disconnect.hidden=!payload.connected;if(kpis)kpis.hidden=true;
      if(frontierCooldownTimer){clearInterval(frontierCooldownTimer);frontierCooldownTimer=null;}
      if(events)events.replaceChildren();
      if(orderMatches){orderMatches.replaceChildren();orderMatches.hidden=true;}
      return;
    }
    const account=payload.account||{};
    const targetSystems=Array.isArray(payload.targetSystems)?payload.targetSystems:[];
    badge.textContent='Connected';
    setCard('Connected',`${account.commander||'Elite CMDR'} · Last sync ${frontierDate(account.lastSyncAt)}`);
    if(connection) connection.textContent=`${account.commander||'Elite CMDR'} · last sync ${frontierDate(account.lastSyncAt)}`;
    if(scope)scope.textContent=targetSystems.length
      ? targetSystems.join(' · ')
      : 'No scoped Daily Order / Colonization Job systems · system-claim tracking remains active.';
    if(result) result.textContent=targetSystems.length
      ? `Frontier connection active. Scout is scoped automatically to ${targetSystems.length} verification system${targetSystems.length===1?'':'s'} from active Daily Orders and Colonization Jobs, while colonization system claims are tracked globally for this CMDR.`
      : 'Frontier connection active. System-claim tracking remains available even without an active Daily Order or Colonization Job.';
    if(connect)connect.hidden=true;if(cardConnect)cardConnect.hidden=true;if(sync){sync.hidden=false;sync.dataset.claimTracking=String(payload.claimTrackingEnabled!==false);}if(disconnect)disconnect.hidden=false;
    applyFrontierCooldown(payload.cooldown);
    if(kpis)kpis.hidden=false;
    const s=payload.summary||{};
    const set=(sel,text)=>{const el=document.querySelector(sel);if(el)el.textContent=text;};
    set('[data-frontier-inf]',Number(s.missionInf||0).toLocaleString());
    set('[data-frontier-bounties]',frontierMoney(s.bounties));
    set('[data-frontier-bonds]',frontierMoney(s.combatBondsRedeemed));
    set('[data-frontier-cz]',frontierMoney(s.czBondAwards));
    const tradeText=frontierMoney(s.tradeEligibleProfit);
    set('[data-frontier-trade]',tradeText);
    set('[data-frontier-exploration]',frontierMoney(s.explorationSales));
    set('[data-frontier-colonization]',Number(s.colonizationTons||0).toLocaleString()+' t');
    set('[data-frontier-claims]',Number(s.colonizationSystemClaims||0).toLocaleString());
    if(events){
      events.replaceChildren();
      (payload.recentEvents||[]).slice(0,8).forEach(event=>{
        const row=document.createElement('div');row.className='frontier-scout-event';
        const strong=document.createElement('strong');strong.textContent=frontierEventLabel(event);
        const matchText=(event.orderMatches||[]).length
          ? '✓ Matched: '+event.orderMatches.map(match=>match.orderTask).join(' · ')
          : event.orderMatchStatus==='ambiguous' ? 'Needs order assignment' : '';
        const missionOrigin=event.type==='mission_inf'&&event.originSystem ? 'Origin: '+event.originSystem : '';
        const small=document.createElement('small');small.textContent=[frontierDate(event.timestamp),missionOrigin,event.station,event.system,matchText].filter(Boolean).join(' · ');
        row.append(strong,small);events.appendChild(row);
      });
    }
    if(orderMatches){
      const matched=Array.isArray(payload.verifiedOrders)?payload.verifiedOrders:[];
      orderMatches.replaceChildren();
      orderMatches.hidden=!matched.length;
      if(matched.length){
        const heading=document.createElement('div');heading.className='frontier-scout-event';
        const hs=document.createElement('strong');hs.textContent='VERIFIED DAILY ORDER MATCHES';
        const hsmall=document.createElement('small');hsmall.textContent='Machine-verified contribution currently attached to active published orders.';
        heading.append(hs,hsmall);orderMatches.appendChild(heading);
        matched.forEach(item=>{
          const row=document.createElement('div');row.className='frontier-scout-event';
          const strong=document.createElement('strong');strong.textContent=item.task||'Daily Order';
          const small=document.createElement('small');
          const reward=item.rewardEligible
            ? `Reward preview: ${Number(item.entitlementMillions||0).toLocaleString()}M / ${Number(item.capMillions||0).toLocaleString()}M Cr cap · preview only`
            : '';
          small.textContent=[`${Number(item.contribution||0).toLocaleString()} ${item.unit||''} verified`,reward,item.faction,item.system,`revision ${item.revision||1}`].filter(Boolean).join(' · ');
          row.append(strong,small);orderMatches.appendChild(row);
        });
      }
    }
  }
  function renderFrontierDiagnostics(items) {
    const details=document.querySelector('[data-frontier-diagnostics]');
    const container=document.querySelector('[data-frontier-diagnostic-events]');
    if(!details||!container)return;
    const rows=Array.isArray(items)?items:[];
    details.hidden=!rows.length;
    container.replaceChildren();
    rows.slice(0,500).forEach(item=>{
      const row=document.createElement('div');row.className='frontier-scout-event';
      const strong=document.createElement('strong');strong.textContent=`${frontierDate(item.timestamp)} · ${item.event||'Unknown event'}`;
      const safe={...item};delete safe.timestamp;delete safe.event;delete safe.system;delete safe.station;
      const small=document.createElement('small');
      const parts=[];
      if(item.station)parts.push(item.station);
      for(const [key,value] of Object.entries(safe)){
        if(key==='keys')continue;
        parts.push(`${key}: ${String(value)}`);
      }
      if(Array.isArray(item.keys)&&item.keys.length)parts.push(`keys: ${item.keys.join(', ')}`);
      small.textContent=parts.join(' · ');
      row.append(strong,small);container.appendChild(row);
    });
  }

  const dockStates={prices:null,equipment:null,public:null};
  function renderDockMarkets(state,service='prices'){
    dockStates[service]=state;
    const equipment=service==='equipment',publicFeed=service==='public';
    const prefix=equipment?'equipment':publicFeed?'public':'dock';
    const box=$(equipment?'[data-dock-equipment]':publicFeed?'[data-dock-public]':'[data-dock-markets]');
    const button=$('[data-'+prefix+'-toggle]'),line=$('[data-'+prefix+'-result]');
    if(!box||!button||!line)return;
    box.hidden=!state;
    if(!state){line.textContent='';return;}
    const enabled=state.enabled===true;
    button.disabled=false;
    button.hidden=(!state.available&&!enabled)||!state.authorizedAt||typeof state.enabled!=='boolean';
    button.textContent=(enabled?'Disable ':'Enable ')+(equipment?'inventory reports':publicFeed?'public EDDN on docking':'automatic prices');
    if(!state.available){
      line.textContent=equipment?'Inventory reports are unavailable.':publicFeed?'Public automatic reporting unavailable. Scout panel-based EDDN is separate.':'Automatic lookup unavailable. Open the Commodity Market to send a direct Scout report.';
      return;
    }
    if(!enabled){line.textContent=equipment?'Off. You can still search squad observations.':publicFeed?'Off. Scout can still share panel observations when EDDN is enabled.':'Off. Opening the Commodity Market still works.';return;}
    const last=state.last;
    if(!last){line.textContent=publicFeed?'On. Waiting for the next eligible dock with Scout EDDN enabled.':'On. Waiting for the next eligible Scout docking report.';return;}
    const messages={
      checking:'Checking Frontier…', stored:(last.commodityCount||0)+' commodities updated',
      already_current:'An equal or newer market report is already on file.',
      no_market:'Frontier reported no commodity service.', lag:'Frontier still shows a different dock or an undocked ship.',
      stale:'Frontier returned an older observation.', identity:'Commander or station could not be verified.',
      renewing:'Another Frontier renewal is in progress.',
      access:'Frontier access expired. Use Sync Activity or reconnect Elite.',
      rate_limited:'Frontier requested a pause.', changed:'The reporting connection changed.',
      invalid_market:'The market data was incomplete.', storage:'Market storage did not confirm this report.',
      interrupted:'The last check did not finish.', frontier:'Frontier did not return a usable response.'
    };
    if(equipment){
      const counts=[last.ships?last.ships+(last.ships===1?' ship':' ships'):'',
        last.modules?last.modules+(last.modules===1?' module':' modules'):''].filter(Boolean).join(' · ');
      Object.assign(messages,{
        stored:counts+' reported',partial:(counts?counts+' reported. ':'')+'Some inventory could not be verified.',
        no_equipment:'Frontier listed neither a shipyard nor outfitting.',
        invalid_equipment:'No usable inventory came back. Previous observations are unchanged.',
        already_current:'An equal or newer inventory is already on file.',
        storage:'Inventory storage could not confirm this report.'
      });
    }
    if(publicFeed)Object.assign(messages,{
      accepted:'EDDN accepted '+(last.commodityCount||0)+' commodities. Downstream imports are separate.',
      direct_market:'A newer direct panel observation is on file. Check the Scout EDDN receipt.',
      eddn_rejected:'EDDN rejected the observation.',
      eddn_rate_limited:'EDDN requested a pause.',
      eddn_unavailable:'EDDN did not confirm delivery.',
      storage:'Could not verify recent direct reporting. No public upload attempted.'
    });
    const details=messages[last.result]||'Station check unavailable.';
    const fallback=equipment||['checking','stored','accepted','direct_market','already_current','no_market'].includes(last.result)?'':' Open the Commodity Market for a direct Scout report.';
    line.textContent='On · '+last.station+' · '+frontierDate(last.observedAt||last.attempt)+' · '+details+fallback;
  }
  function bindDockActions(service,prefix,field){
    $('[data-'+prefix+'-refresh]')?.addEventListener('click',()=>loadDashboardFeed('frontier'));
    $('[data-'+prefix+'-toggle]')?.addEventListener('click',async event=>{
      const state=dockStates[service],button=event.currentTarget;
      if(!state||button.disabled||button.hidden)return;
      button.disabled=true;
      try{
        const res=await fetch('/api/frontier/dock-markets',{method:'POST',credentials:'same-origin',cache:'no-store',
          headers:{'Content-Type':'application/json','X-Mongrels-Request':'mongrel-frontier'},
          body:JSON.stringify({enabled:!state.enabled,authorizedAt:state.authorizedAt,...(service==='prices'?{}:{service})})});
        const data=await res.json();
        if(!res.ok||!data.ok||data[field]?.enabled!==!state.enabled)throw Error('unconfirmed');
        if(dockStates[service]===state)renderDockMarkets(data[field],service);
        else await loadDashboardFeed('frontier');
      }catch{
        if(dockStates[service]===state){
          $('[data-'+prefix+'-result]').textContent='Change unconfirmed. Refresh status before trying again.';
          button.hidden=true;
        }
      }
    });
  }
  function bindFrontierActions() {
    bindDockActions('prices','dock','dockMarkets');
    bindDockActions('equipment','equipment','dockEquipment');
    bindDockActions('public','public','dockPublic');
    document.querySelector('[data-frontier-sync]')?.addEventListener('click',async event=>{
      const button=event.currentTarget;button.disabled=true;button.textContent='Syncing…';
      let reconnect=false;
      const result=document.querySelector('[data-frontier-result]');if(result)result.textContent='Requesting Frontier journal data and checking activity against active Daily Orders and Colonization Jobs…';
      try{
        const response=await fetch('/api/frontier/sync',{method:'POST',credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json','X-Mongrels-Request':'mongrel-frontier'}});
        const payload=await response.json().catch(()=>({}));
        if(response.status===429&&payload.error==='frontier_sync_cooldown'){
          applyFrontierCooldown({nextSyncAt:payload.nextSyncAt,remainingSeconds:payload.retryAfterSeconds});
          if(result)result.textContent=frontierCooldownText(payload.retryAfterSeconds);
          return;
        }
        if(['frontier_not_connected','frontier_reauthorization_required'].includes(payload.error)){
          reconnect=true;
          // This action intentionally connects/reconnects when the journal
          // sync discovers that authentication can no longer be used.
          if(result)result.textContent='Opening Frontier to connect your Elite account…';
          location.assign('/api/frontier/login');
          return;
        }
        if(!response.ok||!payload.ok)throw new Error(payload.error||`Sync failed (${response.status})`);
        const refreshed=await loadDashboardFeed('frontier');
        if(!refreshed)return;
        renderFrontierDiagnostics(payload.diagnosticEvents);
        if(result){
          if(payload.skipped){
            result.textContent=payload.message||'Frontier journal retrieval was skipped.';
          }else if(payload.partial){
            result.textContent='Frontier returned partial journal data. Verified events were saved; the incomplete date will remain eligible for reconciliation on a later sync.';
          }else{
            const historical=payload.journalCoverage?.historicalDate;
            const originBackfill=payload.journalCoverage?.missionOriginBackfill?.applied;
            result.textContent=`Sync complete. ${Number(payload.newEvents||0)} retained verification/colonization event${Number(payload.newEvents||0)===1?'':'s'} found.${historical?' Historical '+historical+' was also reconciled.':''}${originBackfill?' Recent mission origins were backfilled and existing mission events were re-evaluated.':''}`;
          }
        }
      }catch(error){
        console.error('Frontier Scout sync failed',error);
        if(result)result.textContent=String(error.message||'Sync failed').includes('reauthorization')?'Frontier requires you to reconnect your Elite account.':'Frontier sync could not be completed. Try again after the game session or if CAPI is temporarily unavailable.';
      }finally{
        if(!reconnect&&!button.textContent.startsWith('Sync available in')){
          const canSync=button.dataset.claimTracking!=='false';
          button.disabled=!canSync;
          button.textContent=canSync?'Sync Activity':'Sync unavailable';
        }
      }
    });
    document.querySelector('[data-frontier-disconnect]')?.addEventListener('click',async event=>{
      const button=event.currentTarget;button.disabled=true;
      try{
        const response=await fetch('/api/frontier/disconnect',{method:'POST',credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json','X-Mongrels-Request':'mongrel-frontier'}});
        if(!response.ok)throw new Error('Disconnect failed');
        await loadDashboardFeed('frontier');
      }catch(error){console.error('Frontier disconnect failed',error);}finally{button.disabled=false;}
    });
  }

  init();
})();
