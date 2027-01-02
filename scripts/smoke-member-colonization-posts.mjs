import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import { normalizeColonizationJob, readColonizationJobs, writeColonizationJobStatusOverride } from '../lib/colonization-jobs.js';
import { buildColonizationRewardDryRun } from '../lib/colonization-reward-dry-run.js';
import {
  appendRewardEntryWithResult,
  confirmMemberRewardPayment,
  listRewardEntries,
  markMemberRewardPaymentSent,
  markRewardEntriesPaid,
} from '../lib/reward-ledger.js';

class MemoryKv {
  constructor(){this.map=new Map();}
  async get(key,options={}){
    const value=this.map.get(key);
    if(value===undefined)return null;
    if(options?.type==='json')return typeof value==='string'?JSON.parse(value):value;
    return value;
  }
  async put(key,value){this.map.set(key,value);}
  async delete(key){this.map.delete(key);}
  async list({prefix='',limit=1000,cursor}={}){
    const names=[...this.map.keys()].filter(key=>key.startsWith(prefix)).sort();
    const keys=names.slice(0,limit).map(name=>({name}));
    return {keys,list_complete:true,cursor:''};
  }
}

const memberJob={...normalizeColonizationJob({
  id:'member-job',
  title:'Member funded build',
  system:'Test System',
  scope:'system',
  targetTons:5000,
  rewardBlockTons:1000,
  rewardBlockMillions:10,
  rewardBudgetMillions:50,
  fundingMode:'member',
  fundingApprovalStatus:'approved',
  postingOwnerId:'payer-user',
  postingCommander:'PayerCMDR',
  fundingPayerOwnerId:'payer-user',
  fundingPayerName:'PayerCMDR',
  startsAt:'2026-09-22T12:00:00.000Z',
  createdAt:'2026-09-22T12:00:00.000Z',
  createdBy:'Payer',
  updatedBy:'Payer',
}),revisionStartedAt:'2026-09-22T12:00:00.000Z',createdAt:'2026-09-22T12:00:00.000Z',updatedAt:'2026-09-22T12:00:00.000Z'};
assert.equal(memberJob.fundingMode,'member');
assert.equal(memberJob.fundingApprovalStatus,'approved');
assert.equal(memberJob.fundingPayerOwnerId,'payer-user');
memberJob.revisionStartedAt='2026-09-22T12:00:00.000Z';
memberJob.createdAt='2026-09-22T12:00:00.000Z';
memberJob.updatedAt='2026-09-22T12:00:00.000Z';
assert.equal(memberJob.rewardBudgetMillions,50);
const openEndedJob=normalizeColonizationJob({
  ...memberJob,
  id:'open-ended-job',
  targetTons:0,
  revision:1,
  createdAt:'2026-09-22T12:00:00.000Z',
});
assert.equal(openEndedJob.targetTons,0,'A blank/open-ended target must remain zero instead of defaulting to 10,000 t');
const uncappedJob=normalizeColonizationJob({
  ...memberJob,
  id:'uncapped-member-job',
  rewardBudgetMillions:0,
  revision:1,
  createdAt:'2026-09-22T12:00:00.000Z',
});
assert.equal(uncappedJob.rewardBudgetMillions,0,'Zero reward budget represents an uncapped pledge');
console.log('✓ Member-funded Colonization metadata preserves open-ended targets and uncapped pledges');

const memberHistory=[record({
  publicationId:'member-create',
  appliedAt:'2026-09-22T12:00:01.000Z',
  after:[memberJob],
})];
const memberDry=await buildColonizationRewardDryRun({
  accounts:[account('hauler-user','HaulerCMDR',[contribution('member-event','2026-09-22T12:20:00.000Z',1000)])],
  colonizationStore:{version:1,jobs:[memberJob]},
  historyRecords:memberHistory,
  ledgerEntries:[],
});
assert.equal(memberDry.obligations.length,1);
const memberObligation=memberDry.obligations[0];
assert.equal(memberObligation.fundingMode,'member');
assert.equal(memberObligation.fundingPayerOwnerId,'payer-user');
assert.equal(memberObligation.payerDisplayName,'PayerCMDR');
assert.equal(memberObligation.deltaCredits,10_000_000);
assert.deepEqual(memberObligation.blockers,['colonization_member_funded_payment_flow']);
assert.equal(memberObligation.readyForLive,false,'Member-funded debt must not enter the squad manual issue path');
console.log('✓ Member-funded verified work is separated from the squad issue queue');

