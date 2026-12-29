"""Native Qt compact-layout inspection using offline synthetic preview frames.

The optional report-only mode establishes a baseline without silently changing
runtime fit, zoom, data, or panel geometry. Assertions are enabled by default.
"""
import argparse
import json
from pathlib import Path
import sys
from PySide6.QtCore import QEventLoop,QTimer,Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"experiments/overlay-renderer"))
from offline_web import offline_profile

STRESS=r"""(key)=>{
 const system="NGC 2546 Sector UZ-G d10-16",body=system+" 3 A",
 ship="The Long Way Home Across the Dark",
 name="Eleven's Lighthouse · Outer System Construction",
 commander="CMDR Wolf258 Expedition Commander",
 commodity="Low Temperature Diamonds";
 const copy=o=>JSON.parse(JSON.stringify(o));
 let f;
 if(key==="navigation"){renderOverlay({schema:1,connected:true,currentSystem:system,navigation:{active:true,refuelPending:true,nextSystem:"Skaudai Sector JN-S b4-12",destination:system,navigationTargetCount:10003,completedTargets:12,remainingTargets:9991,estimatedRemainingJumps:10004,routeType:"neutron_replot_waypoints"}});return;}
 if(key==="surfaceNavigation"){
  renderSurface({schema:1,connected:true,currentSystem:system,coordinateNavigation:{id:"0".repeat(32),system,body,name:"Canyon entrance · "+name,state:"active",distance:12345670,bearing:359.6,relative:175}});
  return;
 }
 if(["miningIntel","notes","routeItinerary"].includes(key)){
  const model={status:key==="notes"?"LOCAL":key==="miningIntel"?"NEAREST FIRST":"GALAXY ROUTE",subject:key==="notes"?"":key==="miningIntel"?body:"Destination: "+system,summary:key==="notes"?"":"Signal #12 · 158 saved deposits · "+system,cue:key==="routeItinerary"?"NEUTRON WAYPOINT REACHED · "+system:"",rows:key==="notes"?[["Review "+name+" requirements and refill the carrier before departure. Return to "+body+".","","","note"],["UnbrokenReferenceIdentifier0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ","","","note"]]:[[commodity,"12,345.67 km","12 rigs · TARGET","selected"],["Skaudai Sector JN-S b4-12","FUEL STOP","Destination: "+system,"fuel"]],omitted:12,unit:key==="notes"?"lines":key==="miningIntel"?"deposits":"stops"};
  renderUtility(key,model);return;
 }
 if(key==="targetLoadout"){renderLoadout({connected:true,targetLoadout:{pilotName:commander,ship:"Alliance Chieftain",state:"OBSERVED",groups:{offense:[{name:"Long Range Modified Plasma Accelerator",count:3}],defense:[{name:"Prismatic Shield Generator",count:1}],special:[{name:"Detailed Surface Scanner",count:1}]}}});return;}
 const mappings={
 miningCompass:["showcaseFixture","renderShowcase"],dss:["showcaseFixture","renderShowcase"],
 bodyIntelligence:["surveyInstrumentFixture","renderSurveyInstruments"],discoveryAlerts:["surveyInstrumentFixture","renderSurveyInstruments"],discoveryLog:["surveyInstrumentFixture","renderSurveyInstruments"],explorationSummary:["surveyInstrumentFixture","renderSurveyInstruments"],exobiology:["surveyInstrumentFixture","renderSurveyInstruments"],
 own:["shipCombatFixture","renderShipCombat"],target:["shipCombatFixture","renderShipCombat"],bounties:["shipCombatFixture","renderShipCombat"],carrier:["carrierFixture","renderCarrier"],logistics:["logisticsFixture","renderLogistics"],cargo:["cargoMiningFixture","renderCargoMining"],miningSession:["cargoMiningFixture","renderCargoMining"],mission:["operationsFixture","renderOperations"],trade:["operationsFixture","renderOperations"],scoutBoard:["scoutIntelFixture","renderScoutIntel"],scoutNearby:["scoutIntelFixture","renderScoutIntel"],localIntel:["scoutIntelFixture","renderScoutIntel"],factionAlerts:["alertsFixture","renderAlerts"],orderAlerts:["alertsFixture","renderAlerts"]};
 const [fixture,renderer]=mappings[key];f=copy(window[fixture]);
 // Only change text-bearing fields relevant to realistic long game labels;
 // retain all source-state, counts and validation flags in the actual fixtures.
 const walk=(o)=>{if(!o||typeof o!=="object")return;for(const [k,v] of Object.entries(o)){
  if(v&&typeof v==="object"){walk(v);continue;}
  if(typeof v==="string"){
   if(/^(system|systemName|currentSystem|nextSystem|destination|fromSystem|toSystem|originSystem|targetSystem|sourceSystem|destinationSystem|origin)$/i.test(k))o[k]=system;
   else if(/^(body|bodyName|bodyLabel|selectedBody)$/i.test(k))o[k]=body;
   else if(/^(pilot|pilotName|commander|commanderName|claimedBy)$/i.test(k))o[k]=commander;
   else if(/^(station|stationName|port|portName|settlement|settlementName|facilityName|sourceStation|destinationStation)$/i.test(k))o[k]=name;
   else if(k==="commodity"||k==="commodityName")o[k]=commodity;
  }
 }};
 walk(f);
 if(key==="own"&&f.own?.ship){f.own.ship.name=ship;f.own.status.fuelMain=15.99;f.own.status.fuelReserve=0;}
 if(key==="target"&&f.target){f.target.pilotName=commander;f.target.bounty=9876543210;f.target.legalAmounts={GlobalBounty:9876543210};}
 if(key==="exobiology"){f.survey.biology.roster[0].species="Stratum Tectonicas";f.survey.expedition.exobiology.estimatedBase=199999999;f.survey.expedition.exobiology.potentialFirstLoggedBonus=799999996;}
 if(key==="bodyIntelligence"){f.survey.bodyIntel.name=body;f.survey.bodyIntel.mappingGainMin=12500000;f.survey.bodyIntel.mappingGainMax=22999999;}
 if(key==="localIntel"){f.localIntel.controllingFaction="Regiment of Imperial Mongrels Expedition Command";f.localIntel.factions[0].name=f.localIntel.controllingFaction;}
 if(key==="logistics"&&f.logistics?.projects?.length){f.logistics.projects[0].name=name;f.logistics.projects[0].system=system;f.logistics.rows[0].need=201360;f.logistics.remaining=f.logistics.rows.reduce((n,r)=>n+r.need,0);f.logistics.collectionTrips=Math.ceil(f.logistics.remaining/f.logistics.capacity);f.logistics.deliveryTrips=f.logistics.collectionTrips;}
 if(key==="cargo"&&f.cargo?.items?.length){f.cargo.items[0].name=commodity;f.cargo.used=1234;f.cargo.capacity=1234;f.cargo.free=0;f.cargo.items=[{name:commodity,count:1234,missionCount:0}];f.cargo.limpets=0;}
 if(key==="mission"&&f.mission?.orders?.length)f.mission.orders[0].task="Raise influence and complete construction logistics · "+name;
 if(key==="trade"&&f.trade?.routes?.[0]?.legs?.length){f.trade.routes[0].legs[0].commodity=commodity;}
 if(key==="scoutBoard"&&f.scoutBoard?.jobs?.length)f.scoutBoard.jobs[0].system=system;
 if(key==="bounties"){renderBounties({schema:1,connected:true,bounties:{unclaimed:9876543210,runEarned:9876543210,runKills:12345,last:1234567,controllingFaction:{name:"Regiment of Imperial Mongrels Expedition Command",unclaimed:9876543210,runEarned:9876543210}}});return;}
 if(key==="factionAlerts"&&f.factionAlerts?.alerts?.length)f.factionAlerts.alerts[0].title="Faction security warning · "+system;
 if(key==="orderAlerts"&&f.orderAlerts?.alerts?.length)f.orderAlerts.alerts[0].title="Construction delivery priorities changed · "+name;
 if(key==="dss"){
   const maps=f.survey.targets.map((r,i)=>({...r,name:system+" "+(i+4)+" A",firstMappingCandidate:i===0,bioSignals:i===0?3:null,bioComplete:false,dssGainMin:12500000,dssGainMax:22999999}));
   delete f.survey.overview;delete f.survey.biology;
   f.survey.director={schema:1,mode:"combined",mappingCount:3,bioCount:3,mappingTotal:4,bioTotal:3,mappingTargets:maps,bioTargets:[
     {name:system+" 4 A",signals:3,completed:1,collectionComplete:false,coverage:"identified",distanceLs:420,bioBaseMin:19010800,bioBaseMax:21010800,dssGainMin:12500000,dssGainMax:22999999},
     {name:system+" 7 A",signals:2,completed:0,collectionComplete:false,coverage:"partial",distanceLs:860,bioBaseMin:1000000,bioBaseMax:4000000,dssGainMin:180000,dssGainMax:260000},
     {name:system+" 8 A",signals:1,completed:0,collectionComplete:false,coverage:"unknown",distanceLs:null,bioBaseMin:null,bioBaseMax:null,dssGainMin:null,dssGainMax:null}
   ]};
 }
 window[renderer](f);
}"""
CHECK=r"""()=>{
 const p=document.querySelector('section[aria-label]:not([hidden])'),b=p.getBoundingClientRect(),limit=1.5;
 const out=[],numberWrap=[];
 const visible=e=>{const c=getComputedStyle(e);return e.getClientRects().length&&c.visibility!=="hidden"&&c.display!=="none"};
 const path=e=>e.id?"#"+e.id:e.tagName.toLowerCase()+[...e.classList].slice(0,3).map(v=>"."+v).join("");
 const leafText=e=>[...e.childNodes].filter(n=>n.nodeType===3&&n.textContent.trim());
 for(const e of p.querySelectorAll("*")){
   if(!visible(e)||e instanceof SVGElement||e.closest("svg"))continue;
   const er=e.getBoundingClientRect(),style=getComputedStyle(e);
   // A deliberately assistive-only source label is not a clipped pilot
   // instrument. Validate its exact allowlist and bounds before excluding it.
   if(e.dataset.emphasis==="source"&&style.clipPath==="inset(50%)"){
     if(innerWidth>380||er.width>1.5||er.height>1.5||
       !["OBSERVED","CURRENT","LOCAL SCAN","LOCAL TELEMETRY","JOURNAL OBSERVED"].includes(e.textContent)||
       e.dataset.warning==="true"||e.getAttribute("aria-hidden")==="true"||
       ["Surface navigation preview","Mining intel preview","Mining session preview","Cargo hold preview"].includes(p.getAttribute("aria-label"))||
       !e.closest("header,.head")||er.left<b.left-limit||er.right>b.right+limit)
       out.push([path(e),"invalid-assistive-source",0,e.textContent.trim().slice(0,80)]);
     continue;
   }
   if(er.right>b.right+limit||er.left<b.left-limit)out.push([path(e),"box-outside",Math.round(Math.max(er.right-b.right,b.left-er.left)),e.textContent.trim().slice(0,80)]);
   if(e.clientWidth>0&&e.scrollWidth>e.clientWidth+limit&&["hidden","clip","auto","scroll"].includes(style.overflowX)&&leafText(e).length)out.push([path(e),"text-clip",e.scrollWidth-e.clientWidth,e.textContent.trim().slice(0,80)]);
   for(const n of leafText(e)){
     // A pre-wrapped trailing space can hang beyond a text box but
     // does not clip visible glyphs. Measure the visible text range.
     const text=n.textContent, leading=text.length-text.trimStart().length, trailing=text.trimEnd().length;
     if(trailing<=leading)continue;
     const r=document.createRange();r.setStart(n,leading);r.setEnd(n,trailing);
     for(const m of text.matchAll(/\d[\d,]{3,}(?:\.\d+)?/g)){
       const nr=document.createRange();nr.setStart(n,m.index);nr.setEnd(n,m.index+m[0].length);
       const lines=new Set([...nr.getClientRects()].filter(x=>x.width>0).map(x=>Math.round(x.top)));
       if(lines.size>1)numberWrap.push([path(e),m[0]]);
     }
     for(const t of r.getClientRects()){
       if(t.left<b.left-limit||t.right>b.right+limit)out.push([path(e),"text-outside",Math.round(Math.max(t.right-b.right,b.left-t.left)),n.textContent.trim().slice(0,80)]);
       if(t.width>0&&style.display!=="inline"&&(t.left<er.left-limit||t.right>er.right+limit))out.push([path(e),"text-outside-cell",Math.round(Math.max(t.right-er.right,er.left-t.left)),n.textContent.trim().slice(0,80)]);
     }
   }
 }
 const status=p.querySelector("header .status,header .state,.discovery-meta .status,.head #state");
 const chrome=status?{text:status.textContent,emphasis:status.dataset.emphasis||"",assistiveOnly:getComputedStyle(status).clipPath==="inset(50%)"}:null;
 return {height:Math.round(b.height),docOverflow:Math.max(0,document.documentElement.scrollWidth-innerWidth),numberWrap,chrome,headerHeight:Math.round((p.querySelector("header,.discovery-banner")||p).getBoundingClientRect().height),issues:out.filter((x,i,a)=>a.findIndex(y=>JSON.stringify(x)===JSON.stringify(y))===i)};
}"""

