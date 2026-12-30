import { json, readSession } from './auth.js';
import { invalidateKeyListCache, listKeysCached } from './kv-list-cache.js';
import { HUD_SIGNAL_MISSION_PROGRESS, touchHudSignal } from './hud-change-signals.js';
import { tradeEventCommodityIdentity, tradeJournalCommodityCode, tradeSaleAmounts, tradeStoredAmountsValid } from './trade-sale-integrity.js';
import { activityStoreMode, readActivityState, durableActivityCall } from './activity-storage.js';

const AUTH_URL = 'https://auth.frontierstore.net/auth';
const TOKEN_URL = 'https://auth.frontierstore.net/token';
const CAPI_HOST = 'https://companion.orerve.net';
const FLOW_PREFIX = 'frontier-oauth-flow:';
const ACCOUNT_PREFIX = 'frontier-account:';
const ACCOUNT_LIST_CACHE_KEY = 'kv-list-cache:frontier-accounts-v1';
const EVENTS_PREFIX = 'frontier-bgs-events:';
const DIAGNOSTICS_PREFIX = 'frontier-journal-diagnostics:';
const MAX_DIAGNOSTIC_EVENTS = 2000;
const FLOW_TTL_SECONDS = 60 * 10;
const ACCESS_SAFETY_SECONDS = 60;
const REAUTH_DAYS = 25;
export const FRONTIER_SYNC_COOLDOWN_SECONDS = 300;
export const TEST_SYSTEM = 'NGC 2546 Sector UZ-G d10-16';

const DIAGNOSTIC_NOISE_EVENTS = new Set([
  'FSSSignalDiscovered','FSSDiscoveryScan','Scan','NavBeaconScan','CodexEntry','SAAScanComplete','SAASignalsFound','ShipTargeted',
  'ApproachBody','LeaveBody','SupercruiseEntry','SupercruiseExit','StartJump','JetConeBoost','ReservoirReplenished',
  'DockingRequested','DockingGranted','DockingCancelled','DockingDenied','DockingTimeout','Docked','Undocked',
  'Repair','RepairAll','RefuelAll','RefuelPartial','BuyAmmo','RestockVehicle','Loadout','ModulesInfo',
  'StoredShips','StoredModules','ShipyardSwap','ShipyardTransfer','ModuleBuy','ModuleSell','ModuleSwap','ModuleStore','ModuleRetrieve',
  'Cargo','ShipLocker','Backpack','BackpackChange','MaterialCollected','MaterialDiscarded','MaterialDiscovered','Synthesis',
  'Market','Outfitting','Shipyard','EngineerProgress','Statistics','Rank','Progress','Powerplay','SquadronStartup'
]);

export async function requireMember(request, env) {
  const session = await readSession(request, env);
  if (!session) return {response:json({ok:false,error:'authentication_required'}, {status:401,headers:privateHeaders()})};
  if (!['member','officer','site_admin'].includes(session.access)) {
    return {response:json({ok:false,error:'member_access_required'}, {status:403,headers:privateHeaders()})};
  }
  return {session};
}

export function frontierConfigured(env) {
  return Boolean(env?.FRONTIER_CLIENT_ID && storageReady(env));
}

export function redirectUri(request, env) {
  return String(env?.FRONTIER_REDIRECT_URI || new URL('/api/frontier/callback', request.url));
}

export function userAgent(env) {
  return String(env?.FRONTIER_USER_AGENT || 'EDCD-MongrelScout-0.1.0');
}

export async function beginFrontierFlow(request, env, session) {
  const state = randomBase64Url(32);
  const verifier = randomPkceVerifier(48);
  const challenge = await sha256Base64Url(verifier);
  const record = {
    userId:session.sub,
    verifier,
    createdAt:new Date().toISOString(),
    returnTo:'/member/#mongrel-scout',
  };
  await env.DAILY_ORDERS.put(FLOW_PREFIX + state, JSON.stringify(record), {expirationTtl:FLOW_TTL_SECONDS});
  const params = new URLSearchParams({
    audience:'frontier,steam,epic',
    scope:'auth capi',
    response_type:'code',
    client_id:env.FRONTIER_CLIENT_ID,
    code_challenge:challenge,
    code_challenge_method:'S256',
    state,
    redirect_uri:redirectUri(request, env),
  });
  return AUTH_URL + '?' + params.toString();
}

export async function finishFrontierFlow(request, env, session, state, code) {
  const key = FLOW_PREFIX + state;
  const flow = await env.DAILY_ORDERS.get(key, {type:'json'});
  await env.DAILY_ORDERS.delete(key);
  if (!flow || flow.userId !== session.sub || !flow.verifier) throw new Error('frontier_state_invalid');

  const response = await fetch(TOKEN_URL, {
    method:'POST',
    headers:{'Content-Type':'application/x-www-form-urlencoded','User-Agent':userAgent(env)},
    body:new URLSearchParams({
      grant_type:'authorization_code',
      client_id:env.FRONTIER_CLIENT_ID,
      ...(env.FRONTIER_CLIENT_SECRET ? {client_secret:env.FRONTIER_CLIENT_SECRET} : {}),
      code,
      code_verifier:flow.verifier,
      redirect_uri:redirectUri(request, env),
    }),
  });
  const token = await response.json().catch(()=>({}));
  if (!response.ok || !token.access_token || !token.refresh_token) {
    throw new Error('frontier_token_exchange_failed');
  }

  const profile = await fetchCapi('/profile', token.access_token, env);
  if (!profile.response.ok) throw new Error('frontier_profile_failed');
  const data = await profile.response.json().catch(()=>({}));
  const now = Date.now();
  const commander = cleanText(data?.commander?.name, 'Unknown CMDR', 80);
  const commanderId = String(data?.commander?.id ?? '');
  const account = {
    version:1,
    commander,
    commanderId,
    authorizedAt:new Date(now).toISOString(),
    reauthDueAt:new Date(now + REAUTH_DAYS * 86400000).toISOString(),
    accessExpiresAt:new Date(now + Math.max(60, Number(token.expires_in)||14400) * 1000).toISOString(),
    tokenType:cleanText(token.token_type, 'Bearer', 24),
    accessToken:await seal(env, token.access_token),
    refreshToken:await seal(env, token.refresh_token),
    lastSyncAt:null,
    lastJournalEventAt:null,
    lastSystem:'',
  };
  await saveAccount(env, session.sub, account);
  return publicAccount(account);
}

export async function getAccount(env, userId) {
  if (!storageReady(env)) return null;
  const value = await env.DAILY_ORDERS.get(ACCOUNT_PREFIX + userId, {type:'json'});
  return value && typeof value === 'object' ? value : null;
}

export async function listFrontierAccounts(env) {
  if (!env?.DAILY_ORDERS || typeof env.DAILY_ORDERS.list !== 'function') return [];
  const keys=await listKeysCached(env,{
    prefix:ACCOUNT_PREFIX,
    cacheKey:ACCOUNT_LIST_CACHE_KEY,
    maxAgeSeconds:21600,
    maxKeys:1000,
  });
  const rows=await Promise.all(keys.map(async key=>{
    const account=await env.DAILY_ORDERS.get(key,{type:'json'});
    if (!account || typeof account !== 'object') return null;
    const userId=decodeURIComponent(key.slice(ACCOUNT_PREFIX.length));
    return {userId,account:publicAccount(account)};
  }));
  return rows.filter(Boolean);
}

// Separate qualified reader for progress displays. Reward/settlement callers
// retain their existing authority and behavior.
export async function listFrontierAccountsForProgress(env) {
  const {keys,complete}=await listKeysCached(env,{
    prefix:ACCOUNT_PREFIX,cacheKey:ACCOUNT_LIST_CACHE_KEY,maxAgeSeconds:21600,maxKeys:1000,withCoverage:true,
  });
  const rows=await Promise.all(keys.map(async key=>{
    try{
      const account=await env.DAILY_ORDERS.get(key,{type:'json'});
      if(!account||typeof account!=='object'||Array.isArray(account))return null;
      const userId=decodeURIComponent(key.slice(ACCOUNT_PREFIX.length));
      return userId?{userId}:null;
    }catch{return null;}
  }));
  return {rows:rows.filter(Boolean),expected:keys.length,complete};
}

export async function saveAccount(env, userId, account) {
  const key=ACCOUNT_PREFIX + userId;
  let existed=true;
  try{existed=Boolean(await env.DAILY_ORDERS.get(key));}
  catch{existed=true;}
  await env.DAILY_ORDERS.put(key, JSON.stringify(account));
  if(!existed)await invalidateKeyListCache(env,ACCOUNT_LIST_CACHE_KEY);
}

export async function disconnectAccount(env, userId) {
  await env.DAILY_ORDERS.delete(ACCOUNT_PREFIX + userId);
  await touchHudSignal(env,HUD_SIGNAL_MISSION_PROGRESS);
  await invalidateKeyListCache(env,ACCOUNT_LIST_CACHE_KEY);
}

