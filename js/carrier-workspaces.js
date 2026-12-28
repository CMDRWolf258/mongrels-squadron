// Carrier workspaces are presentation only. The carrier controller continues
// to own API requests, permissions, editors, posts and the hauling planner.
(() => {
  const root=document.querySelector('[data-carrier-workspaces]');
  const nav=root?.querySelector('[data-carrier-nav]');
  if(!root||!nav)return;
  const panes=[...root.querySelectorAll('[data-carrier-view]')];
  const anchors=Object.freeze({overview:'carrier-overview',directory:'carrier-directory',coordination:'carrier-coordination',management:'carrier-management',help:'carrier-help'});
  const routes=Object.freeze({'carrier-overview':'overview','carrier-directory':'directory','squad-carrier':'directory','carrier-coordination':'coordination','carrier-management':'management','carrier-help':'help'});
  const get=id=>document.getElementById(id);
  const decode=hash=>{try{return decodeURIComponent(hash.slice(1));}catch{return '';}};
  const requestId=()=>{
    const id=decode(location.hash);
    if(Object.hasOwn(routes,id))return id;
    const query=new URLSearchParams(location.search);
    return query.get('member')||query.get('ownership')?'carrier-directory':'carrier-overview';
  };
  const offset=()=>{
    const h=Math.ceil(document.querySelector('.site-header')?.getBoundingClientRect().height||0);
    const sticky=getComputedStyle(nav).position==='sticky';
    root.style.setProperty('--carrier-header-height',h+'px');
    root.style.setProperty('--carrier-scroll-offset',Math.ceil(h+(sticky?nav.getBoundingClientRect().height:0)+12)+'px');
  };
  let current='overview',waitingForSquad=false;
  function sync(scroll=false){
    const id=requestId();current=routes[id]||'overview';
    panes.forEach(p=>p.toggleAttribute('data-carrier-inactive',p.dataset.carrierView!==current));
    root.dataset.carrierActive=current;
    nav.querySelectorAll('[data-carrier-link]').forEach(link=>{
      if(link.dataset.carrierLink===current)link.setAttribute('aria-current','location');
      else link.removeAttribute('aria-current');
    });
    if(document.activeElement?.closest('[data-carrier-inactive]'))nav.querySelector('[aria-current="location"]')?.focus({preventScroll:true});
    root.querySelectorAll('[data-carrier-login]').forEach(link=>{
      const target=link.dataset.carrierLogin==='coordination'?'carrier-coordination':'carrier-management';
      const hash=routes[decode(location.hash)]===routes[target]?location.hash:'#'+target;
      link.href='/api/auth/login?return='+encodeURIComponent('/carriers/'+location.search+hash);
    });
    offset();
    waitingForSquad=id==='squad-carrier'&&get(id)?.hidden;
    if(scroll)requestAnimationFrame(()=>{
      if(requestId()!==id)return;
      offset();
      const target=get(id);
      (target&&!target.hidden?target:get(anchors[current]))?.scrollIntoView({block:'start',behavior:'instant'});
    });
  }
  function samePage(url){
    const path=value=>value.replace(/\/index\.html$/,'/').replace(/\/$/,'');
    return url.origin===location.origin&&path(url.pathname)===path(location.pathname)&&url.search===location.search;
  }
  root.querySelectorAll('[data-carrier-owner-shortcut]').forEach(link=>{
    if(new URLSearchParams(location.search).get('member'))link.href='../carriers/?ownership='+encodeURIComponent(link.dataset.carrierOwnerShortcut)+'#carrier-directory';
  });
  document.addEventListener('click',event=>{
    if(event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.altKey||event.shiftKey)return;
    const anchor=event.target.closest('a[href]');
    if(!anchor||(anchor.target&&anchor.target!=='_self')||anchor.hasAttribute('download'))return;
    const url=new URL(anchor.href);
    if(!samePage(url))return;
    if(anchor.hasAttribute('data-carrier-owner-shortcut')){
      const field=root.querySelector('[data-carrier-owner-filter]');
      if(field&&!field.closest('[hidden]')&&root.dataset.carrierRegistryState==='ready'){
        field.value=anchor.dataset.carrierOwnerShortcut;
        field.dispatchEvent(new Event('change',{bubbles:true}));
      }
    }
    if(!url.hash){
      event.preventDefault();
      if(location.hash!=='#carrier-overview')location.hash='carrier-overview';else sync(true);
    }else if(Object.hasOwn(routes,decode(url.hash))&&url.hash===location.hash){event.preventDefault();sync(true);}
  });
  window.addEventListener('hashchange',()=>sync(true));
  const official=get('squad-carrier');
  if(official)new MutationObserver(()=>{
    if(waitingForSquad&&!official.hidden&&requestId()==='squad-carrier'){waitingForSquad=false;sync(true);}
  }).observe(official,{attributes:true,attributeFilter:['hidden']});
  if(typeof ResizeObserver==='function'){
    const resize=new ResizeObserver(offset);resize.observe(nav);
    const header=document.querySelector('.site-header');if(header)resize.observe(header);
  }
  window.addEventListener('resize',offset);

  // Dialogue controls already share one controller. Do not recreate the form,
  // refetch its library, or alter the Shared Pool/owner permission flags.
  const shell=root.querySelector('[data-dialogue-editor-shell]');
  const choice=shell?.querySelector('[data-dialogue-carrier]');
  const settings=shell?.querySelector('[data-dialogue-carrier-settings]');
  const buttons=[...shell?.querySelectorAll('[data-carrier-dialogue-link]')||[]];
  const views=[...shell?.querySelectorAll('[data-carrier-dialogue-view]')||[]];
  let dialogueView='library';
  function dialogueSync(requested=dialogueView){
    const personal=Boolean(choice?.value&&choice.value!=='shared:squad'&&settings&&!settings.hidden);
    dialogueView=personal?requested:'library';
    for(const button of buttons){
      const view=button.dataset.carrierDialogueLink;
      button.hidden=view!=='library'&&!personal;
      button.setAttribute('aria-pressed',String(view===dialogueView));
    }
    views.forEach(view=>view.toggleAttribute('data-carrier-dialogue-inactive',view.dataset.carrierDialogueView!==dialogueView));
    settings?.toggleAttribute('data-carrier-dialogue-inactive',dialogueView==='library');
  }
  for(const button of buttons)button.addEventListener('click',()=>{
    if(button.hidden)return;
    dialogueSync(button.dataset.carrierDialogueLink);
    shell?.querySelector('.carrier-dialogue-panel')?.scrollTo({top:0,behavior:'instant'});
  });
  if(shell&&settings&&choice){
    const observer=new MutationObserver(()=>dialogueSync(shell.hidden?'library':dialogueView));
    observer.observe(shell,{attributes:true,attributeFilter:['hidden']});
    observer.observe(settings,{attributes:true,attributeFilter:['hidden']});
    observer.observe(choice,{childList:true});
    choice.addEventListener('change',()=>dialogueSync());
    dialogueSync('library');
  }
  sync(Boolean(location.hash||requestId()!=='carrier-overview'));
})();