def run(report_dir,report_only=False,source_root=ROOT):
    sys.path.insert(0,str(source_root/"experiments/overlay-renderer"))
    from studio_preview import preview_html,TEMPLATES
    from studio_layout import default_panel
    report_dir.mkdir(parents=True,exist_ok=True)
    app=QApplication([])
    app.setQuitOnLastWindowClosed(False)
    view=QWebEngineView()
    profile=offline_profile(view)
    page=QWebEnginePage(profile,view)
    view.setPage(page)
    view.resize(500,1200)
    view.show()

    def wait_for(start,timeout=10000):
        loop=QEventLoop()
        values=[]
        timer=QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        def done(value):
            values.append(value)
            loop.quit()
        timer.start(timeout)
        start(done)
        if not values:loop.exec()
        timer.stop()
        assert values,"Native renderer timed out"
        return values[0]

    def js(code):
        output=wait_for(lambda done: page.runJavaScript(
            "JSON.stringify((()=>{try{return {ok:true,value:("+code+")}}catch(e){return {ok:false,error:String(e)}}})())",0,done))
        assert output,("No JavaScript result",code[:200])
        value=json.loads(output)
        assert value["ok"],value
        return value.get("value")

    def resize(width):
        view.resize(width,1200)
        # Wait for actual Chromium viewport rather than assuming resize is synchronous.
        for _ in range(10):
            if js("innerWidth")==width:return
            loop=QEventLoop();QTimer.singleShot(60,loop.quit);loop.exec()
        raise AssertionError(("Viewport width unavailable",width,js("innerWidth")))

    rows=[]
    for key in TEMPLATES:
        html=preview_html(source_root,key,{**default_panel(),"motion":"off"})
        loop=QEventLoop()
        finished=[]
        def loaded(ok):
            finished.append(ok);loop.quit()
        page.loadFinished.connect(loaded)
        timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(loop.quit);timer.start(15000)
        view.setHtml(html)
        if not finished:loop.exec()
        timer.stop();page.loadFinished.disconnect(loaded)
        assert finished and finished[-1],key
        for stressed in (False,True):
            if stressed:
                try:js("("+STRESS+")("+json.dumps(key)+")")
                except AssertionError as exc:raise AssertionError((key,"stress fixture",str(exc))) from exc
            for width in (300,360,500):
                resize(width)
                result=js("("+CHECK+")()")
                row={"key":key,"width":width,"stress":stressed,**result}
                rows.append(row)
                if not report_only and result["chrome"]:
                    chrome=result["chrome"]
                    excluded={"miningCompass","miningIntel","miningSession","cargo","discoveryAlerts"}
                    if chrome["emphasis"]=="source" and key not in excluded and width<=380:
                        # data-warning is tested explicitly by packaged qualification.
                        assert chrome["assistiveOnly"],(key,width,chrome)
                    elif chrome["emphasis"]!="source" or key in excluded or width>380:
                        assert not chrome["assistiveOnly"],(key,width,chrome)
                if key=="own" and not report_only:
                    # The existing three metric rows now carry six values; the
                    # near-full rounded tank reading must stay on one line.
                    fuel=js(r"""(()=>{const e=document.getElementById('fuelTank'),r=document.createRange();
                      r.selectNodeContents(e);return {tank:e.textContent,pct:document.getElementById('fuelPercent').textContent,
                      lines:[...r.getClientRects()].filter(x=>x.width>0).length,
                      metrics:[...document.querySelectorAll('#shipFlight .metric')].length};})()""")
                    assert fuel=={"tank":"≈16.0/16.0 t" if stressed else "10.0/16.0 t",
                                  "pct":"99%" if stressed else "63%","lines":1,"metrics":6},(width,fuel)
                if key=="trade" and not report_only:
                    # Directional endpoints must remain legible without relying
                    # on an arrow that disappears at compact widths.
                    route_layout=js(r"""(()=>[...document.querySelectorAll('#routes .places')].map(p=>{
                      const [a,b]=p.querySelectorAll('.place'),arrow=p.querySelector('.arrow');
                      const ax=a.getBoundingClientRect(),bx=b.getBoundingClientRect();
                      const labels=[...p.querySelectorAll('.place-label')];
                      const oneLine=labels.every(e=>{
                        const range=document.createRange();range.selectNodeContents(e);
                        const rects=[...range.getClientRects()].filter(r=>r.width>0);
                        return rects.length===1&&rects[0].width<=e.getBoundingClientRect().width+1;
                      });
                      return {labels:labels.map(e=>e.textContent),oneLine,
                         below:bx.top>=ax.bottom-1,side:bx.left>=ax.right-1,
                         arrow:getComputedStyle(arrow).display!=='none'};
                    }))()""")
                    assert route_layout and all(r["labels"]==["FROM","TO"] and r["oneLine"] and
                        (r["below"] and not r["arrow"] if width<=340 else r["side"] and r["arrow"])
                        for r in route_layout),(width,route_layout)
                selected=key in ("mission","trade","scoutBoard","scoutNearby","localIntel")
                if (stressed and width==300) or (selected and width in (300,500)):
                    # A DOM resize is synchronous with the JS measurement, but
                    # the Qt compositor can still have the previous frame.
                    paint=QEventLoop();QTimer.singleShot(300,paint.quit);paint.exec()
                    shot=view.grab()
                    filename=key+"-"+str(width)+(("" if width==300 else "-stress") if stressed else "-normal")+".png"
                    shot.copy(0,0,shot.width(),min(shot.height(),result["height"]+25)).save(str(report_dir/filename))
                if result["issues"] or result["docOverflow"] or result["numberWrap"]:
                    print("COMPACT_LAYOUT",json.dumps(row,ensure_ascii=True),flush=True)
    if not report_only:
        # Exercise the contextual racing face at the existing compact sizes;
        # leave the original route/surface compass coverage intact.
        html=preview_html(source_root,"surfaceNavigation",{**default_panel(),"motion":"off"})
        finished=[];loop=QEventLoop()
        def loaded_race(ok):
            finished.append(ok);loop.quit()
        page.loadFinished.connect(loaded_race)
        timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(loop.quit);timer.start(15000)
        view.setHtml(html)
        if not finished:loop.exec()
        timer.stop();page.loadFinished.disconnect(loaded_race)
        assert finished and finished[-1]
        for width in (300,360,500):
            resize(width)
            for stressed in (False,True):
                js(r"""(()=>{renderSurfaceOrRace({connected:true,raceGuidance:{runId:"a".repeat(32),
                    phase:"running",state:"live",lap:12,laps:50,index:44,count:64,vehicle:"Ship",
                    datum:"terrain",gateRadius:70,elapsed:498.4,observedAt:Date.now()/1000,
                    distance:"""+("123456789" if stressed else "675")+r""",bearing:72,relative:26,
                    heightError:"""+("-1293456" if stressed else "38")+r"""}});return true})()""")
                result=js("("+CHECK+")()")
                rows.append({"key":"surface-racing","width":width,"stress":stressed,**result})
                assert js("(()=>{const r=document.getElementById('raceRing');return getComputedStyle(r).display!=='none' && getComputedStyle(r).stroke!=='none' && r.getBoundingClientRect().width>0})()") is True
                if width in (300,500):
                    paint=QEventLoop();QTimer.singleShot(200,paint.quit);paint.exec()
                    shot=view.grab()
                    shot.copy(0,0,shot.width(),min(shot.height(),result["height"]+25)).save(
                        str(report_dir/f"surface-racing-{width}-{'stress' if stressed else 'normal'}.png"))
        js("(()=>{renderSurfaceOrRace({connected:false});return true;})()")
        assert js("document.getElementById('raceFace').hidden") is True
    if not report_only:
        # The on-foot profile reuses the own-status window and geometry, but
        # must preview the dedicated vitals layout rather than ship gauges.
        html=preview_html(source_root,"own",{**default_panel(),"motion":"off"},profile="onfoot")
        finished=[];loop=QEventLoop()
        def loaded_foot(ok):
            finished.append(ok);loop.quit()
        page.loadFinished.connect(loaded_foot)
        timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(loop.quit);timer.start(15000)
        view.setHtml(html)
        if not finished:loop.exec()
        timer.stop();page.loadFinished.disconnect(loaded_foot)
        assert finished and finished[-1]
        assert js("document.getElementById('ownTitle').textContent")=="ON-FOOT STATUS"
        assert js("document.getElementById('healthValue').textContent")=="84%"
        for stressed in (False,True):
            if stressed:
                js("(()=>{const f=structuredClone(window.onFootFixture);f.own.foot.selectedWeapon='Long engineered plasma weapon with a long display name';delete f.own.foot.health;f.own.foot.oxygen=0;renderShipCombat(f);return true;})()")
                assert js("document.getElementById('oxygenValue').textContent")=="0%"
                assert js("document.getElementById('healthTrack').dataset.known")=="false"
            for width in (300,360,500):
                resize(width)
                result=js("("+CHECK+")()")
                rows.append({"key":"own-onfoot","width":width,"stress":stressed,**result})
                if width in (300,500):
                    paint=QEventLoop();QTimer.singleShot(300,paint.quit);paint.exec()
                    shot=view.grab()
                    shot.copy(0,0,shot.width(),min(shot.height(),result["height"]+25)).save(
                        str(report_dir/f"own-onfoot-{width}-{'stress' if stressed else 'normal'}.png"))
        js("(()=>{renderShipCombat(window.shipCombatFixture);return true;})()")
        assert js("document.getElementById('ownTitle').textContent")=="SHIP STATUS"
        assert js("document.getElementById('footVitals').hidden") is True
    if not report_only:
        html=preview_html(source_root,"target",{**default_panel(),"motion":"off"},profile="ax")
        finished=[];loop=QEventLoop()
        def loaded_ax(ok):
            finished.append(ok);loop.quit()
        page.loadFinished.connect(loaded_ax)
        timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(loop.quit);timer.start(15000)
        view.setHtml(html)
        if not finished:loop.exec()
        timer.stop();page.loadFinished.disconnect(loaded_ax)
        assert finished and finished[-1]
        assert js("document.getElementById('targetTitle').textContent")=="AX TARGET INTEL"
        assert js("document.getElementById('axHearts').textContent")=="5"
        assert js("document.getElementById('axSpeed').textContent")=="530 m/s"
        assert js("document.getElementById('targetLegal').hidden") is True
        for stressed in (False,True):
            if stressed:
                js("(()=>{const f=structuredClone(window.axTargetFixture);f.target.subsystem.name='Long selected subsystem label for a stress test';delete f.target.scanStage;renderShipCombat(f);return true;})()")
                assert js("document.getElementById('axScan').textContent")=="—"
            for width in (300,360,500):
                resize(width)
                result=js("("+CHECK+")()")
                rows.append({"key":"target-ax","width":width,"stress":stressed,**result})
                if width in (300,500):
                    paint=QEventLoop();QTimer.singleShot(300,paint.quit);paint.exec()
                    shot=view.grab()
                    shot.copy(0,0,shot.width(),min(shot.height(),result["height"]+25)).save(
                        str(report_dir/f"target-ax-{width}-{'stress' if stressed else 'normal'}.png"))
        js("(()=>{renderShipCombat(window.shipCombatFixture);return true;})()")
        assert js("document.getElementById('targetTitle').textContent")=="TARGET INTELLIGENCE"
        assert js("document.getElementById('axDetails').hidden") is True
        assert js("document.getElementById('targetLegal').hidden") is False
        # AX equipment preview at real compact widths with a long ship name.
        html=preview_html(source_root,"targetLoadout",{**default_panel(),"motion":"off"},profile="ax")
        finished=[];loop=QEventLoop()
        def loaded_ax_equipment(ok):
            finished.append(ok);loop.quit()
        page.loadFinished.connect(loaded_ax_equipment)
        timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(loop.quit);timer.start(15000)
        view.setHtml(html)
        if not finished:loop.exec()
        timer.stop();page.loadFinished.disconnect(loaded_ax_equipment)
        assert finished and finished[-1]
        assert js("document.getElementById('loadoutTitle').textContent")=="AX EQUIPMENT"
        assert js("document.getElementById('axLive').textContent")=="SHIP HARDPOINTS · DEPLOYED"
        for stressed in (False,True):
            if stressed:
                js("(()=>{const f=structuredClone(window.axEquipmentFixture);f.targetLoadout.pilotName='Long Expedition Ship Name — AX Support and Rescue';delete f.targetLoadout.hardpointsDeployed;f.targetLoadout.groups.special.push({name:'Decontamination Limpet Controller',count:1});renderLoadout(f);return true;})()")
                assert js("document.getElementById('axLive').hidden") is True
            for width in (300,360,500):
                resize(width)
                result=js("("+CHECK+")()")
                rows.append({"key":"ax-equipment","width":width,"stress":stressed,**result})
                if width in (300,500):
                    paint=QEventLoop();QTimer.singleShot(300,paint.quit);paint.exec()
                    shot=view.grab()
                    shot.copy(0,0,shot.width(),min(shot.height(),result["height"]+25)).save(
                        str(report_dir/f"ax-equipment-{width}-{'stress' if stressed else 'normal'}.png"))
        js("renderLoadout({connected:true,targetLoadout:{mode:'AX',state:'WAITING'}})")
        assert js("document.getElementById('groups').children.length")==0
        assert js("document.getElementById('state').textContent")=="WAITING"
        # On-foot equipment preview: all known/unknown modification states.
        html=preview_html(source_root,"targetLoadout",{**default_panel(),"motion":"off"},profile="onfoot")
        finished=[];loop=QEventLoop()
        def loaded_foot_equipment(ok):
            finished.append(ok);loop.quit()
        page.loadFinished.connect(loaded_foot_equipment)
        timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(loop.quit);timer.start(15000)
        view.setHtml(html)
        if not finished:loop.exec()
        timer.stop();page.loadFinished.disconnect(loaded_foot_equipment)
        assert finished and finished[-1]
        assert js("document.getElementById('loadoutTitle').textContent")=="ON-FOOT EQUIPMENT"
        assert js("document.querySelectorAll('.foot-item').length")==4
        assert js("document.querySelector('.foot-mods[data-known=false]').textContent")=="Modifications unverified"
        for stressed in (False,True):
            if stressed:
                js("(()=>{const f=structuredClone(window.footEquipmentFixture);f.targetLoadout.pilotName='Long Settlement and Surface Operations Loadout';f.targetLoadout.suit.mods[0]='Long modification name for equipment layout stress test';renderLoadout(f);return true;})()")
            for width in (300,360,500):
                resize(width)
                result=js("("+CHECK+")()")
                rows.append({"key":"foot-equipment","width":width,"stress":stressed,**result})
                if width in (300,500):
                    paint=QEventLoop();QTimer.singleShot(300,paint.quit);paint.exec()
                    shot=view.grab()
                    shot.copy(0,0,shot.width(),min(shot.height(),result["height"]+25)).save(
                        str(report_dir/f"foot-equipment-{width}-{'stress' if stressed else 'normal'}.png"))
        js("renderLoadout({connected:true,targetLoadout:{mode:'FOOT',state:'WAITING'}})")
        assert js("document.getElementById('groups').children.length")==0
        assert js("document.getElementById('state').textContent")=="WAITING"
        # The actual on-foot Cargo placement uses a separate backpack preview.
        html=preview_html(source_root,"cargo",{**default_panel(),"motion":"off"},profile="onfoot")
        finished=[];loop=QEventLoop()
        def loaded_backpack(ok):
            finished.append(ok);loop.quit()
        page.loadFinished.connect(loaded_backpack)
        timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(loop.quit);timer.start(15000)
        view.setHtml(html)
        if not finished:loop.exec()
        timer.stop();page.loadFinished.disconnect(loaded_backpack)
        assert finished and finished[-1]
        assert js("document.getElementById('title').textContent")=="ON-FOOT BACKPACK"
        assert js("document.getElementById('total').textContent")=="30"
        assert js("document.getElementById('missionTotal').textContent")=="3"
        assert js("document.querySelectorAll('.category').length")==4
        assert js("document.querySelectorAll('.item').length")==7
        for stressed in (False,True):
            if stressed:
                js("(()=>{const f=structuredClone(window.backpackFixture);f.cargo.items[0].name='Long settlement mission specimen with extended identifying label';f.cargo.items[0].count=12345;f.cargo.totals[1].count+=12343;renderBackpack(f);return true;})()")
            for width in (300,360,500):
                resize(width)
                result=js("("+CHECK+")()")
                rows.append({"key":"foot-backpack","width":width,"stress":stressed,**result})
                if width in (300,500):
                    paint=QEventLoop();QTimer.singleShot(300,paint.quit);paint.exec()
                    shot=view.grab()
                    shot.copy(0,0,shot.width(),min(shot.height(),result["height"]+25)).save(
                        str(report_dir/f"foot-backpack-{width}-{'stress' if stressed else 'normal'}.png"))
        js("renderBackpack({connected:true,cargo:{mode:'FOOT',state:'WAITING'}})")
        assert js("document.getElementById('ready').hidden") is True
        assert js("document.querySelectorAll('.item').length")==0
        assert js("document.getElementById('state').textContent")=="WAITING"
        html=preview_html(source_root,"mission",{**default_panel(),"motion":"off"},profile="onfoot")
        finished=[];loop=QEventLoop()
        def loaded_missions(ok):
            finished.append(ok);loop.quit()
        page.loadFinished.connect(loaded_missions)
        timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(loop.quit);timer.start(15000)
        view.setHtml(html)
        if not finished:loop.exec()
        timer.stop();page.loadFinished.disconnect(loaded_missions)
        assert finished and finished[-1]
        assert js("document.getElementById('title').textContent")=="ON-FOOT MISSIONS"
        assert js("document.getElementById('total').textContent")=="3"
        assert js("document.querySelectorAll('.mission-row').length")==3
        for stressed in (False,True):
            if stressed:
                js("(()=>{const f=structuredClone(window.footMissionFixture);f.mission.rows[0].name='Unusually long settlement mission assignment needing a detailed display';f.mission.rows[0].destinationSettlement='Extended Research and Development Settlement Name';f.mission.rows[0].minutesRemaining=123456;f.mission.rows[0].taggedCarried=12345;renderFootMissions(f);return true;})()")
            for width in (300,360,500):
                resize(width);result=js("("+CHECK+")()")
                rows.append({"key":"foot-missions","width":width,"stress":stressed,**result})
                if width in (300,500):
                    paint=QEventLoop();QTimer.singleShot(300,paint.quit);paint.exec()
                    shot=view.grab()
                    shot.copy(0,0,shot.width(),min(shot.height(),result["height"]+25)).save(str(report_dir/f"foot-missions-{width}-{'stress' if stressed else 'normal'}.png"))
        js("renderFootMissions({connected:true,mission:{mode:'FOOT',state:'WAITING'}})")
        assert js("document.querySelectorAll('.mission-row').length")==0
        assert js("document.getElementById('state').textContent")=="WAITING"
    view.close()
    page.deleteLater();profile.deleteLater();view.deleteLater()
    app.processEvents()
    (report_dir/"compact-layout.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")
    problems=[r for r in rows if r["issues"] or r["docOverflow"]]
    print(f"COMPACT_LAYOUT_SUMMARY {len(rows)} observations; {len(problems)} with horizontal containment failures",flush=True)
    wraps=[(r["key"],r["width"],r["stress"],item) for r in rows for item in r["numberWrap"]]
    print(f"COMPACT_NUMBER_WRAP {len(wraps)} grouped numeric tokens split across lines",flush=True)
    if not report_only:
        assert not problems,problems[:5]
        assert not wraps,wraps
        # Ensure Studio exercises the modern director instead of the old
        # redundant summary and sample-progress demo.
        assert "studioDirectorFrame" in preview_html(source_root,"dss",default_panel())

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--report-dir",type=Path,default=ROOT/"compact-layout-report")
    parser.add_argument("--report-only",action="store_true",help="Diagnostic baseline; never used as a release qualification gate.")
    parser.add_argument("--source-root",type=Path,default=ROOT)
    args=parser.parse_args()
    run(args.report_dir,args.report_only,args.source_root.resolve())
