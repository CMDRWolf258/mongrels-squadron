import { json, readSession } from '../../../lib/auth.js';
import { configuredTicksElapsed, nextConfiguredTickAfter, resolveSystemWorkCycle } from '../../../lib/daily-order-cycle.js';
import { validatedConflictRows } from '../../../lib/bgs-conflict-validation.js';
import { inspectLegacyBoard, ESTIMATE_RULES } from '../../../lib/wolf-bgs-estimation.js';
import { validatePair } from '../../../lib/bgs-snapshot-store.js';
import { EVIDENCE_SOURCE, evidenceClock, vaultBoardObservation, vaultBoardIdentity } from '../../../lib/bgs-evidence.js';
import { systemSecurityDisplay } from '../../../lib/system-security.js';

const CONTROL_KV_KEY = 'wolf-bgs-control-v1';
const SCOUT_SNAPSHOTS_KEY = 'wolf-bgs-scout-snapshots-v1';
const RULES_KV_KEY = 'wolf-bgs-rules-v1';
const MONGREL = 'Regiment of Imperial Mongrels';
const ALERT_FAMILIES = ['retreat','conflict','bust','civil-unrest'];
const CONFLICT_STATES = new Set(['war','civil war','election']);

const DEFAULTS = {
  defaultTick: '19:00',
  freshnessMode: 'tick-cycle',
  transitionMinutes: 90,
  lateGraceHours: 3,
  maxDailySystems: 6,
  rolloverPolicy: 'safety',
  requirePostTickForNormalOrders: true,
  allowEmergencyWithStaleData: false,
};

const SYSTEM_DEFAULTS = {
  priority: 'normal',
  controlPolicy: 'maintain-existing',
  targetMin: null,
  targetMax: null,
  desiredStates: [],
  avoidStates: [],
  protectRetreat: true,
  avoidExpansion: false,
  allowDailyOrders: true,
  autoGenerateOrders: true,
  emergencyOverride: true,
  reactRetreat: true,
  reactConflict: true,
  reactExpansion: true,
  reactInfluence: true,
  reactStates: true,
};

export async function onRequestGet({ request, env }) {
  const auth = await requireSiteAdmin(request, env);
  if (auth.response) return auth.response;

  try {
    const [live, boards, control, scoutState, factionStrategyMap] = await Promise.all([
      fetchLive(request),
      fetchBoards(request),
      readControl(env),
      readScoutSnapshots(env),
      readAlertFactionStrategies(env),
    ]);
    const payload = buildPayload(live, boards, control, auth.session, scoutState);
    const alertsChanged = refreshAlertEpisodes(control, payload.systems, new Date().toISOString(), scoutState.conflictHistory, factionStrategyMap);
    attachConflictTracking(payload, control);
    attachAlertData(payload, control);
    if (alertsChanged && env?.DAILY_ORDERS && typeof env.DAILY_ORDERS.put === 'function') {
      await env.DAILY_ORDERS.put(CONTROL_KV_KEY, JSON.stringify(control));
    }
    return json(payload, { headers: privateHeaders() });
  } catch (error) {
    console.error('Could not build Wolf BGS Control data', error);
    return json({
      ok:false,
      error:'wolf_bgs_unavailable',
      authenticated:true,
      viewer:{
        displayName:auth.session.displayName || auth.session.username || 'CMDR Wolf258',
        username:auth.session.username || '',
        access:auth.session.access,
      },
    }, { status:503, headers:privateHeaders() });
  }
}

export async function onRequestPut({ request, env }) {
  const auth = await requireSiteAdmin(request, env);
  if (auth.response) return auth.response;

  const originError = validateSameOrigin(request);
  if (originError) return originError;

  if (!env?.DAILY_ORDERS || typeof env.DAILY_ORDERS.put !== 'function') {
    return json({ ok: false, error: 'bgs_storage_not_configured' }, { status: 503, headers: privateHeaders() });
  }

  let body;
  try { body = await request.json(); }
  catch { return json({ ok: false, error: 'invalid_json' }, { status: 400, headers: privateHeaders() }); }

  const action = cleanText(body?.action, '', 40);
  const now = new Date().toISOString();
  const actor = auth.session.displayName || auth.session.username || 'CMDR Wolf258';
  const control = await readControl(env);

  if (action === 'save-global') {
    control.defaults = normalizeDefaults(body.defaults);
    control.globalUpdatedAt = now;
    control.globalUpdatedBy = actor;
  } else if (action === 'save-system-defaults') {
    control.systemDefaults = normalizeSystemDefaults(body.systemDefaults);
    control.systemDefaultsUpdatedAt = now;
    control.systemDefaultsUpdatedBy = actor;
  } else if (action === 'save-system') {
    const name = cleanText(body?.system, '', 140);
    if (!name) return json({ ok: false, error: 'system_required' }, { status: 400, headers: privateHeaders() });
    const existing = control.systemSettings[name] || {};
    control.systemSettings[name] = {
      ...normalizeSystemSettings(body.settings, control.systemDefaults),
      favorite: body?.settings?.favorite === undefined ? Boolean(existing.favorite) : Boolean(body.settings.favorite),
      queueSelected: body?.settings?.queueSelected === undefined ? Boolean(existing.queueSelected) : Boolean(body.settings.queueSelected),
      updatedAt: now,
      updatedBy: actor,
    };
  } else if (action === 'toggle-favorite') {
    const name = cleanText(body?.system, '', 140);
    if (!name) return json({ ok: false, error: 'system_required' }, { status: 400, headers: privateHeaders() });
    const existing = control.systemSettings[name] || {};
    control.systemSettings[name] = {
      ...normalizeSystemSettings(existing, control.systemDefaults),
      favorite: Boolean(body.favorite),
      updatedAt: now,
      updatedBy: actor,
    };
  } else if (action === 'toggle-queue-selector') {
    const name = cleanText(body?.system, '', 140);
    if (!name) return json({ ok: false, error: 'system_required' }, { status: 400, headers: privateHeaders() });
    const existing = control.systemSettings[name] || {};
    control.systemSettings[name] = {
      ...normalizeSystemSettings(existing, control.systemDefaults),
      favorite: Boolean(existing.favorite),
      queueSelected: Boolean(body.queueSelected),
      updatedAt: now,
      updatedBy: actor,
    };
  } else if (action === 'set-conflict-day') {
    const name = cleanText(body?.system, '', 140);
    const factionA = cleanText(body?.factionA, '', 120);
    const factionB = cleanText(body?.factionB, '', 120);
    const day = Math.round(Number(body?.day));
    if (!name) return json({ ok: false, error: 'system_required' }, { status: 400, headers: privateHeaders() });
    if (!Number.isFinite(day) || day < 1 || day > 7) {
      return json({ ok: false, error: 'conflict_day_invalid' }, { status: 400, headers: privateHeaders() });
    }
    if (factionA || factionB) {
      if (!factionA || !factionB || norm(factionA) === norm(factionB)) {
        return json({ ok:false, error:'conflict_pair_invalid' }, { status:400, headers:privateHeaders() });
      }
      control.conflictPairDayOverrides = normalizeConflictPairDayOverrides(control.conflictPairDayOverrides);
      if (!control.conflictPairDayOverrides[name]) control.conflictPairDayOverrides[name] = {};
      control.conflictPairDayOverrides[name][conflictPairNamesKey(factionA,factionB)] = { factionA, factionB, day, setAt:now, setBy:actor };
    } else {
      // Legacy single-conflict anchor retained for backwards compatibility.
      control.conflictDayOverrides = control.conflictDayOverrides && typeof control.conflictDayOverrides === 'object' ? control.conflictDayOverrides : {};
      control.conflictDayOverrides[name] = { day, setAt: now, setBy: actor };
    }
  } else if (action === 'clear-conflict-day') {
    const name = cleanText(body?.system, '', 140);
    const factionA = cleanText(body?.factionA, '', 120);
    const factionB = cleanText(body?.factionB, '', 120);
    if (!name) return json({ ok: false, error: 'system_required' }, { status: 400, headers: privateHeaders() });
    if (factionA || factionB) {
      if (!factionA || !factionB || norm(factionA) === norm(factionB)) {
        return json({ ok:false, error:'conflict_pair_invalid' }, { status:400, headers:privateHeaders() });
      }
      control.conflictPairDayOverrides = normalizeConflictPairDayOverrides(control.conflictPairDayOverrides);
      const key = conflictPairNamesKey(factionA,factionB);
      if (control.conflictPairDayOverrides[name]) {
        delete control.conflictPairDayOverrides[name][key];
        if (!Object.keys(control.conflictPairDayOverrides[name]).length) delete control.conflictPairDayOverrides[name];
      }
    } else if (control.conflictDayOverrides) {
      delete control.conflictDayOverrides[name];
    }
  } else if (action === 'ack-alerts') {
    control.alertEpisodes = control.alertEpisodes && typeof control.alertEpisodes === 'object' ? control.alertEpisodes : {};
    for (const episode of Object.values(control.alertEpisodes)) {
      if (episode && !episode.removedAt && !episode.reviewedAt) episode.reviewedAt = now;
    }
  } else if (action === 'remove-alert') {
    const name = cleanText(body?.system, '', 140);
    const family = cleanText(body?.family, '', 40);
    if (!name || !ALERT_FAMILIES.includes(family)) {
      return json({ ok: false, error: 'alert_required' }, { status: 400, headers: privateHeaders() });
    }
    const key = alertKey(name, family);
    if (control.alertEpisodes?.[key]) control.alertEpisodes[key].removedAt = now;
  } else if (action === 'submit-status') {
    const name = cleanText(body?.system, '', 140);
    if (!name) return json({ ok: false, error: 'system_required' }, { status: 400, headers: privateHeaders() });
    control.manualSnapshots[name] = normalizeManualSnapshot(body.snapshot, now, actor);
  } else {
    return json({ ok: false, error: 'unsupported_action' }, { status: 400, headers: privateHeaders() });
  }

  control.version = 2;
  const [live, boards, scoutState, factionStrategyMap] = await Promise.all([
    fetchLive(request),
    fetchBoards(request),
    readScoutSnapshots(env),
    readAlertFactionStrategies(env),
  ]);
  const payload = buildPayload(live, boards, control, auth.session, scoutState);
  refreshAlertEpisodes(control, payload.systems, now, scoutState.conflictHistory, factionStrategyMap);
  attachConflictTracking(payload, control, now);
  attachAlertData(payload, control);
  await env.DAILY_ORDERS.put(CONTROL_KV_KEY, JSON.stringify(control));
  return json(payload, { headers: privateHeaders() });
}

