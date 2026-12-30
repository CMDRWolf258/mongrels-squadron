import { ensureAccessToken, fetchJournal, getAccount, getEvents, mergeDiagnosticEvents, mergeEvents, parseJournal, privateHeaders, publicAccount, requireMember, sameOrigin, saveAccount, summarizeEvents, syncCooldown } from '../../../lib/frontier.js';
import { json } from '../../../lib/auth.js';
import { activeOrderSystems, matchVerifiedActivity, readCurrentOrderCycle } from '../../../lib/order-activity.js';
import { buildRewardPreview, readRewardSettings } from '../../../lib/reward-rules.js';
import { activeColonizationJobs, activeColonizationSystems, earliestColonizationStart, readColonizationJobs } from '../../../lib/colonization-jobs.js';
import { reconcileMemberFundedColonizationRewards } from '../../../lib/member-funded-colonization.js';
import { reconcileAutomaticRewardEntries } from '../../../lib/reward-engine-runtime.js';
import { syncAllColonizationJobsDiscord } from '../../../lib/colonization-discord.js';
import { loadRewardDiscordView, syncRewardDiscordBoard } from '../../../lib/reward-discord.js';
import { archivedRemovedOrders, listOrderPublications } from '../../../lib/order-history.js';
import { validatedConflictObservation } from '../../../lib/bgs-conflict-validation.js';

const HISTORICAL_LOOKBACK_DAYS = 3;
export const MISSION_ORIGIN_BACKFILL_VERSION = 1;
const MISSION_ORIGIN_BACKFILL_LOOKBACK_DAYS = 3;
const DIRECT_BGS_SNAPSHOTS_KEY = 'wolf-bgs-scout-snapshots-v1';
const MONGREL = 'Regiment of Imperial Mongrels';

export async function onRequestPost({request,env}) {
  const auth = await requireMember(request, env);
  if (auth.response) return auth.response;
  if (!sameOrigin(request)) return json({ok:false,error:'request_validation_failed'}, {status:403,headers:privateHeaders()});
  return syncFrontierAccount({
    request,
    env,
    userId:auth.session.sub,
    diagnostics:auth.session.access==='site_admin',
    respectCooldown:true,
    syncSource:'manual',
  });
}

