(() => {
  const header = document.querySelector('.site-header');
  const headerWrap = document.querySelector('.nav-wrap');
  const brand = document.querySelector('.brand');
  const nav = document.querySelector('[data-nav]');
  const button = document.querySelector('[data-menu-toggle]');
  const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const rootBase = (() => {
    const raw = brand?.getAttribute('href') || '';
    if (!raw || raw === '/' || raw.endsWith('/')) return raw;
    if (/index\.html(?:[?#].*)?$/i.test(raw)) return raw.replace(/index\.html(?:[?#].*)?$/i, '');
    return raw.slice(0, raw.lastIndexOf('/') + 1);
  })();
  const root = path => rootBase + path;
  const year = document.querySelector('[data-year]');
  if (year) year.textContent = new Date().getFullYear();
  if (!header || !headerWrap || !brand || !nav) return;

  // One destination registry supplies the grouped menu, account links, and local finder.
  // Audience is discovery only; every protected destination still enforces its existing access.
  const destinations = {};
  const add = (id, title, path, area, note, keywords = '', audience = 'public') =>
    Object.assign(destinations, {[id]: {id,title,path,area,note,keywords,audience}});
  add('start','Start Here','start/','Getting started','Choose a starting point','beginner onboarding new pilots');
  add('activities','Activities','activities/','Activities','Browse gameplay by interest','gameplay things to do');
  add('combat','Combat Overview','activities/#combat','Activities','PvE, PvP, AX and surface combat','bounty hunting fight');
  add('pvp','PvP','pvp/','Activities','Training, Bounty Board and Combat Calendar','player versus player duel');
  add('ax','Anti-Xeno','activities/#ax','Activities','AX pathways and combat progression','thargoid alien ax');
  add('mining','Mining Field Guide','guides/mining/','Activities','Mining methods and equipment','asteroid laser core platinum prospecting');
  add('rhino','Rhino Surface Mining','guides/mining/#rhino','Activities','Surface mining and Rhino operations','srv deposits mineral surface scanner');
  add('trade','Trader’s Outpost','trading/','Trade & Logistics','Markets, hauling and trade board','trade logistics market price routes credits cargo');
  add('exploration','Exploration & Exobiology','activities/#exploration','Activities','Discovery, exploration and biology','exobio scanning exploration');
  add('bgs','BGS Operator Manual','guides/bgs/','Activities','Faction mechanics and influence','background simulation influence economy security');
  add('colonization','Colonization Projects','projects/','Command','Construction and frontier projects','colonisation build station architect');
  add('powerplay','Powerplay','activities/#powerplay','Activities','Activity overview','power play');
  add('mission','Mission Control','operations/','Command','Strategic picture and priority systems','operations bgs faction strategy');
  add('orders','Daily Orders','operations/#daily-orders','Command','Squadron tasking · member access','orders missions influence objectives tasking');
  add('scoutjobs','Scout Jobs','operations/#scout-jobs','Command','Squad scouting assignments','recon jobs survey systems');
  add('projects','Projects & Events','projects/','Command','Campaigns, construction and expeditions','events missions campaigns');
  add('carriers','Carrier Directory','carriers/#carrier-directory','Command','Fleet carriers, owners and services','fleet carrier list locations');
  add('carrier-management','Carrier Management','carriers/#carrier-management','Command','Manage your registered carriers','carrier registration register owner edit', 'member');
  add('coordination','Carrier Coordination','carriers/#carrier-coordination','Command','Coordinate fleet carrier movements','carrier transport fleet logistics movement');
  add('escort','Combat Escort Network','escort/','Command','Protection and support requests','escort protection security');
  add('opsmanual','Operations Field Manual','guides/operations/','Resources','Prepare for squad operations','operations instructions playbook');
  add('portal','Member Portal','member/','Member workspace','Private operational dashboard','dashboard command center squad member login');
  add('logistics','Logistics Command Center','member/#logistics-command-center','Member workspace','Find work, source cargo and plan transport','logistics operations hauling transport planner', 'member');
  add('wing','Wing Mining Mission Planner','member/#wing-mining-planner','Logistics Command Center','Plan commodity acquisition and mission cargo','wmm wing mining missions mining coordination squad', 'member');
  add('crew','Crew Workload Planner','member/#crew-workload-planner','Logistics Command Center','Allocate hauling work across the crew','crew workload allocation hauler assignments', 'member');
  add('mixed','Multi-commodity Operation','member/#multi-commodity-operation','Logistics Command Center','Plan mixed cargo loads and manifests','multi commodity manifest mixed cargo packing', 'member');
  add('staging','Fleet Carrier Staging','member/#carrier-staging','Logistics Command Center','Stage cargo and carrier transport','carrier staging fleet transport planning jump', 'member');
  add('commodity','Commodity Search','trading/#commodity-search','Trader’s Outpost','Find a commodity market','buy sell price stock supply demand platinum steel gold market sourcing', 'member');
  add('loops','Trade Loop Finder','trading/#trade-loops','Trader’s Outpost','Explore profitable trade loops','trade profit route loops', 'member');
  add('cg','Community Goal Operations','trading/#community-goals','Trader’s Outpost','Find and coordinate community goals','cg trade hauling goals', 'member');
  add('construction','Colonization Jobs','trading/#colonization-jobs','Trader’s Outpost','Find construction hauling jobs','colonisation jobs construction materials raven architect', 'member');
  add('tradeboard','Member Trade Board','trading/#member-trade-board','Trader’s Outpost','Browse posted trade opportunities','profit squad routes trade board');
  add('watches','Trade Watch & Data Health','trading/#trade-control','Trader’s Outpost','Manage market watches and freshness','saved watches market data health automation', 'officer');
  add('rewards','Rewards & Credits Owed','rewards/','Member workspace','View your reward ledger','credits rewards payment payout owed balances', 'member');
  add('pathway','My Pathway','pathway/','Account','Personal goals and next steps','training progression personal', 'member');
  add('pursuits','Mongrel Pursuits','pursuits/','Account','Activities you enjoy with the pack','personal interests activities', 'member');
  add('profile','My Profile','profile/','Account','Roster identity and showcase','profile edit commander', 'member');
  add('connections','Scout & Frontier Connection','member/#member-connections','Member workspace','Desktop and account connections','scout reporting frontier capi account sync telemetry', 'member');
  add('setup','Mongrel Tools Setup','mongrel-tools/#quick-start','Resources','Set up Scout and Advanced HUD','scout hud install updater download setup');
  add('officer','Officer Tools','member/#member-officer-tools','Command','Leadership resources','officer leadership administration', 'officer');
  add('wolf','Wolf BGS Control','wolf-bgs/','Command','Admin intelligence and strategic assessment','wolf admin bgs historical intelligence system control deck', 'admin');
  add('bgs-assessment','Strategic Assessment','wolf-bgs/#strategic-assessment','Wolf BGS Control','Review strategic recommendations','assessment strategic priority planning bgs', 'admin');
  add('bgs-system-deck','BGS System Control Deck','wolf-bgs/#bgs-control-deck','Wolf BGS Control','Inspect and manage individual systems','system control deck influence faction', 'admin');
  add('bgs-alerts','BGS Faction Alerts','wolf-bgs/#faction-alerts','Wolf BGS Control','Review faction changes and risks','faction alerts warning risk', 'admin');
  add('bgs-history','BGS Historical Intelligence','wolf-bgs/#bgs-sampled-archive','Wolf BGS Control','Inspect historical samples and activity','historical archive activity history', 'admin');
  add('assistant-gaps','Assistant Knowledge Gaps','assistant-gaps/','Administration','Review unanswered questions','assistant knowledge gaps admin', 'admin');
  add('knowledge-workshop','Knowledge Workshop','knowledge-workshop/','Administration','Maintain squad knowledge','knowledge workshop curate assistant admin', 'admin');
  add('discord-onboarding','Discord Onboarding','discord-onboarding/','Administration','Manage Discord onboarding','discord onboarding membership admin', 'admin');
  add('applications','Recruitment Applications','applications/','Command','Review recruitment applications','officer recruitment', 'officer');
  add('manual','Mongrel Field Manual','guides/','Resources','Guides for activities and mechanics','guides field manual learning');
  add('pvp-guide','Combat & PvP Field Manual','guides/pvp/','Resources','Combat techniques and training','combat pvp guide survival duel pips weapons');
  add('ax-guide','AX Combat Field Manual','guides/ax/','Resources','Anti-Xeno combat techniques','ax thargoid interceptor scout guide field manual');
  add('engineering','Engineering','guides/engineering/','Resources','Build philosophy and module modification','materials engineers upgrades modifications ships suit weapons wishlist');
  add('reference','Reference Database','guides/reference/','Resources','Look up exact mechanics','reference database rules');
  add('glossary','Glossary','guides/glossary/','Resources','Acronyms and Elite terminology','terms definitions');
  add('orrery','System Orrery','orrery/','Resources','Interactive 3D bodies and locations','system map planets orrery');
  add('ships','Ship Catalogue','ships/','Resources','Mongrel builds and EDSY links','ship builds loadouts outfitting');
  add('tools','Mongrel Tools','mongrel-tools/','Resources','Scout, Advanced HUD and downloads','software installer overlay updater');
  add('toolbox','Mongrel Toolbox','guides/resources/','Resources','External specialist apps and databases','inara spansh tools resources');
  add('assistant','Ask the Mongrels','assistant/','Resources','Ask a question and find squad knowledge','assistant help');
  add('about','About the Mongrels','about/','Community','History, identity and squad rules','rules structure ranks about');
  add('announcements','Announcements','announcements/','Community','Official squad notices','news announcements');
  add('newsroom','Newsroom','newsroom/','Community','The Morning Walk and dispatches','news stories');
  add('roster','Squadron Roster','members/','Community','Members, specialties and profiles','roster commanders members');
  add('gallery','Gallery','gallery/','Community','Ships, operations and discoveries','photos screenshots pictures');
  add('discord','Discord','https://discord.com/invite/EWWKJrfAFJ','Community','Day-to-day squad coordination','discord chat community');
  add('join','Join Us','recruitment/','Getting started','Recruitment and joining the Regiment','join recruit apply recruitment');

  let access = 'public';
  const ranks = {public:0,member:1,officer:2,admin:3};
  const permitted = item => ranks[access] >= ranks[item.audience];
  const external = item => /^https:\/\//.test(item.path);
  const href = item => external(item) ? item.path : root(item.path);
  const normalizedPath = path => path.replace(/(?:\/index\.html|\/$)/i,'') || '/';
  const current = item => {
    if (external(item)) return false;
    const url = new URL(href(item),location.href);
    return normalizedPath(url.pathname) === normalizedPath(location.pathname) && (!url.hash || url.hash === location.hash);
  };
  function currentSection() {
    const path = location.pathname.toLowerCase();
    if (/\/start(?:\/|$)/.test(path)) return 'start';
    if (/\/(activities|pvp|trading)(?:\/|$)/.test(path)) return 'activities';
    if (/\/(operations|projects|carriers|escort|member|rewards|wolf-bgs|applications|discord-onboarding|assistant-gaps|knowledge-workshop)(?:\/|$)/.test(path)) return 'command';
    if (/\/(guides|ships|assistant|orrery|mongrel-tools)(?:\/|$)/.test(path)) return 'resources';
    if (/\/(about|members|gallery|announcements|newsroom)(?:\/|$)/.test(path)) return 'community';
    if (/\/(recruitment|apply)(?:\/|$)/.test(path)) return 'join';
    return '';
  }
  const link = (id, withNote = false, cls = '') => {
    const item = destinations[id];
    if (!item || !permitted(item)) return '';
    return `<a class="${cls}" data-nav-destination="${id}" href="${escapeHtml(href(item))}"${external(item) ? ' target="_blank" rel="noopener noreferrer"' : ''}${current(item) ? ' aria-current="page"' : ''}>${escapeHtml(item.title)}${withNote ? `<small>${escapeHtml(item.note)}</small>` : ''}</a>`;
  };
  function group(label,key,columns,footer='') {
    const groups = columns.map(([title,ids]) => [title,ids.filter(id => permitted(destinations[id]))]).filter(([,ids])=>ids.length);
    return `<details class="nav-group${currentSection()===key?' is-current':''}" data-nav-key="${key}"><summary>${label}</summary><div class="nav-mega${groups.length === 2 ? ' nav-mega-two' : ''}"><button type="button" class="nav-mega-back" data-nav-back>← All categories</button>${groups.map(([title,ids])=>`<div class="nav-mega-column"><span class="nav-mega-label">${title}</span>${ids.map(id=>link(id,true)).join('')}</div>`).join('')}${footer ? `<div class="nav-mega-footer">${footer}</div>` : ''}</div></details>`;
  }
  const groups = () => [...nav.querySelectorAll('details.nav-group')];
  const closeGroups = except => groups().forEach(g => {if(g!==except)g.open=false;});
  const compactNav = () => matchMedia('(max-width:1060px)').matches;
  const desktopHoverNav = matchMedia('(min-width:1061px) and (hover:hover) and (pointer:fine)');
  const hoverTimers = new WeakMap();
  const hoverOpened = new WeakSet();
  const clearHover = menu => {clearTimeout(hoverTimers.get(menu));hoverTimers.delete(menu);};
  let memberMenu = null;
  const closeDrawer = () => {
    nav.classList.remove('open');
    button?.setAttribute('aria-expanded','false');
    closeGroups();
  };
  function bindHover(menu) {
    menu.addEventListener('pointerenter',()=>{
      if(!desktopHoverNav.matches)return;
      clearHover(menu);if(!menu.open){hoverOpened.add(menu);menu.open=true;}
    });
    menu.addEventListener('pointerleave',()=>{
      if(!desktopHoverNav.matches)return;
      clearHover(menu);
      hoverTimers.set(menu,setTimeout(()=>{
        hoverTimers.delete(menu);
        if(desktopHoverNav.matches && !menu.contains(document.activeElement)){hoverOpened.delete(menu);menu.open=false;}
      },200));
    });
    menu.querySelector(':scope > summary')?.addEventListener('click',event=>{
      if(desktopHoverNav.matches && menu.open && hoverOpened.has(menu)){
        hoverOpened.delete(menu);event.preventDefault(); // First click pins a hover-open menu.
      }
    });
    menu.addEventListener('toggle',()=>{if(!menu.open)hoverOpened.delete(menu);});
    menu.addEventListener('focusin',()=>clearHover(menu));
    menu.addEventListener('focusout',event=>{
      if(desktopHoverNav.matches && event.relatedTarget && !menu.contains(event.relatedTarget) && !menu.matches(':hover'))menu.open=false;
    });
  }
  function renderNavigation() {
    // Session updates can arrive while a guest menu is in use. Keep its open category
    // and restore the focused destination instead of discarding keyboard position.
    const openKey = groups().find(g=>g.open)?.dataset.navKey;
    const focused = nav.contains(document.activeElement) ? document.activeElement : null;
    const focusKey = focused?.dataset.navDestination;
    const focusGroup = focused?.closest('.nav-group')?.dataset.navKey;
    nav.innerHTML = `
      ${link('start')}
      ${group('Activities','activities',[
        ['Combat',['combat','pvp','ax']],
        ['Industry & Discovery',['mining','rhino','trade','exploration']],
        ['Galaxy & Frontier',['bgs','colonization','powerplay']]
      ],link('activities',true,'nav-overview-link'))}
      ${group('Command','command',[
        ['Current Squadron Work',['mission','orders','scoutjobs','projects']],
        ['Logistics & Support',['coordination','carriers','carrier-management','escort','opsmanual','portal']],
        ['Member Operations',['logistics','wing','staging','rewards','wolf','officer','applications']]
      ])}
      ${group('Resources','resources',[
        ['Learn & Look Up',['manual','engineering','pvp-guide','ax-guide','reference','glossary']],
        ['Build & Tools',['orrery','ships','tools','toolbox','assistant']]
      ])}
      ${group('Community','community',[
        ['The Pack',['about','announcements','newsroom','roster','gallery']],
        ['Connect',['discord','join']]
      ])}
      ${link('join')}
      ${link('assistant',false,'command-compact-assistant-link')}`;
    groups().forEach(g=>{
      bindHover(g);
      const summary=g.querySelector(':scope > summary');
      summary.addEventListener('click',event=>{
        if(!compactNav())return;
        event.preventDefault();
        if(g.open){g.open=false;nav.scrollTop=0;return;}
        closeGroups(g);g.open=true;nav.scrollTop=0;
        if(memberMenu)memberMenu.open=false;
      });
      g.querySelector('[data-nav-back]').addEventListener('click',()=>{
        g.open=false;nav.scrollTop=0;summary.focus();
      });
      g.addEventListener('toggle',()=>{
        if(!g.open)return;
        closeGroups(g);
        if(memberMenu)memberMenu.open=false;
        if(compactNav())nav.scrollTop=0;
      });
      if(g.dataset.navKey===openKey)g.open=true;
    });
    if(focused){
      const target=focusKey?nav.querySelector(`[data-nav-destination="${focusKey}"]`):focusGroup?nav.querySelector(`[data-nav-key="${focusGroup}"]>summary`):null;
      target?.focus({preventScroll:true});
    }
  }

  const sheet=document.createElement('link');
  sheet.rel='stylesheet';sheet.href=root('css/navigation-v2.css?v=13');sheet.dataset.navigationV2='true';
  if(!document.querySelector('link[data-navigation-v2]'))document.head.append(sheet);
  const designSheet=document.createElement('link');
  designSheet.rel='stylesheet';designSheet.href=root('css/command-ui.css?v=2');
  if(!document.querySelector('link[data-command-ui]')){designSheet.dataset.commandUi='true';document.head.append(designSheet);}
  header.classList.add('site-header-v2','site-header-command');
  headerWrap.classList.add('nav-wrap-v2');
  nav.classList.add('nav-links-v2');
  nav.setAttribute('aria-label','Main navigation');
  if(!nav.id)nav.id='mongrel-main-navigation';
  button?.setAttribute('aria-controls',nav.id);
  renderNavigation();

  const controls=document.createElement('div');
  controls.className='command-header-actions';
  const finderButton=document.createElement('button');
  finderButton.type='button';finderButton.className='command-finder-trigger';
  finderButton.setAttribute('aria-label','Find a page or tool');
  finderButton.setAttribute('aria-haspopup','dialog');
  finderButton.innerHTML='<span class="command-search-icon" aria-hidden="true"></span><span class="command-find-label">Find</span>';
  finderButton.title='Find a page or tool (Ctrl / ⌘ + K)';
  controls.append(finderButton);
  const assistantLink=document.createElement('a');
  assistantLink.href=href(destinations.assistant);
  assistantLink.className='command-assistant-link';
  assistantLink.dataset.navDestination='assistant';
  assistantLink.textContent='Ask';
  assistantLink.setAttribute('aria-label','Ask the Mongrels');
  controls.append(assistantLink);
  const portalLink=document.createElement('a');
  portalLink.href=href(destinations.portal);portalLink.className='command-portal-link';
  portalLink.innerHTML='<span class="command-portal-full">Member Login</span><span class="command-portal-compact" aria-hidden="true">Login</span>';
  portalLink.setAttribute('aria-label','Member Login');
  portalLink.setAttribute('data-member-access','');
  if(current(destinations.portal))portalLink.setAttribute('aria-current','page');
  controls.append(portalLink);
  headerWrap.insertBefore(controls,button || nav);

  const dialog=document.createElement('dialog');
  dialog.className='command-finder';
  dialog.setAttribute('aria-labelledby','command-finder-title');
  dialog.innerHTML=`
    <div class="command-finder-head"><div><h2 id="command-finder-title">Find a page or tool</h2><p id="command-finder-description">Search by activity, feature or familiar term.</p></div><button type="button" class="command-finder-close" aria-label="Close finder">×</button></div>
    <label class="command-finder-field"><span class="command-search-icon" aria-hidden="true"></span><input type="search" aria-label="Search pages and tools" aria-describedby="command-finder-description" placeholder="e.g. wing mining, Platinum, Rhino" autocomplete="off" maxlength="120"></label>
    <p class="command-finder-meta" role="status" aria-live="polite"></p>
    <ul class="command-finder-results" aria-label="Matching destinations"></ul>
    <div class="command-finder-foot"><span>↑ ↓ to browse · Enter to open</span><span>Esc to close</span></div>`;
  document.body.append(dialog);
  const input=dialog.querySelector('input');
  const results=dialog.querySelector('ul');
  const meta=dialog.querySelector('[role=status]');
  const normalize=value=>String(value).normalize('NFKD').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
  function matches(query) {
    const available=Object.values(destinations).filter(permitted);
    const q=normalize(query);
    if(!q){
      const ids=access==='public'?['start','activities','mission','trade','manual','tools','assistant']:['portal','orders','logistics','commodity','rewards','connections','assistant'];
      return ids.map(id=>destinations[id]).filter(permitted);
    }
    const tokens=q.split(' ');
    return available.map(item=>{
      const title=normalize(item.title), words=normalize(item.keywords), all=normalize([item.title,item.keywords,item.area,item.note].join(' '));
      if(!tokens.every(token=>all.includes(token)))return {item,score:-1};
      const score=(title===q?100:title.startsWith(q)?60:title.includes(q)?35:0)+(words.split(' ').includes(q)?18:words.includes(q)?10:0)+tokens.filter(token=>title.includes(token)).length*5;
      return {item,score};
    }).filter(x=>x.score>=0).sort((a,b)=>b.score-a.score||a.item.title.localeCompare(b.item.title)).map(x=>x.item);
  }
  function renderFinder(){
    const found=matches(input.value);
    // Colonization projects and general projects share a page but have distinct
    // terminology. Results show a single entry per destination URL.
    const seen=new Set();
    const items=found.filter(item=>{if(seen.has(item.path))return false;seen.add(item.path);return true;}).slice(0,12);
    meta.textContent=input.value.trim()?items.length?`${items.length} matching destination${items.length===1?'':'s'}`:'No matching destinations. Try a different term.':'Quick access';
    results.innerHTML=items.map(item=>`<li><a data-nav-destination="${item.id}" href="${escapeHtml(href(item))}"${external(item)?' target="_blank" rel="noopener noreferrer"':''}><span><strong>${escapeHtml(item.title)}</strong><small>${escapeHtml(item.area)} · ${escapeHtml(item.note)}</small></span><span class="command-result-arrow" aria-hidden="true">↗</span></a></li>`).join('');
  }
  let finderReturn=null;
  function openFinder(trigger=finderButton){
    if(dialog.open)return;
    finderReturn=trigger?.isConnected?trigger:finderButton;
    closeDrawer();
    if(memberMenu)memberMenu.open=false;
    input.value='';renderFinder();
    dialog.showModal();input.focus();
  }
  finderButton.addEventListener('click',()=>openFinder(finderButton));
  dialog.querySelector('.command-finder-close').addEventListener('click',()=>dialog.close());
  dialog.addEventListener('click',event=>{
    if(event.target===dialog){
      const r=dialog.getBoundingClientRect();
      if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)dialog.close();
    }
  });
  dialog.addEventListener('close',()=>{const target=finderReturn?.isConnected&&finderReturn.getClientRects().length?finderReturn:finderButton;target.focus({preventScroll:true});});
  input.addEventListener('input',renderFinder);
  dialog.addEventListener('keydown',event=>{
    if(event.key==='Escape'){event.preventDefault();event.stopPropagation();dialog.close();return;}
    const links=[...results.querySelectorAll('a')];
    const index=links.indexOf(document.activeElement);
    if(event.key==='Enter' && document.activeElement===input && links.length){event.preventDefault();links[0].click();}
    if(!['ArrowDown','ArrowUp'].includes(event.key)||!links.length)return;
    event.preventDefault();
    if(event.key==='ArrowDown')links[index<0?0:(index+1)%links.length].focus();
    else if(index<=0)input.focus();
    else links[index-1].focus();
  });
  results.addEventListener('click',event=>{if(event.target.closest('a'))dialog.close();});
  document.addEventListener('keydown',event=>{
    // Let an explicitly opened assistant handle its own keyboard interaction.
    if(document.querySelector('.mongrel-assistant-panel:not([hidden])'))return;
    // Avoid taking over the browser's shortcut inside another modal/editor.
    if((event.ctrlKey||event.metaKey)&&!event.altKey&&event.key.toLowerCase()==='k'){
      if(document.querySelector('dialog[open]:not(.command-finder)')||document.body.classList.contains('project-editor-open')||document.body.classList.contains('assistant-open'))return;
      event.preventDefault();openFinder(document.activeElement);return;
    }
    if(event.key==='Escape'&&!dialog.open){
      const active=groups().find(g=>g.open);
      const drawer=nav.classList.contains('open');
      const account=memberMenu?.open;
      closeDrawer();if(memberMenu)memberMenu.open=false;
      if(drawer)button?.focus();
      else if(account)memberMenu.querySelector('summary')?.focus();
      else active?.querySelector('summary')?.focus();
    }
  });
  button?.addEventListener('click',()=>{
    const open=nav.classList.toggle('open');
    button.setAttribute('aria-expanded',String(open));
    if(open)nav.scrollTop=0;else closeGroups();
    if(memberMenu)memberMenu.open=false;
  });
  nav.addEventListener('click',event=>{
    if(event.target.closest('a'))closeDrawer();
  });
  document.addEventListener('click',event=>{
    if(!nav.contains(event.target)&&!button?.contains(event.target))closeDrawer();
    if(memberMenu&&!memberMenu.contains(event.target))memberMenu.open=false;
  });
  window.addEventListener('hashchange',()=>{
    document.querySelectorAll('[data-nav-destination]').forEach(a=>{
      const item=destinations[a.dataset.navDestination];
      if(item&&current(item))a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
    });
  });

  // Keep long manuals navigable on narrow screens without changing their links.
  const headerHeight=()=>Math.ceil(header.getBoundingClientRect().height);
  const main=document.querySelector('main');
  if(main){
    if(!main.id)main.id='mongrel-main-content';
    const skip=document.createElement('a');
    skip.className='command-skip-link';skip.href='#'+main.id;skip.textContent='Skip to main content';
    skip.addEventListener('click',event=>{
      event.preventDefault();
      if(!main.hasAttribute('tabindex'))main.setAttribute('tabindex','-1');
      main.focus({preventScroll:true});
      window.scrollTo(0,Math.max(0,main.getBoundingClientRect().top+window.scrollY-headerHeight()));
    });
    header.before(skip);
  }
  document.querySelectorAll('nav.guide-shortcuts').forEach((sections,index)=>{
    const list=sections.querySelector(':scope > .container');
    if(!list)return;
    const links=[...list.querySelectorAll('a')];
    if(!list.id)list.id='command-guide-sections-'+index;
    const toggle=document.createElement('button');
    toggle.type='button';toggle.className='command-guide-toggle';
    toggle.setAttribute('aria-expanded','false');toggle.setAttribute('aria-controls',list.id);
    toggle.textContent='On this page';
    sections.classList.add('command-guide-sections');sections.prepend(toggle);
    const compact=matchMedia('(max-width:900px)');
    const close=(restore=false)=>{
      toggle.setAttribute('aria-expanded','false');
      if(restore&&compact.matches)toggle.focus({preventScroll:true});
    };
    toggle.addEventListener('click',()=>{
      const expanded=toggle.getAttribute('aria-expanded')!=='true';
      toggle.setAttribute('aria-expanded',String(expanded));
      // The first opening can be near the bottom of a tall hero. Bring the
      // sticky picker into view so the user sees the section choices at once.
      if(expanded&&compact.matches){
        const distance=sections.getBoundingClientRect().top-headerHeight();
        if(distance>1)window.scrollTo({top:window.scrollY+distance,behavior:'instant'});
      }
    });
    document.addEventListener('click',event=>{if(!sections.contains(event.target))close();});
    sections.addEventListener('keydown',event=>{if(event.key==='Escape'&&toggle.getAttribute('aria-expanded')==='true'){event.stopPropagation();close(true);}});
    compact.addEventListener('change',()=>close());
    const targetFor=link=>{
      if(!link.getAttribute('href')?.startsWith('#'))return null;
      try{return document.getElementById(decodeURIComponent(link.hash.slice(1)));}catch{return null;}
    };
    const targets=links.map(targetFor).filter(Boolean);
    targets.forEach(target=>target.classList.add('command-guide-target'));
    const measure=()=>{
      sections.style.setProperty('--command-guide-header',headerHeight()+'px');
      const offset=headerHeight()+sections.getBoundingClientRect().height+14;
      targets.forEach(target=>target.style.setProperty('--command-guide-offset',offset+'px'));
    };
    if(window.ResizeObserver){
      const observer=new ResizeObserver(measure);observer.observe(header);observer.observe(sections);
    }
    measure();
    const sync=()=>links.forEach(link=>{
      if(targetFor(link)&&link.hash===location.hash)link.setAttribute('aria-current','location');
      else link.removeAttribute('aria-current');
    });
    links.forEach(link=>link.addEventListener('click',event=>{
      if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
      const target=targetFor(link);
      close();measure();
      if(target&&compact.matches){
        if(!target.hasAttribute('tabindex'))target.setAttribute('tabindex','-1');
        target.focus({preventScroll:true});
      }
    }));
    window.addEventListener('hashchange',sync);sync();
  });

  // Trading sections are initially hidden by their *existing* authorization/load path.
  // Observe only the explicitly indexed target on this page, then reveal the anchor
  // once that path makes it visible. Never change hidden/permission flags ourselves.
  let anchorObserver;
  function honorTradeAnchor(){
    anchorObserver?.disconnect();
    if(!/\/trading(?:\/|$)/i.test(location.pathname))return;
    const id=location.hash.slice(1);
    if(!['commodity-search','trade-loops','community-goals','trade-control'].includes(id))return;
    const target=document.getElementById(id);
    if(!target)return;
    const reveal=()=>{
      if(target.hidden)return;
      anchorObserver?.disconnect();
      if(location.hash==='#'+id)requestAnimationFrame(()=>target.scrollIntoView({block:'start',behavior:'auto'}));
    };
    if(target.hidden){anchorObserver=new MutationObserver(reveal);anchorObserver.observe(target,{attributes:true,attributeFilter:['hidden']});}
    else reveal();
  }
  window.addEventListener('hashchange',honorTradeAnchor);
  honorTradeAnchor();

  function applySession(session) {
    if(!session?.authenticated)return false;
    access=session.access==='site_admin'?'admin':['member','officer'].includes(session.access)?session.access:'public';
    if(access!=='public'){
      portalLink.innerHTML='<span class="command-portal-full">Member Portal</span><span class="command-portal-compact" aria-hidden="true">Portal</span>';
      portalLink.setAttribute('aria-label','Member Portal');
      portalLink.classList.add('is-authenticated');
      document.querySelectorAll('[data-member-home-link]').forEach(a=>{a.textContent='Open Member Portal';});
    }
    portalLink.removeAttribute('data-member-access');
    memberMenu=document.createElement('details');
    memberMenu.className='member-access-menu';
    memberMenu.setAttribute('data-member-access','');
    memberMenu.innerHTML=`<summary aria-label="Account: ${escapeHtml(session.displayName||'Member')}"><span class="command-account-icon" aria-hidden="true"></span><span class="command-account-label">Account</span></summary>
      <div class="member-access-menu-panel"><div class="command-account-identity"><strong>${escapeHtml(session.displayName||'Member')}</strong><small>${escapeHtml(session.accessLabel||'Account')}</small></div>
      ${['pathway','pursuits','profile','rewards','connections','wolf'].map(id=>link(id,true)).join('')}
      <a class="member-access-signout" href="/api/auth/logout?return=%2F">Sign Out</a></div>`;
    controls.append(memberMenu);bindHover(memberMenu);
    memberMenu.addEventListener('toggle',()=>{if(memberMenu.open)closeDrawer();});
    renderNavigation();
    if(dialog.open)renderFinder();
    return true;
  }
  const fetchSession=()=>fetch(`/api/auth/session?_=${Date.now()}`,{credentials:'same-origin',headers:{Accept:'application/json'},cache:'no-store'}).then(response=>response.ok?response.json():null);
  const callbackJustReturned=new URLSearchParams(location.search).get('login')==='success';
  (async()=>{
    for(const delay of callbackJustReturned?[0,250,700]:[0]){
      if(delay)await new Promise(resolve=>setTimeout(resolve,delay));
      const session=await fetchSession().catch(()=>null);
      if(applySession(session))return;
    }
  })();
})();


/* Shared formatted integer inputs */
(() => {
  const rawInteger=value=>String(value??'').replace(/[^0-9]/g,'');
  const numberValue=value=>{
    const digits=rawInteger(value);
    return digits?Number(digits):0;
  };
  const format=input=>{
    if(!input||!input.matches('input[data-number-format]'))return;
    const digits=rawInteger(input.value).replace(/^0+(?=\d)/,'');
    if(!digits){input.value='';return;}
    const max=Number(input.dataset.numberMax)||Number.MAX_SAFE_INTEGER;
    const value=Math.min(Number(digits),max);
    input.value=Number.isFinite(value)?Math.trunc(value).toLocaleString('en-US'):'';
  };
  document.querySelectorAll('input[data-number-format]').forEach(format);
  document.addEventListener('input',event=>{
    const input=event.target.closest?.('input[data-number-format]');
    if(input)format(input);
  });
  window.MongrelNumbers={value:numberValue,format};
})();