async function requireSiteAdmin(request, env) {
  const session = await readSession(request, env);
  if (!session) {
    return { response: json({ ok: false, error: 'authentication_required' }, { status: 401, headers: privateHeaders() }) };
  }
  if (session.access !== 'site_admin') {
    return { response: json({ ok: false, error: 'site_admin_required' }, { status: 403, headers: privateHeaders() }) };
  }
  return { session };
}

function validateSameOrigin(request) {
  const origin = request.headers.get('Origin');
  const expected = new URL(request.url).origin;
  const marker = request.headers.get('X-Mongrels-Request');
  if (origin !== expected || marker !== 'wolf-bgs-control') {
    return json({ ok: false, error: 'request_validation_failed' }, { status: 403, headers: privateHeaders() });
  }
  return null;
}

async function readScoutSnapshots(env, strict = false) {
  const empty = {version:1,systems:{},conflictHistory:{}};
  if (!env?.DAILY_ORDERS || typeof env.DAILY_ORDERS.get !== 'function') return empty;
  try {
    const stored = await env.DAILY_ORDERS.get(SCOUT_SNAPSHOTS_KEY, {type:'json'});
    if (strict && stored !== null && (!stored || typeof stored !== 'object' || Array.isArray(stored))) throw new Error('Invalid saved BGS document');
    if (strict && stored && ['systems','conflictHistory'].some(k=>stored[k]!==undefined && (!stored[k] || typeof stored[k]!=='object' || Array.isArray(stored[k])))) throw new Error('Malformed Scout snapshot map');
    return stored && typeof stored === 'object'
      ? {
          version:1,
          systems:stored.systems && typeof stored.systems === 'object' ? stored.systems : {},
          conflictHistory:stored.conflictHistory && typeof stored.conflictHistory === 'object' ? stored.conflictHistory : {},
        }
      : empty;
  } catch (error) {
    if (strict) throw error;
    console.error('Could not read Mongrel Scout snapshots', error);
    return empty;
  }
}

async function fetchLive(request, strict = false, withSource = false) {
  try {
    const url = new URL('/data/live-bgs.json', request.url);
    const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, cf: { cacheTtl: 0 } });
    if (!response.ok) throw new Error(`live-bgs ${response.status}`);
    const value = await response.json();
    if (strict && (!value || !Array.isArray(value.systems) || value.systems.some(row=>!row || typeof row.name!=='string' || !row.name.trim()))) throw new Error('Malformed BGS source');
    if (strict && new Set(value.systems.map(row=>norm(row.name))).size!==value.systems.length) throw new Error('Duplicate presence rows');
    return withSource?{value,source:response.headers.get('X-BGS-Snapshot-Source')}:value;
  } catch (error) {
    if (strict) throw error;
    console.error('Wolf BGS Control could not read live BGS snapshot', error);
    return { systems: [], errors: ['Live BGS snapshot unavailable'], source: 'EliteHub Vault / EDDN' };
  }
}

async function fetchBoards(request, strict = false, withSource = false) {
  try {
    const url = new URL('/data/live-bgs-boards.json', request.url);
    const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, cf: { cacheTtl: 0 } });
    if (!response.ok) throw new Error(`live-bgs-boards ${response.status}`);
    const value = await response.json();
    if (strict && (!value || !value.systems || typeof value.systems!=='object' || Array.isArray(value.systems))) throw new Error('Malformed BGS source');
    if (strict && Object.entries(value.systems).some(([k,v])=>!v||typeof v!=='object'||Array.isArray(v)||!norm(v.name||k))) throw new Error('Invalid full-board row');
    if (strict && new Set(Object.entries(value.systems).map(([k,v])=>norm(v.name||k))).size!==Object.keys(value.systems).length) throw new Error('Duplicate full-board rows');
    return withSource?{value,source:response.headers.get('X-BGS-Snapshot-Source')}:value;
  } catch (error) {
    if (strict) throw error;
    console.error('Wolf BGS Control could not read full BGS boards', error);
    return { systems: {}, syncOk: false, successfulSystems: 0, requestedSystems: 0, errors: ['Full BGS board snapshot unavailable'] };
  }
}

async function readAlertFactionStrategies(env) {
  if (!env?.DAILY_ORDERS || typeof env.DAILY_ORDERS.get !== 'function') return {};
  try {
    const stored = await env.DAILY_ORDERS.get(RULES_KV_KEY, {type:'json'});
    const source = stored?.systemFactionStrategies;
    if (!source || typeof source !== 'object') return {};
    const out = {};
    for (const [system, rows] of Object.entries(source)) {
      const key=norm(system);
      if(!key || !Array.isArray(rows)) continue;
      out[key]=rows.slice(0,20).map(row=>({
        faction:cleanText(row?.faction,'',120),
        intent:cleanText(row?.intent,'flexible',40),
      })).filter(row=>row.faction);
    }
    return out;
  } catch (error) {
    console.error('Could not read faction strategies for BGS alerts', error);
    return {};
  }
}

function alertStrategiesForSystem(map, system) {
  return map?.[norm(system)] || [];
}

async function readControl(env, strict = false) {
  const empty = {
    version: 2,
    defaults: { ...DEFAULTS },
    globalUpdatedAt: null,
    globalUpdatedBy: null,
    systemDefaults: { ...SYSTEM_DEFAULTS },
    systemDefaultsUpdatedAt: null,
    systemDefaultsUpdatedBy: null,
    systemSettings: {},
    manualSnapshots: {},
    alertEpisodes: {},
    conflictDayOverrides: {},
    conflictPairDayOverrides: {},
  };
  if (!env?.DAILY_ORDERS || typeof env.DAILY_ORDERS.get !== 'function') return empty;
  try {
    const stored = await env.DAILY_ORDERS.get(CONTROL_KV_KEY, { type: 'json' });
    if (strict && stored !== null && (!stored || typeof stored !== 'object' || Array.isArray(stored))) throw new Error('Invalid saved BGS document');
    if (!stored || typeof stored !== 'object') return empty;
    if (strict && ['defaults','systemDefaults','systemSettings','manualSnapshots'].some(k=>stored[k]!==undefined && (!stored[k] || typeof stored[k]!=='object' || Array.isArray(stored[k])))) throw new Error('Malformed BGS control policy');
    const normalizedSystemDefaults = normalizeSystemDefaults(stored.systemDefaults);
    return {
      version: 2,
      defaults: normalizeDefaults(stored.defaults),
      globalUpdatedAt: stored.globalUpdatedAt || null,
      globalUpdatedBy: stored.globalUpdatedBy || null,
      systemDefaults: normalizedSystemDefaults,
      systemDefaultsUpdatedAt: stored.systemDefaultsUpdatedAt || null,
      systemDefaultsUpdatedBy: stored.systemDefaultsUpdatedBy || null,
      systemSettings: normalizeSettingsMap(stored.systemSettings, normalizedSystemDefaults),
      manualSnapshots: normalizeSnapshotMap(stored.manualSnapshots),
      alertEpisodes: normalizeAlertEpisodes(stored.alertEpisodes),
      conflictDayOverrides: normalizeConflictDayOverrides(stored.conflictDayOverrides),
      conflictPairDayOverrides: normalizeConflictPairDayOverrides(stored.conflictPairDayOverrides),
    };
  } catch (error) {
    if (strict) throw error;
    console.error('Could not read Wolf BGS Control state', error);
    return empty;
  }
}