export async function syncFrontierAccount({
  request,
  env,
  userId,
  diagnostics=false,
  respectCooldown=true,
  syncSource='manual',
}={}) {
  let account = await getAccount(env, userId);
  if (!account) return json({ok:false,error:'frontier_not_connected'}, {status:409,headers:privateHeaders()});
  if(syncSource!=='auto'&&account.autoSyncReauthRequired) return json({ok:false,error:'frontier_reauthorization_required'}, {status:401,headers:privateHeaders()});
  const previousSyncAt=account.lastSyncAt||null;

  const currentOrders = await readCurrentOrderCycle(env);
  const colonizationStore = await readColonizationJobs(env);
  const colonizationJobs = activeColonizationJobs(colonizationStore);
  const orderHistory=await listOrderPublications(env,{limit:250});
  const archivedOrders=archivedRemovedOrders(orderHistory,currentOrders?.orders);
  const archivedOrderSystems=archivedOrders.map(order=>String(order?.system||'').trim()).filter(Boolean);
  const targetSystems = [...new Set([
    ...activeOrderSystems(currentOrders),
    ...archivedOrderSystems,
    ...activeColonizationSystems(colonizationJobs),
  ])];
  const cooldown = syncCooldown(account);
  if (respectCooldown && !cooldown.ready) {
    return json({
      ok:false,
      error:'frontier_sync_cooldown',
      retryAfterSeconds:cooldown.remainingSeconds,
      nextSyncAt:cooldown.nextSyncAt,
      targetSystems,
      claimTrackingEnabled:true,
      cooldown,
      account:publicAccount(account),
    }, {status:429,headers:{...privateHeaders(),'Retry-After':String(cooldown.remainingSeconds)}});
  }

  try {
    let access = await ensureAccessToken(request, env, userId, account);
    account = access.account;

    let current = await fetchJournal(access.accessToken, env);
    if (current.response.status === 401 || current.response.status === 422) {
      access = await ensureAccessToken(request, env, userId, {...account,accessExpiresAt:'1970-01-01T00:00:00Z'});
      account = access.account;
      current = await fetchJournal(access.accessToken, env);
    }

    const currentStatus=current.response.status;
    if (![200,204,206].includes(currentStatus)) throw new Error('frontier_journal_' + currentStatus);
    let currentText='';
    if (currentStatus !== 204) {
      currentText=await current.response.text();
      if (currentText.trim()==='Journal unavailable') throw new Error('frontier_journal_unavailable');
    }

    const reconciled = new Set(Array.isArray(account.reconciledJournalDates) ? account.reconciledJournalDates : []);
    const backfillPending=(Number(account.missionOriginBackfillVersion)||0)<MISSION_ORIGIN_BACKFILL_VERSION;
    const backfillDates=backfillPending&&targetSystems.length
      ? missionOriginBackfillDates(new Date(),MISSION_ORIGIN_BACKFILL_LOOKBACK_DAYS)
      : [];
    const backfillRows=[];
    const backfillStatuses={};

    if(backfillDates.length){
      for(const date of backfillDates){
        const path='/' + date.replaceAll('-','/');
        const response=await fetchJournal(access.accessToken,env,path);
        const status=response.response.status;
        backfillStatuses[date]=status;
        let text='';
        if([200,206].includes(status)){
          text=await response.response.text();
          if(text.trim()==='Journal unavailable')text='';
        }else if(status!==204){
          console.warn('Mission-origin backfill journal request failed',date,status);
        }
        if(status===200||status===204)reconciled.add(date);
        if(text)backfillRows.push({date,text});
      }
    }

    const backfillSucceeded=backfillDates.length>0
      && backfillDates.every(date=>[200,204,206].includes(backfillStatuses[date]));

    const historicalDate = backfillPending ? null : nextHistoricalDate(currentOrders,reconciled,colonizationJobs);
    let historicalStatus=null;
    let historicalText='';

    if (historicalDate) {
      const path='/' + historicalDate.replaceAll('-','/');
      const historical=await fetchJournal(access.accessToken,env,path);
      historicalStatus=historical.response.status;
      if ([200,206].includes(historicalStatus)) {
        historicalText=await historical.response.text();
        if (historicalText.trim()==='Journal unavailable') historicalText='';
      } else if (historicalStatus !== 204) {
        console.warn('Historical Frontier journal request failed', historicalDate, historicalStatus);
      }
      if (historicalStatus===200 || historicalStatus===204) reconciled.add(historicalDate);
    }

    const yesterday=formatUtcDay(addUtcDays(utcDay(new Date()),-1));
    let parsed;
    if(backfillRows.length){
      parsed=parseJournal([...backfillRows.map(row=>row.text),currentText].filter(Boolean).join('\n'),targetSystems,{
        diagnostics:diagnostics,
        knownSystemAddresses:account.systemAddresses || {},
        knownMissionOrigins:account.missionOrigins || {},
      });
    }else if (historicalText && historicalDate === yesterday) {
      parsed=parseJournal([historicalText,currentText].filter(Boolean).join('\n'),targetSystems,{
        diagnostics:diagnostics,
        knownSystemAddresses:account.systemAddresses || {},
        knownMissionOrigins:account.missionOrigins || {},
      });
    } else {
      const historicalParsed=historicalText
        ? parseJournal(historicalText,targetSystems,{
            diagnostics:diagnostics,
            knownSystemAddresses:account.systemAddresses || {},
            knownMissionOrigins:account.missionOrigins || {},
          })
        : emptyParsed(targetSystems);
      const currentParsed=currentText
        ? parseJournal(currentText,targetSystems,{
            diagnostics:diagnostics,
            knownSystemAddresses:{...(account.systemAddresses||{}),...(historicalParsed.systemAddresses||{})},
            knownMissionOrigins:{...(account.missionOrigins||{}),...(historicalParsed.missionOrigins||{})},
          })
        : emptyParsed(targetSystems);
      parsed=mergeParsed(historicalParsed,currentParsed,targetSystems);
    }
    const merged = await mergeEvents(env, userId, parsed.events, parsed.excluded);
    const storedDiagnostics = diagnostics
      ? await mergeDiagnosticEvents(env,userId,parsed.diagnostics)
      : [];
    const matched = matchVerifiedActivity(merged, currentOrders);
    const rewardSettings = await readRewardSettings(env);
    const rewardPreview = buildRewardPreview(matched.orderTotals, rewardSettings.settings);

    const syncedAt=new Date().toISOString();
    account = {
      ...account,
      lastSyncAt:syncedAt,
      lastSyncSource:syncSource==='auto'?'auto':'manual',
      lastAutoSyncError:'',
      autoSyncReauthRequired:false,
      ...(syncSource==='auto'?{
        lastAutoSyncAt:syncedAt,
        lastAutoSyncAttemptAt:syncedAt,
      }:{}),
      lastJournalEventAt:parsed.lastEventAt || account.lastJournalEventAt,
      lastSystem:parsed.lastSystem || account.lastSystem,
      systemAddresses:{...(account.systemAddresses||{}),...(parsed.systemAddresses||{})},
      missionOrigins:pruneMissionOrigins({...(account.missionOrigins||{}),...(parsed.missionOrigins||{})}),
      ...(backfillSucceeded ? {
        missionOriginBackfillVersion:MISSION_ORIGIN_BACKFILL_VERSION,
        missionOriginBackfillAt:new Date().toISOString(),
      } : {}),
      reconciledJournalDates:[...reconciled].sort().slice(-14),
    };
    // A long journal fetch may span a disconnect, relink or dock renewal.
    // Do not restore a previous link or overwrite rotated credentials.
    const linked=await getAccount(env,userId);
    if(!linked||linked.authorizedAt!==account.authorizedAt||linked.commanderId!==account.commanderId)
      throw Error('frontier_account_changed');
    if(linked.accessToken!==account.accessToken){
      account={...account,accessToken:linked.accessToken,refreshToken:linked.refreshToken,
        accessExpiresAt:linked.accessExpiresAt,tokenType:linked.tokenType};
    }
    await saveAccount(env, userId, account);

    let frontierBoardRefresh=null;
    try{
      frontierBoardRefresh=await mergeFrontierBoardSnapshots(env,parsed.boardSnapshots,{commander:account.commander || 'Connected Mongrel'});
    }catch(error){
      console.error('Could not merge Frontier faction-board snapshots',error);
      frontierBoardRefresh={found:Array.isArray(parsed.boardSnapshots)?parsed.boardSnapshots.length:0,stored:0,error:'frontier_board_merge_failed'};
    }

    let memberFundedColonization=null;
    try{
      memberFundedColonization=await reconcileMemberFundedColonizationRewards(env);
    }catch(error){
      console.error('Could not reconcile member-funded Colonization rewards',error);
    }

    let automaticRewards=null;
    try{
      automaticRewards=await reconcileAutomaticRewardEntries(env,{actor:'Reward Engine · Frontier Sync'});
    }catch(error){
      console.error('Could not automatically issue verified rewards after Frontier sync',error);
    }

    let rewardDiscord=null;
    const rewardEntriesCreated=Number(automaticRewards?.created||0)+Number(memberFundedColonization?.created||0);
    if(rewardEntriesCreated>0){
      try{
        const rewardView=await loadRewardDiscordView(env);
        const adminUrl=new URL('/wolf-bgs/',request.url);
        adminUrl.hash='reward-engine';
        rewardDiscord=await syncRewardDiscordBoard(env,{
          view:rewardView,
          adminUrl:adminUrl.toString(),
          rewardsUrl:new URL('/rewards/',request.url).toString(),
          createMissing:false,
        });
      }catch(error){
        console.error('Verified rewards were issued but Rewards Discord refresh failed',error);
      }
    }

    const colonizationActivityChanged=hasNewColonizationActivity(parsed.events,{
      previousSyncAt,
      historicalReconciliation:Boolean(historicalText||backfillRows.length),
    });
    let colonizationDiscord=null;
    if(colonizationActivityChanged){
      try{
        colonizationDiscord=await syncAllColonizationJobsDiscord(env,{
          actor:'Mongrel Scout · Frontier Sync',
          controlUrl:colonizationControlUrlForRequest(request),
          createMissing:false,
        });
      }catch(error){
        console.error('Could not refresh tracked Colonization Job Discord messages after Frontier sync',error);
      }
    }

    return json({
      ok:true,
      partial:currentStatus===206 || historicalStatus===206 || Object.values(backfillStatuses).includes(206),
      targetSystems,
      claimTrackingEnabled:true,
      newEvents:parsed.events.length,
      storedEvents:merged.length,
      storedDiagnosticEvents:storedDiagnostics.length,
      summary:summarizeEvents(merged),
      orderCycleId:matched.cycleId,
      verifiedOrders:rewardPreview,
      frontierBoardRefresh,
      memberFundedColonization,
      automaticRewards,
      rewardDiscord,
      colonizationDiscord,
      colonizationDiscordRefreshTriggered:colonizationActivityChanged,
      recentEvents:matched.events.slice(-20).reverse(),
      diagnosticEvents:diagnostics ? parsed.diagnostics.slice(-500).reverse() : [],
      journalCoverage:{
        currentStatus,
        historicalDate,
        historicalStatus,
        missionOriginBackfill:{
          version:MISSION_ORIGIN_BACKFILL_VERSION,
          pending:backfillPending,
          applied:backfillSucceeded,
          dates:backfillDates,
          statuses:backfillStatuses,
        },
        reconciledDates:account.reconciledJournalDates,
      },
      cooldown:syncCooldown(account),
      account:publicAccount(account),
      message:currentStatus===204 && !historicalText && !backfillRows.length
        ? 'No current-day journal data is available from Frontier yet.'
        : undefined,
    }, {headers:privateHeaders()});
  } catch (error) {
    console.error('Frontier journal sync failed', error);
    const code=String(error?.message||'');
    const reauth=code.includes('reauthorization')||code==='frontier_journal_401';
    if(reauth){
      // Keep verification history, but don't advertise a revoked account as
      // usable. A concurrent reconnect must not be overwritten by this error.
      try{
        const latest=await getAccount(env,userId);
        if(latest&&latest.authorizedAt===account.authorizedAt&&latest.refreshToken===account.refreshToken){
          await saveAccount(env,userId,{...latest,autoSyncReauthRequired:true,lastAutoSyncError:'frontier_reauthorization_required'});
        }
      }catch(markError){console.error('Frontier reconnect state could not be saved',markError);}
    }
    return json({ok:false,error:reauth?'frontier_reauthorization_required':'frontier_sync_failed'}, {status:reauth?401:502,headers:privateHeaders()});
  }
}