export function syncCooldown(account, now = Date.now()) {
  const last = Date.parse(account?.lastSyncAt || '');
  if (!Number.isFinite(last)) return {ready:true,remainingSeconds:0,nextSyncAt:null};
  const next = last + FRONTIER_SYNC_COOLDOWN_SECONDS * 1000;
  const remainingSeconds = Math.max(0, Math.ceil((next - now) / 1000));
  return {
    ready:remainingSeconds <= 0,
    remainingSeconds,
    nextSyncAt:new Date(next).toISOString(),
  };
}

export function publicAccount(account) {
  if (!account) return null;
  return {
    connected:true,
    commander:account.commander || '',
    commanderId:account.commanderId || '',
    authorizedAt:account.authorizedAt || null,
    reauthDueAt:account.reauthDueAt || null,
    accessExpiresAt:account.accessExpiresAt || null,
    lastSyncAt:account.lastSyncAt || null,
    lastSyncSource:account.lastSyncSource || '',
    lastAutoSyncAt:account.lastAutoSyncAt || null,
    lastAutoSyncAttemptAt:account.lastAutoSyncAttemptAt || null,
    lastAutoSyncError:account.lastAutoSyncError || '',
    autoSyncReauthRequired:Boolean(account.autoSyncReauthRequired),
    lastJournalEventAt:account.lastJournalEventAt || null,
    lastSystem:account.lastSystem || '',
  };
}

// A docking lookup and a scheduled/manual journal sync can observe the same
// expired credential. Reserve that sealed generation once across Pages isolates.
// No tokens are stored here. Keep the claim briefly after success for KV lag.
async function claimRefresh(env,userId,account){
  const db=env.SCOUT_AUTH_DB;
  if(!db?.prepare)return;
  const generation=await sha256Base64Url(account.accessToken);
  await db.prepare(`CREATE TABLE IF NOT EXISTS frontier_refresh_claims_v1 (
    owner TEXT PRIMARY KEY, generation TEXT NOT NULL, until_ms INTEGER NOT NULL)`).run();
  const now=Date.now();
  const claim=await db.prepare(`INSERT INTO frontier_refresh_claims_v1(owner,generation,until_ms)
    VALUES(?,?,?) ON CONFLICT(owner) DO UPDATE SET generation=excluded.generation,until_ms=excluded.until_ms
    WHERE until_ms<=? OR generation<>excluded.generation`).bind(userId,generation,now+75000,now).run();
  if(claim.meta?.changes!==1)throw Error('frontier_refresh_pending');
}

export async function ensureAccessToken(request, env, userId, account, {signal}={}) {
  const expires = Date.parse(account?.accessExpiresAt || '');
  if (Number.isFinite(expires) && expires > Date.now() + ACCESS_SAFETY_SECONDS * 1000) {
    return {accessToken:await unseal(env, account.accessToken),account};
  }
  await claimRefresh(env,userId,account);
  const refreshToken = await unseal(env, account.refreshToken);
  const body = {
    grant_type:'refresh_token',
    client_id:env.FRONTIER_CLIENT_ID,
    refresh_token:refreshToken,
  };
  if (env.FRONTIER_CLIENT_SECRET) body.client_secret = env.FRONTIER_CLIENT_SECRET;
  const response = await fetch(TOKEN_URL, {
    method:'POST',redirect:'error',signal,
    headers:{'Content-Type':'application/x-www-form-urlencoded','User-Agent':userAgent(env)},
    body:new URLSearchParams(body),
  });
  const token = await response.json().catch(()=>({}));
  if (!response.ok || !token.access_token) {
    const reauth=response.status===401||token.error==='invalid_grant';
    throw new Error(reauth?'frontier_reauthorization_required':'frontier_refresh_failed');
  }
  const current = await getAccount(env,userId);
  if(!current || current.authorizedAt!==account.authorizedAt || current.refreshToken!==account.refreshToken ||
     current.accessToken!==account.accessToken)throw Error('frontier_account_changed');
  const updated = {
    ...current,
    accessExpiresAt:new Date(Date.now() + Math.max(60, Number(token.expires_in)||14400) * 1000).toISOString(),
    tokenType:cleanText(token.token_type, account.tokenType || 'Bearer', 24),
    accessToken:await seal(env, token.access_token),
    refreshToken:token.refresh_token ? await seal(env, token.refresh_token) : account.refreshToken,
  };
  await saveAccount(env, userId, updated);
  return {accessToken:token.access_token,account:updated};
}

export async function fetchJournal(accessToken, env, datePath='') {
  return fetchCapi('/journal' + datePath, accessToken, env);
}

async function fetchCapi(path, accessToken, env) {
  const response = await fetch(CAPI_HOST + path, {
    headers:{Authorization:'Bearer ' + accessToken,'User-Agent':userAgent(env),Accept:'application/json'},
  });
  return {response};
}