// Read-only sibling for headless evaluation; never call onRequestGet from a planner.
export async function readWolfBgsPlanningBoard(request, env, session, now) {
  if (!env?.DAILY_ORDERS || typeof env.DAILY_ORDERS.get !== 'function') throw new Error('BGS storage unavailable');
  const [presenceResponse, boardResponse, control, scoutState] = await Promise.all([
    fetchLive(request, true, true), fetchBoards(request, true, true), readControl(env, true), readScoutSnapshots(env, true),
  ]);
  const live=presenceResponse.value,boards=boardResponse.value;
  const payload = buildPayload(live, boards, control, session, scoutState, now);
  const presenceByName = boardMap(live.systems);
  const externalByName = boardMap(boards.systems);
  const scoutByName = boardMap(scoutState.systems);
  const compareStates=(f,listKey,textKey)=>[...new Set([
    ...factionStateArray(f,listKey,textKey),...String(f?.[textKey]||'').split(','),
  ].map(norm).filter(x=>x&&x!=='none'))].sort();
  const signature = factions => JSON.stringify(factions.map(f=>({
    name:norm(f.name), influence:f.influence,
    active:compareStates(f,'activeStates','state'),
    pending:compareStates(f,'pendingStates','pending'),
    recovering:compareStates(f,'recoveringStates','recovering'),
  })).sort((a,b)=>a.name.localeCompare(b.name)));
  const pClock=evidenceClock(live.generatedAt), bClock=evidenceClock(boards.generatedAt);
  const boardPairCoherent=!!pClock?.utc&&!!bClock?.utc&&pClock.key===evidenceClock(boards.sourcePresenceGeneratedAt)?.key&&bClock.utc>=pClock.utc;
  let estimatePairUsable=false;
  try{
    validatePair({presence:live,boards});
    estimatePairUsable=boardPairCoherent&&presenceResponse.source==='cloudflare-kv'&&boardResponse.source==='cloudflare-kv'&&
      live.source===EVIDENCE_SOURCE&&boards.source===EVIDENCE_SOURCE&&pClock.ms<=bClock.ms&&bClock.ms<=now.getTime()&&
      now.getTime()-pClock.ms<=ESTIMATE_RULES.maxRetrievalHours*3600000&&
      Object.entries(boards.systems).every(([k,v])=>norm(k)===norm(v?.name));
  }catch{/* Keep strict reference evaluation independent from the fallback. */}
  const counts=new Map();
  for(const row of externalByName.values()){
    const address=vaultBoardIdentity(row);
    for(const identity of [row.systemId&&'id:'+String(row.systemId).toLowerCase(),address&&'address:'+address])
      if(identity)counts.set(identity,(counts.get(identity)||0)+1);
  }
  for (const system of payload.systems) {
    const key=norm(system.name), external=externalByName.get(key), scout=scoutByName.get(key);
    const externalRows=normalizeExternalFactions(external?.factions);
    const proof=vaultBoardObservation(external),address=vaultBoardIdentity(external);
    const uniqueClaim=counts.get('id:'+String(external?.systemId).toLowerCase())===1&&
      (external?.identityEvidence==null||!!address)&&(!address||counts.get('address:'+address)===1);
    const uniqueIdentity=proof.qualified&&uniqueClaim&&counts.get('address:'+proof.systemAddress)===1;
    const externalClock=boardPairCoherent&&uniqueIdentity&&boards.syncOk===true&&proof.clock.utc<=bClock.utc?proof.clock:null;
    const scoutClock=evidenceClock(scout?.updatedAt);
    const scoutTime=scoutClock?.utc||null;
    const scoutRows=normalizeScoutFactions(scout?.factions,scoutTime);
    const directClock=scoutRows.length&&scoutTime?scoutClock:null;
    const sameTimeBoards=Boolean(directClock&&externalClock&&externalClock.key===directClock.key&&externalRows.length);
    const sameTimeDisagreement=sameTimeBoards&&signature(externalRows)!==signature(scoutRows);
    const source=system.activeSnapshotSource;
    // The existing presence producer discovers a generic updated/timestamp/
    // date field as systemReportedAt. Even a zoned value does not establish
    // controller observation time. External controller names remain reported
    // claims; no controller time or same-time comparison is qualified yet.
    const controllerObservedAt=source==='scout'&&scout?.systemFaction?.name?scoutTime:null;
    const rawFactions=source==='scout'?scout?.factions:source==='external'?external?.factions:null;
    const declaredCount=source==='external'?external?.factionCount:null;
    const rowCountConsistent=Array.isArray(rawFactions)&&rawFactions.length===system.factions.length&&
      (source!=='external'||declaredCount===rawFactions.length&&uniqueIdentity);
    const observationAt=source==='external'?externalClock?.utc||null:source==='scout'?directClock?.utc||null:null;
    const newerOtherSource=!!externalClock&&!!directClock&&
      (source==='scout'&&externalClock.utc>directClock.utc||source==='external'&&directClock.utc>externalClock.utc);
    const estimateBoard=source==='external'&&!externalClock?inspectLegacyBoard({
      presence:presenceByName.get(key),board:external,systemName:system.name,
      uniqueProviderId:uniqueClaim,
      pairUsable:estimatePairUsable,retrievedAt:boards.generatedAt,nowMs:now.getTime(),
      independentDisagreement:!!directClock&&now.getTime()-directClock.ms<=ESTIMATE_RULES.maxRevisionSignalHours*3600000&&
        signature(externalRows)!==signature(scoutRows),
    }):null;
    system.planningEvidence={estimateBoard,sameTimeDisagreement:!!sameTimeDisagreement,controllerObservedAt,rowCountConsistent,
      observationAt,clockBasis:source==='external'?(externalClock?'vault-faction-observation':'legacy-materialized-revision'):
        source==='scout'&&directClock?'direct-observation':null,revisionAt:source==='external'?external?.updatedAt||null:null,newerOtherSource};
  }
  return {...payload,planningSource:{presenceSyncOk:live.syncOk===true,boardSyncOk:boards.syncOk===true,boardPairCoherent,
    presenceGeneratedAt:live.generatedAt||null,boardGeneratedAt:boards.generatedAt||null}};
}

function buildPayload(live, boards, control, session, scoutState = {systems:{}}, evaluationTime = null) {
  const sourceRows = Array.isArray(live?.systems) ? live.systems : [];
  const boardsBySystem = boardMap(boards?.systems);
  const scoutsBySystem = boardMap(scoutState?.systems);
  const rowsBySystem = new Map();
  const allExternalRows = new Map();

  for (const row of sourceRows) {
    if (!row?.name) continue;
    const key = norm(row.name);
    allExternalRows.set(key, row);
    if (row.present !== false && row.formerPresence !== true) rowsBySystem.set(key, row);
  }
  for (const scout of scoutsBySystem.values()) {
    if (!scout?.system || !scoutHasMongrels(scout)) continue;
    const key = norm(scout.system);
    if (rowsBySystem.has(key)) continue;
    const external = allExternalRows.get(key);
    const externalSaysGone = external && (external.present === false || external.formerPresence === true);
    const externalPresenceClock = external ? newestTimestamp(external.sourceUpdated, external.lastSeen || external.fetchedAt) : null;
    if (externalSaysGone && compareTime(externalPresenceClock, scout.updatedAt) >= 0) continue;
    rowsBySystem.set(key, scoutPresenceRow(scout));
  }

  const systems = [...rowsBySystem.values()]
    .map(row => buildSystem(row, boardsBySystem.get(norm(row.name)) || null, control, scoutsBySystem.get(norm(row.name)) || null, evaluationTime || new Date()))
    .sort((a, b) => a.name.localeCompare(b.name));

  const sourceAges = systems.map(s => ageHours(s.sourceUpdated)).filter(Number.isFinite);
  const boardSuccessful = Number(boards?.successfulSystems || 0);
  const boardRequested = Number(boards?.requestedSystems || systems.length || 0);
  const fullBoardCount = systems.filter(system => system.externalBoardComplete).length;
  const boardReady = fullBoardCount > 0;
  const boardNote = boardReady
    ? `Full EliteHub faction boards available for ${fullBoardCount}/${systems.length} active Mongrel systems. ${boards?.syncOk ? 'Latest board refresh completed successfully.' : 'Any failed refreshes retain the last good board when available.'}`
    : 'Full faction-board ingestion is configured and awaiting its first successful refresh; the Mongrel presence feed remains available in the meantime.';

  return {
    ok: true,
    viewer: { displayName: session.displayName || session.username || 'CMDR Wolf258', access: session.access },
    meta: {
      source: live?.source || 'EliteHub Vault / EDDN',
      generatedAt: live?.generatedAt || null,
      refreshInterval: live?.refreshInterval || 'Every 2 hours',
      presenceCount: systems.length,
      controlledCount: systems.filter(s => s.controlled).length,
      favoriteCount: systems.filter(s => s.settings?.favorite).length,
      queueSelectorCount: systems.filter(s => s.settings?.queueSelected).length,
      staleCount: systems.filter(s => s.dataCondition === 'stale').length,
      attentionCount: systems.filter(s => s.retreatRisk || s.conflict || s.dataCondition === 'stale').length,
      newestSourceAgeHours: sourceAges.length ? Math.min(...sourceAges) : null,
      sourceBoardCoverage: fullBoardCount === systems.length && systems.length ? 'full-faction-boards' : (boardReady ? 'partial-full-boards' : 'mongrel-presence-only'),
      sourceBoardNote: boardNote,
      boardGeneratedAt: boards?.generatedAt || null,
      boardSyncOk: Boolean(boards?.syncOk),
      boardSuccessfulSystems: boardSuccessful,
      boardRequestedSystems: boardRequested,
      scoutSnapshotCount: systems.filter(system => system.scoutUpdatedAt).length,
      scoutActiveCount: systems.filter(system => system.activeSnapshotSource === 'scout').length,
      newestScoutAt: systems.map(system => system.scoutUpdatedAt).filter(Boolean).reduce((latest,value) => newestTimestamp(latest,value), null),
    },
    defaults: control.defaults,
    globalUpdatedAt: control.globalUpdatedAt,
    globalUpdatedBy: control.globalUpdatedBy,
    systemDefaults: control.systemDefaults,
    systemDefaultsUpdatedAt: control.systemDefaultsUpdatedAt,
    systemDefaultsUpdatedBy: control.systemDefaultsUpdatedBy,
    systems,
  };
}