function hasNewColonizationActivity(events,{previousSyncAt=null,historicalReconciliation=false}={}){
  const rows=(Array.isArray(events)?events:[]).filter(event=>['colonization_contribution','colonization_depot'].includes(event?.type));
  if(!rows.length)return false;
  if(historicalReconciliation)return true;
  const previous=Date.parse(previousSyncAt||'');
  if(!Number.isFinite(previous))return true;
  return rows.some(event=>{
    const when=Date.parse(event?.timestamp||'');
    return Number.isFinite(when)&&when>previous;
  });
}

function colonizationControlUrlForRequest(request){
  const url=new URL('/trading/',request.url);
  url.hash='colonization-jobs';
  return url.toString();
}

function emptyParsed(targetSystems) {
  return {
    events:[],excluded:[],diagnostics:[],boardSnapshots:[],lastEventAt:null,lastSystem:'',
    targetSystems:Array.isArray(targetSystems)?targetSystems:[],
    systemAddresses:{},
    missionOrigins:{},
  };
}

function mergeParsed(a,b,targetSystems) {
  return {
    events:[...(a?.events||[]),...(b?.events||[])],
    excluded:[...(a?.excluded||[]),...(b?.excluded||[])],
    diagnostics:[...(a?.diagnostics||[]),...(b?.diagnostics||[])],
    boardSnapshots:mergeBoardSnapshotLists(a?.boardSnapshots,b?.boardSnapshots),
    lastEventAt:[a?.lastEventAt,b?.lastEventAt].filter(Boolean).sort().at(-1)||null,
    lastSystem:b?.lastSystem||a?.lastSystem||'',
    targetSystems:Array.isArray(targetSystems)?targetSystems:[],
    systemAddresses:{...(a?.systemAddresses||{}),...(b?.systemAddresses||{})},
    missionOrigins:{...(a?.missionOrigins||{}),...(b?.missionOrigins||{})},
  };
}

