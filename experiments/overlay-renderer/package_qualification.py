"""Synthetic package-only diagnostic. No network or installed configuration."""
import json
from pathlib import Path
import sys
import tempfile
import time
import traceback
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from PySide6.QtCore import QEventLoop,QTimer,QEvent,QPointF,Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from overlay_studio import Studio,handle_save_close
from studio_preview import TEMPLATES,preview_html
from studio_layout import default_panel,rectangle,load
from studio_opacity import load as load_opacity
from asset_root import asset_root
from offline_web import runtime_versions,allowed_url
from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEngineSettings

def main():
    if len(sys.argv)!=2 or not getattr(sys,"frozen",False): return 2
    report=Path(sys.argv[1])
    result={"ok":False,"packaged":True,"templates":[],"rendered":[],"statusChrome":{}}
    try:
        result["runtime"]=runtime_versions()
        assert result["runtime"]["pyside"] and result["runtime"]["qt"]
        assert allowed_url(QUrl("data:text/html,hello")) and allowed_url(QUrl("about:blank"))
        assert not any(allowed_url(QUrl(u)) for u in ("https://example.invalid/","file:///C:/test","http://127.0.0.1:1/","blob:https://example.invalid/id"))
        root=asset_root()
        for key in TEMPLATES:
            html=preview_html(root,key,default_panel())
            assert "SYNTHETIC" in html
            result["templates"].append(key)
        from qt_live_mining import mining_html
        from qt_live_survey import survey_html
        from qt_live_survey_instruments import survey_instrument_html
        from qt_live_combat import combat_html,bounty_html,loadout_html
        from qt_live_carrier import carrier_html
        from qt_live_logistics import logistics_html
        from qt_live_cargo_mining import instrument_html
        from qt_live_operations import operations_html
        from qt_live_scout_intel import intel_html
        from qt_live_alerts import alerts_html
        from qt_live_utility import utility_html
        from surface_navigation_template import surface_html
        for html in (surface_html(root),mining_html(root),survey_html(root),carrier_html(root),logistics_html(root),
                     *(survey_instrument_html(root,k) for k in ("explorationSummary","exobiology","bodyIntelligence","discoveryAlerts","discoveryLog")),
                     *(combat_html(root,k) for k in ("own","target")),bounty_html(root),loadout_html(root),
                     *(instrument_html(root,k) for k in ("cargo","miningSession")),
                     *(operations_html(root,k) for k in ("mission","trade")),
                     *(intel_html(root,k) for k in ("scoutBoard","scoutNearby","localIntel")),
                     *(alerts_html(root,k) for k in ("factionAlerts","orderAlerts")),
                     *(utility_html(root,k) for k in ("miningIntel","notes","routeItinerary"))):
            assert 'class="preview"' not in html and "ADVANCED PREVIEW · READ-ONLY" not in html
        result["liveFooterRemoved"]=True
        app=QApplication([])
        app.setQuitOnLastWindowClosed(False)
        with tempfile.TemporaryDirectory(prefix="mongrel-studio-package-test-") as tmp:
            layout=Path(tmp)/"studio.json"
            studio=Studio(layout)
            studio.screen_timer.stop()
            studio.preview_timer.stop()
            assert studio.view is None, "Studio should show its controls before creating WebEngine"
            studio.show()
            studio.ensure_preview_view()
            assert studio.web_profile.isOffTheRecord()
            attr=QWebEngineSettings.WebAttribute
            for flag in (attr.LocalContentCanAccessRemoteUrls,attr.LocalContentCanAccessFileUrls,
                         attr.JavascriptCanOpenWindows,attr.JavascriptCanAccessClipboard,attr.JavascriptCanPaste,
                         attr.LocalStorageEnabled,attr.DnsPrefetchEnabled):
                assert not studio.page.settings().testAttribute(flag)
            result["offlinePolicy"]=True
            for key in ("navigation","surfaceNavigation","factionAlerts","bounties","miningCompass","logistics","own","carrier","dss","explorationSummary","exobiology","bodyIntelligence","discoveryAlerts","discoveryLog","targetLoadout","miningIntel","notes","routeItinerary","cargo","miningSession","mission","trade","scoutBoard","scoutNearby","localIntel","orderAlerts","target"):
                studio.instrument.setCurrentIndex(studio.instrument.findData(key))
                studio.preview_timer.stop()
                loop=QEventLoop()
                loaded=[]
                def finished(ok):
                    loaded.append(ok)
                    loop.quit()
                studio.view.loadFinished.connect(finished)
                timer=QTimer()
                timer.setSingleShot(True)
                timer.timeout.connect(loop.quit)
                timer.start(15000)
                studio.render_preview()
                if not loaded: loop.exec()
                timer.stop()
                studio.view.loadFinished.disconnect(finished)
                assert loaded and loaded[-1]
                values=[]
                def done(value):
                    values.append(value)
                    loop.quit()
                timer.start(5000)
                studio.page.runJavaScript("""JSON.stringify({
                    appearance:document.documentElement.dataset.appearance,
                    sections:[...document.querySelectorAll('section[aria-label]')].filter(e=>!e.hidden).map(e=>e.getAttribute('aria-label')),
                    synthetic:document.body.textContent.includes('SYNTHETIC'),
                    chrome:(()=>{
                        const section=document.querySelector('section[aria-label]:not([hidden])');
                        const chip=section?.querySelector('header .status,header .state,.discovery-meta .status,.head #state');
                        if(!chip)return {ok:false,missing:true};
                        const original=chip.textContent,tone=chip.dataset.tone,warning=chip.getAttribute('data-warning');
                        const before=chip.getBoundingClientRect(),panel=section.getBoundingClientRect();
                        const excluded=['Surface navigation preview','Mining intel preview','Mining session preview','Cargo hold preview'];
                        const quietEligible=!!chip.closest('header,.head')&&!excluded.includes(section.getAttribute('aria-label'));
                        chip.removeAttribute('data-warning');
                        // Exercise the same element as a routine source, a real
                        // operating state, a true caution, and a restored source.
                        const states=[['OFFLINE','neutral'],['ACTIVE','live'],['REFUEL REQUIRED','attention'],['ARRIVED','positive']];
                        const colors=new Set();
                        writeOverlayText(chip,'CURRENT');
                        const sourceStyle=getComputedStyle(chip), sourceRect=chip.getBoundingClientRect();
                        const quiet=chip.dataset.emphasis==='source'&&chip.textContent==='CURRENT'&&
                            (quietEligible?sourceStyle.boxShadow==='none'&&parseFloat(sourceStyle.paddingLeft)===0&&
                             (innerWidth>380||sourceRect.width<=1.5&&sourceRect.height<=1.5&&sourceStyle.clipPath!=='none'):
                             sourceStyle.boxShadow!=='none'&&parseFloat(sourceStyle.paddingLeft)>0);
                        chip.setAttribute('data-warning','true');
                        const warningOverrides=getComputedStyle(chip).boxShadow!=='none'&&chip.getBoundingClientRect().width>1.5;
                        chip.removeAttribute('data-warning');
                        const matched=states.every(([label,expected])=>{
                            writeOverlayText(chip,label);
                            const style=getComputedStyle(chip);
                            colors.add(style.color);
                            return chip.dataset.tone===expected&&chip.dataset.emphasis==='operational'&&chip.textContent===label&&
                                parseFloat(style.paddingLeft)>0&&style.boxShadow!=='none'&&chip.getBoundingClientRect().width>1.5;
                        });
                        writeOverlayText(chip,original);
                        if(warning!==null)chip.setAttribute('data-warning',warning);
                        return {ok:!!original&&tone===overlayStatusTone(original)&&matched&&colors.size===4&&quiet&&warningOverrides,
                            quietEligible,quiet,warningOverrides,label:original,tone,within:before.right<=panel.right+1&&before.left>=panel.left-1};
                    })()
                })""",0,done)
                if not values: loop.exec()
                timer.stop()
                assert values
                observed=json.loads(values[0])
                chrome=observed.pop("chrome")
                assert observed=={"appearance":"standard","sections":[TEMPLATES[key][1]],"synthetic":True},observed
                assert chrome["ok"] and chrome["within"],(key,chrome)
                result["statusChrome"][key]=chrome
                if key in ("bounties","target"):
                    values.clear()
                    test_script = """JSON.stringify({
                        name:document.getElementById('voucherFaction').textContent,
                        unclaimed:document.getElementById('factionUnclaimed').textContent,
                        earned:document.getElementById('factionEarned').textContent
                    })""" if key=="bounties" else """(() => {
                        const f={schema:1,connected:true,target:{verifiedTarget:true,pilotName:'Qualification contact',ship:'Chieftain',scanStage:3,legalStatus:'Warrant',bounty:1000}};
                        // Simulate Windows Animation effects OFF on every runner.
                        const originalMatchMedia=window.matchMedia;
                        window.matchMedia=()=>({matches:true});
                        document.documentElement.dataset.motion='system';
                        renderShipCombat(f);
                        const suppressed=!activeAlert&&document.getElementById('targetAlert').hidden;
                        document.documentElement.dataset.motion='on';
                        f.target.scanStage=1;delete f.target.pilotName;
                        renderShipCombat(f,true);
                        const deferred=targetAlertPending()&&!activeAlert&&document.getElementById('targetAlert').hidden;
                        const started=presentTargetAlert()==='animated';
                        const first=activeAlert?.[0];
                        const duration=first?.effect.getTiming().duration??null;
                        f.target.scanStage=2;f.target.bounty=1100;renderShipCombat(f,true);presentTargetAlert();
                        const same=activeAlert?.[0]===first;
                        f.target.scanStage=3;f.target.pilotName='Override contact';f.target.legalStatus='Wanted';
                        renderShipCombat(f);
                        const enriched=activeAlert?.[0]===first&&document.querySelector('.target-alert-word').textContent==='WANTED';
                        stopTargetAlert();renderShipCombat(f);
                        const quiet=document.getElementById('targetAlert').hidden;
                        // A freshly selected anonymous ship of the same hull
                        // begins a new scan cycle and warrants its own cue.
                        f.target.scanStage=2;delete f.target.pilotName;renderShipCombat(f);
                        const next=!!activeAlert;
                        document.documentElement.dataset.motion='off';renderShipCombat(f);
                        const off=document.getElementById('targetAlert').hidden;
                        window.matchMedia=originalMatchMedia;
                        return JSON.stringify({suppressed,deferred,started,duration,same,enriched,quiet,next,off,status:document.getElementById('legalStatus').textContent});
                    })()"""
                    timer.start(5000)
                    studio.page.runJavaScript(test_script,0,done)
                    if not values: loop.exec()
                    timer.stop()
                    assert values
                    checked=json.loads(values[0])
                    if key=="bounties":
                        assert checked=={"name":"Example faction","unclaimed":"2,810,000 Cr","earned":"1,320,000 Cr"},checked
                        result["issuerBountyPreview"]=True
                    else:
                        assert checked["duration"]==2300,checked
                        assert all(checked[k] for k in ("suppressed","deferred","started","same","enriched","quiet","next","off")),checked
                        assert checked["status"]=="WANTED",checked
                        result["targetAlertPreview"]=True
                motion_scripts={
                    "own": """(() => {
                        const f=JSON.parse(JSON.stringify(window.shipCombatFixture)),ship=f.own.ship,status=f.own.status,root=document.documentElement;
                        const off={schema:1,connected:false};
                        window.matchMedia=()=>({matches:true});root.dataset.motion='on';
                        renderShipCombat(off);f.own.telemetryMode='OBSERVED';renderShipCombat(f);
                        const sweep=$('fuelFullSweep');
                        const baseline=!$('shieldValue').getAnimations().length&&!$('fuelPercent').getAnimations().length&&!sweep.getAnimations().length&&
                           $('fuelTank').textContent==='10.0/16.0 t'&&$('fuel').textContent==='10.5 t'&&$('fuelReserve').textContent==='0.5 t';
                        status.fuelMain=4;status.lowFuel=true;ship.shieldsUp=false;status.pips=[4,2,0];renderShipCombat(f);
                        const warn=$('fuelArc').dataset.low==='true'&&$('fuelPercent').textContent==='25%'&&!!$('fuelPercent').getAnimations()[0];
                        const first=$('shieldValue').getAnimations()[0],shield=!!first&&$('shieldValue').textContent==='DOWN';
                        const pips=$('pip0').querySelector('strong').textContent==='4.0'&&
                           getComputedStyle($('pip0').querySelector('.pip-bar b')).transitionProperty==='width';
                        renderShipCombat(f);const repeat=$('shieldValue').getAnimations()[0]===first;
                        status.lowFuel=false;status.fuelMain=15.99;renderShipCombat(f);
                        const near=$('fuelPercent').textContent==='99%'&&$('fuelTank').textContent==='≈16.0/16.0 t'&&!sweep.getAnimations().length;
                        status.fuelMain=16;renderShipCombat(f);const filled=sweep.getAnimations()[0];
                        const full=!!filled&&filled.effect.getTiming().duration===2200&&$('fuelPercent').textContent==='100%'&&$('fuel').textContent==='16.5 t';
                        renderShipCombat(f);const fullRepeat=sweep.getAnimations()[0]===filled;
                        status.fuelMain=15.99;renderShipCombat(f);status.fuelMain=16;renderShipCombat(f);
                        const noJitter=!sweep.getAnimations().length;
                        status.fuelMain=12;renderShipCombat(f);status.fuelMain=16;renderShipCombat(f);
                        const rearmed=!!sweep.getAnimations()[0];
                        f.own.telemetryMode='LAST OBSERVED';renderShipCombat(f);const stale=!$('shieldValue').getAnimations().length&&!sweep.getAnimations().length&&$('fuelArc').dataset.low==='false'&&getComputedStyle($('fuelArc')).transitionProperty==='none';
                        f.own.telemetryMode='OBSERVED';renderShipCombat(f);const noReplay=!sweep.getAnimations().length;
                        delete status.fuelReserve;renderShipCombat(f);const missingReserve=$('fuel').textContent==='—'&&$('fuelReserve').textContent==='—'&&$('fuelTank').textContent==='16.0/16.0 t';
                        status.fuelMain=10;status.fuelReserve=0;delete ship.fuelCapacity;renderShipCombat(f);
                        const missingCap=$('fuelPercent').textContent==='—'&&$('fuelTank').textContent==='10.0 t'&&$('fuel').textContent==='10.0 t'&&$('fuelReserve').textContent==='0.0 t';
                        ship.fuelCapacity=16;delete status.fuelMain;renderShipCombat(f);
                        const missingMain=$('fuelTank').textContent==='—/16.0 t'&&$('fuel').textContent==='—'&&$('fuelReserve').textContent==='0.0 t';
                        status.fuelMain=16;renderShipCombat(f);const noUnknownReplay=!sweep.getAnimations().length;
                        status.fuelMain=8;renderShipCombat(f);ship.name='Different ship';ship.shieldsUp=true;status.fuelMain=16;renderShipCombat(f);
                        const changed=!$('shieldValue').getAnimations().length&&!sweep.getAnimations().length;
                        root.dataset.motion='system';ship.shieldsUp=false;renderShipCombat(f);const system=!$('shieldValue').getAnimations().length&&getComputedStyle($('fuelArc')).transitionProperty==='none';
                        root.dataset.motion='off';ship.shieldsUp=true;status.fuelMain=8;renderShipCombat(f);status.fuelMain=16;renderShipCombat(f);
                        const disabled=!$('shieldValue').getAnimations().length&&!sweep.getAnimations().length;
                        root.dataset.motion='on';renderShipCombat(f);const noDeferred=!sweep.getAnimations().length;
                        return JSON.stringify({baseline,warn,shield,pips,repeat,near,full,fullRepeat,noJitter,rearmed,stale,noReplay,missingReserve,missingCap,missingMain,noUnknownReplay,changed,system,disabled,noDeferred});
                    })()""",
                    "navigation": """(() => {
                        const f={schema:1,connected:true,currentSystem:'Alpha',navigation:{active:true,completed:false,routeType:'galaxy_exact_jumps',
                          destination:'Gamma',nextSystem:'Beta',navigationTargetCount:2,completedTargets:0,remainingTargets:2,estimatedRemainingJumps:2}};
                        const n=f.navigation,root=document.documentElement,off={schema:1,connected:false};
                        window.matchMedia=()=>({matches:true});root.dataset.motion='on';renderOverlay(off);renderOverlay(f);
                        const baseline=!routeCue;
                        f.currentSystem='Beta';n.nextSystem='Gamma';n.completedTargets=1;n.remainingTargets=1;n.estimatedRemainingJumps=1;renderOverlay(f);
                        const first=routeCue,advanced=!!first&&routeCueElement===$('next')&&$('percent').textContent==='50%'&&$('remaining').textContent==='1';
                        renderOverlay(f);const repeat=routeCue===first;
                        f.currentSystem='Gamma';n.active=false;n.completed=true;n.completedTargets=2;n.remainingTargets=0;delete n.nextSystem;renderOverlay(f);
                        const arrived=!!routeCue&&routeCue!==first&&$('state').textContent==='ARRIVED'&&$('percent').textContent==='100%';
                        renderOverlay({schema:1,connected:false,savedNavigation:{destination:'Gamma',nextSystem:'Beta'}});const saved=!routeCue&&$('state').textContent==='SAVED · UNVERIFIED';
                        renderOverlay(f);const reconnect=!routeCue;
                        root.dataset.motion='system';n.destination='Delta';f.currentSystem='Delta';renderOverlay(f);
                        const system=!routeCue&&getComputedStyle($('arc')).transitionProperty==='none';
                        root.dataset.motion='off';renderOverlay(f);const disabled=!routeCue;
                        return JSON.stringify({baseline,advanced,repeat,arrived,saved,reconnect,system,disabled});
                    })()""",
                    "carrier": """(() => {
                        const f=JSON.parse(JSON.stringify(window.carrierFixture)),r=f.carrier.route,t=f.carrier.timing,root=document.documentElement;
                        window.matchMedia=()=>({matches:true});root.dataset.motion='on';renderCarrier({schema:1,connected:false});renderCarrier(f);
                        const baseline=!phaseCue&&!carrierProgressCue;
                        t.remainingSeconds=546;renderCarrier(f);const tick=!phaseCue&&$('clock').textContent==='09:06';
                        t.status='lockdown';t.padStatus='locked';renderCarrier(f);
                        const first=phaseCue,locked=!!first&&$('phaseName').textContent==='PAD LOCKDOWN'&&$('evidence').textContent==='ESTIMATED / UNVERIFIED';
                        t.remainingSeconds=500;renderCarrier(f);const repeat=phaseCue===first;
                        t.status='transit';r.completedJumps++;r.remainingJumps--;renderCarrier(f);
                        const transit=!!phaseCue&&phaseCue!==first&&!!carrierProgressCue&&$('progress').textContent==='8 / 18';
                        t.status='estimated_ready';t.remainingSeconds=0;renderCarrier(f);const estimated=$('phase').dataset.stage==='estimated-ready'&&$('evidence').textContent==='ESTIMATED / UNVERIFIED';
                        t.status='ready';t.estimated=false;renderCarrier(f);const ready=$('phase').dataset.stage==='ready'&&$('evidence').textContent==='JOURNAL OBSERVED';
                        root.dataset.motion='off';t.status='cooldown';t.remainingSeconds=180;renderCarrier(f);const disabled=!phaseCue&&!carrierProgressCue;
                        return JSON.stringify({baseline,tick,locked,repeat,transit,estimated,ready,disabled});
                    })()""",
                    "explorationSummary": """(() => {
                        const f=JSON.parse(JSON.stringify(window.surveyInstrumentFixture)),s=f.survey,o=s.overview,root=document.documentElement;
                        const originalMatchMedia=window.matchMedia;
                        root.dataset.motion='on';renderSurveyInstruments({schema:1,connected:false});renderSurveyInstruments(f,true);
                        const figures=$('expKnown').textContent==='14 / 21'&&$('expBioWorlds').textContent==='2'&&$('expBioWorlds').dataset.detected==='true'&&$('expSystemValue').textContent==='~4,650,000 Cr'&&$('expTotal').textContent==='~12,500,000 Cr';
                        const layer=$('scanCompletion'),panel=layer.parentElement;
                        o.known=21;renderSurveyInstruments(f,true);const countsNotEvidence=!scanCompletionPending()&&layer.hidden;
                        o.fssComplete=true;renderSurveyInstruments(f,true);
                        const deferred=scanCompletionPending()&&layer.hidden;
                        panel.hidden=true;const waiting=presentScanCompletion()==='waiting'&&scanCompletionPending();panel.hidden=false;
                        const started=presentScanCompletion()==='animated',cue=scanPlaying?.[0];
                        const duration=cue?.effect.getTiming().duration===2400;
                        const complete=$('expMeter').dataset.met==='true'&&$('expFss').textContent==='FSS COMPLETE'&&!layer.hidden&&layer.textContent.includes('SCAN COMPLETE');
                        renderSurveyInstruments(f,true);const repeat=presentScanCompletion()==='none'&&scanPlaying?.[0]===cue;
                        s.historicalOnly=true;delete s.expedition;delete s.biology;renderSurveyInstruments(f);
                        const historical=$('expState').textContent==='HISTORICAL'&&$('expTotal').textContent==='—'&&layer.hidden&&!scanPlaying;
                        renderSurveyInstruments({schema:1,connected:false});const offline=$('expSystem').textContent==='—'&&$('expMeter').hidden&&layer.hidden;
                        s.historicalOnly=false;renderSurveyInstruments(f);const reconnect=layer.hidden&&!scanCompletionPending();
                        o.fssComplete=false;renderSurveyInstruments(f);o.fssComplete=true;renderSurveyInstruments(f);
                        const correction=layer.hidden&&!scanCompletionPending();
                        s.system='Initial already complete';renderSurveyInstruments(f);const initialComplete=layer.hidden&&!scanCompletionPending();
                        s.system='Reduced motion system';o.fssComplete=false;renderSurveyInstruments(f);
                        root.dataset.motion='system';window.matchMedia=()=>({matches:true});
                        o.fssComplete=true;renderSurveyInstruments(f,true);
                        const reduced=presentScanCompletion()==='reduced-motion'&&layer.hidden&&$('expFss').textContent==='FSS COMPLETE';
                        root.dataset.motion='on';renderSurveyInstruments(f);const noReplay=layer.hidden&&!scanCompletionPending();
                        s.system='Next live system';delete o.fssComplete;o.known=14;renderSurveyInstruments(f);
                        o.known=21;renderSurveyInstruments(f);const countStillQuiet=layer.hidden&&!scanCompletionPending();
                        o.fssComplete=true;renderSurveyInstruments(f,true);const next=presentScanCompletion()==='animated';
                        s.system='Jumped away';renderSurveyInstruments(f);const jumpClears=layer.hidden&&!scanCompletionPending()&&!scanPlaying;
                        window.matchMedia=originalMatchMedia;
                        return JSON.stringify({figures,countsNotEvidence,deferred,waiting,started,duration,complete,repeat,historical,offline,reconnect,correction,initialComplete,reduced,noReplay,countStillQuiet,next,jumpClears});
                    })()""",
                    "exobiology": """(() => {
                        const f=JSON.parse(JSON.stringify(window.surveyInstrumentFixture)),s=f.survey,b=s.biology,root=document.documentElement;
                        window.matchMedia=()=>({matches:false});root.dataset.motion='system';renderSurveyInstruments({schema:1,connected:false});renderSurveyInstruments(f);
                        const estimates=$('bioTotal').textContent==='~25,000,000 Cr'&&$('bioBonus').textContent==='~100,000,000 Cr'&&$('bioSold').textContent==='1,200,000 Cr';
                        const bearing=$('bioBearing').textContent==='BEARING 270° · NORTH REF';
                        const rosterOk=$('bioRoster').textContent.includes('Stratum Tectonicas\\nSAMPLING')&&$('bioRoster').textContent.includes('GENUS CONFIRMED');
                        b.nearestMeters=510;renderSurveyInstruments(f);const met=$('bioDistance').dataset.met==='true';
                        delete b.nearestMeters;delete b.nearestBearing;renderSurveyInstruments(f);
                        const missing=$('bioMeter').hidden&&$('bioBearing').textContent==='—'&&$('bioDistance').textContent.includes('POSITION UNAVAILABLE');
                        b.samples=3;delete b.requiredMeters;renderSurveyInstruments(f);const seg=$('bioSegments').querySelectorAll('i')[2],cue=seg.getAnimations()[0];
                        const complete=!!cue&&$('bioDistance').textContent==='SAMPLE COMPLETE';renderSurveyInstruments(f);
                        const repeat=seg.getAnimations()[0]===cue;root.dataset.motion='off';renderSurveyInstruments(f);const disabled=!seg.getAnimations().length;
                        b.roster.push({genus:'Tussock',status:'genus_confirmed',coverage:'partial_habitat_catalog',minBase:1000000,maxBase:9000000},{genus:'Fungoida',species:'Fungoida Gelata',status:'completed',coverage:'identified_species',minBase:3330000,maxBase:3330000});b.rosterMore=2;renderSurveyInstruments(f);
                        const dense=$('bioRoster').textContent.includes('Fungoida Gelata\\nCOMPLETE')&&$('bioRoster').textContent.includes('Tussock\\nGENUS CONFIRMED')&&$('bioRoster').textContent.includes('+2 more genera')&&$('bioSpacing').hidden&&$('bioBearing').hidden&&$('bioSamples').textContent==='3 / 3';

                        renderSurveyInstruments({schema:1,connected:false});const offline=$('bioSamples').textContent==='—'&&$('bioSold').textContent==='—';
                        return JSON.stringify({estimates,bearing,met,missing,complete,repeat,disabled,offline,roster:rosterOk,dense});
                    })()""",
                    "bodyIntelligence": """(() => {
                        const f=JSON.parse(JSON.stringify(window.surveyInstrumentFixture)),b=f.survey.bodyIntel;
                        renderSurveyInstruments(f);
                        const figures=$('bodyGravity').textContent==='0.42 g'&&$('bodyTemp').textContent==='189 K'&&$('bodySignals').textContent==='3'&&$('bodyGain').textContent==='250,000 – 320,000 Cr (est.)';
                        f.survey.bodyIntel={name:'Unscanned destination',focus:'destination'};renderSurveyInstruments(f);
                        const waiting=$('bodyClass').textContent==='Waiting for local scan'&&$('bodyFocus').textContent==='SELECTED DESTINATION'&&$('bodyGravity').textContent==='—';
                        f.survey.bodyIntel=b;f.survey.historicalOnly=true;renderSurveyInstruments(f);const historical=$('bodyName').textContent==='—'&&$('bodyValue').textContent==='—';
                        renderSurveyInstruments({schema:1,connected:false});const offline=$('bodyState').textContent==='OFFLINE';
                        return JSON.stringify({figures,waiting,historical,offline});
                    })()""",
                    "discoveryAlerts": """(() => {
                        const f=JSON.parse(JSON.stringify(window.surveyInstrumentFixture)),s=f.survey,d=s.discoveries,el=$('discoveryBanner');
                        document.documentElement.dataset.motion='system';window.matchMedia=()=>({matches:false});
                        renderSurveyInstruments({schema:1,connected:false});
                        d.banner={kind:'first_discovery_system',name:'New system',timestamp:'2026-12-19T21:00:01+00:00'};
                        renderSurveyInstruments(f);
                        const baseline=$('discoveryRows').textContent.includes('POTENTIAL FIRST DISCOVERY')&&$('discoveryTarget').textContent==='New system',cue=el.getAnimations()[0];
                        d.events.unshift({kind:'first_discovery_body',name:'New body',timestamp:'2026-12-19T21:00:02+00:00'});d.count++;renderSurveyInstruments(f);
                        const routine=el.getAnimations()[0]===cue&&$('discoveryTarget').textContent==='New system';
                        const newEvent=!!cue;
                        renderSurveyInstruments(f);const repeat=el.getAnimations()[0]===cue;
                        document.documentElement.dataset.motion='off';renderSurveyInstruments(f);const disabled=!el.getAnimations().length;
                        document.documentElement.dataset.motion='system';renderSurveyInstruments({schema:1,connected:false});renderSurveyInstruments(f);
                        const reconnect=!el.getAnimations().length;s.historicalOnly=true;renderSurveyInstruments(f);const historical=$('discoveryRows').textContent==='—'&&!el.getAnimations().length;
                        return JSON.stringify({baseline,newEvent,routine,repeat,disabled,reconnect,historical});
                    })()""",
                    "discoveryLog": """(() => {
                        const f=JSON.parse(JSON.stringify(window.surveyInstrumentFixture)),d=f.survey.discoveries;
                        renderSurveyInstruments(f);
                        const rows=$('logRows').textContent.includes('FIRST BODY CANDIDATE · 3')&&$('logCount').textContent==='2 EVENTS';
                        d.count=30;renderSurveyInstruments(f);const more=$('logMore').textContent==='+28 earlier events';
                        f.survey.historicalOnly=true;renderSurveyInstruments(f);const historical=!$('logRows').textContent.includes('FIRST BODY CANDIDATE');
                        return JSON.stringify({rows,more,historical});
                    })()""",
                    "dss": """(() => {
                        const f=JSON.parse(JSON.stringify(window.showcaseFixture)),s=f.survey,o=s.overview,b=s.biology,root=document.documentElement;
                        window.matchMedia=()=>({matches:true});root.dataset.motion='on';renderShowcase({schema:1,connected:false});renderShowcase(f);
                        const exact=$('surveyKnown').textContent==='14 / 21'&&$('surveyEstimate').textContent==='~4,650,000 Cr'&&$('surveyMapped').textContent==='3';
                        const baseline=$('bioSamples').textContent==='2 / 3'&&!$('bioSegments').querySelectorAll('i')[1].getAnimations().length;
                        const far=$('bioDistance').textContent==='MOVE 180 m FARTHER'&&$('bioDistance').dataset.met==='false';
                        o.known=21;o.fssComplete=true;b.nearestMeters=502;renderShowcase(f);
                        const complete=$('surveyMeter').dataset.complete==='true'&&$('surveyFss').textContent==='FSS COMPLETE';
                        const met=$('bioDistance').dataset.met==='true'&&$('bioDistance').textContent.startsWith('DISTANCE MET');
                        delete b.nearestMeters;renderShowcase(f);const missing=$('bioMeter').hidden&&$('bioDistance').textContent.includes('POSITION UNAVAILABLE');
                        b.samples=3;delete b.requiredMeters;renderShowcase(f);const seg=$('bioSegments').querySelectorAll('i')[2],first=seg.getAnimations()[0];
                        const sampled=!!first&&$('bioSamples').textContent==='3 / 3'&&$('bioDistance').textContent==='SAMPLE COMPLETE';
                        renderShowcase(f);const repeat=seg.getAnimations()[0]===first;
                        root.dataset.motion='off';renderShowcase(f);const disabled=!seg.getAnimations().length;
                        delete s.biology;s.historicalOnly=true;renderShowcase(f);const historical=$('bioCard').hidden&&$('surveyStatus').textContent==='HISTORICAL';
                        return JSON.stringify({exact,baseline,far,complete,met,missing,sampled,repeat,disabled,historical});
                    })()""",
                    "bounties": """(() => {
                        const f={schema:1,connected:true,bounties:{unclaimed:200000,runEarned:100000,runKills:1}};
                        const off={schema:1,connected:false},root=document.documentElement;
                        window.matchMedia=()=>({matches:true});
                        root.dataset.motion='on';renderBounties(off);renderBounties(f);renderBounties(f);
                        const baseline=!bountyCue;
                        f.bounties.unclaimed=250000;f.bounties.runEarned=150000;f.bounties.runKills=2;renderBounties(f);
                        const first=bountyCue,award=!!first&&$('voucherGain').textContent==='+50,000 Cr'&&
                            $('voucherTotal').textContent==='250,000 Cr'&&!$('voucherCountup').hidden;
                        renderBounties(f);const repeat=bountyCue===first;
                        f.bounties.unclaimed=0;renderBounties(f);const redemption=bountyCue===first&&$('voucherCountup').hidden;
                        renderBounties(off);renderBounties(f);const reconnect=!bountyCue;
                        root.dataset.motion='system';f.bounties.runEarned+=100;renderBounties(f);const system=!bountyCue;
                        root.dataset.motion='off';f.bounties.runEarned+=100;renderBounties(f);const disabled=!bountyCue;
                        root.dataset.motion='on';f.bounties.runEarned+=100;renderBounties(f);const override=!!bountyCue;
                        f.bounties.runEarned=0;f.bounties.runKills=0;renderBounties(f);const reset=!bountyCue;
                        return JSON.stringify({baseline,award,repeat,redemption,reconnect,system,disabled,override,reset});
                    })()""",
                    "logistics": """(() => {
                        const f=JSON.parse(JSON.stringify(window.logisticsFixture)),d=f.logistics,root=document.documentElement;
                        const off={schema:1,connected:false},fill=()=>document.querySelector('.project-progress-track i');
                        window.matchMedia=()=>({matches:true});root.dataset.motion='on';
                        renderLogistics(off);renderLogistics(f);const baseline=!fill().getAnimations().length;
                        const design=document.querySelector('#projects small').textContent==='Aphrodite · Example system'&&ravenDesignLabel('some custom name')==='some custom name';
                        const hierarchy=document.querySelector('.project-progress strong').textContent==='62%'&&fill().style.width==='62%';
                        const basis=$('tripBasis').textContent==='Ship capacity: 1,234 t per load'&&$('sourceTime').textContent==='Source: 2026-12-19 00:00:00 UTC';
                        d.projects[0].completionPct=65;d.rows[1].need-=200;d.remaining-=200;renderLogistics(f);
                        const first=fill().getAnimations()[0],material=document.querySelectorAll('[data-material-key]')[2];
                        const progress=!!first&&fill().style.width==='65%'&&$('remaining').textContent==='3,480 t';
                        const delivery=!!material.getAnimations().length;
                        d.updatedAt='2026-12-19T00:00:01Z';renderLogistics(f);const repeat=fill().getAnimations()[0]===first;
                        d.state='CONFIRMING';renderLogistics(f);
                        const confirming=$('state').textContent==='CONFIRMING'&&$('state').dataset.warning==='false'&&
                            $('notice').dataset.warning==='false'&&$('remaining').textContent==='3,480 t';
                        d.state='CONFIRM WITH RAVEN';renderLogistics(f);
                        const expired=$('state').textContent==='CONFIRM WITH RAVEN'&&$('state').dataset.warning==='true';
                        d.state='REPORT UNCERTAIN';renderLogistics(f);
                        const uncertain=!document.querySelector('.project-progress')&&!$('remaining').getAnimations().length&&!$('tripBasis').textContent&&$('notice').dataset.warning==='true'&&$('sourceTime').textContent.startsWith('Source: ');
                        d.state='CURRENT';renderLogistics(f);const reconnect=!fill().getAnimations().length;
                        d.projects[0].completionPct=100;renderLogistics(f);
                        const completed=document.querySelector('.project-progress').dataset.complete==='true'&&
                            document.querySelector('.project-progress').getAnimations().length===1;
                        d.projects[0].name='Another project';d.projects[0].completionPct=30;renderLogistics(f);
                        const switched=!fill().getAnimations().length;
                        root.dataset.motion='system';d.projects[0].completionPct=40;renderLogistics(f);const system=!fill().getAnimations().length;
                        root.dataset.motion='off';d.projects[0].completionPct=50;renderLogistics(f);const disabled=!fill().getAnimations().length;
                        return JSON.stringify({baseline,design,hierarchy,basis,progress,delivery,repeat,confirming,expired,uncertain,reconnect,completed,switched,system,disabled});
                    })()""",
                    "miningCompass": """(() => {
                        const f=JSON.parse(JSON.stringify(window.showcaseFixture)),m=f.mining,root=document.documentElement;
                        const off={schema:1,connected:false},arrow=()=>document.querySelector('#center .arrow');
                        const ring=()=>document.querySelector('#deposit .fix-ring'),range=()=>document.querySelector('#deposit .range');
                        window.matchMedia=()=>({matches:true});root.dataset.motion='on';
                        renderShowcase(off);delete m.center.nav.relative;m.center.nav.bearing=359; renderShowcase(f);
                        m.center.nav.bearing=1;renderShowcase(f);const wrap=arrow().style.transform==='rotate(361deg)'&&
                            document.querySelector('#center .bearing').textContent==='001°';
                        const motion=arrow().getAnimations()[0];
                        const bounded=!!motion&&motion.effect.getTiming().duration>=110&&motion.effect.getTiming().duration<=240;
                        m.center.nav.distance=1230;renderShowcase(f);
                        const unchangedAngle=arrow().getAnimations()[0]===motion;
                        motion.pause();motion.currentTime=motion.effect.getTiming().duration*.5;
                        m.center.nav.bearing=355;renderShowcase(f);
                        const reverse=arrow().getAnimations()[0],keys=reverse?.effect.getKeyframes();
                        const duringTurn=!!reverse&&reverse!==motion&&Math.abs(parseFloat(keys[0].transform.slice(7))-360.375)<.1&&
                            Math.abs(parseFloat(keys[1].transform.slice(7))-355)<6&&reverse.effect.getTiming().duration<=130;
                        m.center.motionScope='0123456789abcdef';m.center.nav.bearing=72;renderShowcase(f);
                        const newDepositSnap=!arrow().getAnimations().length&&arrow().style.transform==='rotate(72deg)';
                        delete m.center.motionScope;
                        const intent={body:m.body,signal:m.signal,commodity:m.deposit.commodity};
                        renderShowcase({schema:1,connected:true,miningNavigation:intent});renderShowcase(f);
                        const first=ring().getAnimations()[0],acquire=!!first;
                        renderShowcase(f);const repeat=ring().getAnimations()[0]===first;
                        m.deposit.nav.distance=240;renderShowcase(f);
                        const approach=range().dataset.near==='true'&&ring().getAnimations()[0]!==first&&range().textContent==='240 m';
                        const second=ring().getAnimations()[0];m.deposit.nav.distance=260;renderShowcase(f);
                        const hysteresis=range().dataset.near==='true'&&ring().getAnimations()[0]===second;
                        m.deposit.nav.distance=360;renderShowcase(f);const exit=range().dataset.near==='false';
                        m.center.nav.relative=-12;renderShowcase(f);const mode=arrow().style.transform==='rotate(-12deg)'&&getComputedStyle(arrow()).transitionProperty==='none'&&getComputedStyle(arrow()).transitionDuration==='0s';
                        root.dataset.motion='off';m.deposit.nav.distance=200;renderShowcase(f);const disabled=!ring().getAnimations().length;
                        root.dataset.motion='system';m.center.nav.relative=12;renderShowcase(f);const system=getComputedStyle(arrow()).transitionProperty==='none'&&getComputedStyle(arrow()).transitionDuration==='0s';
                        renderShowcase(off);const lost=range().dataset.near==='false'&&arrow().style.display==='none';
                        return JSON.stringify({wrap,bounded,unchangedAngle,duringTurn,newDepositSnap,acquire,repeat,approach,hysteresis,exit,mode,disabled,system,lost});
                    })()"""
                }
                if key in motion_scripts:
                    values.clear()
                    timer.start(5000)
                    studio.page.runJavaScript(motion_scripts[key],0,done)
                    if not values: loop.exec()
                    timer.stop()
                    assert values and values[0],key
                    motion_checks=json.loads(values[0])
                    assert motion_checks and all(motion_checks.values()),(key,motion_checks)
                    result[key+"Motion"]=motion_checks
                if key=="logistics":
                    # Qualify the actual fitting renderer too. Repeated fit
                    # passes must not consume or restart the progress cue.
                    from appearance import appearance_html
                    loaded.clear();studio.view.loadFinished.connect(finished)
                    timer.start(15000)
                    studio.view.setZoomFactor(.65)
                    studio.view.setHtml(appearance_html(logistics_html(root),"standard","on"))
                    if not loaded: loop.exec()
                    timer.stop();studio.view.loadFinished.disconnect(finished)
                    assert loaded and loaded[-1]
                    values.clear();timer.start(5000)
                    studio.page.runJavaScript("""(() => {
                        const f={schema:1,connected:true,logistics:{state:'CURRENT',projects:[{name:'Facility',completionPct:62}],
                          projectsOmitted:0,rowsOmitted:0,remaining:3680,capacity:1234,collectionTrips:3,deliveryTrips:3,showShip:false,showCarrier:false,construction:true,
                          rows:[{name:'Steel',need:3680}]}};
                        renderFittedLogistics(f);
                        f.logistics.projects[0].completionPct=65;f.logistics.rows[0].need=3480;f.logistics.remaining=3480;
                        const observed=JSON.parse(renderFittedLogistics(f)),fill=document.querySelector('.project-progress-track i');
                        const first=fill?.getAnimations()[0];f.logistics.updatedAt='2026-12-19T00:00:00Z';
                        renderFittedLogistics(f);
                        const repeat=!!first&&document.querySelector('.project-progress-track i')?.getAnimations()[0]===first;
                        const d=f.logistics;d.projects=[{name:"Eleven's Lighthouse",buildType:'aphrodite',system:'NGC 2546 Sector UZ-G d10-16',completionPct:79}];
                        d.remaining=45165;d.collectionTrips=37;d.deliveryTrips=37;d.rows=[{name:'Aluminium',need:20136},{name:'Steel',need:25029}];
                        d.updatedAt='2026-12-26T04:06:55Z';const example=JSON.parse(renderFittedLogistics(f));
                        const screenshot=example.fits&&example.rows===2&&example.remaining==='45,165 t'&&example.collectionTrips==='37'&&example.deliveryTrips==='37'&&
                          $('projects').querySelector('small').textContent==='Aphrodite · NGC 2546 Sector UZ-G d10-16'&&
                          $('projects').querySelector('strong').textContent==='79%'&&$('sourceTime').textContent==='Source: 2026-12-26 04:06:55 UTC';
                        delete d.capacity;const unavailable=JSON.parse(renderFittedLogistics(f)).tripBasis==='';
                        return JSON.stringify({fits:observed.fits,exact:observed.remaining==='3,480 t',basis:observed.tripBasis==='Ship capacity: 1,234 t per load',
                          progress:!!first,repeat,screenshot,unavailable});
                    })()""",0,done)
                    if not values: loop.exec()
                    timer.stop()
                    assert values and values[0]
                    live_checks=json.loads(values[0])
                    assert live_checks and all(live_checks.values()),live_checks
                    result["logisticsMotionLive"]=live_checks
                result["rendered"].append(key)
            # Exercise the live renderer, not just the already-visible Studio
            # preview. A compact, initially oversized window must fit before
            # a real alert is consumed, even with OS reduced motion enabled.
            from types import SimpleNamespace
            from qt_live_combat import TargetPanel
            from studio_layout import defaults,replace_panel,save as save_layout
            from studio_runtime import placements
            assert studio.selection()[1]=="target" and studio.motion.findData("on")>=0
            studio.motion.setCurrentIndex(studio.motion.findData("on"))
            assert studio.panel()["motion"]=="on"
            studio.revert();studio.preview_timer.stop()
            target_layout=Path(tmp)/"target-test.json"
            cfg=defaults();cfg["enabled"]=True
            cfg=replace_panel(cfg,"combat","target",{"visible":True,"width":.10,"height":.10,
                                                     "scale":1.5,"motion":"on"})
            save_layout(target_layout,cfg)
            area=app.primaryScreen().availableGeometry()
            screen_rect=(area.x(),area.y(),area.width(),area.height())
            placement=placements(target_layout,"combat",["target"],{"wide":screen_rect},"wide")["target"]
            assert placement["motion"]=="on"
            # Be deterministic even on runners with unusually large displays.
            placement["rect"]=(area.x(),area.y(),min(300,area.width()),min(240,area.height()))
            payload={"schema":1,"connected":True,"currentSystem":"Synthetic system","presentationPanels":["target"],
                     "target":{"verifiedTarget":True,"ship":"Chieftain","scanStage":2,
                               "legalStatus":"Warrant","bounty":1000}}
            box=SimpleNamespace(closed=False,current=lambda:payload)
            native_events=[];errors=[]
            panel=TargetPanel(root,studio.web_profile,area,box,lambda **row:native_events.append(row),
                              lambda *args:errors.append(args),placement=placement)
            def pump(predicate,tick=False):
                deadline=time.monotonic()+12
                while time.monotonic()<deadline and not errors:
                    app.processEvents()
                    if tick: panel.tick(payload)
                    if predicate(): return
                    time.sleep(.015)
                raise AssertionError({"nativeTargetErrors":errors,"events":native_events[-12:]})
            try:
                pump(lambda:panel.loaded)
                assert not panel.widget.isVisible()
                # Override the browser preference inside this isolated test page.
                replies=[]
                panel.page.runJavaScript("window.matchMedia=()=>({matches:true});document.documentElement.dataset.motion",
                                        0,replies.append)
                pump(lambda:bool(replies))
                assert replies==["on"],replies
                def alerts(): return [e for e in native_events if e.get("event")=="target_alert"]
                pump(lambda:len(alerts())==1,tick=True)
                assert alerts()[0]["status"]=="animated" and alerts()[0]["visible"] and not alerts()[0]["ghost"],native_events
                first_index=native_events.index(alerts()[0])
                assert any(e.get("event")=="studio_auto_fit" for e in native_events[:first_index]),native_events
                assert any(e.get("event")=="target_frame" and e.get("visible") and not e.get("ghost")
                           for e in native_events[:first_index]),native_events
                payload["target"]={**payload["target"],"bounty":1200,"scanStage":3,
                                   "pilotName":"Synthetic live contact","legalStatus":"Wanted"}
                pump(lambda:panel.last is not None and panel.last[0].get("target",{}).get("bounty")==1200
                     and not panel.pending,tick=True)
                assert len(alerts())==1
                payload["target"]={k:v for k,v in payload["target"].items() if k!="pilotName"}
                payload["target"]={**payload["target"],"scanStage":2,"legalStatus":"Warrant"}
                pump(lambda:len(alerts())==2,tick=True)
                assert all(e["status"]=="animated" and e["visible"] and not e["ghost"] for e in alerts()),alerts()
                result["targetAlertLive"]=True
            finally:
                panel.hide();panel.widget.deleteLater();app.processEvents()
            # Exercise the packaged on-desktop guide with actual QWidget
            # geometry and native mouse-event handlers, then revert the draft.
            studio.instrument.setCurrentIndex(studio.instrument.findData("navigation"))
            studio.preview_timer.stop()
            studio.arrange_button.click()
            app.processEvents()
            guide=studio.guide
            assert guide.isVisible()
            screens,primary=studio.screen_provider()
            initial=rectangle(studio.panel(),screens,primary)["rect"]
            assert guide.geometry().getRect()==initial
            def drag(local,delta):
                local=QPointF(*local)
                start=QPointF(guide.geometry().topLeft())+local
                finish=start+QPointF(*delta)
                left=Qt.MouseButton.LeftButton
                none=Qt.MouseButton.NoButton
                mods=Qt.KeyboardModifier.NoModifier
                QApplication.sendEvent(guide,QMouseEvent(QEvent.Type.MouseButtonPress,local,start,left,left,mods))
                QApplication.sendEvent(guide,QMouseEvent(QEvent.Type.MouseMove,local+QPointF(*delta),finish,none,left,mods))
                endlocal=finish-QPointF(guide.geometry().topLeft())
                QApplication.sendEvent(guide,QMouseEvent(QEvent.Type.MouseButtonRelease,endlocal,finish,left,none,mods))
                app.processEvents()
            drag((24,24),(40,20))
            moved=rectangle(studio.panel(),screens,primary)["rect"]
            assert moved[:2]==(initial[0]+40,initial[1]+20) and moved[2:]==initial[2:]
            assert guide.geometry().getRect()==moved and not layout.exists()
            drag((guide.width()-8,guide.height()-8),(48,20))
            resized=rectangle(studio.panel(),screens,primary)["rect"]
            assert resized[:2]==moved[:2] and resized[2]>moved[2]
            assert guide.geometry().getRect()==resized and not layout.exists()
            studio.arrange_button.click()
            assert not guide.isVisible() and studio.arrange_button.text()=="Arrange on desktop"
            studio.revert()
            studio.preview_timer.stop()
            assert studio.draft==studio.baseline and not layout.exists()
            result["desktopGuide"]=True
            # Actual browser resource request against an isolated loopback witness.
            # Never contact an external website or production service.
            hits=[]
            class Witness(BaseHTTPRequestHandler):
                def do_GET(self):
                    hits.append(self.path)
                    self.send_response(204)
                    self.end_headers()
                def log_message(self,*args): pass
            server=ThreadingHTTPServer(("127.0.0.1",0),Witness)
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                probe="http://127.0.0.1:"+str(server.server_port)+"/offline-probe"
                studio.page.runJavaScript("""window.offlineProbe='pending';
                    const probeImage=new Image();
                    probeImage.onload=()=>window.offlineProbe='loaded';
                    probeImage.onerror=()=>window.offlineProbe='blocked';
                    probeImage.src="""+json.dumps(probe)+""";
                    document.body.appendChild(probeImage);""")
                deadline=time.monotonic()+5
                status=None
                while time.monotonic()<deadline:
                    values=[]
                    loop=QEventLoop()
                    def observed(value):
                        values.append(value)
                        loop.quit()
                    studio.page.runJavaScript("window.offlineProbe",0,observed)
                    QTimer.singleShot(200,loop.quit)
                    if not values: loop.exec()
                    if values and values[-1] in ("blocked","loaded"):
                        status=values[-1]
                        break
                assert status=="blocked" and not hits
                result["loopbackResourceBlocked"]=True
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)
            studio.preview_timer.stop()
            assert not layout.exists()
            studio.visibility.setCurrentIndex(studio.visibility.findData("intelligent"))
            studio.numbers["width"].setValue(38)
            studio.opacity.setValue(63)
            profile,key=studio.selection()
            request=layout.parent/(".studio-close-"+"a"*32)
            request.write_bytes(b"save-close")
            # The real packaged Qt editor must save the unsaved draft and
            # transparency before closing for an update, without a prompt.
            assert handle_save_close(studio,request)
            app.processEvents()
            assert not request.exists() and not studio.isVisible()
            assert load(layout)==studio.draft==studio.baseline
            assert load_opacity(layout)[profile][key]==.63
            from studio_activity import load as load_activity
            assert load_activity(layout)[profile][key]=="intelligent"
        result["ok"]=True
    except Exception as exc:
        result["error"]=type(exc).__name__+": "+str(exc)
        result["traceback"]=traceback.format_exc(limit=4)
    report.write_text(json.dumps(result,indent=2),encoding="utf-8")
    return 0 if result["ok"] else 1