export function parseJournal(text, targetSystems = [TEST_SYSTEM], options = {}) {
  const requested = Array.isArray(targetSystems) ? targetSystems : [targetSystems];
  const targets = requested.map(value=>cleanText(value,'',140)).filter(Boolean);
  const targetByNorm = new Map(targets.map(system=>[norm(system),system]));
  const targetSet = new Set(targetByNorm.keys());

  const entries = String(text || '').split(/\r?\n/).filter(Boolean).map(line=>{
    try { return JSON.parse(line); } catch { return null; }
  }).filter(entry=>entry && typeof entry === 'object')
    .sort((a,b)=>String(a.timestamp||'').localeCompare(String(b.timestamp||'')));

  const knownAddresses = options.knownSystemAddresses && typeof options.knownSystemAddresses === 'object'
    ? options.knownSystemAddresses
    : {};
  const knownMissionOrigins = options.knownMissionOrigins && typeof options.knownMissionOrigins === 'object'
    ? options.knownMissionOrigins
    : {};
  const systemAddresses = {};
  const addressToSystem = new Map();
  const missionOrigins = new Map();
  for (const [missionId,value] of Object.entries(knownMissionOrigins)) {
    const origin=normalizeMissionOrigin(value);
    if(!missionId||!origin?.originSystem)continue;
    missionOrigins.set(String(missionId),origin);
    if(origin.originSystemAddress!==null&&origin.originSystemAddress!==undefined){
      systemAddresses[origin.originSystem]=origin.originSystemAddress;
      addressToSystem.set(String(origin.originSystemAddress),origin.originSystem);
    }
  }
  for (const [system,address] of Object.entries(knownAddresses)) {
    if (!system || address === null || address === undefined || address === '') continue;
    systemAddresses[system]=address;
    addressToSystem.set(String(address),system);
  }
  for (const entry of entries) {
    const system=cleanText(entry.StarSystem,'',140);
    const address=entry.SystemAddress;
    if (!system || address === null || address === undefined || address === '') continue;
    systemAddresses[system]=address;
    addressToSystem.set(String(address),system);
  }

  const relevant = [];
  const excluded = [];
  const diagnostics = [];
  const boardSnapshots = [];
  const diagnosticMode = Boolean(options.diagnostics);
  const tradeProvenance = new Map();
  const personalCarrierProvenance = new Map();
  let ownerCarrierMarketId = '';
  let currentMarketId = '';
  const tradeSaleOccurrences = new Map();
  const explorationSaleOccurrences = new Map();
  const constructionOccurrences = new Map();
  let currentSystem = '';
  let currentAddress = null;
  let currentStation = '';
  let currentStationFaction = '';
  let currentStationType = '';
  let lastEventAt = null;

  for (const entry of entries) {
    const timestamp = cleanText(entry.timestamp, '', 40);
    if (timestamp && (!lastEventAt || timestamp > lastEventAt)) lastEventAt = timestamp;

    if (['Location','FSDJump','CarrierJump'].includes(entry.event)) {
      currentSystem = cleanText(entry.StarSystem, currentSystem, 140);
      currentAddress = entry.SystemAddress ?? currentAddress;
      const boardSnapshot=journalBoardSnapshot(entry);
      if(boardSnapshot)boardSnapshots.push(boardSnapshot);
      if (currentSystem && currentAddress !== null && currentAddress !== undefined) {
        systemAddresses[currentSystem]=currentAddress;
        addressToSystem.set(String(currentAddress),currentSystem);
      }
      if (entry.Docked === true) {
        currentStation = cleanText(entry.StationName, currentStation, 140);
        currentStationFaction = cleanText(entry?.StationFaction?.Name || entry?.StationFaction, currentStationFaction, 120);
        currentStationType = cleanText(entry.StationType, currentStationType, 80);
        currentMarketId = String(entry.MarketID || '');
      } else if (entry.Docked === false) {
        currentStation = '';
        currentStationFaction = '';
        currentStationType = '';
        currentMarketId = '';
      }
    }
    if (entry.event === 'Docked') {
      currentStation = cleanText(entry.StationName, currentStation, 140);
      currentStationFaction = cleanText(entry?.StationFaction?.Name || entry?.StationFaction, currentStationFaction, 120);
      currentStationType = cleanText(entry.StationType, currentStationType, 80);
      currentMarketId = String(entry.MarketID || '');
      currentSystem = cleanText(entry.StarSystem, currentSystem, 140);
      currentAddress = entry.SystemAddress ?? currentAddress;
      if (currentSystem && currentAddress !== null && currentAddress !== undefined) {
        systemAddresses[currentSystem]=currentAddress;
        addressToSystem.set(String(currentAddress),currentSystem);
      }
    }
    if (entry.event === 'Undocked') {
      currentStation = '';
      currentStationFaction = '';
      currentStationType = '';
      currentMarketId = '';
    }
    if (entry.event === 'CarrierStats') {
      ownerCarrierMarketId = String(entry.CarrierID || '');
    }

    let saleProvenance = null;
    if (entry.event === 'MarketBuy') {
      addTradeProvenance(
        tradeProvenance,
        entry.Type,
        Number(entry.Count)||0,
        isFleetCarrier(currentStationType,currentStationFaction) ? 'carrier_market' : 'station_market',
      );
    } else if (entry.event === 'MiningRefined') {
      addTradeProvenance(tradeProvenance, entry.Type, 1, 'mined');
    } else if (entry.event === 'CargoTransfer') {
      // Only transfers at a verified owned fleet carrier preserve provenance.
      // Cargo transferred through an unknown carrier/SRV is NOT a market buy.
      const personal = ownerCarrierMarketId && ownerCarrierMarketId === currentMarketId
        && norm(currentStationType) === 'fleetcarrier';
      for (const move of Array.isArray(entry.Transfers) ? entry.Transfers : []) {
        const key = tradeCommodityKey(move?.Type);
        const count = Math.floor(Number(move?.Count)||0);
        const direction = String(move?.Direction || '').toLowerCase();
        if (!key || count <= 0 || count > 25000) continue;
        if (personal && direction === 'tocarrier') {
          moveTradeProvenance(tradeProvenance, personalCarrierProvenance, key, count);
        } else if (personal && direction === 'toship') {
          moveTradeProvenance(personalCarrierProvenance, tradeProvenance, key, count);
        } else {
          // No guaranteed purchase trail for the resulting cargo. Remove
          // any matching apparent station purchase; don't credit it later.
          tradeProvenance.delete(key);
        }
      }
    } else if (entry.event === 'MarketSell') {
      saleProvenance = consumeTradeProvenance(tradeProvenance, entry.Type, Number(entry.Count)||0);
    }

    const canonicalCurrent = targetByNorm.get(norm(currentSystem)) || '';
    const inTarget = Boolean(canonicalCurrent);
    if (diagnosticMode && !DIAGNOSTIC_NOISE_EVENTS.has(entry.event)) {
      diagnostics.push(diagnosticEvent(entry, currentSystem, currentStation, currentStationType));
    }

    if (entry.event === 'MissionAccepted') {
      const missionId=String(entry.MissionID ?? '').trim();
      const destinationSystem=cleanText(entry.DestinationSystem, '', 140);
      const relevantMission=targetSet.has(norm(currentSystem)) || targetSet.has(norm(destinationSystem));
      if(missionId&&currentSystem&&relevantMission){
        const origin={
          missionId,
          acceptedAt:timestamp || null,
          originSystem:currentSystem,
          originSystemAddress:currentAddress ?? null,
          originStation:currentStation || '',
          sourceFaction:cleanText(entry.Faction, '', 120),
          destinationSystem,
          destinationStation:cleanText(entry.DestinationStation, '', 140),
        };
        missionOrigins.set(missionId,origin);
        if(origin.originSystemAddress!==null&&origin.originSystemAddress!==undefined){
          systemAddresses[origin.originSystem]=origin.originSystemAddress;
          addressToSystem.set(String(origin.originSystemAddress),origin.originSystem);
        }
      }
      continue;
    }

    if (entry.event === 'ColonisationSystemClaim' || entry.event === 'ColonisationSystemClaimRelease') {
      const claimSystem=cleanText(entry.StarSystem, currentSystem, 140);
      const claimAddress=entry.SystemAddress ?? currentAddress ?? null;
      if (claimSystem) {
        relevant.push(baseEvent(entry,claimSystem,claimAddress,'',{
          type:entry.event === 'ColonisationSystemClaim' ? 'colonization_system_claim' : 'colonization_system_claim_release',
          claimed:entry.event === 'ColonisationSystemClaim',
        }));
      }
      continue;
    }

    if (entry.event === 'MissionCompleted') {
      const missionId=String(entry.MissionID ?? '').trim();
      const accepted=missionOrigins.get(missionId) || null;
      const sourceFaction=cleanText(accepted?.sourceFaction || entry.Faction, '', 120);
      const effects = [];
      for (const effect of Array.isArray(entry.FactionEffects) ? entry.FactionEffects : []) {
        const effectFaction=cleanText(effect?.Faction, '', 120);
        const influenceRows=Array.isArray(effect?.Influence) ? effect.Influence : [];
        for (const inf of influenceRows) {
          let address = inf?.SystemAddress ?? null;
          let resolved='';
          if(address!==null&&address!==undefined){
            resolved=addressToSystem.get(String(address)) || '';
            if(!resolved&&accepted?.originSystemAddress!==null&&accepted?.originSystemAddress!==undefined
              && String(address)===String(accepted.originSystemAddress)){
              resolved=accepted.originSystem;
            }
          }else if(accepted&&norm(effectFaction)===norm(sourceFaction)){
            resolved=accepted.originSystem;
            address=accepted.originSystemAddress ?? null;
          }else if(inTarget){
            resolved=canonicalCurrent;
          }
          const affectedSystem=targetByNorm.get(norm(resolved)) || '';
          if (!affectedSystem) continue;
          const influence = cleanText(inf?.Influence, '', 16);
          const reputation = cleanText(effect?.Reputation, '', 16);
          const isOriginEffect=Boolean(
            accepted
            && norm(effectFaction)===norm(sourceFaction)
            && norm(affectedSystem)===norm(accepted.originSystem)
          );
          effects.push({
            faction:effectFaction,
            system:affectedSystem,
            systemAddress:address,
            influence,
            infUnits:(influence.match(/\+/g)||[]).length,
            reputation,
            repUnits:(reputation.match(/\+/g)||[]).length - (reputation.match(/-/g)||[]).length,
            role:isOriginEffect?'source':'secondary',
          });
        }
      }
      if (accepted) {
        missionOrigins.set(missionId,{...accepted,completedAt:timestamp||accepted.completedAt||null});
      }
      if (effects.length) {
        const affectedSystems=[...new Set(effects.map(effect=>effect.system).filter(Boolean))];
        relevant.push(baseEvent(entry,currentSystem,currentAddress,currentStation,{
          type:'mission_inf',
          missionId:entry.MissionID ?? null,
          originSystem:accepted?.originSystem || '',
          originSystemAddress:accepted?.originSystemAddress ?? null,
          originStation:accepted?.originStation || '',
          sourceFaction,
          destinationSystem:cleanText(entry.DestinationSystem || accepted?.destinationSystem, '', 140),
          affectedSystem:affectedSystems.length===1 ? affectedSystems[0] : '',
          affectedSystems,
          effects,
        }));
      }
      continue;
    }

    if (!inTarget) continue;
    if (entry.event === 'RedeemVoucher') {
      const voucherType = String(entry.Type || '').trim().toLowerCase();
      if (voucherType === 'bounty' || voucherType === 'combatbond') {
        const factions = (Array.isArray(entry.Factions) ? entry.Factions : []).slice(0,20).map(item => ({
          faction:cleanText(item?.Faction, '', 120),
          amount:Number(item?.Amount)||0,
        })).filter(item => item.faction || item.amount);
        const normalized = baseEvent(entry,canonicalCurrent,currentAddress,currentStation,{
          type:voucherType === 'combatbond' ? 'combat_bonds_redeemed' : 'bounties_redeemed',
          amount:Number(entry.Amount)||0,
          faction:cleanText(entry.Faction, '', 120),
          factions,
          stationFaction:currentStationFaction,
          stationType:currentStationType,
        });
        if (isFleetCarrier(currentStationType,currentStationFaction)) excluded.push(normalized);
        else relevant.push(normalized);
      }
    } else if (entry.event === 'FactionKillBond') {
      relevant.push(baseEvent(entry,canonicalCurrent,currentAddress,currentStation,{
        type:'cz_bond_awarded',
        amount:Number(entry.Reward)||0,
        awardingFaction:cleanText(entry.AwardingFaction, '', 120),
        victimFaction:cleanText(entry.VictimFaction, '', 120),
      }));
    } else if (entry.event === 'ColonisationConstructionDepot') {
      const resources=(Array.isArray(entry.ResourcesRequired)?entry.ResourcesRequired:[]).slice(0,96).map(item=>({
        commodityCode:cleanText(item?.Name, '', 120).replace(/^\$/,'').replace(/_name;$/i,''),
        commodity:cleanText(item?.Name_Localised || item?.Name, '', 120),
        requiredAmount:Math.max(0,Math.floor(Number(item?.RequiredAmount)||0)),
        providedAmount:Math.max(0,Math.floor(Number(item?.ProvidedAmount)||0)),
        payment:Math.max(0,Math.floor(Number(item?.Payment)||0)),
      }));
      relevant.push(baseEvent(entry,canonicalCurrent,currentAddress,currentStation,{
        type:'colonization_depot',
        marketId:String(entry.MarketID ?? ''),
        constructionProgress:Number(entry.ConstructionProgress)||0,
        constructionComplete:Boolean(entry.ConstructionComplete),
        constructionFailed:Boolean(entry.ConstructionFailed),
        resources,
      }));
    } else if (entry.event === 'ColonisationContribution') {
      const contributions=(Array.isArray(entry.Contributions)?entry.Contributions:[]).slice(0,64).map(item=>({
        commodityCode:cleanText(item?.Name, '', 120).replace(/^\$/,'').replace(/_name;$/i,''),
        commodity:cleanText(item?.Name_Localised || item?.Name, '', 120),
        amount:Math.max(0,Math.floor(Number(item?.Amount)||0)),
      })).filter(item=>item.amount>0);
      const totalTons=contributions.reduce((sum,item)=>sum+item.amount,0);
      if(totalTons>0) {
        const delivery=baseEvent(entry,canonicalCurrent,currentAddress,currentStation,{
          type:'colonization_contribution',
          marketId:String(entry.MarketID ?? ''),
          totalTons,
          contributions,
        });
        const key=JSON.stringify(constructionIdentity(delivery));
        delivery.contributionOrdinal=(constructionOccurrences.get(key)||0)+1;
        constructionOccurrences.set(key,delivery.contributionOrdinal);
        relevant.push(delivery);
      }
    } else if (entry.event === 'MarketSell') {
      const amounts=tradeSaleAmounts(entry.Count,entry.SellPrice,entry.TotalSale,entry.AvgPricePaid,{allowUnknownCost:true});
      if(!amounts)continue;
      const {count,sellPrice,total,avgPricePaid,costBasis,profit,profitKnown}=amounts;
      const source = saleProvenance?.source || 'unknown';
      const sourceVerified = Boolean(saleProvenance?.verified);
      const profitable = profitKnown && Number.isFinite(profit) && profit > 0;
      const standardMarket = !Boolean(entry.BlackMarket || entry.StolenGoods);
      const bgsTradeEligible = profitable
        && avgPricePaid > 0
        && sourceVerified
        && source === 'station_market'
        && standardMarket;
      let tradeEligibilityReason = 'eligible';
      // Explicit disqualifications take precedence over incomplete purchase
      // evidence. Never turn a known nonstandard or mined sale into a
      // provenance-only uncertainty that Scout can later enrich.
      if (!standardMarket) tradeEligibilityReason = 'nonstandard_market';
      else if (isFleetCarrier(currentStationType,currentStationFaction)) tradeEligibilityReason = 'carrier_sale';
      else if (profitKnown && !(avgPricePaid > 0)) tradeEligibilityReason = 'mined_or_zero_cost';
      else if (source === 'carrier_market') tradeEligibilityReason = 'carrier_market_source';
      else if (source === 'mined') tradeEligibilityReason = 'mined_source';
      else if (source === 'mixed') tradeEligibilityReason = 'mixed_or_nonstation_source';
      else if (!profitable) tradeEligibilityReason = 'not_profitable';
      else if (!sourceVerified) tradeEligibilityReason = 'purchase_provenance_unverified';
      else if (source !== 'station_market') tradeEligibilityReason = 'mixed_or_nonstation_source';
      const normalized = baseEvent(entry,canonicalCurrent,currentAddress,currentStation,{
        type:'market_sell',
        commodity:cleanText(entry.Type_Localised || entry.Type, '', 100),
        ...(tradeJournalCommodityCode(entry.Type)?{commodityCode:tradeJournalCommodityCode(entry.Type)}:{}),
        count,
        sellPrice,
        total,
        avgPricePaid,
        costBasis,
        profit,
        profitKnown,
        tradeSource:source,
        tradeSourceVerified:sourceVerified,
        blackMarket:Boolean(entry.BlackMarket),
        stolenGoods:Boolean(entry.StolenGoods),
        bgsTradeEligible:bgsTradeEligible&&!isFleetCarrier(currentStationType,currentStationFaction),
        tradeEligibilityReason,
        stationFaction:currentStationFaction,
        stationType:currentStationType,
      });
      // Count repeated identical journal sales independently. One matching
      // Scout report and one Frontier report for the same ordinal reconcile.
      const saleKey=tradeSaleIdentity(normalized);
      normalized.saleOrdinal=(tradeSaleOccurrences.get(saleKey)||0)+1;
      tradeSaleOccurrences.set(saleKey,normalized.saleOrdinal);
      if (isFleetCarrier(currentStationType,currentStationFaction)) excluded.push(normalized);
      else relevant.push(normalized);
    } else if (['SellExplorationData','MultiSellExplorationData'].includes(entry.event)) {
      const normalized = baseEvent(entry,canonicalCurrent,currentAddress,currentStation,{
        type:'exploration_sale',
        amount:Number(entry.TotalEarnings ?? entry.TotalEarningsWithBonus ?? entry.BaseValue)||0,
        stationFaction:currentStationFaction,
        stationType:currentStationType,
      });
      // Multiple Cartographics pages may share timestamp and earnings;
      // preserve each distinct journal entry when Frontier confirms Scout.
      const saleKey=explorationSaleIdentity(normalized);
      normalized.saleOrdinal=(explorationSaleOccurrences.get(saleKey)||0)+1;
      explorationSaleOccurrences.set(saleKey,normalized.saleOrdinal);
      if (isFleetCarrier(currentStationType,currentStationFaction)) excluded.push(normalized);
      else relevant.push(normalized);
    }
  }

  const scopedAddresses={};
  for (const system of targets) {
    const address=systemAddresses[system];
    if (address !== undefined && address !== null) scopedAddresses[system]=address;
  }
  return {
    events:relevant,
    excluded,
    diagnostics,
    boardSnapshots:newestBoardSnapshots(boardSnapshots),
    lastEventAt,
    lastSystem:currentSystem,
    targetSystems:targets,
    systemAddresses:scopedAddresses,
    missionOrigins:Object.fromEntries([...missionOrigins.entries()]),
  };
}