function normalizeConflictScore(value, stale = false) {
  if (!value || typeof value !== 'object') return null;
  const factionWonDays = finiteOrNull(value.factionWonDays);
  const opponentWonDays = finiteOrNull(value.opponentWonDays);
  if (factionWonDays === null || opponentWonDays === null) return null;
  return {
    factionWonDays: Math.max(0, Math.round(factionWonDays)),
    opponentWonDays: Math.max(0, Math.round(opponentWonDays)),
    faction: cleanText(value.faction, MONGREL, 120),
    opponentFaction: cleanText(value.opponentFaction, '', 120),
    type: prettyStateText(cleanText(value.type, '', 60)),
    status: prettyStateText(cleanText(value.status, '', 60)),
    factionStake: cleanText(value.factionStake, '', 160),
    opponentStake: cleanText(value.opponentStake, '', 160),
    updatedAt: value.updatedAt || null,
    stale: Boolean(stale),
  };
}

function normalizeSystemConflictScores(value, stale=false) {
  if(!Array.isArray(value)) return [];
  return value.map(item=>{
    const score=normalizeConflictScore(item,stale);
    return score && score.faction && score.opponentFaction ? score : null;
  }).filter(Boolean);
}

// System metadata has its own clock. Never give it the timestamp of a
// manual board, a different faction, a KV read or the latest fetch.
function systemObservation(field, row, scout) {
  const local = field+'Localized';
  const direct = scout && (scout[field] || scout[local]);
  const external = row.sourceKind !== 'scout' && (row[field] || row[local]);
  const journalTime = normalizeSourceTime(scout?.updatedAt);
  const providerTime = normalizeSourceTime('systemReportedAt' in row ? row.systemReportedAt : row.sourceUpdated);
  const journal = direct && (!external || compareTime(journalTime,providerTime)>=0);
  const report = journal ? scout : external ? row : {};
  return {
    raw:cleanText(report[field],'',80),
    localized:cleanText(report[local],'',120),
    source:journal ? directSnapshotSourceLabel(scout) : external ? cleanText(row.source,'Community report',80) : '',
    updatedAt:journal ? journalTime : external ? providerTime : null,
    population:report.population,
  };
}

function buildSystem(row, externalBoard, control, scout = null, now = new Date()) {
  const name = String(row.name);
  const storedSettings = control.systemSettings[name] || null;
  const settings = resolveSystemSettings(control.systemDefaults, storedSettings);
  const manual = control.manualSnapshots[name] || null;
  const rowExternalUpdated = row.sourceKind === 'scout' ? null : normalizeSourceTime(row.sourceUpdated);
  const externalBoardUpdated = normalizeSourceTime(externalBoard?.updatedAt);
  const scoutUpdated = normalizeSourceTime(scout?.updatedAt);
  const manualUpdated = normalizeSourceTime(manual?.updatedAt);
  const sourceFallbackFaction = {
    name: MONGREL,
    influence: observedInfluence(row.influence),
    state: prettyStateText(cleanText(row.state, 'None', 120)),
    pending: prettyStateList(row.pendingStates).join(', '),
    recovering: prettyStateList(row.recoveringStates).join(', '),
    activeStates: prettyStateList(row.activeStates),
    pendingStates: prettyStateList(row.pendingStates),
    recoveringStates: prettyStateList(row.recoveringStates),
    updatedAt: rowExternalUpdated,
    source: 'External source',
  };
  const externalFactions = normalizeExternalFactions(externalBoard?.factions);
  const scoutFactions = normalizeScoutFactions(scout?.factions, scoutUpdated, directSnapshotSourceLabel(scout));
  const externalUpdated = newestTimestamp(rowExternalUpdated, externalBoardUpdated);
  const externalFactionTimes=externalFactions.map(faction=>normalizeSourceTime(faction?.updatedAt)).filter(Boolean);
  const externalBoardFullyTimed=Boolean(externalFactions.length) && externalFactionTimes.length===externalFactions.length;
  const externalBoardCompleteThrough=externalBoardFullyTimed ? oldestTimestamp(externalFactionTimes) : null;
  const externalBoardNewest=externalFactionTimes.reduce((latest,value)=>newestTimestamp(latest,value), null) || externalUpdated;
  const scoutPreferred=Boolean(scoutUpdated&&scoutFactions.length)
    && (!externalBoardCompleteThrough || compareTime(scoutUpdated,externalBoardCompleteThrough)>=0);
  const baseSourceUpdated=scoutPreferred
    ? scoutUpdated
    : (externalBoardCompleteThrough || externalUpdated || scoutUpdated);
  const manualIsNewer=Boolean(manualUpdated&&manual?.factions?.length)
    && compareTime(manualUpdated,baseSourceUpdated)>0;
  const activeSource=manualIsNewer
    ? 'manual'
    : (scoutPreferred ? 'scout' : (externalFactions.length ? 'external' : (scoutFactions.length ? 'scout' : 'fallback')));

  let factions;
  if(activeSource==='manual'){
    factions = manual.factions.map(faction => ({ ...faction, source: 'Manual', updatedAt:manualUpdated }));
  }else if(activeSource==='scout'){
    factions = scoutFactions;
  }else if(activeSource==='external'){
    factions = externalFactions;
  }else{
    factions = mergeFactionBoard(sourceFallbackFaction, manual?.factions || [], row.sourceUpdated, manual?.updatedAt);
  }

  factions = sortFactions(factions);
  // Do not fill a selected board with older faction evidence from another source.
  const mongrel = factions.find(faction => norm(faction.name) === norm(MONGREL)) || {};
  const influence = observedInfluence(mongrel.influence);
  const state = prettyStateText(mongrel.state || '');
  const activeStates = factionStateArray(mongrel, 'activeStates', 'state');
  const pendingStates = factionStateArray(mongrel, 'pendingStates', 'pending');
  const recoveringStates = factionStateArray(mongrel, 'recoveringStates', 'recovering');
  const scoutController = cleanText(scout?.systemFaction?.name, '', 120);
  const activeController = activeSource==='manual' && manual?.controller
    ? manual.controller
    : (activeSource==='scout' && scoutController ? scoutController : (row.control || scoutController || ''));
  const newest = activeSource==='manual'
    ? manualUpdated
    : (activeSource==='scout' ? scoutUpdated : (externalBoardCompleteThrough || externalUpdated || scoutUpdated));
  const factionTimes=factions.map(faction=>normalizeSourceTime(faction?.updatedAt)).filter(Boolean);
  const boardOldestUpdatedAt=oldestTimestamp(factionTimes) || newest;
  const boardNewestUpdatedAt=factionTimes.reduce((latest,value)=>newestTimestamp(latest,value), null) || newest;
  const boardAgeSpreadHours=timestampSpreadHours(boardOldestUpdatedAt,boardNewestUpdatedAt);
  const boardMixedAge=boardAgeSpreadHours !== null && boardAgeSpreadHours >= 1;
  const freshnessCycle = resolveSystemWorkCycle(name, {
    defaults:{
      defaultTick:control.defaults?.defaultTick || DEFAULTS.defaultTick,
      transitionMinutes:control.defaults?.transitionMinutes ?? DEFAULTS.transitionMinutes,
      lateGraceHours:control.defaults?.lateGraceHours ?? DEFAULTS.lateGraceHours,
      rolloverPolicy:control.defaults?.rolloverPolicy || DEFAULTS.rolloverPolicy,
    },
    systemSettings:control.systemSettings || {},
  }, { now });
  const boardComplete = activeSource!=='fallback' && factions.length>0
    && new Set(factions.map(faction=>norm(faction.name))).size===factions.length
    && factions.every(faction=>observedInfluence(faction.influence)!==null);
  const externalConflictScore = normalizeConflictScore(externalBoard?.conflict, externalBoard?.conflictStale);
  const externalSystemConflictScores = normalizeSystemConflictScores(externalBoard?.systemConflicts, externalBoard?.systemConflictsStale);
  const scoutConflictScoreList = scoutConflictScores(scout);
  const conflictScores = mergeConflictScores(externalSystemConflictScores, scoutConflictScoreList);
  const sourceConflictScores = activeSource==='scout'
    ? scoutConflictScoreList
    : (activeSource==='external' ? externalSystemConflictScores : []);
  const activeConflictRows = validatedConflictRows({factions,conflicts:sourceConflictScores,phase:'active'});
  const pendingConflictRows = validatedConflictRows({factions,conflicts:sourceConflictScores,phase:'pending'});
  const activeConflict = activeConflictRows.length >= 2;
  const pendingConflict = pendingConflictRows.length >= 2;
  const mongrelConflict = activeConflictRows.some(item => norm(item?.name) === norm(MONGREL));
  const pairScore = selectPrimaryConflictScore(conflictScores,factions,activeConflictRows);
  const conflictScore = activeConflict
    ? (pairScore || (mongrelConflict ? newestConflictScore(externalConflictScore, scoutConflictScore(scout,factions,activeConflictRows)) : null))
    : null;

  const security = systemObservation('security', row, scout);
  const government = systemObservation('government', row, scout);
  return {
    name,
    controlled: norm(activeController) === norm(MONGREL),
    control: activeController,
    influence,
    state,
    activeStates,
    pendingStates,
    recoveringStates,
    security:security.raw,
    securityLocalized:security.localized,
    securityDisplay:systemSecurityDisplay(security.raw || security.localized,security.population),
    securitySource:security.source,
    securitySourceUpdated:security.updatedAt,
    government:government.raw,
    governmentLocalized:government.localized,
    governmentSource:government.source,
    governmentSourceUpdated:government.updatedAt,
    population:activeSource==='scout' ? (scout?.population ?? row.population ?? null) : (row.population ?? null),
    sourceUpdated: activeSource==='manual' ? manualUpdated : (activeSource==='scout' ? scoutUpdated : (externalBoardCompleteThrough || boardOldestUpdatedAt || externalUpdated || null)),
    externalSourceUpdated:externalUpdated || null,
    sourceFetchedAt: activeSource==='scout'
      ? (normalizeSourceTime(scout?.receivedAt) || scoutUpdated)
      : (normalizeSourceTime(externalBoard?.fetchedAt) || normalizeSourceTime(row.fetchedAt) || liveFallbackTimestamp(row)),
    externalBoardUpdatedAt: externalBoardUpdated,
    externalBoardOldestAt: externalBoardCompleteThrough || (externalFactions.length ? oldestTimestamp(externalFactionTimes) : rowExternalUpdated),
    externalBoardNewestAt: externalBoardNewest,
    externalBoardComplete: Boolean(externalFactions.length),
    scoutBoardComplete: Boolean(scoutFactions.length),
    scoutUpdatedAt:scoutUpdated,
    scoutReceivedAt:scout?.receivedAt || null,
    scoutLabel:cleanText(scout?.scoutLabel, '', 80),
    scoutSource:cleanText(scout?.source, '', 80),
    scoutSourceKind:cleanText(scout?.sourceKind, '', 40),
    externalBoardOk: externalBoard ? externalBoard.ok !== false : false,
    factionCount: factions.length,
    manualUpdatedAt: manualUpdated,
    manualUpdatedBy: manual?.updatedBy || null,
    activeSnapshotTime: activeSource==='manual'
      ? manualUpdated
      : (activeSource==='scout' ? scoutUpdated : (externalBoardCompleteThrough || boardOldestUpdatedAt || externalUpdated)),
    activeSnapshotNewestTime: activeSource==='manual'
      ? manualUpdated
      : (activeSource==='scout' ? scoutUpdated : (externalBoardNewest || boardNewestUpdatedAt)),
    activeSnapshotSource: activeSource,
    boardAgeSpreadHours,
    boardMixedAge,
    boardComplete,
    factions,
    manualController: manual?.controller || '',
    manualNotes: manual?.notes || '',
    settings,
    hasCustomSettings: Boolean(storedSettings?.updatedAt),
    conflict: activeConflict || pendingConflict,
    activeConflict,
    pendingConflict,
    mongrelConflict,
    activeConflictRows,
    pendingConflictRows,
    conflictScores,
    conflictScore,
    retreatPending: pendingStates.some(item => norm(item) === 'retreat'),
    retreatRisk: influence !== null && Number(influence) < 5,
    freshnessCycle,
    dataCondition: influence===null ? 'stale' : dataCondition({
      sourceUpdated: activeSource==='manual'
        ? manualUpdated
        : (activeSource==='scout' ? scoutUpdated : (externalBoardCompleteThrough || boardOldestUpdatedAt || externalUpdated)),
      manualUpdatedAt:null,
    }, freshnessCycle),
  };
}

