/* Member Portal presentation router. All workspace and planner DOM remains mounted;
 * access and data remain owned by the existing authenticated dashboard/feeds. */
(() => {
  const routes = {
    'member-operations':['overview'], 'daily-orders':['overview'], 'member-rewards':['overview'],
    'projects-events':['overview'], 'combat-escort-network':['overview'], 'pvp-tools':['overview'],
    'logistics-command-center':['logistics','boards'], 'logistics-boards':['logistics','boards'],
    'logistics-colonization':['logistics','boards'], 'carrier-coordination':['logistics','boards'],
    'traders-outpost':['logistics','boards'], 'logistics-cargo-capacity':['logistics','capacity'],
    'wing-mining-planner':['logistics','wing'], 'multi-commodity-operation':['logistics','mixed'],
    'carrier-staging':['logistics','staging'], 'crew-workload-planner':['logistics','crew'],
    'member-personal':['personal'], 'my-pathway':['personal'], 'mongrel-pursuits':['personal'],
    'squadron-roster':['personal'], 'member-resources':['personal'],
    'member-connections':['connections'], 'mongrel-scout':['connections'],
    'mongrel-tools':['connections'], 'mongrel-scout-setup':['connections'], 'live-scout-setup':['connections'],
    'member-officer-tools':['officer'],
  };
  const toolNames = {wing:'Wing mining',mixed:'Mixed cargo',staging:'Carrier staging',crew:'Crew planner'};
  const route = id => Object.hasOwn(routes,id) ? routes[id] : null;
  const normalizePath = value => value.replace(/(?:\/index\.html|\/$)/i,'') || '/';
  let controller=null;

  function connect(dashboard,{canOfficer=false}={}) {
    if(controller)return true;
    if(!dashboard || dashboard.hidden)return false;
    const views=[...dashboard.querySelectorAll('[data-portal-view]')];
    const panes=[...dashboard.querySelectorAll('[data-logistics-pane]')];
    const nav=dashboard.querySelector('.member-workspace-nav');
    const notice=dashboard.querySelector('[data-workspace-notice]');
    const resume=dashboard.querySelector('[data-portal-resume]');
    if(!nav||views.length!==5||panes.length!==5)return false; // safe stacked fallback
    const header=document.querySelector('.site-header');
    let currentView='overview',currentPane='boards',frame=0,initialized=false;
    const targetFor=id=>dashboard.querySelector('[id="'+id+'"]'); // only fixed, allowlisted IDs
    const currentHash=()=>{try{return decodeURIComponent(location.hash.slice(1));}catch{return '';}};
    function measure(){
      const sticky=getComputedStyle(nav).position==='sticky';
      const headerHeight=header?.getBoundingClientRect().height||0;
      dashboard.style.setProperty('--portal-header-height',Math.ceil(headerHeight)+'px');
      dashboard.style.setProperty('--portal-scroll-offset',Math.ceil(headerHeight+(sticky?nav.getBoundingClientRect().height:0)+14)+'px');
    }
    function apply(id,{scroll=false,focus=false}={}){
      const requested=route(id);
      const denied=requested?.[0]==='officer'&&(!canOfficer||dashboard.querySelector('[data-dashboard-officer]')?.hidden);
      const available=requested&&!denied&&targetFor(id);
      const view=available?requested[0]:'overview';
      let pane=available&&view==='logistics'?requested[1]||'boards':currentPane;
      if(pane==='capacity')pane=currentView==='logistics'?currentPane:'boards';
      const previous=document.activeElement;
      currentView=view;currentPane=pane;
      dashboard.dataset.portalActive=view;
      dashboard.dataset.logisticsActive=pane;
      views.forEach(el=>el.toggleAttribute('data-portal-inactive',el.dataset.portalView!==view));
      panes.forEach(el=>el.toggleAttribute('data-portal-inactive',el.dataset.logisticsPane!==pane));
      nav.querySelectorAll('[data-portal-nav]').forEach(el=>{
        if(el.dataset.portalNav===view)el.setAttribute('aria-current','location');else el.removeAttribute('aria-current');
      });
      dashboard.querySelectorAll('[data-logistics-nav]').forEach(el=>{
        if(view==='logistics'&&el.dataset.logisticsNav===pane)el.setAttribute('aria-current','location');else el.removeAttribute('aria-current');
      });
      if(notice){notice.hidden=!denied;notice.textContent=denied?'Officer tools are not available for your current access level.':'';}
      const target=denied&&notice?notice:available?targetFor(id):targetFor('member-operations');
      if(target?.tagName==='DETAILS')target.open=true;
      if(view==='logistics'&&toolNames[pane]&&resume){
        const planner=panes.find(el=>el.dataset.logisticsPane===pane);
        resume.href='#'+planner.id;resume.textContent='Return to '+toolNames[pane];resume.hidden=false;
      }
      // A handoff may hide the initiating button. Focus the newly revealed summary
      // or section heading; a sticky tab retains keyboard focus when it stays visible.
      const focusLost=previous&&previous.closest?.('[data-portal-inactive]');
      if((focus||focusLost)&&target){
        const next=target.matches('input,button,a')?target:
          target.querySelector(':scope > summary, :scope > h2, :scope > h3')||target;
        if(!next.matches('input,button,a,summary,[tabindex]'))next.setAttribute('tabindex','-1');
        next.focus({preventScroll:true});
      }
      cancelAnimationFrame(frame);
      if(scroll&&target){
        frame=requestAnimationFrame(()=>{
          measure();
          if(!target.closest('[data-portal-inactive]'))target.scrollIntoView({block:'start',behavior:'auto'});
        });
      }
      initialized=true;
      return Boolean(available);
    }
    function restore(){
      const id=currentHash();
      const previousView=currentView;
      apply(id,{scroll:Boolean(route(id))||initialized&&previousView!=='overview'});
    }
    function navigate(id,{focus=false}={}){
      if(!route(id)||!targetFor(id))return false;
      const result=apply(id,{scroll:true,focus});
      if(currentHash()!==id)location.hash=id;
      return result;
    }
    function click(event){
      // Preserve standard new-tab/modifier navigation and other explicit queries.
      if(event.defaultPrevented||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
      const link=event.target.closest?.('a[href]');
      if(!link||link.target&&link.target!=='_self'||link.hasAttribute('download'))return;
      const url=new URL(link.href,location.href);
      if(url.origin!==location.origin||normalizePath(url.pathname)!==normalizePath(location.pathname)||
        (url.search&&url.search!==location.search))return;
      let id;try{id=decodeURIComponent(url.hash.slice(1))||'member-operations';}catch{return;}
      if(!route(id)||!targetFor(id))return;
      event.preventDefault();navigate(id);
    }
    // Consume this compatibility parameter once rather than forcing the connections
    // view again on every subsequent hash change.
    const clean=new URL(location.href);
    if(clean.searchParams.get('section')==='live-scout-setup'){
      if(!clean.hash)clean.hash='live-scout-setup';
      clean.searchParams.delete('section');
      history.replaceState(history.state,'',clean.pathname+clean.search+clean.hash);
    }
    controller={restore,reveal:id=>navigate(id,{focus:true})};
    dashboard.classList.add('member-workspaces-ready');
    measure();
    if(typeof ResizeObserver==='function'){
      const observer=new ResizeObserver(measure);
      if(header)observer.observe(header);
      observer.observe(nav);
    }else window.addEventListener('resize',measure);
    document.addEventListener('click',click);
    window.addEventListener('hashchange',restore);
    window.addEventListener('pageshow',restore);
    restore();
    return true;
  }

  // Hand-offs call reveal only after their existing explicit import/validation.
  // No-op on other pages and before authenticated setup, preserving stacked fallback.
  globalThis.MongrelMemberWorkspace={
    connect,
    restore:()=>{if(!controller)return false;controller.restore();return true;},
    reveal:id=>controller?.reveal(id)||false,
  };
})();