function journalBoardSnapshot(entry){
  if(!entry||!['Location','FSDJump','CarrierJump'].includes(entry.event))return null;
  const system=cleanText(entry.StarSystem,'',140);
  const updatedAt=normalizeJournalTime(entry.timestamp);
  const factions=Array.isArray(entry.Factions)
    ? entry.Factions.slice(0,20).map(journalFaction).filter(Boolean)
    : [];
  if(!system||!updatedAt||!factions.length)return null;
  return {
    version:1,
    event:cleanText(entry.event,'',40),
    system,
    systemAddress:safeJournalInteger(entry.SystemAddress),
    starPos:journalCoordinates(entry.StarPos),
    updatedAt,
    systemFaction:{
      name:cleanText(entry?.SystemFaction?.Name || entry?.SystemFaction,'',120),
      state:cleanText(entry?.SystemFaction?.FactionState || entry?.SystemFaction?.State,'',80),
    },
    security:cleanText(entry.SystemSecurity,'',80),
    securityLocalized:cleanText(entry.SystemSecurity_Localised,'',120),
    government:cleanText(entry.SystemGovernment,'',80),
    governmentLocalized:cleanText(entry.SystemGovernment_Localised,'',120),
    population:safeJournalInteger(entry.Population),
    factions,
    conflicts:Array.isArray(entry.Conflicts)
      ? entry.Conflicts.slice(0,12).map(journalConflict).filter(Boolean)
      : [],
    source:'Frontier CAPI Journal',
  };
}
function journalFaction(value){
  if(!value||typeof value!=='object')return null;
  const name=cleanText(value.Name || value.name,'',120);
  if(!name)return null;
  return {
    name,
    government:cleanText(value.Government,'',80),
    influence:journalPercent(value.Influence ?? value.influence),
    myReputation:journalReputation(value.MyReputation ?? value.myReputation),
    state:cleanText(value.FactionState || value.State || value.state,'None',80),
    activeStates:journalStateList(value.ActiveStates || value.activeStates),
    pendingStates:journalStateList(value.PendingStates || value.pendingStates),
    recoveringStates:journalStateList(value.RecoveringStates || value.recoveringStates),
    happiness:cleanText(value.Happiness_Localised || value.Happiness || value.happiness,'',80),
  };
}
function journalConflict(value){
  if(!value||typeof value!=='object')return null;
  const faction1=journalConflictSide(value.Faction1 || value.faction1);
  const faction2=journalConflictSide(value.Faction2 || value.faction2);
  if(!faction1||!faction2)return null;
  return {
    type:cleanText(value.WarType || value.Type || value.type,'',60),
    status:cleanText(value.Status || value.status,'',60),
    faction1,
    faction2,
  };
}
function journalConflictSide(value){
  if(!value||typeof value!=='object')return null;
  const name=cleanText(value.Name || value.name,'',120);
  if(!name)return null;
  const wonDays=Math.round(Number(value.WonDays ?? value.wonDays));
  return {name,stake:cleanText(value.Stake || value.stake,'',160),wonDays:Number.isFinite(wonDays)?Math.max(0,Math.min(7,wonDays)):0};
}
function journalStateList(value){
  if(!Array.isArray(value))return [];
  return value.slice(0,12).map(item=>typeof item==='string'?cleanText(item,'',80):cleanText(item?.State || item?.state,'',80)).filter(Boolean);
}
function journalPercent(value) {
  // Journal influence is a fraction; retain legacy inputs above 1 as percentages.
  // Missing and invalid observations are never fabricated as zero or clamped.
  if(typeof value!=='number' && (typeof value!=='string' || !value.trim()))return null;
  const n=Number(value);
  if(!Number.isFinite(n)||n<0||n>100)return null;
  return n<=1?n*100:n;
}
function journalReputation(value){
  const n=Number(value);
  return Number.isFinite(n)?Math.max(-100,Math.min(100,n)):null;
}
function journalCoordinates(value){
  if(!Array.isArray(value)||value.length<3)return null;
  const x=Number(value[0]),y=Number(value[1]),z=Number(value[2]);
  return Number.isFinite(x)&&Number.isFinite(y)&&Number.isFinite(z)?{x,y,z}:null;
}
function safeJournalInteger(value){
  if(value===null||value===undefined||value==='')return null;
  const n=Number(value);
  return Number.isSafeInteger(n)?n:null;
}
function normalizeJournalTime(value){
  const date=new Date(value);
  return Number.isFinite(date.getTime())?date.toISOString():null;
}
function newestBoardSnapshots(value){
  const map=new Map();
  for(const snapshot of Array.isArray(value)?value:[]){
    const key=norm(snapshot?.system);
    if(!key)continue;
    const current=map.get(key);
    if(!current || Date.parse(snapshot.updatedAt||0)>=Date.parse(current.updatedAt||0))map.set(key,snapshot);
  }
  return [...map.values()];
}

