// Validate the Exploration-only discovery-log depth picker and local save handler.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const html=fs.readFileSync(new URL('../downloads/mongrel-hud/controller.html',import.meta.url),'utf8');
const inline=html.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert.ok(inline);
new vm.Script(inline);
const section=html.slice(html.indexOf('<section id="explorationPanel"'),
                         html.indexOf('<h2>HUD NOTES</h2>'));
assert.match(section,/id="surveyorLogSettings"/);
assert.match(section,/id="surveyorLogLimit"/);
for(const value of ['5','10','15','all'])
  assert.ok(section.includes('<option value="'+value+'">'));
assert.equal((html.match(/id="surveyorLogLimit"/g)||[]).length,1);
assert.match(inline,/state\.discoveryLogLimit/);
const start=inline.indexOf('el("surveyorLogLimit").onchange=async function(){');
const end=inline.indexOf('el("overlayMaster").onclick=',start);
assert.ok(start>=0&&end>start);
const nodes={surveyorLogLimit:{value:'15'},surveyorLogNotice:{textContent:''}};
const apiCalls=[];
const scope={
  el(id){return nodes[id]??={value:'',textContent:''}},
  state:{discoveryLogLimit:'10'},
  async mutate(path,body){
    apiCalls.push({path,body});
    return {ok:true,discoveryLogLimit:body.limit};
  },
  setText(node,value){node.textContent=value},
  renderSurveyorControls(){throw Error('Only called on failed save')}
};
vm.createContext(scope);
vm.runInContext(inline.slice(start,end),scope);
await nodes.surveyorLogLimit.onchange();
assert.deepEqual(JSON.parse(JSON.stringify(apiCalls)),[{path:'/api/discovery-log-limit',body:{limit:'15'}}]);
assert.equal(scope.state.discoveryLogLimit,'15');
assert.match(nodes.surveyorLogNotice.textContent,/Showing 15 recent body discoveries/);
nodes.surveyorLogLimit.value='all';
await nodes.surveyorLogLimit.onchange();
assert.equal(scope.state.discoveryLogLimit,'all');
assert.match(nodes.surveyorLogNotice.textContent,/all recorded/);
console.log('Exploration log iPad setting, placement, save response and script parsing PASSED');


// Director settings and compact, escaped full system list are independent of log settings.
for(const id of ["directorMode","directorMappingCount","directorBioCount","directorBioSort","directorShowCompleted","directorFullList","directorListRows"])
  assert.ok(section.includes('id="'+id+'"'));
const directorStart=inline.indexOf("var directorSaving=false");
const directorEnd=inline.indexOf('var bioPreviewSystem = "";',directorStart);
assert.ok(directorStart>=0&&directorEnd>directorStart);
scope.escapeHtml=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
scope.dataSurveyScope=()=>({error:"Waiting"});
scope.mutate=async(path,body)=>{apiCalls.push({path,body});return {ok:true,targetDirectorSettings:body}};
const presentation=inline.slice(inline.indexOf("/* MONGREL_PRESENTATION_START */"),inline.indexOf("/* MONGREL_PRESENTATION_END */"));
vm.runInContext(presentation+"\n"+inline.slice(directorStart,directorEnd),scope);
const d={mappingTotal:2,mappingUnvalued:0,bioTotal:3,bioIncompleteTotal:2,mappingTargets:[
  {rank:1,name:"Test A 1",planetClass:"Water world",distanceLs:100,dssGainMin:100000,dssGainMax:120000,bioSignals:3},
  {rank:2,name:"Test A 2",planetClass:"Rocky body",distanceLs:200,dssGainMin:20000,dssGainMax:25000,bioSignals:null}],
  bioTargets:[{name:"Test A 1",signals:3,completed:0,remainingSignals:3,distanceLs:100,bioBaseMin:19010800,bioBaseMax:19010800,coverage:"partial",dssGainMin:100000,dssGainMax:120000},
  {name:"Test <A 3>",signals:5,completed:0,remainingSignals:5,distanceLs:20,coverage:"unknown"},
  {name:"Test A 4",signals:1,completed:1,remainingSignals:0,distanceLs:100,coverage:"complete",collectionComplete:true}]};
let htmlResult=scope.directorListHtml(d,scope.directorPrefs({bioSort:"signals"}),"Test","");
assert.match(htmlResult,/Water World/);assert.match(htmlResult,/Rocky Body/);
assert.match(htmlResult,/CARTOGRAPHIC TARGETS/);assert.match(htmlResult,/BIOLOGICAL TARGETS/);
assert.match(htmlResult,/3 BIO/);assert.match(htmlResult,/DSS \+100,000 – 120,000 Cr/);
assert.match(htmlResult,/&lt;A 3&gt;/);assert.doesNotMatch(htmlResult,/<A 3>/);
assert.ok(htmlResult.indexOf("&lt;A 3&gt;")<htmlResult.indexOf("~19,010,800"));
assert.doesNotMatch(htmlResult,/COLLECTED<\/b>/);
assert.match(scope.directorListHtml(d,scope.directorPrefs({showCompleted:true}),"Test","A 4"),/COLLECTED<\/b>/);
scope.el("directorMode").value="biology";scope.el("directorMappingCount").value="4";
scope.el("directorBioCount").value="5";scope.el("directorBioSort").value="distance";scope.el("directorShowCompleted").checked=true;
await scope.saveDirectorPreferences();
assert.equal(apiCalls.at(-1).path,"/api/target-director-settings");
assert.deepEqual(JSON.parse(JSON.stringify(scope.state.targetDirectorSettings)),{mode:"biology",mappingCount:4,bioCount:5,bioSort:"distance",showCompleted:true});
console.log("Director full list, independent counts, unknown values, escaping, priority modes and save PASSED");

