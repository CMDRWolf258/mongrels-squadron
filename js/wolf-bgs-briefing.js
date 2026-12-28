// Phase 3B Stage 1: advisory-only briefing from the already-authenticated BGS Control payload.
// This file makes NO requests and does not persist or alter source data, alerts or orders.
(function (root) {
  'use strict';
  const lower = value => String(value ?? '').trim().toLowerCase();
  const safe = value => String(value ?? '').replace(/[&<>"']/g, char => ({
    '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;',
  })[char]);
  const names = value => Array.isArray(value) ? value.filter(Boolean).map(String) : [];
  const presentNumber = value => value === null || value === undefined || value === ''
    || !Number.isFinite(Number(value)) ? null : Number(value);
  const validTime = value => typeof value === 'string' && /(?:Z|[+-]\d\d:\d\d)$/i.test(value) && Number.isFinite(Date.parse(value));
  const coherent = s => s?.boardComplete === true && s?.boardMixedAge === false && validTime(s?.activeSnapshotTime);
  const percent = v => {const n=presentNumber(v);return n!==null && n>=0 && n<=100 ? n : null;};
  const reportLabel = system => {
    const source = lower(system.activeSnapshotSource);
    if (source === 'manual') return 'Manual faction board';
    if (source === 'scout') return lower(system.scoutSourceKind) === 'frontier-capi'
      ? 'Frontier CAPI via Scout' : 'Mongrel Scout';
    if (source === 'external') return 'External faction board';
    return 'Fallback / unverified source';
  };
  function observationQuality(system) {
    if (!system.boardComplete) return 'Incomplete faction board';
    if (system.boardMixedAge) return 'Mixed-age faction board';
    if (!validTime(system.activeSnapshotTime)) return 'Undated observation';
    if (system.dataCondition === 'stale') return 'Outdated for this BGS cycle';
    if (system.dataCondition !== 'current') return 'Cycle freshness unverified';
    return 'Current for configured cycle';
  }
  function evaluate(data, comparisons) {
    const systems = Array.isArray(data?.systems) ? data.systems : [];
    const alerts = Array.isArray(data?.alerts) ? data.alerts : [];
    const differences = comparisons && typeof comparisons.get === 'function' ? comparisons : new Map();
    const alertsBySystem = new Map();
    for (const alert of alerts) {
      const key = lower(alert?.system);
      if (!key) continue;
      if (!alertsBySystem.has(key)) alertsBySystem.set(key, []);
      alertsBySystem.get(key).push(alert);
    }
    const rows = systems.filter(system => String(system?.name || '').trim()).map(system => {
      const quality = observationQuality(system);
      const verified = quality === 'Current for configured cycle';
      const influence = percent(system.influence);
      const goal = root.WolfBgsGoalWatch?.evaluate(system) || { configured:false, verified:false, items:[] };
      const before = data?.previousBoards?.get?.(lower(system.name));
      const comparison = system.activeSnapshotSource === 'manual' ? null : differences.get(lower(system.name)) || null;
      const newer = ['newer-same','newer-different','partial'].includes(comparison?.code);
      const comparable = newer && comparison.code !== 'partial' && coherent(before) && coherent(system)
        && ['external','scout'].includes(system.activeSnapshotSource) && before.activeSnapshotSource === system.activeSnapshotSource
        && (system.activeSnapshotSource !== 'scout' || lower(before.scoutSourceKind)===lower(system.scoutSourceKind))
        && Date.parse(system.activeSnapshotTime)>Date.parse(before.activeSnapshotTime);
      const priorInfluence = percent(before?.influence);
      const changes = [];
      if (comparable && priorInfluence !== null && influence !== null && influence !== priorInfluence) {
        const points = Math.round((influence-priorInfluence)*100)/100;
        changes.push({label:'Influence',before:priorInfluence.toFixed(2)+'%',after:influence.toFixed(2)+'% ('+(points>0?'+':'')+points+' pp)',at:before.activeSnapshotTime});
      }
      if (comparable) for (const [field,label] of [['activeStates','Active states'],['pendingStates','Pending states']]) {
        if (!Array.isArray(before[field]) || !Array.isArray(system[field])) continue;
        const normalized = v => [...new Set(names(v).map(lower))].sort().join('|');
        if (normalized(before[field]) !== normalized(system[field])) changes.push({label,before:names(before[field]).join(', ') || 'None reported',after:names(system[field]).join(', ') || 'None reported',at:before.activeSnapshotTime});
      }
      if (before && before.securitySource && before.securitySource === system.securitySource && validTime(before.securitySourceUpdated) && validTime(system.securitySourceUpdated)
        && Date.parse(system.securitySourceUpdated)>Date.parse(before.securitySourceUpdated) && before.security && system.security && lower(before.security)!==lower(system.security)) {
        changes.push({label:'Security',before:before.securityDisplay?.label || before.security,after:system.securityDisplay?.label || system.security,at:before.securitySourceUpdated});
      }
      const retained = alertsBySystem.get(lower(system.name)) || [];
      const issues = [];
      let rank = 9;
      const flag = (level, title, investigation) => {
        rank = Math.min(rank, level);
        issues.push({ title, investigation });
      };
      if (system.retreatPending) flag(0,
        'Retreat pending (reported' + (verified ? '' : ', unverified') + ')',
        'Review the pending faction state and validated report before choosing a response.');
      if (system.retreatRisk) flag(1,
        'Low influence reported' + (influence === null ? '' : ' (' + influence.toFixed(1) + '%)'),
        'Verify the influence report and existing guardrails; a low report alone does not establish a trend.');
      if (system.activeConflict || system.pendingConflict || system.conflict) flag(2,
        (system.activeConflict ? 'Active' : system.pendingConflict ? 'Pending' : 'Reported') + ' system conflict'
          + (system.mongrelConflict ? ' · Mongrels involved' : ' · participation not established'),
        'Confirm participant pairs and conflict phase; do not assume every system conflict involves the Mongrels.');
      for (const item of goal.items || []) {
        if (item.status === 'below' || item.status === 'above' || item.status === 'observed-avoid') {
          flag(3, item.label + ': ' + item.detail,
            'Investigate reported goal deviation; this is advisory, not an order or proven BGS effect.');
        } else if (item.kind === 'preferred' && item.status === 'not-observed') {
          flag(7, 'Preferred state not currently observed', 'Review the reported active states against existing goals. No activity or order is recommended.');
        } else if (item.status === 'invalid') {
          flag(5, 'Goal configuration needs review',
            'Inspect the existing configured target values; no comparison was calculated.');
        }
      }
      if (!verified) flag(4, quality,
        'Collect or inspect a complete, coherent, current faction board before interpreting influence or state changes.');
      if (['critical','high'].includes(lower(system.settings?.priority))) flag(6,
        String(system.settings.priority).toUpperCase() + ' configured priority',
        'Review against established objectives; the briefing does not change priority or issue orders.');
      if (system.settings?.queueSelected) flag(7, 'Existing queue selector',
        'Review the system in the Control Deck; queue selection is not modified here.');
      if (comparison?.code === 'newer-different') flag(3,
        'Newer observation · reported fields differ',
        'Compare the two same-session reports. This does not establish a BGS tick or a cause.');
      if (comparison?.code === 'same-time-conflict') flag(2,
        'Conflicting values · same observation time',
        'Resolve source ambiguity before treating the values as a change.');
      if (changes.some(c=>c.label==='Security')) flag(3,'Newer security report differs','Review the independently dated security observation; no causal attribution.');
      if (retained.length) flag(retained.some(a=>a.family==='retreat')?0:2,
        retained.length + ' retained faction alert(s)',
        'Check the existing Faction Alerts panel for alert status and provenance.');
      const active = names(system.activeStates);
      const pending = names(system.pendingStates);
      const opportunity = [...active.map(state => ({state,phase:'active'})), ...pending.map(state => ({state,phase:'pending'}))]
        .filter(item => ['boom','civil liberty'].includes(lower(item.state)));
      if (opportunity.length) flag(8, 'Relevant state reported: ' + opportunity.map(item => item.state + ' (' + item.phase + ')').join(', '),
        'Review the reported state against existing objectives; no activity-to-state effect is inferred.');
      return {
        name:String(system.name), rank, issues, quality, verified, influence,
        source:reportLabel(system)+(system.activeSnapshotSource==='external' && data.source?' · '+data.source:''), observedAt:validTime(system.activeSnapshotTime) ? system.activeSnapshotTime : null,
        fetchedAt:validTime(system.sourceFetchedAt) ? system.sourceFetchedAt : null,
        active, pending, security:system.securityDisplay?.label || system.securityLocalized || system.security || '',
        securitySource:system.securitySource || '', securityUpdated:system.securitySourceUpdated || null,
        goal, comparison, changes, retained, conflicts:[...(Array.isArray(system.activeConflictRows)?system.activeConflictRows:[]).map(f=>({phase:'Active',name:f.name,type:f.type||f.state})),...(Array.isArray(system.pendingConflictRows)?system.pendingConflictRows:[]).map(f=>({phase:'Pending',name:f.name,type:f.type||f.state}))], control:system.control || '', attention:issues.length > 0,
      };
    });
    rows.sort((a,b) => a.rank-b.rank || b.issues.length-a.issues.length || a.name.localeCompare(b.name));
    const flagged = rows.filter(row => row.attention);
    const comparisonsList = rows.filter(row => row.comparison);
    return {
      rows, flagged, shown:flagged.slice(0,6), remainder:flagged.slice(6), other:rows.filter(row=>!row.attention),
      systems:rows.length,
      current:rows.filter(row => row.verified).length,
      incomplete:rows.filter(row => !row.verified).length,
      newReports:comparisonsList.filter(row => ['newer-same','newer-different','partial'].includes(row.comparison.code)).length,
      changedReports:comparisonsList.filter(row => row.comparison.code === 'newer-different').length,
      ambiguousReports:comparisonsList.filter(row => row.comparison.code === 'same-time-conflict').length,
      refetches:comparisonsList.filter(row => ['retrieved','retrieved-unknown'].includes(row.comparison.code)).length,
      alertCount:alerts.length,
      unreviewedAlerts:alerts.filter(alert => !alert.reviewedAt).length,
    };
  }
  root.WolfBgsBriefing = Object.freeze({ evaluate, observationQuality });

  // Rendering is limited to the existing site-admin-gated Wolf BGS Control view.
  // Listen to the same payload event that other existing controls already use.
  if (!root.document || !root.addEventListener) return;
  const panel = root.document.querySelector('[data-bgs-briefing]');
  if (!panel) return;
  const headline = panel.querySelector('[data-bgs-briefing-headline]');
  const stats = panel.querySelector('[data-bgs-briefing-stats]');
  const lead = panel.querySelector('[data-bgs-briefing-lead]');
  const extra = panel.querySelector('[data-bgs-briefing-more]');
  const extraLabel = panel.querySelector('[data-bgs-briefing-more-label]');
  const evidence = panel.querySelector('[data-bgs-briefing-evidence]');
  const stamp = value => {
    if (!value) return 'Observation time unknown';
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? 'Observation time unknown' : date.toLocaleString();
  };
  const rowMarkup = row => {
    const goalDetails = row.goal.configured
      ? '<div><strong>Configured Goal Watch</strong><p>' + row.goal.items.map(item =>
          safe(item.label + ': ' + item.detail + ' (' + item.status + ')')).join(' · ') + '</p></div>'
      : '<p>No configured Goal Watch targets for this system.</p>';
    const field = (label, value) => '<span><b>' + safe(label) + '</b> ' + safe(value) + '</span>';
    return '<details class="wolf-briefing-row"><summary><span class="wolf-briefing-row-main"><strong>'
      + safe(row.name) + '</strong><small>' + safe(row.issues[0]?.title || 'No flagged concern') + '</small></span>'
      + '<span class="wolf-briefing-row-source">' + safe(row.source) + ' · ' + safe(stamp(row.observedAt))
      + '</span></summary><div class="wolf-briefing-detail"><div class="wolf-briefing-facts">'
      + field('Influence', row.influence === null ? 'Unknown' : row.influence.toFixed(1) + '%')
      + field('Quality', row.quality)
      + field('Active', row.active.length ? row.active.join(', ') : 'Not reported')
      + field('Pending', row.pending.length ? row.pending.join(', ') : 'Not reported')
      + field('Security', row.security || 'Unknown')
      + field('Security observation', (row.securitySource || 'Source unspecified') + ' · ' + stamp(row.securityUpdated))
      + field('Controller', row.control || 'Unknown')
      + field('Observation source', row.source)
      + field('Observation', stamp(row.observedAt))
      + field('Retrieved', row.fetchedAt ? stamp(row.fetchedAt) : 'Not reported')
      + '</div>' + (row.comparison?.code==='same-time-conflict'?'<p>Goal Watch reflects the selected report; the discrepancy remains unresolved.</p>':'') + goalDetails
      + (row.conflicts.length?'<p>Validated conflict participants: '+safe(row.conflicts.map(f=>[f.phase,f.name,f.type].filter(Boolean).join(' · ')).join('; '))+'</p>':'')
      + (row.retained.length?'<ul>'+row.retained.map(a=>'<li>'+safe(a.detail||a.family)+' · '+safe(a.phase||'Unknown')+' · detected '+safe(stamp(a.firstSeenAt))+' · '+(a.reviewedAt?'Acknowledged; still retained':'Unreviewed')+'</li>').join('')+'</ul>':'')
      + row.changes.map(c=>'<p><b>'+safe(c.label)+'</b> '+safe(c.before)+' → '+safe(c.after)+' · prior report '+safe(stamp(c.at))+'; no tick or cause inferred.</p>').join('')
      + '<div><strong>Investigation suggestions · advisory only</strong><ul>'
      + row.issues.map(issue => '<li><b>' + safe(issue.title) + ':</b> ' + safe(issue.investigation) + '</li>').join('')
      + '</ul></div>'
      + (row.comparison ? '<p class="wolf-briefing-comparison"><b>Same-session comparison:</b> '
          + safe(row.comparison.label) + ' · ' + safe(row.comparison.detail) + '</p>'
        : '<p>Historical change not established from this page load. The separate archived viewer contains only sparse sampled reports.</p>')
      + '<button type="button" class="btn btn-secondary btn-compact wolf-briefing-open-system" data-deck-open-system="'+safe(row.name)+'">Open system control</button></div></details>';
  };
  function render(detail) {
    if (detail?.viewer?.access !== 'site_admin') return;
    const briefing = evaluate(detail, detail.comparisons);
    if (headline) headline.textContent = briefing.flagged.length
      ? briefing.flagged.length + ' monitored systems flagged for review'
      : 'No existing priority or evidence flags in the loaded board';
    if (stats) stats.innerHTML = [
      briefing.current + '/' + briefing.systems + ' cycle-current complete boards',
      briefing.incomplete + ' needing data verification',
      briefing.alertCount + ' retained alerts (' + briefing.unreviewedAlerts + ' unreviewed)',
      briefing.newReports + ' newer same-session observations',
    ].map(text => '<span class="wolf-briefing-stat">' + safe(text) + '</span>').join('');
    if (lead) lead.innerHTML = briefing.shown.length
      ? briefing.shown.map(rowMarkup).join('')
      : '<p class="wolf-section-intro">No attention flags in the available records. This does not prove that every system is healthy.</p>';
    if (extra) extra.innerHTML = briefing.remainder.map(rowMarkup).join('') + briefing.other.map(rowMarkup).join('');
    if (extraLabel) extraLabel.textContent = 'Additional flagged systems ('+briefing.remainder.length+') · other monitored systems ('+briefing.other.length+')';
    if (evidence) evidence.textContent = 'Same-session evidence: ' + briefing.changedReports + ' newer reports with differing values; '
      + briefing.ambiguousReports + ' conflicting same-time reports; ' + briefing.refetches
      + ' refetches without an established newer observation. No prior browser-session baseline or continuous history is assumed. '
      + 'Changes are not attributed to squadron activity; activity correlation is unavailable in this payload. Acknowledgment is not alert resolution. '
      + 'Each system has its own report timing; no common BGS tick is inferred.';
  }
  root.addEventListener('wolf-bgs-payload-updated', event => render(event.detail));
})(typeof window !== 'undefined' ? window : globalThis);
