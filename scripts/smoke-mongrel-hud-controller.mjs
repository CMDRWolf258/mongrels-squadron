import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

// Exercise the shipped controller's handlers with delayed HTTP responses.
// Rendering is excluded here; the regression is request ordering and intent.
const html = fs.readFileSync(new URL('../downloads/mongrel-hud/controller.html', import.meta.url), 'utf8');
const inline = html.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert.ok(inline, 'Controller inline script exists');
const tick = () => new Promise(resolve => setImmediate(resolve));
const clone = value => JSON.parse(JSON.stringify(value));

function harness(storage = new Map()) {
  const nodes = new Map();
  function node(id, attrs = {}) {
    if (nodes.has(id)) return nodes.get(id);
    const classes = new Set();
    let markup='',writes=0;
    const value = {
      value: '', textContent: '', className: '', style: {},
      get innerHTML(){return markup},set innerHTML(v){markup=v;writes++},get markupWrites(){return writes},
      classList: {
        toggle(name, force) { const enabled = force === undefined ? !classes.has(name) : force; if (enabled) classes.add(name); else classes.delete(name); },
        add(name) { classes.add(name); }, remove(name) { classes.delete(name); }, contains(name) { return classes.has(name); },
      },
      getAttribute(name) { return attrs[name]; }, setAttribute(name,value){attrs[name]=String(value)}, removeAttribute(name){delete attrs[name]}, addEventListener() {}, querySelectorAll() { return []; }, appendChild(child){child.parentNode=this;return child;},
    };
    nodes.set(id, value);
    return value;
  }
  const profileButtons = ['combat', 'surface', 'navigation', 'exploration','ax','onfoot'].map(profile => node(profile + 'Button', { 'data-profile': profile }));
  const visibilityButtons = ['own', 'surface', 'mission'].map(panel => node(panel + 'Visible', { 'data-panel-visible': panel }));
  const pcSystemPasteButtons = [
    node('pcPasteCarrierSource', {'data-pc-system-target': 'carrierRouteSource'}),
    node('pcPasteCarrierDestination', {'data-pc-system-target': 'carrierRouteDestination'}),
    node('pcPasteShipDestination', {'data-pc-system-target': 'routeDestination'}),
  ];
  const profileSelects = ['own', 'surface', 'mission'].map(panel => node(panel + 'Profiles', { 'data-panel-profile': panel }));
  const requests = [];
  const backend = {
    profile: 'combat',
    layout: {
      locked: true, masterVisible: true,
      panels: {
        own: { visible: true, scale: 1, profiles: ['combat'] },
        surface: { visible: true, scale: 1, profiles: ['surface'] },
        mission: { visible: true, scale: 0.9, profiles: ['combat', 'surface'] },
      },
    },
  };
  const context = {
    document: {
      getElementById: node,
      querySelectorAll(selector) {
        return ({ '[data-profile]': profileButtons, '[data-panel-visible]': visibilityButtons, '[data-panel-profile]': profileSelects, '[data-pc-system-target]': pcSystemPasteButtons })[selector] || [];
      }, addEventListener() {}, activeElement: null,
    },
    confirm(){return true},
    localStorage:{getItem(k){return storage.get(k)||null},setItem(k,v){storage.set(k,v)}},
    setTimeout,clearTimeout,
    fetch(path, options) {
      return new Promise((resolve,reject) => requests.push({ path, body: options.body === undefined ? null : JSON.parse(options.body), resolve,reject }));
    },
  };
  vm.createContext(context);
  const expose = 'globalThis.testController={setState(v){state=v;routeDeadline=routeClock()+5000},getState(){return state},onFootDisplay,dataSecurity,dataGovernment,dataShipType,dataFacilityType,renderRavenCart,browseFilterOptions,acceptSnapshotOrder,renderRouteControls,expireRouteDisplay,pollState,load,render,api,renderOwnShipDisplay,renderIntelligence,renderIntelDataSources,renderSavedSquadronReference,setMiningBrowserReference(v){miningBrowser.data=v;miningBrowser.selected="123";renderMiningBrowseResults()},renderActivity,searchActivity,clearActivity,showControllerTab,intelAge,diagnosticText,renderFlightManifest,renderScoutNetwork,renderRavenCart,renderSourcingControls,renderDataDisplay,dataArtwork,dataBody,dataStation,dataFaction,dataOperations,dataSurveyIntel,dataBioIntel,dataDiscoveryIntel,dataMissionIntelligence,dataMiningSession,dataContext,dataContextModule,applyDataContextSuggestion,dataSignalLabel,dataSystemTree,dataStationMatches,dataRemoteSelection,dataRemoteTarget,setRemoteReport(v){dataRemoteReport=v;dataRemoteRequestedKey=String(v.address)+"|"+String(v.name).toLowerCase();dataRemoteLastAttempt=Date.now()},ravenFacilityRef,dataStationVisual,dataColonization,dataCarrier,setDataModule,saveDataProfile,loadDataProfile,deleteDataProfile,setDataModuleFirst,setDataFocus,dataPlacements,setDataVisible,setDataPrimary,resetDataLayout,openDataLayout,closeDataLayout,pinDataTarget,clearDataPin,getDataLayout(){return dataLayout},engineeringTripValid,renderEngineeringTrip,refreshEngineeringTrip,setEngineeringTripAttempt(v){engineeringTripAttempt=v},odysseyValid,odysseyFilterRows,renderOdyssey,refreshOdyssey,setOdysseyAttempt(v){odysseyAttempt=v},materialValid,materialFilterRows,materialStock,renderMaterials,refreshMaterials,renderTraders,searchTraders,traderValid,exchangeRatio,exchangePlan,exchangeRank,exchangeCatalogue,renderExchange,setMaterialsAttempt(v){materialAttempt=v},openDataDetail,setDataReport(v){dataReport=v;controllerTab="data";dataRequestedAddress=String(v.address);dataRequestedObservation=dataCurrentObservation(dataCurrent());dataLastAttempt=Date.now();renderDataDisplay()},deckEnqueue,deckCancelInputs,deckStartHold,deckStopHold,deckRunPhoto,setDeck(v){controllerTab="deck";deckActions=v;renderDeck()},setDeckProfile(v){deckProfile=v;renderDeck()},setSourcingResult(v){sourcingResult=v},renderSourcingResults,setRavenManualRefresh(v){ravenManualRefresh=v},expireRavenNotice(){ravenManualNoticeUntil=Date.now()-1},renderSurveyorDiscovery,renderSurveyorControls,renderCarrierRoute,restoreSavedCarrierPlan,disableRender(){render=function(){}}};';
  assert.ok(inline.includes('pollState();setInterval(pollState,1000);'), 'Initial poll entry point is present');
  vm.runInContext(inline.replace('pollState();setInterval(pollState,1000);setInterval(expireRouteDisplay,200);', expose), context);
  context.testController.disableRender();
  context.testController.setState(clone(backend));

  function respond(request, failure = null, payload = null) {
    if (failure) {
      request.resolve({ ok: false, json: async () => ({ error: failure }) });
      return;
    }
    if (request.path === '/api/profile') backend.profile = request.body.profile;
    if (request.path === '/api/layout') Object.assign(backend.layout, request.body);
    if (request.path === '/api/panel') {
      const { panel, ...settings } = request.body;
      Object.assign(backend.layout.panels[panel], settings);
    }
    const result = payload || { ok: true, ...clone(backend) };
    request.resolve({ ok: true, json: async () => result });
  }
  return { node, requests, backend, respond, controller: context.testController, setHidden(v){context.document.hidden=v} };
}

{
  // Exercise the actual ordered /api/state path, even with no website feed.
  const h=harness(),c=h.controller,gen='b'.repeat(32);
  const panel=h.node('pickupOptions'),summary=h.node('pickupSummary'),body=h.node('pickupBody');
  panel.hidden=true;
  const pickup={version:1,copiedAt:new Date().toISOString(),status:'tracking',first:2,last:4,operationLoads:5,
    ordered:true,returnSystem:'Hub',plannedHold:200,total:150,acceptanceAmbiguous:true,at:1,stops:[
      {station:'Alpha & Co',system:'A',rows:[{commodity:'Gold',tons:100,bought:40}]},
      {station:'Beta',system:'B',rows:[{commodity:'Platinum',tons:50,bought:10}]}]};
  let rev=0;
  async function send(plan,other={}){
    const read=c.load(true);
    assert.equal(h.requests.at(-1).path,'/api/state');
    h.respond(h.requests.at(-1),null,{...h.backend,connected:true,controllerGeneration:gen,
      controllerRevision:++rev,pickupFreshnessMs:5000,scout:{supportedCapabilities:['logisticsPickupV1'],
      logisticsPickup:clone(plan)},...other});
    await read;
  }
  await send(pickup);
  assert.equal(panel.hidden,false);
  assert.match(summary.textContent,/Docked at Beta.*40 t/);
  assert.match(body.innerHTML,/Loads 2–4 of 5.*50 \/ 150 t recorded.*same second.*Alpha &amp; Co.*DOCKED HERE/);
  assert.match(body.innerHTML,/60 t left/);
  const writes=body.markupWrites;
  await send(pickup);
  assert.equal(body.markupWrites,writes);
  await send(null,{controllerRevision:1});
  assert.equal(panel.hidden,false);
  await send({...pickup,status:'review',at:null});
  assert.match(summary.textContent,/Review in Scout/);
  assert.doesNotMatch(body.innerHTML,/DOCKED HERE|t left|NEXT/);
  await send({...pickup,status:'waiting',at:null});
  assert.match(summary.textContent,/Waiting for journal/);
  await send({...pickup,ordered:false,at:null});
  assert.match(summary.textContent,/Open pickup/);
  assert.match(body.innerHTML,/unoptimized/);
  await send(pickup,{pickupFreshnessMs:5});
  await new Promise(r=>setTimeout(r,12));c.expireRouteDisplay();
  assert.doesNotMatch(body.innerHTML,/Alpha|Gold|Beta/);
  assert.equal(c.getState().scout.logisticsPickup,undefined);
  await send(pickup);
  assert.match(body.innerHTML,/Beta/);
  await send(pickup,{connected:false});
  assert.doesNotMatch(body.innerHTML,/Alpha|Gold|Beta/);
  await send(pickup);
  const failed=c.load(true);
  h.requests.at(-1).reject(new Error('Disconnected'));await failed;
  assert.match(summary.textContent,/Waiting for fresh Scout/);
  assert.doesNotMatch(body.innerHTML,/Alpha|Gold|Beta/);
  for(const invalid of [{...pickup,status:'complete'},{...pickup,total:149},{...pickup,at:7},{...pickup,stops:[null]},null]){
    await send(invalid);assert.equal(panel.hidden,true);
  }
  for(const stop of pickup.stops)for(const row of stop.rows)row.bought=row.tons;
  await send({...pickup,status:'complete'});
  assert.match(summary.textContent,/Verify cargo for Hub/);
  assert.match(body.innerHTML,/150 \/ 150 t recorded/);
  await send(null,{scout:{}});
  assert.equal(panel.hidden,true);assert.equal(body.innerHTML,'');
  assert.ok(h.requests.every(r=>r.path==='/api/state'||r.path.includes('carrier')));
  console.log('Paired pickups: out-of-order, paused, complete, expired, recovery and legacy Controller passed');
}

{
  // Six overdue timer ticks produce exactly one pending ordinary state read.
  const h=harness(),c=h.controller,gen='f'.repeat(32);
  const first=c.pollState();
  for(let i=0;i<6;i++)await c.pollState();
  assert.equal(h.requests.filter(r=>r.path==='/api/state').length,1);
  // The explicit post-action read is NOT coalesced into the older request.
  const forced=c.load(true);
  assert.equal(h.requests.filter(r=>r.path==='/api/state').length,2);
  h.respond(h.requests[1],null,{...h.backend,profile:'exploration',connected:true,controllerGeneration:gen,controllerRevision:2});
  await forced;
  await c.pollState();
  assert.equal(h.requests.filter(r=>r.path==='/api/state').length,2);
  h.respond(h.requests[0],null,{...h.backend,profile:'combat',connected:true,controllerGeneration:gen,controllerRevision:1});
  await first;
  assert.equal(c.getState().profile,'exploration','Late ordinary poll cannot overwrite a newer forced refresh');
  // A failed read (including abort/timeout) releases the guard.
  const failing=c.pollState(),request=h.requests.filter(r=>r.path==='/api/state').at(-1);
  request.reject(Object.assign(new Error('Timed out'),{name:'AbortError'}));
  await failing;
  assert.equal(c.getState().connected,false);
  h.setHidden(true);
  const before=h.requests.length;
  await c.pollState();
  assert.equal(h.requests.length,before,'Hidden browser must not issue ordinary state reads');
  h.setHidden(false);
  const recovery=c.pollState();
  assert.equal(h.requests.length,before+1);
  h.respond(h.requests.at(-1),null,{...h.backend,connected:true,controllerGeneration:gen,controllerRevision:3});
  await recovery;
  assert.equal(c.getState().connected,true);
  console.log('Controller polling: one background read, forced refresh, late response, timeout recovery and hidden view passed');
}

{
  // An abort-ignoring fetch must not trap the periodic reader indefinitely.
  // The shortened timeout is only for this API-helper fixture.
  const h=harness(),c=h.controller;
  const pending=c.api('/api/state',undefined,20).catch(e=>e);
  assert.equal(h.requests.length,1);
  const timeout=await pending;
  assert.equal(timeout.name,'AbortError');
  h.respond(h.requests[0],null,{ok:true,connected:true});
  // The accepted logical read timed out; its late transport settlement
  // cannot change the Controller snapshot.
  assert.equal(c.getState().connected,undefined);
}

{
  const h=harness(),c=h.controller,tracked=['recentTargetIntel','cargoMissionNeeds','cargoStolen','cargoItems','modules','factionAlerts','orderAlerts'];
  const fixture={...h.backend,connected:true,voiceCatalog:[{provider:'system',id:'first',name:'First Voice'}],
    carrierVoiceContext:{name:'Fixture Carrier',relationship:'owner'},
    scout:{cargo:{used:12,capacity:20,items:[{name:'Platinum',count:12}]},
      siteFeed:{alerts:[{id:'fixture',type:'faction',title:'Fixture Alert'}]},siteFeedStatus:{ok:true}}};
  c.setState(fixture);
  c.render();
  const before=tracked.reduce((sum,id)=>sum+h.node(id).markupWrites,0);
  for(let i=0;i<5;i++)c.render();
  assert.equal(tracked.reduce((sum,id)=>sum+h.node(id).markupWrites,0)-before,0,'Five identical renders leave all seven list subtrees intact');
  assert.equal(h.node('voiceSelectAnnouncement').markupWrites,0,'Hidden PA does no voice catalog DOM work');
  fixture.scout.cargo.items[0].count=13;
  fixture.voiceCatalog=[{provider:'system',id:'second',name:'Second Voice'}];
  c.render();
  assert.match(h.node('cargoItems').innerHTML,/13 t/);
  assert.equal(h.node('voiceSelectAnnouncement').markupWrites,0);
  c.showControllerTab('carrier');
  assert.match(h.node('voiceSelectAnnouncement').innerHTML,/Second Voice/,'PA paints retained latest state immediately on reveal');
  assert.match(h.node('carrierVoiceTitle').textContent,/FIXTURE CARRIER/);
  console.log('Controller rendering: zero unchanged list replacements in 5 renders; inactive PA skipped, latest catalog visible on reveal');
}

{
  const h=harness(),c=h.controller;
  const background=c.pollState();
  h.node('pin').value='012345';
  const pairing=h.node('pairButton').onclick();
  h.respond(h.requests[1],null,{ok:true});
  await tick();
  assert.equal(h.requests[2].path,'/api/state','Pairing verification starts despite a pending background read');
  h.respond(h.requests[2],null,{...h.backend,connected:true});
  await pairing;
  h.respond(h.requests[0],'pair_required');
  await background;
  assert.equal(h.node('pair').classList.contains('hidden'),true,'Old unauthenticated response cannot undo pairing');
}

{
  const h=harness();
  h.node("pin").value="12";
  await h.node("pairButton").onclick();
  assert.match(h.node("pairNotice").textContent,/six-digit/);
  assert.equal(h.requests.length,0);
  h.node("pin").value="012345";
  const pending=h.node("pairButton").onclick();
  assert.match(h.node("pairNotice").textContent,/Pairing with/);
  assert.equal(h.node("pairButton").disabled,true);
  await h.node("pairButton").onclick();
  assert.equal(h.requests.length,1);
  assert.equal(h.requests[0].path,"/api/pair");
  assert.equal(h.requests[0].body.pin,"012345");
  h.respond(h.requests[0],"bad_pin");
  await pending;
  assert.match(h.node("pairNotice").textContent,/Incorrect PIN/);
  assert.equal(h.node("pairButton").disabled,false);
  const accepted=h.node("pairButton").onclick();
  h.respond(h.requests[1],null,{ok:true});
  await tick();
  assert.equal(h.requests[2].path,"/api/state");
  h.respond(h.requests[2]);
  await accepted;
  assert.equal(h.node("pair").classList.contains("hidden"),true);
  assert.equal(h.node("pin").value,"");
  if(h.requests[3])h.respond(h.requests[3],null,{ok:true});
}

{
  const h=harness();
  h.node("recoveryPanel").value="colonization";
  const single=h.node("recoverPanelPosition").onclick();
  await tick();
  assert.equal(h.requests[0].path,"/api/layout-recover");
  assert.deepEqual(h.requests[0].body,{mode:"panel",panel:"colonization"});
  h.respond(h.requests[0],null,{ok:true,layout:clone(h.backend.layout),recovered:["colonization"]});
  await single;
  assert.match(h.node("layoutStatus").textContent,/1 overlay position recovered/);
  const all=h.node("recoverOffscreen").onclick();
  await tick();
  assert.deepEqual(h.requests[1].body,{mode:"offscreen"});
  h.respond(h.requests[1],null,{ok:true,layout:clone(h.backend.layout),recovered:[]});
  await all;
  assert.match(h.node("layoutStatus").textContent,/No inaccessible/);
}
async function drain(h, expected) {
  for (let index = 0; index < expected.length; index++) {
    await tick();
    assert.equal(h.requests.length, index + 1, 'Only one queued mutation is in flight');
    const request = h.requests[index];
    assert.equal(request.path, expected[index].path);
    assert.deepEqual(request.body, expected[index].body);
    h.respond(request);
  }
  await tick();
}

{
  const h = harness();
  const assignments = clone(h.backend.layout.panels);
  const actions = [
    h.node('surfaceButton').onclick(),
    h.node('overlayMaster').onclick(),
    h.node('overlayMaster').onclick(),
    h.node('layoutLock').onclick(),
    h.node('layoutLock').onclick(),
    h.node('ownVisible').onclick(),
    h.node('ownVisible').onclick(),
    h.node('combatButton').onclick(),
  ];
  await drain(h, [
    { path: '/api/profile', body: { profile: 'surface' } },
    { path: '/api/layout', body: { masterVisible: false } },
    { path: '/api/layout', body: { masterVisible: true } },
    { path: '/api/layout', body: { locked: false } },
    { path: '/api/layout', body: { locked: true } },
    { path: '/api/panel', body: { panel: 'own', visible: false } },
    { path: '/api/panel', body: { panel: 'own', visible: true } },
    { path: '/api/profile', body: { profile: 'combat' } },
  ]);
  await Promise.all(actions);
  assert.deepEqual(clone(h.controller.getState()), h.backend, 'Controller matches the final backend response');
  assert.deepEqual(h.backend.layout.panels, assignments, 'Combat/Surface/Both assignments survive overlapping controls');
}

{
  const h = harness();
  const actions = [];
  const expected = [];
  for (let cycle = 0; cycle < 12; cycle++) {
    for (const profile of ['surface', 'combat']) {
      actions.push(h.node(profile + 'Button').onclick());
      expected.push({ path: '/api/profile', body: { profile } });
      for (const [button, field] of [['overlayMaster', 'masterVisible'], ['layoutLock', 'locked']]) {
        for (const value of [false, true]) {
          actions.push(h.node(button).onclick());
          expected.push({ path: '/api/layout', body: { [field]: value } });
        }
      }
    }
  }
  await drain(h, expected);
  await Promise.all(actions);
  assert.equal(h.backend.profile, 'combat');
  assert.equal(h.backend.layout.masterVisible, true);
  assert.equal(h.backend.layout.locked, true);
  assert.deepEqual(clone(h.controller.getState()), h.backend);
}