const retroMemberJob={
  ...memberJob,
  id:'retro-member-job',
  startsAt:'2026-09-22T11:00:00.000Z',
  createdAt:'2026-09-22T12:00:00.000Z',
  revisionStartedAt:'2026-09-22T12:00:00.000Z',
  updatedAt:'2026-09-22T12:00:00.000Z',
};
const retroMemberDry=await buildColonizationRewardDryRun({
  accounts:[account('hauler-user','HaulerCMDR',[contribution('retro-member-event','2026-09-22T11:30:00.000Z',1000)])],
  colonizationStore:{version:1,jobs:[retroMemberJob]},
  historyRecords:[record({publicationId:'retro-member-create',appliedAt:'2026-09-22T12:00:01.000Z',after:[retroMemberJob]})],
  ledgerEntries:[],
});
assert.equal(retroMemberDry.obligations.length,1,'A backdated member-funded start should include verified hauling from before the post was created');
assert.equal(retroMemberDry.obligations[0].deltaCredits,10_000_000);
assert.equal(retroMemberDry.obligations[0].retroactiveStartCredit,true);
console.log('✓ Explicit backdated member-funded start can credit verified pre-post hauling');

const selfDry=await buildColonizationRewardDryRun({
  accounts:[account('payer-user','PayerCMDR',[contribution('self-event','2026-09-22T12:25:00.000Z',1000)])],
  colonizationStore:{version:1,jobs:[memberJob]},
  historyRecords:memberHistory,
  ledgerEntries:[],
});
assert.ok(selfDry.obligations[0].blockers.includes('colonization_self_funded_contributor'));
console.log('✓ A member cannot generate a payable reward to themself');

const pendingSquad={...memberJob,id:'pending-squad',fundingMode:'squad',fundingApprovalStatus:'pending',fundingPayerOwnerId:'',fundingPayerName:'Regiment of Imperial Mongrels'};
const pendingDry=await buildColonizationRewardDryRun({
  accounts:[account('hauler-user','HaulerCMDR',[contribution('pending-event','2026-09-22T12:30:00.000Z',1000)])],
  colonizationStore:{version:1,jobs:[pendingSquad]},
  historyRecords:[record({publicationId:'pending-create',appliedAt:'2026-09-22T12:00:01.000Z',after:[pendingSquad]})],
  ledgerEntries:[],
});
assert.equal(pendingDry.obligations.length,0,'Pending squad funding must not accrue retroactive reward entitlement');
console.log('✓ Squad-funded requests start reward eligibility only after approval');

const retroApprovedSquad={
  ...pendingSquad,
  revision:2,
  revisionStartedAt:'2026-09-22T12:40:00.000Z',
  fundingApprovalStatus:'approved',
  fundingApprovedAt:'2026-09-22T12:40:00.000Z',
  fundingApprovedBy:'Officer',
  updatedAt:'2026-09-22T12:40:00.000Z',
};
const retroApprovedHistory=[
  record({publicationId:'retro-pending-create',appliedAt:'2026-09-22T12:00:01.000Z',after:[pendingSquad]}),
  {
    ...record({publicationId:'retro-pending-approve',appliedAt:'2026-09-22T12:40:01.000Z',after:[retroApprovedSquad]}),
    action:'update',
    before:{version:1,jobs:[pendingSquad],updatedAt:'2026-09-22T12:40:01.000Z',updatedBy:'Officer'},
  },
];
const retroApprovedDry=await buildColonizationRewardDryRun({
  accounts:[account('hauler-user','HaulerCMDR',[contribution('retro-approved-event','2026-09-22T12:30:00.000Z',1000)])],
  colonizationStore:{version:1,jobs:[retroApprovedSquad]},
  historyRecords:retroApprovedHistory,
  ledgerEntries:[],
});
assert.equal(retroApprovedDry.summary.readyObligations,1,'Approval should honor the explicitly listed Reward Start boundary');
assert.equal(retroApprovedDry.obligations[0].deltaCredits,10_000_000);
assert.equal(retroApprovedDry.obligations[0].retroactiveStartCredit,true);
console.log('✓ Approved squad funding can honor verified hauling from an explicit pre-approval start time');

