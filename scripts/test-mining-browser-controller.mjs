import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
const html=readFileSync(new URL('../downloads/mongrel-hud/controller.html',import.meta.url),'utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)?.[1]||'';
for(const id of ['browseSystemInput','browseSystemSuggestions','browseCommodity','browseBody','browseSignal','browseRigs','browseResults','browseStatus','browseRefresh','browseNavNotice']){
  assert.match(html,new RegExp('id="'+id+'"'));
}
assert.match(html,/id="browseHealth"/);
assert.match(html,/id="browseHealthStatus"/);
assert.match(script,/\/api\/mining-browser\/health/);
assert.match(script,/Backup and write permissions were not verified/);
assert.match(script,/miningBrowser\.selected/);
assert.match(script,/\/api\/mining-browser\/catalog/);
assert.match(script,/\/api\/mining-browser\/system/);
assert.doesNotMatch(script.slice(script.indexOf('async function pickMiningSystem'),script.indexOf('async function loadMiningBrowserCatalog')),/\/api\/site-select|\/api\/location-select/);
const pick=(start,end)=>script.slice(script.indexOf(start),script.indexOf(end));
// Execute the actual embedded presentation catalog in each isolated renderer harness.
const presentationCode=pick('/* MONGREL_PRESENTATION_START */','/* MONGREL_PRESENTATION_END */');
assert.ok(presentationCode.includes('function mongrelDisplayLabel'));
function escapeHtml(value){return String(value).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));}
const elements=new Map();
function el(id){
  if(!elements.has(id))elements.set(id,{value:'',innerHTML:'',textContent:'',querySelectorAll(){return []}});
  return elements.get(id);
}
const context={
  miningBrowser:{selected:'123',systems:[{systemAddress:'123',systemName:'Icy Test'}],
    data:{deposits:[
      {id:'brom-6',body:'Icy Test A 2 a',commodity:'Bromellite',rigs:6,signal:1,latitude:12.3,longitude:44.2,storage:'shared'},
      {id:'gold-3',body:'Icy Test B 2 a',commodity:'Gold',rigs:3,signal:2,latitude:10,longitude:20,storage:'local_only',notes:'<img src=x onerror=alert(1)>'},
      {id:'brom-2',body:'Icy Test A 2 a',commodity:'Bromellite',rigs:2,signal:3,latitude:14,longitude:40,storage:'local_only'},
    ],centers:[
      {id:'center-4',body:'Icy Test C 1',signal:4,latitude:4,longitude:2,storage:'shared'},
    ]}},
  el,escapeHtml,escapeAttr:escapeHtml,
};
vm.createContext(context);
const selectionCode=pick('function browserMatches','function showMiningSuggestions');
vm.runInContext(selectionCode+'this.browserMatches=browserMatches;',context);
context.miningBrowser.systems=[{systemAddress:'123',systemName:'Icy Test'},{systemAddress:'888',systemName:'Old System One'},{systemAddress:'999',systemName:'Another System'}];
assert.equal(context.browserMatches('old sys').length,1);
assert.equal(context.browserMatches('sYsTeM').length,2);
assert.equal(context.browserMatches('888')[0].systemName,'Old System One');
assert.equal(context.browserMatches('UNKNOWN').length,0);
const resultCode=pick('function renderMiningBrowseResults','async function browseSelectedMiningSystem');
const optionCode=pick('function browseFilterOptions','function renderMiningBrowseResults');
vm.runInContext(presentationCode+optionCode+resultCode+'this.renderMiningBrowseResults=renderMiningBrowseResults;this.populateMiningSignalOptions=populateMiningSignalOptions;this.populateMiningFilters=populateMiningFilters;',context);
const run=(commodity='',body='',rig=0,signal='')=>{
  el('browseCommodity').value=commodity;el('browseBody').value=body;el('browseRigs').value=String(rig);el('browseSignal').value=String(signal);
  context.renderMiningBrowseResults();
  return {status:el('browseStatus').textContent,html:el('browseResults').innerHTML};
};
test('Combined commodity, body, minimum rig count are applied locally without any HTTP',()=>{
  const all=run();
  assert.match(all.status,/3 matching deposits/);
  assert.match(all.html,/CENTER ONLY/);
  assert.match(all.html,/LOCAL ONLY/);
  assert.match(all.html,/SHARE DEPOSIT WITH SQUAD/);
  assert.match(all.html,/data-browse-share="deposit"/);
  assert.match(script,/\/api\/mining-browser\/share/);
  assert.match(script,/Your local record will remain on this PC/);
  assert.doesNotMatch(all.html,/<img src=x/);
  const high=run('', '', 6);
  assert.match(high.status,/1 matching deposits/);
  assert.match(high.html,/Bromellite/);
  assert.doesNotMatch(high.html,/Gold/);
  const body=run('Bromellite','Icy Test A 2 a',3);
  assert.match(body.status,/1 matching deposits/);
  assert.doesNotMatch(body.html,/Signal #3/);
  const none=run('Gold','Icy Test A 2 a',0);
  assert.match(none.status,/0 matching deposits/);
});

test('Signal # is an exact local filter combined with body, commodity and minimum rigs',()=>{
  const body1=run('Bromellite','Icy Test A 2 a',0,'1');
  assert.match(body1.status,/1 matching deposits/);
  assert.match(body1.html,/6 rigs/);
  assert.doesNotMatch(body1.html,/Signal #3/);
  assert.doesNotMatch(body1.html,/Gold/);
  const byRig=run('Bromellite','Icy Test A 2 a',6,'3');
  assert.match(byRig.status,/0 matching deposits/);
  const signal3=run('Bromellite','Icy Test A 2 a',2,'3');
  assert.match(signal3.status,/1 matching deposits/);
  assert.match(signal3.html,/Signal #3/);
  const centerOnly=run('','','0','4');
  assert.match(centerOnly.status,/0 matching deposits · 1 center-only signals/);
  assert.match(centerOnly.html,/Signal #4/);
  const hideCenter=run('','','0','1');
  assert.doesNotMatch(hideCenter.html,/CENTER ONLY/);
  // No fetches or navigation requests are made by these filters.
  assert.doesNotMatch(pick('function renderMiningBrowseResults','var depositReviewBusy'),/await api\(/);
});

test('Signal options are numeric, scoped to chosen body and reset when unavailable',()=>{
  const rows=context.miningBrowser.data.deposits;
  rows.push({id:'more-13',body:'Icy Test A 2 a',commodity:'Gold',rigs:2,signal:13,storage:'local_only'});
  rows.push({id:'more-9',body:'Icy Test A 2 a',commodity:'Gold',rigs:2,signal:9,storage:'local_only'});
  try{
    el('browseBody').value='';
    el('browseSignal').value='';
    context.populateMiningSignalOptions();
    assert.match(el('browseSignal').innerHTML,/<option value="1">1<\/option>/);
    assert.ok(el('browseSignal').innerHTML.indexOf('value="9"')<el('browseSignal').innerHTML.indexOf('value="13"'));
    el('browseBody').value='Icy Test A 2 a';
    el('browseSignal').value='9';
    context.populateMiningSignalOptions();
    assert.equal(el('browseSignal').value,'9','keep a valid signal when body is unchanged');
    assert.doesNotMatch(el('browseSignal').innerHTML,/value="2"/,'omit other-body signals');
    el('browseBody').value='Icy Test B 2 a';
    context.populateMiningSignalOptions();
    assert.equal(el('browseSignal').value,'','clear an invalid signal when body changes');
    assert.match(el('browseSignal').innerHTML,/value="2"/);
    assert.doesNotMatch(el('browseSignal').innerHTML,/value="9"/);
    assert.match(script,/el\("browseBody"\)\.onchange=function\(\)\{populateMiningSignalOptions\(\);renderMiningBrowseResults\(\)\}/);
    assert.match(script,/el\("browseSignal"\)\.value=""/,'switching systems resets the filter');
  }finally{rows.pop();rows.pop();el('browseBody').value='';el('browseSignal').value='';run()}
});

test('result cards reveal deliberate Navigate controls for deposits and center-only signals',()=>{
  const all=run();
  assert.match(all.html,/data-browse-navigate="deposit"/);
  assert.match(all.html,/data-browse-navigate="center"/);
  assert.doesNotMatch(all.html,/data-browse-share="center"/,"Shared center must not be republished");
  assert.match(script,/Publish this saved/);
  assert.match(all.html,/NAVIGATE/);
  assert.match(all.html,/<details/);
  assert.match(all.html,/<summary>/);
  assert.doesNotMatch(all.html,/<img src=x/,'Source notes must remain HTML-escaped');
  assert.match(script,/\/api\/mining-browser\/navigate/);
  assert.doesNotMatch(pick('async function navigateMiningSearchResult','function populateMiningFilters'),/\/api\/site-select|\/api\/location-select/,
    'Browser Navigate must use the verified ID64+row-ID endpoint, not raw legacy selection');
});

test('Report Deposit is above the long saved-deposit and system-browser sections',()=>{
  const section=html.slice(html.indexOf('<section id="surfacePanel"'),html.indexOf('</section>',html.indexOf('<section id="surfacePanel"')));
  assert.ok(section.indexOf('<h2>REPORT DEPOSIT</h2>')<section.indexOf('<h2>DEPOSITS IN SELECTED LOCATION</h2>'));
  assert.ok(section.indexOf('<h2>REPORT DEPOSIT</h2>')<section.indexOf('<h2>MINING DATABASE · SYSTEM BROWSER</h2>'));
});

test('Saved deposits collapse by commodity and preserve expansion across refreshes',()=>{
  const node={innerHTML:'',querySelectorAll(){return []}};
  const scope={el(id){return id==='sites'?node:{value:'',classList:{add(){},remove(){}}}},
    escapeHtml,escapeAttr:escapeHtml,savedDepositScope:'',savedDepositOpen:{}};
  vm.createContext(scope);
  vm.runInContext(presentationCode+pick('function renderSavedDepositGroups','function browserMatches')+'this.renderSavedDepositGroups=renderSavedDepositGroups;',scope);
  const rows=[
    {id:'a',commodity:'Gold',rigs:3,latitude:12.3,longitude:42.4,signal:13},
    {id:'b',commodity:'Gold',rigs:4,latitude:12.4,longitude:42.5,signal:13},
    {id:'c',commodity:'Monazite & more',rigs:6,latitude:12.5,longitude:42.6,signal:13}
  ];
  scope.renderSavedDepositGroups(rows,13,{id:'a'},'sys|body|13');
  assert.match(node.innerHTML,/Gold · 2 deposits/);
  assert.match(node.innerHTML,/Monazite &amp; more · 1 deposit/);
  assert.match(node.innerHTML,/data-site="a"/);
  assert.match(node.innerHTML,/site-btn active/);
  assert.doesNotMatch(node.innerHTML,/data-deposit-group="Gold" open/);
  node.querySelectorAll=selector=>selector==='details[data-deposit-group]'?[{getAttribute:()=> 'Gold',open:true}]:[];
  scope.renderSavedDepositGroups(rows,13,{id:'a'},'sys|body|13');
  assert.match(node.innerHTML,/data-deposit-group="Gold" open/,'expanded Gold group should survive polling');
  scope.renderSavedDepositGroups(rows,13,{id:'a'},'sys|other-body|13');
  assert.doesNotMatch(node.innerHTML,/data-deposit-group="Gold" open/,'switching bodies starts collapsed');
});

test('saved system browser collapses individual deposits into commodity groups with accurate filtered counts',()=>{
  const all=run();
  assert.match(all.html,/data-browse-group="commodity:Bromellite"/);
  assert.match(all.html,/Bromellite · 2 deposits/);
  assert.match(all.html,/data-browse-group="commodity:Gold"/);
  assert.match(all.html,/Gold · 1 deposit/);
  assert.match(all.html,/data-browse-group="center-only"/);
  assert.match(all.html,/Centers without deposits · 1/);
  assert.doesNotMatch(all.html,/data-browse-group="commodity:Gold" open/);
  assert.match(all.html,/data-browse-item="deposit:gold-3"/);
  assert.match(all.html,/data-browse-share-id="gold-3"/);
  const only=run('Bromellite','',6);
  assert.match(only.html,/Bromellite · 1 deposit/);
  assert.doesNotMatch(only.html,/data-browse-group="commodity:Gold"/);
  assert.doesNotMatch(only.html,/data-browse-group="center-only"/);
  const none=run('Gold','Icy Test A 2 a',0);
  assert.doesNotMatch(none.html,/data-browse-group="commodity:/);
});

test('browser accordion and individual row stay expanded after refresh and reset for another system',()=>{
  const browser=el('browseResults'),query=browser.querySelectorAll;
  try{
    run();
    browser.querySelectorAll=selector=>selector==='details[data-browse-group]'?[
      {getAttribute:()=> 'commodity:Gold',open:true}
    ]:selector==='details[data-browse-item]'?[
      {getAttribute:()=> 'deposit:gold-3',open:true}
    ]:[];
    const same=run();
    assert.match(same.html,/data-browse-group="commodity:Gold" open/);
    assert.match(same.html,/data-browse-item="deposit:gold-3" open/);
    context.miningBrowser.selected='888';
    const switched=run();
    assert.doesNotMatch(switched.html,/data-browse-group="commodity:Gold" open/);
    assert.doesNotMatch(switched.html,/data-browse-item="deposit:gold-3" open/);
  } finally {
    browser.querySelectorAll=query;
    context.miningBrowser.selected='123';
    run();
  }
});

test('flagged local deposits show nearest distance, an explicit local-only confirmation, and no shared shortcut',()=>{
  const rows=context.miningBrowser.data.deposits;
  rows.push({id:'local-review',body:'Icy Test A 2 a',commodity:'Bromellite',rigs:4,
    signal:1,latitude:12.33,longitude:44.2,storage:'local_only',needsReview:true,
    nearestMatch:{id:'old-report',distanceM:423.4}});
  try{
    const all=run();
    assert.match(all.html,/Nearest matching saved deposit #old-report · 423 m away/);
    assert.match(all.html,/data-browse-review-id="local-review"/);
    assert.match(all.html,/CONFIRM SEPARATE DEPOSIT · LOCAL ONLY/);
    assert.match(script,/\/api\/mining-browser\/review/);
    assert.match(script,/decision:"confirm_distinct"/);
    assert.match(script,/Nothing will be shared or deleted/);
    assert.match(html,/id="reviewLastDeposit"/);
    assert.match(script,/\/api\/mining-browser\/catalog"\+\(force\?"\?refresh=1":localOnly\?"\?local=1"/);
    rows[rows.length-1].needsReview=false;
    rows[rows.length-1].reviewStatus="confirmed_distinct";
    const reviewed=run();
    assert.match(reviewed.html,/CONFIRMED SEPARATE · LOCAL ONLY/);
    assert.doesNotMatch(reviewed.html,/data-browse-review-id="local-review"/);
  }finally{rows.pop();run()}
});

test('new automatic archive reports show truthful status and cannot be submitted twice',()=>{
  const rows=context.miningBrowser.data.deposits;
  const row={id:'auto-report',body:'Icy Test A 2 a',commodity:'Gold',rigs:2,
    signal:1,latitude:12.3,longitude:44.2,storage:'local_only',archiveSyncState:'queued',needsReview:true};
  rows.push(row);
  try{
    assert.match(html,/id="miningAutoShare"/);assert.match(script,/SAVE & SHARE DEPOSIT/);
    assert.match(run().html,/SAVED LOCALLY · ARCHIVE QUEUED/);
    assert.doesNotMatch(run().html,/data-browse-share-id="auto-report"/);
    assert.doesNotMatch(run().html,/data-browse-review-id="auto-report"/);
    row.archiveSyncState='sending';
    assert.match(run().html,/SAVED LOCALLY · SUBMITTING/);
    row.archiveSyncState='uncertain';
    assert.match(run().html,/SAVED LOCALLY · VERIFY ARCHIVE/);
    assert.doesNotMatch(run().html,/data-browse-share-id="auto-report"/);
    row.archiveSyncState='acknowledged';row.sharedStatus='pending';
    assert.match(run().html,/SUBMITTED · AWAITING REVIEW/);
    row.sharedStatus='approved';
    assert.match(run().html,/SQUAD SHARED/);
  }finally{rows.pop();run()}
});

test('commodity headers escape untrusted names without changing report/sharing endpoints',()=>{
  const rows=context.miningBrowser.data.deposits;
  rows.push({id:'untrusted',body:'Icy Test A 2 a',commodity:'Rare <img src=x onerror=alert(1)>',rigs:2,signal:7,storage:'local_only'});
  try{
    const all=run();
    assert.match(all.html,/Rare &lt;img src=x onerror=alert\(1\)&gt; · 1 deposit/);
    assert.doesNotMatch(all.html,/<img src=x/);
    assert.match(all.html,/data-browse-share-id="untrusted"/);
    assert.match(all.html,/data-browse-navigate="deposit"/);
  } finally {rows.pop();run()}
});



test("Health check reports failure reason and does not imply writing or permission",async()=>{
  const calls=[];
  const healthScope={el,api:async(path)=>{calls.push(path);throw Object.assign(new Error("generic"),{code:"site_admin_required"})}};
  vm.createContext(healthScope);
  vm.runInContext(pick('el("browseHealth").onclick=','el("clearUnclaimedBounties").onclick='),healthScope);
  await el("browseHealth").onclick();
  assert.match(el("browseHealthStatus").textContent,/site administrator token/);
  assert.match(el("browseHealthStatus").textContent,/No writes attempted/);
  healthScope.api=async(path)=>{calls.push(path);return {ok:true,dbBound:true,legacyReady:true,multiSchemaReady:true,sharedOffSystemReady:true}};
  await el("browseHealth").onclick();
  assert.match(el("browseHealthStatus").textContent,/SCHEMA READY/);
  assert.match(el("browseHealthStatus").textContent,/Backup and write permissions were not verified/);
  assert.equal(el("browseHealth").disabled,false);
  assert.deepEqual(calls,["/api/mining-browser/health","/api/mining-browser/health"]);
});

test('All saved systems remain searchable and confirmed deposit navigation has persistent feedback',()=>{
  const systems=context.miningBrowser.systems;
  context.miningBrowser.systems=Array.from({length:45},(_,i)=>({systemAddress:String(i+1),systemName:'System '+(i+1)}));
  try{
    assert.equal(context.browserMatches('').length,45);
    assert.equal(context.browserMatches('System 45')[0].systemAddress,'45');
    const navButton=(id)=>({disabled:false,selected:false,pressed:null,
      getAttribute(k){return k==='data-browse-navigate'?'deposit':id},
      classList:{toggle(k,on){assert.equal(k,'active');this.owner.selected=on},owner:null},
      setAttribute(k,v){if(k==='aria-pressed')this.pressed=v}});
    const chosen=navButton('a'),other=navButton('b');
    chosen.classList.owner=chosen;other.classList.owner=other;
    const container=el('browseResults'),original=container.querySelectorAll;
    container.querySelectorAll=()=>[chosen,other];
    context.miningBrowser.navigation={systemAddress:context.miningBrowser.selected,depositId:'a'};
    try{
      vm.runInContext('syncMiningNavigationButtons()',context);
      assert.equal(chosen.pressed,'true');assert.equal(other.pressed,'false');
      assert.equal(chosen.selected,true);assert.equal(other.selected,false);
    }finally{container.querySelectorAll=original;context.miningBrowser.navigation=null}
  }finally{context.miningBrowser.systems=systems}
});

test('Ordinary polling does not replace unchanged deposit buttons',()=>{
  let writes=0,html='';
  const node={get innerHTML(){return html},set innerHTML(value){writes++;html=value},querySelectorAll(){return []}};
  const scope={el(){return node},escapeHtml,escapeAttr:escapeHtml,savedDepositScope:'',savedDepositOpen:{}};
  vm.createContext(scope);
  vm.runInContext(presentationCode+pick('function renderSavedDepositGroups','function browserMatches')+'this.renderSavedDepositGroups=renderSavedDepositGroups;',scope);
  const rows=[{id:'one',commodity:'Monazite',rigs:4,signal:3}];
  scope.renderSavedDepositGroups(rows,3,{id:'one'},'sys|body|3');
  scope.renderSavedDepositGroups(rows,3,{id:'one'},'sys|body|3');
  assert.equal(writes,1,'retain focused/hovered buttons across ordinary polls');
});

test('Portable backup control previews, cancels, and confirms exact file bytes through paired endpoints',async()=>{
  const controls=new Map(),requests=[];
  const node=id=>{if(!controls.has(id))controls.set(id,{value:'',textContent:'',hidden:false,disabled:false,className:'',click(){}});return controls.get(id)};
  const plan={ok:true,revision:'a'.repeat(64),addDeposits:2,addCenters:1,existingDeposits:1,existingCenters:1,
    backupOnlyDeposits:0,backupOnlyCenters:1,conflictingCenters:1,ignoredReceipts:2};
  const cfg={available:true,state:'protected',revision:'prior',deposits:1,centers:1,recoverableDeposits:0,recoverableCenters:1,problem:''};
  const file={size:256,name:'Mongrel-Mining-Recovery.json'};
  let nextResponse=plan, nextStatus=200;
  const sandbox={el:node,setText:(e,v)=>e.textContent=String(v),state:{miningRecovery:cfg},advancedControllerReachable:true,
    miningBrowser:{systems:[]},mutationQueue:Promise.resolve(),mutationEpoch:0,mutationPending:0,interactionUntil:0,
    holdRefresh(){},load:async()=>{},api:async()=>({systems:[]}),diagnosticText:d=>d.error||'request failed',
    fetch:async(path,opt)=>{requests.push([path,opt]);return {ok:nextStatus===200,status:nextStatus,json:async()=>nextResponse}},
  };
  vm.createContext(sandbox);
  vm.runInContext(pick('var miningRecoveryBusy=false','function render(){')+
    pick('el("miningRecoveryRestore").onclick=restoreMiningRecovery;','showControllerTab("hud");controllerReady=true;'),sandbox);
  sandbox.renderMiningRecovery();
  assert.equal(node('miningImportChoose').disabled,false);
  await sandbox.previewMiningImport(file);
  assert.equal(requests.length,1);assert.equal(requests[0][0],'/api/mining-recovery/import-preview');
  assert.equal(requests[0][1].body,file);
  assert.equal(requests[0][1].credentials,'same-origin');
  assert.equal(node('miningImportApply').hidden,false);
  assert.match(node('miningImportSummary').textContent,/Add 2 deposits and 1 center/);
  assert.match(node('miningImportSummary').textContent,/conflicting center/);
  assert.match(node('miningImportSummary').textContent,/will not be imported/);
  assert.match(node('miningRecoveryNotice').textContent,/Nothing has been imported/);
  node('miningImportCancel').onclick();
  assert.equal(node('miningImportPreview').hidden,true);
  assert.equal(requests.length,1);
  await sandbox.previewMiningImport(file);
  nextResponse={ok:true,importedDeposits:2,importedCenters:1,miningRecovery:{...cfg,deposits:3,centers:2}};
  await sandbox.applyMiningImport();
  assert.equal(requests.at(-1)[0],'/api/mining-recovery/import');
  assert.equal(requests.at(-1)[1].body,file);
  assert.equal(requests.at(-1)[1].headers['X-Mining-Recovery-Revision'],plan.revision);
  assert.match(node('miningRecoveryNotice').textContent,/Imported 2 deposits and 1 center locally.*No archive submissions/);
  assert.equal(node('miningImportPreview').hidden,true);assert.equal(sandbox.mutationPending,0);
  nextResponse=plan;await sandbox.previewMiningImport(file);
  nextStatus=400;nextResponse={ok:false,error:'mining_import_changed_preview_again'};
  await sandbox.applyMiningImport();
  assert.match(node('miningRecoveryNotice').textContent,/Preview the file again before retrying/);
  assert.equal(node('miningImportPreview').hidden,true);
  const calls=requests.length;
  await sandbox.previewMiningImport({size:32*1024*1024+1});
  assert.equal(requests.length,calls);
  sandbox.advancedControllerReachable=false;sandbox.renderMiningRecovery();
  assert.equal(node('miningImportChoose').disabled,true);
});

test('Personal sync controls require explicit consent, display last exchange and preserve separate sharing status',async()=>{
  const nodes=new Map(), el=id=>{if(!nodes.has(id))nodes.set(id,{textContent:"",hidden:false,disabled:false});return nodes.get(id)};
  const calls=[];let consent=false;
  const syncContext={el,setText:(e,t)=>{e.textContent=t},state:{personalMiningSync:{enabled:false,state:"off",pending:0,conflicts:0}},
    advancedControllerReachable:true,personalMiningBusy:false,confirm:()=>consent,load:async()=>{},
    mutate:async(path,body)=>{calls.push([path,body.action]);return {personalMiningSync:{enabled:body.action!=="disable",state:body.action==="disable"?"off":"syncing",commander:"Wolf258",pending:2,conflicts:0}}}};
  vm.createContext(syncContext);
  vm.runInContext(pick('function renderPersonalMiningSync','function miningImportCount'),syncContext);
  syncContext.renderPersonalMiningSync();
  assert.equal(el("personalMiningEnable").hidden,false);
  assert.equal(el("personalMiningDisable").hidden,true);
  await syncContext.controlPersonalMining("enable");assert.equal(calls.length,0);
  consent=true;await syncContext.controlPersonalMining("enable");
  assert.deepEqual(calls,[["/api/mining-personal-sync","enable"]]);
  assert.equal(el("personalMiningEnable").hidden,true);
  assert.match(el("personalMiningDetails").textContent,/2 awaiting upload/);
  syncContext.state.personalMiningSync={enabled:true,state:"review",commander:"Wolf258",pending:0,conflicts:1,lastSuccessAt:"2026-12-25T00:00:00Z"};
  syncContext.renderPersonalMiningSync();assert.match(el("personalMiningDetails").textContent,/1 differing locations retained locally/);
  await syncContext.controlPersonalMining("disable");assert.deepEqual(calls.at(-1),["/api/mining-personal-sync","disable"]);
  assert.equal(el("personalMiningEnable").hidden,false);
});

test('recognized lowercase commodity displays canonically while raw filter and row identity remain intact',()=>{
  const rows=context.miningBrowser.data.deposits;
  const row={id:'lowercase-test',body:'Icy Test A 1',commodity:'tritium',rigs:3,signal:9,storage:'local_only'};
  rows.push(row);
  try{
    const result=run('tritium');
    assert.match(result.status,/1 matching deposits/);
    assert.match(result.html,/Tritium · 1 deposit/);
    assert.match(result.html,/data-browse-group="commodity:tritium"/);
    assert.equal(row.commodity,'tritium');
  }finally{rows.pop();run()}
});

test("Personal and squadron filters are independent of system",()=>{
  el("browseRecordSource").value="personal";assert.match(run().status,/2 matching deposits/);
  el("browseRecordSource").value="squad";assert.match(run().status,/1 matching deposits/);
  el("browseRecordSource").value="";assert.match(run().status,/3 matching deposits/);
});


test('Latest deposit notices distinguish real squad receipts from queue, review and uncertain outcomes',()=>{
  const scope={};vm.createContext(scope);
  vm.runInContext(pick('function miningDepositPublishMessage','function render(){')+'this.notice=miningDepositPublishMessage;',scope);
  for(const [phase,share,enabled,message,success] of [
    ['acknowledged','approved',true,'SQUAD SHARED · PERSONAL COPY RETAINED',true],
    ['acknowledged','existing',true,'ALREADY SQUAD SHARED · PERSONAL COPY RETAINED',true],
    ['acknowledged','pending',true,'SUBMITTED TO SQUAD ARCHIVE · AWAITING REVIEW',false],
    ['acknowledged','duplicate_review',true,'SUBMITTED TO SQUAD ARCHIVE · DUPLICATE REVIEW',false],
    ['acknowledged',null,true,'ARCHIVE RESPONSE NEEDS REVIEW · PERSONAL COPY RETAINED',false],
    ['queued',null,true,'SAVED PERSONALLY · SQUAD SHARE QUEUED',false],
    ['queued',null,false,'SAVED PERSONALLY · SQUAD SHARING PAUSED',false],
    ['sending',null,false,'SAVED PERSONALLY · SUBMITTING TO SQUAD ARCHIVE',false],
    ['uncertain',null,true,'SAVED PERSONALLY · VERIFY ARCHIVE BEFORE RETRY',false]
  ]){
    const receipt=scope.notice(phase,share,enabled);
    assert.equal(receipt.message,message);
    assert.equal(receipt.success,success);
  }
  assert.match(script,/var receipt=miningDepositPublishMessage\(phase,share,autoShare\)/);
  assert.match(script,/notice.className="notice "\+\(receipt.success\?"success":"review"\)/);
});

test('Personal duplicate queue is read on demand and confirms only the selected local warning',async()=>{
  class Node {
    constructor(tag){this.tag=tag;this.children=[];this.textContent='';this.disabled=false;}
    append(...children){this.children.push(...children);}
    replaceChildren(...children){this.children=children;}
    querySelectorAll(tag){return this.children.flatMap(n=>[...(n.tag===tag?[n]:[]),...n.querySelectorAll(tag)]);}
    get text(){return [this.textContent,...this.children.map(n=>n.text)].join(' ');}
  }
  const nodes=new Map(),requests=[];let approved=false,consent=false;
  const localEl=id=>{if(!nodes.has(id))nodes.set(id,new Node('div'));return nodes.get(id);};
  const ctx={el:localEl,document:{createElement:tag=>new Node(tag)},setText:(n,s)=>n.textContent=s,
    mongrelDisplayLabel:(_k,v)=>v,confirm:()=>consent,
    api:async(path,body)=>{requests.push({path,body});if(body){approved=true;return {ok:true};}
      return {ok:true,localCount:approved?0:1,localReturned:approved?0:1,localReviews:approved?[]:[{
        id:22,systemName:'Other system',body:'A 1',signal:3,commodity:'Gold',rigs:4,latitude:0,longitude:0.001,
        notes:'<img onerror=alert(1)>',nearestMatch:{distanceM:120},existing:{id:21,latitude:0,longitude:0,rigs:8}
      }]};}};
  vm.runInNewContext(pick('var depositReviewBusy=false;','async function reviewMiningSearchResult')+'this.load=loadDepositReviewQueue;',ctx);
  assert.equal(requests.length,0);
  await ctx.load();
  const host=localEl('depositReviewRows');
  assert.match(host.text,/Other system/);assert.match(host.text,/Existing deposit/);assert.match(host.text,/Incoming deposit/);
  assert.match(host.text,/<img onerror=alert\(1\)>/);
  const button=host.querySelectorAll('button')[0];
  await button.onclick();assert.equal(requests.length,1);
  consent=true;await button.onclick();
  assert.equal(requests.length,3);
  assert.equal(requests[1].path,'/api/mining-browser/review');
  assert.equal(requests[1].body.id,'22');assert.equal(requests[1].body.decision,'confirm_distinct');
  assert.equal(requests[2].path,'/api/mining-browser/reviews');
  assert.match(localEl('depositReviewNotice').text,/No local duplicate warnings/);
  assert.match(html,/href="https:\/\/ten16-archive\.pages\.dev\/mining-review\.html"/);
});