function resolveSystemSettings(systemDefaults, stored) {
  const base = normalizeSystemDefaults(systemDefaults);
  if (!stored) {
    return {
      ...base,
      favorite: false,
      queueSelected: false,
      customTick: '',
      rolloverPolicy: '',
      notes: '',
      updatedAt: null,
      updatedBy: null,
    };
  }
  return {
    ...base,
    ...normalizeSystemSettings(stored, base),
    favorite: Boolean(stored.favorite),
    queueSelected: Boolean(stored.queueSelected),
    updatedAt: stored.updatedAt || null,
    updatedBy: stored.updatedBy || null,
  };
}


function normalizeAlertEpisodes(value) {
  if (!value || typeof value !== 'object') return {};
  const out = {};
  for (const [key, episode] of Object.entries(value)) {
    if (!episode || typeof episode !== 'object') continue;
    const system = cleanText(episode.system, '', 140);
    const family = cleanText(episode.family, '', 40);
    if (!system || !ALERT_FAMILIES.includes(family)) continue;
    out[key] = {
      system,
      family,
      detail: cleanText(episode.detail, '', 80),
      phase: ['pending','active'].includes(episode.phase) ? episode.phase : 'active',
      firstSeenAt: episode.firstSeenAt || null,
      lastSeenAt: episode.lastSeenAt || null,
      firstPhase: ['pending','active'].includes(episode.firstPhase) ? episode.firstPhase : (['pending','active'].includes(episode.phase) ? episode.phase : 'active'),
      pendingSeenAt: episode.pendingSeenAt || null,
      expectedActiveAt: episode.expectedActiveAt || null,
      activeSeenAt: episode.activeSeenAt || null,
      reviewedAt: episode.reviewedAt || null,
      removedAt: episode.removedAt || null,
    };
  }
  return out;
}

function alertKey(system, family) {
  return `${system}::${family}`;
}

function conflictRows(system, phase) {
  const stored=phase==='pending'?system?.pendingConflictRows:system?.activeConflictRows;
  if(Array.isArray(stored))return stored.filter(row=>row?.name&&row?.detail);
  return validatedConflictRows({factions:system?.factions || [],phase});
}

function relevantConflictAlert(rows, strategyRows, phase) {
  if(!rows.length) return null;
  const support=new Set(
    (strategyRows || [])
      .filter(row=>norm(row?.intent)==='support')
      .map(row=>norm(row?.faction))
      .filter(Boolean)
  );
  const mongrel=rows.find(row=>norm(row.name)===norm(MONGREL));
  const supported=rows.find(row=>support.has(norm(row.name)));
  const selected=mongrel || supported;
  return selected ? {detail:selected.detail,phase} : null;
}

function systemHasTrackedConflict(system) {
  return conflictRows(system,'pending').length>0 || conflictRows(system,'active').length>0;
}

function alertCondition(system, family, strategyRows=[]) {
  const active = Array.isArray(system?.activeStates) ? system.activeStates : [];
  const pending = Array.isArray(system?.pendingStates) ? system.pendingStates : [];
  const find = (items, predicate) => items.find(item => predicate(norm(item))) || '';
  if (family === 'retreat') {
    const pendingDetail = find(pending, value => value === 'retreat');
    if (pendingDetail) return { detail:pendingDetail, phase:'pending' };
    const activeDetail = find(active, value => value === 'retreat');
    return activeDetail ? { detail:activeDetail, phase:'active' } : null;
  }
  if (family === 'conflict') {
    return relevantConflictAlert(conflictRows(system,'pending'),strategyRows,'pending')
      || relevantConflictAlert(conflictRows(system,'active'),strategyRows,'active');
  }
  if (family === 'bust') {
    const pendingDetail = find(pending, value => value === 'bust');
    if (pendingDetail) return { detail:pendingDetail, phase:'pending' };
    const activeDetail = find(active, value => value === 'bust');
    return activeDetail ? { detail:activeDetail, phase:'active' } : null;
  }
  if (family === 'civil-unrest') {
    const pendingDetail = find(pending, value => value === 'civil unrest');
    if (pendingDetail) return { detail:pendingDetail, phase:'pending' };
    const activeDetail = find(active, value => value === 'civil unrest');
    return activeDetail ? { detail:activeDetail, phase:'active' } : null;
  }
  return null;
}