function normalizeStoredTime(value){
  if(!value)return null;
  const date=new Date(value);
  return Number.isFinite(date.getTime())?date.toISOString():null;
}

function normalizeMissionOrigin(value){
  if(!value||typeof value!=='object')return null;
  const originSystem=cleanText(value.originSystem,'',140);
  if(!originSystem)return null;
  return {
    missionId:String(value.missionId??''),
    acceptedAt:cleanText(value.acceptedAt,'',40)||null,
    completedAt:cleanText(value.completedAt,'',40)||null,
    originSystem,
    originSystemAddress:value.originSystemAddress ?? null,
    originStation:cleanText(value.originStation,'',140),
    sourceFaction:cleanText(value.sourceFaction,'',120),
    destinationSystem:cleanText(value.destinationSystem,'',140),
    destinationStation:cleanText(value.destinationStation,'',140),
  };
}

export async function mergeEvents(env, userId, events, excluded = []) {
  return (await mergeEventsWithResult(env,userId,events,excluded)).events;
}

export async function mergeEventsWithResult(env,userId,events,excluded=[],metadata={}) {
  const mode=activityStoreMode(env);
  if(mode==='freeze'||mode==='durable-readonly')throw new Error('activity_writes_frozen');
  if(mode==='durable'){
    const result=await durableActivityCall(env,userId,'merge',{events,excluded,metadata});
    // The authoritative write is already committed. A lost best-effort HUD
    // notification must not turn a durable success into ambiguous reporting.
    if(result.eventChanged){
      try{await touchHudSignal(env,HUD_SIGNAL_MISSION_PROGRESS);}
      catch(error){console.error('Activity committed; HUD signal unavailable');}
    }
    return result;
  }
  const key=EVENTS_PREFIX+userId;
  const previous=await env.DAILY_ORDERS.get(key,{type:'json'});
  const {state,result}=await reconcileActivityState(previous,events,excluded,metadata);
  if(result.changed){
    await env.DAILY_ORDERS.put(key,JSON.stringify(state));
    if(result.eventChanged)await touchHudSignal(env,HUD_SIGNAL_MISSION_PROGRESS);
  }
  return result;
}

// No I/O except deterministic hashes. Both backends execute exactly the same
// reconciliation rules, including historical duplicate repair and retention.
export async function reconcileActivityState(previous,events,excluded=[],metadata={}) {
  return reconcileActivityCore(previous,events,excluded,metadata,null);
}

// Dormant BGS candidate: same authoritative reconciliation, with a projection
// callback before the rolling retention cut. No website route or live storage
// caller uses this entry point. The normal state and result remain unchanged.
export async function reconcileActivityBeforeRetention(previous,events,excluded,metadata,project) {
  if(typeof project!=='function')throw new TypeError('activity_projection_required');
  return reconcileActivityCore(previous,events,excluded,metadata,project);
}
async function reconcileActivityCore(previous,events,excluded,metadata,project) {
  const existing=Array.isArray(previous?.events)?previous.events:[];
  const byId=new Map();
  // Collect retired identities only in the offline projection path. An event
  // falling out of the rolling window is NOT a retraction.
  const retirement=project?new Set():null;
  let eventChanged=false,added=0,updated=0,removed=0;

  for(const event of existing){
    const id=await eventId(event);
    if(retirement&&typeof event?.id==='string'&&/^[a-f0-9]{64}$/.test(event.id)&&event.id!==id)retirement.add(event.id);
    const normalized={...event,id};
    const prior=byId.get(id);
    if(prior){
      // Legacy Scout/CAPI mission entries may differ only in timestamp
      // formatting, station context or system address. Keep exactly one
      // record per completed MissionID, preferring Frontier confirmation.
      byId.set(id,prior.type==='market_sell'&&normalized.type==='market_sell'
        ? preferConfirmedTradeEvent(prior,normalized)
        : prior.type==='exploration_sale'&&normalized.type==='exploration_sale'
          ? preferConfirmedExplorationEvent(prior,normalized)
          : prior.type==='colonization_contribution'&&normalized.type==='colonization_contribution'
            ? preferConfirmedConstruction(prior,normalized)
            : prior.type==='mission_inf'&&normalized.type==='mission_inf'
              ? preferConfirmedMissionEvent(prior,normalized)
              : ['bounties_redeemed','combat_bonds_redeemed'].includes(prior.type)&&prior.type===normalized.type
                ? (confirmedActivity(prior)&&!confirmedActivity(normalized)?prior:normalized)
                : normalized);
      eventChanged=true;
      removed+=1;
    }else{
      byId.set(id,normalized);
    }
    if(event?.id!==id)eventChanged=true;
  }

  for(const event of Array.isArray(excluded)?excluded:[]){
    const id=await eventId(event);
    if(retirement)retirement.add(id);
    if(byId.delete(id)){
      eventChanged=true;
      removed+=1;
    }
  }

  for(const event of Array.isArray(events)?events:[]){
    const id=await eventId(event);
    const prior=byId.get(id);
    let next={...event,id};
    if(event?.type==='market_sell'&&prior?.type==='market_sell'){
      next={...preferConfirmedTradeEvent(prior,next),id};
    }
    if(prior?.type==='colonization_contribution'&&event?.type==='colonization_contribution'){
      next=preferConfirmedConstruction(prior,next);
    }
    if(prior?.type==='mission_inf'&&event?.type==='mission_inf'){
      next=preferConfirmedMissionEvent(prior,next);
    }
    if(prior?.type==='exploration_sale'&&event?.type==='exploration_sale'){
      next=preferConfirmedExplorationEvent(prior,next);
    }
    if(prior&&['bounties_redeemed','combat_bonds_redeemed'].includes(prior.type)&&prior.type===event?.type
      &&confirmedActivity(prior)&&!confirmedActivity(next))next=prior;
    if(!prior){
      byId.set(id,next);
      eventChanged=true;
      added+=1;
      continue;
    }
    // Preserve a review marker until the full occurrence set is evaluated.
    // A repeat of identical evidence must not clear an unresolved hold.
    if(prior.tradeReviewReason&&next.type==='market_sell'&&!next.tradeReviewReason)
      next={...next,tradeReviewReason:prior.tradeReviewReason};
    if(JSON.stringify(prior)!==JSON.stringify(next)){
      byId.set(id,next);
      eventChanged=true;
      updated+=1;
    }
  }

  const reviewed=reviewHistoricalTrades([...byId.values()]);
  if(reviewed.changed){eventChanged=true;removed+=reviewed.collapsed;}
  let projection;
  if(project){
    const acceptedIds=new Set(reviewed.events.map(e=>e.id));
    for(const id of byId.keys())if(!acceptedIds.has(id))retirement.add(id);
    for(const id of acceptedIds)retirement.delete(id);
    // Await only in this intentionally unused candidate entry point.
    // Projection failure does not change live reconciliation behavior.
    projection=await project(reviewed.events,[...retirement].sort(),existing);
  }
  const merged=reviewed.events
    .sort((a,b)=>String(a.timestamp).localeCompare(String(b.timestamp)))
    .slice(-1000);
  if(merged.length!==byId.size)eventChanged=true;

  const previousScoutActivity=normalizeStoredTime(previous?.lastScoutActivityAt);
  const requestedScoutActivity=normalizeStoredTime(metadata?.lastScoutActivityAt);
  const lastScoutActivityAt=[previousScoutActivity,requestedScoutActivity]
    .filter(Boolean)
    .sort()
    .at(-1)||null;
  const metadataChanged=lastScoutActivityAt!==previousScoutActivity;
  const changed=eventChanged||metadataChanged;

  const state={
    ...(previous&&typeof previous==='object'?previous:{}),
    version:3,
    events:merged,
    lastScoutActivityAt,
  };
  return {state,result:{
    events:merged,
    changed,
    eventChanged,
    added,
    updated,
    removed,
    lastScoutActivityAt,
  },...(project?{projection}:{})};
}