{
  const h = harness();
  const select = h.node('ownProfiles');
  const actions = [];
  const expected = [];
  assert.match(select.innerHTML,/All profiles/);
  assert.doesNotMatch(select.innerHTML,/All three/i);
  assert.match(select.innerHTML,/Combat \+ Exploration/);
  for (const profiles of [['surface'], ['combat', 'exploration'], ['combat','surface','navigation','exploration','ax','onfoot'], ['ax','onfoot'], ['combat']]) {
    select.value = profiles.length===6?'all':profiles.join('+');
    actions.push(select.onchange());
    expected.push({ path: '/api/panel', body: { panel: 'own', profiles } });
    actions.push(h.node('surfaceButton').onclick());
    expected.push({ path: '/api/profile', body: { profile: 'surface' } });
  }
  await drain(h, expected);
  await Promise.all(actions);
  assert.deepEqual(h.backend.layout.panels.own.profiles, ['combat']);
  assert.deepEqual(h.backend.layout.panels.surface.profiles, ['surface']);
  assert.deepEqual(h.backend.layout.panels.mission.profiles, ['combat', 'surface']);
}

{
  const h = harness();
  const first = h.node('overlayMaster').onclick();
  const next = h.node('layoutLock').onclick();
  await tick();
  assert.equal(h.requests.length, 1);
  h.respond(h.requests[0], 'upstream_test_failure');
  await first;
  assert.match(h.node('layoutStatus').textContent, /Display control failed/);
  await tick();
  assert.equal(h.requests.length, 2, 'Failed request does not strand the mutation queue');
  assert.deepEqual(h.requests[1].body, { locked: false });
  h.respond(h.requests[1]);
  await next;
  assert.equal(h.backend.layout.masterVisible, true);
  assert.equal(h.backend.layout.locked, false);
}

{
  const h = harness();
  const stale = clone(h.backend);
  const poll = h.controller.load(true);
  const change = h.node('surfaceButton').onclick();
  await tick();
  assert.equal(h.requests.length, 2);
  h.respond(h.requests[1]);
  await change;
  h.respond(h.requests[0], null, stale);
  await poll;
  assert.equal(h.controller.getState().profile, 'surface', 'An older state poll cannot undo a completed profile mutation');
}

{
  const h = harness();
  const diagnostics = {
    bridgeStatus: 502, upstreamStatus: 500, errorCode: '1102', responseFormat: 'json',
    endpoint: 'https://ten16-archive.pages.dev/api/mining-centers',
    detail: 'private raw response must not be displayed',
  };
  h.controller.setState({
    ...clone(h.backend), connected: true,
    siteFeed: { generatedAt: '2026-10-04T01:00:00Z' },
    siteFeedStatus: { ok: false, upstreamStatus: 503, errorCode: '1102', responseFormat: 'json' },
    miningStatus: { ok: false, depositsOk: true, centersOk: false, centersSource: 'cache', centersDiagnostics: diagnostics },
    renderErrors: [{ panel: 'mission', errorType: 'ValueError' }],
  });
  h.controller.render();
  assert.match(h.node('siteFeedStatus').textContent, /Retained site feed.*upstream HTTP 503.*Cloudflare 1102/);
  assert.match(h.node('miningDbStatus').textContent, /Scout HTTP 502.*upstream HTTP 500.*Cloudflare 1102/);
  assert.match(h.node('miningDbStatus').textContent, /centers from outage cache/);
  assert.equal(h.node('connection').textContent, 'Scout connected · Display issue');
  assert.equal(h.node('connectionControl').getAttribute('data-tone'),'attention');
  assert.match(h.node('flightLinkDetail').textContent, /Panel errors: mission \(ValueError\)/);
  assert.doesNotMatch(h.node('miningDbStatus').textContent, /private/);
  const failure = h.controller.api('/api/site-center', { siteNumber: 10 }).catch(error => error);
  h.requests[0].resolve({ ok: false, status: 502, json: async () => ({ ok: false, error: 'http_500', detail: 'private raw response', diagnostics }) });
  const error = await failure;
  assert.match(error.message, /Scout HTTP 502.*upstream HTTP 500.*Cloudflare 1102/);
  assert.equal(error.status, 502);
  assert.equal(error.code, 'http_500', 'Formatted HTTP message preserves the machine error code');
  assert.doesNotMatch(error.message, /private/);

  h.controller.setState({ ...clone(h.backend), connected: true, siteFeedStatus: { ok: true }, miningStatus: { ok: true, centersSource: 'central' } });
  h.controller.render();
  assert.equal(h.node('connection').textContent, 'Scout connected');
  assert.equal(h.node('flightLinkDetail').textContent, 'Scout connected');
  assert.equal(h.node('connectionControl').getAttribute('data-tone'),'live');
  h.controller.setState({...h.controller.getState(),scoutEventStatus:'Event history incomplete; missing events not reconstructed'});
  h.controller.render();
  assert.equal(h.node('connection').textContent,'Scout connected · Activity history incomplete');
  assert.match(h.node('flightLinkDetail').textContent,/missing events not reconstructed/);
  h.controller.setState({...h.controller.getState(),connected:false,scoutEventStatus:'Scout disconnected; event recovery pending'});
  h.controller.render();
  assert.equal(h.node('connection').textContent,'Scout waiting · retained data · Activity sync attention');
  assert.equal(h.node('connectionControl').getAttribute('data-tone'),'attention');
  assert.match(h.node('flightLinkDetail').textContent,/event recovery pending/);
  assert.match(h.node('miningDbStatus').textContent, /centers from central database/);
  assert.doesNotMatch(h.node('miningDbStatus').textContent, /outage cache|HTTP 500/);
}

{
  const h = harness();
  h.node('pair').classList.add('hidden');
  const poll = h.controller.load(true);
  h.requests[0].resolve({ ok: false, status: 401, json: async () => ({ ok: false, error: 'pair_required' }) });
  await poll;
  assert.equal(h.node('pair').classList.contains('hidden'), false, 'Restarted HUD / expired pairing cookie reveals the pairing screen');
}


{
  const h=harness();
  const nav=h.node('navigationButton').onclick();
  await tick();
  assert.equal(h.requests[0].path,'/api/profile');
  assert.equal(h.requests[0].body.profile,'navigation');
  h.respond(h.requests[0]);
  await nav;
  assert.equal(h.backend.profile,'navigation');
  assert.equal(h.node('profileNotice').textContent,'Navigation profile active');
  assert.equal(h.node('profileNotice').getAttribute('data-tone'),'confirmed');
  const assignment=h.backend.layout.panels.own.profiles;
  assert.deepEqual(assignment,['combat'],'Navigation profile must not rewrite Combat');
}

{
  const h=harness();
  const failed=h.node('surfaceButton').onclick();
  assert.equal(h.node('profileNotice').textContent,'Switching to Surface mining…');
  await tick();
  h.respond(h.requests[0],'fixture_profile_error');
  await failed;
  assert.equal(h.backend.profile,'combat');
  assert.match(h.node('profileNotice').textContent,/Profile switch failed/);
  assert.equal(h.node('profileNotice').getAttribute('data-tone'),'attention');
  assert.equal(h.node('overlayOptions').open,undefined);
}

