"""Offline Studio preview templates; never attach to a running Scout."""
import re
from appearance import appearance_html
from studio_layout import PANELS

TEMPLATES={
 "navigation":("navigation.html","Navigation overlay preview"),
 "surfaceNavigation":("navigation.html","Surface coordinate navigation preview"),
 "miningCompass":("flagship-showcase.html","Surface navigation preview"),
 "dss":("flagship-showcase.html","Exploration target director preview"),
 "bodyIntelligence":("survey-instruments.html","Body intelligence preview"),
 "discoveryAlerts":("survey-instruments.html","Discovery alerts preview"),
 "discoveryLog":("survey-instruments.html","Discovery log preview"),
 "explorationSummary":("survey-instruments.html","Exploration summary preview"),
 "exobiology":("survey-instruments.html","Exobiology preview"),
 "own":("ship-combat-showcase.html","Own ship preview"),
 "target":("ship-combat-showcase.html","Target preview"),
 "targetLoadout":("target-loadout.html","Target loadout preview"),
 "miningIntel":("utility-instruments.html","Mining intel preview"),
 "notes":("utility-instruments.html","Notes preview"),
 "routeItinerary":("utility-instruments.html","Route itinerary preview"),
 "bounties":("ship-combat-showcase.html","Bounties preview"),
 "carrier":("carrier-showcase.html","Fleet carrier director"),
 "logistics":("logistics-showcase.html","Colonization logistics"),
 "cargo":("cargo-mining-showcase.html","Cargo hold preview"),
 "miningSession":("cargo-mining-showcase.html","Mining session preview"),
 "mission":("operations-showcase.html","Mission control preview"),
 "trade":("operations-showcase.html","Trade route preview"),
 "scoutBoard":("scout-intel-showcase.html","Scout board preview"),
 "scoutNearby":("scout-intel-showcase.html","Nearby jobs preview"),
 "localIntel":("scout-intel-showcase.html","Local intelligence preview"),
 "factionAlerts":("alerts-showcase.html","Faction alerts preview"),
 "orderAlerts":("alerts-showcase.html","Order alerts preview"),
}
assert set(TEMPLATES)==set(PANELS)