async function mergeFrontierBoardSnapshots(env,snapshots,{commander='Connected Mongrel'}={}){
  const candidates=(Array.isArray(snapshots)?snapshots:[])
    .filter(snapshot=>Array.isArray(snapshot?.factions)&&snapshot.factions.some(row=>normLocal(row?.name)===normLocal(MONGREL)));
  if(!candidates.length)return{found:0,stored:0,systems:[]};
  const stored=await env.DAILY_ORDERS.get(DIRECT_BGS_SNAPSHOTS_KEY,{type:'json'}).catch(()=>null);
  const state=stored&&typeof stored==='object'
    ? {version:1,systems:stored.systems&&typeof stored.systems==='object'?stored.systems:{},conflictHistory:stored.conflictHistory&&typeof stored.conflictHistory==='object'?stored.conflictHistory:{}}
    : {version:1,systems:{},conflictHistory:{}};
  let changed=false,storedCount=0;
  const systems=[];
  for(const snapshot of candidates){
    const existing=findSnapshotBySystem(state.systems,snapshot.system);
    if(existing&&compareLocalTime(snapshot.updatedAt,existing.updatedAt)<0)continue;
    if(existing?.key&&existing.key!==snapshot.system)delete state.systems[existing.key];
    state.systems[snapshot.system]={
      ...snapshot,
      receivedAt:new Date().toISOString(),
      scoutLabel:commander,
      source:'Frontier CAPI Journal',
      sourceKind:'frontier-capi',
    };
    updateFrontierConflictHistory(state,snapshot);
    changed=true;storedCount+=1;systems.push(snapshot.system);
  }
  if(changed)await env.DAILY_ORDERS.put(DIRECT_BGS_SNAPSHOTS_KEY,JSON.stringify(state));
  return{found:candidates.length,stored:storedCount,systems};
}
function mergeBoardSnapshotLists(...lists){
  const map=new Map();
  for(const list of lists)for(const snapshot of Array.isArray(list)?list:[]){
    const key=normLocal(snapshot?.system);if(!key)continue;
    const current=map.get(key);
    if(!current||compareLocalTime(snapshot.updatedAt,current.updatedAt)>=0)map.set(key,snapshot);
  }
  return [...map.values()];
}
function findSnapshotBySystem(systems,name){
  const wanted=normLocal(name);
  for(const [key,value] of Object.entries(systems||{})){
    if(normLocal(value?.system || key)===wanted)return{key,...value};
  }
  return null;
}
function updateFrontierConflictHistory(state,snapshot){
  if(!state.conflictHistory||typeof state.conflictHistory!=='object')state.conflictHistory={};
  const observation=frontierConflictObservation(snapshot);
  const existing=state.conflictHistory[snapshot.system];
  if(!observation){if(existing)delete state.conflictHistory[snapshot.system];return;}
  const sameType=existing&&normLocal(existing.detail)===normLocal(observation.detail);
  if(!sameType||(observation.phase==='pending'&&existing?.lastPhase==='active')){
    state.conflictHistory[snapshot.system]={system:snapshot.system,detail:observation.detail,pendingSeenAt:observation.phase==='pending'?snapshot.updatedAt:null,activeSeenAt:observation.phase==='active'?snapshot.updatedAt:null,lastPhase:observation.phase,lastSeenAt:snapshot.updatedAt};
    return;
  }
  existing.lastPhase=observation.phase;
  existing.lastSeenAt=snapshot.updatedAt;
  if(observation.phase==='pending'&&!existing.pendingSeenAt)existing.pendingSeenAt=snapshot.updatedAt;
  if(observation.phase==='active'&&!existing.activeSeenAt)existing.activeSeenAt=snapshot.updatedAt;
}
function frontierConflictObservation(snapshot){
  return validatedConflictObservation(snapshot);
}