function refreshAlertEpisodes(control, systems, timestamp = new Date().toISOString(), scoutConflictHistory = {}, factionStrategyMap = {}) {
  if (!control.alertEpisodes || typeof control.alertEpisodes !== 'object') control.alertEpisodes = {};
  const current = new Map();
  const systemsByName=new Map((systems || []).map(system=>[norm(system?.name),system]));
  for (const system of systems || []) {
    const strategyRows=alertStrategiesForSystem(factionStrategyMap,system.name);
    for (const family of ALERT_FAMILIES) {
      const condition = alertCondition(system, family, strategyRows);
      if (condition) current.set(alertKey(system.name, family), {
        system:system.name,
        family,
        tick:system.settings?.customTick || control.defaults?.defaultTick || DEFAULTS.defaultTick,
        ...condition,
      });
    }
  }

  let changed = false;
  for (const key of Object.keys(control.alertEpisodes)) {
    if (!current.has(key)) {
      const episode = control.alertEpisodes[key];
      if (
        episode?.family === 'conflict'
        && !systemHasTrackedConflict(systemsByName.get(norm(episode.system)))
      ) {
        if (control.conflictDayOverrides) delete control.conflictDayOverrides[episode.system];
        if (control.conflictPairDayOverrides) delete control.conflictPairDayOverrides[episode.system];
      }
      delete control.alertEpisodes[key];
      changed = true;
    }
  }

  for (const [key, condition] of current) {
    const existing = control.alertEpisodes[key];
    const sameEvent = existing && norm(existing.detail) === norm(condition.detail);
    if (!sameEvent) {
      if (condition.family === 'conflict' && control.conflictDayOverrides?.[condition.system]) {
        delete control.conflictDayOverrides[condition.system];
      }
      if (condition.family === 'conflict' && control.conflictPairDayOverrides?.[condition.system]) {
        delete control.conflictPairDayOverrides[condition.system];
      }
      const scoutHistory = condition.family === 'conflict' ? scoutConflictHistory?.[condition.system] : null;
      const matchingScoutHistory = scoutHistory && norm(scoutHistory.detail) === norm(condition.detail) ? scoutHistory : null;
      const pendingSeenAt = condition.family === 'conflict'
        ? (condition.phase === 'pending' ? (matchingScoutHistory?.pendingSeenAt || timestamp) : (matchingScoutHistory?.pendingSeenAt || null))
        : null;
      control.alertEpisodes[key] = {
        system:condition.system,
        family:condition.family,
        detail:condition.detail,
        phase:condition.phase,
        firstPhase:pendingSeenAt ? 'pending' : condition.phase,
        firstSeenAt:timestamp,
        lastSeenAt:timestamp,
        pendingSeenAt,
        expectedActiveAt:pendingSeenAt ? nextConfiguredTickAfter(pendingSeenAt, condition.tick) : null,
        activeSeenAt:condition.family === 'conflict' && condition.phase === 'active' ? (matchingScoutHistory?.activeSeenAt || timestamp) : null,
        reviewedAt:null,
        removedAt:null,
      };
      changed = true;
      continue;
    }

    if (condition.family === 'conflict') {
      const scoutHistory = scoutConflictHistory?.[condition.system];
      const matchingScoutHistory = scoutHistory && norm(scoutHistory.detail) === norm(condition.detail) ? scoutHistory : null;
      if (!existing.pendingSeenAt && matchingScoutHistory?.pendingSeenAt) {
        existing.pendingSeenAt = matchingScoutHistory.pendingSeenAt;
        existing.expectedActiveAt = existing.expectedActiveAt || nextConfiguredTickAfter(existing.pendingSeenAt, condition.tick);
        existing.firstPhase = 'pending';
        changed = true;
      } else if (condition.phase === 'pending' && !existing.pendingSeenAt) {
        existing.pendingSeenAt = existing.firstPhase === 'pending' ? (existing.firstSeenAt || timestamp) : timestamp;
        existing.expectedActiveAt = existing.expectedActiveAt || nextConfiguredTickAfter(existing.pendingSeenAt, condition.tick);
        changed = true;
      }

      if (condition.phase === 'active' && !existing.activeSeenAt) {
        existing.activeSeenAt = matchingScoutHistory?.activeSeenAt || timestamp;
        changed = true;
      }
    }
    if (existing.phase !== condition.phase || existing.detail !== condition.detail || existing.lastSeenAt !== timestamp) {
      existing.phase = condition.phase;
      existing.detail = condition.detail;
      existing.lastSeenAt = timestamp;
      changed = true;
    }
  }
  return changed;
}

function attachAlertData(payload, control) {
  const priority = { retreat:0, conflict:1, 'civil-unrest':2, bust:3 };
  const visible = Object.values(control.alertEpisodes || {})
    .filter(episode => !episode.removedAt)
    .sort((a,b) => Number(Boolean(a.reviewedAt)) - Number(Boolean(b.reviewedAt)) || (priority[a.family] ?? 9) - (priority[b.family] ?? 9) || String(a.system).localeCompare(String(b.system)));
  payload.alertMeta = {
    listedCount: visible.length,
    unreviewedCount: visible.filter(episode => !episode.reviewedAt).length,
  };
  payload.alerts = visible.map(episode => ({
    system:episode.system,
    family:episode.family,
    detail:episode.detail,
    phase:episode.phase,
    firstSeenAt:episode.firstSeenAt,
    reviewedAt:episode.reviewedAt || null,
  }));
}

function normalizeConflictDayOverrides(value) {
  if (!value || typeof value !== 'object') return {};
  const out = {};
  for (const [system, item] of Object.entries(value)) {
    const name = cleanText(system, '', 140);
    const day = Math.round(Number(item?.day));
    if (!name || !Number.isFinite(day) || day < 1 || day > 7) continue;
    out[name] = {
      day,
      setAt:item?.setAt || null,
      setBy:cleanText(item?.setBy, '', 120),
    };
  }
  return out;
}

function conflictPairNamesKey(a,b) {
  return [norm(a), norm(b)].sort().join('::');
}

function normalizeConflictPairDayOverrides(value) {
  if (!value || typeof value !== 'object') return {};
  const out = {};
  for (const [system, pairs] of Object.entries(value)) {
    const name = cleanText(system, '', 140);
    if (!name || !pairs || typeof pairs !== 'object') continue;
    const normalized = {};
    for (const item of Object.values(pairs)) {
      const factionA = cleanText(item?.factionA, '', 120);
      const factionB = cleanText(item?.factionB, '', 120);
      const day = Math.round(Number(item?.day));
      if (!factionA || !factionB || norm(factionA) === norm(factionB) || !Number.isFinite(day) || day < 1 || day > 7) continue;
      normalized[conflictPairNamesKey(factionA,factionB)] = {
        factionA,
        factionB,
        day,
        setAt:item?.setAt || null,
        setBy:cleanText(item?.setBy, '', 120),
      };
    }
    if (Object.keys(normalized).length) out[name] = normalized;
  }
  return out;
}

function conflictTimelineFor(system, control, nowIso) {
  const episode = control.alertEpisodes?.[alertKey(system.name, 'conflict')] || null;
  const override = control.conflictDayOverrides?.[system.name] || null;
  const tick = system.settings?.customTick || control.defaults?.defaultTick || DEFAULTS.defaultTick;
  const active = Boolean(system.activeConflict ?? system.mongrelConflict);
  const pending = Boolean(system.pendingConflict) || (system.pendingStates || []).some(state => CONFLICT_STATES.has(norm(state)));
  // A manual day override anchors the day of a real conflict; it must never
  // resurrect a conflict after the live faction board says it has ended.
  const phase = active ? 'active' : pending ? 'pending' : 'none';

  let day = null;
  let rawDay = null;
  let source = 'unknown';
  let anchoredAt = null;

  if (override && phase !== 'none') {
    rawDay = override.day + configuredTicksElapsed(override.setAt, nowIso, tick);
    day = Math.min(7, rawDay);
    source = 'manual';
    anchoredAt = override.setAt;
  } else if (phase === 'active' && episode?.pendingSeenAt && episode?.expectedActiveAt) {
    const start = new Date(episode.expectedActiveAt).getTime();
    const now = new Date(nowIso).getTime();
    rawDay = Math.max(1, Math.floor((now - start) / 86400000) + 1);
    day = Math.min(7, rawDay);
    source = 'inferred';
    anchoredAt = episode.expectedActiveAt;
  }

  return {
    phase,
    day,
    rawDay,
    source,
    tick,
    pendingSeenAt:episode?.pendingSeenAt || null,
    expectedActiveAt:episode?.expectedActiveAt || null,
    activeSeenAt:episode?.activeSeenAt || null,
    anchoredAt,
    manualDay:override?.day || null,
    manualSetAt:override?.setAt || null,
    manualSetBy:override?.setBy || null,
    minimumDays:4,
    maximumDays:7,
    minimumReached:day !== null ? day >= 4 : false,
    overdue:rawDay !== null ? rawDay > 7 : false,
  };
}


function conflictPairTimelinesFor(system, control, nowIso) {
  const tick = system.settings?.customTick || control.defaults?.defaultTick || DEFAULTS.defaultTick;
  const overrides = control.conflictPairDayOverrides?.[system.name] || {};
  const out = {};
  if(!system?.activeConflict)return out;
  const activeNames=new Set((system?.activeConflictRows||[]).map(row=>norm(row?.name)).filter(Boolean));
  for (const [key, override] of Object.entries(overrides)) {
    if(!activeNames.has(norm(override?.factionA))||!activeNames.has(norm(override?.factionB)))continue;
    const rawDay = override.day + configuredTicksElapsed(override.setAt, nowIso, tick);
    out[key] = {
      pairKey:key,
      factionA:override.factionA,
      factionB:override.factionB,
      phase:'active',
      day:Math.min(7, rawDay),
      rawDay,
      source:'manual',
      tick,
      anchoredAt:override.setAt || null,
      manualDay:override.day,
      manualSetAt:override.setAt || null,
      manualSetBy:override.setBy || '',
      minimumDays:4,
      maximumDays:7,
      minimumReached:rawDay >= 4,
      overdue:rawDay > 7,
    };
  }
  return out;
}

function attachConflictTracking(payload, control, nowIso = new Date().toISOString()) {
  for (const system of payload.systems || []) {
    system.conflictTimeline = conflictTimelineFor(system, control, nowIso);
    system.conflictPairTimelines = conflictPairTimelinesFor(system, control, nowIso);
  }
}

function boardMap(value) {
  const map = new Map();
  if (Array.isArray(value)) {
    for (const board of value) if (board?.name) map.set(norm(board.name), board);
    return map;
  }
  if (!value || typeof value !== 'object') return map;
  for (const [name, board] of Object.entries(value)) {
    if (board && typeof board === 'object') map.set(norm(board.name || name), board);
  }
  return map;
}

