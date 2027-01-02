import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const code=fs.readFileSync('js/daily-orders-v2.js','utf8');
function node(){return {innerHTML:'',dataset:{},classList:{add(){},toggle(){}},children:[{}],
  querySelector(){return node()},querySelectorAll(){return []},append(){},addEventListener(){}}}
const ctx=vm.createContext({document:{querySelector(){return node()},createElement(){return node()}},
  window:{addEventListener(){}},location:{hash:"#daily-orders",search:"?order=test&cycle=published-1&rev=2"},URLSearchParams,Date,Intl,console,setTimeout(){},clearTimeout(){}});
const marker="  frontierSync?.addEventListener('click',syncFrontierActivity);";
assert.ok(code.includes(marker));
vm.runInContext(code.replace(marker,"  window.progressFixture=reportBlock; window.personalFixture=personalOrderEvidence; window.reviewFixture=manualComparison; window.clearReviewFixture=clearManualComparison; window.briefFixture=orderBrief; window.linkedFixture=linkedOrder;\n"+marker),ctx);
const block=ctx.window.progressFixture;
const order={id:'test',task:'Influence',reporting:{type:'inf',target:8}};
const current=new Date().toISOString();
function html(state,contribution,at=current,manual='no_sources'){
  return block(order,{squad:{score:0},viewer:{}},[],null,{contribution},{observedAt:at,manual:{state:manual},verified:{state}}).innerHTML;
}
assert.match(html('complete',7),/TRACKED 7 \/ 8 INF/);
assert.match(html('complete',7),/mc-progress-track/);
assert.match(html('complete',0),/TRACKED 0 \/ 8 INF/);
assert.match(html('complete',8),/TARGET MET/);
const degraded=html('partial',9);
assert.match(degraded,/RECORDED SUBTOTAL 9 \/ 8 INF/);
assert.match(degraded,/Incomplete source coverage/);
assert.doesNotMatch(degraded,/TARGET MET|mc-progress-track/);
assert.match(degraded,/MANUAL REPORTING/);
assert.match(html('unavailable',0),/PROGRESS UNAVAILABLE/);
assert.match(html('no_sources',0),/No linked Scout sources/);
assert.doesNotMatch(html('complete',8,new Date(Date.now()-601000).toISOString()),/TARGET MET|mc-progress-track/);
assert.doesNotMatch(html('complete',8,current,'unavailable'),/TARGET MET|mc-progress-track/);
assert.match(block(order,{},[],null,null,null).innerHTML,/PROGRESS UNAVAILABLE/);
console.log('Website progress card markup: complete, genuine zero, incomplete above target, no sources, unavailable, expired, manual reporting retained');

// Manual fallback evidence is deliberately advisory, current-work-cycle
// scoped, personal only, and entirely derived from already-loaded data.
const now=Date.now();
const personalOrder={...order,revision:3,workCycle:{cycleId:'work-1'}};
const personal={orderId:'test',sourceCycleId:'work-1',revision:3,type:'inf',unit:'INF',contribution:5,eventCount:7};
const event=(t,contribution=1,overrides={})=>({timestamp:new Date(t).toISOString(),orderMatches:[{...personal,contribution,...overrides}]});
const personalPayload={connected:true,orderCycleId:'published-1',verifiedOrders:[personal],recentEvents:[
    ...Array.from({length:8},(_,i)=>event(now-i*1000,1)),
    event(now-10,99,{sourceCycleId:'old'}),event(now-20,99,{revision:2}),
    event(now-30,99,{type:'trade',unit:'M Cr'}),event(now-40,99,{orderId:'other'}),
    event(now+10000,99),
]};
const evidence=(payload=personalPayload,readAt=now)=>ctx.window.personalFixture(personalOrder,'published-1',payload,readAt,now);
const own=evidence();
assert.equal(own.total.contribution,5);
assert.equal(own.recent.length,5);
assert.equal(own.recentMore,3);
assert.ok(own.recent.every(r=>r.contribution===1));
assert.equal(own.recent[0].timestamp,new Date(now).toISOString());
for(const bad of [
  {...personalPayload,connected:false},{...personalPayload,orderCycleId:'previous'},
  {...personalPayload,verifiedOrders:[{...personal,sourceCycleId:'old'}]},
  {...personalPayload,verifiedOrders:[{...personal,revision:2}]},
  {...personalPayload,verifiedOrders:[{...personal,orderId:'other'}]},
  {...personalPayload,verifiedOrders:[{...personal,unit:'M Cr'}]},
  {...personalPayload,verifiedOrders:[{...personal,type:'trade'}]},
  {...personalPayload,verifiedOrders:[{...personal,contribution:0}]},
  {...personalPayload,verifiedOrders:[personal,personal]},
])assert.equal(evidence(bad),null);
assert.equal(evidence(personalPayload,now-600001),null);
assert.equal(evidence(personalPayload,now+5001),null);
assert.equal(evidence(personalPayload,null),null);
const personalSummary={workCycleId:'work-1',revision:3,squad:{score:2},viewer:{score:2}};
const report={id:'m1',orderId:'test',workCycleId:'work-1',reportType:'inf',score:2,canEdit:true,canDelete:true};
const comparison=ctx.window.reviewFixture;
assert.equal(comparison(personalOrder,personalSummary,[report],own,'complete').manualTotal,2);
assert.equal(comparison(personalOrder,personalSummary,[report,{...report,id:'m2',workCycleId:'old',score:99}],own,'partial').manualTotal,2);
for(const reportRows of [[],[{...report,workCycleId:'old'}],[{...report,reportType:'trade'}],[{...report,orderId:'other'}],[{...report,score:0}]])
  assert.equal(comparison(personalOrder,personalSummary,reportRows,own,'complete'),null);
