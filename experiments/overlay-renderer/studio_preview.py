"""Offline Studio preview templates; never attach to a running Scout."""
import re
from appearance import appearance_html
from studio_layout import PANELS

TEMPLATES={
 "navigation":("navigation.html","Navigation overlay preview"),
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

def preview_html(root,key,panel):
    filename,section=TEMPLATES[key]
    html=(root/"experiments/overlay-renderer"/filename).read_text(encoding="utf-8")
    pattern=r'<section\b[^>]*\baria-label="([^"]+)"[^>]*>'
    labels=re.findall(pattern,html)
    if labels.count(section)!=1: raise ValueError("missing instrument section")
    # Keep sibling DOM for the shared fixture renderer but remove it from layout.
    html=re.sub(pattern,lambda m:m[0] if m[1]==section else m[0][:-1]+" hidden>",html)
    if filename=="navigation.html":
        sprite=(root/"shared/icons/mongrel.svg").read_text(encoding="utf-8")
        marker="<!-- MONGREL_SHARED_ICON_SPRITE -->"
        start='<svg xmlns="http://www.w3.org/2000/svg">'
        if html.count(marker)!=1 or not sprite.startswith(start): raise ValueError("missing icon sprite")
        html=html.replace(marker,sprite.replace(start,start[:-1]+' width="0" height="0" aria-hidden="true" style="position:absolute;overflow:hidden">',1))
    if html.count("</style>")!=1: raise ValueError("invalid preview template")
    html=html.replace("</style>","\n[hidden]{display:none!important}main{grid-template-columns:minmax(0,1fr)!important;max-width:100%!important}.shell{width:100%!important}\n</style>")
    return appearance_html(html,panel["appearance"],panel["motion"])