function compareLocalTime(a,b){const aa=Date.parse(a||'')||0,bb=Date.parse(b||'')||0;return aa-bb;}
function normLocal(value){return String(value||'').trim().toLowerCase().replace(/\s+/g,' ');}

function pruneMissionOrigins(value){
  const cutoff=Date.now()-(14*86400000);
  return Object.fromEntries(
    Object.entries(value&&typeof value==='object'?value:{})
      .filter(([,origin])=>{
        const when=Date.parse(origin?.completedAt||origin?.acceptedAt||'');
        return Number.isFinite(when)&&when>=cutoff;
      })
      .sort((a,b)=>String(b[1]?.acceptedAt||'').localeCompare(String(a[1]?.acceptedAt||'')))
      .slice(0,200)
  );
}

export function missionOriginBackfillDates(now=new Date(),lookbackDays=MISSION_ORIGIN_BACKFILL_LOOKBACK_DAYS){
  const today=utcDay(now);
  const days=Math.max(1,Math.min(7,Math.floor(Number(lookbackDays)||MISSION_ORIGIN_BACKFILL_LOOKBACK_DAYS)));
  const out=[];
  for(let offset=days;offset>=1;offset-=1)out.push(formatUtcDay(addUtcDays(today,-offset)));
  return out;
}

