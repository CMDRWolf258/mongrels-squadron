// Profile layout, route selection and iPad touch controls without a browser.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const html=fs.readFileSync(new URL('../downloads/mongrel-hud/controller.html',import.meta.url),'utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert.ok(script,'Controller script exists');
new vm.Script(script); // Parse complete production controller JavaScript
const ids=['combatButton','surfaceButton','navigationButton','explorationButton','axButton','onfootButton','onfootPanel','footContext','footSystem','footBody','footPosition','footDanger','footAge',
  'explorationPanel','missionSystemChoices','tradeRouteChoices','tradeAllRoutes',
  'tradeCustomRoutes','clearUnclaimedBounties','browseSystemClear'];
for(const id of ids)assert.equal((html.match(new RegExp('id="'+id+'"','g'))||[]).length,1,id+' must exist once');
assert.match(script,/el\("explorationButton"\)\.classList\.toggle\("active",profile==="exploration"\)/);
assert.match(script,/el\("explorationPanel"\)\.classList\.toggle\("hidden",profile!=="exploration"\)/);
const exploration=html.slice(html.indexOf('<section id="explorationPanel"'),html.indexOf('<section id="combatPanel"'));
assert.match(exploration,/id="surveyorExpeditionCard"/);
assert.match(exploration,/id="surveyorBioCard"/);

// The overlay drawer is one collapsible control shared by all six profiles,
// positioned just below the profile selector. Both former overlay lists are
// inside it, while all persisted settings/IDs remain unique.
const profileIndex=html.indexOf('class="profiles"');
const drawerIndex=html.indexOf('id="overlayOptions"');
const navIndex=html.indexOf('<section id="navigationPanel"');
assert.ok(profileIndex>=0&&profileIndex<drawerIndex&&drawerIndex<navIndex,
  'Overlay Options remains near profile controls, before activity content');
const drawer=html.slice(drawerIndex,navIndex);
assert.match(drawer,/<summary class="overlay-options-button">/);
assert.match(drawer,/OVERLAY OPTIONS/);
assert.match(drawer,/<h2>LEGACY LAYOUT<\/h2>/);
assert.match(drawer,/<h2>ADVANCED OVERLAYS<\/h2>/);
assert.match(drawer,/<details id="legacyOverlayOptions"/);
assert.match(drawer,/<h2>LEGACY NAVIGATION OVERLAYS<\/h2>/);
assert.match(drawer,/data-panel-visible="navcourse"/);
assert.match(drawer,/data-panel-visible="surveyor_bio"/);
assert.match(drawer,/id="layoutReset"/);
assert.doesNotMatch(html,/<details class="overlay-options" id="overlayOptions" open/);
assert.equal((html.match(/id="overlayOptions"/g)||[]).length,1,
  'The same collapsed drawer should serve every profile');
for (const id of ['panelControls','overlayMaster','navcourse','carrierRouteSource','carrierRouteDestination']){
 const marker=id==='navcourse'?'data-panel-visible="navcourse"':'id="'+id+'"';
 assert.equal((html.split(marker).length-1),1,id+' remains unique');
}
// Keep ship plotting and Route Director together, followed by Fleet Carrier plotting.
const shipPlotIndex=html.indexOf('<h2>PLOT A ROUTE</h2>');
const carrierPlotIndex=html.indexOf('id="carrierRoutePlanner"');
const directorIndex=html.indexOf('id="routeDirectorCard"');
assert.ok(navIndex<shipPlotIndex&&shipPlotIndex<directorIndex&&directorIndex<carrierPlotIndex,
  'Route Director stays with ship plotting, and Fleet Carrier follows both');
const carrierFields=html.slice(carrierPlotIndex,html.indexOf('<h2>SCOUT NETWORK</h2>',carrierPlotIndex));
assert.match(carrierFields,/class="carrier-route-locations"/);
assert.match(carrierFields,/class="carrier-route-metrics"/);

const shipFields=html.slice(shipPlotIndex,directorIndex);
assert.match(shipFields,/class="ship-route-settings"/);
assert.match(shipFields,/class="ship-route-destination"/);
assert.doesNotMatch(shipFields,/class="route-plot"/,
  'Ship route form no longer inherits the narrow 100px grid');