export async function getEvents(env, userId, {requireAvailable=false}={}) {
  const stored = await readActivityState(env,userId);
  if(requireAvailable&&stored!=null&&!Array.isArray(stored?.events))throw new Error('invalid_activity_state');
  // Read-side guard also protects a frozen or never-resynced owner.
  // No history or ledger is rewritten by this read.
  return reviewHistoricalTrades(Array.isArray(stored?.events)?stored.events:[]).events;
}

export async function getEventStoreMeta(env,userId){
  const stored=await readActivityState(env,userId);
  return{
    lastScoutActivityAt:normalizeStoredTime(stored?.lastScoutActivityAt),
    eventCount:Array.isArray(stored?.events)?stored.events.length:0,
  };
}

export async function mergeDiagnosticEvents(env,userId,rows){
  if(!storageReady(env) || !userId || !Array.isArray(rows) || !rows.length) return getDiagnosticEvents(env,userId);
  const key=DIAGNOSTICS_PREFIX + userId;
  const previous=await env.DAILY_ORDERS.get(key,{type:'json'});
  const existing=Array.isArray(previous?.events)?previous.events:[];
  const byKey=new Map();
  for(const row of [...existing,...rows]){
    const id=diagnosticEventKey(row);
    if(!id)continue;
    byKey.set(id,row);
  }
  const events=[...byKey.values()]
    .sort((a,b)=>String(a?.timestamp||'').localeCompare(String(b?.timestamp||'')))
    .slice(-MAX_DIAGNOSTIC_EVENTS);
  await env.DAILY_ORDERS.put(key,JSON.stringify({version:1,events,updatedAt:new Date().toISOString()}));
  return events;
}

export async function getDiagnosticEvents(env,userId){
  if(!storageReady(env) || !userId)return[];
  const stored=await env.DAILY_ORDERS.get(DIAGNOSTICS_PREFIX + userId,{type:'json'});
  return Array.isArray(stored?.events)?stored.events:[];
}

function diagnosticEventKey(row){
  const parts=[
    row?.timestamp,row?.event,row?.system,row?.station,row?.Faction,row?.FactionName,
    row?.AwardingFaction,row?.VictimFaction,row?.Message,row?.MusicTrack,row?.Result,row?.Status,
    row?.Reward,row?.Amount
  ];
  const key=parts.map(value=>String(value??'')).join('|');
  return key.replace(/\|/g,'')?key:'';
}

export function summarizeEvents(events) {
  const summary = {
    missionInf:0,bounties:0,combatBondsRedeemed:0,czBondAwards:0,
    tradeTonnage:0,tradeSales:0,tradeProfit:0,tradeEligibleProfit:0,tradeEligibleSales:0,tradeIneligibleSales:0,tradeProfitKnownSales:0,tradeProfitLegacySales:0,tradeProfitUnavailableSales:0,
    explorationSales:0,colonizationTons:0,colonizationContributions:0,
    colonizationSystemClaims:0,colonizationSystemClaimReleases:0
  };
  for (const event of events) {
    if (event.type === 'mission_inf') summary.missionInf += (event.effects||[]).reduce((n,x)=>n+(Number(x.infUnits)||0),0);
    if (event.type === 'bounties_redeemed') summary.bounties += Number(event.amount)||0;
    if (event.type === 'combat_bonds_redeemed') summary.combatBondsRedeemed += Number(event.amount)||0;
    if (event.type === 'cz_bond_awarded') summary.czBondAwards += Number(event.amount)||0;
    if (event.type === 'market_sell') {
      // Quarantined history is evidence only, not verified activity.
      if(event.tradeReviewReason)continue;
      summary.tradeTonnage += Number(event.count)||0;
      summary.tradeSales += Number(event.total)||0;
      if (event.profitKnown === true && Number.isFinite(Number(event.profit))) {
        summary.tradeProfit += Number(event.profit);
        summary.tradeProfitKnownSales += 1;
        if (event.bgsTradeEligible === true) {
          summary.tradeEligibleProfit += Number(event.profit);
          summary.tradeEligibleSales += 1;
        } else {
          summary.tradeIneligibleSales += 1;
        }
      } else if (event.profitKnown === false) {
        summary.tradeProfitUnavailableSales += 1;
      } else {
        summary.tradeProfitLegacySales += 1;
      }
    }
    if (event.type === 'exploration_sale') summary.explorationSales += Number(event.amount)||0;
    if (event.type === 'colonization_contribution') {
      summary.colonizationTons += Number(event.totalTons)||0;
      summary.colonizationContributions += 1;
    }
    if (event.type === 'colonization_system_claim') summary.colonizationSystemClaims += 1;
    if (event.type === 'colonization_system_claim_release') summary.colonizationSystemClaimReleases += 1;
  }
  return summary;
}

function diagnosticEvent(entry, system, station, stationType) {
  const out = {
    timestamp:cleanText(entry.timestamp, '', 40),
    event:cleanText(entry.event, '', 80),
    system:cleanText(system, '', 140),
    station:cleanText(station, '', 140),
    stationType:cleanText(stationType, '', 80),
    keys:Object.keys(entry).filter(key=>!['timestamp','event'].includes(key)).slice(0,24),
  };
  const safeKeys = [
    'Faction','FactionName','AwardingFaction','VictimFaction','Result','Status','Success',
    'Message','Message_Localised','From','From_Localised','Channel','MusicTrack','Reward',
    'Amount','Influence','Reputation','MissionID','War','Conflict','Combat',
    'Count','SellPrice','TotalSale','AvgPricePaid','Type','Type_Localised','MarketID'
  ];
  for (const key of safeKeys) {
    if (entry[key] === undefined || entry[key] === null) continue;
    const value = entry[key];
    if (typeof value === 'string') out[key] = value.slice(0,300);
    else if (typeof value === 'number' || typeof value === 'boolean') out[key] = value;
  }
  if (Array.isArray(entry.FactionEffects)) {
    out.factionEffects = entry.FactionEffects.slice(0,8).map(effect => {
      const faction = cleanText(effect?.Faction, 'Unknown faction', 120);
      const reputation = cleanText(effect?.Reputation, '', 16);
      const influence = (Array.isArray(effect?.Influence) ? effect.Influence : []).slice(0,8)
        .map(inf => `${cleanText(inf?.Influence, '', 16)}@${String(inf?.SystemAddress ?? '?')}`)
        .filter(Boolean).join(',');
      return [faction, reputation ? `REP ${reputation}` : '', influence ? `INF ${influence}` : ''].filter(Boolean).join(' | ');
    }).join(' ; ').slice(0,1200);
  }
  if (Array.isArray(entry.Factions)) {
    const isBoardFaction=entry.Factions.some(item=>item?.Name!==undefined || item?.MyReputation!==undefined || item?.Influence!==undefined);
    out.factions = entry.Factions.slice(0,20).map(item => {
      if(isBoardFaction){
        const faction=cleanText(item?.Name,'Unknown faction',120);
        const influence=journalPercent(item?.Influence);
        const reputation=journalReputation(item?.MyReputation);
        return [
          faction,
          influence!==null?`INF ${influence.toFixed(2)}%`:'',
          reputation!==null?`REP ${reputation.toFixed(2)}`:''
        ].filter(Boolean).join(' | ');
      }
      const faction = cleanText(item?.Faction, 'Unknown faction', 120);
      const amount = Number(item?.Amount)||0;
      return `${faction} | ${amount} Cr`;
    }).join(' ; ').slice(0,1800);
  }
  if (Array.isArray(entry.Contributions)) {
    out.contributions = entry.Contributions.slice(0,32).map(item => {
      const commodity=cleanText(item?.Name_Localised || item?.Name, 'Unknown commodity', 120);
      const amount=Math.max(0,Math.floor(Number(item?.Amount)||0));
      return `${commodity} | ${amount} t`;
    }).join(' ; ').slice(0,1600);
  }
  if (Array.isArray(entry.ResourcesRequired)) {
    out.resourcesRequired = entry.ResourcesRequired.slice(0,32).map(item => {
      const commodity=cleanText(item?.Name_Localised || item?.Name, 'Unknown commodity', 120);
      const required=Math.max(0,Math.floor(Number(item?.RequiredAmount)||0));
      const provided=Math.max(0,Math.floor(Number(item?.ProvidedAmount)||0));
      return `${commodity} | ${provided}/${required} t`;
    }).join(' ; ').slice(0,1800);
  }
  return out;
}