const approvedSquad={
  ...pendingSquad,
  revision:2,
  revisionStartedAt:'2026-09-22T12:40:00.000Z',
  fundingApprovalStatus:'approved',
  fundingApprovedAt:'2026-09-22T12:40:00.000Z',
  fundingApprovedBy:'Officer',
  updatedAt:'2026-09-22T12:40:00.000Z',
};
const approvedHistory=[
  record({publicationId:'pending-create',appliedAt:'2026-09-22T12:00:01.000Z',after:[pendingSquad]}),
  {
    ...record({publicationId:'pending-approve',appliedAt:'2026-09-22T12:40:01.000Z',after:[approvedSquad]}),
    action:'update',
    before:{version:1,jobs:[pendingSquad],updatedAt:'2026-09-22T12:40:01.000Z',updatedBy:'Officer'},
  },
];
const approvedDry=await buildColonizationRewardDryRun({
  accounts:[account('hauler-user','HaulerCMDR',[contribution('approved-event','2026-09-22T12:45:00.000Z',1000)])],
  colonizationStore:{version:1,jobs:[approvedSquad]},
  historyRecords:approvedHistory,
  ledgerEntries:[],
});
assert.equal(approvedDry.summary.readyObligations,1,'Post-approval hauling should enter the squad reward engine');
assert.equal(approvedDry.obligations[0].deltaCredits,10_000_000);
console.log('✓ Post-approval verified hauling becomes squad-reward eligible');

const env={DAILY_ORDERS:new MemoryKv()};
const created=await appendRewardEntryWithResult(env,{
  id:'member-ledger-1',
  ownerId:'hauler-user',
  displayName:'HaulerCMDR',
  kind:'colonization_job',
  amountCredits:10_000_000,
  reason:'Verified member-funded Colonization reward',
  sourceJobId:'member-job',
  fundingMode:'member',
  fundingApprovalStatus:'approved',
  payerOwnerId:'payer-user',
  payerDisplayName:'PayerCMDR',
  status:'owed',
});
assert.equal(created.created,true);
await assert.rejects(
  ()=>markRewardEntriesPaid(env,{ownerId:'hauler-user',entryIds:['member-ledger-1'],actor:'Site Admin'}),
  /member_funded_reward_requires_payer_flow/,
  'Site-admin squad payout flow must not settle member-funded debt',
);
const sent=await markMemberRewardPaymentSent(env,{
  payerOwnerId:'payer-user',
  ownerId:'hauler-user',
  entryId:'member-ledger-1',
  actor:'PayerCMDR',
});
assert.equal(sent.status,'payment_sent');
assert.ok(sent.paymentSentAt);
const paid=await confirmMemberRewardPayment(env,{
  ownerId:'hauler-user',
  entryId:'member-ledger-1',
  actor:'HaulerCMDR',
});
assert.equal(paid.status,'paid');
assert.ok(paid.paymentConfirmedAt);
const ledger=await listRewardEntries(env,'hauler-user');
assert.equal(ledger[0].status,'paid');
console.log('✓ Member-funded settlement follows OWED → PAYMENT SENT → PAID');

const statusEnv={DAILY_ORDERS:new MemoryKv()};
await statusEnv.DAILY_ORDERS.put('colonization-jobs-v1',JSON.stringify({
  version:1,
  jobs:[{...memberJob,status:'active',endsAt:null}],
  updatedAt:'2026-09-22T13:00:00.000Z',
  updatedBy:'Payer',
}));
await writeColonizationJobStatusOverride(statusEnv,{
  jobId:'member-job',
  status:'completed',
  endsAt:'2026-09-22T13:10:00.000Z',
  actor:'Payer',
  updatedAt:'2026-09-22T13:10:00.000Z',
});
const overlaidStore=await readColonizationJobs(statusEnv);
assert.equal(overlaidStore.jobs[0].status,'completed','Completed status override must win over a stale active job blob');
assert.equal(overlaidStore.jobs[0].endsAt,'2026-09-22T13:10:00.000Z');
console.log('✓ Completed Colonization status remains authoritative over a stale active store read');