function normalizeScoutFactions(value, updatedAt = null, sourceLabel = 'Mongrel Scout') {
  if (!Array.isArray(value)) return [];
  const snapshotUpdatedAt=normalizeSourceTime(updatedAt);
  return value.slice(0,20).map(row => {
    const activeStates = prettyStateList(row?.activeStates);
    const pendingStates = prettyStateList(row?.pendingStates);
    const recoveringStates = prettyStateList(row?.recoveringStates);
    return {
      name:cleanText(row?.name, '', 120),
      government:cleanText(row?.government, '', 80),
      influence: observedInfluence(row?.influence),
      state:activeStates.length ? activeStates.join(', ') : prettyStateText(cleanText(row?.state, 'None', 120)),
      pending:pendingStates.join(', '),
      recovering:recoveringStates.join(', '),
      activeStates,
      pendingStates,
      recoveringStates,
      updatedAt:snapshotUpdatedAt,
      source:sourceLabel,
    };
  }).filter(row => row.name);
}

function scoutHasMongrels(snapshot) {
  return Array.isArray(snapshot?.factions) && snapshot.factions.some(row => norm(row?.name) === norm(MONGREL));
}

function directSnapshotSourceLabel(snapshot) {
  const source=cleanText(snapshot?.source,'',80);
  if(norm(source).includes('frontier'))return 'Frontier CAPI';
  return source || 'Mongrel Scout';
}

function scoutPresenceRow(snapshot) {
  const mongrel = (snapshot.factions || []).find(row => norm(row?.name) === norm(MONGREL)) || {};
  const activeStates = prettyStateList(mongrel.activeStates);
  const controller = cleanText(snapshot?.systemFaction?.name, '', 120);
  return {
    name:snapshot.system,
    influence: observedInfluence(mongrel.influence),
    controlled:norm(controller) === norm(MONGREL),
    control:controller,
    state:activeStates.length ? activeStates.join(', ') : prettyStateText(cleanText(mongrel.state, 'None', 120)),
    activeStates,
    pendingStates:prettyStateList(mongrel.pendingStates),
    recoveringStates:prettyStateList(mongrel.recoveringStates),
    security:cleanText(snapshot.security, '', 80),
    population:snapshot.population ?? null,
    sourceUpdated:snapshot.updatedAt || null,
    source:directSnapshotSourceLabel(snapshot),
    sourceKind:'scout',
    fetchedAt:snapshot.receivedAt || snapshot.updatedAt || null,
    present:true,
    formerPresence:false,
    stale:false,
    ok:true,
  };
}

function scoutConflictScores(snapshot) {
  if (!Array.isArray(snapshot?.conflicts)) return [];
  return snapshot.conflicts.map(conflict => {
    const rawOne = conflict?.faction1, rawTwo = conflict?.faction2;
    if (!rawOne?.name || !rawTwo?.name) return null;
    const oneIsMongrel=norm(rawOne.name)===norm(MONGREL);
    const twoIsMongrel=norm(rawTwo.name)===norm(MONGREL);
    const one=twoIsMongrel&&!oneIsMongrel ? rawTwo : rawOne;
    const two=twoIsMongrel&&!oneIsMongrel ? rawOne : rawTwo;
    return {
      faction:cleanText(one.name, '', 120),
      factionWonDays:Math.max(0,Math.round(Number(one?.wonDays) || 0)),
      opponentWonDays:Math.max(0,Math.round(Number(two?.wonDays) || 0)),
      opponentFaction:cleanText(two.name, '', 120),
      type:prettyStateText(cleanText(conflict?.type, '', 60)),
      status:prettyStateText(cleanText(conflict?.status, '', 60)),
      factionStake:cleanText(one?.stake, '', 160),
      opponentStake:cleanText(two?.stake, '', 160),
      updatedAt:snapshot.updatedAt || null,
      stale:false,
      source:'Mongrel Scout',
    };
  }).filter(Boolean);
}
function conflictPairKey(score) {
  if (!score?.faction || !score?.opponentFaction) return '';
  return [norm(score.faction),norm(score.opponentFaction)].sort().join('::');
}
function mergeConflictScores(...groups) {
  const map=new Map();
  for(const group of groups) for(const score of group || []){
    const key=conflictPairKey(score); if(!key)continue;
    const current=map.get(key);
    if(!current || compareTime(score.updatedAt,current.updatedAt)>=0) map.set(key,score);
  }
  return [...map.values()];
}
function activeConflictFactionNames(factions) {
  const names=new Set();
  for(const faction of factions || []){
    const active=factionStateArray(faction,'activeStates','state');
    if(active.some(state=>CONFLICT_STATES.has(norm(state)))) names.add(norm(faction.name));
  }
  return names;
}
function selectPrimaryConflictScore(scores,factions,validatedRows=null) {
  const active=Array.isArray(validatedRows)&&validatedRows.length
    ? new Set(validatedRows.map(row=>norm(row?.name)).filter(Boolean))
    : activeConflictFactionNames(factions);
  const matches=(scores || []).filter(score=>active.has(norm(score.faction)) && active.has(norm(score.opponentFaction)));
  if(matches.length===1) return matches[0];
  return matches.find(score=>norm(score.faction)===norm(MONGREL) || norm(score.opponentFaction)===norm(MONGREL)) || null;
}
function scoutConflictScore(snapshot,factions=[],validatedRows=null) {
  return selectPrimaryConflictScore(scoutConflictScores(snapshot),factions,validatedRows);
}

function newestConflictScore(a,b) {
  if (!a) return b || null;
  if (!b) return a;
  return compareTime(b.updatedAt, a.updatedAt) >= 0 ? b : a;
}

function normalizeExternalFactions(value) {
  if (!Array.isArray(value)) return [];
  return value.slice(0, 12).map(row => {
    const activeStates = prettyStateList(row?.activeStates);
    const pendingStates = prettyStateList(row?.pendingStates);
    const recoveringStates = prettyStateList(row?.recoveringStates);
    return {
      name: cleanText(row?.name, '', 120),
      government:cleanText(row?.government, '', 80),
      influence: observedInfluence(row?.influence),
      state: activeStates.length ? activeStates.join(', ') : prettyStateText(cleanText(row?.state, 'None', 120)),
      pending: pendingStates.join(', '),
      recovering: recoveringStates.join(', '),
      activeStates,
      pendingStates,
      recoveringStates,
      updatedAt: normalizeSourceTime(row?.updatedAt),
      source: 'External source',
    };
  }).filter(row => row.name);
}

function mergeFactionBoard(sourceFaction, manualFactions, sourceUpdated, manualUpdated) {
  const map = new Map();
  for (const faction of manualFactions) map.set(norm(faction.name), { ...faction, source: 'Manual' });
  const sourceIsNewer = compareTime(sourceUpdated, manualUpdated) >= 0;
  const key = norm(sourceFaction.name);
  if (!map.has(key) || sourceIsNewer) map.set(key, sourceFaction);
  return sortFactions([...map.values()].filter(f => f.name));
}

function sortFactions(factions) {
  return [...factions].filter(faction => faction?.name).sort((a, b) => {
    if (norm(a.name) === norm(MONGREL)) return -1;
    if (norm(b.name) === norm(MONGREL)) return 1;
    return String(a.name).localeCompare(String(b.name));
  });
}

function factionStateArray(faction, arrayKey, textKey) {
  if (Array.isArray(faction?.[arrayKey])) return prettyStateList(faction[arrayKey]);
  const value = cleanText(faction?.[textKey], '', 240);
  if (!value || norm(value) === 'none') return [];
  return value.split(',').map(part => prettyStateText(part.trim())).filter(Boolean).filter(state => norm(state) !== 'none');
}

function prettyStateList(value) {
  if (!Array.isArray(value)) return [];
  return value.map(item => prettyStateText(String(item || '').trim())).filter(Boolean).filter(state => norm(state) !== 'none');
}

function prettyStateText(value) {
  const text = String(value || '').trim();
  if (!text) return '';
  if (text.startsWith('[') && text.endsWith(']')) {
    try {
      const parsed = JSON.parse(text.replaceAll("'", '"'));
      if (Array.isArray(parsed)) return parsed.map(prettyStateText).filter(Boolean).join(', ') || 'None';
    } catch {}
  }
  return text.replace(/([a-z])([A-Z])/g, '$1 $2');
}

function normalizeDefaults(value = {}) {
  return {
    defaultTick: validTime(value.defaultTick) ? value.defaultTick : DEFAULTS.defaultTick,
    freshnessMode: 'tick-cycle',
    transitionMinutes: clampNumber(value.transitionMinutes, 0, 360, DEFAULTS.transitionMinutes),
    lateGraceHours: clampNumber(value.lateGraceHours, 0, 24, DEFAULTS.lateGraceHours),
    maxDailySystems: Math.round(clampNumber(value.maxDailySystems, 1, 12, DEFAULTS.maxDailySystems)),
    rolloverPolicy: ['strict', 'safety', 'carry'].includes(value.rolloverPolicy) ? value.rolloverPolicy : DEFAULTS.rolloverPolicy,
    requirePostTickForNormalOrders: value.requirePostTickForNormalOrders !== false,
    allowEmergencyWithStaleData: Boolean(value.allowEmergencyWithStaleData),
  };
}