function tradeCommodityKey(value) {
  return norm(String(value || '').replace(/^\$|;$/g,''));
}

function addTradeProvenance(store, commodity, count, source) {
  const key = tradeCommodityKey(commodity);
  const qty = Math.max(0, Math.floor(Number(count)||0));
  if (!key || !qty) return;
  const lots = store.get(key) || [];
  const last = lots[lots.length - 1];
  if (last && last.source === source) last.count += qty;
  else lots.push({source,count:qty});
  store.set(key,lots);
}

function moveTradeProvenance(from, to, commodity, count) {
  const key = tradeCommodityKey(commodity);
  if (!key || !Number.isSafeInteger(count) || count <= 0 || count > 25000) return;
  const lots = from.get(key) || [];
  let remaining = count;
  while (remaining > 0 && lots.length) {
    const first = lots[0];
    const used = Math.min(remaining, Math.max(0, Number(first.count)||0));
    if (!used) { lots.shift(); continue; }
    addTradeProvenance(to, key, used, first.source || 'unknown');
    first.count -= used;
    remaining -= used;
    if (first.count <= 0) lots.shift();
  }
  if (remaining) addTradeProvenance(to, key, remaining, 'unknown');
  if (lots.length) from.set(key, lots); else from.delete(key);
}

function consumeTradeProvenance(store, commodity, count) {
  const key = tradeCommodityKey(commodity);
  let remaining = Math.max(0, Math.floor(Number(count)||0));
  if (!key || !remaining) return {source:'unknown',verified:false,covered:0,total:remaining};
  const lots = store.get(key) || [];
  const sources = new Set();
  let covered = 0;
  while (remaining > 0 && lots.length) {
    const lot = lots[0];
    const used = Math.min(remaining, Math.max(0,Number(lot.count)||0));
    if (used > 0) {
      sources.add(lot.source || 'unknown');
      covered += used;
      remaining -= used;
      lot.count -= used;
    }
    if (lot.count <= 0) lots.shift();
  }
  if (lots.length) store.set(key,lots); else store.delete(key);
  if (remaining > 0) sources.add('unknown');
  const source = sources.size === 1 ? [...sources][0] : sources.size ? 'mixed' : 'unknown';
  return {source,verified:remaining===0 && sources.size===1 && source!=='unknown',covered,total:Math.max(0,Number(count)||0)};
}

function isFleetCarrier(stationType, stationFaction) {
  return norm(stationType) === 'fleetcarrier' || norm(stationFaction) === 'fleetcarrier';
}

function baseEvent(entry, system, systemAddress, station, extra) {
  return {
    timestamp:cleanText(entry.timestamp, '', 40),
    sourceEvent:cleanText(entry.event, '', 60),
    system:cleanText(system, '', 140),
    systemAddress:systemAddress ?? null,
    station:cleanText(station, '', 140),
    ...extra,
  };
}

function missionCompletedId(event){
  if(event?.type!=='mission_inf'||event?.sourceEvent!=='MissionCompleted')return '';
  const raw=event?.missionId;
  if(typeof raw==='number'){
    return Number.isSafeInteger(raw)&&raw>0?String(raw):'';
  }
  if(typeof raw==='string'&&/^\d+$/.test(raw.trim())){
    const canonical=BigInt(raw.trim());
    return canonical>0n?canonical.toString():'';
  }
  return '';
}

function tradeSaleIdentity(event){
  // Normalize journal timestamps and station context from both Scout's live
  // callback and Frontier's CAPI journal, without merging distinct sale sizes.
  const stamp=normalizeJournalTime(event.timestamp)||String(event.timestamp||'');
  const addr=safeJournalInteger(event.systemAddress);
  return JSON.stringify([
    stamp,String(event.sourceEvent||'MarketSell'),addr,
    norm(event.station),tradeEventCommodityIdentity(event),
    Number(event.count)||0,Number(event.total)||0,Number(event.sellPrice)||0,
  ]);
}

// Group a historical sale by all occurrence fields except commodity text.
// An old display-only identity can be reconciled with the actual localized
// label on a unique, confirmed same-occurrence replay. Never globally infer
// a translation from price, ordinal or a coincident timestamp alone.
function historicalTradeKey(event){
  return JSON.stringify([normalizeJournalTime(event.timestamp)||String(event.timestamp||''),
    String(event.sourceEvent||'MarketSell'),safeJournalInteger(event.systemAddress),
    norm(event.system),norm(event.station),Number(event.count)||0,Number(event.total)||0,
    Number(event.sellPrice)||0,Number(event.saleOrdinal)||1]);
}

function reviewHistoricalTrades(events){
  const reviewed=events.slice();
  const groups=new Map();
  const drop=new Set();
  const ownReasons=new Set(['historical_trade_arithmetic_invalid','ambiguous_legacy_trade_identity']);
  const setReason=(i,reason)=>{
    const current=reviewed[i];
    if(current.tradeReviewReason===reason)return;
    if(current.tradeReviewReason&&!ownReasons.has(current.tradeReviewReason))return;
    if(reason)reviewed[i]={...current,tradeReviewReason:reason};
    else if(current.tradeReviewReason){
      const {tradeReviewReason,...rest}=current;
      reviewed[i]=rest;
    }
  };
  for(const [i,event] of reviewed.entries()){
    if(event?.type!=='market_sell')continue;
    if(!tradeStoredAmountsValid(event)){
      setReason(i,'historical_trade_arithmetic_invalid');
      continue;
    }
    setReason(i,null);
    const key=historicalTradeKey(event);
    const group=groups.get(key)||[];
    group.push(i);groups.set(key,group);
  }
  for(const group of groups.values()){
    const old=group.filter(i=>!tradeJournalCommodityCode(reviewed[i].commodityCode));
    const coded=group.filter(i=>tradeJournalCommodityCode(reviewed[i].commodityCode));
    if(!old.length||!coded.length)continue;
    // An exact display label is local evidence from the actual replay,
    // not a translation table. Require unique 1:1 confirmed evidence and
    // unchanged economics and station context. Otherwise preserve the rows
    // and withhold automatic credit until the history is reviewed.
    if(old.length===1&&coded.length===1){
      const a=reviewed[old[0]],b=reviewed[coded[0]];
      if(confirmedActivity(b)
        && norm(a.commodity)&&norm(a.commodity)===norm(b.commodity)
        && norm(a.stationFaction)===norm(b.stationFaction)
        && norm(a.stationType)===norm(b.stationType)
        && ['avgPricePaid','costBasis','profit','profitKnown'].every(k=>a[k]===b[k])){
        drop.add(old[0]);
        continue;
      }
    }
    for(const i of group)setReason(i,'ambiguous_legacy_trade_identity');
  }
  return {events:reviewed.filter((_,i)=>!drop.has(i)),
    changed:drop.size>0||reviewed.some((event,i)=>JSON.stringify(event)!==JSON.stringify(events[i])),
    collapsed:drop.size};
}

function confirmedActivity(event){
  return event?.provisional!==true&&event?.ingestSource!=='scout-realtime';
}

function preferConfirmedTradeEvent(prior,candidate){
  if(prior?.type!=='market_sell'||candidate?.type!=='market_sell')return candidate;
  const priorConfirmed=confirmedActivity(prior);
  const candidateConfirmed=confirmedActivity(candidate);
  // Always retain the confirmed journal's economics, market and context.
  // A Scout retry may supply only *missing* purchase provenance, never
  // override a known exclusion, a conflicting cost, or unknown economics.
  const authoritative=priorConfirmed&&!candidateConfirmed?prior:candidate;
  const other=authoritative===prior?candidate:prior;
  if(!confirmedActivity(authoritative))return authoritative;
  if(authoritative.bgsTradeEligible===true)return authoritative;
  const canEnrich=authoritative.tradeEligibilityReason==='purchase_provenance_unverified'
    && authoritative.tradeSourceVerified!==true
    && ['unknown','station_market'].includes(authoritative.tradeSource)
    && authoritative.blackMarket===false&&authoritative.stolenGoods===false
    && !isFleetCarrier(authoritative.stationType,authoritative.stationFaction)
    && authoritative.profitKnown===true&&Number(authoritative.avgPricePaid)>0
    && Number(authoritative.profit)>0
    && other.bgsTradeEligible===true&&other.tradeSourceVerified===true
    && other.tradeSource==='station_market'&&other.profitKnown===true
    && other.blackMarket!==true&&other.stolenGoods!==true
    && !isFleetCarrier(other.stationType,other.stationFaction)
    && ['avgPricePaid','costBasis','profit'].every(key=>Number(other[key])===Number(authoritative[key]));
  if(!canEnrich)return authoritative;
  return {...authoritative,tradeSource:'station_market',tradeSourceVerified:true,
    bgsTradeEligible:true,tradeEligibilityReason:'eligible'};
}

