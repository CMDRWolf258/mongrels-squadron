(() => {
  const gate = document.querySelector('[data-wolf-gate]');
  const privateView = document.querySelector('[data-wolf-private]');
  const gateStatus = document.querySelector('[data-wolf-gate-status]');
  const gateEyebrow = document.querySelector('[data-wolf-gate-eyebrow]');
  const gateTitle = document.querySelector('[data-wolf-gate-title]');
  const gateDetail = document.querySelector('[data-wolf-gate-detail]');
  const loginLink = document.querySelector('[data-wolf-login]');
  const retryButton = document.querySelector('[data-wolf-retry]');
  const viewer = document.querySelector('[data-wolf-viewer]');
  const list = document.querySelector('[data-system-list]');
  const search = document.querySelector('[data-system-search]');
  const filter = document.querySelector('[data-system-filter]');
  const sort = document.querySelector('[data-system-sort]');
  const pageSizeEl = document.querySelector('[data-page-size]');
  const favoritesFirst = document.querySelector('[data-favorites-first]');
  const lowestFiveWatch = document.querySelector('[data-lowest-five-watch]');
  const prevPage = document.querySelector('[data-page-prev]');
  const nextPage = document.querySelector('[data-page-next]');
  const pageStatus = document.querySelector('[data-page-status]');
  const count = document.querySelector('[data-system-count]');
  const sourceNote = document.querySelector('[data-source-note]');
  const globalForm = document.querySelector('[data-global-form]');
  const globalMeta = document.querySelector('[data-global-meta]');
  const systemDefaultsForm = document.querySelector('[data-system-defaults-form]');
  const systemDefaultsMeta = document.querySelector('[data-system-defaults-meta]');
  const customPanel = document.querySelector('[data-custom-filter-panel]');
  const customPriority = document.querySelector('[data-custom-priority]');
  const customState = document.querySelector('[data-custom-state]');
  const customPending = document.querySelector('[data-custom-pending]');
  const customControl = document.querySelector('[data-custom-control]');
  const customFlag = document.querySelector('[data-custom-flag]');
  const alertList = document.querySelector('[data-faction-alert-list]');
  const alertCount = document.querySelector('[data-faction-alert-count]');
  const alertAckButton = document.querySelector('[data-alert-ack-button]');
  const alertAckState = document.querySelector('[data-alert-ack-state]');
  const alertAckSubstate = document.querySelector('[data-alert-ack-substate]');
  const queueSelectorSummary = document.querySelector('[data-queue-selector-summary]');
  const queueSelectorCount = document.querySelector('[data-queue-selector-count]');
  const activeViewBanner = document.querySelector('[data-active-board-view]');
  const activeViewLabel = document.querySelector('[data-active-board-view-label]');
  const clearActiveView = document.querySelector('[data-clear-active-board-view]');

  let payload = null;
  let currentPage = 1;
  let pageSize = 20;
  let activeBoardView = '';
  let priorBoardReports = null;
  let boardComparisons = new Map();
  let briefingPreviousBoards = null;
  const historyIntel = window.WolfBgsHistoryIntel;
  const historySession = historyIntel?.createSessionTracker();

  function trackBoardObservations(systems, comparePrevious = true) {
    briefingPreviousBoards = comparePrevious ? priorBoardReports : null;
    const helper = window.WolfBgsObservation;
    if (!helper) {
      priorBoardReports = null;
      boardComparisons = new Map();
      return;
    }
    const result = helper.compareBoards(comparePrevious ? priorBoardReports : null, systems);
    priorBoardReports = result.current;
    boardComparisons = result.differences;
  }

  const html = value => String(value ?? '').replace(/[&<>'"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
  const num = value => value === null || value === undefined || value === '' ? null : (Number.isFinite(Number(value)) ? Number(value) : null);
  const influence = value => num(value) === null ? '—' : `${Number(value).toFixed(1)}%`;
  const listFromText = value => String(value || '').split(',').map(v => v.trim()).filter(Boolean);
  const systemKey = system => String(system?.name || '').toLowerCase();

  function dispatchBoardPayload() {
    window.dispatchEvent(new CustomEvent('wolf-bgs-payload-updated', { detail:{
      systems:payload.systems || [], alerts:payload.alerts || [], comparisons:boardComparisons,
      previousBoards:briefingPreviousBoards, viewer:payload.viewer, source:payload.meta?.source
    } }));
  }

  function setAccess(ok) {
    if (gate) gate.hidden = ok;
    if (privateView) privateView.hidden = !ok;
  }

  function setGateState(state, detail = {}) {
    setAccess(false);
    const displayName = detail.displayName || detail.username || '';

    if (state === 'checking') {
      if (gateEyebrow) gateEyebrow.textContent = 'Wolf Only';
      if (gateTitle) gateTitle.textContent = 'Checking Secure Access';
      if (gateDetail) gateDetail.textContent = 'Confirming the current site-admin session and loading Wolf BGS Control.';
      if (gateStatus) gateStatus.textContent = detail.retrying ? 'Secure control service is taking longer than expected. Retrying…' : 'Checking secure session…';
      if (loginLink) loginLink.hidden = true;
      if (retryButton) retryButton.hidden = true;
      return;
    }

    if (state === 'auth-required') {
      if (gateEyebrow) gateEyebrow.textContent = 'Wolf Only';
      if (gateTitle) gateTitle.textContent = detail.denied ? 'Site Admin Access Required' : 'Site Admin Authorization Required';
      if (gateDetail) gateDetail.textContent = detail.denied
        ? 'This Discord account is signed in, but it does not have site-admin access to Wolf BGS Control.'
        : 'This control room can change private BGS automation parameters and manual system snapshots. It is intentionally restricted to the site-admin account.';
      if (gateStatus) gateStatus.textContent = detail.denied ? 'Site-admin access is required.' : 'Site-admin sign-in required.';
      if (loginLink) loginLink.hidden = false;
      if (retryButton) retryButton.hidden = true;
      return;
    }

    if (state === 'service-error') {
      if (gateEyebrow) gateEyebrow.textContent = displayName ? 'Session Active' : 'Secure Service';
      if (gateTitle) gateTitle.textContent = 'Wolf BGS Control Temporarily Unavailable';
      if (gateDetail) gateDetail.textContent = displayName
        ? `You are still signed in as ${displayName}. The secure BGS control service did not answer correctly, so there is no need to sign in again.`
        : 'The secure BGS control service did not answer correctly. Your browser has not been sent back through Discord authentication.';
      if (gateStatus) gateStatus.textContent = 'Retry the secure control request in a moment.';
      if (loginLink) loginLink.hidden = true;
      if (retryButton) retryButton.hidden = false;
    }
  }

  const wait = ms => new Promise(resolve => window.setTimeout(resolve, ms));

  async function fetchSessionState() {
    try {
      const response = await fetch(`/api/auth/session?_=${Date.now()}`, {
        credentials:'same-origin',
        cache:'no-store',
        headers:{ Accept:'application/json' },
      });
      if (!response.ok) return null;
      return await response.json();
    } catch {
      return null;
    }
  }

  async function fetchWolfControlWithRetry() {
    const delays = [0, 350, 1000];
    let lastError = null;

    for (let attempt = 0; attempt < delays.length; attempt += 1) {
      if (delays[attempt]) await wait(delays[attempt]);
      try {
        const response = await fetch(`/api/operations/wolf-bgs?_=${Date.now()}`, {
          credentials:'same-origin',
          cache:'no-store',
          headers:{ Accept:'application/json' },
        });

        if (response.status === 401 || response.status === 403 || response.ok) return response;

        const payload = await response.json().catch(() => ({}));
        const error = new Error(`Wolf BGS Control request failed (${response.status})`);
        error.status = response.status;
        error.payload = payload;
        lastError = error;

        if (![429,500,502,503,504].includes(response.status) || attempt === delays.length - 1) throw error;
        setGateState('checking', { retrying:true });
      } catch (error) {
        lastError = error;
        const retryable = !error?.status || [429,500,502,503,504].includes(error.status);
        if (!retryable || attempt === delays.length - 1) throw error;
        setGateState('checking', { retrying:true });
      }
    }

    throw lastError || new Error('Wolf BGS Control request failed');
  }

  function parsedTime(value) {
    if (!value) return NaN;
    let text=String(value).trim();
    if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?$/.test(text)) text += 'Z';
    return new Date(text).getTime();
  }

  function fmt(value) {
    if (!value) return '—';
    const t=parsedTime(value);
    if (!Number.isFinite(t)) return value;
    return new Intl.DateTimeFormat(undefined, { month:'short', day:'numeric', hour:'numeric', minute:'2-digit' }).format(new Date(t));
  }

  function age(value) {
    if (!value) return 'Unknown';
    const t = parsedTime(value);
    if (!Number.isFinite(t)) return 'Unknown';
    const mins = Math.max(0, Math.round((Date.now() - t) / 60000));
    if (mins < 60) return `${mins}m ago`;
    const hours = Math.round(mins / 60);
    if (hours < 48) return `${hours}h ago`;
    return `${Math.round(hours / 24)}d ago`;
  }

  function populateSummary(data) {
    const set = (sel, value) => { const el = document.querySelector(sel); if (el) el.textContent = value; };
    set('[data-summary-presence]', Number(data.meta?.presenceCount || 0).toLocaleString());
    set('[data-summary-controlled]', Number(data.meta?.controlledCount || 0).toLocaleString());
    set('[data-summary-attention]', Number(data.meta?.attentionCount || 0).toLocaleString());
    set('[data-summary-stale]', Number(data.meta?.staleCount || 0).toLocaleString());
    set('[data-summary-slots]', String(data.defaults?.maxDailySystems ?? 6));
    if (queueSelectorCount) queueSelectorCount.textContent = Number(data.meta?.queueSelectorCount || 0).toLocaleString();
    set('[data-summary-updated]', fmt(data.meta?.generatedAt));
    set('[data-summary-source]', data.meta?.source || 'EliteHub Vault / EDDN');
    if (sourceNote) sourceNote.textContent = data.meta?.sourceBoardNote || 'External BGS source status unavailable.';
  }


  function alertFamilyLabel(family) {
    return {
      retreat:'RETREAT PENDING',
      conflict:'CONFLICT CHANGE',
      bust:'BUST',
      'civil-unrest':'CIVIL UNREST',
    }[family] || String(family || 'ALERT').toUpperCase();
  }

  function alertStatusText(alert) {
    const detail = String(alert?.detail || alertFamilyLabel(alert?.family)).toUpperCase();
    if (alert?.family === 'retreat') return 'RETREAT PENDING';
    return `${detail} ${alert?.phase === 'pending' ? 'PENDING' : 'ACTIVE'}`;
  }

  function populateAlerts(data) {
    if (!alertList) return;
    const alerts = Array.isArray(data?.alerts) ? data.alerts : [];
    const listedCount = Number(data?.alertMeta?.listedCount ?? alerts.length);
    const unreviewedCount = Number(data?.alertMeta?.unreviewedCount ?? alerts.filter(alert => !alert.reviewedAt).length);
    if (alertCount) alertCount.textContent = String(listedCount);

    if (alertAckButton) {
      const active = unreviewedCount > 0;
      alertAckButton.disabled = !active;
      alertAckButton.classList.toggle('is-active', active);
      alertAckButton.classList.toggle('is-extinguished', !active);
      alertAckButton.setAttribute('aria-label', active ? `Acknowledge ${unreviewedCount} new faction alert${unreviewedCount === 1 ? '' : 's'}` : 'Faction Alert master warning extinguished');
      if (alertAckState) alertAckState.textContent = active ? 'ACKNOWLEDGE' : 'EXTINGUISHED';
      if (alertAckSubstate) alertAckSubstate.textContent = active ? `${unreviewedCount} NEW ALERT${unreviewedCount === 1 ? '' : 'S'}` : (listedCount ? 'ALERTS RETAINED FOR REVIEW' : 'NO NEW ALERTS');
    }

    if (!alerts.length) {
      alertList.innerHTML = '<div class="wolf-alert-empty"><strong>No faction alerts retained.</strong><span>Major Mongrel state changes will appear here when detected.</span></div>';
      return;
    }
    alertList.innerHTML = alerts.map(alert => `
      <article class="wolf-faction-alert is-${html(alert.family)} ${alert.reviewedAt ? 'is-reviewed' : 'is-new'}">
        <div class="wolf-faction-alert-main">
          <span>${html(alertFamilyLabel(alert.family))}</span>
          <strong>${html(alert.system)}</strong>
          <small>${html(alertStatusText(alert))} · detected ${html(fmt(alert.firstSeenAt))}${alert.reviewedAt ? ' · ACKNOWLEDGED' : ' · NEW'}</small>
        </div>
        <div class="wolf-faction-alert-actions">
          <button type="button" class="btn btn-secondary btn-compact" data-view-faction-alert data-alert-system="${html(alert.system)}" data-alert-family="${html(alert.family)}">VIEW</button>
          <button type="button" class="wolf-alert-remove-button" data-remove-faction-alert data-alert-system="${html(alert.system)}" data-alert-family="${html(alert.family)}">REMOVE</button>
        </div>
      </article>`).join('');
  }

  function stateNames(system, key) {
    return (Array.isArray(system?.[key]) ? system[key] : []).map(value => String(value || '').trim().toLowerCase());
  }

  function matchesBoardView(system, view) {
    if (!view) return true;
    if (view === 'queue-selected') return Boolean(system.settings?.queueSelected);
    const active = stateNames(system, 'activeStates');
    const pending = stateNames(system, 'pendingStates');
    if (view === 'conflict') {
      const conflicts = new Set(['war','civil war','election']);
      return active.some(state => conflicts.has(state)) || pending.some(state => conflicts.has(state));
    }
    if (view === 'retreat') return pending.includes('retreat');
    if (view === 'bust') return active.includes('bust') || pending.includes('bust');
    if (view === 'civil-unrest') return active.includes('civil unrest') || pending.includes('civil unrest');
    return true;
  }

  function boardViewLabel(view) {
    return {
      'queue-selected':'QUEUE SELECTORS',
      conflict:'CONFLICTS · PENDING + ACTIVE',
      retreat:'RETREAT PENDING',
      bust:'BUST · PENDING + ACTIVE',
      'civil-unrest':'CIVIL UNREST · PENDING + ACTIVE',
    }[view] || 'FILTERED VIEW';
  }

  function syncBoardViewBanner(total = null) {
    if (!activeViewBanner) return;
    activeViewBanner.hidden = !activeBoardView;
    if (activeViewLabel && activeBoardView) {
      const suffix = total === null ? '' : ` · ${total} SYSTEM${total === 1 ? '' : 'S'}`;
      activeViewLabel.textContent = boardViewLabel(activeBoardView) + suffix;
    }
    queueSelectorSummary?.classList.toggle('active', activeBoardView === 'queue-selected');
  }

  function setBoardView(view) {
    activeBoardView = view || '';
    if (search) search.value = '';
    if (filter) filter.value = 'all';
    currentPage = 1;
    renderSystems();
    document.querySelector('.wolf-systems-section')?.scrollIntoView({ behavior:'smooth', block:'start' });
  }

  function populateGlobal(data) {
    if (!globalForm) return;
    for (const [key, value] of Object.entries(data.defaults || {})) {
      const el = globalForm.querySelector(`[data-global="${key}"]`);
      if (!el) continue;
      if (el.type === 'checkbox') el.checked = Boolean(value);
      else el.value = value ?? '';
    }
    if (globalMeta) globalMeta.textContent = data.globalUpdatedAt ? `Saved ${fmt(data.globalUpdatedAt)} by ${data.globalUpdatedBy || 'Wolf'}` : 'Using prototype defaults. No global changes saved yet.';
  }

  function populateSystemDefaults(data) {
    if (!systemDefaultsForm) return;
    for (const [key, value] of Object.entries(data.systemDefaults || {})) {
      const el = systemDefaultsForm.querySelector(`[data-system-default="${key}"]`);
      if (!el) continue;
      if (el.type === 'checkbox') el.checked = Boolean(value);
      else if (Array.isArray(value)) el.value = value.join(', ');
      else el.value = value ?? '';
    }
    if (systemDefaultsMeta) systemDefaultsMeta.textContent = data.systemDefaultsUpdatedAt
      ? `Saved ${fmt(data.systemDefaultsUpdatedAt)} by ${data.systemDefaultsUpdatedBy || 'Wolf'}`
      : 'Using prototype system defaults.';
  }

  function collectGlobal() {
    const out = {};
    globalForm.querySelectorAll('[data-global]').forEach(el => {
      out[el.dataset.global] = el.type === 'checkbox' ? el.checked : el.value;
    });
    return out;
  }

  function collectSystemDefaults() {
    const out = {};
    systemDefaultsForm.querySelectorAll('[data-system-default]').forEach(el => {
      const key = el.dataset.systemDefault;
      if (el.type === 'checkbox') out[key] = el.checked;
      else if (['desiredStates','avoidStates'].includes(key)) out[key] = listFromText(el.value);
      else out[key] = el.value;
    });
    return out;
  }

  function priorityLabel(system) {
    const value = system.settings?.priority || 'normal';
    return value.charAt(0).toUpperCase() + value.slice(1);
  }

  function controlPolicyLabel(value) {
    return ({
      'maintain-existing':'Maintain existing control state',
      gain:'Gain Mongrel control',
      'allow-transfer':'Allow intentional transfer',
      none:'No control objective',
    })[value] || 'Maintain existing control state';
  }

  function systemStatus(system) {
    if (system.retreatPending) return { key:'risk', label:'Retreat pending' };
    if (system.retreatRisk) return { key:'risk', label:'Retreat risk' };
    if (system.conflict) return { key:'risk', label:'Conflict' };
    return { key:'ok', label:'Normal' };
  }

  function freshnessStatus(system) {
    if (!system.activeSnapshotTime) return { key:'unknown', label:'Unknown' };
    if (system.dataCondition === 'stale') return { key:'stale', label:'Stale' };
    return { key:'fresh', label:'Fresh' };
  }

  function conflictScoreText(system) {
    const score = system?.conflictScore;
    if (!score) return '—';
    return `${Number(score.factionWonDays)}–${Number(score.opponentWonDays)}`;
  }

  function conflictDayText(system) {
    const timeline = system?.conflictTimeline;
    if (!timeline || timeline.phase === 'none') return '';
    if (timeline.phase === 'pending' && !timeline.day) return 'PENDING';
    if (timeline.day) return timeline.overdue ? 'DAY 7+' : `DAY ${timeline.day}`;
    return 'DAY ?';
  }

  function conflictDaySourceText(system) {
    const timeline = system?.conflictTimeline;
    if (!timeline) return '';
    if (timeline.source === 'manual') return 'MANUAL VERIFIED';
    if (timeline.source === 'inferred') return 'INFERRED';
    return timeline.phase === 'active' ? 'UNKNOWN' : '';
  }

  function governmentLabel(raw, localized) {
    if (/^(anarchy|\$government_anarchy;)$/i.test(String(raw || '').trim())) return 'Criminal ('+raw+')';
    return localized || raw || '';
  }

  function intelligenceChip(title, label, raw, localized, source, updatedAt) {
    const evidence = [...new Set([raw, localized, source, updatedAt ? fmt(updatedAt) : 'Report age unknown'].filter(Boolean))];
    const origin = source ? ' · '+html(source)+' · '+html(updatedAt ? age(updatedAt) : 'age unknown') : '';
    return '<span class="wolf-chip" title="'+html(evidence.join(' · '))+'">'+title+' <b>'+html(label)+'</b>'+origin+'</span>';
  }

  function rowTemplate(faction, index) {
    return `<tr data-faction-row>
      <td><input class="faction-name" data-faction="name" aria-label="Faction name" maxlength="120" value="${html(faction?.name || '')}" placeholder="Faction name">${faction?.government ? '<small class="wolf-row-source">Government · '+html(governmentLabel(faction.government))+'</small>' : ''}</td>
      <td><input data-faction="influence" aria-label="Influence %" type="number" min="0" max="100" step="0.01" value="${faction?.influence ?? ''}" placeholder="0.0"></td>
      <td><input data-faction="state" aria-label="Active state" maxlength="120" value="${html(faction?.state || 'None')}" placeholder="None"></td>
      <td><input data-faction="pending" aria-label="Pending state" maxlength="240" value="${html(faction?.pending || '')}" placeholder="None"></td>
      <td><input data-faction="recovering" aria-label="Recovering state" maxlength="240" value="${html(faction?.recovering || '')}" placeholder="None"></td>
      <td><span class="wolf-row-source">${html(faction?.source || (index === 0 ? 'External source' : 'Manual'))}</span></td>
      <td><button type="button" class="wolf-mini-button" data-remove-faction aria-label="Remove faction">×</button></td>
    </tr>`;
  }

  const tacticalPanes = [
    ['intelligence','Intelligence'], ['status','Manual status'],
    ['strategy','Strategy'], ['automation','Automation'],
    ['conflicts','Conflicts'], ['orders','Order preview'], ['history','History'],
  ];

  function selectTacticalPane(card, pane) {
    if (!card || !tacticalPanes.some(([key]) => key === pane)) return;
    card.dataset.tacticalPane = pane;
    card.querySelectorAll('.wolf-tactical-nav [data-tactical-tab]').forEach(button => {
      button.setAttribute('aria-pressed', String(button.dataset.tacticalTab === pane));
    });
    if(pane==='history')renderHistoryPanel(card);
  }

  function goalIndicator(system,item) {
    const target=historyIntel?.targetIndicator(system,item);
    if(!target)return '';
    const band=target.bandEnd-target.bandStart;
    const bound=target.min!==null&&target.max!==null
      ? historyIntel.pct(target.min)+' – '+historyIntel.pct(target.max)
      : target.min!==null ? 'At least '+historyIntel.pct(target.min) : 'At most '+historyIntel.pct(target.max);
    return '<div class="wolf-intel-target"><div class="wolf-intel-target-head"><span>Configured influence bounds</span><b>'+html(bound)+'</b></div>'
      + '<div class="wolf-intel-target-track" role="img" aria-label="'+html(bound+(target.value!==null?' · current '+historyIntel.pct(target.value):' · current position unverified'))+'"><i class="wolf-intel-target-band" style="left:'+target.bandStart+'%;width:'+band+'%;'+(target.bandStart===100?'transform:translateX(-100%)':'')+'"></i>'
      + (target.value!==null?'<i class="wolf-intel-target-marker" data-intel-verified-marker style="left:'+target.value+'%"></i>':'')+'</div>'
      + '<div class="wolf-intel-target-axis"><span>0%</span><strong>'+html(target.distance||(target.value===null?'No verified position':'Current observation'))+'</strong><span>100%</span></div></div>';
  }

  function historySection() {
    return '<section class="wolf-section wolf-intel-history" data-tactical-section="history">'
      + '<h3>Influence history</h3><p class="wolf-section-intro">Current reports, samples received during this open page, and the older sampled archive are independent evidence. No continuous daily or tick history is implied.</p>'
      + '<div class="wolf-intel-history-block" data-history-current></div>'
      + '<div class="wolf-intel-history-block" data-history-session></div>'
      + '<div class="wolf-intel-history-block" data-history-archive><div class="wolf-intel-header"><h4>Historical archive</h4><button type="button" class="btn btn-secondary btn-compact" data-load-system-archive>Load archived samples</button></div><p class="wolf-section-intro">Only selected repository captures are retained. The archive is not automatically fetched.</p><p role="status" aria-live="polite" data-history-archive-status></p><div data-history-archive-result></div></div>'
      + '</section>';
  }

  function samplePlot(points,label,{archived=false}={}) {
    const sum=historyIntel.sampleSummary(points);
    if(!sum)return '';
    const start=archived?historyIntel.shortDate(sum.first.time):historyIntel.displayTime(sum.first.time);
    const end=archived?historyIntel.shortDate(sum.last.time):historyIntel.displayTime(sum.last.time);
    if(sum.count===1)return '<div class="wolf-intel-single-sample" data-intel-single-sample><div><span>Only qualifying sample</span><b>'+html(historyIntel.pct(sum.first.value))+'</b></div><span>'+html(start)+'</span></div><p class="wolf-intel-caveat">One sample cannot establish a trend.</p>';
    return '<div class="wolf-intel-sample-stats"><div><span>Samples</span><b>'+sum.count+'</b></div><div><span>First sampled INF</span><b>'+html(historyIntel.pct(sum.first.value))+'</b></div><div><span>Last sampled INF</span><b>'+html(historyIntel.pct(sum.last.value))+'</b></div>'
      + '<div><span>Sampled difference</span><b data-intel-delta>'+html(sum.delta||'—')+'</b></div></div>'
      + '<div class="wolf-intel-plot" data-intel-plot="'+(archived?'archive':'session')+'">'+historyIntel.plot(points,label,{dateOnly:archived})+'</div>'
      + '<div class="wolf-intel-plot-dates"><span>'+html(start)+'</span>'+(sum.first.time!==sum.last.time?'<span>'+html(end)+'</span>':'')+'</div>'
      + '<p class="wolf-intel-caveat">'+(sum.count>1?'Dashed lines connect only sampled observations; they do not establish tick timing or the cause of changes.':'One sample cannot establish a trend.')+'</p>';
  }

  function renderSystemArchive(host,systemName,archive) {
    if(!historyIntel||!host)return;
    const status=host.querySelector('[data-history-archive-status]');
    const result=host.querySelector('[data-history-archive-result]');
    const action=host.querySelector('[data-load-system-archive]');
    const series=historyIntel.archiveSeries(archive,systemName);
    if(!series){status.textContent='The archive format is unavailable.';return;}
    const coverage=historyIntel.shortDate(series.start)+' – '+historyIntel.shortDate(series.end)+' UTC';
    status.textContent='Archive coverage: '+coverage+' · selected captures, not continuous.';
    action.textContent='Archived samples loaded';
    action.disabled=true;
    if(!series.points.length){
      result.innerHTML='<p class="wolf-empty">No valid archived observations for this exact system. Current and session reports remain separate.</p>';
      return;
    }
    const rows=series.points.map(p=>'<tr><td>'+html(historyIntel.shortDate(p.time))+'</td><td>'+html(historyIntel.pct(p.value))+'</td><td>'+html(p.reportedAt)+'</td><td>'+html(p.state||'Unknown')+'</td><td><a href="https://github.com/CMDRWolf258/mongrels-squadron/commit/'+html(p.commit)+'" target="_blank" rel="noopener noreferrer">'+html(p.commit)+'</a></td></tr>').join('');
    result.innerHTML=samplePlot(series.points,series.name+' archived capture samples',{archived:true})
      + '<details class="wolf-intel-evidence"><summary>Source reports and commit references</summary><div class="wolf-table-scroll"><table class="wolf-bgs-archive-table"><thead><tr><th>Captured (UTC)</th><th>Influence</th><th>Source report time (raw)</th><th>State (raw)</th><th>Commit</th></tr></thead><tbody>'+rows+'</tbody></table></div></details>';
  }

  function renderHistoryPanel(card) {
    if(!historyIntel||!payload||!card)return;
    const current=card.querySelector('[data-history-current]'),session=card.querySelector('[data-history-session]');
    if(!current||!session)return;
    const system=payload.systems.find(row=>row.name===card.dataset.system);
    if(!system)return;
    const r=historyIntel.report(system,payload.meta?.source);
    current.innerHTML='<div class="wolf-intel-header"><h4>Current reported observation</h4><span class="wolf-chip">'+html(r.quality)+'</span></div>'
      + '<div class="wolf-intel-current"><strong>'+html(historyIntel.pct(r.value))+'</strong><div><b>'+html(r.label)+'</b><small>Report time: '+html(historyIntel.displayTime(r.time))+'</small></div></div>'
      + '<p class="wolf-intel-caveat">This is the selected active board, not an archival point or a guaranteed new tick.</p>';
    const recorded=historySession?.get(system.name)||{points:[],reason:'No qualifying session samples.'};
    session.innerHTML='<div class="wolf-intel-header"><h4>Recent page-session samples</h4><span class="wolf-chip">Not saved</span></div>'
      + '<p class="wolf-section-intro">'+html(recorded.reason)+' Retains up to 16 eligible reports per system while this page is open. Reloads and native saves reset the session record.</p>'
      + (recorded.points.length?samplePlot(recorded.points,system.name+' page-session samples'):'<p class="wolf-empty">No comparable samples to display.</p>');
    const archived=historyIntel.archive.peek();
    if(archived)renderSystemArchive(card.querySelector('[data-history-archive]'),system.name,archived);
  }

  async function loadSystemArchive(card,button) {
    if(!historyIntel||privateView?.hidden)return;
    const host=card.querySelector('[data-history-archive]');
    if(!host)return;
    const status=host.querySelector('[data-history-archive-status]');
    button.disabled=true;status.textContent='Loading sampled archive…';
    try{
      const archive=await historyIntel.archive.load();
      // A native BGS refresh may replace the card; never update another card.
      if(card.isConnected)renderSystemArchive(host,card.dataset.system,archive);
    }catch{
      button.disabled=false;button.textContent='Retry archive';
      status.textContent='Historical archive unavailable. Current reports and orders are unaffected.';
    }
  }

  // Render only the reported faction observations. Do not treat a fallback
  // editor row, an unsaved change, or a malformed influence as verified data.
  function tacticalIntelligence(system, boardWarning) {
    const rows = Array.isArray(system.factions) ? system.factions : [];
    const nameKey = value => String(value || '').trim().toLowerCase();
    const factionRows = rows.map(faction => {
      const inf = num(faction.influence);
      const valid = inf !== null && inf >= 0 && inf <= 100;
      const mongrel = nameKey(faction.name) === 'regiment of imperial mongrels';
      const controller = Boolean(system.control) && nameKey(faction.name) === nameKey(system.control);
      const meta = [
        faction.pending && 'Pending: ' + faction.pending,
        faction.recovering && 'Recovering: ' + faction.recovering,
      ].filter(Boolean);
      return '<article class="wolf-tactical-faction'+(mongrel?' is-mongrel':'')+'">'
        + '<div class="wolf-tactical-faction-name"><strong>'+html(faction.name || 'Unknown faction')+'</strong>'
        + (controller ? '<span>Controller</span>' : '')+'</div>'
        + '<div class="wolf-tactical-faction-value"><b>'+html(valid ? inf.toFixed(2)+'%' : '—')+'</b><span>'+html(faction.state || 'None')+'</span></div>'
        + '<div class="wolf-tactical-influence" aria-hidden="true"><i style="width:'+(valid ? inf : 0)+'%"></i></div>'
        + (meta.length ? '<small>'+html(meta.join(' · '))+'</small>' : '')
        + '</article>';
    }).join('');
    const quality = !system.boardComplete ? 'Incomplete board' : system.boardMixedAge ? (system.activeSnapshotSource==='external'?'Mixed revision ages':'Mixed-age board') : system.dataCondition === 'stale' ? 'Outside current cycle' : !system.activeSnapshotTime ? 'Age unknown' : 'Reported faction board';
    return '<section class="wolf-section wolf-tactical-intelligence" data-tactical-section="intelligence">'
      + '<div class="wolf-tactical-heading"><div><h3>Faction intelligence</h3><p class="wolf-section-intro">Reported active board · read-only. Manual edits appear here only after an accepted board reload.'+(system.activeSnapshotSource==='external'?' External freshness uses materialized revisions; see Strategic Assessment for the qualified provider observation.':'')+'</p></div><span class="wolf-chip">'+html(quality)+'</span></div>'
      + boardWarning
      + (rows.length ? '<div class="wolf-tactical-factions">'+factionRows+'</div>' : '<p class="wolf-empty">No reported faction rows are available.</p>')
      + '<div class="wolf-tactical-shortcuts"><button type="button" class="btn btn-secondary btn-compact" data-tactical-tab="status">Edit manual status</button><button type="button" class="btn btn-secondary btn-compact" data-tactical-tab="orders">Review order preview</button><button type="button" class="btn btn-secondary btn-compact" data-tactical-tab="history">Influence history</button></div>'
      + '</section>';
  }

  function systemCard(system, lowWatch = false) {
    const status = systemStatus(system);
    const freshness = freshnessStatus(system);
    const observationComparison = boardComparisons.get(String(system.name || '').trim().toLowerCase());
    const settings = system.settings || {};
    const goalWatch = window.WolfBgsGoalWatch?.evaluate(system);
    const factions = Array.isArray(system.factions) && system.factions.length ? system.factions : [{
      name:'Regiment of Imperial Mongrels', influence:system.influence, state:system.state,
      pending:(system.pendingStates || []).join(', '), recovering:(system.recoveringStates || []).join(', '), source:'External source',
    }];
    const tick = settings.customTick || payload.defaults?.defaultTick || '19:00';
    const cycle = system.freshnessCycle || {};
    const manualNewer = system.activeSnapshotSource === 'manual';
    const scoutActive = system.activeSnapshotSource === 'scout';
    const capiActive = scoutActive && String(system.scoutSourceKind || '').toLowerCase() === 'frontier-capi';
    const directLabel = capiActive ? 'Frontier CAPI' : 'Live Scout';
    const snapshotSourceLabel = manualNewer ? 'Manual' : (scoutActive ? `${directLabel}${system.scoutLabel ? ` · ${system.scoutLabel}` : ''}` : 'External');
    const favorite = Boolean(settings.favorite);
    const queueSelected = Boolean(settings.queueSelected);
    const boardWarning = system.boardComplete ? '' : `<div class="wolf-danger-note">A complete trusted faction board is not available for this system yet. Jump into the system with Mongrel Scout or submit a manual board as a fallback.</div>`;
    const activeBoardAge=age(system.activeSnapshotTime);
    const scoutRefreshHelp=system.scoutBoardComplete
      ? (capiActive
        ? '<div class="wolf-scout-refresh-help"><strong>Direct Frontier board:</strong> This faction board came from a connected Mongrel journal. A newer Live Scout pass, Frontier sync, or manual board will replace it automatically.</div>'
        : '<div class="wolf-scout-refresh-help"><strong>Refresh with Scout:</strong> Live Scout updates immediately on FSDJump, Location, or CarrierJump. If you are already parked in this system, jump out and back in to force a fresh full faction board.</div>')
      : '';
    const goalStatusLabel = {
      'in-band':'In configured band', below:'Below configured band', above:'Above configured band',
      observed:'Observed', 'not-observed':'Not currently observed',
      'observed-avoid':'Avoided state observed', unverified:'Unverified', invalid:'Configuration needs review',
    };
    const goalMarkup = goalWatch?.configured
      ? '<section class="wolf-section" data-tactical-section="intelligence" data-goal-watch><h3>Configured Goal Watch · Advisory</h3>'
        + '<p class="wolf-section-intro">Uses current Mongrel faction observations and existing configured targets. Incomplete, mixed-age, or stale boards cannot confirm progress. Does not change Daily Orders.</p>'
        + '<div class="wolf-goal-watch-list">'
        + goalWatch.items.map(item => '<div class="wolf-goal-watch-item" data-goal-kind="'+html(item.kind)+'" data-goal-status="'+html(item.status)+'">'
          + '<strong>'+html(item.label)+' · '+html(item.kind==='avoid'&&item.status==='not-observed'?'Not currently observed (desired outcome)':goalStatusLabel[item.status] || 'Observation')+'</strong><p>'+html(item.detail)+'</p>'
          + (item.kind==='influence'?goalIndicator(system,item):'')+'</div>').join('')
        + '</div></section>'
      : '';
    const controllerValue = manualNewer ? (system.manualController || system.control || '') : (system.control || '');
    const score = system.conflictScore || null;
    const timeline = system.conflictTimeline || null;
    const scoreAge = score?.updatedAt ? age(score.updatedAt) : '';
    const dayText = conflictDayText(system);
    const daySource = conflictDaySourceText(system);
    const scoreTitle = score
      ? `${score.faction || 'Faction A'} ${score.factionWonDays} — ${score.opponentFaction || 'Faction B'} ${score.opponentWonDays} · ${score.source || 'conflict source'} · verified ${scoreAge || 'time unknown'}${score.stale ? ' · last known score' : ''}`
      : 'No active conflict score available';

    return `<details data-tactical-pane="intelligence" class="wolf-system-card ${lowWatch ? 'low-watch' : ''}" data-system="${html(system.name)}" data-favorite="${favorite}" data-queue-selected="${queueSelected}" data-target-min="${html(settings.targetMin ?? '')}" data-target-max="${html(settings.targetMax ?? '')}" data-retreat-pending="${system.retreatPending ? 'true' : 'false'}" data-snapshot-time="${html(system.activeSnapshotTime || '')}" data-settings-updated="${html(settings.updatedAt || '')}" data-conflict-score-a="${html(score?.factionWonDays ?? '')}" data-conflict-score-b="${html(score?.opponentWonDays ?? '')}" data-conflict-faction="${html(score?.faction || '')}" data-conflict-opponent="${html(score?.opponentFaction || '')}" data-conflict-score-stale="${score?.stale ? 'true' : 'false'}" data-conflict-score-updated="${html(score?.updatedAt || '')}" data-conflict-scores="${html(JSON.stringify(system.conflictScores || []))}" data-conflict-active-rows="${html(JSON.stringify(system.activeConflictRows || []))}" data-conflict-pending-rows="${html(JSON.stringify(system.pendingConflictRows || []))}" data-conflict-pair-timelines="${html(JSON.stringify(system.conflictPairTimelines || {}))}" data-conflict-phase="${html(timeline?.phase || 'none')}" data-conflict-day="${html(timeline?.day ?? '')}" data-conflict-raw-day="${html(timeline?.rawDay ?? '')}" data-conflict-day-source="${html(timeline?.source || 'unknown')}" data-conflict-day-overdue="${timeline?.overdue ? 'true' : 'false'}" data-conflict-expected-active="${html(timeline?.expectedActiveAt || '')}" data-conflict-active-seen="${html(timeline?.activeSeenAt || '')}" data-conflict-manual-day="${html(timeline?.manualDay ?? '')}" data-conflict-manual-set-at="${html(timeline?.manualSetAt || '')}" data-conflict-manual-set-by="${html(timeline?.manualSetBy || '')}">
      <summary>
        <div class="wolf-system-name-row">
          <div class="wolf-system-selectors">
            <button type="button" class="wolf-favorite-button ${favorite ? 'active' : ''}" data-favorite-toggle aria-label="${favorite ? 'Remove' : 'Add'} ${html(system.name)} ${favorite ? 'from' : 'to'} favorites" title="${favorite ? 'Remove from favorites' : 'Add to favorites'}">${favorite ? '★' : '☆'}</button>
            <button type="button" class="wolf-queue-selector-button ${queueSelected ? 'active' : ''}" data-queue-selector-toggle aria-pressed="${queueSelected ? 'true' : 'false'}" aria-label="${queueSelected ? 'Disable' : 'Enable'} Queue Selector for ${html(system.name)}" title="${queueSelected ? 'Queue Selector enabled — normal automation may queue this system' : 'Enable Queue Selector for normal automated queueing'}">Q</button>
          </div>
          <div class="wolf-system-name"><strong>${html(system.name)}</strong><small>${html(system.control || 'Controller unknown')}</small></div>
        </div>
        <div class="wolf-system-stat"><span>Mongrel INF</span><b>${influence(system.influence)}</b></div>
        <div class="wolf-system-stat hide-mobile"><span>State</span><b>${html(system.state || 'None')}</b></div>
        <div class="wolf-system-stat wolf-freshness-stat"><span title="${system.activeSnapshotSource==='external'?'Legacy materialized revision freshness; not a qualified observation or tick.':'Current configured work-cycle freshness.'}">${system.activeSnapshotSource==='external'?'Revision age':'Freshness'}</span><b class="wolf-freshness-value ${freshness.key}">${html(freshness.label)}</b><small>${html(age(system.activeSnapshotTime))}</small></div>
        <div class="wolf-system-stat wolf-conflict-score-stat hide-mobile" title="${html(scoreTitle)}"><span>Conflict Score</span><b class="${score ? 'has-score' : ''}">${html(conflictScoreText(system))}</b><small>${html([dayText, scoreAge].filter(Boolean).join(' · ') || '—')}</small></div>
        <div class="wolf-system-stat hide-tablet hide-mobile"><span>Tick</span><b>${html(tick)} CT</b></div>
        <div class="wolf-system-stat hide-tablet hide-mobile"><span>Priority</span><b>${html(priorityLabel(system))}</b></div>
        <span class="wolf-status-pill ${status.key}">${html(status.label)}</span>
        <span class="wolf-expand">+</span>
      </summary>
      <div class="wolf-system-body">
        <div class="wolf-system-topline">
          ${lowWatch ? '<span class="wolf-chip low-watch">LOW 5 WATCH</span>' : ''}
          <span class="wolf-chip ${scoutActive ? 'wolf-scout-source-chip' : ''}">Active board <b>${html(snapshotSourceLabel)} · ${html(activeBoardAge)}</b></span>
          ${observationComparison ? '<span class="wolf-chip" title="'+html(observationComparison.detail)+'">Since previous fetch <b>'+html(observationComparison.label)+'</b></span>' : ''}
          <span class="wolf-chip">BGS cycle <b>${html(cycle.cycleStartedAt ? `Started ${fmt(cycle.cycleStartedAt)}` : 'Current cycle window')}</b></span>
          <span class="wolf-chip">Population <b>${html(system.population != null && system.population !== '' ? Number(system.population).toLocaleString() : '—')}</b></span>
          ${intelligenceChip('System security', system.securityDisplay?.label || system.securityLocalized || system.security || 'Unknown', system.security, system.securityLocalized, system.securitySource, system.securitySourceUpdated)}
          ${system.government || system.governmentLocalized ? intelligenceChip('Government', governmentLabel(system.government, system.governmentLocalized), system.government, system.governmentLocalized, system.governmentSource, system.governmentSourceUpdated) : ''}
          ${timeline && timeline.phase !== 'none' ? `<span class="wolf-chip wolf-conflict-day-chip">Conflict day <b>${html(dayText || 'DAY ?')}</b>${daySource ? ` · ${html(daySource)}` : ''}${timeline.overdue ? ' · VERIFY' : ''}</span>` : ''}
          ${score ? `<span class="wolf-chip wolf-conflict-score-chip">Conflict score <b>${html(conflictScoreText(system))}</b>${score.opponentFaction ? ` vs ${html(score.opponentFaction)}` : ''}${scoreAge ? ` · ${html(scoreAge)}` : ''}${score.stale ? ' · last known' : ''}</span>` : ''}
          ${system.hasCustomSettings ? '<span class="wolf-chip custom">Custom settings</span>' : '<span class="wolf-chip">System defaults</span>'}
        </div>
        <nav class="wolf-tactical-nav" aria-label="${html(system.name)} system workspaces">
          ${tacticalPanes.map(([key,label])=>`<button type="button" data-tactical-tab="${key}" aria-pressed="${key==='intelligence'}">${label}</button>`).join('')}
        </nav>
        <div class="wolf-subgrid">
          <div>
            ${tacticalIntelligence(system, boardWarning)}
            <section class="wolf-section" data-tactical-section="status">
              <h3>System Status & Faction Board</h3>
              <p class="wolf-section-intro">All faction rows below come from the active board shown above. Submit Status creates one coherent manual board and becomes authoritative when it is newer.</p>
              ${boardWarning}
              ${scoutRefreshHelp}
              <div class="wolf-table-scroll"><table class="wolf-faction-table"><thead><tr><th>Faction</th><th>Influence %</th><th>State</th><th>Pending</th><th>Recovering</th><th>Origin</th><th></th></tr></thead><tbody data-faction-body>${factions.map(rowTemplate).join('')}</tbody></table></div>
              <div class="wolf-faction-actions"><button type="button" class="wolf-mini-button" data-add-faction>+ Add Faction</button><span class="wolf-status-message" data-status-message></span></div>
              <div class="wolf-form-grid wolf-status-meta-grid"><label><span>Controller</span><input data-status="controller" maxlength="120" value="${html(controllerValue)}"></label><label class="wolf-wide-field"><span>Status notes</span><input data-status="notes" maxlength="1200" value="${html(system.manualNotes || '')}" placeholder="Optional notes about this snapshot"></label></div>
              <div class="wolf-save-row"><span>Manual status last submitted: ${html(system.manualUpdatedAt ? `${fmt(system.manualUpdatedAt)} by ${system.manualUpdatedBy || 'Wolf'}` : 'never')}</span><button type="button" class="btn btn-primary" data-submit-status>Submit Status</button></div>
            </section>

            ${goalMarkup}
            ${historySection()}
            <section class="wolf-section" data-tactical-section="strategy">
              <h3>Strategy</h3><p class="wolf-section-intro">Defines what the programmed BGS logic should try to accomplish here. Priority is the same value shown in this system's collapsed header.</p>
              <div class="wolf-system-settings-grid">
                <label class="wolf-field"><span>Priority</span><select data-setting="priority"><option value="critical" ${settings.priority==='critical'?'selected':''}>Critical</option><option value="high" ${settings.priority==='high'?'selected':''}>High</option><option value="normal" ${!settings.priority||settings.priority==='normal'?'selected':''}>Normal</option><option value="low" ${settings.priority==='low'?'selected':''}>Low</option></select></label>
                <label class="wolf-field"><span>Control policy</span><select data-setting="controlPolicy"><option value="maintain-existing" ${!settings.controlPolicy||settings.controlPolicy==='maintain-existing'?'selected':''}>Maintain existing control state</option><option value="gain" ${settings.controlPolicy==='gain'?'selected':''}>Gain Mongrel control</option><option value="allow-transfer" ${settings.controlPolicy==='allow-transfer'?'selected':''}>Allow intentional transfer</option><option value="none" ${settings.controlPolicy==='none'?'selected':''}>No control objective</option></select><small>${html(controlPolicyLabel(settings.controlPolicy))}</small></label>
                <label class="wolf-field"><span>Target minimum %</span><input data-setting="targetMin" type="number" min="0" max="100" step="0.1" value="${settings.targetMin ?? ''}" placeholder="System default / none"></label>
                <label class="wolf-field"><span>Target maximum %</span><input data-setting="targetMax" type="number" min="0" max="100" step="0.1" value="${settings.targetMax ?? ''}" placeholder="System default / none"></label>
                <label class="wolf-field"><span>Preferred states</span><input data-setting="desiredStates" value="${html((settings.desiredStates || []).join(', '))}" placeholder="Boom, Civil Liberty"></label>
                <label class="wolf-field"><span>Avoid states</span><input data-setting="avoidStates" value="${html((settings.avoidStates || []).join(', '))}" placeholder="Expansion, Civil Unrest"></label>
              </div>
              <div class="wolf-toggle-list"><label><input type="checkbox" data-setting="protectRetreat" ${settings.protectRetreat!==false?'checked':''}> Protect Mongrels from Retreat</label><label><input type="checkbox" data-setting="avoidExpansion" ${settings.avoidExpansion?'checked':''}> Avoid unwanted Expansion</label></div>
              <label class="wolf-field wolf-notes-field"><span>System notes</span><textarea data-setting="notes" rows="3" maxlength="1200">${html(settings.notes || '')}</textarea></label>
            </section>
          </div>

          <div>
            <section class="wolf-section" data-tactical-section="automation">
              <h3>Automation Controls</h3><p class="wolf-section-intro">The programmed rules will remain authoritative. Advanced intelligence suggestions will be advisory and visible separately.</p>
              <div class="wolf-toggle-list">
                <label><input type="checkbox" data-setting="allowDailyOrders" ${settings.allowDailyOrders!==false?'checked':''}> Allow into Daily Orders</label>
                <label><input type="checkbox" data-setting="autoGenerateOrders" ${settings.autoGenerateOrders!==false?'checked':''}> Auto-queue Queue Selector work</label>
                <label><input type="checkbox" data-setting="emergencyOverride" ${settings.emergencyOverride!==false?'checked':''}> Emergency priority override</label>
                <label><input type="checkbox" data-setting="reactRetreat" ${settings.reactRetreat!==false?'checked':''}> React to Retreat risk</label>
                <label><input type="checkbox" data-setting="reactConflict" ${settings.reactConflict!==false?'checked':''}> React to conflict</label>
                <label><input type="checkbox" data-setting="reactExpansion" ${settings.reactExpansion!==false?'checked':''}> React to Expansion risk</label>
                <label><input type="checkbox" data-setting="reactInfluence" ${settings.reactInfluence!==false?'checked':''}> React outside target band</label>
                <label><input type="checkbox" data-setting="reactStates" ${settings.reactStates!==false?'checked':''}> React to state changes</label>
              </div>
            </section>

            <section class="wolf-section" data-tactical-section="automation" data-tactical-tick>
              <h3>Tick & Freshness</h3>
              <div class="wolf-system-settings-grid">
                <label class="wolf-field"><span>Custom tick (CT)</span><input class="wolf-time-input" type="time" data-setting="customTick" value="${html(settings.customTick || '')}"><small>Blank = global ${html(payload.defaults?.defaultTick || '19:00')} CT</small></label>
                <label class="wolf-field"><span>Freshness policy</span><input value="Current BGS cycle" disabled><small>Uses this system's tick and the global transition buffer.</small></label>
                <label class="wolf-field wolf-grid-span"><span>Rollover policy</span><select data-setting="rolloverPolicy"><option value="" ${!settings.rolloverPolicy?'selected':''}>Use global (${html(payload.defaults?.rolloverPolicy || 'safety')})</option><option value="strict" ${settings.rolloverPolicy==='strict'?'selected':''}>Strict</option><option value="safety" ${settings.rolloverPolicy==='safety'?'selected':''}>Safety Only</option><option value="carry" ${settings.rolloverPolicy==='carry'?'selected':''}>Carry Forward</option></select></label>
              </div>
            </section>

            <section class="wolf-section" data-tactical-section="automation" data-tactical-programmed>
              <h3>Programmed Automation</h3>
              <div class="wolf-automation-preview"><strong>Rule-engine output placeholder</strong><p>This card will show exactly which programmed rule fired, the base workload (for example bounty amount), modifiers, final task, priority, and stop condition.</p><button type="button" class="wolf-mini-button" disabled>Why did automation do this?</button></div>
              <div class="wolf-automation-preview wolf-ai-preview"><strong>Advanced Intelligence Suggestion</strong><p>Advisory layer reserved for historical calibration, anomaly checks, and AI suggestions. It will never silently replace the programmed rule.</p><button type="button" class="wolf-mini-button" disabled>Apply suggestion</button></div>
            </section>
          </div>
          <div class="wolf-system-actions"><div><small>System settings last saved: ${html(settings.updatedAt ? `${fmt(settings.updatedAt)} by ${settings.updatedBy || 'Wolf'}` : 'using System Defaults')}</small><small class="wolf-tactical-save-scope">Saves Strategy and Automation settings together, not manual status or faction-specific objectives. Saving reloads the system.</small><div class="wolf-status-message" data-settings-message></div></div><button type="button" class="btn btn-primary" data-save-system>Save System Settings</button></div>
          <p class="wolf-tactical-loading" data-tactical-loading="conflicts">Conflict controls are not available yet. Allow the system modules to finish loading.</p>
          <p class="wolf-tactical-loading" data-tactical-loading="orders">Order preview is not available yet. Allow the system modules to finish loading.</p>
        </div>
      </div>
    </details>`;
  }

  function priorityRank(value) {
    return ({ critical:0, high:1, normal:2, low:3 })[value] ?? 2;
  }

  function customMatches(system) {
    const priority = customPriority?.value || '';
    const stateText = (customState?.value || '').trim().toLowerCase();
    const pendingText = (customPending?.value || '').trim().toLowerCase();
    const controlMode = customControl?.value || '';
    const flag = customFlag?.value || '';
    const factionStates = (system.factions || []).map(f => f.state || '').join(' ').toLowerCase();
    const factionPending = (system.factions || []).map(f => f.pending || '').join(' ').toLowerCase();
    const systemPending = (system.pendingStates || []).join(' ').toLowerCase();

    if (priority && system.settings?.priority !== priority) return false;
    if (stateText && !`${system.state || ''} ${factionStates}`.toLowerCase().includes(stateText)) return false;
    if (pendingText && !`${systemPending} ${factionPending}`.includes(pendingText)) return false;
    if (controlMode === 'controlled' && !system.controlled) return false;
    if (controlMode === 'not-controlled' && system.controlled) return false;
    if (flag === 'favorite' && !system.settings?.favorite) return false;
    if (flag === 'retreat' && !system.retreatRisk) return false;
    if (flag === 'conflict' && !system.conflict) return false;
    if (flag === 'stale' && system.dataCondition !== 'stale') return false;
    if (flag === 'custom-settings' && !system.hasCustomSettings) return false;
    if (flag === 'automation-off' && system.settings?.autoGenerateOrders !== false && system.settings?.allowDailyOrders !== false) return false;
    return true;
  }

  function filteredSystems() {
    const q = (search?.value || '').trim().toLowerCase();
    const mode = filter?.value || 'all';
    return (payload?.systems || []).filter(system => {
      if (activeBoardView && !matchesBoardView(system, activeBoardView)) return false;
      if (q && !String(system.name || '').toLowerCase().includes(q)) return false;
      if (mode === 'favorites') return Boolean(system.settings?.favorite);
      if (mode === 'attention') return system.retreatRisk || system.conflict || system.dataCondition === 'stale';
      if (mode === 'stale') return system.dataCondition === 'stale';
      if (mode === 'controlled') return system.controlled;
      if (mode === 'not-controlled') return !system.controlled;
      if (mode === 'custom-filter') return customMatches(system);
      return true;
    });
  }

  function sortedSystems(rows) {
    const mode = sort?.value || 'influence-desc';
    return [...rows].sort((a, b) => {
      if (mode === 'influence-desc') return (num(b.influence) ?? -Infinity) - (num(a.influence) ?? -Infinity) || a.name.localeCompare(b.name);
      if (mode === 'influence-asc') return (num(a.influence) ?? Infinity) - (num(b.influence) ?? Infinity) || a.name.localeCompare(b.name);
      if (mode === 'priority') return priorityRank(a.settings?.priority) - priorityRank(b.settings?.priority) || a.name.localeCompare(b.name);
      if (mode === 'freshness') return (Date.parse(b.activeSnapshotTime || '') || 0) - (Date.parse(a.activeSnapshotTime || '') || 0) || a.name.localeCompare(b.name);
      return a.name.localeCompare(b.name);
    });
  }

  function withFavoritesFirst(rows) {
    if (!favoritesFirst?.checked || !payload?.systems) return rows;
    const favoriteRows = sortedSystems(rows.filter(system => system.settings?.favorite));
    const favoriteKeys = new Set(favoriteRows.map(systemKey));
    const remainder = rows.filter(system => !favoriteKeys.has(systemKey(system)));
    return [...favoriteRows, ...remainder];
  }


  function withOperationalFirst(rows) {
    const retreat = sortedSystems(rows.filter(system => system.retreatPending));
    const retreatKeys = new Set(retreat.map(systemKey));
    const selected = sortedSystems(rows.filter(system => !retreatKeys.has(systemKey(system)) && system.settings?.queueSelected));
    const keys = new Set([...retreat, ...selected].map(systemKey));
    return [...retreat, ...selected, ...rows.filter(system => !keys.has(systemKey(system)))];
  }

  function lowestFiveSystems() {
    return [...(payload?.systems || [])]
      .filter(system => num(system.influence) !== null)
      .sort((a, b) => (num(a.influence) ?? Infinity) - (num(b.influence) ?? Infinity) || a.name.localeCompare(b.name))
      .slice(0, 5);
  }

  function renderSystems(reopenSystem = '') {
    if (!list || !payload) return;
    if (customPanel) customPanel.hidden = (filter?.value || 'all') !== 'custom-filter';

    const matchingRows = filteredSystems();
    const sortedMatches = sortedSystems(matchingRows);
    const rows = withOperationalFirst(withFavoritesFirst(sortedMatches));
    const total = rows.length;
    const watchRows = lowestFiveWatch?.checked && !activeBoardView ? lowestFiveSystems() : [];
    const watchKeys = new Set(watchRows.map(systemKey));

    let pageRows = [];
    let totalPages = 1;
    let pageText = '';

    if (watchRows.length) {
      const normalRows = rows.filter(system => !watchKeys.has(systemKey(system)));
      const normalSlots = Math.max(1, pageSize - watchRows.length);
      totalPages = Math.max(1, Math.ceil(normalRows.length / normalSlots));
      currentPage = Math.min(Math.max(1, currentPage), totalPages);
      const start = (currentPage - 1) * normalSlots;
      const normalPageRows = normalRows.slice(start, start + normalSlots);
      pageRows = [...normalPageRows.map(system => ({ system, lowWatch:false })), ...watchRows.map(system => ({ system, lowWatch:true }))];
      pageText = `Page ${currentPage} of ${totalPages} · ${normalPageRows.length} list + ${watchRows.length} low watch · ${total} systems in view`;
    } else {
      const operational = !activeBoardView ? rows.filter(system => system.retreatPending || system.settings?.queueSelected) : [];
      const operationalKeys = new Set(operational.map(systemKey));
      const normalRows = operational.length ? rows.filter(system => !operationalKeys.has(systemKey(system))) : rows;
      const firstNormalSlots = operational.length ? Math.max(0, pageSize - operational.length) : pageSize;
      const remainingAfterFirst = Math.max(0, normalRows.length - firstNormalSlots);
      totalPages = Math.max(1, 1 + Math.ceil(remainingAfterFirst / pageSize));
      currentPage = Math.min(Math.max(1, currentPage), totalPages);

      if (currentPage === 1) {
        const normalPageRows = normalRows.slice(0, firstNormalSlots);
        pageRows = [...operational, ...normalPageRows].map(system => ({ system, lowWatch:false }));
        const operationalNote = operational.length ? `${operational.length} operational + ${normalPageRows.length} list` : `${normalPageRows.length} list`;
        pageText = total ? `Page 1 of ${totalPages} · ${operationalNote} · ${total} systems in view` : 'Page 1 of 1 · 0 systems';
      } else {
        const start = firstNormalSlots + (currentPage - 2) * pageSize;
        const normalPageRows = normalRows.slice(start, start + pageSize);
        pageRows = normalPageRows.map(system => ({ system, lowWatch:false }));
        pageText = `Page ${currentPage} of ${totalPages} · ${normalPageRows.length} list · ${total} systems in view`;
      }
    }

    if (count) count.textContent = total.toLocaleString();
    syncBoardViewBanner(total);
    if (pageStatus) pageStatus.textContent = pageText;
    if (prevPage) prevPage.disabled = currentPage <= 1;
    if (nextPage) nextPage.disabled = currentPage >= totalPages;
    const previousPane = reopenSystem ? [...list.children].find(el => el.dataset.system === reopenSystem)?.dataset.tacticalPane : '';
    list.innerHTML = pageRows.length ? pageRows.map(row => systemCard(row.system, row.lowWatch)).join('') : '<div class="wolf-empty">No systems match this view.</div>';

    if (reopenSystem) {
      const card = [...list.querySelectorAll('[data-system]')].find(el => el.dataset.system === reopenSystem);
      if (card) {
        selectTacticalPane(card, previousPane || 'intelligence');
        card.open = true;
      }
    }
  }

  function collectSettings(card) {
    const out = { favorite: card.dataset.favorite === 'true', queueSelected: card.dataset.queueSelected === 'true' };
    card.querySelectorAll('[data-setting]').forEach(el => {
      const key = el.dataset.setting;
      if (el.type === 'checkbox') out[key] = el.checked;
      else if (['desiredStates','avoidStates'].includes(key)) out[key] = listFromText(el.value);
      else out[key] = el.value;
    });
    return out;
  }

  function collectSnapshot(card) {
    const factions = [...card.querySelectorAll('[data-faction-row]')].map(row => {
      const value = key => row.querySelector(`[data-faction="${key}"]`)?.value?.trim() || '';
      return { name:value('name'), influence:value('influence'), state:value('state'), pending:value('pending'), recovering:value('recovering') };
    }).filter(row => row.name);
    return {
      controller: card.querySelector('[data-status="controller"]')?.value?.trim() || '',
      notes: card.querySelector('[data-status="notes"]')?.value?.trim() || '',
      factions,
    };
  }

  function setMessage(el, text, state='') {
    if (!el) return;
    el.textContent = text;
    el.className = `wolf-status-message ${state}`.trim();
  }

  async function save(action, system, body, reopenSystem = '') {
    const response = await fetch('/api/operations/wolf-bgs', {
      method:'PUT', credentials:'same-origin', cache:'no-store',
      headers:{ Accept:'application/json', 'Content-Type':'application/json', 'X-Mongrels-Request':'wolf-bgs-control' },
      body:JSON.stringify({ action, system, ...body }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
    payload = data;
    trackBoardObservations(payload.systems, false); // Manual edits are not new gameplay observations.
    historySession?.clear();
    populateSummary(payload);
    populateAlerts(payload);
    populateGlobal(payload);
    populateSystemDefaults(payload);
    renderSystems(reopenSystem);
    dispatchBoardPayload();
    return data;
  }

  globalForm?.addEventListener('submit', async event => {
    event.preventDefault();
    const button = globalForm.querySelector('button[type="submit"]');
    button.disabled = true;
    if (globalMeta) globalMeta.textContent = 'Saving global defaults…';
    try {
      await save('save-global', '', { defaults:collectGlobal() });
      if (globalMeta) globalMeta.textContent = `Saved ${fmt(payload.globalUpdatedAt)} by ${payload.globalUpdatedBy || 'Wolf'}`;
    } catch (error) {
      console.error(error);
      if (globalMeta) globalMeta.textContent = 'Could not save global defaults.';
    } finally { button.disabled = false; }
  });

  systemDefaultsForm?.addEventListener('submit', async event => {
    event.preventDefault();
    const button = systemDefaultsForm.querySelector('button[type="submit"]');
    button.disabled = true;
    if (systemDefaultsMeta) systemDefaultsMeta.textContent = 'Saving system defaults…';
    try {
      await save('save-system-defaults', '', { systemDefaults:collectSystemDefaults() });
      if (systemDefaultsMeta) systemDefaultsMeta.textContent = `Saved ${fmt(payload.systemDefaultsUpdatedAt)} by ${payload.systemDefaultsUpdatedBy || 'Wolf'}`;
    } catch (error) {
      console.error(error);
      if (systemDefaultsMeta) systemDefaultsMeta.textContent = 'Could not save system defaults.';
    } finally { button.disabled = false; }
  });

  list?.addEventListener('click', async event => {
    const favoriteButton = event.target.closest('[data-favorite-toggle]');
    if (favoriteButton) {
      event.preventDefault();
      event.stopPropagation();
      const card = favoriteButton.closest('[data-system]');
      if (!card) return;
      const system = card.dataset.system;
      const nextFavorite = card.dataset.favorite !== 'true';
      favoriteButton.disabled = true;
      try { await save('toggle-favorite', system, { favorite:nextFavorite }); }
      catch (error) { console.error(error); favoriteButton.disabled = false; }
      return;
    }

    const queueButton = event.target.closest('[data-queue-selector-toggle]');
    if (queueButton) {
      event.preventDefault();
      event.stopPropagation();
      const card = queueButton.closest('[data-system]');
      if (!card) return;
      const system = card.dataset.system;
      const nextSelected = card.dataset.queueSelected !== 'true';
      queueButton.disabled = true;
      try {
        await save('toggle-queue-selector', system, { queueSelected:nextSelected });
        window.dispatchEvent(new CustomEvent('wolf-bgs-queue-selector-updated', { detail:{ system, selected:nextSelected } }));
      } catch (error) {
        console.error(error);
        queueButton.disabled = false;
      }
      return;
    }

    const card = event.target.closest('[data-system]');
    if (!card) return;
    const system = card.dataset.system;

    const archiveButton = event.target.closest('[data-load-system-archive]');
    if (archiveButton) { await loadSystemArchive(card,archiveButton); return; }
    const tacticalTab = event.target.closest('[data-tactical-tab]');
    if (tacticalTab) {
      selectTacticalPane(card, tacticalTab.dataset.tacticalTab);
      // The two overview shortcuts move focus to the matching now-visible
      // navigation button, rather than leaving focus in a hidden section.
      if (!tacticalTab.closest('.wolf-tactical-nav')) {
        const next = [...card.querySelectorAll('.wolf-tactical-nav [data-tactical-tab]')].find(button=>button.dataset.tacticalTab===tacticalTab.dataset.tacticalTab);
        next?.focus({preventScroll:true});
        next?.scrollIntoView({block:'nearest',behavior:'auto'});
      }
      return;
    }
    if (event.target.closest('[data-add-faction]')) {
      card.querySelector('[data-faction-body]')?.insertAdjacentHTML('beforeend', rowTemplate({ name:'', influence:'', state:'None', pending:'', recovering:'', source:'Manual' }, 99));
      return;
    }
    if (event.target.closest('[data-remove-faction]')) {
      event.target.closest('[data-faction-row]')?.remove();
      return;
    }
    if (event.target.closest('[data-submit-status]')) {
      const button = event.target.closest('[data-submit-status]');
      const msg = card.querySelector('[data-status-message]');
      button.disabled = true; setMessage(msg, 'Submitting manual snapshot…', 'working');
      try {
        await save('submit-status', system, { snapshot:collectSnapshot(card) }, system);
        const reopened = [...document.querySelectorAll('[data-system]')].find(el => el.dataset.system === system);
        setMessage(reopened?.querySelector('[data-status-message]'), 'Status accepted. Automation can now use this snapshot.', 'success');
      } catch (error) {
        console.error(error); setMessage(msg, 'Could not submit status.', 'error');
      } finally { button.disabled = false; }
      return;
    }
    if (event.target.closest('[data-save-system]')) {
      const button = event.target.closest('[data-save-system]');
      const msg = card.querySelector('[data-settings-message]');
      button.disabled = true; setMessage(msg, 'Saving system settings…', 'working');
      try {
        await save('save-system', system, { settings:collectSettings(card) }, system);
        const reopened = [...document.querySelectorAll('[data-system]')].find(el => el.dataset.system === system);
        setMessage(reopened?.querySelector('[data-settings-message]'), 'System settings saved.', 'success');
      } catch (error) {
        console.error(error); setMessage(msg, 'Could not save system settings.', 'error');
      } finally { button.disabled = false; }
    }
  });

  const resetPage = () => { activeBoardView = ''; currentPage = 1; renderSystems(); };
  search?.addEventListener('input', resetPage);
  filter?.addEventListener('change', resetPage);
  sort?.addEventListener('change', resetPage);
  favoritesFirst?.addEventListener('change', resetPage);
  lowestFiveWatch?.addEventListener('change', resetPage);
  pageSizeEl?.addEventListener('change', () => {
    pageSize = Math.max(1, Number(pageSizeEl.value) || 20);
    currentPage = 1;
    renderSystems();
  });
  [customPriority, customState, customPending, customControl, customFlag].forEach(el => {
    el?.addEventListener(el?.tagName === 'INPUT' ? 'input' : 'change', resetPage);
  });
  queueSelectorSummary?.addEventListener('click', () => setBoardView(activeBoardView === 'queue-selected' ? '' : 'queue-selected'));
  clearActiveView?.addEventListener('click', () => setBoardView(''));

  window.addEventListener('wolf-bgs-open-system', event => {
    const system=String(event.detail?.system||'').trim();
    if(!system||!payload)return;
    activeBoardView='';
    if(search)search.value=system;
    if(filter)filter.value='all';
    currentPage=1;
    renderSystems(system);
    window.setTimeout(()=>{
      const card=[...document.querySelectorAll('.wolf-system-card[data-system]')].find(el=>el.dataset.system===system);
      if(!card)return;
      card.open=true;
      card.scrollIntoView({behavior:'smooth',block:'start'});
    },40);
  });
  alertAckButton?.addEventListener('click', async () => {
    if (alertAckButton.disabled) return;
    alertAckButton.disabled = true;
    try {
      await save('ack-alerts', '', {});
    } catch (error) {
      console.error(error);
      alertAckButton.disabled = false;
    }
  });

  alertList?.addEventListener('click', async event => {
    const viewButton = event.target.closest('[data-view-faction-alert]');
    if (viewButton) {
      setBoardView(viewButton.dataset.alertFamily || '');
      return;
    }

    const removeButton = event.target.closest('[data-remove-faction-alert]');
    if (!removeButton) return;
    const system = removeButton.dataset.alertSystem || '';
    const family = removeButton.dataset.alertFamily || '';
    removeButton.disabled = true;
    try {
      await save('remove-alert', system, { family });
    } catch (error) {
      console.error(error);
      removeButton.disabled = false;
    }
  });

  prevPage?.addEventListener('click', () => { if (currentPage > 1) { currentPage -= 1; renderSystems(); } });
  nextPage?.addEventListener('click', () => { currentPage += 1; renderSystems(); });

  async function load(resetUi = true) {
    const reopenSystem = !resetUi ? ([...document.querySelectorAll('.wolf-system-card[open]')][0]?.dataset.system || '') : '';
    if (resetUi) setGateState('checking');

    try {
      const response = await fetchWolfControlWithRetry();

      if (response.status === 401 || response.status === 403) {
        historySession?.clear();
        if (resetUi) setGateState('auth-required', { denied:response.status === 403 });
        return null;
      }

      payload = await response.json();
      trackBoardObservations(payload.systems, !resetUi);
      if(resetUi)historySession?.clear();
      historySession?.ingest(payload.systems,payload.meta?.source,boardComparisons);
      if (viewer) viewer.textContent = `${payload.viewer?.displayName || 'CMDR Wolf258'} · site admin`;
      if (resetUi && pageSizeEl) { pageSizeEl.value = '20'; pageSize = 20; }
      if (resetUi && sort) sort.value = 'influence-desc';
      populateSummary(payload);
      populateAlerts(payload);
      populateGlobal(payload);
      populateSystemDefaults(payload);
      renderSystems(reopenSystem);
      dispatchBoardPayload();
      if (resetUi) setAccess(true);
      return payload;
    } catch (error) {
      console.error('Could not load Wolf BGS Control', error);
      if (!resetUi) return null;

      const serverViewer = error?.payload?.authenticated ? error.payload.viewer : null;
      if (serverViewer) {
        setGateState('service-error', serverViewer);
        return null;
      }

      const session = await fetchSessionState();
      if (session?.authenticated) setGateState('service-error', session);
      else if (session && session.authenticated === false) setGateState('auth-required');
      else setGateState('service-error');
      return null;
    }
  }

  retryButton?.addEventListener('click', () => {
    if (retryButton) retryButton.disabled = true;
    load(true).finally(() => { if (retryButton) retryButton.disabled = false; });
  });

  window.WolfBgsRefresh = () => load(false);
  window.WolfBgsGetSystems = () => (payload?.systems || []).map(system => ({name:system.name})).filter(system => system.name);
  load(true);
})();


// Historical BGS observations: static public-source archive, loaded on demand.
// This viewer makes no authenticated API call, KV access, scheduled refresh or write.
(() => {
  const panel=document.querySelector('[data-bgs-archive]');
  if(!panel)return;
  const input=panel.querySelector('[data-bgs-archive-system]');
  const options=panel.querySelector('[data-bgs-archive-options]');
  const action=panel.querySelector('[data-bgs-archive-view]');
  const status=panel.querySelector('[data-bgs-archive-status]');
  const result=panel.querySelector('[data-bgs-archive-result]');
  const summary=panel.querySelector('[data-bgs-archive-summary]');
  const chart=panel.querySelector('[data-bgs-archive-chart]');
  const table=panel.querySelector('[data-bgs-archive-table]');
  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const intel=window.WolfBgsHistoryIntel;
  if(!intel)return;
  const shortDate=value=>intel.shortDate(intel.stamp(value));
  let archive=null,loading=null;
  function render(){
    if(!archive)return;
    const systemName=String(input?.value||'').trim();
    const row=archive.systems.find(s=>String(s.name||'').toLowerCase()===systemName.toLowerCase());
    if(!row){result.hidden=true;status.textContent='Choose a system from the archive list to show its retained observations.';return}
    const points=intel.archiveSeries(archive,row.name)?.points||[];
    if(!points.length){result.hidden=true;status.textContent='No valid timestamped influence observations were recovered for this system.';return}
    const first=points[0],last=points[points.length-1];
    const delta=Number(last.influence)-Number(first.influence);
    status.textContent=points.length+' archived reports for '+row.name+' · sampled, not continuous · last capture '+shortDate(last.archivedAt);
    result.hidden=false;
    const chip=(label,value)=>'<span class="wolf-chip">'+esc(label)+' <b>'+esc(value)+'</b></span>';
    summary.innerHTML=chip('System',row.name)
      +chip('Archived observations',points.length)
      +chip('First archived',shortDate(first.archivedAt))
      +chip('Last archived',shortDate(last.archivedAt))
      +chip('Last archived INF',Number(last.influence).toFixed(2)+'%')
      +(points.length>1?chip('Sampled endpoint difference',(delta>0?'+':'')+delta.toFixed(2)+' pp'):'');
    chart.innerHTML=intel.plot(points,row.name+' archived capture samples',{dateOnly:true});
    chart.insertAdjacentHTML('beforeend','<div class="wolf-intel-plot-dates"><span>'+esc(shortDate(first.archivedAt))+'</span>'+(first.archivedAt!==last.archivedAt?'<span>'+esc(shortDate(last.archivedAt))+'</span>':'')+'</div>');
    const header='<table class="wolf-bgs-archive-table"><thead><tr><th>Archived (UTC)</th><th>Mongrel influence</th><th>Source report time (raw)</th><th>Reported state (raw)</th><th>Source commit</th></tr></thead><tbody>';
    const rows=points.map(p=>{
      const commit=String(p.commit||'');
      const link=/^[0-9a-f]{12}$/.test(commit)
        ?'<a href="https://github.com/CMDRWolf258/mongrels-squadron/commit/'+commit+'" target="_blank" rel="noopener noreferrer">'+esc(commit)+'</a>'
        :esc(commit);
      return '<tr><td>'+esc(shortDate(p.archivedAt))+'</td><td>'+Number(p.influence).toFixed(2)
        +'%</td><td>'+esc(p.reportedAt||'Unknown')+'</td><td>'+esc(p.state||'Unknown')
        +'</td><td>'+link+'</td></tr>';
    }).join('');
    table.innerHTML=header+rows+'</tbody></table>';
  }
  async function load(){
    if(archive)return archive;
    if(loading)return loading;
    status.textContent='Loading archived GitHub observations…';
    loading=(async()=>{
      archive=await intel.archive.load();
      options.innerHTML=archive.systems.map(s=>'<option value="'+esc(s.name)+'"></option>').join('');
      if(!input.value)input.value=archive.systems.find(s=>s.name==='NGC 2546 Sector UZ-G d10-16')?.name
        ||archive.systems[0]?.name||'';
      render();
      return archive;
    })().catch(error=>{
      status.textContent='Archived observations could not be loaded. Current BGS Control remains unaffected.';
      console.error('BGS historical archive unavailable',error);
      return null;
    }).finally(()=>{loading=null});
    return loading;
  }
  action?.addEventListener('click',()=>{if(archive)render();else load()});
  input?.addEventListener('change',()=>{if(archive)render()});
  input?.addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();if(archive)render();else load()}});
  panel.addEventListener('toggle',()=>{if(panel.open)load()},{passive:true});
})();
