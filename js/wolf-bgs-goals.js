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
})(typeof window !== 'undefined' ? window : globalThis);
