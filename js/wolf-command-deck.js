/* Presentation-only workspace navigation. Existing BGS modules own all data
   reads, settings, order generation, permissions, and mutation actions. */
(() => {
  const root=document.querySelector('[data-wolf-private]');
  const stations=root?.querySelector('[data-wolf-deck-stations]');
  const pending=root?.querySelector('[data-wolf-deck-pending]');
  if(!root||!stations||!pending)return;

  const definitions=[
    {id:'daily-bgs-briefing',group:'command',selector:'#daily-bgs-briefing'},
    {id:'faction-alerts',group:'command',selector:'#faction-alerts'},
    {id:'strategic-assessment',group:'command',selector:'#strategic-assessment'},
    {id:'bgs-control-deck',group:'systems',selector:'#bgs-control-deck'},
    {id:'bgs-sampled-archive',group:'systems',selector:'#bgs-sampled-archive',title:'Historical Intelligence'},
    {id:'publish-queue',group:'orders',selector:'[data-daily-publish-panel]'},
    {id:'cycle-reports',group:'orders',selector:'[data-wolf-report-manager]',title:'Current cycle reports'},
    {id:'daily-order-history',group:'orders',selector:'#daily-order-history',title:'Daily order history'},
    {id:'scout-jobs-admin',group:'logistics',selector:'#scout-jobs-admin',title:'Scout jobs'},
    {id:'colonization-jobs',group:'logistics',inside:'#colonization-jobs',title:'Colonization jobs · test console'},
    {id:'colony-architects',group:'logistics',selector:'#colony-architects',title:'Colony architect registry'},
    {id:'colonization-history',group:'logistics',selector:'#colonization-history',title:'Colonization job history'},
    {id:'verification-review',group:'rewards',selector:'#verification-review',title:'Verification review'},
    {id:'reward-engine',group:'rewards',inside:'#reward-engine',title:'Reward engine & payments',explicit:true},
    {id:'reward-settings',group:'rewards',selector:'#reward-settings',title:'Reward administration'},
    {id:'scout-network-admin',group:'network',selector:'#scout-network-admin',title:'Scout network access'},
    {id:'discord-integration',group:'network',selector:'#discord-integration',title:'Discord channel routing'},
    {id:'control-room-health',group:'network',selector:'[data-wolf-health-section]',title:'Control room health'},
    {id:'system-defaults',group:'strategy',selector:'#system-defaults',title:'System defaults'},
    {id:'global-automation-defaults',group:'strategy',selector:'#global-automation-defaults',title:'Global automation defaults'},
    {id:'automation-rules',group:'strategy',selector:'[data-rules-section]',title:'Automation rules library'},
    {id:'mandalore-lab',group:'strategy',selector:'#mandalore-lab'},
  ];
  const byId=new Map(definitions.map(def=>[def.id,def]));
  // Never remove or replace an existing system card or panel. Keeping the
  // actual nodes also keeps module event handlers and local form state.
  const sections=new Map();
  const prepared=new WeakSet();
  const sectionVisibility=new MutationObserver(()=>render());
  const directDetails=section=>section.querySelector(':scope > .container > details');
  const findSection=def=>Array.from(root.children).find(el=>
    def.selector?el.matches(def.selector):Boolean(el.querySelector(def.inside)));
  const hashId=hash=>{try{return decodeURIComponent(String(hash||'').replace(/^#/,''));}catch{return '';}};
  const currentHash=()=>hashId(location.hash);
  function resolve(id){
    if(byId.has(id))return id;
    const target=document.getElementById(id);
    if(!target||!root.contains(target))return '';
    for(const [key,section] of sections)if(section.contains(target))return key;
    return '';
  }
  let lastHash=currentHash();
  register();
  let selected=resolve(lastHash)||'daily-bgs-briefing';
  let scrollRequested=Boolean(resolve(currentHash()));
  let scrollId=currentHash();

  function prepare(section,def){
    if(prepared.has(section))return;
    prepared.add(section);
    // A legacy module inserts Health immediately after the summary, ahead
    // of navigation. Preserve the existing node but keep every pane below it.
    if(section.compareDocumentPosition(stations)&Node.DOCUMENT_POSITION_FOLLOWING)pending.after(section);
    sectionVisibility.observe(section,{attributes:true,attributeFilter:['hidden']});
    section.dataset.wolfDeckPane=def.id;
    if(!document.getElementById(def.id))section.id=def.id;
    if(!def.title)return;
    const details=directDetails(section);
    const summary=details?.querySelector(':scope > summary');
    if(!details||!summary)return;
    const heading=document.createElement('div');
    heading.className='wolf-deck-panel-heading';
    const text=document.createElement('div');
    const title=document.createElement('h2');
    title.textContent=def.title;title.id='wolf-deck-title-'+def.id;text.append(title);
    const description=summary.querySelector('span > small')?.textContent?.trim();
    if(description){const p=document.createElement('p');p.textContent=description;text.append(p);}
    heading.append(text);
    // The report count is live, not a duplicated or stale decorative badge.
    const reportCount=summary.querySelector('.wolf-report-manager-count');
    if(reportCount)heading.append(reportCount);
    details.before(heading);
    details.classList.add('wolf-deck-panel');
    details.setAttribute('aria-labelledby',title.id);
    if(def.explicit){
      // Opening this legacy panel already runs an automatic reconcile POST.
      // Station navigation, restored hashes and back/forward MUST NOT open it.
      // Keep a deliberate, native user-activated disclosure for that action.
      details.classList.add('wolf-deck-explicit-panel');
      const b=summary.querySelector('b');
      const small=summary.querySelector('small');
      const label=()=>{
        if(b)b.textContent=details.open?'Close reward engine':'Open reward engine & reconcile';
        if(small)small.textContent=details.open
          ? 'Return to the reward workspace. Payment confirmation remains separate.'
          : 'Runs the existing automatic reconciliation before loading the ledger. No payment is confirmed by opening.';
      };
      label();details.addEventListener('toggle',label);
    }else{
      summary.hidden=true;
      details.classList.add('wolf-deck-auto-panel');
    }
  }

  function register(){
    for(const def of definitions){
      const section=findSection(def);
      if(!section)continue;
      sections.set(def.id,section);prepare(section,def);
    }
  }
  function isVisiblePane(key){
    if(selected===key)return true;
    // The assessment owns the full Command workspace while selected; the
    // existing briefing and alerts still share their original split view.
    if(selected==='strategic-assessment'||key==='strategic-assessment')return false;
    return byId.get(selected)?.group==='command'&&byId.get(key)?.group==='command';
  }
  function render(){
    register();
    const allowed=!root.hidden;
    document.body.classList.toggle('wolf-deck-authenticated',allowed);
    const group=byId.get(selected)?.group||'command';
    root.dataset.wolfDeckGroup=group;
    for(const def of definitions){
      const section=sections.get(def.id);
      if(!section)continue;
      const show=isVisiblePane(def.id);
      section.classList.toggle('wolf-deck-away',!show);
      const details=def.title&&directDetails(section);
      if(details){
        if(!show||!allowed){if(details.open)details.open=false;}
        else if(!def.explicit&&!details.open)details.open=true;
      }
    }
    for(const link of stations.querySelectorAll('[data-deck-group]')){
      if(link.dataset.deckGroup===group)link.setAttribute('aria-current','page');
      else link.removeAttribute('aria-current');
    }
    for(const sub of stations.querySelectorAll('[data-deck-subnav]')){
      sub.hidden=sub.dataset.deckSubnav!==group;
      for(const link of sub.querySelectorAll('[data-deck-tab]')){
        if(hashId(link.hash)===selected)link.setAttribute('aria-current','page');
        else link.removeAttribute('aria-current');
      }
    }
    const selectedSection=sections.get(selected);
    pending.hidden=Boolean(selectedSection&&!selectedSection.hidden);
    pending.textContent=selectedSection?.hidden?'This workspace is unavailable for the current session.': 'Waiting for this workspace to initialize…';
    if(allowed&&scrollRequested&&selectedSection&&!selectedSection.hidden){
      const target=document.getElementById(scrollId);
      const anchor=scrollId!==selected&&target&&selectedSection.contains(target)?target:selectedSection;
      scrollRequested=false;
      requestAnimationFrame(()=>anchor.scrollIntoView({block:'start',behavior:'auto'}));
    }
  }
  function activate(key,{push=false,scroll=true,anchor=key}={}){
    if(!byId.has(key))return false;
    selected=key;scrollRequested=scroll;scrollId=anchor;
    if(push&&currentHash()!==anchor)history.pushState(history.state,'','#'+encodeURIComponent(anchor));
    lastHash=currentHash();
    render();
    return true;
  }
  function restore(){
    register();
    const id=currentHash(),key=resolve(id);
    if(id===lastHash)return;
    lastHash=id;
    if(key)activate(key,{anchor:id,scroll:true});
    else if(!id)activate('daily-bgs-briefing',{scroll:false});
  }

  root.addEventListener('click',event=>{
    if(root.hidden||!(event.target instanceof Element))return;
    const open=event.target.closest('[data-deck-open-system]');
    if(open){
      event.preventDefault();
      const system=open.dataset.deckOpenSystem;
      if(system)window.dispatchEvent(new CustomEvent('wolf-bgs-open-system',{detail:{system}}));
      return;
    }
    // Preserve the native faction-alert filter handler and its scroll target.
    if(event.target.closest('[data-view-faction-alert]')){
      activate('bgs-control-deck',{push:true,scroll:false});return;
    }
    const link=event.target.closest('a[href^="#"]');
    if(!link||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
    const id=hashId(link.hash),key=resolve(id);
    if(!key)return;
    event.preventDefault();
    const fromPane=link.closest('[data-wolf-deck-pane]');
    activate(key,{push:true,anchor:id});
    // A link from an active pane may hide its own DOM. Keep keyboard focus
    // in the new workspace rather than dropping it back to the document.
    if(fromPane?.classList.contains('wolf-deck-away')){
      const section=sections.get(key);
      const heading=!section?.hidden&&section?.querySelector('h2');
      const destination=heading||stations.querySelector('[data-deck-tab][aria-current="page"]');
      if(destination){
        if(heading&&!heading.hasAttribute('tabindex'))heading.tabIndex=-1;
        destination.focus({preventScroll:true});
      }
    }
    const value=link.dataset.deckFilter;
    if(value){
      const filter=root.querySelector('[data-system-filter]');
      const search=root.querySelector('[data-system-search]');
      if(filter&&Array.from(filter.options).some(option=>option.value===value)){
        if(search)search.value='';
        filter.value=value;
        filter.dispatchEvent(new Event('change',{bubbles:true}));
      }
    }
  },true);
  // Queued-system links and the new intelligence links already use this
  // native action. Reveal the board before the existing handler scrolls.
  window.addEventListener('wolf-bgs-open-system',event=>{
    if(!root.hidden&&event.detail?.system)activate('bgs-control-deck',{push:true,scroll:false});
  },true);
  window.addEventListener('hashchange',restore);
  window.addEventListener('popstate',restore);

  // Several existing modules mount their own top-level panels asynchronously.
  // Observe only the immediate child list, not the high-volume system DOM.
  new MutationObserver(render).observe(root,{childList:true});
  new MutationObserver(render).observe(root,{attributes:true,attributeFilter:['hidden']});
  const header=document.querySelector('.site-header');
  if(typeof ResizeObserver==='function'){
    const measure=()=>{
      root.style.setProperty('--wolf-deck-header-height',Math.ceil(header?.getBoundingClientRect().height||80)+'px');
      root.style.setProperty('--wolf-deck-stations-height',Math.ceil(stations.getBoundingClientRect().height||0)+'px');
    };
    const resize=new ResizeObserver(measure);
    resize.observe(stations);if(header)resize.observe(header);measure();
  }
  // Progressive enhancement: if this script fails before initialization,
  // the original section/disclosure arrangement remains available.
  root.classList.add('wolf-deck-ready');
  stations.hidden=false;
  render();
})();
