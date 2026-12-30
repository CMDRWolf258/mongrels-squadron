/* Presentation-only routing for Trader's Outpost. Existing controllers own all
 * hidden/access flags, reads, results, drafts and editor lifetimes. */
(() => {
  const root=document.querySelector('[data-trade-workspaces]');
  const bar=root?.querySelector('[data-trade-navigation]');
  if(!root||!bar)return;
  const sections=[...root.querySelectorAll('[data-trade-view]')];
  const links=[...root.querySelectorAll('[data-trade-link]')];
  const directory=root.querySelector('[data-trade-directory]');
  const notice=root.querySelector('[data-trade-notice]');
  const routes=Object.freeze({
    'trade-overview':'overview','station-stock':'equipment','commodity-search':'market','market-matches':'market',
    'commodity-sourcing':'market','trade-loops':'loops','trade-routes':'routes',
    'squad-trade-board':'routes','member-trade-board':'routes','construction-workspace':'colonization',
    'colonization-jobs':'colonization','community-goals':'cg','trade-control':'officer'
  });
  const anchors=Object.freeze({
    overview:'trade-overview',equipment:'station-stock',market:'commodity-search',loops:'trade-loops',
    routes:'trade-routes',colonization:'construction-workspace',cg:'community-goals',officer:'trade-control'
  });
  const gates=Object.freeze({
    market:root.querySelector('[data-trade-market]'),
    equipment:root.querySelector('[data-trade-market]'),
    loops:root.querySelector('[data-trade-loops]'),
    cg:root.querySelector('[data-trade-cg]'),
    officer:root.querySelector('[data-trade-control]')
  });
  const summaries=root.querySelector('[data-market-summary-row]');
  const plan=root.querySelector('[data-sourcing-planner]');
  const resultJumps=root.querySelector('[data-trade-result-jumps]');
  const planJump=root.querySelector('[data-trade-plan-link]');
  let current='overview', waitingForId='',renderedRequest='';
  function allowed(view){return !Object.hasOwn(gates,view)||Boolean(gates[view]&&!gates[view].hidden);}
  function resolve(id){
    if(Object.hasOwn(routes,id))return routes[id];
    if(id.startsWith('cg-'))return'cg';
    if(id.startsWith('watch-'))return'officer';
    if(id.startsWith('trade-')&&id.length>6)return'routes';
    return null;
  }
  function decode(raw){try{return decodeURIComponent(raw.replace(/^#/,''));}catch{return'';}}
  function requestId(){
    const hash=decode(location.hash);
    if(resolve(hash))return hash;
    // Existing profile member links may contain only ?member=.
    const query=new URLSearchParams(location.search);
    if(query.get('member'))return'member-trade-board';
    if(query.get('wmm')==='1'||query.get('operation')==='1')return'commodity-search';
    return'trade-overview';
  }
  function updateOffsets(){
    const header=document.querySelector('.site-header');
    const headerHeight=header?.getBoundingClientRect().height||0;
    const sticky=getComputedStyle(bar).position==='sticky';
    root.style.setProperty('--trade-header-height',Math.ceil(headerHeight)+'px');
    root.style.setProperty('--trade-scroll-offset',Math.ceil(headerHeight+(sticky?bar.getBoundingClientRect().height:0)+12)+'px');
  }
  function sectionFor(view){return document.getElementById(anchors[view]);}
  function revealDetails(view,id){
    const selector={market:'.trade-market-disclosure',loops:'.trade-loop-disclosure',officer:'[data-trade-control-details]'}[view];
    const details=selector&&sectionFor(view)?.querySelector(selector);
    if(details)details.open=true;
    if(id==='commodity-sourcing'&&plan&&!plan.hidden)plan.open=true;
  }
  function visibleTarget(id,view){
    const target=document.getElementById(id);
    if(!target||target.closest('[hidden],[data-trade-inactive]'))return sectionFor(view);
    return target;
  }
  function scrollTo(id,view){
    updateOffsets();
    const target=visibleTarget(id,view);
    if(target&&!target.closest('[hidden],[data-trade-inactive]'))target.scrollIntoView({block:'start',behavior:'instant'});
  }
  function updateLinks(){
    links.forEach(link=>{
      const view=link.dataset.tradeLink;
      link.hidden=!allowed(view);
      if(bar.contains(link)){
        if(view===current)link.setAttribute('aria-current','location');
        else link.removeAttribute('aria-current');
      }
    });
  }
  function sync({scroll=false}={}){
    const id=requestId(),requested=resolve(id)||'overview',ready=allowed(requested);
    const next=ready?requested:'overview';
    const changed=next!==current||id!==renderedRequest;
    current=next;renderedRequest=id;
    sections.forEach(section=>section.toggleAttribute('data-trade-inactive',section.dataset.tradeView!==current));
    root.dataset.tradeActive=current;
    revealDetails(current,id);
    updateLinks();
    notice.hidden=ready;
    notice.textContent=ready?'':'This trade tool is not available yet. It may still be loading or require approved squadron access. Sign in or check your access if it remains unavailable.';
    if(document.activeElement?.closest('[data-trade-inactive]')){
      bar.querySelector('[aria-current="location"]')?.focus({preventScroll:true});
    }
    refreshFilters();
    updateOffsets();
    const target=document.getElementById(id);
    waitingForId=ready&&(!target||target.closest('[hidden]'))?id:'';
    if(scroll||changed)requestAnimationFrame(()=>{
      if(requestId()===id&&current===next)scrollTo(ready?id:'trade-overview',next);
    });
  }
  function samePage(url){
    const path=p=>p.replace(/\/index\.html$/,'/').replace(/\/$/,'');
    return url.origin===location.origin&&path(url.pathname)===path(location.pathname)&&url.search===location.search;
  }
  document.addEventListener('click',event=>{
    if(event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.altKey||event.shiftKey)return;
    const link=event.target.closest('a[href]');
    if(!link||link.target&&link.target!=='_self'||link.hasAttribute('download'))return;
    let url;try{url=new URL(link.href);}catch{return;}
    if(!samePage(url))return;
    if(!url.hash){
      // A global Trader's Outpost link is an Overview shortcut on this document.
      event.preventDefault();
      if(location.hash!=='#trade-overview')location.hash='trade-overview';
      else sync({scroll:true});
      return;
    }
    if(!resolve(decode(url.hash)))return;
    // Native hash navigation preserves browser history and global finder updates.
    // A repeated hash needs an explicit scroll because there is no hashchange.
    if(url.hash===location.hash){event.preventDefault();sync({scroll:true});}
  });
  window.addEventListener('hashchange',()=>sync({scroll:true}));
  function refreshFilters(){
    const selected=selector=>{
      const field=root.querySelector(selector);
      return field?.selectedOptions?.[0]?.textContent?.trim()||'—';
    };
    const marketPrice=root.querySelector('[data-market-price]');
    const buy=root.querySelector('[data-market-direction]')?.value==='buy';
    const cap=marketPrice?.value.trim();
    const market=root.querySelector('[data-trade-filter-summary="market"]');
    if(market)market.textContent=[
      cap?(buy?'Max ':'Min ')+cap+' Cr':'Any price',
      'Carriers: '+selected('[data-market-carriers]'),
      selected('[data-market-priority]'),selected('[data-market-age]'),
      selected('[data-market-sort]')
    ].join(' · ');
    const loops=root.querySelector('[data-trade-filter-summary="loops"]');
    const age=root.querySelector('[data-loop-age]');
    const threshold=root.querySelector('[data-loop-threshold]')?.value;
    if(loops)loops.textContent=[
      'Carriers: '+selected('[data-loop-carriers]'),
      selected('[data-loop-priority]'),
      age?.disabled?'Routine scouting policy':selected('[data-loop-age]'),
      'Alert: '+(threshold||'—')+'%'
    ].join(' · ');
  }
  function refreshOutput(){
    if(resultJumps)resultJumps.hidden=Boolean(summaries?.hidden);
    if(planJump)planJump.hidden=Boolean(plan?.hidden);
    if(waitingForId){
      const id=waitingForId,target=document.getElementById(id);
      if(requestId()===id&&target&&!target.closest('[hidden],[data-trade-inactive]')){
        waitingForId='';
        revealDetails(current,id);
        requestAnimationFrame(()=>{if(requestId()===id)scrollTo(id,current);});
      }
    }
  }
  const visibility=new MutationObserver(()=>{
    const requested=resolve(requestId())||'overview';
    const next=allowed(requested)?requested:'overview';
    if(next!==current)sync({scroll:true});else{updateLinks();refreshFilters();updateOffsets();}
    refreshOutput();
  });
  Object.values(gates).filter(Boolean).forEach(node=>visibility.observe(node,{attributes:true,attributeFilter:['hidden']}));
  [summaries,plan,root.querySelector('[data-colony-private]')].filter(Boolean).forEach(node=>visibility.observe(node,{attributes:true,attributeFilter:['hidden']}));
  const output=new MutationObserver(refreshOutput);
  ['#squadTradeGrid','#creditTradeGrid','[data-cg-list]','[data-trade-watch-list]'].forEach(sel=>{
    const node=root.querySelector(sel);if(node)output.observe(node,{childList:true});
  });
  // Native validation must be able to focus a field inside an advanced disclosure.
  root.addEventListener('invalid',event=>{
    const advanced=event.target.closest('[data-trade-advanced]');
    if(advanced)advanced.open=true;
  },true);
  root.addEventListener('input',()=>queueMicrotask(refreshFilters));
  root.addEventListener('change',()=>queueMicrotask(refreshFilters));
  if(typeof ResizeObserver==='function'){
    const resize=new ResizeObserver(updateOffsets);
    resize.observe(bar);
    const header=document.querySelector('.site-header');if(header)resize.observe(header);
  }
  window.addEventListener('resize',updateOffsets);
  bar.hidden=false;if(directory)directory.hidden=false;
  root.classList.add('trade-workspaces-ready');
  // Initial Overview stays at page top; explicit links land on the requested tool.
  const initial=requestId();renderedRequest=initial;
  sync({scroll:initial!=='trade-overview'||location.hash==='#trade-overview'});
  refreshOutput();
  window.MongrelTradeWorkspaces={
    refreshFilters,
    openMarket(){
      if(location.hash!=='#commodity-search')location.hash='commodity-search';
      sync({scroll:true});
    }
  };
})();