function explorationSaleIdentity(event){
  return JSON.stringify([
    normalizeJournalTime(event.timestamp)||String(event.timestamp||''),
    String(event.sourceEvent||''),safeJournalInteger(event.systemAddress),
    norm(event.station),Number(event.amount)||0,
  ]);
}
function preferConfirmedExplorationEvent(prior,candidate){
  if(prior?.type!=='exploration_sale'||candidate?.type!=='exploration_sale')return candidate;
  const priorConfirmed=prior.provisional!==true&&prior.ingestSource!=='scout-realtime';
  const candidateConfirmed=candidate.provisional!==true&&candidate.ingestSource!=='scout-realtime';
  if(priorConfirmed&&!candidateConfirmed)return prior;
  if(candidateConfirmed&&!priorConfirmed)return candidate;
  return candidate;
}

function preferConfirmedMissionEvent(prior,candidate){
  if(prior?.type!=='mission_inf'||candidate?.type!=='mission_inf')return candidate;
  // A later Scout retry must not overwrite the authoritative Frontier event.
  const priorConfirmed=prior.provisional!==true&&prior.ingestSource!=='scout-realtime';
  const candidateConfirmed=candidate.provisional!==true&&candidate.ingestSource!=='scout-realtime';
  if(priorConfirmed&&!candidateConfirmed)return prior;
  if(candidateConfirmed&&!priorConfirmed)return candidate;
  return candidate;
}

function constructionIdentity(event){
  return {
    timestamp:normalizeJournalTime(event.timestamp)||String(event.timestamp||''),
    sourceEvent:event.sourceEvent||'',type:event.type||'',
    systemAddress:safeJournalInteger(event.systemAddress),station:norm(event.station),
    marketId:String(event.marketId||''),totalTons:Number(event.totalTons)||0,
    contributions:(Array.isArray(event.contributions)?event.contributions:[])
      .map(item=>[norm(item.commodityCode||item.commodity),Number(item.amount)||0])
      .sort((a,b)=>a[0].localeCompare(b[0])||a[1]-b[1]),
  };
}
function preferConfirmedConstruction(prior,candidate){
  const confirmed=e=>e.provisional!==true&&e.ingestSource!=='scout-realtime';
  return confirmed(prior)&&!confirmed(candidate)?prior:candidate;
}
async function eventId(event) {
  const missionId=missionCompletedId(event);
  if(missionId){
    // MissionID identifies a single completed mission within this member's
    // own KV event store. Frontier journals use e.g. ...:13Z whereas Scout
    // normalizes the same timestamp to ...:13.000Z. Neither timestamp nor
    // local station context may split one completion into two INF credits.
    const encoded=new TextEncoder().encode(JSON.stringify({
      type:'mission_inf',sourceEvent:'MissionCompleted',missionId,
    }));
    const digest=await crypto.subtle.digest('SHA-256',encoded);
    return [...new Uint8Array(digest)].map(x=>x.toString(16).padStart(2,'0')).join('');
  }
  const stable = {
    timestamp:event.timestamp || '',
    sourceEvent:event.sourceEvent || '',
    type:event.type || '',
    systemAddress:event.systemAddress ?? null,
    station:event.station || '',
  };
  if (event.type === 'mission_inf') stable.missionId = event.missionId ?? null;
  if (event.type === 'market_sell') {
    // Canonicalize legacy Scout (.000Z) and Frontier (Z) timestamp formats,
    // numeric/string system addresses and case/space presentation.
    stable.timestamp=normalizeJournalTime(event.timestamp)||stable.timestamp;
    stable.systemAddress=safeJournalInteger(event.systemAddress);
    stable.station=norm(event.station);
    Object.assign(stable,{
      commodity:tradeEventCommodityIdentity(event),
      count:Number(event.count)||0,
      total:Number(event.total)||0,
      sellPrice:Number(event.sellPrice)||0,
      saleOrdinal:Number.isSafeInteger(Number(event.saleOrdinal))
        && Number(event.saleOrdinal)>0?Number(event.saleOrdinal):1,
    });
  }
  if (['colonization_system_claim','colonization_system_claim_release'].includes(event.type)) {
    delete stable.station;
  }
  if (event.type === 'colonization_depot') {
    delete stable.timestamp;
    delete stable.station;
    Object.assign(stable,{marketId:String(event.marketId||'')});
  }
  if (event.type === 'colonization_contribution') Object.assign(stable,constructionIdentity(event),{
    contributionOrdinal:Number.isSafeInteger(Number(event.contributionOrdinal))&&Number(event.contributionOrdinal)>0?Number(event.contributionOrdinal):1,
  });
  if (['bounties_redeemed','combat_bonds_redeemed','cz_bond_awarded','exploration_sale'].includes(event.type)) {
    stable.amount = Number(event.amount)||0;
  }
  if (event.type === 'bounties_redeemed' || event.type === 'combat_bonds_redeemed') {
    // Scout normalizes journal timestamps to .000Z, while Frontier's CAPI
    // journal often supplies Z. Both describe the same RedeemVoucher event.
    // Canonicalizing IDs also repairs legacy duplicated records on next sync.
    stable.timestamp=normalizeJournalTime(event.timestamp)||stable.timestamp;
    stable.systemAddress=safeJournalInteger(event.systemAddress);
    stable.station=norm(event.station);
  }
  if(event.type==='exploration_sale'){
    // Scout timestamps are ISO with .000Z; Frontier journal uses Z.
    // Identity must be independent of transport/source or presentation.
    stable.timestamp=normalizeJournalTime(event.timestamp)||stable.timestamp;
    stable.systemAddress=safeJournalInteger(event.systemAddress);
    stable.station=norm(event.station);
    stable.saleOrdinal=Number.isSafeInteger(Number(event.saleOrdinal))
      && Number(event.saleOrdinal)>0?Number(event.saleOrdinal):1;
  }
  if (event.type === 'cz_bond_awarded') {
    stable.awardingFaction = event.awardingFaction || '';
    stable.victimFaction = event.victimFaction || '';
  }
  const encoded = new TextEncoder().encode(JSON.stringify(stable));
  const digest = await crypto.subtle.digest('SHA-256', encoded);
  return [...new Uint8Array(digest)].map(x=>x.toString(16).padStart(2,'0')).join('');
}

async function seal(env, plaintext) {
  const key = await encryptionKey(env);
  const iv = new Uint8Array(12); crypto.getRandomValues(iv);
  const data = new TextEncoder().encode(String(plaintext));
  const encrypted = await crypto.subtle.encrypt({name:'AES-GCM',iv}, key, data);
  return bytesToBase64Url(iv) + '.' + bytesToBase64Url(new Uint8Array(encrypted));
}

async function unseal(env, sealed) {
  const [ivText,dataText] = String(sealed||'').split('.');
  if (!ivText || !dataText) throw new Error('frontier_token_missing');
  const key = await encryptionKey(env);
  const decrypted = await crypto.subtle.decrypt({name:'AES-GCM',iv:base64UrlToBytes(ivText)}, key, base64UrlToBytes(dataText));
  return new TextDecoder().decode(decrypted);
}

async function encryptionKey(env) {
  const secret = String(env.FRONTIER_TOKEN_SECRET || env.SESSION_SECRET || '');
  if (!secret) throw new Error('frontier_token_secret_missing');
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(secret));
  return crypto.subtle.importKey('raw', digest, {name:'AES-GCM'}, false, ['encrypt','decrypt']);
}

async function sha256Base64Url(value) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(value));
  return bytesToBase64Url(new Uint8Array(digest));
}
function randomBase64Url(length) { const bytes=new Uint8Array(length); crypto.getRandomValues(bytes); return bytesToBase64Url(bytes); }
function randomPkceVerifier(length) {
  const bytes=new Uint8Array(length);
  crypto.getRandomValues(bytes);
  let s='';
  for (const b of bytes) s+=String.fromCharCode(b);
  return btoa(s).replaceAll('+','-').replaceAll('/','_');
}
function bytesToBase64Url(bytes) { let s=''; for (const b of bytes) s+=String.fromCharCode(b); return btoa(s).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,''); }
function base64UrlToBytes(value) { const p=value.replaceAll('-','+').replaceAll('_','/')+'='.repeat((4-value.length%4)%4); const s=atob(p); const b=new Uint8Array(s.length); for(let i=0;i<s.length;i++)b[i]=s.charCodeAt(i); return b; }
function norm(value) { return String(value||'').trim().toLowerCase().replace(/\s+/g,' '); }
function cleanText(value, fallback, maxLength) { if(typeof value!=='string')return fallback; const s=value.trim(); return s?s.slice(0,maxLength):fallback; }
function storageReady(env) { return Boolean(env?.DAILY_ORDERS && typeof env.DAILY_ORDERS.get==='function' && typeof env.DAILY_ORDERS.put==='function'); }
export function privateHeaders() { return {'Cache-Control':'private, no-store, max-age=0',Pragma:'no-cache','X-Content-Type-Options':'nosniff',Vary:'Cookie'}; }
export function sameOrigin(request, marker='mongrel-frontier') { const origin=request.headers.get('Origin'); const expected=new URL(request.url).origin; return origin===expected && request.headers.get('X-Mongrels-Request')===marker; }
