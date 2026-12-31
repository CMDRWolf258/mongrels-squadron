import { frontierConfigured, getAccount, getEvents, privateHeaders, publicAccount, requireMember, summarizeEvents, syncCooldown } from '../../../lib/frontier.js';
import { dockMarketStatus } from '../../../lib/dock-markets.js';
import { json } from '../../../lib/auth.js';
import { activeOrderSystems, matchVerifiedActivity, readCurrentOrderCycle } from '../../../lib/order-activity.js';
import { buildRewardPreview, readRewardSettings } from '../../../lib/reward-rules.js';
import { activeColonizationSystems, readColonizationJobs } from '../../../lib/colonization-jobs.js';

export async function onRequestGet({request,env}) {
  const auth = await requireMember(request, env); if (auth.response) return auth.response;
  const configured = frontierConfigured(env);
  const account = configured ? await getAccount(env, auth.session.sub) : null;
  const events = account ? await getEvents(env, auth.session.sub) : [];
  const currentOrders = account ? await readCurrentOrderCycle(env) : null;
  const colonizationStore = account ? await readColonizationJobs(env) : {jobs:[]};
  const targetSystems = [...new Set([...activeOrderSystems(currentOrders),...activeColonizationSystems(colonizationStore)])];
  const matched = matchVerifiedActivity(events, currentOrders);
  const rewardSettings = account ? await readRewardSettings(env) : {settings:{}};
  const rewardPreview = buildRewardPreview(matched.orderTotals, rewardSettings.settings);
  return json({
    ok:true,
    configured,
    connected:Boolean(account),
    requiresReauthorization:Boolean(account?.autoSyncReauthRequired||(account?.reauthDueAt&&Date.parse(account.reauthDueAt)<=Date.now())),
    account:publicAccount(account),
    dockEquipment:account?await dockMarketStatus(env,auth.session.sub,account,'equipment'):null,
    dockMarkets:account?await dockMarketStatus(env,auth.session.sub,account):null,
    dockPublic:account?await dockMarketStatus(env,auth.session.sub,account,'public'):null,
    targetSystems,
    claimTrackingEnabled:true,
    summary:summarizeEvents(events),
    orderCycleId:matched.cycleId,
    verifiedOrders:rewardPreview,
    recentEvents:matched.events.slice(-20).reverse(),
    cooldown:account ? syncCooldown(account) : {ready:true,remainingSeconds:0,nextSyncAt:null},
    journalCoverage:account ? {reconciledDates:Array.isArray(account.reconciledJournalDates)?account.reconciledJournalDates:[]} : {reconciledDates:[]},
    requirements:configured ? [] : ['FRONTIER_CLIENT_ID'],
  }, {headers:privateHeaders()});
}