def preview_html(root,key,panel,*,profile=None):
    filename,section=({"cargo":("onfoot-backpack.html","Backpack preview"),
                       "mission":("onfoot-missions.html","On-foot missions preview")}.get(key,TEMPLATES[key])
                      if profile=="onfoot" else TEMPLATES[key])
    if key=="surfaceNavigation":
        from surface_navigation_template import surface_html
        html=surface_html(root,preview=True)
    else:
        html=(root/"experiments/overlay-renderer"/filename).read_text(encoding="utf-8")
    pattern=r'<section\b[^>]*\baria-label="([^"]+)"[^>]*>'
    labels=re.findall(pattern,html)
    if labels.count(section)!=1: raise ValueError("missing instrument section")
    # Keep sibling DOM for the shared fixture renderer but remove it from layout.
    html=re.sub(pattern,lambda m:m[0] if m[1]==section else m[0][:-1]+" hidden>",html)
    if key=="own" and profile=="onfoot":
        marker="renderShipCombat(window.shipCombatFixture);"
        if html.count(marker)!=1:raise ValueError("missing own-status fixture")
        html=html.replace(marker,"renderShipCombat(window.onFootFixture);")
    if key=="cargo" and profile!="onfoot":
        # Show an explicitly synthetic active brief for positioning; the
        # actual live instrument remains hidden until Scout accepts a brief.
        marker="renderCargoMining(window.cargoMiningFixture);"
        if html.count(marker)!=1:raise ValueError("missing cargo preview fixture")
        html=html.replace(marker, """window.cargoMiningFixture.logisticsFlight={version:1,stage:"acquisition",
          title:"Example supply run",origin:"Diaba / market",destination:"Example depot",carrier:"",
          firstLoadTotal:150,stageTotal:350,rows:[{commodity:"Platinum",tons:150,aboard:220}],
          observation:{used:284,capacity:395,free:111}};
        renderCargoMining(window.cargoMiningFixture);""")
    if key=="target" and profile=="ax":
        marker="renderShipCombat(window.shipCombatFixture);"
        if html.count(marker)!=1:raise ValueError("missing target fixture")
        html=html.replace(marker,"renderShipCombat(window.axTargetFixture);")
    if key=="targetLoadout" and profile in ("ax","onfoot"):
        marker="renderLoadout({connected:true"
        start=html.index(marker)
        end=html.index("</script>",start)
        html=html[:start]+("renderLoadout(window.axEquipmentFixture);\n" if profile=="ax" else "renderLoadout(window.footEquipmentFixture);\n")+html[end:]
    if key=="dss":
        # Match the modern combined director projection: overview and active
        # sample progress have their own independent instruments. Retain the
        # original showcaseFixture for legacy renderer regression tests.
        marker="renderShowcase(window.showcaseFixture);"
        if html.count(marker)!=1: raise ValueError("missing director fixture")
        html=html.replace(marker, """const studioDirectorFrame=JSON.parse(JSON.stringify(window.showcaseFixture));
const studioSurvey=studioDirectorFrame.survey,studioSystem=studioSurvey.system;
delete studioSurvey.overview;delete studioSurvey.biology;
studioSurvey.director={schema:1,mode:"combined",mappingCount:3,bioCount:3,mappingTotal:4,bioTotal:4,
 mappingTargets:studioSurvey.targets.map((r,i)=>({...r,firstMappingCandidate:i===0,bioSignals:i===0?3:null,bioComplete:false})),
 bioTargets:[
  {name:studioSystem+" 4",signals:3,completed:1,collectionComplete:false,coverage:"identified",distanceLs:420,bioBaseMin:19010800,bioBaseMax:21010800,dssGainMin:610000,dssGainMax:920000},
  {name:studioSystem+" 7",signals:2,completed:0,collectionComplete:false,coverage:"partial",distanceLs:860,bioBaseMin:1000000,bioBaseMax:4000000,dssGainMin:180000,dssGainMax:260000},
  {name:studioSystem+" 8",signals:1,completed:0,collectionComplete:false,coverage:"unknown",distanceLs:null,bioBaseMin:null,bioBaseMax:null,dssGainMin:null,dssGainMax:null}
 ]};
renderShowcase(studioDirectorFrame);""")
    if filename=="navigation.html":
        sprite=(root/"shared/icons/mongrel.svg").read_text(encoding="utf-8")
        marker="<!-- MONGREL_SHARED_ICON_SPRITE -->"
        start='<svg xmlns="http://www.w3.org/2000/svg">'
        if html.count(marker)!=1 or not sprite.startswith(start): raise ValueError("missing icon sprite")
        html=html.replace(marker,sprite.replace(start,start[:-1]+' width="0" height="0" aria-hidden="true" style="position:absolute;overflow:hidden">',1))
    if html.count("</style>")!=1: raise ValueError("invalid preview template")
    html=html.replace("</style>","\n[hidden]{display:none!important}main{grid-template-columns:minmax(0,1fr)!important;max-width:100%!important}.shell{width:100%!important}\n</style>")
    # Explicitly user-triggered, synthetic-only diagnostic. The same live
    # render functions and motion gates are exercised, with no Scout access.
    if key=="own" and profile!="onfoot":
        preview_script="""window.previewMilestone=function(){
          const f=JSON.parse(JSON.stringify(window.shipCombatFixture));
          f.own.status.fuelMain=f.own.ship.fuelCapacity-.5;f.own.status.lowFuel=false;
          renderShipCombat({schema:1,connected:false});renderShipCombat(f);
          f.own.status.fuelMain=f.own.ship.fuelCapacity;renderShipCombat(f);
          return !alertMotionAllowed()?"reduced-motion":document.getElementById("fuelFullSweep").getAnimations().length?"animated":"not-presented";
        };"""
        html=html.replace("</script>",preview_script+"\n</script>",1)
    elif key=="explorationSummary":
        preview_script="""window.previewMilestone=function(){
          const f=JSON.parse(JSON.stringify(window.surveyInstrumentFixture));
          completedScanScopes.delete(f.survey.system);
          f.survey.overview.fssComplete=false;
          renderSurveyInstruments({schema:1,connected:false});renderSurveyInstruments(f,true);
          f.survey.overview.known=f.survey.overview.reported;
          f.survey.overview.fssComplete=true;renderSurveyInstruments(f,true);
          return presentScanCompletion();
        };"""
        html=html.replace("</script>",preview_script+"\n</script>",1)
    return appearance_html(html,panel["appearance"],panel["motion"])
