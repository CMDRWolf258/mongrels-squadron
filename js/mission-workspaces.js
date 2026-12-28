// Mission Control presentation only; authorization, data, editors and requests
// remain owned by the existing controllers and every workspace stays mounted.
(() => {
  const root = document.querySelector('[data-mc-workspaces]');
  const privateView = root?.querySelector('[data-mission-control-private]');
  const nav = privateView?.querySelector('[data-mc-navigation]');
  if (!root || !privateView || !nav) return;
  const sections = [...privateView.querySelectorAll('[data-mc-view]')];
  const anchors = Object.freeze({overview:'overview',orders:'daily-orders',priority:'priority',watch:'watch',systems:'all-systems',playbook:'playbook',resources:'resources'});
  const routes = Object.freeze({'overview':'overview','daily-orders':'orders','scout-jobs':'overview','priority':'priority','watch':'watch','all-systems':'systems','playbook':'playbook','resources':'resources','orders-manager':'orders','strategy-manager':'priority'});
  const get = id => document.getElementById(id);
  const select = selector => privateView.querySelector(selector);
  const gates = {orders:select('[data-orders-manager]'),priority:select('[data-strategy-manager]')};
  const decode = hash => { try { return decodeURIComponent(hash.slice(1)); } catch { return ''; } };
  let current = 'overview';
  function resolve(id) {
    if (Object.hasOwn(routes,id)) return routes[id];
    return get(id)?.closest('[data-mc-view]')?.dataset.mcView || null;
  }
  function requestId() {
    const hash = decode(location.hash);
    if (hash && resolve(hash)) return hash;
    return new URLSearchParams(location.search).get('system')?.trim() ? 'all-systems' : 'overview';
  }
  function offsets() {
    const header = document.querySelector('.site-header');
    const height = Math.ceil(header?.getBoundingClientRect().height || 0);
    const sticky = getComputedStyle(nav).position === 'sticky';
    root.style.setProperty('--mc-header-height',height+'px');
    root.style.setProperty('--mc-scroll-offset',Math.ceil(height+(sticky?nav.getBoundingClientRect().height:0)+12)+'px');
  }
  function refreshOfficerLinks() {
    privateView.querySelectorAll('[data-mc-officer-link]').forEach(link => {
      const manager = gates[link.dataset.mcOfficerLink];
      link.hidden = !manager || Boolean(manager.closest('[hidden]'));
    });
  }
  function refreshSummary() {
    const count = get('summaryActiveOrders')?.textContent.trim();
    const briefing = select('[data-orders-briefing]')?.textContent.trim();
    const panel = select('[data-orders-member]');
    const preview = select('[data-mc-orders-preview]');
    if (preview) {
      if (count === '—') preview.textContent = select('[data-orders-loading]')?.hidden === false ? 'Checking secure tasking…' : 'Open Daily Orders for availability and access status.';
      else if (count === '0') preview.textContent = 'No active orders currently reported.';
      else preview.textContent = panel && !panel.hidden && briefing ? briefing : 'Open the briefing for current tasking and reporting.';
    }
    const attention = Number(get('summaryAttention')?.textContent.replace(/,/g,''));
    select('.mc-action-watch')?.toggleAttribute('data-mc-attention',Number.isFinite(attention)&&attention>0);
    const limit = select('[data-mc-watch-limit]');
    if (limit) limit.hidden = !(attention > 30);
    const status = get('bgsLiveStatus'), mirror = select('[data-mc-snapshot-status]');
    if (status && mirror) { mirror.textContent = status.textContent; mirror.className = status.className; }
    const source = get('bgsLiveSource'), sourceMirror = select('[data-mc-snapshot-source]');
    if (source && sourceMirror) sourceMirror.textContent = source.textContent;
    refreshOfficerLinks();
  }
  function sync(scroll=false) {
    const id = requestId();
    current = resolve(id) || 'overview';
    sections.forEach(section => section.toggleAttribute('data-mc-inactive',section.dataset.mcView!==current));
    root.dataset.mcActive = current;
    nav.querySelectorAll('[data-mc-link]').forEach(link => {
      const scout = link.hasAttribute('data-mc-scout-link');
      if (link.dataset.mcLink === current && (scout ? id==='scout-jobs' : id!=='scout-jobs')) link.setAttribute('aria-current','location');
      else link.removeAttribute('aria-current');
    });
    if (current==='playbook') {
      const master = select('.member-playbook-master');
      if (master) master.open = true;
    }
    if (document.activeElement?.closest('[data-mc-inactive]')) nav.querySelector('[aria-current="location"]')?.focus({preventScroll:true});
    offsets();
    if (scroll && !privateView.hidden) requestAnimationFrame(() => {
      if (privateView.hidden || requestId()!==id) return;
      offsets();
      let target = get(id);
      if (!target || target.closest('[hidden],[data-mc-inactive]')) target = get(anchors[current]);
      target?.scrollIntoView({block:'start',behavior:'instant'});
    });
  }
  function samePage(url) {
    const path = value => value.replace(/\/index\.html$/,'/').replace(/\/$/,'');
    return url.origin===location.origin && path(url.pathname)===path(location.pathname) && url.search===location.search;
  }
  document.addEventListener('click', event => {
    if (event.defaultPrevented || event.button!==0 || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
    const link = event.target.closest('a[href]');
    if (!link || (link.target && link.target!=='_self') || link.hasAttribute('download')) return;
    const url = new URL(link.href);
    if (!samePage(url)) return;
    if (!url.hash) {
      if (privateView.hidden) return;
      event.preventDefault();
      if (location.hash!=='#overview') location.hash='overview'; else sync(true);
    } else if (resolve(decode(url.hash)) && url.hash===location.hash) {
      event.preventDefault(); sync(true);
    }
  });
  window.addEventListener('hashchange',()=>sync(true));
  // Private content is revealed by the existing server-authorized loader only.
  new MutationObserver(() => { refreshSummary(); sync(Boolean(location.hash || requestId()!=='overview')); })
    .observe(privateView,{attributes:true,attributeFilter:['hidden']});
  const observer = new MutationObserver(refreshSummary);
  ['#summaryActiveOrders','#summaryAttention','#bgsLiveStatus','#bgsLiveSource','[data-orders-briefing]'].forEach(selector => {
    const node = select(selector);
    if (node) observer.observe(node,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['class']});
  });
  [select('[data-orders-member]'),select('[data-orders-loading]'),...Object.values(gates)].filter(Boolean).forEach(node => observer.observe(node,{attributes:true,attributeFilter:['hidden']}));
  // Keep explicit table semantics when CSS uses a card grid on mobile.
  const tableBody = get('systemsTableBody');
  function labelRecords() {
    tableBody?.querySelectorAll('tr').forEach(row => {
      row.setAttribute('role','row');
      [...row.cells].forEach(cell => cell.setAttribute('role','cell'));
    });
  }
  if (tableBody) {
    new MutationObserver(labelRecords).observe(tableBody,{childList:true});
    labelRecords();
  }
  if (typeof ResizeObserver==='function') {
    const resize = new ResizeObserver(offsets);
    resize.observe(nav);
    const header = document.querySelector('.site-header'); if (header) resize.observe(header);
  }
  window.addEventListener('resize',offsets);
  root.classList.add('mc-workspaces-ready');
  refreshSummary();
  sync(Boolean(location.hash || requestId()!=='overview'));
})();
