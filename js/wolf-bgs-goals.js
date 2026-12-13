// Advisory-only comparison with existing system objectives.
// This never modifies orders, system settings, faction observations or storage.
(function (root) {
  'use strict';
  const present = value => value !== null && value !== undefined && String(value).trim() !== '';
  const percent = value => {
    if (!present(value)) return null;
    const n = Number(value);
    return Number.isFinite(n) && n >= 0 && n <= 100 ? n : null;
  };
  const format = value => Number(value).toFixed(1) + '%';
  const name = value => String(value ?? '').trim().replace(/\s+/g, ' ').slice(0, 100);
  const key = value => name(value).toLowerCase();
  const choices = value => {
    const source = Array.isArray(value) ? value : present(value) ? String(value).split(',') : [];
    const seen = new Set();
    return source.map(name).filter(label => {
      if (!label || seen.has(key(label))) return false;
      seen.add(key(label));
      return true;
    });
  };
  function evaluate(system) {
    const settings = system?.settings || {};
    const minSet = present(settings.targetMin);
    const maxSet = present(settings.targetMax);
    const min = percent(settings.targetMin);
    const max = percent(settings.targetMax);
    const preferred = choices(settings.desiredStates);
    const avoided = choices(settings.avoidStates);
    if (!minSet && !maxSet && !preferred.length && !avoided.length) {
      return { configured:false, items:[], verified:false };
    }
    // The per-system cycle and coherence checks come from the existing BGS API.
    // Retrieving the page again does not make an old report current.
    const verified = system?.boardComplete === true
      && system?.boardMixedAge !== true
      && system?.dataCondition === 'current'
      && Number.isFinite(Date.parse(system?.activeSnapshotTime || ''));
    const reason = !system?.boardComplete ? 'Faction board incomplete'
      : system?.boardMixedAge ? 'Mixed-age faction observations'
      : system?.dataCondition !== 'current' ? 'Not current for this system BGS cycle'
      : !Number.isFinite(Date.parse(system?.activeSnapshotTime || '')) ? 'Observation time unavailable'
      : '';
    const items = [];
    if (minSet || maxSet) {
      const current = percent(system?.influence);
      const valid = (!minSet || min !== null) && (!maxSet || max !== null)
        && (min === null || max === null || min <= max);
      const target = min !== null && max !== null ? format(min) + '–' + format(max)
        : min !== null ? 'at least ' + format(min)
        : max !== null ? 'at most ' + format(max) : 'invalid range';
      if (!valid) items.push({ kind:'influence', status:'invalid', label:'Influence target', detail:'Check configured minimum and maximum. No target comparison was made.' });
      else if (!verified || current === null) items.push({ kind:'influence', status:'unverified', label:'Influence target',
        detail:(current === null ? 'Influence unknown' : 'Last reported ' + format(current))
          + ' · target ' + target + ' · ' + (reason || 'Cannot verify influence') });
      else items.push({ kind:'influence',
        status:min !== null && current < min ? 'below' : max !== null && current > max ? 'above' : 'in-band',
        label:'Influence target',
        detail:format(current) + ' · target ' + target });
    }
    // These are Mongrel faction states, not arbitrary states elsewhere in the system.
    const reported = Array.isArray(system?.activeStates) ? system.activeStates : present(system?.state)
      ? String(system.state).split(',') : null;
    const active = new Set((reported || []).map(key).filter(Boolean));
    const knownStates = verified && reported !== null;
    if (preferred.length) {
      const matched = preferred.filter(label => active.has(key(label)));
      const missing = preferred.filter(label => !active.has(key(label)));
      items.push({
        kind:'preferred',
        status:!knownStates ? 'unverified' : missing.length ? 'not-observed' : 'observed',
        label:'Preferred states',
        detail:!knownStates ? preferred.join(', ') + ' · ' + (reason || 'State data unavailable')
          : (matched.length ? 'Observed: ' + matched.join(', ') : 'None observed')
            + (missing.length ? ' · Not currently observed: ' + missing.join(', ') : ''),
      });
    }
    if (avoided.length) {
      const matched = avoided.filter(label => active.has(key(label)));
      items.push({
        kind:'avoid',
        status:!knownStates ? 'unverified' : matched.length ? 'observed-avoid' : 'not-observed',
        label:'Avoid states',
        detail:!knownStates ? avoided.join(', ') + ' · ' + (reason || 'State data unavailable')
          : matched.length ? 'Currently observed: ' + matched.join(', ')
          : 'Not currently observed: ' + avoided.join(', '),
      });
    }
    return { configured:true, verified, items };
  }
  root.WolfBgsGoalWatch = Object.freeze({ evaluate });

  // Daily briefing is a presentation of already-loaded site-admin data.
  // Priority is display-only; it does not feed the Daily Orders engine.
  function buildBriefing(payload, comparisons = new Map(), previous = null) {
    const rows = Array.isArray(payload?.systems) ? payload.systems : [];
    const alerts = Array.isArray(payload?.alerts) ? payload.alerts : [];
    const alertMap = new Map();
    for (const alert of alerts) {
      const id = key(alert.system);
      if (!alertMap.has(id)) alertMap.set(id, []);
      alertMap.get(id).push(alert);
    }
    const dated = value => typeof value === 'string' && /(?:Z|[+-]\d\d:\d\d)$/i.test(value) && Number.isFinite(Date.parse(value));
    const coherent = s => s?.boardComplete === true && s?.boardMixedAge === false && dated(s?.activeSnapshotTime);
    const flags = {current:0, stale:0, unknown:0, incomplete:0, mixed:0, conflicts:0, newer:0, refetched:0, changed:0, attention:0};
    const systems = rows.filter(s => key(s?.name)).map(s => {
      const id = key(s.name);
      const comparison = comparisons.get(id) || null;
      const before = previous?.get(id);
      const quality = !dated(s.activeSnapshotTime) ? 'unknown' : s.dataCondition === 'current' ? 'current' : s.dataCondition === 'stale' ? 'stale' : 'unknown';
      flags[quality]++;
      if (s.boardComplete !== true) flags.incomplete++;
      if (s.boardMixedAge === true) flags.mixed++;
      if (comparison?.code === 'same-time-conflict') flags.conflicts++;
      const newer = ['external','scout'].includes(s.activeSnapshotSource) && dated(before?.activeSnapshotTime) && dated(s.activeSnapshotTime) && Date.parse(s.activeSnapshotTime)>Date.parse(before.activeSnapshotTime) && ['newer-same','newer-different','partial'].includes(comparison?.code);
      const refetched = ['retrieved','retrieved-unknown'].includes(comparison?.code);
      if (newer) flags.newer++;
      if (refetched) flags.refetched++;
      const comparable = newer && coherent(s) && coherent(before) && comparison.code !== 'partial'
        && ['external','scout'].includes(s.activeSnapshotSource)
        && before.activeSnapshotSource === s.activeSnapshotSource && Date.parse(s.activeSnapshotTime) > Date.parse(before.activeSnapshotTime);
      const current = percent(s.influence), prior = percent(before?.influence);
      const delta = comparable && current !== null && prior !== null && current !== prior
        ? { before:prior, after:current, points:Math.round((current-prior)*100)/100, at:before.activeSnapshotTime } : null;
      if (delta) flags.changed++;
      const stateChanges = [];
      if (comparable) for (const [field,label] of [['activeStates','Active states'],['pendingStates','Pending states']]) {
        if (!Array.isArray(before[field]) || !Array.isArray(s[field])) continue;
        if (JSON.stringify(choices(before[field]).map(key).sort()) !== JSON.stringify(choices(s[field]).map(key).sort())) stateChanges.push({label,before:choices(before[field]).join(', ') || 'None reported',after:choices(s[field]).join(', ') || 'None reported',at:before.activeSnapshotTime});
      }
      const securityChange = before && present(before.securitySource) && before.securitySource === s.securitySource && dated(before.securitySourceUpdated) && dated(s.securitySourceUpdated) && Date.parse(s.securitySourceUpdated)>Date.parse(before.securitySourceUpdated) && present(before.security) && present(s.security) && key(before.security)!==key(s.security)
        ? {before:before.securityDisplay?.label || before.security,after:s.securityDisplay?.label || s.security,at:before.securitySourceUpdated} : null;
      const goal = evaluate(s);
      const retained = alertMap.get(id) || [];
      const reasons = [];
      let priority = 0;
      const add = (rank, label) => { priority = Math.max(priority,rank); reasons.push(label); };
      if (s.retreatPending) add(5,'Reported retreat pending');
      else if (s.retreatRisk) add(5,'Existing retreat-risk indicator');
      if (retained.length) add(retained.some(a=>a.family==='retreat')?5:4,'Retained faction alerts');
      if (s.mongrelConflict) add(4,'Reported active Mongrel conflict');
      else if (s.activeConflict) add(3,'Reported active system conflict');
      if (s.pendingConflict) add(3,'Reported pending system conflict');
      if (comparison?.code === 'same-time-conflict') add(4,'Conflicting values at the same report time');
      if (['older-report','source-changed'].includes(comparison?.code)) add(2,comparison.label);
      if (goal.items.some(i=>['below','above','observed-avoid','invalid'].includes(i.status))) add(3,'Configured goal needs review');
      if (quality !== 'current' || s.boardComplete !== true || s.boardMixedAge === true) add(2,'Verify report quality');
      if (goal.items.some(i=>i.kind==='preferred' && i.status==='not-observed')) add(1,'Preferred state not currently observed');
      if (newer && comparison.code==='newer-different') add(2,'Newer report with differing values');
      if (securityChange) add(2,'Newer security report differs');
      if (priority) flags.attention++;
      const stateList = (values, fallback) => Array.isArray(values) ? values.map(name).filter(Boolean).join(', ') || 'None reported' : present(fallback) ? name(fallback) : 'Unknown';
      const advisory = [];
      if (quality !== 'current' || !coherent(s) || comparison?.code === 'same-time-conflict') advisory.push('Seek a complete, current report before relying on this board.');
      if (s.retreatPending || s.retreatRisk || retained.length || s.activeConflict || s.pendingConflict) advisory.push('Review existing faction alerts and conflict details; no order is recommended.');
      if (goal.items.some(i=>['below','above','observed-avoid','not-observed','invalid'].includes(i.status))) advisory.push('Review configured goals against verified observations.');
      return {name:s.name, priority, reasons, quality, complete:s.boardComplete === true, mixed:s.boardMixedAge === true,
        source:s.activeSnapshotSource || 'Unknown', provider:s.activeSnapshotSource==='scout' ? s.scoutSourceKind || s.scoutSource || 'Scout' : s.activeSnapshotSource==='external' ? payload.meta?.source || 'External' : s.activeSnapshotSource==='manual' ? 'Manual submission' : 'Unknown',
        at:s.activeSnapshotTime || null, fetched:s.sourceFetchedAt || null, influence:current, control:s.control || 'Unknown',
        active:stateList(s.activeStates,s.state), pending:stateList(s.pendingStates), goal, retained,
        security:s.securityDisplay?.label || s.securityLocalized || s.security || 'Unknown', securitySource:s.securitySource || 'Unknown', securityAt:s.securitySourceUpdated || null,
        conflicts:[...(s.activeConflictRows || []).map(f=>({phase:'Active',name:f.name,type:f.type || f.state})),...(s.pendingConflictRows || []).map(f=>({phase:'Pending',name:f.name,type:f.type || f.state}))],
        comparison:comparison && s.activeSnapshotSource !== 'manual' ? comparison : null, delta, stateChanges, securityChange, advisory};
    }).sort((a,b)=>b.priority-a.priority || a.name.localeCompare(b.name));
    return {systems, flags, alerts:alerts.length, unreviewed:alerts.filter(a=>!a.reviewedAt).length, baseline:previous !== null,
      snapshot:payload?.meta?.generatedAt || null};
  }
  root.WolfBgsBriefing = Object.freeze({ build:buildBriefing });

})(typeof window !== 'undefined' ? window : globalThis);