assert.match(html,/\.ship-route-settings\{display:grid;grid-template-columns:repeat\(2,minmax\(0,1fr\)\)/);
assert.match(carrierFields,/id="carrierCopyNotice"/);
assert.match(script,/data-carrier-copy-index/);
assert.match(script,/action:"copy_to_pc",system:system/);
assert.match(carrierFields,/CARRIER JUMP PLAN · TRITIUM ESTIMATES/);

assert.doesNotMatch(carrierFields,/class="route-plot"/,
  'Fleet Carrier must never inherit the ship plotter narrow 100px column');
assert.match(html,/\.carrier-route-locations\{grid-template-columns:repeat\(2,minmax\(0,1fr\)\)\}/);
assert.match(html,/\.carrier-route-metrics\{grid-template-columns:repeat\(3,minmax\(0,1fr\)\)\}/);
assert.match(html,/@media\(max-width:520px\)\{\.carrier-route-locations,\.carrier-route-metrics\{grid-template-columns:1fr\}/);

const combat=html.slice(html.indexOf('<section id="combatPanel"'),html.indexOf('<section id="surfacePanel"'));
for(const title of ['FACTION ALERTS','LIVE TRADE PROFIT DIAGNOSTICS','DAILY ORDER CHANGES','SHIP CARGO','BOUNTIES'])
  assert.ok(combat.includes(title),title+' controls should be Combat-only');
assert.ok(!exploration.includes('SHIP CARGO'));
// Combat follows the operator's requested order. Notes stay a single shared
// card, after every profile's own content, with one editor and one save action.
const combatIds=['combatLoadoutCard','combatLoadoutIntelCard','combatCurrentTargetCard',
  'combatBountyCard','combatOwnShipCard','combatCargoCard','ravenCartPanel',
  'commoditySourcingPanel','combatTradeCard','combatFactionCard','combatOrdersCard'];
let last=-1;
for(const id of combatIds){
  const index=combat.indexOf('id="'+id+'"');
  assert.ok(index>last,id+' appears in requested visual and DOM order');last=index;
}
assert.ok(html.indexOf('id="hudNotesCard"')>html.indexOf('<section id="surfacePanel"'));
assert.equal((html.match(/id="hudNotes"/g)||[]).length,1);
assert.ok(combat.includes('LIVE TRADE PROFIT DIAGNOSTICS')&&combat.includes('id="combatTradeCard"'));
const taskIndex=html.indexOf('id="flightTaskNav"');
const sharedIndex=html.indexOf('id="flightSharedNav"');
assert.ok(profileIndex<taskIndex&&taskIndex<sharedIndex&&sharedIndex<drawerIndex);
for(const [group,targets] of Object.entries({
  Combat:['combatEngagement','combatShip','combatLogistics','combatSquadron','hudNotesCard'],
  Exploration:['explorationExpedition','explorationSystem','explorationDiscoveries','explorationSources','hudNotesCard'],
  Navigation:['routePlotCard','routeDirectorCard','carrierRoutePlanner','scoutNetworkCard','hudNotesCard'],
  Surface:['surfacePositionCard','miningLocationsCard','reportDepositCard','depositReviewCard','miningBrowserCard','hudNotesCard'],
  Onfoot:['footStatusCard','footEquipmentCard','footBackpackCard','footMissionsCard','hudNotesCard']
})){
 const start=html.indexOf('id="flightJumps'+group+'"');
 assert.ok(taskIndex<start&&start<sharedIndex);
 const chunk=html.slice(start,html.indexOf('</div>',start));
 assert.deepEqual([...chunk.matchAll(/data-profile-jump="([^"]+)"/g)].map(r=>r[1]),targets);
 for(const id of targets)assert.equal((html.match(new RegExp('id="'+id+'"','g'))||[]).length,1);
}
for(const id of ['personalBookmarksOptions','squadBookmarksOptions','coordinateNavigationOptions']){
 assert.ok(html.indexOf('id="'+id+'"')>html.indexOf('<section id="surfacePanel"'));
 assert.match(html.slice(sharedIndex,drawerIndex),new RegExp('data-profile-jump="'+id+'" aria-controls="'+id+'"'));
}
assert.match(html,/data-profile-jump="combatLogistics"/);
assert.match(html,/target\.scrollIntoView\(/);
assert.match(html,/\.profile-group-grid\{display:grid;grid-template-columns:repeat\(2,minmax\(0,1fr\)\)/);
assert.match(html,/@media\(max-width:740px\).*\.profile-group-grid\{grid-template-columns:minmax\(0,1fr\)\}/);
const explorationCards=['surveyorExpeditionCard','surveyorDirectorCard','surveyorBioCard','surveyorLogSettings','surveyorSourcesCard'];
last=-1;
for(const id of explorationCards){
  const index=exploration.indexOf('id="'+id+'"');
  assert.ok(index>last,id+' appears in live workflow order');last=index;
}
assert.ok(exploration.indexOf('id="directorFullList"')<exploration.indexOf('id="directorMode"'));
assert.match(exploration,/<details class="profile-fold"><summary>Adjust counted scans<\/summary>/);
assert.match(exploration,/<details class="profile-fold"><summary>Community charts · EDSM \/ Spansh<\/summary>/);
assert.match(exploration,/<details class="profile-fold"><summary>Legacy EDDiscovery link<\/summary>/);
assert.doesNotMatch(exploration,/<details[^>]+\sopen(?:\s|>)/);

assert.match(html,/class="mission-system-choices"/);
assert.match(html,/min-height:62px/);
assert.match(script,/missionChoices\.map/);
assert.match(script,/data-mission-system/);
assert.match(script,/el\("browseSystemClear"\)\.onclick=function\(\)/);
assert.match(script,/el\("browseSystemInput"\)\.value="";\s*showMiningSuggestions\(\)/);
assert.match(script,/window\.confirm\("Clear this PC/);
assert.match(script,/mutate\("\/api\/bounties\/clear"/);

const start=script.indexOf('function tradeSelection(){');
const end=script.indexOf('function showLayoutStatus(',start);
assert.ok(start>=0&&end>start);
const nodes={};
function el(id){return nodes[id]??={innerHTML:'',classList:{toggle(){}}};}
const escapeHtml=v=>String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const scope={state:{tradeRouteSelection:{mode:'custom',selectedIds:['r1']},
  siteFeed:{trade:{routes:[{id:'r1',title:'Chosen <Platinum>'},{id:'r2',title:'Ignored Gold'}]}}},
  el,escapeHtml,escapeAttr:escapeHtml,Set};
vm.createContext(scope);
vm.runInContext(script.slice(start,end)+'\nglobalThis.renderChoices=renderTradeRouteChoices;',scope);
scope.renderChoices();
assert.match(el('tradeRouteChoices').innerHTML,/Chosen &lt;Platinum&gt;/);
assert.doesNotMatch(el('tradeRouteChoices').innerHTML,/Chosen <Platinum>/);
assert.match(el('tradeRouteChoices').innerHTML,/data-trade-route="r1" checked/);
assert.match(el('tradeRouteChoices').innerHTML,/data-trade-route="r2"/);
assert.doesNotMatch(el('tradeRouteChoices').innerHTML,/data-trade-route="r2" checked/);
scope.state.tradeRouteSelection={mode:'all',selectedIds:[]};
scope.renderChoices();
assert.match(el('tradeRouteChoices').innerHTML,/data-trade-route="r2" checked disabled/);
console.log('HUD iPad refinements: profile scoping, touch selectors, route filtering, clear actions PASSED');

// Only the control cards are profile-specific. Overlay assignment remains universal.
assert.match(script,/\["ravenCartPanel","commoditySourcingPanel"\]\.forEach\(id=>el\(id\)\.classList\.toggle\("hidden",profile!=="combat"\)\)/);
assert.match(drawer,/data-panel-profile="colonization"/);
assert.match(drawer,/data-panel-visible="colonization"/);
assert.match(html,/id="ownShipObservation"/);

// Actual controller functions: capability detection, stable polling DOM,
// current profile and ten-window budget, escaped labels and exact writes.
const advancedNodes={};
function advancedEl(id){
  if(!advancedNodes[id]){
    let content="",writes=0;
    advancedNodes[id]={hidden:false,disabled:false,open:false,textContent:"",style:{},removeAttribute(){},
      get innerHTML(){return content},set innerHTML(value){content=value;writes++},
      get writes(){return writes},classList:{values:new Set(),toggle(k,v){if(v)this.values.add(k);else this.values.delete(k)},contains(k){return this.values.has(k)}},setAttribute(){},querySelector(){return advancedEl("axOverlayRow")},scrollIntoView(){this.scrolled=true},focus(){this.focused=true}};
  }return advancedNodes[id];
}
const advancedFixture={available:true,profile:"combat",count:10,limit:10,revision:"a".repeat(64),configured:true,
  rendererEnabled:true,rendererStatus:"running",studioBusy:false,legacyDisabled:true,
  groups:[{name:"Ship & combat",panels:[{key:"own",label:"Own Ship <safe>",visible:true,scale:1,mode:"intelligent"},{key:"targetLoadout",label:"Target Loadout",visible:false,scale:1.125,activitySupported:true,mode:"always"}]}]};
let calls=[];
const advScope={state:{profile:"combat",layout:{masterVisible:true}},el:advancedEl,
  setText:(node,v)=>node.textContent=v,escapeHtml,escapeAttr:escapeHtml,age:()=>"2m",
  mutate:async(path,body)=>{calls.push([path,body]);return {advancedLayout:{...advancedFixture,revision:"b".repeat(64),count:9}}},load:async()=>{}};
vm.createContext(advScope);
const labels=script.match(/\/\* MONGREL_PRESENTATION_START \*\/([\s\S]*?)\/\* MONGREL_PRESENTATION_END \*\//)?.[1];
assert.ok(labels,"Controller shared presentation labels");
vm.runInContext(labels,advScope);
const advStart=script.indexOf("var advancedShowAll="),advEnd=script.indexOf("function renderLayoutControls(",advStart);
vm.runInContext(script.slice(advStart,advEnd),advScope);
advScope.renderAdvancedLayout();
assert.equal(advancedEl("advancedOverlayCard").hidden,true);
assert.equal(advancedEl("legacyOverlayOptions").open,true);
advScope.state.advancedLayout=advancedFixture;advScope.renderAdvancedLayout();
assert.equal(advancedEl("advancedOverlayCard").hidden,false);
assert.equal(advancedEl("legacyOverlayOptions").open,false);
assert.equal(advancedEl("advancedCount").textContent,"10 / 10");
assert.match(advancedEl("advancedPanelRows").innerHTML,/Own Ship &lt;safe&gt;/);
assert.doesNotMatch(advancedEl("advancedPanelRows").innerHTML,/targetLoadout/);
const priorWrites=advancedEl("advancedPanelRows").writes;
advScope.renderAdvancedLayout();assert.equal(advancedEl("advancedPanelRows").writes,priorWrites);
advScope.advancedShowAll=true;advScope.renderAdvancedLayout();
assert.match(advancedEl("advancedPanelRows").innerHTML,/data-advanced-visible="targetLoadout"[^>]+disabled/);
assert.match(advancedEl("advancedPanelRows").innerHTML,/112.5%/);
assert.match(advancedEl("advancedPanelRows").innerHTML,/data-advanced-mode="targetLoadout"/);
assert.doesNotMatch(advancedEl("advancedPanelRows").innerHTML,/data-advanced-mode="own"/);
assert.match(advancedEl("advancedPanelRows").innerHTML,/value="always" selected/);
await advScope.updateAdvancedLayout("panel",{panel:"own",changes:{visible:false}});
assert.equal(calls.length,1);
assert.equal(calls[0][0],"/api/advanced-overlays");
assert.equal(calls[0][1].profile,"combat");assert.equal(calls[0][1].revision,"a".repeat(64));
assert.equal(calls[0][1].panel,"own");assert.equal(calls[0][1].changes.visible,false);
await advScope.updateAdvancedLayout("panel",{panel:"targetLoadout",changes:{mode:"intelligent"}});
assert.equal(calls.length,2);
assert.equal(calls[1][1].revision,"b".repeat(64));
assert.equal(calls[1][1].changes.mode,"intelligent");
advScope.state.profile="navigation";advScope.renderAdvancedLayout();
assert.equal(advancedEl("advancedRendererToggle").disabled,true);
await advScope.updateAdvancedLayout("panel",{panel:"own",changes:{visible:true}});assert.equal(calls.length,2);
advScope.state.profile="combat";advScope.state.advancedLayout={...advancedFixture,studioBusy:true};advScope.renderAdvancedLayout();
assert.equal(advancedEl("advancedOpenStudio").disabled,true);
assert.match(advancedEl("advancedRendererState").textContent,/close Studio/);
console.log("Advanced controller model: independent selection, revision and profile guard, limit, stable DOM and Studio ownership passed");
assert.match(advancedEl("advancedPanelRows").innerHTML,/data-advanced-mode="targetLoadout"[^>]+disabled/);

// AX dashboard deliberately shares the Advanced targetLoadout settings, not
// a separate saved state. A previous capture remains finishable, but no new
// scan is offered in AX. Lost connectivity clears all cached fittings.
const axIds=["axEquipmentCard","axEquipmentShip","axEquipmentStatus","axEquipmentDetails","axHardpoints","axEquipmentGroups","axOverlayOptions","targetSnapshotRow","targetScanHeading","combatEngagementHeading","combatEngagementJump"];
for(const id of axIds)assert.equal((html.match(new RegExp('id="'+id+'"','g'))||[]).length,1,id);
const fitted={mode:"AX",state:"FITTED",pilotName:"Fixture",ship:"Chieftain",observedAt:"2026-12-27T12:00:00Z",hardpointsDeployed:false,
  groups:{offense:[{name:"Guardian <Gauss>",count:2}],defense:[],special:[{name:"Xeno Scanner",count:1}]}};
advScope.state={profile:"ax",connected:true,axEquipmentView:fitted,advancedLayout:{...advancedFixture,profile:"ax",studioBusy:false,groups:[{name:"Ship & combat",panels:[{key:"targetLoadout",label:"AX Equipment",visible:false,scale:1}]}]}};
const hidden=id=>advancedEl(id).classList.contains("hidden");
advScope.renderAxDashboard();
assert.equal(hidden("axEquipmentCard"),false);assert.equal(hidden("combatLoadoutCard"),true);assert.equal(hidden("combatLoadoutIntelCard"),true);
assert.equal(hidden("targetSnapshotRow"),true);assert.equal(hidden("axEquipmentDetails"),false);
assert.equal(advancedEl("axHardpoints").textContent,"Retracted");
assert.match(advancedEl("axEquipmentGroups").innerHTML,/AX weapons · 2/);
assert.match(advancedEl("axEquipmentGroups").innerHTML,/Guardian &lt;Gauss&gt;/);
assert.match(advancedEl("axEquipmentGroups").innerHTML,/None fitted/);
const groupWrites=advancedEl("axEquipmentGroups").writes;
advScope.renderAxDashboard();assert.equal(advancedEl("axEquipmentGroups").writes,groupWrites);
advScope.openAxOverlayOptions();assert.equal(advancedEl("overlayOptions").open,true);
assert.equal(advancedEl("axOverlayRow").scrolled,true);assert.equal(advancedEl("axOverlayRow").focused,true);
assert.match(advancedEl("advancedPanelRows").innerHTML,/AX Equipment/);assert.equal(calls.length,2);
advScope.state.targetScan={active:true,phase:"capturing"};advScope.renderAxDashboard();
assert.equal(hidden("combatLoadoutCard"),false);assert.equal(hidden("recentTargetIntel"),true);
assert.equal(advancedEl("targetScanHeading").textContent,"PREVIOUS TARGET SCAN");
advScope.state.targetScan={active:false};advScope.state.connected=false;advScope.renderAxDashboard();
assert.equal(hidden("axEquipmentDetails"),true);assert.equal(advancedEl("axEquipmentGroups").innerHTML,"");
assert.equal(advancedEl("axEquipmentShip").textContent,"Scout disconnected");
advScope.state.connected=true;advScope.state.axEquipmentView={state:"UNSUPPORTED"};advScope.renderAxDashboard();
assert.equal(advancedEl("axEquipmentShip").textContent,"Scout update required");
advScope.state.axEquipmentView={state:"WAITING"};advScope.renderAxDashboard();
assert.equal(advancedEl("axEquipmentShip").textContent,"Waiting for ship fittings");
advScope.state.axEquipmentView=fitted;advScope.advancedControllerReachable=false;advScope.renderAxDashboard();
assert.equal(advancedEl("axEquipmentGroups").innerHTML,"");assert.equal(advancedEl("axOverlayOptions").disabled,true);
advScope.advancedControllerReachable=true;advScope.state.profile="combat";advScope.renderAxDashboard();
assert.equal(hidden("axEquipmentCard"),true);assert.equal(hidden("combatLoadoutCard"),false);
assert.equal(hidden("combatLoadoutIntelCard"),false);assert.equal(hidden("targetSnapshotRow"),false);
assert.equal(hidden("recentTargetIntel"),false);assert.equal(advancedEl("targetScanHeading").textContent,"TARGET LOADOUT SCANNER");
assert.match(script,/state.profile==="ax"&&action==="start"\)return/);
console.log("AX dashboard: fitted counts, escaped content, stable DOM, overlay shortcut, scanner/profile transition and disconnect clearing passed");

// On-foot dashboard uses independently qualified server projections and the
// exact four layout rows. Polls must not rebuild an unchanged inventory.
const footIds=["footStatusCard","footEquipmentCard","footBackpackCard","footVitalsDetails","footHealth","footOxygen","footHealthTrack","footOxygenTrack","footHealthFill","footOxygenFill","footTemperature","footGravity","footAtmosphere","footSelectedWeapon","footWarnings","footLoadout","footEquipmentStatus","footEquipmentRows","footBackpackTotal","footBackpackStatus","footBackpackCategories","footBackpackRows","footBackpackOmitted","footStatusOptions","footEquipmentOptions","footBackpackOptions","footMissionsCard","footMissionsOptions","footMissionsTotal","footMissionsStatus","footMissionsRows","footMissionsOmitted","footMissionOutcome"];
for(const id of footIds)assert.equal((html.match(new RegExp('id="'+id+'"','g'))||[]).length,1,id);
const footNow=new Date().toISOString(),footModel={state:"OBSERVED",observedAt:footNow,system:"Fixture system",body:"Fixture body",position:{latitude:-1.25,longitude:2.5},danger:true,
  vitals:{location:"Planet surface",health:0,oxygen:.25,temperatureKelvin:280.5,gravityG:1.5,breathableAtmosphere:false,selectedWeapon:"Fixture",lowOxygen:true},
  equipment:{state:"FITTED",pilotName:"Fixture suit",observedAt:footNow,suit:{slot:"Suit",name:"Maverick <fixture>",grade:3,mods:["Extra <Capacity>"]},weapons:[{slot:"Primary 1",name:"Karma",grade:2,mods:null}]},
  backpack:{state:"OBSERVED",observedAt:footNow,totals:[{category:"asset",count:4,missionCount:0},{category:"good",count:2,missionCount:1},{category:"data",count:0,missionCount:0},{category:"consumable",count:1,missionCount:0}],items:[{category:"good",name:"Mission <specimen>",count:2,missionCount:1}],itemsOmitted:3},
  missions:{state:"OBSERVED",mode:"FOOT",activeCount:1,otherCount:2,fullBoard:true,rowsOmitted:0,rows:[{name:"Recover <specimen>",destinationSettlement:"Fixture settlement",destinationSystem:"Fixture system",local:true,expiry:footNow,deadlinePassed:true,minutesRemaining:0,taggedCarried:1}],latestOutcome:{name:"Earlier assignment",outcome:"MissionCompleted"}}};
advScope.state={profile:"onfoot",connected:true,onFootDashboard:footModel,advancedLayout:{...advancedFixture,profile:"onfoot",groups:[{name:"Ship & combat",panels:[{key:"own",label:"Own Ship",visible:true,scale:1},{key:"targetLoadout",label:"On-foot Equipment",visible:false,scale:1},{key:"cargo",label:"On-foot Backpack",visible:false,scale:1},{key:"mission",label:"On-foot Mission Intelligence",visible:false,scale:1}]}]}};
advScope.renderFootDashboard();
assert.equal(hidden("footVitalsDetails"),false);
assert.equal(advancedEl("footSelectedWeapon").textContent,"Fixture");
for(const [raw,expected] of [["HumanoidUnarmed","Unarmed"],["wpn_m_assaultrifle_laser_fauto","TK Aphelion"],["wpn_s_pistol_kinetic_sauto_class3","Karma P-15"],["wpn_other","Unknown Weapon / Tool"]]){
  footModel.vitals.selectedWeapon=raw;
  advScope.renderFootDashboard();
  assert.equal(advancedEl("footSelectedWeapon").textContent,expected);
}
footModel.vitals.selectedWeapon="Fixture";
advScope.renderFootDashboard();
assert.equal(advancedEl("footHealth").textContent,"0%");
assert.equal(advancedEl("footOxygen").textContent,"25%");
assert.equal(advancedEl("footOxygenFill").style.width,"25%");
assert.equal(advancedEl("footPosition").textContent,"-1.25000°, 2.50000°");
assert.match(advancedEl("footWarnings").innerHTML,/Low oxygen/);
assert.match(advancedEl("footEquipmentRows").innerHTML,/Maverick &lt;fixture&gt;/);
assert.match(advancedEl("footEquipmentRows").innerHTML,/Extra &lt;Capacity&gt;/);
assert.match(advancedEl("footEquipmentRows").innerHTML,/Modifications unverified/);
assert.equal(advancedEl("footBackpackTotal").textContent,"7 carried");
assert.match(advancedEl("footBackpackStatus").textContent,/1 mission-bound · Capacity unverified/);
assert.match(advancedEl("footBackpackRows").innerHTML,/Mission &lt;specimen&gt;/);
assert.match(advancedEl("footBackpackOmitted").textContent,/3 additional/);
assert.equal(advancedEl("footMissionsTotal").textContent,"1 identified active");
assert.match(advancedEl("footMissionsRows").innerHTML,/Recover &lt;specimen&gt;.*CURRENT SYSTEM.*Fixture settlement.*Deadline passed.*1 mission-tagged carried \(not completion\)/);
assert.equal(advancedEl("footMissionOutcome").textContent,"Completed: Earlier assignment");
const footWrites=advancedEl("footBackpackRows").writes;
advScope.renderFootDashboard();assert.equal(advancedEl("footBackpackRows").writes,footWrites);
assert.equal(advancedEl("footStatusOptions").disabled,false);
advScope.openProfileOverlayOptions("onfoot","cargo");
assert.equal(advancedEl("overlayOptions").open,true);
assert.match(advancedEl("advancedPanelRows").innerHTML,/On-foot Backpack/);
assert.equal(calls.length,2);
advScope.state.onFootDashboard={...footModel,vitals:{location:"On foot"},backpack:{...footModel.backpack,totals:footModel.backpack.totals.map(r=>({...r,count:0,missionCount:0})),items:[],itemsOmitted:0}};
advScope.renderFootDashboard();
assert.equal(advancedEl("footHealth").textContent,"—");assert.equal(hidden("footHealthTrack"),true);
assert.equal(advancedEl("footBackpackTotal").textContent,"0 carried");assert.match(advancedEl("footBackpackRows").innerHTML,/confirmed empty/);
advScope.state.onFootDashboard={state:"WAITING",equipment:{state:"WAITING"},backpack:{state:"UNSUPPORTED"},missions:{...footModel.missions,rows:footModel.missions.rows.map(({taggedCarried,...r})=>r)}};
advScope.renderFootDashboard();
assert.equal(hidden("footVitalsDetails"),true);assert.equal(advancedEl("footEquipmentRows").innerHTML,"");
assert.equal(advancedEl("footBackpackTotal").textContent,"Scout update required");assert.equal(advancedEl("footBackpackRows").innerHTML,"");
assert.equal(advancedEl("footMissionsTotal").textContent,"1 identified active");
assert.doesNotMatch(advancedEl("footMissionsRows").innerHTML,/mission-tagged/);
advScope.state.onFootDashboard=footModel;advScope.advancedControllerReachable=false;advScope.renderFootDashboard();
assert.equal(advancedEl("footLoadout").textContent,"Scout disconnected");assert.equal(advancedEl("footBackpackRows").innerHTML,"");assert.equal(advancedEl("footBackpackOptions").disabled,true);
assert.equal(advancedEl("footMissionsTotal").textContent,"Scout disconnected");assert.equal(advancedEl("footMissionsRows").innerHTML,"");
advScope.advancedControllerReachable=true;advScope.state.profile="combat";advScope.renderFootDashboard();
assert.equal(advancedEl("footEquipmentRows").innerHTML,"");assert.equal(advancedEl("footBackpackCategories").innerHTML,"");
console.log("On-foot dashboard: measured zero/unknown vitals, warnings, escaped gear and inventory, stable DOM, omission/empty states, layout shortcut and offline/profile clearing passed");
