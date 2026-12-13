// Read-only, in-page comparison of consecutive BGS board responses.
// A newer retrieval is not a newer observation; neither establishes a BGS tick.
(function (root) {
  'use strict';
  const text = value => String(value ?? '').trim().toLowerCase();
  const list = value => (Array.isArray(value) ? value : []).map(text).sort();
  const number = value => value === null || value === undefined || value === '' || !Number.isFinite(Number(value)) ? null : Number(value);
  function timestamp(value) {
    if (!value) return null;
    let date = String(value).trim();
    if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?$/.test(date)) date += 'Z';
    const time = Date.parse(date);
    return Number.isFinite(time) ? time : null;
  }
  function identity(system) {
    return text(system?.name);
  }
  function provider(system) {
    return [text(system?.activeSnapshotSource), text(system?.activeSnapshotSource === 'scout' ? system?.scoutSourceKind : '')].join('/');
  }
  function boardSignature(system) {
    const factions = (Array.isArray(system?.factions) ? system.factions : []).map(f => ({
      name: text(f?.name), influence: number(f?.influence), state: text(f?.state),
      pending: list(f?.pendingStates ?? f?.pending?.split?.(',') ?? []),
      recovering: list(f?.recoveringStates ?? f?.recovering?.split?.(',') ?? []),
      government: text(f?.government),
    })).sort((a,b) => a.name.localeCompare(b.name));
    return JSON.stringify({
      control: text(system?.control), influence: number(system?.influence), state: text(system?.state),
      active: list(system?.activeStates), pending: list(system?.pendingStates),
      recovering: list(system?.recoveringStates), security: text(system?.security),
      government: text(system?.government), factions,
    });
  }
  function compare(previous, current) {
    if (!previous || !current || !identity(previous) || identity(previous) !== identity(current)) return null;
    if (provider(previous) !== provider(current)) return { code:'source-changed', label:'Report source changed', detail:'Source changed; values are not comparable as a gameplay trend.' };
    const before = timestamp(previous.activeSnapshotTime);
    const after = timestamp(current.activeSnapshotTime);
    const earlierFetch = timestamp(previous.sourceFetchedAt);
    const laterFetch = timestamp(current.sourceFetchedAt);
    if (before !== null && after !== null && after < before) return { code:'older-report', label:'Older report selected', detail:'The chosen observation is older than the previous page response.' };
    if (before === null || after === null) {
      return laterFetch !== null && earlierFetch !== null && laterFetch > earlierFetch
        ? { code:'retrieved-unknown', label:'Refetched · report time unknown', detail:'Retrieval time advanced; a newer BGS observation is not established.' }
        : null;
    }
    if (after === before) {
      if (boardSignature(previous) !== boardSignature(current)) return { code:'same-time-conflict', label:'Values differ · same report time', detail:'Reported values differ without a newer observation timestamp. Do not infer a BGS tick.' };
      return laterFetch !== null && earlierFetch !== null && laterFetch > earlierFetch
        ? { code:'retrieved', label:'Refetched · observation unchanged', detail:'The provider fetched data again; the observation time and reported values are unchanged.' }
        : null;
    }
    if (previous.boardComplete !== true || current.boardComplete !== true) return { code:'partial', label:'Newer partial report', detail:'A newer timestamp exists, but the faction board is incomplete; changes cannot be reliably compared.' };
    return boardSignature(previous) === boardSignature(current)
      ? { code:'newer-same', label:'Newer report · same values', detail:'Observation time advanced, but the compared reported fields are unchanged. This does not establish a BGS tick.' }
      : { code:'newer-different', label:'Newer report · values differ', detail:'Observation time advanced and reported values differ. Cause and tick timing are not established.' };
  }
  function index(systems) {
    return new Map((Array.isArray(systems) ? systems : []).filter(s => identity(s)).map(s => [identity(s), s]));
  }
  function compareBoards(previousBoards, nextSystems) {
    const current = index(nextSystems);
    const differences = new Map();
    if (previousBoards) for (const [key, row] of current) {
      const comparison = compare(previousBoards.get(key), row);
      if (comparison) differences.set(key, comparison);
    }
    return { current, differences };
  }
  root.WolfBgsObservation = Object.freeze({ identity, compare, compareBoards });
})(typeof window !== 'undefined' ? window : globalThis);