const tradePage=readFileSync('trading/index.html','utf8');
assert.match(tradePage,/data-colonization-board/);
assert.match(tradePage,/Post Colonization Job/);
assert.match(tradePage,/value="member">Member funded/);
assert.match(tradePage,/value="squad">Request squad funding/);
assert.match(tradePage,/trading-colonization\.js\?v=10/);
assert.match(tradePage,/trading-colonization\.css\?v=4/);
assert.match(tradePage,/value="archived">Archived/,'Trader\'s Outpost must expose completed Colonization Jobs as an archive');
assert.match(tradePage,/Target Cargo \(t\)[\s\S]*placeholder="Optional · leave blank for open-ended"/,'Target cargo should be optional for open-ended jobs');
assert.doesNotMatch(tradePage,/data-colony-target[^>]*required/,'Target cargo must not be required');
assert.match(tradePage,/Maximum Pledge \(M Cr\)[\s\S]*Optional · leave blank for no cap/,'Maximum pledge should be optional');
assert.doesNotMatch(tradePage,/data-colony-budget[^>]*required/,'Maximum pledge must not be required');
assert.match(tradePage,/Reward Start Date \/ Time/);
assert.match(tradePage,/type="datetime-local" data-colony-start/);
assert.match(tradePage,/Backdate it to include recent hauling/);

assert.match(tradePage,/Reward verification requires a current Elite connection/);
assert.match(tradePage,/data-colony-frontier-connect/);
assert.match(tradePage,/data-colony-frontier-sync/);