function normalizeSystemDefaults(value = {}) {
  const legacyControl = value.desiredControl === 'maintain' ? 'maintain-existing' : value.desiredControl;
  return {
    priority: normalizePriority(value.priority || value.strategicPriority),
    controlPolicy: normalizeControlPolicy(value.controlPolicy || legacyControl),
    targetMin: percentOrNull(value.targetMin),
    targetMax: percentOrNull(value.targetMax),
    desiredStates: stringList(value.desiredStates, 8, 60),
    avoidStates: stringList(value.avoidStates, 8, 60),
    protectRetreat: value.protectRetreat !== false,
    avoidExpansion: Boolean(value.avoidExpansion),
    allowDailyOrders: value.allowDailyOrders !== false,
    autoGenerateOrders: value.autoGenerateOrders !== false,
    emergencyOverride: value.emergencyOverride !== false,
    reactRetreat: value.reactRetreat !== false,
    reactConflict: value.reactConflict !== false,
    reactExpansion: value.reactExpansion !== false,
    reactInfluence: value.reactInfluence !== false,
    reactStates: value.reactStates !== false,
  };
}

function normalizeSystemSettings(value = {}, baseDefaults = SYSTEM_DEFAULTS) {
  const base = normalizeSystemDefaults(baseDefaults);
  const legacyControl = value.desiredControl === 'maintain' ? 'maintain-existing' : value.desiredControl;
  return {
    priority: normalizePriority(value.priority || value.strategicPriority || base.priority),
    controlPolicy: normalizeControlPolicy(value.controlPolicy || legacyControl || base.controlPolicy),
    targetMin: value.targetMin === '' || value.targetMin === undefined ? base.targetMin : percentOrNull(value.targetMin),
    targetMax: value.targetMax === '' || value.targetMax === undefined ? base.targetMax : percentOrNull(value.targetMax),
    desiredStates: Array.isArray(value.desiredStates) ? stringList(value.desiredStates, 8, 60) : [...base.desiredStates],
    avoidStates: Array.isArray(value.avoidStates) ? stringList(value.avoidStates, 8, 60) : [...base.avoidStates],
    protectRetreat: value.protectRetreat === undefined ? base.protectRetreat : value.protectRetreat !== false,
    avoidExpansion: value.avoidExpansion === undefined ? base.avoidExpansion : Boolean(value.avoidExpansion),
    allowDailyOrders: value.allowDailyOrders === undefined ? base.allowDailyOrders : value.allowDailyOrders !== false,
    autoGenerateOrders: value.autoGenerateOrders === undefined ? base.autoGenerateOrders : value.autoGenerateOrders !== false,
    emergencyOverride: value.emergencyOverride === undefined ? base.emergencyOverride : value.emergencyOverride !== false,
    reactRetreat: value.reactRetreat === undefined ? base.reactRetreat : value.reactRetreat !== false,
    reactConflict: value.reactConflict === undefined ? base.reactConflict : value.reactConflict !== false,
    reactExpansion: value.reactExpansion === undefined ? base.reactExpansion : value.reactExpansion !== false,
    reactInfluence: value.reactInfluence === undefined ? base.reactInfluence : value.reactInfluence !== false,
    reactStates: value.reactStates === undefined ? base.reactStates : value.reactStates !== false,
    customTick: validTime(value.customTick) ? value.customTick : '',
    rolloverPolicy: ['', 'strict', 'safety', 'carry'].includes(value.rolloverPolicy) ? value.rolloverPolicy : '',
    notes: cleanText(value.notes, '', 1200),
    favorite: Boolean(value.favorite),
    queueSelected: Boolean(value.queueSelected),
  };
}

function normalizeManualSnapshot(value = {}, now, actor) {
  const factions = Array.isArray(value.factions) ? value.factions.slice(0, 12).map((row, index) => ({
    name: cleanText(row?.name, index === 0 ? MONGREL : '', 120),
    influence: observedInfluence(row?.influence),
    state: cleanText(row?.state, 'None', 120),
    pending: cleanText(row?.pending, '', 240),
    recovering: cleanText(row?.recovering, '', 240),
  })).filter(row => row.name) : [];
  return {
    updatedAt: now,
    updatedBy: actor,
    controller: cleanText(value.controller, '', 120),
    notes: cleanText(value.notes, '', 1200),
    factions,
  };
}

function normalizeSettingsMap(value, systemDefaults) {
  const out = {};
  if (!value || typeof value !== 'object') return out;
  for (const [name, settings] of Object.entries(value)) {
    const key = cleanText(name, '', 140);
    if (!key) continue;
    out[key] = {
      ...normalizeSystemSettings(settings, systemDefaults),
      favorite: Boolean(settings?.favorite),
      queueSelected: Boolean(settings?.queueSelected),
      updatedAt: settings?.updatedAt || null,
      updatedBy: settings?.updatedBy || null,
    };
  }
  return out;
}

function normalizeSnapshotMap(value) {
  const out = {};
  if (!value || typeof value !== 'object') return out;
  for (const [name, snapshot] of Object.entries(value)) {
    const key = cleanText(name, '', 140);
    if (!key || !snapshot) continue;
    out[key] = {
      updatedAt: snapshot.updatedAt || null,
      updatedBy: cleanText(snapshot.updatedBy, '', 120),
      controller: cleanText(snapshot.controller, '', 120),
      notes: cleanText(snapshot.notes, '', 1200),
      factions: Array.isArray(snapshot.factions) ? snapshot.factions.slice(0, 12).map(row => ({
        name: cleanText(row?.name, '', 120),
        influence: observedInfluence(row?.influence),
        state: cleanText(row?.state, 'None', 120),
        pending: cleanText(row?.pending, '', 240),
        recovering: cleanText(row?.recovering, '', 240),
      })).filter(row => row.name) : [],
    };
  }
  return out;
}

function dataCondition(system, cycle) {
  const newest = newestTimestamp(system.sourceUpdated, system.manualUpdatedAt);
  const snapshotMs = Date.parse(newest || '');
  const startMs = Date.parse(cycle?.cycleStartedAt || '');
  const endMs = Date.parse(cycle?.cycleEndsAt || '');
  if (!Number.isFinite(snapshotMs) || !Number.isFinite(startMs) || !Number.isFinite(endMs)) return 'stale';
  return snapshotMs >= startMs && snapshotMs < endMs ? 'current' : 'stale';
}

function normalizePriority(value) {
  return ['critical', 'high', 'normal', 'low'].includes(value) ? value : SYSTEM_DEFAULTS.priority;
}

function normalizeControlPolicy(value) {
  return ['maintain-existing', 'gain', 'allow-transfer', 'none'].includes(value) ? value : SYSTEM_DEFAULTS.controlPolicy;
}

function newestTimestamp(a, b) {
  if (!a) return b || null;
  if (!b) return a;
  return compareTime(a, b) >= 0 ? a : b;
}

function oldestTimestamp(values) {
  let oldest=null;
  for(const value of Array.isArray(values)?values:[]){
    const normalized=normalizeSourceTime(value);
    if(!normalized)continue;
    if(!oldest||compareTime(normalized,oldest)<0)oldest=normalized;
  }
  return oldest;
}

function timestampSpreadHours(oldest,newest){
  const start=Date.parse(oldest||''),end=Date.parse(newest||'');
  if(!Number.isFinite(start)||!Number.isFinite(end)||end<start)return null;
  return Math.round(((end-start)/3600000)*100)/100;
}

function normalizeSourceTime(value) {
  if (!value) return null;
  let text=String(value).trim();
  if (!text) return null;
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?$/.test(text)) text += 'Z';
  const time=Date.parse(text);
  return Number.isFinite(time) ? new Date(time).toISOString() : null;
}

function compareTime(a, b) {
  const at = Date.parse(a || '') || 0;
  const bt = Date.parse(b || '') || 0;
  return at - bt;
}

function ageHours(value) {
  const time = Date.parse(value || '');
  return Number.isFinite(time) && time > 0 ? Math.max(0, (Date.now() - time) / 3600000) : null;
}

function liveFallbackTimestamp(row) { return row?.lastSeen || row?.firstSeen || null; }
function norm(value) { return String(value || '').trim().toLowerCase(); }
function finiteOrNull(value) { if (value === null || value === undefined || value === '') return null; const n = Number(value); return Number.isFinite(n) ? n : null; }
function observedInfluence(value) {
  if(typeof value!=='number' && (typeof value!=='string' || !value.trim()))return null;
  const n=Number(value);
  return Number.isFinite(n)&&n>=0&&n<=100?Math.round(n*100)/100:null;
}
function percentOrNull(value) { const n = finiteOrNull(value); return n === null ? null : Math.max(0, Math.min(100, Math.round(n * 100) / 100)); }
function clampNumber(value, min, max, fallback) { const n = finiteOrNull(value); return n === null ? fallback : Math.max(min, Math.min(max, n)); }
function validTime(value) { return /^([01]\d|2[0-3]):[0-5]\d$/.test(String(value || '')); }
function stringList(value, maxItems, maxLength) { return Array.isArray(value) ? value.map(v => cleanText(v, '', maxLength)).filter(Boolean).slice(0, maxItems) : []; }
function cleanText(value, fallback, maxLength) { if (typeof value !== 'string') return fallback; const text = value.trim(); return text ? text.slice(0, maxLength) : fallback; }

function privateHeaders() {
  return {
    'Cache-Control': 'private, no-store, max-age=0',
    Pragma: 'no-cache',
    'X-Content-Type-Options': 'nosniff',
    Vary: 'Cookie',
  };
}