function nextHistoricalDate(currentOrders,reconciled,colonizationJobs=[]) {
  const today=utcDay(new Date());
  const orderStart=cycleStart(currentOrders);
  const colonizationStart=earliestColonizationStart(colonizationJobs);
  const startCandidates=[orderStart,colonizationStart].filter(Boolean).map(value=>new Date(value));
  const oldestAllowed=addUtcDays(today,-HISTORICAL_LOOKBACK_DAYS);
  const start=startCandidates.length?new Date(Math.min(...startCandidates.map(value=>value.getTime()))):oldestAllowed;
  const startDay=utcDay(start);
  if (startDay >= today) return null;

  const first=startDay < oldestAllowed ? oldestAllowed : startDay;
  const candidates=[];
  for(let day=addUtcDays(today,-1); day>=first; day=addUtcDays(day,-1)) {
    const key=formatUtcDay(day);
    if (!reconciled.has(key)) candidates.push(key);
  }
  return candidates[0] || null;
}

function cycleStart(current) {
  const values=[
    current?.cycleStartedAt,
    ...(Array.isArray(current?.orders)?current.orders.map(order=>order?.createdAt):[]),
    current?.updatedAt,
  ].map(value=>Date.parse(value||'')).filter(Number.isFinite);
  return values.length ? new Date(Math.min(...values)) : null;
}

function utcDay(value) {
  const d=value instanceof Date ? value : new Date(value);
  return new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth(),d.getUTCDate()));
}
function addUtcDays(value,days) {
  const d=new Date(value);
  d.setUTCDate(d.getUTCDate()+days);
  return d;
}
function formatUtcDay(value) {
  return value.toISOString().slice(0,10);
}

async function readStoredEvents(env,userId) {
  return getEvents(env,userId);
}