const colonyUi=readFileSync('js/trading-colonization.js','utf8');
assert.match(colonyUi,/data-colony-action="complete">Complete<\/button>/);
assert.match(colonyUi,/recentJobUpdates/,'Recent Colonization mutations must survive an immediately stale KV read');
assert.match(colonyUi,/event\.key!=='Enter'/,'Enter in a Colonization form field must not submit the job');
assert.match(colonyUi,/job\.canEditFunding/,'Funding inputs should use the server-provided safe-edit state');
assert.match(colonyUi,/OPEN-ENDED/,'Open-ended jobs should render without a fake percentage target');
assert.match(colonyUi,/\/api\/frontier\/status/,'Colonization board should check Elite connection state');
assert.match(colonyUi,/\/api\/frontier\/sync/,'Colonization board should offer direct Sync Activity');
assert.match(colonyUi,/Manage Payments/,'Member-funded job owner should have a payment shortcut');
assert.match(colonyUi,/\/rewards\/#payments-i-owe/);
assert.match(colonyUi,/rewardBudgetUnlimited\?'No cap'/,'Uncapped funded jobs should display No cap');
assert.match(colonyUi,/No maximum pledge/,'Funding summary should explain uncapped reward liability');
assert.match(colonyUi,/toLocalInput/);
assert.match(colonyUi,/fromLocalInput/);
assert.match(colonyUi,/canEditStart/);
assert.match(colonyUi,/Reward credit from/);
assert.match(colonyUi,/intentional backdate/);
assert.match(colonyUi,/data-colony-link-site/,'Awaiting member jobs must expose a verified-site linking control');
assert.match(colonyUi,/action:'link-site'/,'Member site linking must use a dedicated API action');
assert.match(colonyUi,/Dock at the intended construction depot/,'Awaiting jobs must explain how to discover the site');
assert.match(colonyUi,/payload\?\.observedMarkets/,'Site choices must come from verified observed Frontier markets');
assert.match(colonyUi,/mode==='archived'/);
assert.match(colonyUi,/Job completed\. It is now in Archived/);
new Function(colonyUi);

const memberApi=readFileSync('functions/api/colonization-jobs/index.js','utf8');
assert.match(memberApi,/requireMember/);
assert.match(memberApi,/postingOwnerId:auth\.session\.sub/);
assert.match(memberApi,/fundingApprovalStatus:'pending'/);
assert.match(memberApi,/approve-funding/);
assert.match(memberApi,/not_colonization_job_owner/);
assert.match(memberApi,/fundingTermsLocked/,'Member API must lock reward edits after verified hauling or issued rewards');
assert.match(memberApi,/canEditFunding/,'Member API must expose whether reward terms are still safe to edit');
assert.match(memberApi,/canEditStart/,'Member API must expose whether reward start time can still be edited');
assert.match(memberApi,/normalizeRequestedStart/);
assert.match(memberApi,/colonization_start_time_locked/);
assert.match(memberApi,/colonization_start_time_requires_manager/);
assert.match(memberApi,/reconcileAfterJobChange/,'Saving a Colonization Job should reconcile already-stored verified evidence');
assert.match(memberApi,/reconcileAutomaticRewardEntries/);
assert.match(memberApi,/reconcileMemberFundedColonizationRewards/);
assert.doesNotMatch(memberApi,/colonization_target_required/,'Open-ended jobs must not require a target tonnage');
assert.doesNotMatch(memberApi,/colonization_reward_budget_required/,'Funded Colonization jobs must not require a maximum pledge');
assert.match(memberApi,/rewardBudgetUnlimited:unlimitedBudget/,'API should explicitly identify uncapped reward jobs');
assert.match(memberApi,/const validation=action==='status'\?'':validateJob\(next\)/,'Status-only changes must not be blocked by legacy reward-budget validation');
assert.match(memberApi,/marketId:body\?\.job\?\.scope==='market'\?'':undefined/,'Member specific-build posts must start unbound');
assert.match(memberApi,/action==='link-site'/,'Member API must support explicit verified-site linking');
assert.match(memberApi,/existing\.scope!=='market'/,'Only site-specific jobs may be linked');
assert.match(memberApi,/existing\.marketId&&!manager/,'Regular members must not relink an already-bound job');
assert.match(memberApi,/normSystem\(row\.system\)===normSystem\(existing\.system\)/,'Verified site must belong to the same system as the job');
assert.match(memberApi,/colonization_site_not_verified/,'Unverified MarketIDs must be rejected');
assert.match(memberApi,/observedMarkets:buildObservedMarkets\(memberRows\)/,'Member board must receive verified site choices');
assert.match(memberApi,/syncColonizationMutationDiscord/,'Member Colonization mutations must update Discord immediately');
assert.match(memberApi,/action:'create',[\s\S]*job,[\s\S]*actor/,'New member jobs must seed Colonization Discord immediately');
assert.match(memberApi,/action:action==='link-site'\?'create':'update'/,'Linking a site must immediately create or update the Discord card');
assert.match(memberApi,/endsAt:statusChanged\?\(requestedStatus==='active'\?null:/,'Editor status changes must create the same pause\/complete earning boundary');

const paymentsApi=readFileSync('functions/api/rewards/member-payments.js','utf8');
assert.match(paymentsApi,/mark-sent/);
assert.match(paymentsApi,/confirm-received/);

const rewardAdmin=readFileSync('functions/api/rewards/admin.js','utf8');
assert.match(rewardAdmin,/entry=>entry\?\.fundingMode!=='member'/,'Member-funded debt must be excluded from the squad payment console');

const memberReconciler=readFileSync('lib/member-funded-colonization.js','utf8');
assert.match(memberReconciler,/unlimitedBudget=budgetCredits<=0/,'Zero maximum pledge must allow verified rewards to continue accruing');
assert.match(memberReconciler,/unlimitedBudget[\s\S]*Number\.POSITIVE_INFINITY/,'Uncapped member-funded jobs must not be reduced to a zero award');

const frontierSync=readFileSync('functions/api/frontier/sync.js','utf8');
assert.match(frontierSync,/reconcileMemberFundedColonizationRewards/,'Verified Frontier sync must reconcile member-funded Colonization obligations');

const rewardsPage=readFileSync('rewards/index.html','utf8');
assert.match(rewardsPage,/Payments I Owe/);
assert.match(rewardsPage,/data-member-payment-list/);
assert.match(rewardsPage,/rewards\.js\?v=4/);
assert.match(rewardsPage,/rewards\.css\?v=4/);
const rewardsUi=readFileSync('js/rewards.js','utf8');
assert.match(rewardsUi,/Mark Payment Sent/);
assert.match(rewardsUi,/Confirm Received/);
assert.match(rewardsUi,/squadOwedCredits/);
const rewardPreview=readFileSync('js/reward-preview.js','utf8');
assert.match(rewardPreview,/memberPaymentSentCredits/);

console.log('\nAll member Colonization posting and funding smoke checks passed.');

function account(userId,commander,events){
  return {userId,account:{commander},events};
}
function contribution(id,timestamp,totalTons){
  return {
    id,
    type:'colonization_contribution',
    timestamp,
    system:'Test System',
    marketId:'',
    totalTons,
    contributions:[{commodity:'Titanium',commodityCode:'titanium',amount:totalTons}],
  };
}
function record({publicationId,appliedAt,after}){
  return {
    version:1,
    publicationId,
    state:'applied',
    action:'create',
    targetJobId:after?.[0]?.id||'',
    preparedAt:appliedAt,
    appliedAt,
    actor:'Test',
    legacyBaseline:false,
    beforeHash:'before-'+publicationId,
    afterHash:'after-'+publicationId,
    changes:{counts:{added:1,revised:0,removed:0,unchanged:0},material:true,rows:[]},
    before:{version:1,jobs:[],updatedAt:null,updatedBy:null},
    after:{version:1,jobs:after||[],updatedAt:appliedAt,updatedBy:'Test'},
  };
}
