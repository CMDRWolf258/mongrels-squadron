import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

// Run the production goal evaluator and briefing helper together without a DOM or network.
const scope = {};
runInNewContext(readFileSync('js/wolf-bgs-goals.js', 'utf8'), scope);
runInNewContext(readFileSync('js/wolf-bgs-briefing.js', 'utf8'), scope);
const evaluate = scope.WolfBgsBriefing.evaluate;
const base = {
  name:'NGC 2546 Sector UZ-G d10-16', influence:23, state:'Boom',
  activeStates:['Boom'], pendingStates:['Civil Liberty'], recoveringStates:[],
  control:'Regiment of Imperial Mongrels',
  boardComplete:true, boardMixedAge:false, dataCondition:'current',
  activeSnapshotSource:'scout', scoutSourceKind:'frontier-capi',
  activeSnapshotTime:'2026-12-12T20:00:00Z',
  sourceFetchedAt:'2026-12-12T22:00:00Z',
  securityDisplay:{label:'Medium Security'}, securitySource:'Frontier CAPI',
  securitySourceUpdated:'2026-12-12T20:00:00Z',
  settings:{targetMin:15,targetMax:30,desiredStates:['Boom','Civil Liberty'],avoidStates:['Bust'],priority:'normal'},
};
const fresh=evaluate({systems:[base],alerts:[]});
assert.equal(fresh.systems,1);
assert.equal(fresh.current,1);
assert.equal(fresh.incomplete,0);
assert.equal(fresh.flagged.length,1,'Boom/Civil Liberty opportunity is a review flag, not a strategy change');
assert.equal(fresh.rows[0].quality,'Current for configured cycle');
assert.equal(fresh.rows[0].source,'Frontier CAPI via Scout');
assert.equal(fresh.rows[0].observedAt,base.activeSnapshotTime);
assert.equal(fresh.rows[0].fetchedAt,base.sourceFetchedAt);
assert.ok(fresh.rows[0].issues.some(i=>/Relevant state reported/.test(i.title)));
assert.equal(fresh.rows[0].goal.verified,true);
assert.equal(fresh.rows[0].goal.items[0].status,'in-band');
assert.equal(fresh.newReports,0,'A first load does not establish a previous observation');
assert.equal(fresh.changedReports,0);

const urgent=evaluate({systems:[
  {...base,name:'Retreat',influence:3,pendingStates:['Retreat'],retreatPending:true,retreatRisk:true},
  {...base,name:'Conflict',activeConflict:true,conflict:true,mongrelConflict:false,activeStates:['War']},
  {...base,name:'Goal below',influence:11,activeStates:[]},
  {...base,name:'Incomplete',boardComplete:false,activeStates:[]},
  {...base,name:'Mixed',boardMixedAge:true,activeStates:[]},
  {...base,name:'Stale',dataCondition:'stale',activeStates:[]},
  {...base,name:'Unknown time',activeSnapshotTime:null,activeStates:[]},
]});
assert.equal(urgent.systems,7);
assert.equal(urgent.current,3);
assert.equal(urgent.incomplete,4);
assert.equal(urgent.flagged[0].name,'Retreat');
assert.match(urgent.rows.find(row=>row.name==='Conflict').issues[0].title,/participation not established/);
assert.ok(urgent.rows.find(row=>row.name==='Goal below').issues.some(item=>/Influence target/.test(item.title)));
assert.equal(urgent.rows.find(row=>row.name==='Incomplete').goal.items[0].status,'unverified');
assert.equal(urgent.rows.find(row=>row.name==='Mixed').goal.items[0].status,'unverified');
assert.equal(urgent.rows.find(row=>row.name==='Stale').goal.items[0].status,'unverified');
assert.equal(urgent.rows.find(row=>row.name==='Unknown time').quality,'Undated observation');
assert.equal(urgent.shown.length,6);
assert.equal(urgent.remainder.length,1);