assert.equal(comparison(personalOrder,personalSummary,[report],own,'unavailable'),null);
assert.equal(comparison(personalOrder,{...personalSummary,workCycleId:'old'},[report],own,'complete'),null);
const qualified={observedAt:current,manual:{state:'complete'},verified:{state:'complete'}};
const reviewHtml=block(personalOrder,personalSummary,[report],personal,{contribution:5},qualified,own).innerHTML;
assert.match(reviewHtml,/TRACKED 7 \/ 8 INF/);
assert.match(reviewHtml,/Possible overlap · compare your records/);
assert.match(reviewHtml,/Manual records shown <b>2 INF<\/b>/);
assert.match(reviewHtml,/Scout verified <b>5 INF<\/b>/);
assert.match(reviewHtml,/These may be separate actions/);
assert.match(reviewHtml,/no contribution or reward was changed/);
assert.match(reviewHtml,/Showing 5 of 8 matches/);
assert.doesNotMatch(reviewHtml,/99 INF|confirmed duplicate|already counted/);
assert.doesNotMatch(block(personalOrder,personalSummary,[report],personal,{contribution:5},
  {...qualified,observedAt:new Date(now-601000).toISOString()},own).innerHTML,/Possible overlap/);
assert.match(block(personalOrder,personalSummary,[report],personal,{contribution:5},qualified,
  evidence({...personalPayload,recentEvents:[]})).innerHTML,/totals are not proof of overlap/);
let removed=false,reset=false;
const hint={textContent:'Possible overlap',classList:{remove(name){reset=name==='mc-manual-review-hint'}}};
ctx.window.clearReviewFixture({querySelector(sel){return sel==='.mc-manual-comparison'?{remove(){removed=true}}:hint;}});
assert.ok(removed&&reset&&hint.textContent==='Only report work Scout did not capture');
console.log('Manual review: exact personal cycle/revision/unit, bounded matching evidence, stale/ambiguous/zero suppression, no score change, no duplicate assertion, expiry cleanup');

// Authored restrictions must survive the structured presentation, including escaped input.
const brief=ctx.window.briefFixture({...order,system:'Synthetic System',task:'Support Mongrels until target',
  detail:'Stop after 8 INF. Avoid <unapproved> missions.'},0).innerHTML;
assert.match(brief,/Support Mongrels until target/);
assert.match(brief,/Stop after 8 INF. Avoid &lt;unapproved&gt; missions./);
assert.match(brief,/Copy system name Synthetic System/);
assert.doesNotMatch(brief,/<unapproved>/);
const linked=ctx.window.linkedFixture;
const exact={...order,revision:2};
assert.equal(linked({configured:true,cycleId:'published-1'},[exact]).order,exact);
assert.equal(linked({configured:true,cycleId:'published-1'},[{...exact,revision:3}]).order,null);
assert.equal(linked({configured:true,cycleId:'other'},[exact]).order,null);
assert.equal(linked({configured:true,cycleId:'published-1'},[exact,exact]).order,null);
assert.equal(linked({configured:false,cycleId:'published-1'},[exact]).order,null);
console.log('Order handoff: published task/detail preserved and escaped, explicit system copy, exact cycle/revision and unique ID');


// Startup must await the existing authorization owner, regardless of script
// load order. This also avoids duplicate initialization and focus churn.
function startup(memberHidden){
  const handlers=new Map(),timers=[];
  const member={hidden:memberHidden};
  const section={...node(),querySelector(sel){
    if(sel==='[data-orders-member]')return member;
    return node();
  }};
  vm.runInNewContext(code,{document:{querySelector(){return section}},
    window:{addEventListener(type,cb){handlers.set(type,cb)}},
    setTimeout(callback,delay){timers.push({callback,delay});return timers.length},
    clearTimeout(){},Date,Intl,console});
  return {handlers,timers};
}
const early=startup(true);
assert.equal(early.timers.length,0,'Do not read structured orders before authorization');
early.handlers.get('mongrels:orders-loaded')({detail:{authenticated:false}});
assert.equal(early.timers.length,0);
early.handlers.get('mongrels:orders-loaded')({detail:{authenticated:true}});
assert.equal(early.timers.length,1,'Authorized render signals the structured load');
assert.equal(startup(false).timers.length,1,'Late script initialization recovers a completed authorized render');
console.log('Order startup: authorization-first, late script recovery, no speculative request');