{
  const h=harness();
  const manifest=[
    {system:'Start',neutron:false},
    {system:'First Neutron',neutron:true},
    {system:'Unlisted <unsafe>',neutron:true},
    {system:'Diaba',neutron:false},
  ];
  h.controller.renderFlightManifest({id:'route-test',waypoints:manifest},{id:'route-test'},
    {routeId:'route-test',waypointIndex:0});
  assert.match(h.node('routeManifest').innerHTML,/First Neutron/);
  assert.match(h.node('routeManifest').innerHTML,/is-next/);
  assert.match(h.node('routeManifest').innerHTML,/&lt;unsafe&gt;/,'System names must be escaped for iPad markup');
  assert.equal((h.node('routeManifest').innerHTML.match(/class="waypoint-line/g)||[]).length,4,'All waypoints render, not only first few');
  const stamp=new Date().toISOString(),ok={ok:true};
  const board={summary:{available:1234,claimed:0,priority:null},jobs:[
    {system:'Miwae',rewardMillions:10,status:'available'},
    {system:'<unsafe>',rewardMillions:0,status:'claimed'},
    {system:'Missing reward'},
    {system:'Invalid reward',rewardMillions:'0',status:'<unsafe>'},
    {system:'Negative reward',rewardMillions:-1,status:'available'},
    null
  ]};
  const status=()=>h.node('scoutNetworkStatus').textContent;
  const html=()=>h.node('scoutNetworkJobs').innerHTML;
  h.controller.renderScoutNetwork(board,ok,stamp,true);
  assert.match(status(),/CURRENT · AVAILABLE 1,234 · CLAIMED 0 · PRIORITY —/);
  assert.match(html(),/Miwae.*Available.*10M Cr/);
  assert.match(html(),/&lt;unsafe&gt;.*Claimed.*0M Cr/);
  assert.match(html(),/Missing reward<\/strong><small> · —<\/small><\/div><strong>—<\/strong>/);
  assert.match(html(),/Invalid reward<\/strong><small> · &lt;unsafe&gt;<\/small><\/div><strong>—<\/strong>/);
  assert.match(html(),/Negative reward<\/strong><small> · Available<\/small><\/div><strong>—<\/strong>/);
  for(const [feedStatus,when,connected] of [[ok,new Date(Date.now()-301000).toISOString(),true],
      [ok,new Date(Date.now()+60000).toISOString(),true],[ok,stamp.slice(0,-1),true],
      [ok,'2026-02-30T01:00:00Z',true],[{ok:false},stamp,true],[{},stamp,true],[ok,stamp,false]]){
    h.controller.renderScoutNetwork(board,feedStatus,when,connected);
    assert.match(status(),/STALE \/ UNVERIFIED/);
    assert.doesNotMatch(status(),/AVAILABLE|CLAIMED|PRIORITY/);
    assert.match(html(),/Miwae/);
    assert.doesNotMatch(html(),/10M Cr|0M Cr| · Available| · Claimed/);
  }
  h.controller.renderScoutNetwork({summary:{available:0},jobs:[]},ok,stamp,true);
  assert.match(status(),/CURRENT · AVAILABLE 0/);
  assert.match(html(),/No Scout jobs listed in current snapshot/);
  h.controller.renderScoutNetwork({summary:{available:0}},ok,stamp,true);
  assert.match(status(),/unavailable/);
  assert.match(html(),/list unavailable/);
  h.controller.renderScoutNetwork({jobs:[]},ok,stamp,false);
  assert.match(html(),/No verified current Scout job list/);
  h.controller.renderScoutNetwork(null,ok,stamp,true);
  assert.match(status(),/unavailable/);
  // Exercise the actual controller entry point as well: board freshness is
  // independent of the route observation lease.
  h.controller.setState({connected:true,routeObservationFresh:false,scout:{
    siteFeed:{generatedAt:stamp,scout:board},siteFeedStatus:ok
  }});
  h.controller.renderRouteControls();
  assert.match(status(),/CURRENT · AVAILABLE 1,234/);
  h.controller.setState({connected:true,routeObservationFresh:true,scout:{
    siteFeed:{generatedAt:new Date(Date.now()-301000).toISOString(),scout:board},siteFeedStatus:ok
  }});
  h.controller.renderRouteControls();
  assert.match(status(),/STALE \/ UNVERIFIED/);
}

{
  const h=harness();
  h.node('routeDestination').value='Diaba';
  h.node('routeEfficiency').value='60';
  const plot=h.node('routePlot').onclick();
  await tick();
  assert.equal(h.requests[0].path,'/api/route');
  assert.deepEqual(h.requests[0].body,{action:'plot',mode:'neutron',destination:'Diaba',efficiency:60});
  h.respond(h.requests[0],null,{ok:true,id:'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee',status:'pending'});
  await plot;
  assert.equal(h.node('routeJobId').value,'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee');
  const check=h.node('routeCheck').onclick();
  await tick();
  assert.equal(h.requests[1].path,'/api/route');
  assert.deepEqual(h.requests[1].body,{action:'check',routeId:'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'});
  h.respond(h.requests[1],null,{ok:true,status:'ready',id:'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee',
    waypoints:[{system:'Start'},{system:'Diaba'}],navigationTargetCount:1,destination:'Diaba',ship:'Leaf'});
  await check;
  assert.match(h.node('routePlotStatus').textContent,/Ready/);
  assert.equal(h.requests.length,2,'Plotting and checking must not send activation');
}

{
  const h=harness();
  h.node('routeMode').value='galaxy';
  h.node('routeDestination').value='NGC 2546 Sector UZ-G d10-16';
  h.node('routeEfficiency').value='60';
  const pending=h.node('routePlot').onclick();
  await tick();
  assert.equal(h.requests[0].path,'/api/route');
  assert.deepEqual(h.requests[0].body,{
    action:'plot',mode:'galaxy',destination:'NGC 2546 Sector UZ-G d10-16',efficiency:60,
  });
  h.respond(h.requests[0],null,{ok:true,id:'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee',status:'pending'});
  await pending;
  const check=h.node('routeCheck').onclick();
  await tick();
  h.respond(h.requests[1],null,{ok:true,status:'ready',id:'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee',
    routeType:'galaxy_exact_jumps',fuelStops:1,navigationTargetCount:3,
    waypoints:[{system:'Start'},{system:'Neutron A',neutron:true,fuelInTank:99},
      {system:'Scoop B',fuelStop:true,fuelInTank:7},{system:'End',fuelInTank:120}]});
  await check;
  assert.match(h.node('routePlotStatus').textContent,/1 scheduled fuel stops/);
  h.controller.renderFlightManifest(
    {id:'galaxy-route',routeType:'galaxy_exact_jumps',waypoints:[{system:'Start'},{system:'Scoop B',fuelStop:true},{system:'End'}]},null,{});
  assert.match(h.node('routeManifest').innerHTML,/REFUEL/);
  assert.equal(h.requests.length,2,'Galaxy plotting never activates a route');
}
{
  // Snapshot ordering is independent from HTTP request numbering. A restart
  // may legitimately reset the revision; prior generations cannot return.
  const h=harness(),c=h.controller;
  const a='a'.repeat(32),b='b'.repeat(32);
  assert.equal(c.acceptSnapshotOrder({controllerGeneration:a,controllerRevision:1}),true);
  assert.equal(c.acceptSnapshotOrder({controllerGeneration:a,controllerRevision:3}),true);
  assert.equal(c.acceptSnapshotOrder({controllerGeneration:a,controllerRevision:2}),false);
  assert.equal(c.acceptSnapshotOrder({controllerGeneration:a,controllerRevision:3}),false);
  assert.equal(c.acceptSnapshotOrder({controllerGeneration:b,controllerRevision:1}),true);
  assert.equal(c.acceptSnapshotOrder({controllerGeneration:a,controllerRevision:4}),false);
  assert.equal(c.acceptSnapshotOrder({controllerGeneration:b,controllerRevision:2}),true);
  assert.equal(c.acceptSnapshotOrder({controllerGeneration:b,controllerRevision:1}),false);
  assert.equal(c.acceptSnapshotOrder({controllerGeneration:b,controllerRevision:true}),false);
  const old={routeObservationFresh:true,routeCopyAllowed:true};
  assert.equal(c.acceptSnapshotOrder(old),false);
  assert.equal(old.routeObservationFresh,false);
  assert.equal(old.routeCopyAllowed,false);
  const first=harness().controller,unversioned={routeObservationFresh:true,routeCopyAllowed:true};
  assert.equal(first.acceptSnapshotOrder(unversioned),true);
  assert.equal(unversioned.routeObservationFresh,false);
  assert.equal(unversioned.routeCopyAllowed,false);
  console.log('R5 snapshot revision ordering, restart fence and unversioned route safety passed');
}
{
  const h=harness();
  // Manual clipboard repeat is a single local command to Scout, not plotting.
  const context={sessionId:'session',routeId:'route',activatedAt:'activation',waypointIndex:0,nextSystem:'TEST NEUTRON',commander:'Pilot',shipId:'42',ship:'Ship'};
  h.controller.setState({...h.controller.getState(),connected:true,routeObservationFresh:true,routeCopyAllowed:true,routeCopyContext:context,
    scout:{sessionId:'session',navigation:{active:true,routeId:'route',waypointIndex:0,nextSystem:'TEST NEUTRON'},siteFeed:{navigationRoute:{id:'route',activatedAt:'activation'}}}});
  h.controller.renderRouteControls();
  const copy=h.node('routeCopyNext').onclick();
  await tick();
  assert.equal(h.requests[0].path,'/api/route');
  assert.deepEqual(h.requests[0].body,{action:'copy',routeId:'route',copyContext:context});
  h.respond(h.requests[0],null,{ok:true,queued:true,nextSystem:'TEST NEUTRON'});
  await copy;
  assert.match(h.node('routeNotice').textContent,/Serenity/);
  assert.equal(h.requests.length,1);
  h.controller.setState({...h.controller.getState(),routeObservationFresh:false,routeCopyAllowed:false});
  h.controller.renderRouteControls();
  await h.node('routeCopyNext').onclick();
  assert.equal(h.requests.length,1,'Stale copy must not dispatch another local command');
}
{
  const h=harness();
  h.controller.renderFlightManifest(
    {id:'route-complete',waypoints:[{system:'Start'},{system:'Neutron'},{system:'Diaba'}]},
    null,{routeId:'route-complete',completed:true,waypointIndex:2});
  const marked=h.node('routeManifest').innerHTML;
  assert.equal((marked.match(/is-reached/g)||[]).length,3,
    'Completed manifest must retain reached indicators even after Cloudflare clears active route');
}
{
  // EDDiscovery archive values must be visible without inflating expedition earnings.
  const h=harness();
  h.controller.renderSurveyorDiscovery({
    bodies:[{name:'TEST SYSTEM 1',currentValue:12345,personallyMapped:true,wasDiscovered:false,personallyScanned:true},{name:'Unproved',wasDiscovered:false}],
    eddiscoveryHistory:{verifiedSystemIdentity:true,bodies:[
      {name:'TEST SYSTEM 1',estimatedValue:23456,personallyMapped:true},
      {name:'TEST SYSTEM 2',estimatedValue:null,personallyMapped:false},
    ]},
  });
  const shown=h.node('surveyorDiscoveryRows').innerHTML;
  assert.match(shown,/JOURNAL EST\.<\/strong>|JOURNAL EST\. 12,345 Cr/, 'Journal estimate remains visible');
  assert.match(shown,/EDD HIST\. EST\. 23,456 Cr/, 'Matching historical body retains its EDD value');
  assert.match(shown,/EDD HIST\. EST\. VALUE UNAVAILABLE/, 'Missing EDD values are not silently zero');
  assert.match(shown,/1 \/ 2 bodies/, 'The report discloses history-value coverage');
  assert.match(shown,/Not expedition credits/, 'Historical data must not be framed as new earnings');
  assert.match(shown,/POTENTIAL FIRST DISCOVERY AT SCAN/);
  assert.match(shown,/Unproved<\/strong><small> · JOURNAL: DISCOVERY UNKNOWN/);
  h.controller.renderSurveyorDiscovery({eddiscoveryHistory:{verifiedSystemIdentity:false,bodies:[{name:"Unverified archive",estimatedValue:1000}]}});
  assert.doesNotMatch(h.node('surveyorDiscoveryRows').innerHTML,/Unverified archive|1,000 Cr/);
}

{
  const h=harness();
  h.node('carrierRouteSource').value='Diaba';
  h.node('carrierRouteDestination').value='Colonia';
  h.node('carrierUsedCapacity').value='12500';
  h.node('carrierTankFuel').value='1000';
  h.node('carrierStoredTritium').value='400';
  h.node('carrierDetermineTritium').checked=true;
  const action=h.node('carrierPlot').onclick();
  await tick();
  assert.match(h.node('carrierPlotStatus').textContent,/Submitting carrier route/);
  assert.equal(h.requests.length,1);
  assert.equal(h.requests[0].path,'/api/route');
  assert.deepEqual(h.requests[0].body,{
    action:'plot',mode:'carrier',source:'Diaba',destination:'Colonia',
    usedCapacity:12500,tankFuel:1000,storedTritium:400,determineTritium:true,
  });
  h.respond(h.requests[0],null,{ok:true,id:'cccccccc-dddd-eeee-ffff-111111111111',routeType:'fleet_carrier',source:'Diaba',destination:'Colonia',status:'pending'});
  await action;
  assert.equal(h.node('carrierRouteJobId').value,'cccccccc-dddd-eeee-ffff-111111111111');
  assert.match(h.node('carrierRouteManifest').textContent,/Waiting for CHECK \/ LOAD RESULT/);
  assert.match(h.node('carrierPlotStatus').textContent,/Select CHECK \/ LOAD RESULT/);
  const check=h.node('carrierCheck').onclick();
  await tick();
  assert.deepEqual(h.requests[1].body,{action:'check',routeId:'cccccccc-dddd-eeee-ffff-111111111111',source:'Diaba',destination:'Colonia'});
  h.respond(h.requests[1],null,{
    ok:true,routeType:'fleet_carrier',status:'ready',id:'cccccccc-dddd-eeee-ffff-111111111111',
    source:'Diaba',destination:'Colonia',totalDistance:600,totalTritiumUsed:157,
    tankFuel:1000,storedTritium:400,restockStops:1,
    waypoints:[
      {system:'Diaba',distance:0,fuelUsed:0,fuelInTank:1000},
      {system:'X <danger>',distance:400,fuelUsed:94,fuelInTank:906,mustRestock:true,restockAmount:70,hasIcyRing:true},
      {system:'Colonia',distance:200,fuelUsed:63,fuelInTank:843},
    ],
  });
  await check;
  assert.match(h.node('carrierRouteSummary').innerHTML,/157 t/);
  assert.match(h.node('carrierRouteSummary').innerHTML,/Estimated Tritium burn/);
  assert.match(h.node('carrierRouteSummary').innerHTML,/Carrier jumps/);
  assert.match(h.node('carrierRouteSummary').innerHTML,/Total distance/);
  assert.match(h.node('carrierRouteSummary').innerHTML,/ROUTE SUMMARY/);
  assert.doesNotMatch(h.node('carrierRouteSummary').innerHTML,/Spansh burn/);
  assert.match(h.node('carrierRouteManifest').innerHTML,/&lt;danger&gt;/);
  assert.match(h.node('carrierRouteManifest').innerHTML,/RESTOCK/);
  assert.match(h.node('carrierRouteManifest').innerHTML,/COPY TO PC/);
  assert.match(h.node('carrierRouteManifest').innerHTML,/data-carrier-copy-index="1"/);
  assert.equal(h.requests.length,2,'Fleet Carrier plotting is preview-only');
  const copyButton={
    disabled:false,
    getAttribute(key){return key==='data-carrier-copy-index'?'1':null},
  };
  const copy=h.node('carrierRouteManifest').onclick({
    target:{closest(selector){return selector==='[data-carrier-copy-index]'?copyButton:null}},
  });
  await tick();
  assert.equal(h.requests[2].path,'/api/clipboard/system');
  assert.deepEqual(h.requests[2].body,{action:'copy_to_pc',system:'X <danger>'});
  assert.equal(copyButton.disabled,true,'Copy button disables while sending');
  h.respond(h.requests[2],null,{ok:true,system:'X <danger>'});
  await copy;
  assert.equal(copyButton.disabled,false);
  assert.match(h.node('carrierCopyNotice').textContent,/Copied X <danger> to this PC/);
  assert.equal(h.requests.length,3,'One explicit copy command per button tap');

  // Starting a carrier journey persists the loaded route (origin completed),
  // then one large tap-target checkbox confirms only the next hop.
  const journeyStart=h.node('carrierJourneyStart').onclick();
  await tick();
  assert.equal(h.requests[3].path,'/api/carrier-journey');
  assert.equal(h.requests[3].body.action,'start');
  assert.equal(h.requests[3].body.route.source,'Diaba');
  const activeJourney={
    id:'cccccccc-dddd-eeee-ffff-111111111111',status:'active',
    routeType:'fleet_carrier',source:'Diaba',destination:'Colonia',
    completedIndex:0,completedJumps:0,totalJumps:2,remainingJumps:2,
    nextSystem:'X <danger>',totalDistance:600,totalTritiumUsed:157,estimatedTritiumRemaining:157,
    waypoints:[
      {system:'Diaba',distance:0,fuelUsed:0,fuelInTank:1000},
      {system:'X <danger>',distance:400,fuelUsed:94,fuelInTank:906},
      {system:'Colonia',distance:200,fuelUsed:63,fuelInTank:843},
    ],cooldown:{status:'unknown'},
  };
  h.respond(h.requests[3],null,{ok:true,carrierJourney:activeJourney});
  await journeyStart;
  assert.match(h.node('carrierRouteManifest').innerHTML,/is-done/);
  assert.match(h.node('carrierRouteManifest').innerHTML,/data-carrier-complete-index="1"/);
  assert.match(h.node('carrierRouteManifest').innerHTML,/MARK ARRIVED/);
  assert.match(h.node('carrierJourneyStatus').textContent,/0 \/ 2 jumps/);

  h.controller.setState({connected:true,carrierJourney:{
    ...activeJourney,cooldown:{status:'scheduled',estimated:true,remainingSeconds:5400,
      departureAt:'2026-10-27T10:34:00Z'},
    scheduledDepartureAt:'2026-10-27T10:34:00Z',
  }});
  h.controller.renderCarrierRoute();
  assert.match(h.node('carrierJourneyCooldown').textContent,/JUMP PLOTTED/);
  assert.match(h.node('carrierJourneyCooldown').textContent,/01:30:00/);
  assert.match(h.node('carrierJourneyCooldown').textContent,/Estimate from journal schedule/);
  h.controller.setState({connected:true,carrierJourney:{
    ...activeJourney,cooldown:{status:'estimated_cooldown',estimated:true,
      remainingSeconds:225,readyAt:'2026-10-27T10:39:00Z'},
  }});
  h.controller.renderCarrierRoute();
  assert.match(h.node('carrierJourneyCooldown').textContent,/CARRIER COOLDOWN \(EST\.\)/);
  assert.match(h.node('carrierJourneyCooldown').textContent,/03:45/);
  h.controller.setState({connected:true,carrierJourney:{
    ...activeJourney,cooldown:{status:'estimated_ready',estimated:true,remainingSeconds:0,
      flashReady:true,readyAt:'2026-10-27T10:39:00Z'},
  }});
  h.controller.renderCarrierRoute();
  assert.match(h.node('carrierJourneyCooldown').textContent,/ESTIMATED READY/);
  assert.match(h.node('carrierJourneyCooldown').textContent,/Confirm in Carrier Management/);
  assert.equal(h.node('carrierJourneyCooldown').classList.contains('ready'),true);

  // Carrier phases are a distinct persistent feed, even if the old route
  // is completed. New plotting must immediately replace an old ready status.
  const completedJourney={
    ...activeJourney,status:'completed',completedIndex:2,completedJumps:2,
    remainingJumps:0,nextSystem:'',estimatedTritiumRemaining:0,
    cooldown:{status:'ready',remainingSeconds:0,flashReady:false},
  };
  h.controller.setState({connected:true,carrierJourney:completedJourney,carrierLive:{
    status:'plotted',label:'JUMP PLOTTED',remainingSeconds:1020,estimated:true,
    padStatus:'upcoming',padRemainingSeconds:820,destinationSystem:'New System',
  }});
  h.controller.renderCarrierRoute();
  assert.match(h.node('carrierJourneyCooldown').textContent,/JUMP PLOTTED/);
  assert.doesNotMatch(h.node('carrierJourneyCooldown').textContent,/COOLDOWN COMPLETE/);
  assert.match(h.node('carrierPadLockdown').textContent,/PAD LOCKDOWN IN 13:40/);
  assert.equal(h.node('carrierPadLockdown').classList.contains('active'),true);
  h.controller.setState({connected:true,carrierJourney:completedJourney,carrierLive:{
    status:'lockdown',label:'PAD LOCKDOWN · JUMP IMMINENT',remainingSeconds:200,
    padStatus:'locked',padRemainingSeconds:0,estimated:true,
  }});
  h.controller.renderCarrierRoute();
  assert.match(h.node('carrierJourneyCooldown').textContent,/PAD LOCKDOWN/);
  assert.match(h.node('carrierPadLockdown').textContent,/No landing or takeoff/);
  h.controller.setState({connected:true,carrierJourney:completedJourney,carrierLive:{
    status:'transit',label:'IN TRANSIT (EST.)',remainingSeconds:50,
    padStatus:'locked',padRemainingSeconds:0,estimated:true,
  }});
  h.controller.renderCarrierRoute();
  assert.match(h.node('carrierJourneyCooldown').textContent,/IN TRANSIT/);
  h.controller.setState({connected:true,carrierJourney:completedJourney,carrierLive:{
    status:'cooldown',label:'CARRIER COOLDOWN',remainingSeconds:225,
    padStatus:'open',estimated:false,
  }});
  h.controller.renderCarrierRoute();
  assert.match(h.node('carrierJourneyCooldown').textContent,/03:45/);
  assert.equal(h.node('carrierPadLockdown').textContent,'');
  h.controller.setState({connected:true,carrierJourney:completedJourney,carrierLive:{
    status:'ready',label:'COOLDOWN COMPLETE · READY TO JUMP',remainingSeconds:0,
    padStatus:'open',flashReady:true,estimated:false,
  }});
  h.controller.renderCarrierRoute();
  assert.match(h.node('carrierJourneyCooldown').textContent,/COOLDOWN COMPLETE/);
  assert.equal(h.node('carrierJourneyCooldown').classList.contains('ready'),true);


  // Return from the completed route status fixture to test sequential marking.
  h.controller.setState({connected:true,carrierJourney:activeJourney});
  h.controller.renderCarrierRoute();
  const checkbox={
    checked:true,
    getAttribute(key){return key==='data-carrier-complete-index'?'1':null},
  };
  const confirmJump=h.node('carrierRouteManifest').onchange({target:checkbox});
  await tick();
  assert.equal(h.requests[4].path,'/api/carrier-journey');
  assert.deepEqual(h.requests[4].body,{action:'confirm',index:1});
  h.respond(h.requests[4],null,{ok:true,carrierJourney:{
    ...activeJourney,completedIndex:1,completedJumps:1,remainingJumps:1,
    nextSystem:'Colonia',estimatedTritiumRemaining:63,completedVia:'manual',
    cooldown:{status:'cooldown',remainingSeconds:225,readyAt:'2026-10-27T10:38:00Z'},
  }});
  await confirmJump;
  assert.match(h.node('carrierJourneyCooldown').textContent,/03:45/);
  assert.match(h.node('carrierRouteManifest').innerHTML,/is-next/);
  assert.match(h.node('carrierRouteManifest').innerHTML,/Completed/);


}
{
  const h=harness();
  h.node('carrierRouteSource').value='Diaba';
  h.node('carrierRouteDestination').value='Colonia';
  h.node('carrierUsedCapacity').value='100';
  h.node('carrierTankFuel').value='1000';
  h.node('carrierStoredTritium').value='120';
  await h.node('carrierPlot').onclick();
  assert.equal(h.requests.length,0,'Invalid capacity and stock are blocked on the iPad');
}


{
  const h=harness();
  const clipboardActions=[
    ['pcPasteCarrierSource','carrierRouteSource','Diaba'],
    ['pcPasteCarrierDestination','carrierRouteDestination','Colonia'],
    ['pcPasteShipDestination','routeDestination','NGC 2546 Sector UZ-G d10-16'],
  ];
  for(const [buttonId,inputId,system] of clipboardActions){
    const action=h.node(buttonId).onclick();
    await tick();
    const request=h.requests.at(-1);
    assert.equal(request.path,'/api/clipboard/system');
    assert.deepEqual(request.body,{});
    h.respond(request,null,{ok:true,system});
    await action;
    assert.equal(h.node(inputId).value,system);
  }
  assert.equal(h.requests.length,3,'Each paste is one manual request, never background polling');
  assert.match(h.node('routePlotStatus').textContent,/Pasted from this PC/);
}


// A ready plan survives a HUD executable upgrade/reload without the cloud job.
{
  const h=harness();
  const restoration=h.controller.restoreSavedCarrierPlan();
  await tick();
  assert.equal(h.requests.length,1);
  assert.equal(h.requests[0].path,'/api/carrier-saved-route');
  assert.equal(h.requests[0].body,null,'Saved routes are read locally, not written or replotted');
  h.respond(h.requests[0],null,{ok:true,route:{
    ok:true,id:'aaaaaaaa-bbbb-cccc-dddd-111111111111',status:'ready',
    routeType:'fleet_carrier',source:'Diaba',destination:'Colonia',
    usedCapacity:12000,tankFuel:1000,storedTritium:440,determineTritium:true,
    totalDistance:800,totalTritiumUsed:210,restockStops:0,
    waypoints:[
      {system:'Diaba',distance:0,fuelUsed:0,fuelInTank:1000},
      {system:'Midway',distance:400,fuelUsed:108,fuelInTank:892},
      {system:'Colonia',distance:400,fuelUsed:102,fuelInTank:790},
    ],
  },pending:null});
  await restoration;
  assert.equal(h.node('carrierRouteJobId').value,'aaaaaaaa-bbbb-cccc-dddd-111111111111');
  assert.equal(h.node('carrierRouteSource').value,'Diaba');
  assert.equal(h.node('carrierRouteDestination').value,'Colonia');
  assert.equal(h.node('carrierUsedCapacity').value,'12000');
  assert.equal(h.node('carrierStoredTritium').value,'440');
  assert.match(h.node('carrierRouteSummary').innerHTML,/Colonia/);
  assert.match(h.node('carrierRouteManifest').innerHTML,/Midway/);
  assert.match(h.node('carrierPlotStatus').textContent,/saved carrier route restored/i);
  await h.controller.restoreSavedCarrierPlan();
  assert.equal(h.requests.length,1,'Full manifest is retrieved once, not every state poll');

  // Restored plan is usable immediately to START; Spansh is not called again.
  const start=h.node('carrierJourneyStart').onclick();
  await tick();
  assert.equal(h.requests[1].path,'/api/carrier-journey');
  assert.equal(h.requests[1].body.action,'start');
  assert.equal(h.requests[1].body.route.waypoints[1].system,'Midway');
  h.respond(h.requests[1],null,{ok:true,carrierJourney:{
    id:'aaaaaaaa-bbbb-cccc-dddd-111111111111',status:'active',
    routeType:'fleet_carrier',source:'Diaba',destination:'Colonia',
    completedIndex:0,completedJumps:0,totalJumps:2,remainingJumps:2,
    nextSystem:'Midway',totalDistance:800,totalTritiumUsed:210,estimatedTritiumRemaining:210,
    waypoints:[
      {system:'Diaba',distance:0,fuelUsed:0,fuelInTank:1000},
      {system:'Midway',distance:400,fuelUsed:108,fuelInTank:892},
      {system:'Colonia',distance:400,fuelUsed:102,fuelInTank:790},
    ],cooldown:{status:'unknown'},
  }});
  await start;
  assert.match(h.node('carrierRouteManifest').innerHTML,/is-done/);
}

// A pending ID can also be restored without erasing the last ready plan.
{
  const h=harness(), restore=h.controller.restoreSavedCarrierPlan();
  await tick();
  h.respond(h.requests[0],null,{ok:true,route:null,
    pending:{id:'aaaaaaaa-bbbb-cccc-dddd-222222222222',source:'Diaba',destination:'Colonia'}});
  await restore;
  assert.equal(h.node('carrierRouteJobId').value,'aaaaaaaa-bbbb-cccc-dddd-222222222222');
  assert.match(h.node('carrierPlotStatus').textContent,/CHECK \/ LOAD RESULT/);
  assert.equal(h.requests.length,1,'No background cloud fetch is required to restore pending ID');
}



// Regression: a completed old carrier route must NEVER override a new plot
// from 10-16 to the Bubble. Previously this always showed the old systems
// because renderCarrierRoute prioritized carrierJourney over carrierRoute.
{
  const h=harness(),oldId='11111111-1111-1111-1111-111111111111',
    newId='22222222-2222-2222-2222-222222222222',
    home='NGC 2546 Sector UZ-G d10-16',bubble='Sol';
  h.node('carrierUsedCapacity').value='16000';
  h.node('carrierTankFuel').value='1000';
  h.node('carrierStoredTritium').value='400';
  h.node('carrierRouteSource').value='Diaba';
  h.node('carrierRouteDestination').value='Colonia';
  h.node('carrierRouteJobId').value=oldId;
  const oldJourney={
    id:oldId,routeType:'fleet_carrier',status:'completed',
    source:'Diaba',destination:'Colonia',completedIndex:1,
    totalJumps:1,completedJumps:1,remainingJumps:0,paused:false,
    nextSystem:'',remainingDistance:0,estimatedTritiumRemaining:0,
    totalDistance:500,totalTritiumUsed:119,completedVia:'manual',
    waypoints:[
      {system:'Diaba',distance:0,fuelUsed:0,fuelInTank:1000},
      {system:'Colonia',distance:500,fuelUsed:119,fuelInTank:881},
    ],cooldown:{status:'ready',remainingSeconds:0},
  };
  h.controller.setState({connected:true,carrierJourney:oldJourney});
  h.controller.renderCarrierRoute();
  assert.match(h.node('carrierRouteManifest').innerHTML,/Colonia/);

  h.node('carrierRouteSource').value=home;
  h.node('carrierRouteDestination').value=bubble;
  h.node('carrierRouteSource').oninput();
  h.node('carrierRouteDestination').oninput();
  assert.equal(h.node('carrierRouteSummary').innerHTML,'',
    'Typing new systems immediately hides stale completed route summary');
  assert.doesNotMatch(h.node('carrierRouteManifest').innerHTML,/Colonia/,
    'Old route must not appear as the new route');

  const plotted=h.node('carrierPlot').onclick();
  await tick();
  assert.equal(h.requests[0].path,'/api/route');
  assert.equal(h.requests[0].body.source,home);
  assert.equal(h.requests[0].body.destination,bubble);
  h.respond(h.requests[0],null,{
    ok:true,routeType:'fleet_carrier',id:newId,status:'pending',
    source:home,destination:bubble,
  });
  await plotted;
  assert.equal(h.node('carrierRouteJobId').value,newId);
  assert.equal(h.node('carrierRouteManifest').innerHTML,'',
    'New route submission clears the prior completed manifest');
  assert.match(h.node('carrierRouteManifest').textContent,/CHECK \/ LOAD RESULT/);
  assert.doesNotMatch(h.node('carrierRouteManifest').textContent,/Colonia/);
  assert.match(h.node('carrierPlotStatus').textContent,/NEW route submitted/);

  const checked=h.node('carrierCheck').onclick();
  await tick();
  assert.deepEqual(h.requests[1].body,{action:'check',routeId:newId,source:home,destination:bubble});
  h.respond(h.requests[1],null,{
    ok:true,routeType:'fleet_carrier',id:newId,status:'ready',
    source:home,destination:bubble,totalDistance:300,totalTritiumUsed:77,
    tankFuel:1000,storedTritium:400,restockStops:0,
    waypoints:[
      {system:home,distance:0,fuelUsed:0,fuelInTank:1000},
      {system:'LHS 3447',distance:300,fuelUsed:77,fuelInTank:923},
      {system:bubble,distance:0,fuelUsed:0,fuelInTank:923},
    ],
  });
  await checked;
  assert.match(h.node('carrierRouteSummary').innerHTML,/Sol/);
  assert.match(h.node('carrierRouteManifest').innerHTML,/LHS 3447/);
  assert.doesNotMatch(h.node('carrierRouteManifest').innerHTML,/Colonia/);
  assert.doesNotMatch(h.node('carrierRouteManifest').innerHTML,/is-done/,
    'Completed markings from OLD journey must not bleed into new route');
  assert.equal(h.controller.getState().carrierJourney.id,oldId,
    'Older completed journey remains saved and untouched');
  const button={disabled:false,getAttribute:key=>key==='data-carrier-copy-index'?'1':null};
  const copy=h.node('carrierRouteManifest').onclick({target:{
    closest:selector=>selector==='[data-carrier-copy-index]'?button:null,
  }});
  await tick();
  assert.deepEqual(h.requests[2].body,{action:'copy_to_pc',system:'LHS 3447'},
    'Copy to PC must use the CURRENT, visible route');
  h.respond(h.requests[2],null,{ok:true,system:'LHS 3447'});
  await copy;
}

// A stale Route ID cannot quietly load old waypoints into a new system pair.
{
  const h=harness(),oldId='11111111-1111-1111-1111-111111111111';
  h.node('carrierRouteSource').value='NGC 2546 Sector UZ-G d10-16';
  h.node('carrierRouteDestination').value='Sol';
  h.node('carrierRouteJobId').value=oldId;
  const checking=h.node('carrierCheck').onclick();
  await tick();
  assert.deepEqual(h.requests[0].body,{
    action:'check',routeId:oldId,source:'NGC 2546 Sector UZ-G d10-16',
    destination:'Sol',
  });
  h.respond(h.requests[0],null,{
    ok:true,routeType:'fleet_carrier',status:'ready',id:oldId,
    source:'Diaba',destination:'Colonia',
  });
  await checking;
  assert.equal(h.node('carrierRouteSummary').innerHTML,'');
  assert.match(h.node('carrierPlotStatus').textContent,/belongs to Diaba → Colonia/);
  assert.match(h.node('carrierPlotStatus').textContent,/PLOT CARRIER ROUTE/);
}

// A pending newer route overrides an older saved preview's input fields
// during restoration, but the older preview stays archived.
{
  const h=harness(),restore=h.controller.restoreSavedCarrierPlan();
  await tick();
  h.respond(h.requests[0],null,{ok:true,route:{
    ok:true,id:'11111111-1111-1111-1111-111111111111',status:'ready',
    routeType:'fleet_carrier',source:'Diaba',destination:'Colonia',
    usedCapacity:14000,tankFuel:1000,storedTritium:100,
    totalDistance:500,totalTritiumUsed:119,
    waypoints:[{system:'Diaba',fuelUsed:0,distance:0},
               {system:'Colonia',fuelUsed:119,distance:500}],
  },pending:{id:'22222222-2222-2222-2222-222222222222',
    source:'NGC 2546 Sector UZ-G d10-16',destination:'Sol'}});
  await restore;
  assert.equal(h.node('carrierRouteSource').value,'NGC 2546 Sector UZ-G d10-16');
  assert.equal(h.node('carrierRouteDestination').value,'Sol');
  assert.equal(h.node('carrierRouteJobId').value,'22222222-2222-2222-2222-222222222222');
  assert.equal(h.node('carrierRouteSummary').innerHTML,'');
  assert.doesNotMatch(h.node('carrierRouteManifest').innerHTML,/Colonia/);
}

// A delayed save-restore request must not overwrite inputs entered on iPad.
{
  const h=harness(),restore=h.controller.restoreSavedCarrierPlan();
  await tick();
  h.node('carrierRouteSource').value='NGC 2546 Sector UZ-G d10-16';
  h.node('carrierRouteSource').oninput();
  h.respond(h.requests[0],null,{ok:true,route:{
    ok:true,id:'11111111-1111-1111-1111-111111111111',
    routeType:'fleet_carrier',status:'ready',
    source:'Diaba',destination:'Colonia',waypoints:[],
  }});
  await restore;
  assert.equal(h.node('carrierRouteSource').value,'NGC 2546 Sector UZ-G d10-16');
  assert.equal(h.node('carrierRouteJobId').value,'');
}

// Expedition pre-start recovery: show escaped labels and send only selected
// body IDs with the current system address, never a user-entered credit value.
{
  const h=harness();
  const scan={system:{address:'987'},expedition:{
    active:true,existingDataExcluded:false,estimate:0,countedScans:0,countedMaps:0,
    prestartCandidates:[{bodyId:'7',name:'<Test World>',estimatedValue:3000000,
                         observedAt:'2026-11-07T18:00:00Z'}]
  }};
  h.controller.setState({scout:{exploration:scan}});
  h.controller.renderSurveyorControls();
  assert.match(h.node('surveyorPrestartRows').innerHTML,/&lt;Test World&gt;/);
  assert.doesNotMatch(h.node('surveyorPrestartRows').innerHTML,/<Test World>/);
  h.node('surveyorPrestartRows').querySelectorAll=()=>[{value:'7'}];
  h.node('surveyorIncludePrevious').onclick();
  await tick();
  assert.equal(h.requests[0].path,'/api/surveyor');
  assert.deepEqual(h.requests[0].body,{action:'include_previous',
    value:{systemAddress:'987',bodyIds:['7']}});
  h.respond(h.requests[0],null,{ok:true,exploration:{
    ...scan,expedition:{...scan.expedition,estimate:3000000,
      countedScans:1,prestartCandidates:[]}
  }});
  await tick();
  assert.match(h.node('surveyorExpeditionNotice').textContent,/previous scans added/i);
  assert.equal(h.controller.getState().scout.exploration.expedition.estimate,3000000);
}
// Historical fallback must display exclusion and scan counts without live controls.
{
  const h=harness();
  const scan={historicalOnly:true,system:{name:'Diaba',address:'987'},expedition:{
    historicalOnly:true,active:true,existingDataExcluded:true,estimate:500,countedScans:2,countedMaps:1
  }};
  h.controller.setState({scout:{exploration:scan}});
  h.controller.renderSurveyorControls();
  assert.match(h.node('surveyorExpeditionStatus').textContent,/READ ONLY.*PRIOR DATA EXCLUDED.*2 scans \/ 1 maps/);
  for(const id of ['surveyorStart','surveyorEnd','surveyorMark','surveyorUndo','surveyorIncludePrevious'])assert.equal(h.node(id).disabled,true);
  h.node('surveyorUndo').onclick();
  await tick();
  assert.equal(h.requests.length,0);
  h.controller.setState({scout:{exploration:{...scan,historicalOnly:false,expedition:{...scan.expedition,historicalOnly:false}}}});
  h.controller.renderSurveyorControls();
  assert.equal(h.node('surveyorUndo').disabled,false);
}

console.log('✓ Shipped HUD controller serializes controls, preserves assignments, recovers after errors and displays HTTP/cache/renderer diagnostics');

// The automatic Raven poll never inserts a refresh notification or changes the project list.
{
  const h=harness();
  const cart={enabled:true,reportingEnabled:true,updatedAt:"2026-11-27T05:00:00Z",projects:[{id:"a",name:"Build A"}],remaining:50};
  const update=extra=>{h.controller.setState({connected:true,scout:{colonization:{...cart,...extra}}});h.controller.renderRavenCart()};
  update({refreshing:false});
  const rows=h.node("ravenProjects").innerHTML;
  const status=h.node("ravenStatus").textContent;
  update({refreshing:true});
  assert.equal(h.node("ravenNotice").textContent,"");
  assert.equal(h.node("ravenStatus").textContent,status);
  assert.equal(h.node("ravenProjects").innerHTML,rows);
  assert.equal(h.node("ravenRefresh").disabled,false);
  update({updatedAt:"2026-11-27T05:01:00Z",refreshing:false});
  assert.equal(h.node("ravenNotice").textContent,"");
  h.controller.setRavenManualRefresh({before:cart.updatedAt,started:Date.now(),requested:true});
  update({refreshing:true});
  assert.equal(h.node("ravenRefresh").disabled,true);
  update({updatedAt:"2026-11-27T05:01:00Z",refreshing:false});
  assert.equal(h.node("ravenNotice").textContent,"Raven refreshed");
  h.controller.expireRavenNotice();
  update({updatedAt:"2026-11-27T05:01:00Z",refreshing:false});
  assert.equal(h.node("ravenNotice").textContent,"");
  update({deliveryPending:true});
  assert.match(h.node("ravenStatus").textContent,/Confirming with Raven/);
  update({deliveryPending:false});
  assert.doesNotMatch(h.node("ravenStatus").textContent,/Confirming with Raven/);
  update({error:"Network failed",stale:true});
  assert.match(h.node("ravenStatus").textContent,/Network failed/);
  assert.equal(h.node("ravenNotice").textContent,"");
  assert.ok(html.indexOf('id="ravenSummary"')<html.indexOf('id="ravenNotice"'));
}
console.log("✓ Quiet background Raven refresh, manual-only feedback and stable list");

{
  const h=harness();
  const project={id:"typed",name:"Hayden Vision",buildType:"eupraxia",system:"Diaba"};
  for(const source of ["raven","manual"]){
    h.controller.setState({connected:true,scout:{colonization:{enabled:true,source,projects:[project],availableProjects:[project]}}});
    h.controller.renderRavenCart();
    assert.match(h.node("ravenProjects").innerHTML,/Hayden Vision \(Eupraxia\)/);
  }
  assert.ok(html.includes("COLONIZATION LOGISTICS"));
}

{
  const h=harness();
  h.controller.setState({connected:true,scout:{ship:{type:"Panther Clipper Mk II"},colonization:{enabled:true,projects:[{system:"Diaba"}],rows:[{key:"steel",name:"Steel",need:10}]}}});
  h.controller.renderSourcingControls();
  assert.equal(h.node("sourcingSystem").value,"Diaba");
  assert.match(h.node("sourcingCommodity").innerHTML,/Steel/);
  assert.equal(h.node("sourcingPad").value,"3");
  assert.equal(h.node("sourcingSearch").disabled,false);
  assert.equal(h.requests.length,0);
}

{
  const h=harness();
  h.controller.setState({connected:true,scout:{system:{name:"Sol"},colonization:{enabled:true,projects:[{system:"Diaba"}],availableProjects:[{system:"Achenar"},{system:"Diaba"}],rows:[{key:"steel",name:"Steel",need:10}]}}});
  h.controller.renderSourcingControls();
  assert.match(h.node("sourcingSystem").innerHTML,/Achenar/);
  assert.equal(h.node("sourcingSystem").value,"Diaba");
  h.node("sourcingReference").value="custom";
  h.node("sourcingCustomSystem").value="Shinrarta Dezhra";
  h.controller.renderSourcingControls();
  assert.equal(h.node("sourcingSearch").disabled,false);
  assert.equal(h.node("sourcingCustomRow").style.display,"");
  assert.equal(h.node("sourcingSystemRow").style.display,"none");
  assert.match(html,/id="sourcingPaste"/);
  assert.match(html,/<option value="0">Any<\/option>/);
}

{
  const h=harness();
  const material={key:"steel",name:"Steel",need:20,stock:20,price:100};
  const common={station:"Common",system:"Diaba",distance:1.234,arrival:123.1,pad:3,materials:[material],matched:1,covered:20,averagePrice:100,updatedAt:new Date().toISOString()};
  const rare={...common,station:"Rare",distance:2.1,arrival:null,planOrder:1,planOptimal:true,planCollect:{steel:20}};
  h.controller.setSourcingResult({status:"complete",request:{system:"Diaba",radius:50,needs:{steel:{name:"Steel",quantity:20}}},results:[common,rare]});
  h.controller.renderSourcingResults();
  const output=h.node("sourcingResults").innerHTML;
  assert.match(output,/Recommended collection · 1 stop/);
  assert.match(output,/All required quantities covered/);
  assert.match(output,/2\.10 LY · — Ls/);
  assert.match(output,/1\.24 LY · 124 Ls/);
  assert.ok(output.indexOf("Stop 1 · Rare")<output.indexOf("Alternative stations"));
  assert.ok(output.indexOf("Alternative stations")<output.indexOf("Common"));
  h.controller.setSourcingResult({status:"failed",request:{system:"Diaba",radius:50,needs:{steel:{name:"Steel",quantity:20}}},results:[],failedQueries:["steel"],historicalResults:[common]});
  h.controller.renderSourcingResults();
  const historical=h.node("sourcingResults").innerHTML;
  assert.match(historical,/Historical local market backup/);
  assert.match(historical,/Past stock/);
  assert.match(historical,/Past Cr\/t/);
  assert.match(historical,/not confirmed/);
  assert.doesNotMatch(historical,/Recommended collection|All required quantities covered/);
}

{
  const h=harness();
  const ids=["SetSpeedZero","SetSpeed25","SetSpeed50","SetSpeed75","SetSpeed100","UI_Up","UI_Down","UI_Left","UI_Right","UI_Select","UI_Back","UseBoostJuice"];
  const actions=ids.map(id=>({id,label:id,binding:"K",profile:"Navigation",group:"Test",origin:"imported"}));
  h.controller.setDeck(actions);
  const display=h.node("deckControls").innerHTML;
  assert.match(display,/deck-nav-layout/);
  assert.match(display,/deck-dpad/);
  assert.ok(display.indexOf('data-deck-send="SetSpeed100"')<display.indexOf('data-deck-send="SetSpeedZero"'));
  for(const id of ids)assert.equal(display.split('data-deck-send="'+id+'"').length,2);
  assert.equal(h.controller.deckEnqueue("UI_Up",false),true);
  assert.equal(h.controller.deckEnqueue("UI_Down",false),true);
  assert.equal(h.controller.deckEnqueue("UI_Left",false),true);
  assert.equal(h.controller.deckEnqueue("UI_Up",true),false,"repeat never queues");
  await drain(h,ids.slice(5,8).map(id=>({path:"/api/ship-deck",body:{action:"send",id,binding:"K"}})));
  assert.equal(h.requests.length,3);
}
{
  const h=harness();
  h.controller.setDeck([{id:"UI_Up",label:"Up",binding:"UP",profile:"Navigation",group:"UI",origin:"imported"}]);
  const button={disabled:false,getAttribute:()=>"UI_Up",classList:{add(){},remove(){}}};
  assert.equal(h.controller.deckStartHold(button,1),true);
  await tick();
  assert.equal(h.requests.length,1);
  h.respond(h.requests[0]);
  await tick();
  await new Promise(resolve=>setTimeout(resolve,390));
  assert.equal(h.requests.length,2,"hold repeats once after threshold");
  h.controller.deckStopHold(1);
  h.respond(h.requests[1]);
  await new Promise(resolve=>setTimeout(resolve,180));
  assert.equal(h.requests.length,2,"release stops further commands");
}
{
  const h=harness();
  h.controller.setDeck([{id:"UI_Up",label:"Up",binding:"UP",profile:"Navigation",group:"UI",origin:"imported"}]);
  h.controller.deckEnqueue("UI_Up",false);
  h.controller.deckEnqueue("UI_Up",false);
  h.controller.deckCancelInputs();
  h.respond(h.requests[0]);
  await tick();
  assert.equal(h.requests.length,1,"pending input discarded on context change");
}
console.log("✓ Ship deck cross layout, ordered rapid taps, no repeat backlog and release cancellation");
{
  const storage=new Map(),h=harness(storage);
  const bindings={CameraSuiteToggle:"F11",ToggleFreeCam:"K",QuitCamera:"U",FixCameraRelativeToggle:"Y",ToggleAdvanceMode:"T",FreeCamToggleHUD:"J",FreeCamSpeedDec:"NUMPADSUBTRACT",FreeCamSpeedInc:"NUMPADADD",HeadLookToggle:"H",HeadLookReset:"R",VanityCameraScrollLeft:"LEFT",VanityCameraScrollRight:"RIGHT"};
  const actions=Object.entries(bindings).map(([id,binding])=>({id,binding,label:id,profile:"Camera",group:"Camera",origin:"imported"}));
  h.controller.setDeck(actions);h.controller.setDeckProfile("Camera");
  const markup=h.node("deckControls").innerHTML;
  assert.match(markup,/deck-camera-layout/);assert.match(markup,/PHOTO SETUP/);assert.match(markup,/\+3 speed/);
  for(const id of Object.keys(bindings))assert.equal(markup.split('data-deck-send="'+id+'"').length,2);
  const run=h.controller.deckRunPhoto();await tick();
  assert.equal(h.requests.length,1);
  assert.deepEqual(h.requests[0].body,{action:"photo_setup",bindings:{CameraSuiteToggle:"F11",FreeCamToggleHUD:"J",ToggleAdvanceMode:"T",FreeCamSpeedInc:"NUMPADADD"},speedSteps:3,enterFree:false});
  await h.controller.deckRunPhoto();assert.equal(h.requests.length,1);
  h.respond(h.requests[0]);await run;
  h.node("deckControls").onchange({target:{id:"deckPhotoSpeed",value:"5"}});
  h.node("deckControls").onchange({target:{id:"deckPhotoFree",checked:true}});
  assert.deepEqual(JSON.parse(storage.get("mongrelPhotoSetup")),{speed:5,enterFree:true});
  const next=h.controller.deckRunPhoto();await tick();
  assert.equal(h.requests[1].body.speedSteps,5);assert.equal(h.requests[1].body.enterFree,true);
  assert.equal(h.requests[1].body.bindings.ToggleFreeCam,"K");
  h.respond(h.requests[1],"elite_focus_changed");await next;
  assert.match(h.node("deckNotice").textContent,/Photo Setup stopped/);
  h.controller.setDeck(actions.filter(a=>a.id!=="FreeCamToggleHUD"));
  await h.controller.deckRunPhoto();assert.equal(h.requests.length,2);
}
console.log("✓ Camera deck layout, bounded one-shot photo request, persisted options, missing mapping and partial failure handling");

{
  const h=harness();
  h.controller.setState({connected:true,scout:{system:{name:"Test",address:"123"},status:{systemAddress:"123",destination:{name:"Port",systemAddress:"123"}}}});
  h.controller.setDataReport({address:"123",status:"available",fetchedAt:Date.now()/1000,data:{stations:[{name:"Port",type:"Orbis",economies:[{name:"Industrial",percent:65}],services:["Repair"]}],factions:[],bodies:[]}});
  h.node("dataStations").onclick();
  assert.match(h.node("dataDirectory").innerHTML,/Port/);
  assert.match(h.node("dataTarget").innerHTML,/65%/);
  assert.match(h.node("dataTarget").innerHTML,/Repair/);
  h.controller.openDataDetail("stations",0);
  assert.match(h.node("dataDetail").innerHTML,/Orbis station schematic/);
  assert.notEqual(h.controller.dataArtwork("Orbis"),h.controller.dataArtwork("Coriolis"));
  h.controller.setState({connected:true,scout:{system:{name:"Other",address:"456"},status:{systemAddress:"456",destination:{name:"Port",systemAddress:"123"}}}});
  h.controller.renderDataDisplay();
  assert.doesNotMatch(h.node("dataTarget").innerHTML,/65%/);
  assert.equal(h.node("dataOverlay").classList.contains("hidden"),true);
}
console.log("✓ Data display station detail, type artwork and system scope");

{
  const h=harness();
  const body={name:"Test 3",type:"High metal content world",distance:123.43,gravity:2.02,temperature:612.99,landable:true,rings:[{name:"Test 3 A Ring",type:"Metallic"}],signals:{"$PlanetaryMiningLocation_Name;":17,"$SAA_SignalType_Geological;":3,"$SAA_SignalType_Human;":5}};
  const out=h.controller.dataBody(body);
  assert.match(out,/High Metal Content World/);assert.match(out,/Mining Locations/);assert.match(out,/Geological/);assert.match(out,/Human/);
  assert.doesNotMatch(out,/\$SAA_|\$Planetary/);
  assert.match(out,/A Ring/);assert.doesNotMatch(out,/Test 3 A Ring/);
  assert.match(h.controller.dataArtwork("Planet",true,true),/<ellipse/);
  assert.doesNotMatch(h.controller.dataArtwork("Planet",true,false),/<ellipse/);
  h.controller.setDataFocus("Target");
  assert.equal(h.node("dataGrid").classList.contains("data-expanded"),true);
  assert.equal(h.node("dataPanelTarget").classList.contains("data-focused"),true);
  h.controller.setDataFocus("Target");
  assert.equal(h.node("dataGrid").classList.contains("data-expanded"),false);
}
assert.match(html,/grid-template-rows:repeat\(2,minmax\(0,1fr\)\)/);
assert.match(html,/height:100dvh/);
console.log("✓ Fixed data viewport, expand controls, compact planet labels and signal localization");

{
  const h=harness();
  assert.match(html,/\.data-expand\{width:72px;min-width:72px;height:48px;min-height:48px/);
  assert.notEqual(h.controller.dataArtwork("Orbis"),h.controller.dataArtwork("Ocellus"));
  assert.notEqual(h.controller.dataArtwork("Coriolis"),h.controller.dataArtwork("Dodecahedral"));
  const station=h.controller.dataStation({name:"Port",type:"Orbis",distance:12,pads:{large:4},economies:[{name:"Extraction",percent:65}],services:["Repair","Shipyard","Mission Board","Vista Genomics"]},true);
  assert.match(station,/Flight support/);assert.match(station,/Markets & equipment/);
  assert.match(station,/Command & contacts/);assert.match(station,/Exploration & other/);
  assert.match(station,/65%/);assert.match(station,/Large pads/);
  assert.match(h.controller.dataFaction({name:"Control",influence:45,states:["Boom","Civil War","Famine"]},"Control"),/data-controlling/);
  assert.match(h.controller.dataFaction({name:"Control",states:["Boom"]},"Control"),/data-state-good/);
  const manifest=h.controller.dataOperations("cargo",{cargo:{used:25,capacity:100,free:75,items:[{name:"Steel",count:25}],missionNeeds:[{name:"Water",stillNeeded:8}]}},{},{},{},{});
  assert.match(manifest,/Steel/);assert.match(manifest,/8 t needed/);
  const partial=h.controller.dataOperations("cargo",{cargo:{used:135,partial:true,free:65,limpets:0}},{},{cargoCapacity:200},{},{});
  assert.match(partial,/≥ 135 t/);assert.match(partial,/Free space<\/span><strong>—/);
  assert.doesNotMatch(partial,/data-bar|65 t|200 t|Limpets/);
  const partialZero=h.controller.dataOperations("cargo",{cargo:{used:0,partial:true}},{},{cargoCapacity:200},{},{});
  assert.match(partialZero,/≥ 0 t/);assert.doesNotMatch(partialZero,/Hold empty/);
  const exact=h.controller.dataOperations("cargo",{cargo:{used:0,capacity:200,free:200,limpets:0}},{},{},{},{});
  assert.match(exact,/0 t \/ 200 t/);assert.match(exact,/Hold empty/);assert.match(exact,/Limpets<\/span><strong>0 t/);
  const fallback=h.controller.dataOperations("ship",{}, {cargo:135,cargoPartial:true},{cargoCapacity:200,currentJumpRange:25,maxJumpRange:30},{},{});
  assert.match(fallback,/≥ 135 t/);assert.doesNotMatch(fallback,/135 t \/ 200 t/);
  assert.match(fallback,/Current jump range<\/span><strong>25\.00 LY/);
  assert.match(fallback,/Unladen jump range<\/span><strong>30\.00 LY/);
  h.controller.setState({connected:true,scout:{system:{name:"Test",address:"123"}}});
  h.controller.setDataReport({address:"123",status:"available",fetchedAt:Date.now()/1000,data:{stations:[{name:"Alpha",type:"Orbis"},{name:"Beta",type:"Coriolis"}],factions:[],bodies:[]}});
  h.node("dataStations").onclick();
  h.node("dataSearch").value="Beta";h.node("dataSearch").oninput();
  assert.doesNotMatch(h.node("dataDirectory").innerHTML,/Alpha/);
  assert.match(h.node("dataDirectory").innerHTML,/data-object-index="1"/);
  h.controller.openDataDetail("stations",1);assert.match(h.node("dataDetail").innerHTML,/Beta/);
  h.node("dataSearchClear").onclick();assert.match(h.node("dataDirectory").innerHTML,/Alpha/);
}
console.log("✓ Enlarged data controls, station illustrations, categorized services, faction states and filtered directory identity");

{
  const storage=new Map(),h=harness(storage),c=h.controller;
  assert.equal(h.node("dataGrid").classList.contains("data-layout-four"),true);
  assert.equal(h.node("dataTitleSystem").textContent,"SYSTEM DIRECTORY");
  assert.equal(h.node("dataExpandSystem").textContent,"FOCUS");
  assert.equal(h.node("dataExpandSystem").getAttribute("aria-pressed"),"false");
  assert.equal(h.node("dataHideSystem").getAttribute("aria-label"),"Hide System Directory");
  h.node("dataHideContact").onclick();
  assert.equal(h.node("dataPanelContact").classList.contains("data-panel-hidden"),true);
  assert.equal(h.node("dataGrid").classList.contains("data-layout-three"),true);
  c.setDataPrimary("Target");
  assert.equal(h.node("dataPanelTarget").style.gridColumn,"1");
  assert.equal(h.node("dataPanelTarget").style.gridRow,"1 / span 2");
  assert.equal(h.node("dataPanelSystem").style.gridColumn,"2");
  assert.equal(h.node("dataPanelOps").style.gridRow,"2");
  assert.equal(h.node("dataPanelTarget").style.order,"0");
  assert.equal(h.node("dataPanelSystem").style.order,"1");
  assert.equal(h.node("dataPanelOps").style.order,"2");
  h.node("dataGrid").scrollTop=180;
  c.setDataFocus("Ops");
  assert.equal(h.node("dataGrid").scrollTop,0);
  assert.equal(h.node("dataExpandOps").textContent,"RETURN");
  assert.equal(h.node("dataExpandOps").getAttribute("aria-pressed"),"true");
  assert.equal(h.node("dataGrid").classList.contains("data-expanded"),true);
  assert.equal(h.node("dataPanelOps").style.gridColumn,"1");
  c.setDataFocus("Ops");
  assert.equal(h.node("dataGrid").scrollTop,180);
  assert.equal(h.node("dataExpandOps").textContent,"FOCUS");
  assert.equal(h.node("dataExpandOps").getAttribute("aria-pressed"),"false");
  assert.equal(h.node("dataPanelTarget").style.gridRow,"1 / span 2");
  assert.equal(h.node("dataPanelContact").classList.contains("data-panel-hidden"),true);
  const restored=harness(storage);
  assert.equal(restored.node("dataPanelTarget").style.gridRow,"1 / span 2");
  assert.equal(restored.node("dataPanelContact").classList.contains("data-panel-hidden"),true);
  c.openDataLayout();
  h.node("dataVisibleContact").checked=true;h.node("dataVisibleContact").onchange();
  assert.equal(h.node("dataGrid").classList.contains("data-layout-four"),true);
  c.setDataVisible("System",false);c.setDataVisible("Contact",false);
  assert.equal(h.node("dataGrid").classList.contains("data-layout-two"),true);
  assert.equal(h.node("dataPanelTarget").style.gridColumn,"1");
  c.setDataVisible("Ops",false);
  assert.equal(h.node("dataGrid").classList.contains("data-layout-one"),true);
  assert.equal(c.setDataVisible("Target",false),false);
  assert.equal(h.node("dataVisibleTarget").disabled,true);
  c.resetDataLayout();
  assert.equal(h.node("dataGrid").classList.contains("data-layout-four"),true);
}
{
  const h=harness(),c=h.controller;
  c.setState({connected:true,scout:{system:{name:"Test",address:"123"},status:{systemAddress:"123",destination:{name:"Beta",systemAddress:"123"}}}});
  c.setDataReport({address:"123",status:"available",fetchedAt:Date.now()/1000,data:{stations:[{name:"Alpha",type:"Orbis"},{name:"Beta",type:"Coriolis"}],factions:[],bodies:[]}});
  c.setDataVisible("Target",false);
  c.openDataDetail("stations",0);c.pinDataTarget();
  assert.match(h.node("dataTarget").innerHTML,/PINNED/);
  assert.match(h.node("dataTarget").innerHTML,/Alpha/);
  assert.equal(h.node("dataPanelTarget").classList.contains("data-panel-hidden"),false);
  c.clearDataPin();
  assert.match(h.node("dataTarget").innerHTML,/Beta/);
  c.openDataDetail("stations",0);c.pinDataTarget();
  c.setState({connected:true,scout:{system:{name:"Other",address:"456"},status:{systemAddress:"456"}}});
  c.renderDataDisplay();
  assert.doesNotMatch(h.node("dataTarget").innerHTML,/PINNED|Alpha/);
}
{
  const h=harness(),c=h.controller;
  c.setState({connected:true,scout:{system:{name:"Test",address:"123"},navigation:{active:true,destination:"Diaba"}}});
  c.setDataReport({address:"123",name:"Test",status:"available",fetchedAt:Date.now()/1000,data:{name:"Test",stations:[],bodies:[],factions:[]}});
  assert.equal(h.node("dataAuto").textContent,"AUTO · ROUTE");
  assert.equal(h.node("dataAuto").getAttribute("aria-pressed"),"true");
  h.node("dataShip").onclick();
  assert.equal(h.node("dataAuto").textContent,"AUTO");
  assert.equal(h.node("dataShip").getAttribute("aria-pressed"),"true");
  h.node("dataAuto").onclick();
  assert.equal(h.node("dataAuto").textContent,"AUTO · ROUTE");
  h.node("dataStations").onclick();
  assert.equal(h.node("dataStations").getAttribute("aria-pressed"),"true");
  assert.equal(h.node("dataFactions").getAttribute("aria-pressed"),"false");
}
console.log("✓ Data Display persistent layouts, primary selection, focus restore, last-panel guard and scoped target pin");
{
  const h=harness(),c=h.controller;
  c.setState({connected:true,scout:{system:{name:"Local",address:"123"},status:{systemAddress:"123",destination:{name:"Remote",systemAddress:"456"}}}});
  c.setRemoteReport({address:"456",name:"Remote",status:"available",data:{name:"Remote",population:1000,security:"High",economy:"Refinery",stations:[],bodies:[{mainStar:true,type:"K (Yellow-Orange) Star"}]}});
  c.setDataReport({address:"123",status:"available",fetchedAt:Date.now()/1000,data:{name:"Local",population:12,stations:[],factions:[],bodies:[]}});
  assert.match(h.node("dataTarget").innerHTML,/Remote/);
  assert.match(h.node("dataTarget").innerHTML,/Refinery/);
  assert.match(h.node("dataTarget").innerHTML,/Yellow-Orange/);
  assert.equal(h.node("dataSystemName").textContent,"Local");
  c.setState({connected:true,scout:{system:{name:"Local",address:"123"},status:{systemAddress:"123",destination:{name:"Next",systemAddress:"789"}}}});
  c.renderDataDisplay();
  assert.match(h.node("dataTarget").innerHTML,/Next/);
  assert.doesNotMatch(h.node("dataTarget").innerHTML,/Refinery|Yellow-Orange/);
  c.setState({connected:true,scout:{system:{name:"Local",address:"123"},status:{systemAddress:"123",destination:{name:"Local body",systemAddress:"123"}}}});
  c.renderDataDisplay();
  assert.match(h.node("dataTarget").innerHTML,/Local body/);
  assert.doesNotMatch(h.node("dataTarget").innerHTML,/EXTERNAL SYSTEM/);
}
console.log("✓ Remote navigation target summary, system identity and local target fallback");

{
  const h=harness(),c=h.controller;
  const station=c.dataStation({name:"Saturn",type:"Coriolis",economies:[{name:"Military",percent:240},{name:"Extraction",percent:200}]},true);
  assert.match(station,/240%/);assert.match(station,/200%/);assert.match(station,/Not normalized/);
  assert.match(station,/ADD TYPE SCREENSHOT/);
  const body=c.dataBody({name:"Planet 3",landable:true,materials:[{name:"Iron",percent:21.4},{name:"Selenium",percent:3.2}]});
  assert.match(body,/Iron/);assert.match(body,/21.4%/);assert.match(body,/Selenium/);assert.match(body,/3.2%/);
  assert.equal(c.dataStationMatches({pads:{large:1}},"large"),true);
  assert.equal(c.dataStationMatches({pads:{large:0}},"large"),false);
  assert.equal(c.dataStationMatches({services:["Black Market"]},"blackmarket"),true);
  assert.equal(c.dataStationMatches({services:["Black Market"]},"market"),false);
  assert.equal(c.dataStationMatches({services:["Market"]},"blackmarket"),false);
  const services=c.dataStation({name:"Port",type:"Orbis",services:["Black Market"],servicesSource:"Spansh + EDData",servicesSupplementAt:"2026-11-21"},true);
  assert.match(services,/Black Market/);assert.doesNotMatch(services,/Spansh \+ EDData/);
  const tree=c.dataSystemTree({bodies:[{name:"Star",bodyId:0},{name:"Planet",bodyId:1,parents:[{kind:"Star",id:0}]}],stations:[{name:"Port",body:"Planet",type:"Orbis"}]});
  assert.match(tree,/Port/);assert.match(tree,/data-object-index="1"/);
  assert.ok(tree.includes("<span>Star<small>") && tree.includes("<span>Planet<small>"));
  assert.ok(tree.indexOf("<span>Star<small>")<tree.indexOf("<span>Planet<small>"));
  assert.match(tree,/margin-left:12px[^]*data-object-index="1"/);
  c.setDataVisible("Contact",false);c.setDataPrimary("Target");
  assert.equal(c.saveDataProfile("My hauling"),true);
  c.resetDataLayout();assert.equal(c.loadDataProfile("s0"),true);
  assert.equal(c.getDataLayout().primary,"Target");
  assert.equal(c.getDataLayout().visible.includes("Contact"),false);
  c.setDataModuleFirst("Ops");assert.equal(c.getDataLayout().order[0],"Ops");
}
console.log("✓ Independent economy strengths, body materials, orbital tree, station filters and saved profiles");

{
  const storage=new Map(),h=harness(storage),c=h.controller;
  assert.equal(h.node("dataNativeSystem").parentNode,h.node("dataModuleHostSystem"));
  c.setDataModule("Ops","directory");
  assert.equal(c.getDataLayout().modules.System,"operations");
  assert.equal(h.node("dataNativeSystem").parentNode,h.node("dataModuleHostOps"));
  c.setDataModule("System","colonization");
  c.setDataModule("Contact","carrier");
  c.setDataVisible("Contact",false);
  c.saveDataProfile("My construction");
  c.resetDataLayout();
  assert.equal(c.getDataLayout().modules.System,"directory");
  c.loadDataProfile("s0");
  assert.equal(c.getDataLayout().modules.System,"colonization");
  assert.equal(c.getDataLayout().modules.Contact,"carrier");
  assert.equal(c.getDataLayout().visible.includes("Contact"),false);
  const restored=harness(storage);
  assert.equal(restored.controller.getDataLayout().modules.System,"colonization");
  assert.equal(restored.node("dataNativeSystem").parentNode,restored.node("dataModuleHostOps"));
  const colony=c.dataColonization({colonization:{enabled:true,projects:[{name:"Project",system:"Test"}],remaining:400,toCollect:300,deliveryTrips:2,collectionTrips:1,rows:[{name:"Steel",need:400,ship:100,carrier:0,toCollect:300}]}});
  assert.match(colony,/Steel/);assert.match(colony,/300/);assert.match(colony,/Project/);
  const unknown=c.dataColonization({colonization:{enabled:true,projects:[{name:"Project"}],remaining:200,toCollect:null,rows:[{name:"Titanium",need:200,ship:null,carrier:null,toCollect:200}]}});
  assert.match(unknown,/Titanium/);assert.doesNotMatch(unknown,/class="need">200/);
  const carrier=c.dataCarrier({ownerCarrier:{name:"Pneuma"}},{carrierLive:{status:"plotted",label:"JUMP PLOTTED",remainingSeconds:420,padStatus:"upcoming",padRemainingSeconds:180,destinationSystem:"Test",estimated:true},carrierJourney:{status:"active",completedJumps:1,totalJumps:4,remainingJumps:3,estimatedTritiumRemaining:600,nextSystem:"Test"}});
  assert.match(carrier,/Pneuma/);assert.match(carrier,/JUMP PLOTTED/);assert.match(carrier,/Pad lockdown in/);assert.match(carrier,/600 t/);
  c.setState({connected:true,scout:{system:{name:"Test",address:"123"}}});
  c.setDataReport({address:"123",status:"available",fetchedAt:Date.now()/1000,data:{stations:[{name:"Port",type:"Orbis"}],bodies:[],factions:[]}});
  c.setDataModule("Target","ship");c.setDataModule("Contact","target");
  c.openDataDetail("stations",0);c.pinDataTarget();
  assert.equal(c.getDataLayout().visible.includes("Contact"),true);
  assert.match(h.node("dataTarget").innerHTML,/PINNED/);
}
console.log("✓ Independent module assignments, native control reparenting, saved configurations, carrier/colonization data and moved target pin");

{
  const h=harness(),c=h.controller;
  assert.equal(c.ravenFacilityRef({type:"Coriolis Starport"}).key,"no_truss");
  assert.equal(c.ravenFacilityRef({type:"Orbis Starport"}).key,"apollo");
  assert.equal(c.ravenFacilityRef({type:"Dodec Starport"}).key,"dodec");
  assert.equal(c.ravenFacilityRef({type:"Ocellus Starport"}).key,"ocellus");
  assert.equal(c.ravenFacilityRef({type:"Fleet Carrier"}),null);
  assert.equal(c.ravenFacilityRef({type:"Coriolis Starport",buildType:"dual_truss"}).exact,true);
  const html=c.dataStation({name:"Port",type:"Orbis Starport"},true);
  assert.match(html,/\/api\/facility-image\?type=apollo/);
  assert.match(html,/Kai Thoreau/);assert.match(html,/Representative class photo/);
  assert.match(html,/data-raven-fallback/);
}
console.log("✓ Raven facility image types, source attribution and schematic fallback");

{
  const h=harness(),c=h.controller;
  assert.equal(c.ravenFacilityRef({type:"Settlement"}),null);
  assert.equal(c.ravenFacilityRef({type:"Planetary Outpost"}),null);
  assert.equal(c.ravenFacilityRef({type:"Installation"}),null);
  assert.equal(c.ravenFacilityRef({name:"Iron Mine",type:"Settlement",buildType:"ourea",buildTypeSource:"Raven Colonial"}).key,"ourea");
  assert.equal(c.ravenFacilityRef({name:"Farm",type:"Settlement",buildType:"annona",buildTypeSource:"Raven Colonial"}).key,"annona");
  assert.match(c.dataStation({type:"Settlement",name:"Iron Mine",buildType:"ourea",buildTypeSource:"Raven Colonial"},true),/facility-image\?type=ourea/);
  assert.match(c.dataStation({type:"Settlement",name:"Farm",buildType:"annona",buildTypeSource:"Raven Colonial"},true),/facility-image\?type=annona/);
  assert.match(c.dataStation({type:"Settlement",name:"Unknown"},true),/Specific construction design not reported/);
}
console.log("✓ Exact Raven surface design photos and no misleading generic fallback");

{
  const h=harness(),c=h.controller;
  for(const [type,key] of [["Industrial Outpost","vulcan"],["Commercial Outpost","plutus"],["Military Outpost","nemesis"],["Scientific Outpost","prometheus"],["Pirate Outpost","dysnomia"],["Civilian Outpost","vesta"]]){
    assert.equal(c.ravenFacilityRef({type}).key,key);
    assert.equal(c.ravenFacilityRef({type}).exact,false);
  }
  assert.equal(c.ravenFacilityRef({type:"Outpost",primaryEconomy:"Industrial"}).key,"vulcan");
  assert.equal(c.ravenFacilityRef({type:"Orbital Outpost",primaryEconomy:"Military"}).key,"nemesis");
  assert.equal(c.ravenFacilityRef({type:"Outpost",primaryEconomy:"High Tech"}).key,"prometheus");
  assert.equal(c.ravenFacilityRef({type:"Outpost"}).key,"vesta");
  assert.equal(c.ravenFacilityRef({type:"Outpost",primaryEconomy:"Military",buildType:"plutus",buildTypeSource:"Raven Colonial"}).key,"plutus");
  for(const type of ["Planetary Outpost","Surface Outpost","Crater Outpost","Ground Outpost","Settlement"]){assert.equal(c.ravenFacilityRef({type,primaryEconomy:"Industrial"}),null);}
  assert.equal(c.ravenFacilityRef({type:"Surface Outpost",buildType:"bia",buildTypeSource:"Raven Colonial"}).key,"bia");
  const html=c.dataStation({name:"Example",type:"Outpost",primaryEconomy:"Industrial"},true);
  assert.match(html,/facility-image\?type=vulcan/);
  assert.match(html,/Actual design unknown/);
}
console.log("✓ Orbital outpost photos restored; exact Raven matches preserved and surface guesses excluded");

{
  const h=harness(),c=h.controller;
  c.setState({connected:true,scout:{system:{name:"Test",address:"123"}}});
  c.setDataReport({address:"123",status:"available",fetchedAt:Date.now()/1000,data:{security:"Anarchy",stations:[],bodies:[],factions:[]}});
  c.renderDataDisplay();
  assert.match(h.node("dataSystemMeta").textContent,/Security: Anarchy/);
}

{
  // Selected Live 4.5.0.0 Location fields from EDDN, plus synthetic escape/scope probes.
  const h=harness(),c=h.controller;
  const scope={system:"LP 45-128",address:"5067927332257",timestamp:"2026-12-11T00:19:18Z"};
  const station={name:"Marusek Hub",marketId:"3226924032",services:["Contacts"],servicesSource:"Spansh"};
  const sc={system:{name:scope.system,address:scope.address},
    journalSystem:{...scope,security:"$GALAXY_MAP_SECURITY_high_criminal;",securityLabel:"High Criminal",government:"$government_Anarchy;"},
    journalStation:{...scope,...station,services:["contacts","UnderworldContact","<untrusted>"]},
    journalLoadout:{timestamp:scope.timestamp,equipment:[
      {slot:"Slot",item:"Int_SilentRunning_MkII_Size2_Class3"},
      {slot:"PowerPlant",item:"int_powerplant_size5_class5"},
      {slot:"<slot>",item:"<unknown>"}]}};
  c.setState({connected:true,scout:sc});
  c.setDataReport({address:scope.address,status:"stale",data:{security:"Anarchy",stations:[station]}});
  assert.match(h.node("dataSystemMeta").textContent,/Security: High \(Criminal\)/);
  assert.match(h.node("dataSystem").innerHTML,/Government<\/span><strong>Criminal<\/strong>.*Security<\/span><strong>High \(Criminal\)/);
  assert.match(h.node("dataSystem").innerHTML,/UnderworldContact/);
  assert.match(h.node("dataSystem").innerHTML,/Record Cleaner · UnderworldContact/);
  assert.doesNotMatch(h.node("dataSystem").innerHTML,/<untrusted>|Administrative Contact/);
  assert.match(c.dataStation(station,true),/Journal services.*UnderworldContact.*REPORTED SERVICES/);
  assert.doesNotMatch(c.dataStation({...station,marketId:"1"},true),/UnderworldContact/);
  assert.doesNotMatch(c.dataStation({...station,name:"Other"},true),/UnderworldContact/);
  for(const [filter,service] of [["cleaner","Record Cleaner"],["admincontact","Administrative Contact"]]){
    assert.equal(c.dataStationMatches({services:[service]},filter),true);
    assert.equal(c.dataStationMatches({services:["Contacts","voucherredemption","Interstellar Factors"]},filter),false);
    assert.equal(c.dataStationMatches({services:["UnderworldContact"]},filter),filter==="cleaner");
  }
  const equipment=c.dataOperations("ship",sc,{legalState:"Wanted",systemAddress:"1"},{},{},{});
  assert.match(equipment,/Emissions Sink Stabiliser.*Int_SilentRunning_MkII_Size2_Class3/);
  assert.doesNotMatch(equipment,/Wanted|<unknown>|<slot>/);
  assert.match(equipment,/int_powerplant_size5_class5/);
  assert.doesNotMatch(equipment.split("MERC purchase reference")[0],/Heat Efficient|Rapid Plasma/);
  assert.match(equipment,/850 MC.*300 MC.*11 Dec 2026/);
  c.setState({connected:false,scout:sc});
  c.setDataReport({address:scope.address,status:"unavailable",data:null});
  assert.match(h.node("dataSource").textContent,/disconnected/);
  assert.match(h.node("dataSystem").innerHTML,/UnderworldContact/);
  assert.doesNotMatch(h.node("dataSystem").innerHTML,/Reported 0 stations/);
  c.setState({connected:true,scout:{...sc,system:{name:"Elsewhere",address:"77"}}});
  c.setDataReport({address:"77",status:"unavailable"});
  assert.doesNotMatch(h.node("dataSystemMeta").textContent,/Criminal|Anarchy/);
  assert.doesNotMatch(h.node("dataSystem").innerHTML,/UnderworldContact|Marusek/);
}
console.log("✓ Journal and provider scope, contact filters, stale observations and equipment ambiguity");

{
  const h=harness(),c=h.controller;
  const sc={system:{name:"Test",address:"123"},lastCrime:{
    event:"CrimeBountyPayoff",timestamp:"2026-12-11T00:21:00Z",WasGlobalPayoff:0,
    Jurisdictions:[{Type:"Faction",Name_Localised:"<test>",CrimeTier:2,Bounty:500,Fine:0}]},
    target:{locked:true,legalStatus:"Wanted",legalAmounts:{GlobalBounty:20000,GlobalFine:0,
      LocalUnconfirmedFactionBounty:500,LocalUnconfirmedPowerFine:750}}};
  c.setState({connected:true,scout:sc});
  c.setDataReport({address:"123",status:"unavailable"});
  const contact=h.node("dataContact").innerHTML;
  assert.match(contact,/Global bounty.*Global fine.*0 Cr.*Unconfirmed faction bounty.*Unconfirmed power fine/);
  assert.doesNotMatch(contact,/21,250|21 250|redeemed/i);
  const ship=c.dataOperations("ship",sc,{},{},{},{});
  assert.match(ship,/Payoff report.*amount paid are unknown.*&lt;test&gt;.*Crime tier/);
  assert.doesNotMatch(ship,/<test>|redeemed/i);
  sc.target={locked:true,bounty:123};
  c.renderDataDisplay();
  assert.match(h.node("dataContact").innerHTML,/Bounty.*123 Cr/);
  assert.doesNotMatch(h.node("dataContact").innerHTML,/Global bounty/);
}

// The paired Intelligence tab is local only, independent of flight/data actions.
{
  const h=harness(), c=h.controller;
  assert.match(html,/id="intelTab" class="hidden"/);
  c.showControllerTab('intel');
  assert.equal(h.requests.length,1);
  const snapshot={health:[],store:{enabled:true,ready:true,count:0,counts:{},systems:0,bodies:0,stations:0,
    research:['Test <contact>'],days:90,limit:67108864,bytes:32768,scan:{state:'idle'}}};
  h.respond(h.requests[0],null,snapshot);
  await tick();
  assert.equal(h.node('intelEnabled').textContent,'Enabled');
  assert.match(h.node('intelCounts').innerHTML,/>0<\/b>Unique/);
  assert.match(h.node('intelGaps').innerHTML,/&lt;contact&gt;/);
  assert.equal(h.node('intelExport').disabled,true);
  assert.equal(h.node('intelScanNew').disabled,false);
  assert.equal(h.node('intelCancel').disabled,true);
  snapshot.store.count=1;
  snapshot.store.scan={state:'scanning',files:1,total:3,lines:12,skipped:0,errors:0};
  for(const [id,action] of [['intelScanNew','incremental'],['intelCancel','cancel'],['intelExport','export']]){
    const pending=h.node(id).onclick();
    const req=h.requests.at(-1);
    assert.equal(req.body.action,action);
    assert.equal(req.path,'/api/intelligence');
    h.respond(req,null,snapshot);
    await pending;
    assert.equal(h.node('intelCancel').disabled,false);
    assert.equal(h.node('intelFull').disabled,true);
  }
  assert.ok(h.requests.every(r=>r.path==='/api/intelligence'));
  c.renderIntelligence({problem:'incompatible',health:[]});
  assert.match(h.node('intelNotice').textContent,/Update Scout/);
  assert.match(h.node('intelCounts').innerHTML,/—<\/b>Unique/);
  assert.equal(h.node('intelExport').disabled,true);
  c.showControllerTab('hud');
  assert.ok(h.node('intelTab').classList.contains('hidden'));
  c.setState({connected:true,scout:{system:{name:'A',address:'123'}}});
  c.setDataReport({address:'123',data:{},status:'stale',fetchedAt:Date.now()/1000-3601});
  assert.match(h.node('dataSource').textContent,/Cached data/);
}
console.log("✓ Local Intelligence controls, missing vs zero, old Scout and stale directory age");

{
  const storage=new Map(),h=harness(storage),c=h.controller;
  const before=JSON.stringify(c.getDataLayout());
  const initial=new Map(storage);
  const baseline={connected:true,profile:"combat",scout:{updatedAt:"2026-12-13T01:00:00Z",system:{name:"<System>",address:"123"},ship:{name:"Albatross"},status:{destination:{name:"Port"}}}};
  assert.equal(c.dataContext(baseline).suggestion,"Navigation");
  assert.equal(c.dataContext({...baseline,connected:false}).suggestion,null);
  assert.match(c.dataContextModule({...baseline,connected:false}),/Context unavailable/);
  assert.doesNotMatch(c.dataContextModule({...baseline,connected:false}),/Albatross/);
  assert.match(c.dataContextModule(baseline),/&lt;System&gt;/);
  assert.equal(c.dataContext({...baseline,profile:"surface",scout:{}}).suggestion,null,"Surface profile alone is not mining evidence");
  assert.equal(c.dataContext({...baseline,miningBrowserNavigation:{status:"active"}}).suggestion,"Mining");
  assert.equal(c.dataContext({...baseline,carrierJourney:{status:"active",paused:false}}).suggestion,"Fleet Carrier");
  assert.equal(c.dataContext({...baseline,carrierJourney:{status:"active",paused:true}}).suggestion,"Navigation");
  const cargo={...baseline,scout:{...baseline.scout,cargo:{missionNeeds:[{stillNeeded:20}]}}};
  assert.equal(c.dataContext(cargo).suggestion,"Hauling");
  assert.equal(c.dataContext(cargo).ops,"cargo");
  assert.equal(c.dataContext({...cargo,profile:"exploration"}).ops,"explore");
  assert.equal(c.dataContext({...cargo,scout:{...cargo.scout,navigation:{active:true,destination:"Next"}}}).ops,"route");
  assert.equal(c.dataContext({...cargo,scout:{...cargo.scout,cargo:{missionNeeds:[{stillNeeded:0}]}}}).ops,"ship");
  assert.match(c.dataContextModule({...baseline,scout:{...baseline.scout,target:{locked:true}}}),/hostility not established/);
  assert.equal(JSON.stringify(c.getDataLayout()),before,"Suggestions cannot change current layout");
  assert.deepEqual([...storage],[...initial],"Derivation cannot persist preferences");
  assert.equal(h.requests.length,0);
  c.setState({...baseline,miningBrowserNavigation:{status:"active"}});
  c.openDataLayout();
  assert.match(h.node("dataContextSuggestion").textContent,/Suggested: Mining/);
  assert.equal(h.node("dataContextApply").disabled,false);
  assert.equal(JSON.stringify(c.getDataLayout()),before);
  assert.equal(h.node("dataContextApply").onclick(),true);
  assert.equal(c.getDataLayout().modules.System,"mining");
  assert.equal(c.getDataLayout().modules.Ops,"cargo");
  assert.equal(h.requests.length,0,"Preset uses existing local layout path, not a new request");
  assert.equal(c.saveDataProfile("My Mining"),true);
  const restored=harness(storage);
  assert.equal(restored.controller.getDataLayout().modules.System,"mining");
  restored.controller.setState({...baseline,connected:false});
  restored.controller.openDataLayout();
  assert.equal(restored.node("dataContextApply").disabled,true);
  assert.equal(restored.node("dataContextApply").onclick(),false);
  assert.equal(restored.controller.getDataLayout().modules.System,"mining");
}
console.log("✓ Context Intelligence: explicit local signals, no automatic layout mutation, safe disconnects, saved presets and AUTO cargo precedence");

{
 const h=harness(),c=h.controller;
 const s={status:"active",system:"<Ring>",startedAt:"2026-12-13T01:00:00Z",elapsedSeconds:120,refinedTons:2,refinedPerHour:60,refined:[{name:"Platinum",count:2}],surfacePickups:[{name:"Gold",count:1}],hold:{used:5,capacity:10,free:5,limpets:3},holdValue:null};
 const sc={miningSession:s};
 const out=c.dataMiningSession(sc,true);
 assert.match(out,/Platinum/);assert.match(out,/SRV CARGO PICKUPS · ORIGIN UNVERIFIED/);assert.match(out,/Unknown/);assert.match(out,/&lt;Ring&gt;/);
 assert.doesNotMatch(out,/Surface refinery/);
 const unpriced=c.dataMiningSession({miningSession:{...s,refined:[{name:"tritium",count:2}],surfacePickups:[{name:"gold",count:1}],refinedPerHour:50,outputValue:123456,revenuePerHour:123456,startedAt:"2026-12-13T01:00:00Z"}},true);
 assert.match(unpriced,/Tritium/);assert.match(unpriced,/Gold/);assert.match(unpriced,/50 t\/h/);
 assert.match(unpriced,/2026-12-13 01:00:00 UTC/);
 assert.doesNotMatch(unpriced,/123,456 Cr/);
 const priced=c.dataMiningSession({miningSession:{...s,outputValue:0,revenuePerHour:0,priceSource:{station:"Port",system:"System",timestamp:"2026-12-13T01:00:00Z"}}},true);
 assert.match(priced,/0 Cr/);assert.match(priced,/0 Cr\/h/);
 const mixed=c.dataMiningSession({miningSession:{...s,shipRefinedTons:1,surfaceRefinedTons:1}},true);
 assert.match(mixed,/Ship refinery/);assert.match(mixed,/Surface refinery/);
 assert.doesNotMatch(c.dataMiningSession({miningSession:{...s,shipRefinedTons:1,surfaceRefinedTons:2}},true),/Surface refinery/);
 assert.doesNotMatch(c.dataMiningSession(sc,false),/Platinum/);
 assert.match(c.dataMiningSession({},true),/Scout update required/);
 assert.equal(c.dataContext({connected:true,scout:sc}).suggestion,"Mining");
 assert.match(html,/data-panel-visible="miningsession"/);
 assert.match(html,/data-panel-visible="miningintel"/);
}
console.log("✓ Mining Intelligence shared snapshot, safe disconnected display, independent overlay and preset");

{
 const h=harness(),c=h.controller;
 const board={status:"observed",fullBoard:true,updatedAt:"2026-12-13T01:00:00Z",active:[{id:"9223372036854775820",name:"Deliver <Gold>",destinationSystem:"Diaba",reward:500000,expirySeconds:-1,required:100,delivered:45,remaining:55}],recentOutcomes:[{name:"Courier",outcome:"MissionCompleted",reportedReward:5000}]};
 const sc={missionIntelligence:board};
 const out=c.dataMissionIntelligence(sc,true);
 assert.match(out,/Deliver &lt;Gold&gt;/);assert.match(out,/9223372036854775820/);assert.match(out,/45 \/ 100 t/);assert.match(out,/deadline passed · outcome unconfirmed/);assert.match(out,/RECENT JOURNAL OUTCOMES/);
 assert.doesNotMatch(c.dataMissionIntelligence(sc,false),/Diaba/);
 assert.match(c.dataMissionIntelligence({},true),/Scout update required/);
 assert.equal(c.dataContext({connected:true,scout:sc}).suggestion,"Missions");
 const before=JSON.stringify(c.getDataLayout());
 c.setState({connected:true,scout:sc});c.openDataLayout();
 assert.equal(JSON.stringify(c.getDataLayout()),before);
 assert.equal(h.node("dataContextApply").onclick(),true);
 assert.equal(c.getDataLayout().modules.System,"missions");
 assert.equal(h.requests.length,0);
}
console.log("✓ Personal mission display, expiry uncertainty, explicit cargo progress and local preset");

{
 const h=harness(),c=h.controller;
 const survey={system:{name:"<Test>",address:"123",bodyCount:10,fssComplete:true,lastObservedAt:"2026-12-13T01:00:00Z"},personallyScannedBodies:5,personallyMappedBodies:2,potentialFirstBodies:1,currentSystemEstimate:1000000,confirmedSalesLifetime:50000,unsoldEstimate:300000,additionalMappingPotentialMin:100000,additionalMappingPotentialMax:200000,mappingAdvisor:{targets:[{rank:1,name:"Water world",dssGainMin:100000,dssGainMax:200000,distanceLs:10}]},expedition:{active:true,estimate:500000,exobiology:{completedSpecies:1,estimatedBase:100000}},bodies:[{name:"Test A",personallyScanned:true,wasDiscovered:false,currentValue:100000}],eddiscoveryHistory:{verifiedSystemIdentity:true,bodies:[{name:"Archived",estimatedValue:30000}]},intelligence:{reportedBodies:[{name:"Catalogue"}]},exobiology:{currentSystemCompletedEstimate:100000,confirmedSalesLifetime:300000,biologicalBodies:[{bodyName:"Test B",signals:2,sampledSpecies:[{species:"Stratum",samples:2,estimatedBaseValue:100000,firstLoggedTotalEstimate:500000}]}]}};
 const sc={system:{address:"123"},exploration:survey,explorationStatus:{ok:true}};
 const out=c.dataSurveyIntel(sc,true);
 assert.match(out,/&lt;Test&gt;/);assert.match(out,/5 \/ 10 · 50%/);assert.match(out,/All bodies found event recorded/);assert.match(out,/Water world/);assert.match(out,/unreconciled sales/);
 assert.match(c.dataSurveyIntel({...sc,exploration:{...survey,personallyScannedBodies:11}},true),/Personal scan coverage<\/span><strong>Unknown/);
 assert.doesNotMatch(c.dataSurveyIntel({...sc,system:{address:"456"}},true),/Water world/);
 assert.doesNotMatch(c.dataBioIntel(sc,false),/Stratum/);
 assert.doesNotMatch(c.dataDiscoveryIntel({...sc,explorationStatus:{ok:false}},true),/Archived/);
 const bio=c.dataBioIntel(sc,true);assert.match(bio,/Stratum/);assert.match(bio,/2\/3 recorded/);assert.match(bio,/Conditional first-log total/);
 const historical={...sc,exploration:{...survey,historicalOnly:true,exobiology:{...survey.exobiology,confirmedSalesLifetime:null}}};
 assert.match(c.dataSurveyIntel(historical,true),/Confirmed journal sales \(bounded replay\)/);
 assert.doesNotMatch(c.dataSurveyIntel(historical,true),/Confirmed journal sales \(lifetime\)/);
 assert.match(c.dataBioIntel(historical,true),/Confirmed Vista sales \(bounded replay\)/);
 c.setState({connected:true,scout:historical});c.renderSurveyorControls();
 assert.match(h.node("surveyorBioSales").textContent,/VISTA SALES · BOUNDED REPLAY · UNKNOWN/);
 assert.match(h.node("surveyorBioSales").textContent,/VISTA SOLD DURING EXPEDITION UNKNOWN/);
 const zero={...historical,exploration:{...historical.exploration,exobiology:{...historical.exploration.exobiology,confirmedSalesLifetime:0}}};
 c.setState({connected:true,scout:zero});c.renderSurveyorControls();
 assert.match(h.node("surveyorBioSales").textContent,/VISTA SALES · BOUNDED REPLAY · 0 Cr/);
 c.setState({connected:true,scout:{...sc,exploration:{...survey,currentSystemEstimate:null,expedition:{active:true,estimate:null,prestartCandidates:[{bodyId:"8",name:"Unvalued",estimatedValue:null}]},exobiology:{biologicalBodies:[{bodyId:1,bodyName:"Unverified signals",signals:null,sampledSpecies:[{species:"Invalid specimen",samples:1.5}]}]}}}});
 c.renderSurveyorControls();
 assert.equal(h.node("surveyorCurrentEstimate").textContent,"UNKNOWN");
 assert.equal(h.node("surveyorExpeditionEstimate").textContent,"UNKNOWN");
 assert.match(h.node("surveyorExpeditionStatus").textContent,/UNKNOWN scans \/ UNKNOWN maps/);
 assert.match(h.node("surveyorPrestartRows").innerHTML,/Estimate unknown/);
 assert.doesNotMatch(h.node("surveyorPrestartRows").innerHTML,/0 Cr/);
 assert.match(h.node("surveyorBioStatus").textContent,/UNKNOWN BIO SIGNAL/);
 assert.doesNotMatch(h.node("surveyorBioCandidates").innerHTML,/Invalid specimen/);
 c.setState({connected:true,scout:{...sc,exploration:{...survey,currentSystemEstimate:0,expedition:{active:true,estimate:0,countedScans:0,countedMaps:0}}}});
 c.renderSurveyorControls();
 assert.equal(h.node("surveyorCurrentEstimate").textContent,"0 Cr");
 assert.equal(h.node("surveyorExpeditionEstimate").textContent,"0 Cr");
 assert.match(h.node("surveyorExpeditionStatus").textContent,/0 scans \/ 0 maps/);
 const history=c.dataDiscoveryIntel(sc,true);assert.match(history,/Potential first discovery at scan/);assert.match(history,/Archived/);assert.match(history,/Catalogue/);
 assert.doesNotMatch(c.dataDiscoveryIntel({...sc,exploration:{...survey,eddiscoveryHistory:{verifiedSystemIdentity:false,bodies:[{name:"Hidden archive"}]}}},true),/Hidden archive/);
 c.setState({connected:true,profile:"exploration",scout:sc});
 assert.equal(c.loadDataProfile("p2"),true);
 assert.equal(c.getDataLayout().modules.System,"survey");
 assert.equal(c.getDataLayout().modules.Contact,"discoveries");
 assert.equal(c.getDataLayout().modules.Ops,"biology");
 assert.equal(h.requests.length,0);
}
console.log("✓ Exploration Intelligence: scoped Surveyor data, FSS vs personal coverage, DSS ranking, biological progress, separate history and preset");

{
 const h=harness(),c=h.controller;
 c.renderActivity({activity:{rows:[{label:"Market sale",timestamp:"2026-12-13T01:00:00Z",system:"<Diaba>",sources:["history"],details:{Count:10}}],matched:1,examined:20}});
 assert.match(h.node("activityRows").innerHTML,/&lt;Diaba&gt;/);
 assert.match(h.node("activityNotice").textContent,/1 matching summaries/);
 assert.equal(h.requests.length,0);
 c.clearActivity();assert.equal(h.node("activityRows").innerHTML,"");
 c.renderActivity({problem:"disabled"});assert.match(h.node("activityNotice").textContent,/Enable local evidence/);
}
console.log("✓ Activity log redacted summary rendering and no automatic query");

{
 const h=harness(),c=h.controller;
 c.setState({connected:true,scout:{system:{name:"Test",address:"123"}}});
 c.setDataReport({address:"123",status:"local",data:{name:"Test",address:"123",partial:true,source:"Local journal",factions:[],stations:[],bodies:[]}});
 assert.match(h.node("dataSource").textContent,/Partial coverage/);
 assert.match(h.node("dataDirectory").innerHTML,/Missing records do not mean absent/);
 assert.doesNotMatch(c.dataBody({name:"Test A",source:"Local Surveyor",updatedAt:"2026-12-13T00:00:00Z"}),/Local Surveyor|2026-12-13/);
}
console.log("✓ Partial local directory source labels");

{
  const h=harness();
  h.controller.setState({connected:true,scout:{colonization:{enabled:true,offlineSnapshot:true,stale:true,
    error:"Saved requirements only",updatedAt:"2026-12-13T00:00:00Z",remaining:50,
    projects:[{id:"fixture",system:"Diaba",name:"Fixture Port"}],rows:[{key:"steel",name:"Steel",need:50}]}}});
  h.controller.renderRavenCart();
  h.controller.renderSourcingControls();
  assert.match(h.node("ravenStatus").textContent,/Saved Raven requirements/);
  assert.match(h.node("ravenStatus").textContent,/Progress unverified/);
  assert.match(h.node("ravenSummary").textContent,/Saved remaining/);
  assert.equal(h.node("sourcingSearch").disabled,true);
}

{
  const h=harness();
  h.controller.renderFlightManifest({id:"saved",savedOnly:true,waypointIndex:1,
    waypoints:[{system:"Start"},{system:"Checkpoint"},{system:"Next"}]},null,{});
  assert.match(h.node("routeManifest").innerHTML,/SAVED NEXT/);
  assert.match(h.node("routeManifest").innerHTML,/LAST CONFIRMED/);
}

{
 const h=harness();
 h.controller.renderSavedSquadronReference({readOnly:true,generatedAt:"2026-12-13T00:00:00Z",
 orders:[{system:"<Diaba>",task:"Trade",priority:"High"}],watch:[{system:"Diaba",influence:25.5,detail:"Watch"}],
 alerts:[{title:"Previous alert",detail:"Historical",id:"not-an-action"}]});
 const node=h.node("savedSquadronReference");
 assert.equal(node.hidden,false);
 assert.match(node.innerHTML,/Historical only/);
 assert.match(node.innerHTML,/&lt;Diaba&gt;/);
 assert.match(node.innerHTML,/25\.5%/);
 assert.doesNotMatch(node.innerHTML,/data-alert-ack|not-an-action|<button/);
 h.controller.renderSavedSquadronReference(null);
 assert.equal(node.hidden,true);
 assert.equal(node.innerHTML,"");
 assert.equal(h.requests.length,0);
}

{
 const h=harness();
 h.controller.setMiningBrowserReference({deposits:[],centers:[],historicalRetrievedAt:"2026-12-13T00:00:00Z",
 historicalDeposits:[{id:321,body:"Diaba 1 a",commodity:"<Gold>",signal:3,rigs:5,latitude:1,longitude:2}]});
 const output=h.node("browseResults").innerHTML;
 assert.match(output,/Historical shared deposits/);
 assert.match(output,/&lt;Gold&gt;/);
 assert.match(output,/1\.000000, 2\.000000/);
 assert.match(output,/Current records unverified/);
 assert.doesNotMatch(output,/data-browse-navigate|data-browse-share|data-browse-review/);
 assert.equal(h.requests.length,0);
}

{
 const h=harness();
 h.controller.renderOwnShipDisplay({ship:{name:"Copperhead",currentMass:110.5,currentJumpRange:25,shieldsUp:false},
   status:{fuelMain:10,fuelReserve:.5,cargo:0,pips:[2,2,2]}});
 assert.equal(h.node("ownMass").textContent,"110.5 t");
 assert.equal(h.node("ownCurrentJump").textContent,"25.00 LY");
 assert.equal(h.node("ownCargo").textContent,"0 t");
 assert.equal(h.node("ownFuel").textContent,"10.5 t");
 assert.equal(h.node("ownShields").textContent,"DOWN");
 h.controller.renderOwnShipDisplay({ship:{},status:{fuelMain:10}});
 assert.equal(h.node("ownFuel").textContent,"10.0 t (main only)");
 h.controller.renderOwnShipDisplay({ship:{currentMass:1040.3,currentJumpRange:25},status:{cargo:1234,fuelMain:0,fuelReserve:0}});
 assert.equal(h.node("ownMass").textContent,"1,040.3 t");
 assert.equal(h.node("ownCargo").textContent,"1,234 t");
 assert.equal(h.node("ownCurrentJump").textContent,"25.00 LY");
 assert.equal(h.node("ownFuel").textContent,"0.0 t");
 h.controller.renderOwnShipDisplay({ship:{},status:{fuelMain:10}});
 assert.equal(h.node("ownCargo").textContent,"—");
 assert.equal(h.node("ownMass").textContent,"—");
 assert.equal(h.node("ownCurrentJump").textContent,"—");
 h.controller.renderOwnShipDisplay({ship:{},status:{fuelMain:NaN,cargo:1.5,pips:[null,2,4]}});
 assert.equal(h.node("ownFuel").textContent,"—");
 assert.equal(h.node("ownCargo").textContent,"—");
 assert.equal(h.node("ownPips").textContent,"—");
 h.controller.renderOwnShipDisplay({ship:{},status:{cargo:135,cargoPartial:true,pips:[2.5,1.5,2]}});
 assert.equal(h.node("ownCargo").textContent,"≥ 135 t");
 assert.equal(h.node("ownPips").textContent,"SYS 2.5 · ENG 1.5 · WEP 2.0");
 h.controller.renderOwnShipDisplay({ship:{},status:{cargo:1.5,cargoPartial:true,pips:[1.2,2,2]}});
 assert.equal(h.node("ownCargo").textContent,"—");
 assert.equal(h.node("ownPips").textContent,"—");
 assert.equal(h.requests.length,0);
}

{
  const h=harness(),c=h.controller;
  assert.equal(c.dataSecurity("SYSTEM_SECURITY_high"),"High (Lawful)");
  assert.equal(c.dataSecurity("$GALAXY_MAP_SECURITY_HIGH_CRIMINAL;"),"High (Criminal)");
  assert.equal(c.dataGovernment("$government_anarchy;","Anarchy"),"Criminal");
  assert.equal(c.dataShipType("panthermkii"),"Panther Clipper Mk II");
  assert.equal(c.dataShipType("orca"),"Orca");
  assert.equal(c.dataShipType("$orca_name;"),"Orca");
  assert.equal(c.dataFacilityType("aphrodite"),"Aphrodite");
  assert.equal(c.dataFacilityType("dual_truss (primary)"),"Dual Truss (Primary)");
  const raw={connected:true,scout:{ship:{type:"orca"},system:{name:"lowercase system"},
    colonization:{enabled:true,source:"manual",projects:[{id:"aphrodite",name:"orca",buildType:"aphrodite",system:"lowercase system"}],availableProjects:[{id:"aphrodite",name:"orca",buildType:"aphrodite",system:"lowercase system"}]}}};
  const saved=clone(raw);
  c.setState(raw);
  assert.equal(c.dataContext(raw).ship,"Orca");
  assert.equal(c.dataContext({...raw,scout:{...raw.scout,ship:{name:"orca",type:"orca"}}}).ship,"orca");
  c.renderRavenCart();
  assert.match(h.node("ravenProjects").innerHTML,/orca \(Aphrodite\)/);
  assert.match(h.node("ravenProjects").innerHTML,/data-raven-project="aphrodite"/);
  assert.match(h.node("ravenProjects").innerHTML,/lowercase system/);
  h.node("browseCommodity").value="tritium";
  c.browseFilterOptions("browseCommodity","All commodities",["tritium"]);
  assert.match(h.node("browseCommodity").innerHTML,/<option value="tritium">Tritium<\/option>/);
  assert.equal(h.node("browseCommodity").value,"tritium");
  assert.deepEqual(raw,saved);

  // Raw status is missing main fuel; use the same detached presentation as Ship Status.
  c.setState({connected:true,ownShipDisplay:{ship:{type:"panthermkii"},status:{fuelMain:128}}});
  const markup=c.dataOperations("ship",{},{},{fuelCapacity:128,type:"panthermkii"},{},{});
  assert.match(markup,/128\.0 t \/ 128\.0 t/);
  assert.match(markup,/Panther Clipper Mk II/);
}
console.log("✓ Clean government, security, ship type and shared main fuel data");

{
  const h=harness(),c=h.controller;
  const older=new Date(Date.now()-6*86400000).toISOString(),newer=new Date(Date.now()-86400000).toISOString();
  const sys={name:"Test",address:"123"};
  c.setState({connected:true,scout:{system:sys,journalSystem:{system:sys.name,address:sys.address,timestamp:older,population:6256103320,security:"Low"}}});
  c.setDataReport({address:"123",name:"Test",status:"available",source:"Spansh",fetchedAt:Date.now()/1000,
    data:{...sys,source:"Spansh",population:6350000000,security:"HighCriminal",updatedAt:older,
      bgsFields:{population:{source:"EliteHub Vault",updatedAt:newer},security:{source:"EliteHub Vault",updatedAt:newer}},
      bgsFactions:{source:"EliteHub Vault",updatedAt:newer},factions:[{name:"Mongrels",influence:71.5,states:["CivilLiberty"]}],stations:[{name:"Port <A>",servicesSource:"Spansh + EDData",servicesUpdatedAt:older,servicesSupplementAt:newer}],bodies:[{name:"Test A",source:"Local Surveyor",updatedAt:older}]}});
  assert.match(h.node("dataSystem").innerHTML,/6,350,000,000/);
  assert.doesNotMatch(h.node("dataSystem").innerHTML,/6,256,103,320/);
  assert.doesNotMatch(h.node("dataSystem").innerHTML,/EliteHub Vault|Record .*ago/);
  assert.match(h.node("dataSource").textContent,/Some data may be outdated/);
  assert.match(h.node("dataSystemMeta").textContent,/High \(Criminal\)/);
  assert.doesNotMatch(h.node("dataDirectory").innerHTML,/Faction report|EliteHub Vault/);
  assert.match(h.node("dataDirectory").innerHTML,/data-state-good.*Civil Liberty/);
  h.node("intelDisplaySources").open=true;
  h.node("intelDirectorySources").open=true;
  c.renderIntelDataSources();
  assert.match(h.node("intelDisplaySourceRows").innerHTML,/Population.*EliteHub Vault · Record .*1 d ago/);
  assert.match(h.node("intelDisplaySourceRows").innerHTML,/Faction influence and states.*EliteHub Vault/);
  assert.match(h.node("intelDisplaySourceRows").innerHTML,/Spansh · Report received · Retrieved/);
  assert.match(h.node("intelDirectorySourceRows").innerHTML,/Mongrels.*EliteHub Vault/);
  assert.match(h.node("intelDirectorySourceRows").innerHTML,/Port &lt;A&gt;.*Spansh \+ EDData/);
  assert.match(h.node("intelDirectorySourceRows").innerHTML,/Test A.*Local Surveyor/);
  h.node("intelSourceFilter").value="test a";c.renderIntelDataSources();
  assert.doesNotMatch(h.node("intelDirectorySourceRows").innerHTML,/Port &lt;A&gt;|Mongrels/);
  h.node("intelSourceFilter").value="";

  assert.equal(h.requests.length,0,"Source inspection must not query community providers");

  c.setDataReport({address:"123",name:"Wrong",status:"available",data:{population:99999}});
  assert.doesNotMatch(h.node("dataSystem").innerHTML,/99,999/);
  c.renderIntelDataSources();
  assert.doesNotMatch(h.node("intelDisplaySourceRows").innerHTML,/EliteHub Vault/);
  c.setDataReport({address:"123",name:"Test",status:"available",source:"EliteHub Vault",data:{...sys,source:"EliteHub Vault",partial:true,population:6350000000,updatedAt:newer}});
  assert.match(h.node("dataSource").textContent,/Partial coverage/);
  assert.match(h.node("dataDirectory").innerHTML,/Complete directory unavailable/);
  assert.doesNotMatch(h.node("dataSystem").innerHTML,/Reported 0 stations/);
}
{
  const h=harness(),c=h.controller,stamp=new Date(Date.now()-60000).toISOString();
  const sys={name:"Fresh",address:"321"};
  c.setState({connected:true,scout:{system:sys}});
  c.setDataReport({address:sys.address,name:sys.name,status:"available",fetchedAt:Date.now()/1000,data:{...sys,population:7,updatedAt:stamp}});
  assert.equal(h.node("dataSource").textContent,"");
  assert.doesNotMatch(h.node("dataSystem").innerHTML,/Spansh|Record .*ago/);
  h.node("intelDisplaySources").open=true;c.renderIntelDataSources();
  assert.match(h.node("intelDisplaySourceRows").innerHTML,/Population.*Spansh/);
}
console.log("✓ Clean Data Display, hidden source diagnostics, dated record vs retrieval, exact scope, partial coverage and no provider requests");
{
  const h=harness(),c=h.controller,now=Date.now();
  const system={name:"Test",address:"123"},stamp=new Date(now-60000).toISOString(),recent=new Date(now-30000).toISOString();
  const frame={connected:true,scout:{system,siteFeedStatus:{ok:true},
    siteFeed:{generatedAt:new Date(now).toISOString(),bgsIntelligence:[{...system,updatedAt:stamp,population:99}]}}};
  c.setState(frame);
  c.setDataReport({address:"123",name:"Test",status:"available",source:"Spansh",
    data:{...system,population:99,updatedAt:stamp}});
  assert.equal(h.requests.length,0);
  c.setState({...frame,scout:{...frame.scout,siteFeed:{...frame.scout.siteFeed,bgsIntelligence:[{...system,updatedAt:recent,population:100}]}}});
  c.renderDataDisplay();
  assert.equal(h.requests.length,1);
  assert.equal(h.requests[0].path,"/api/data-display");
  assert.match(h.node("dataSystem").innerHTML,/>99<\/strong>/);
  h.respond(h.requests[0],null,{address:"123",name:"Test",status:"available",source:"Spansh",data:{...system,population:100,updatedAt:stamp,bgsFields:{population:{source:"Squadron Scout",updatedAt:recent}}}});
  await tick();
  assert.match(h.node("dataSystem").innerHTML,/>100<\/strong>/);
  assert.doesNotMatch(h.node("dataSystem").innerHTML,/Squadron Scout/);
  h.node("intelDisplaySources").open=true;c.renderIntelDataSources();
  assert.match(h.node("intelDisplaySourceRows").innerHTML,/Population.*Squadron Scout · Observed/);
  c.renderDataDisplay();
  assert.equal(h.requests.length,1,"Unchanged squad report must not trigger another refresh");
}
console.log("✓ New relevant squad observation refreshes cached display without per-second provider calls");

{
  const h=harness(),c=h.controller,now=new Date().toISOString();
  const scope={system:"Test",address:"123",timestamp:now};
  const carrier={name:"XYZ-123",marketId:"555",type:"Fleet Carrier",distance:32,services:["Repair"],servicesKnown:true};
  const sc={system:{name:"Test",address:"123"},status:{systemAddress:"123",destination:{name:"XYZ-123",systemAddress:"123"}},
    siteFeedStatus:{ok:true},siteFeed:{generatedAt:now,carriers:[{name:"Pneuma",callsign:"XYZ-123",marketId:"555",role:"logistics",official:true}]},
    journalFacilities:[{...scope,...carrier,services:["Shipyard","Refuel"]}],
    colonization:{targetRequirementsState:"current",targetProjects:[
      {name:"Eleven's Lighthouse",system:"Test",marketId:"97",buildType:"Coriolis",remaining:100,completionPct:60,materials:[{key:"steel",need:100}]},
      {name:"Other Project",system:"Test",marketId:"98",remaining:999,materials:[{key:"titanium",need:999}]}]}};
  const site={name:"Construction Site: Eleven's Lighthouse",marketId:"97",type:"Orbital Construction Site",body:"Test 2"};
  const report={address:"123",name:"Test",status:"available",fetchedAt:Date.now()/1000,data:{stations:[carrier],constructionSites:[site],bodies:[],factions:[]}};
  c.setState({connected:true,scout:sc}); c.setDataReport(report);
  const target=()=>h.node("dataTarget").innerHTML;
  assert.match(target(),/Pneuma/);assert.match(target(),/XYZ-123/);assert.match(target(),/Shipyard/);assert.match(target(),/Logistics/);assert.doesNotMatch(target(),/Repair/);
  c.setState({connected:true,scout:{...sc,status:{systemAddress:"123",destination:{name:"ABC-123",systemAddress:"123"}}}});c.renderDataDisplay();
  assert.doesNotMatch(target(),/Pneuma|Shipyard/);assert.match(target(),/Services not reported/);
  c.setState({connected:true,scout:{...sc,status:{systemAddress:"123",destination:{name:site.name,systemAddress:"123"}}}});c.renderDataDisplay();
  assert.match(target(),/Eleven&#39;s Lighthouse/);assert.match(target(),/60%/);assert.match(target(),/100 t/);assert.match(target(),/Steel/);assert.doesNotMatch(target(),/999|Titanium/);
  c.setState({connected:true,scout:{...sc,colonization:{...sc.colonization,targetRequirementsState:"last_reported"},status:{systemAddress:"123",destination:{name:site.name,systemAddress:"123"}}}});c.renderDataDisplay();
  assert.match(target(),/LAST REPORTED REQUIREMENTS/);assert.doesNotMatch(target(),/60%/);
  c.setState({connected:true,scout:{...sc,status:{systemAddress:"123",destination:{name:"XYZ-123",systemAddress:"456"}}}});c.renderDataDisplay();
  assert.doesNotMatch(target(),/Pneuma|Shipyard/);
}
console.log("✓ Selected fleet carrier identity, observed services, isolated construction requirements and target scope");


{
  const h=harness(),c=h.controller,session="a".repeat(32);
  const sc={source:"standalone-scout-hud-compatibility",sessionId:session,commander:"Synthetic",supportedCapabilities:["materialInventory"],system:{name:"Diaba",address:"123"}};
  const rows=[
    {key:"iron",name:"Iron",category:"raw",grade:1,count:30,capacity:300},
    {key:"carbon",name:"Carbon",category:"raw",grade:1,count:0,capacity:300},
    {key:"gridresistors",name:"Grid Resistors",category:"manufactured",grade:1,count:300,capacity:300},
    {key:"future",name:"Future Part",category:"manufactured",grade:null,count:2,capacity:null},
    {key:"wake",name:"Wake Data",category:"encoded",grade:5,count:55,capacity:100}
  ];
  const report={status:"ready",updatedAt:new Date().toISOString(),rows};
  assert.equal(c.materialValid(report),true);
  assert.equal(c.materialValid({...report,rows:[rows[0],rows[0]]}),false);
  assert.equal(c.materialValid({...report,rows:[{...rows[0],count:-1}]}),false);
  assert.equal(c.materialStock(rows[0]),"Low");assert.equal(c.materialStock(rows[2]),"Full");
  assert.equal(c.materialStock(rows[3]),"Unknown");
  assert.equal(c.materialFilterRows(rows,"Raw",["1"],["Low"],"","name")[0].key,"iron");
  assert.equal(c.materialFilterRows(rows,"All",["5"],["Stocked"],"wake","grade").length,1);
  c.setState({connected:true,scout:sc});
  c.setDataReport({name:"Diaba",address:"123",status:"available",fetchedAt:Date.now()/1000,data:{}});
  assert.equal(h.requests.filter(r=>r.path==="/api/material-inventory").length,0);
  h.node("materialReset").onclick();
  c.setDataModule("Ops","materials");
  assert.equal(h.node("dataNativeMaterials").parentNode,h.node("dataModuleHostOps"));
  let req=h.requests.find(r=>r.path==="/api/material-inventory");assert.ok(req);
  h.respond(req,null,{ok:true,sessionId:session,inventory:report});
  await new Promise(resolve=>setTimeout(resolve,0));
  assert.match(h.node("materialRows").innerHTML,/Grid Resistors/);
  assert.match(h.node("materialRows").innerHTML,/300<small> \/ 300/);
  h.node("materialCatRaw").onclick();assert.match(h.node("materialRows").innerHTML,/Iron/);
  assert.doesNotMatch(h.node("materialRows").innerHTML,/Grid Resistors/);
  h.node("materialStockEmpty").checked=false;h.node("materialStockEmpty").onchange();
  assert.doesNotMatch(h.node("materialRows").innerHTML,/Carbon/);
  h.node("materialReset").onclick();
  h.node("materialSearch").value="future";h.node("materialSearch").oninput();
  assert.match(h.node("materialRows").innerHTML,/Future Part/);assert.doesNotMatch(h.node("materialRows").innerHTML,/Grid Resistors/);
  c.setState({connected:true,scout:{...sc,sessionId:"b".repeat(32)}});
  c.renderMaterials();
  assert.equal(h.node("materialRows").innerHTML,"");
  req=h.requests.filter(r=>r.path==="/api/material-inventory").at(-1);
  h.respond(req,null,{ok:true,sessionId:session,inventory:report});
  await new Promise(resolve=>setTimeout(resolve,0));
  assert.equal(h.node("materialRows").innerHTML,"");
  c.setState({connected:false,scout:sc});c.renderMaterials();
  assert.match(h.node("materialStatus").textContent,/Scout disconnected/);
}
console.log("✓ Engineering materials: demand-only private reads, independent module, grades, quantity filters, search and scope");


{
  const h=harness(),c=h.controller;
  const sc={source:"standalone-scout-hud-compatibility",commander:"Synthetic",sessionId:"a".repeat(32),system:{name:"Diaba",address:"123"}};
  const report={ok:true,sessionId:sc.sessionId,address:"123",origin:"Diaba",kind:"Raw",radius:100,pad:"any",fetchedAt:Date.now()/1000,matches:1,partial:false,rows:[
    {marketId:"1000",station:"<Trader Port>",system:"Sol",type:"Coriolis Starport",trader:"Raw",distance:4.2,arrival:300,pad:"Large"}]};
  c.setState({connected:true,scout:sc});
  c.setDataReport({name:"Diaba",address:"123",status:"available",fetchedAt:Date.now()/1000,data:{}});
  c.setDataModule("Ops","traders");
  c.renderTraders();
  assert.equal(h.requests.filter(r=>r.path==="/api/material-traders").length,0);
  assert.equal(h.node("dataNativeTraders").parentNode,h.node("dataModuleHostOps"));
  const search=c.searchTraders();
  const req=h.requests.find(r=>r.path==="/api/material-traders");
  assert.deepEqual(req.body,{kind:"Raw",radius:100,pad:"any",sessionId:sc.sessionId,address:"123"});
  h.respond(req,null,report);
  await search;
  assert.match(h.node("traderRows").innerHTML,/&lt;Trader Port&gt;/);
  assert.match(h.node("traderRows").innerHTML,/4.2 Ly/);
  assert.equal(h.requests.filter(r=>r.path==="/api/clipboard/system").length,0);
  c.renderTraders();
  assert.equal(h.requests.filter(r=>r.path==="/api/material-traders").length,1);
  const copying=h.node("traderRows").onclick({target:{closest:()=>({dataset:{traderIndex:"0"}})}});
  const copy=h.requests.find(r=>r.path==="/api/clipboard/system");
  assert.deepEqual(copy.body,{action:"copy_to_pc",system:"Sol"});
  h.respond(copy,null,{ok:true,system:"Sol"});await copying;
  h.node("traderEncoded").onclick();
  assert.equal(h.node("traderRows").innerHTML,"");
  const pending=c.searchTraders();
  const second=h.requests.filter(r=>r.path==="/api/material-traders").at(-1);
  assert.equal(second.body.kind,"Encoded");
  c.setState({connected:true,scout:{...sc,system:{name:"Another System",address:"456"}}});
  c.renderTraders();
  h.respond(second,null,{...report,kind:"Encoded",rows:[{...report.rows[0],trader:"Encoded"}]});
  await pending;
  assert.equal(h.node("traderRows").innerHTML,"");
  assert.match(h.node("traderOrigin").textContent,/Another System/);
  c.setState({connected:false,scout:sc});c.renderTraders();
  assert.equal(h.node("traderSearch").disabled,true);
  await c.searchTraders();
  assert.equal(h.requests.filter(r=>r.path==="/api/material-traders").length,2);
}
console.log("✓ Typed trader search: explicit request, escaped results, explicit PC copy, filter and system isolation");

{
  const h=harness(),c=h.controller,session="a".repeat(32);
  // Compare every explicit tradeable ID against the Scout factual catalogue.
  const catalogue=fs.readFileSync(new URL("../standalone/scout/material_catalogue.py",import.meta.url),"utf8");
  assert.equal(c.exchangeCatalogue.size,108);
  const all=[];
  for(const [key,fact] of c.exchangeCatalogue){
    const match=catalogue.match(new RegExp('"'+key+'": \\("([a-z]+)", ([1-5]), "([^"]+)"\\)'));
    assert.ok(match,key);assert.equal(fact.category,match[1],key);assert.equal(fact.grade,Number(match[2]),key);
    all.push({key,name:match[3].trim(),category:fact.category,grade:fact.grade,count:0,capacity:[0,300,250,200,150,100][fact.grade]});
  }
  const by=(key,count=0)=>({...all.find(r=>r.key===key),count});
  // Independently assert all 16/25 grade cells of both families and reject same IDs,
  // special materials, cross-type trades, invalid grade metadata and invalid limits.
  const same=[[0,6,36,216,1296],[3,0,6,36,216],[9,3,0,6,36],[27,9,3,0,6],[81,27,9,3,0]];
  const sameSources=["chemicalstorageunits","chemicalprocessors","chemicaldistillery","chemicalmanipulators","pharmaceuticalisolators"];
  const crossSources=["wornshieldemitters","shieldemitters","shieldingsensors","compoundshielding","imperialshielding"];
  const cross=[[ [6,1],[36,1],[216,1],[1296,1],[7776,1] ],
    [ [2,1],[6,1],[36,1],[216,1],[1296,1] ],
    [ [2,3],[2,1],[6,1],[36,1],[216,1] ],
    [ [2,9],[2,3],[2,1],[6,1],[36,1] ],
    [ [2,27],[2,9],[2,3],[2,1],[6,1] ]];
  for(let i=0;i<5;i++)for(let j=0;j<5;j++){
    let r=c.exchangeRatio(by(sameSources[i]),by(sameSources[j]));
    if(i===j)assert.equal(r,null);
    else assert.deepEqual([r.give,r.receive],i<j?[same[i][j],1]:[1,same[i][j]]);
    r=c.exchangeRatio(by(crossSources[i]),by(sameSources[j]));
    assert.deepEqual([r.give,r.receive],cross[i][j]);
  }
  assert.equal(c.exchangeRatio(by("iron"),by("chemicalstorageunits")),null);
  assert.equal(c.exchangeRatio({...by("iron"),grade:4},by("zinc")),null);
  assert.equal(c.exchangeRatio({key:"guardian_powercell",category:"manufactured",grade:1},by("chemicalstorageunits")),null);
  const source=by("yttrium",50),target=by("carbon",10);
  let p=c.exchangePlan(source,target,50,25);
  assert.equal(p.give,2);assert.equal(p.receive,54);assert.equal(p.keep,38);
  assert.equal(p.sourceAfter,48);assert.equal(p.targetAfter,64);assert.equal(p.extra,14);
  p=c.exchangePlan(by("yttrium",40),by("carbon",290),300,25);
  assert.equal(p.batches,0);assert.equal(p.shortfall,10);assert.equal(p.maxReceive,0);
  p=c.exchangePlan(by("iron",12),by("zinc",0),5,0);
  assert.equal(p.give,12);assert.equal(p.receive,2);assert.equal(p.shortfall,3);
  assert.equal(c.exchangePlan(by("carbon",301),by("vanadium"),20,0),null);
  assert.equal(c.exchangePlan(source,target,301,25),null);
  assert.equal(c.exchangePlan(source,target,10,25).give,0);
  assert.equal(c.exchangePlan(source,target,30.5,25),null);
  assert.equal(c.exchangePlan(source,target,50,101),null);
  const rows=[source,target,by("niobium",150),by("iron",300),{key:"unknown",name:"Unknown Material",category:"raw",grade:1,count:300,capacity:300}];
  const sc={source:"standalone-scout-hud-compatibility",sessionId:session,commander:"Synthetic",supportedCapabilities:["materialInventory"],system:{name:"Diaba",address:"123"}};
  const report={status:"ready",updatedAt:new Date().toISOString(),rows};
  c.setState({connected:true,scout:sc});
  c.setDataReport({name:"Diaba",address:"123",status:"available",fetchedAt:Date.now()/1000,data:{}});
  assert.equal(h.requests.filter(r=>r.path==="/api/material-inventory").length,0);
  c.setDataModule("Ops","exchange");
  assert.equal(h.node("dataNativeExchange").parentNode,h.node("dataModuleHostOps"));
  let req=h.requests.find(r=>r.path==="/api/material-inventory");assert.ok(req);
  h.respond(req,null,{ok:true,sessionId:session,inventory:report});
  await tick();
  assert.match(h.node("exchangeTarget").innerHTML,/Carbon/);
  assert.doesNotMatch(h.node("exchangeTarget").innerHTML,/Unknown Material/);
  h.node("exchangeTarget").value="carbon";h.node("exchangeTarget").onchange();
  h.node("exchangeGoal").value="50";h.node("exchangeGoal").oninput();
  assert.match(h.node("exchangePreview").innerHTML,/Yttrium/);
  assert.match(h.node("exchangePreview").innerHTML,/exchange-give">2/);
  assert.match(h.node("exchangePreview").innerHTML,/exchange-receive">54/);
  assert.match(h.node("exchangeStatus").textContent,/covered/);
  assert.equal(h.requests.filter(r=>r.path==="/api/material-inventory").length,1);
  c.setDataModule("System","materials");
  assert.equal(h.requests.filter(r=>r.path==="/api/material-inventory").length,1);
  h.node("exchangeSource").value="niobium";h.node("exchangeSource").onchange();
  assert.match(h.node("exchangePreview").innerHTML,/Niobium/);
  assert.match(h.node("exchangePreview").innerHTML,/exchange-give">5/);
  h.node("exchangeGoal").value="301";h.node("exchangeGoal").oninput();
  assert.equal(h.node("exchangePreview").innerHTML,"");
  assert.match(h.node("exchangeStatus").textContent,/0 to 300/);
  h.node("exchangeFill").onclick();
  assert.equal(h.node("exchangeGoal").value,"300");
  c.setMaterialsAttempt(0);const pending=c.refreshMaterials();
  req=h.requests.filter(r=>r.path==="/api/material-inventory").at(-1);
  h.respond(req,null,{ok:true,sessionId:session,inventory:{...report,status:"review"}});
  await pending;
  assert.match(h.node("exchangeStatus").textContent,/review/);assert.equal(h.node("exchangePreview").innerHTML,"");
  c.setState({connected:false,scout:sc});c.renderMaterials();
  assert.match(h.node("exchangeStatus").textContent,/disconnected/);
  assert.equal(h.node("exchangeAlternatives").innerHTML,"");
  assert.equal(h.requests.filter(r=>r.path==="/api/material-traders"||r.path==="/api/clipboard/system").length,0);
}
console.log("✓ Material exchange: 108 catalogue facts, complete grade/ratio matrices, reserves, capacity, bundles, direct ranking, shared demand-only inventory, review/disconnect clearing");

{
  const h=harness(),c=h.controller,session="d".repeat(32),stamp=new Date().toISOString();
  const sc={source:"standalone-scout-hud-compatibility",sessionId:session,commander:"Synthetic",supportedCapabilities:["odysseyInventory"],system:{name:"Diaba",address:"123"}};
  const report={locker:{status:"ready",updatedAt:stamp},backpack:{status:"ready",updatedAt:stamp},rows:[
    {key:"graphene",name:"Graphene",category:"asset",locker:8,backpack:2,lockerMission:0,backpackMission:0},
    {key:"healthpack",name:"Medkit",category:"consumable",locker:0,backpack:1,lockerMission:0,backpackMission:0},
    {key:"empty",name:"Empty Good",category:"good",locker:0,backpack:0,lockerMission:0,backpackMission:0},
    {key:"mission",name:"Mission Data",category:"data",locker:0,backpack:0,lockerMission:3,backpackMission:0}]};
  assert.equal(c.odysseyValid(report),true);assert.equal(c.odysseyValid({...report,rows:[report.rows[0],report.rows[0]]}),false);
  assert.equal(c.odysseyValid({...report,rows:[{...report.rows[0],backpack:-1}]}),false);
  c.setState({connected:true,scout:sc});c.setDataReport({name:"Diaba",address:"123",status:"available",fetchedAt:Date.now()/1000,data:{}});
  assert.equal(h.requests.filter(r=>r.path==="/api/odyssey-inventory").length,0);
  h.node("odysseyReset").onclick();c.setDataModule("Ops","odyssey");
  assert.equal(h.node("dataNativeOdyssey").parentNode,h.node("dataModuleHostOps"));
  let req=h.requests.find(r=>r.path==="/api/odyssey-inventory");assert.ok(req);h.respond(req,null,{ok:true,sessionId:session,inventory:report});await tick();
  assert.match(h.node("odysseyRows").innerHTML,/Graphene/);assert.match(h.node("odysseyRows").innerHTML,/\+3 mission/);assert.doesNotMatch(h.node("odysseyRows").innerHTML,/Empty Good/);
  h.node("odysseyCatAssets").onclick();assert.doesNotMatch(h.node("odysseyRows").innerHTML,/Medkit|Mission Data/);
  h.node("odysseyReset").onclick();h.node("odysseyEmpty").checked=true;h.node("odysseyEmpty").onchange();assert.match(h.node("odysseyRows").innerHTML,/Empty Good/);
  h.node("odysseySearch").value="graph";h.node("odysseySearch").oninput();assert.doesNotMatch(h.node("odysseyRows").innerHTML,/Medkit/);
  c.setOdysseyAttempt(0);const pending=c.refreshOdyssey();req=h.requests.filter(r=>r.path==="/api/odyssey-inventory").at(-1);
  h.respond(req,null,{ok:true,sessionId:session,inventory:{...report,backpack:{status:"review",updatedAt:stamp}}});await pending;
  assert.match(h.node("odysseyStatus").textContent,/last confirmed/);assert.match(h.node("odysseyRows").innerHTML,/material-quantity">—/);
  c.setState({connected:true,scout:{...sc,sessionId:"e".repeat(32)}});c.renderOdyssey();assert.equal(h.node("odysseyRows").innerHTML,"");
  req=h.requests.filter(r=>r.path==="/api/odyssey-inventory").at(-1);h.respond(req,null,{ok:true,sessionId:session,inventory:report});await tick();
  assert.equal(h.node("odysseyRows").innerHTML,"");
  c.setState({connected:false,scout:sc});c.renderOdyssey();assert.match(h.node("odysseyStatus").textContent,/disconnected/);
  c.setDataModule("Ops","operations");c.setState({connected:true,scout:sc});const calls=h.requests.length;c.renderOdyssey();assert.equal(h.requests.length,calls);
}
console.log("✓ Odyssey inventory: separate stock, mission quantities, category and stock filters, review totals, session isolation, demand-only reads");

{
  const h=harness(),c=h.controller,session="e".repeat(32);
  const sc={source:"standalone-scout-hud-compatibility",sessionId:session,commander:"Synthetic",supportedCapabilities:["engineeringTrip"],system:{name:"Deciat",address:"123"}};
  const trip={status:"active",name:"Trip <test>",unitsDone:1,unitsTotal:3,visitsDone:1,stopsDone:0,stopsTotal:2,
    next:{engineer:"Felicity Farseer",system:"Deciat",station:"Farseer Inc",docked:true,distanceLy:0,
      jobs:[{item:"FSD <test>",work:"Increased range",quantity:2,completed:1,reason:"rank_up"}],jobCount:1},
    shortageCount:1,unknownCount:1,shortages:[{name:"Chemical Manipulators",missing:2}]};
  assert.equal(c.engineeringTripValid(trip),true);
  assert.equal(c.engineeringTripValid({...trip,unitsDone:4}),false);
  assert.equal(c.engineeringTripValid({...trip,next:{...trip.next,jobs:[{...trip.next.jobs[0],quantity:-1}]}}),false);
  assert.equal(c.engineeringTripValid({...trip,name:"😀".repeat(70)}),true);
  c.setState({connected:true,scout:sc});c.setDataReport({name:"Deciat",address:"123",status:"available",fetchedAt:Date.now()/1000,data:{}});
  assert.equal(h.requests.filter(r=>r.path==="/api/engineering-trip").length,0);
  c.setDataModule("Ops","engineering");
  assert.equal(h.node("dataNativeEngineering").parentNode,h.node("dataModuleHostOps"));
  let req=h.requests.find(r=>r.path==="/api/engineering-trip");assert.ok(req);
  h.respond(req,null,{ok:true,sessionId:session,trip});await tick();
  assert.match(h.node("engineeringTripBody").innerHTML,/Farseer Inc/);
  assert.match(h.node("engineeringTripBody").innerHTML,/Chemical Manipulators/);
  assert.match(h.node("engineeringTripBody").innerHTML,/FSD &lt;test&gt;/);
  assert.match(h.node("engineeringTripBody").innerHTML,/Reputation required/);
  assert.match(h.node("engineeringTripSummary").innerHTML,/1 \/ 3/);
  assert.match(h.node("engineeringTripStatus").textContent,/Docked/);
  assert.equal(h.requests.filter(r=>r.path==="/api/clipboard/system").length,0);
  const copying=h.node("engineeringTripCopy").onclick();
  req=h.requests.filter(r=>r.path==="/api/clipboard/system").at(-1);assert.ok(req);
  assert.equal(req.body.system,"Deciat");h.respond(req,null,{ok:true});await copying;
  assert.match(h.node("engineeringTripStatus").textContent,/Copied Deciat/);
  c.setEngineeringTripAttempt(0);const pending=c.refreshEngineeringTrip();
  req=h.requests.filter(r=>r.path==="/api/engineering-trip").at(-1);
  c.setState({connected:true,scout:{...sc,commander:"Other"}});c.renderEngineeringTrip();
  h.respond(req,null,{ok:true,sessionId:session,trip});await pending;
  assert.equal(h.node("engineeringTripBody").innerHTML,"");
  c.setState({connected:false,scout:sc});c.renderEngineeringTrip();assert.match(h.node("engineeringTripStatus").textContent,/disconnected/);
  assert.equal(h.node("engineeringTripBody").innerHTML,"");
}
console.log("✓ Engineering itinerary: private demand-only read, next stop, manual progress and shortages, explicit clipboard, session invalidation");

{
  const h=harness();
  const now=Date.parse("2026-12-26T22:00:00Z"),status={timestamp:"2026-12-26T21:59:58Z",onFoot:true,onFootOnPlanet:true,onFootExterior:true,bodyName:"Diaba 1",hasLatLong:true,latitude:1.25,longitude:-2.5,inDanger:false};
  const obs={system:{name:"Diaba"},status};
  const seen=h.controller.onFootDisplay(obs,true,now);
  assert.equal(seen.context,"Outside");assert.equal(seen.body,"Diaba 1");assert.equal(seen.position,"1.25000°, -2.50000°");
  assert.equal(seen.danger,"No danger flag");assert.equal(seen.age,"2 s");
  assert.equal(h.controller.onFootDisplay(obs,false,now).context,"Waiting for Scout");
  assert.equal(h.controller.onFootDisplay(obs,true,now+31000).position,"—");
  assert.equal(h.controller.onFootDisplay({system:obs.system,status:{...status,onFoot:false}},true,now).body,"—");
  assert.equal(h.controller.onFootDisplay({system:obs.system,status:{...status,hasLatLong:false}},true,now).position,"—");
  const actions=[{id:"DeployHeatSink",label:"Heat sink",binding:"K",profile:"AX",group:"Thermal management",origin:"imported"},{id:"CycleNextSubsystem",label:"Next subsystem",binding:"J",profile:"Combat",group:"Targeting",origin:"imported"},{id:"UseShieldCell",label:"Shield cell",binding:"",profile:"AX",group:"Defense",origin:"unmapped"}];
  h.controller.setDeck(actions);h.controller.setDeckProfile("AX");
  assert.match(h.node("deckControls").innerHTML,/Heat sink/);
  assert.match(h.node("deckControls").innerHTML,/Next subsystem/);
  assert.equal(h.controller.deckEnqueue("UseShieldCell",false),false);
  assert.equal(h.controller.deckEnqueue("DeployHeatSink",false),true);
  await drain(h,[{path:"/api/ship-deck",body:{action:"send",id:"DeployHeatSink",binding:"K"}}]);
  h.controller.setDeckProfile("Combat");
  assert.equal(h.controller.deckEnqueue("DeployHeatSink",false),false);
  const control=harness(),switchProfile=control.node("onfootButton").onclick();
  await drain(control,[{path:"/api/profile",body:{profile:"onfoot"}}]);await switchProfile;
  assert.equal(control.backend.profile,"onfoot");
}
console.log("✓ AX/on-foot profile controls, independent assignment, fresh on-foot display, mapped-only AX deck");