const differences = new Map([
  ['new', {code:'newer-different',label:'Newer report',detail:'Different observed values'}],
  ['same', {code:'newer-same',label:'Newer report',detail:'Same values'}],
  ['fetch', {code:'retrieved',label:'Refetched',detail:'No new observation'}],
  ['ambiguous',{code:'same-time-conflict',label:'Same time conflict',detail:'Reported values differ'}],
]);
const compared=evaluate({systems:[
  {...base,name:'New',activeStates:[]},
  {...base,name:'Same',activeStates:[]},
  {...base,name:'Fetch',activeStates:[]},
  {...base,name:'Ambiguous',activeStates:[]},
],alerts:[{system:'New',family:'retreat'},{system:'New',family:'conflict',reviewedAt:'2026-12-12T21:00:00Z'}]},differences);
assert.equal(compared.newReports,2,'Newer same-value reports still count as new observations');
assert.equal(compared.changedReports,1,'A refetch must never be treated as changed values');
assert.equal(compared.ambiguousReports,1,'Same-time discrepancies are conflicts, not confirmed changes');
assert.equal(compared.refetches,1);
assert.equal(compared.alertCount,2);
assert.equal(compared.unreviewedAlerts,1);
assert.ok(compared.rows.find(row=>row.name==='New').issues.some(item=>/retained faction alert/.test(item.title)));
assert.equal(compared.rows.find(row=>row.name==='Fetch').comparison.code,'retrieved');
const earlier={...base,name:'Delta',influence:0,security:'Low',securitySource:'Scout',securitySourceUpdated:'2026-12-11T20:00:00Z',activeSnapshotTime:'2026-12-11T20:00:00Z'};
const later={...base,name:'Delta',influence:25,activeStates:['Civil Liberty'],security:'High',securitySource:'Scout',securitySourceUpdated:'2026-12-12T20:00:00Z'};
const prior=new Map([['delta',earlier]]);
const changes=new Map([['delta',{code:'newer-different',label:'Newer',detail:'Reported values differ'}]]);
const delta=evaluate({systems:[later],previousBoards:prior},changes).rows[0].changes;
assert.equal(delta.find(c=>c.label==='Influence').before,'0.00%');
assert.equal(delta.find(c=>c.label==='Influence').after,'25.00% (+25 pp)');
assert.equal(delta.find(c=>c.label==='Active states').after,'Civil Liberty');
assert.ok(delta.some(c=>c.label==='Security'));
for(const variant of [{...later,boardMixedAge:true},{...later,boardComplete:false},{...later,activeSnapshotSource:'manual'},{...later,activeSnapshotSource:'external'},{...later,activeSnapshotTime:earlier.activeSnapshotTime},{...later,activeSnapshotTime:null}]){
  assert.ok(!evaluate({systems:[variant],previousBoards:prior},changes).rows[0].changes.some(c=>c.label==='Influence'));
}
assert.equal(evaluate({systems:[later]},changes).rows[0].changes.length,0);
assert.ok(!evaluate({systems:[{...later,securitySource:'Other'}],previousBoards:prior},changes).rows[0].changes.some(c=>c.label==='Security'));
assert.equal(evaluate({},null).systems,0);
assert.equal(evaluate({systems:[{name:'Blank',boardComplete:false,settings:{}}]}).current,0);

const page=readFileSync('wolf-bgs/index.html','utf8');
const controller=readFileSync('js/wolf-bgs.js','utf8');
const client=readFileSync('js/wolf-bgs-briefing.js','utf8');
const css=readFileSync('css/wolf-bgs-briefing.css','utf8');
const docs=readFileSync('docs/phase-3b-bgs-intelligence.md','utf8');
assert.match(page,/data-wolf-private hidden/,'Briefing is inside the pre-existing authenticated shell');
assert.ok(page.indexOf('data-wolf-private hidden')<page.indexOf('data-bgs-briefing'));
assert.ok(page.indexOf('data-bgs-briefing')<page.indexOf('data-bgs-archive'));
const goalAt=page.search(/src="[^"]*\/wolf-bgs-goals\.js\?v=\d+"/);
const briefingAt=page.search(/src="[^"]*\/wolf-bgs-briefing\.js\?v=\d+"/);
const controllerAt=page.search(/src="[^"]*\/wolf-bgs\.js\?v=\d+"/);
assert.ok([goalAt,briefingAt,controllerAt].every(i=>i>=0),'Each versioned script must exist');
assert.ok(goalAt<briefingAt&&briefingAt<controllerAt,'Goal evaluator, briefing, then controller');
assert.match(page,/wolf-bgs-briefing\.css\?v=1/);
assert.match(controller,/alerts:payload\.alerts \|\| \[\], comparisons:boardComparisons/);
assert.match(controller,/trackBoardObservations\(payload\.systems, false\);[\s\S]*?dispatchBoardPayload\(\);/,'Manual write response must dispatch shared payload');
assert.match(controller,/trackBoardObservations\(payload\.systems, !resetUi\);[\s\S]*?dispatchBoardPayload\(\);/,'Normal GET response must dispatch shared payload');
assert.equal((controller.match(/new CustomEvent\('wolf-bgs-payload-updated'/g)||[]).length,1,'Both paths must use one event producer');
assert.match(controller,/previousBoards:briefingPreviousBoards, viewer:payload\.viewer/);
assert.match(client,/wolf-bgs-payload-updated/);
assert.doesNotMatch(client,/\bfetch\s*\(|XMLHttpRequest|localStorage|sessionStorage|indexedDB|setInterval|setTimeout|sendBeacon/i,'Briefing must have zero new network, storage and scheduling work');
assert.match(css,/@media\(max-width:600px\)/);
assert.match(docs,/Daily BGS Intelligence Briefing/);
console.log('Phase 3B daily briefing tests passed');
