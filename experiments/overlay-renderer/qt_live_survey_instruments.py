"""Independent, read-only Surveyor instruments in the existing unified renderer."""
import json
import math
import time
from decimal import Decimal, ROUND_HALF_UP
from qt_live_mining import MiningPanel
from layout_fit import exobiology_geometry_zoom,exobiology_overflow_zoom

LABELS={"explorationSummary":"Exploration summary preview","exobiology":"Exobiology preview","bodyIntelligence":"Body intelligence preview","discoveryAlerts":"Discovery alerts preview","discoveryLog":"Discovery log preview"}
FIELDS={
    "explorationSummary":("expState","expSystem","expKnown","expScanned","expMapped","expBioWorlds","expSystemValue","expSession","expTotal","expCounts"),
    "exobiology":("bioState","bioBody","bioFocus","bioSpecies","bioSamples","bioDistance","bioSpacing","bioBearing","bioValue","bioSession","bioDone","bioTotal","bioBonus","bioSold","bioUncertain","bioRoster"),
    "bodyIntelligence":("bodyState","bodyName","bodyFocus","bodyClass","bodyFlags","bodyGravity","bodyTemp","bodyDistance","bodyAtmosphere","bodySignals","bodyValue","bodyGain"),
    "discoveryAlerts":("discoveryState","discoveryRows","discoveryTarget","discoveryGain"),
    "discoveryLog":("logState","logSystem","logCount","logRows","logMore"),
}

def survey_instrument_html(root,kind):
    if kind not in LABELS: raise ValueError("invalid survey instrument")
    html=(root/"experiments/overlay-renderer/survey-instruments.html").read_text(encoding="utf-8")
    for key,label in LABELS.items():
        marker='<section class="panel" aria-label="'+label+'">'
        if html.count(marker)!=1: raise ValueError("missing survey section")
        if key!=kind: html=html.replace(marker,marker[:-1]+' hidden>')
    if kind=="exobiology":html=html.replace("</head>","<style>html,body{overflow:hidden}main{padding:3px}</style></head>",1)
    start=html.index("window.surveyInstrumentFixture=")
    end=html.index("</script>",start)
    return (html[:start]+"renderSurveyInstruments({schema:1,connected:false});\n"+html[end:]).replace(
        '<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>',"")

def projection(frame,kind):
    s=frame.get("survey")
    if frame.get("connected") is not True or not isinstance(s,dict):
        return {"schema":1,"connected":False}
    if kind=="explorationSummary":
        if not s.get("overview") and not s.get("expedition"):
            return {"schema":1,"connected":False}
        keys=("verifiedSystem","system","historicalOnly","overview","expedition")
    elif kind in ("bodyIntelligence","discoveryAlerts","discoveryLog"):
        field="bodyIntel" if kind=="bodyIntelligence" else "discoveries"
        if field not in s:return {"schema":1,"connected":False}
        if kind=="discoveryAlerts" and not s[field].get("banner"):return {"schema":1,"connected":False}
        keys=("verifiedSystem","system","historicalOnly",field)
    else:
        if not s.get("biology") and not (s.get("expedition") or {}).get("active"):
            return {"schema":1,"connected":False}
        keys=("verifiedSystem","system","historicalOnly","biology","expedition")
    return {"schema":1,"connected":True,"survey":{k:s[k] for k in keys if k in s}}

def qty(value):
    return f"{value:,}" if value is not None else "—"

def credits(value,estimate=True):
    return ("~" if estimate else "")+qty(value)+" Cr" if value is not None else "—"

def metric(value,places=1):
    if value is None:return "—"
    result=format(Decimal(str(value)).quantize(Decimal("1").scaleb(-places),rounding=ROUND_HALF_UP),f",.{places}f")
    return result.rstrip("0").rstrip(".") if "." in result else result

def gain(row,lo,hi):
    a,b=row.get(lo),row.get(hi)
    return credits(a) if a==b else qty(a)+" – "+qty(b)+" Cr (est.)" if a is not None and b is not None else "—"

def roster_text(bio):
    states={"completed":"COMPLETE","sampling":"SAMPLING","identified":"IDENTIFIED","genus_confirmed":"GENUS CONFIRMED","possible_genus":"POSSIBLE GENUS"}
    coverage={"identified_species":"","partial_habitat_catalog":"PARTIAL RANGE","unfiltered_published_genus":"GENUS RANGE","unmodeled_genus":"VALUE UNKNOWN"}
    rows=[]
    for r in bio.get("roster",[]):
        lo,hi=r.get("minBase"),r.get("maxBase")
        value=credits(lo) if lo==hi else qty(lo)+" – "+qty(hi)+" Cr" if lo is not None and hi is not None else "—"
        rows.append("\n".join((r.get("species",r["genus"]),states[r["status"]],value,coverage[r["coverage"]]))+"\n")
    if bio.get("rosterMore",0):rows.append("+"+qty(bio["rosterMore"])+" more genera")
    return "".join(rows)

def expected(frame,kind):
    s=frame.get("survey") or {}
    session=s.get("expedition") or {}
    active=session.get("active") is True
    state="HISTORICAL" if s.get("historicalOnly") else "LOCAL SCAN" if s else "OFFLINE"
    status="ACTIVE" if active else "NOT STARTED" if session.get("active") is False else "UNAVAILABLE"
    if kind=="explorationSummary":
        overview=s.get("overview") or {}
        return dict(zip(FIELDS[kind],(state,s.get("system","—"),
            qty(overview.get("known"))+" / "+qty(overview.get("reported")) if overview else "—",
            qty(overview.get("scanned")),qty(overview.get("mapped")),qty(overview.get("bioWorlds")),credits(overview.get("estimate")),
            status,credits(session.get("estimate")) if active else "—",
            qty(session.get("countedScans"))+" SCANS · "+qty(session.get("countedMaps"))+" MAPS" if active else "—")))
    if kind=="bodyIntelligence":
        r=s.get("bodyIntel") or {}
        focus={"surface":"SURFACE BODY","destination":"SELECTED DESTINATION","last_observed":"LAST AVAILABLE SCAN"}.get(r.get("focus"),"—")
        flags=[]
        if r.get("personallyScanned") is True:flags.append("SCANNED BY YOU")
        if r.get("personallyMapped") is True:flags.append("MAPPED BY YOU")
        if r.get("landable") is True:flags.append("LANDABLE")
        if r.get("terraformState")=="Terraformable":flags.append("TERRAFORMABLE")
        def unit(key,suffix,places=1):
            return metric(r[key],places)+suffix if key in r else "—"
        return dict(zip(FIELDS[kind],(state,r.get("name","—"),focus,r.get("planetClass",r.get("starType","Waiting for local scan" if r else "—")),
            " · ".join(flags) or "—",unit("gravityG"," g",2),unit("temperatureK"," K"),unit("distanceLs"," ls"),
            r.get("atmosphere","—"),qty(r.get("bioSignals")),credits(r.get("currentValue")),gain(r,"mappingGainMin","mappingGainMax"))))
    if kind in ("discoveryAlerts","discoveryLog"):
        r=s.get("discoveries") or {}
        names={"first_discovery_system":"POTENTIAL FIRST DISCOVERY · SYSTEM","first_discovery_body":"FIRST BODY CANDIDATE","hmc_bio":"HMC · BIO SIGNALS","bio_signals":"BIO SIGNALS DETECTED","high_value_body":"HIGH-VALUE BODY"}
        if kind=="discoveryAlerts":
            v=r.get("banner") or {}
            detail=(qty(v["signals"])+" BIO SIGNALS" if "signals" in v else
                    (gain(v,"dssGainMin","dssGainMax") if "dssGainMin" in v else v.get("planetClass","—")) if v.get("kind")=="high_value_body"
                    else "FIRST ARRIVAL CANDIDATE" if v else "—")
            return dict(zip(FIELDS[kind],(state,names.get(v.get("kind"),"—"),v.get("name","—"),detail)))
        events=r.get("log",r.get("events",[]))
        system=s.get("system","")
        def compact(name):
            return name[len(system)+1:] if system and name.casefold().startswith((system+" ").casefold()) else name
        rows=[names[v["kind"]]+" · "+compact(v["name"])+(" · "+qty(v["signals"])+" BIO" if "signals" in v else
            " · "+(gain(v,"dssGainMin","dssGainMax") if "dssGainMin" in v else v.get("planetClass","—")) if v["kind"]=="high_value_body" else "") for v in events]
        more=max(0,r.get("count",len(events))-len(events))
        return dict(zip(FIELDS[kind],(state,s.get("system","—"),qty(r.get("count",len(events)))+" EVENTS" if r else "—",
            "\n".join(rows) or ("No discoveries this visit" if s else "—"),"+"+qty(more)+" earlier events" if more else "")))
    bio=s.get("biology") or {}
    totals=(session.get("exobiology") or {}) if active else {}
    sample=bio.get("samples")
    req,near=bio.get("requiredMeters"),bio.get("nearestMeters")
    met=near is not None and req is not None and near>=req
    spacing="NEAREST SAMPLE "+metric(near)+" / "+metric(req)+" m" if near is not None else "—"
    distance=("SAMPLE COMPLETE" if sample==3 else
              ("DISTANCE MET · FIND NEXT SPECIMEN" if met else f"MOVE {math.ceil(req-near):,} m FARTHER") if near is not None else
              f"SPACING REQUIRED · {metric(req)} m · POSITION UNAVAILABLE" if req is not None else "—")
    bearing=bio.get("nearestBearing")
    direction=f"BEARING {math.floor(bearing+.5)%360:03d}° · NORTH REF" if near is not None and bearing is not None else "—"
    focus=(({"surface":"SURFACE BODY","destination":"SELECTED DESTINATION","last_observed":"LAST OBSERVED"}[bio["focus"]])+
           (" · "+qty(bio["signals"])+" SIGNALS" if "signals" in bio else "")) if bio else "—"
    return dict(zip(FIELDS[kind],(state,bio.get("body","—"),focus,
        bio.get("species","No active recorded specimen") if bio else "—",
        f"{sample} / 3" if sample is not None else "—",distance,spacing,direction,
        credits(bio.get("baseEstimate")),status,qty(totals.get("completedSpecies")),credits(totals.get("estimatedBase")),
        credits(totals.get("potentialFirstLoggedBonus")),credits(totals.get("confirmedVistaSales"),False),
        qty(totals["uncertainValues"])+" SPECIES WITH UNCERTAIN VALUE" if totals.get("uncertainValues",0)>0 else "",roster_text(bio))))

class SurveyInstrumentPanel(MiningPanel):
    def on_load(self,ok):
        if not ok:
            self.shutdown(self.kind+"_page_load_failed",True)
            return
        self.loaded=True
        self.preferred_zoom=self.view.zoomFactor()
        self.bio_fit_geometry=None
        if self.kind=="exobiology":self.configure_bio_scale()
        self.page.setVisible(True)
        self.report(event=self.kind+"_ready",visible=self.widget.isVisible())

    def configure_bio_scale(self):
        geometry=(self.view.width(),self.view.height())
        if min(geometry)<=0 or geometry==self.bio_fit_geometry:return
        self.bio_fit_geometry=geometry
        scale=exobiology_geometry_zoom(self.preferred_zoom,*geometry)
        if abs(scale-self.view.zoomFactor())>.001:
            self.view.setZoomFactor(scale)
            self.last=None
        self.report(event="studio_bio_stable_fit",title=self.title,rect=list(geometry),scale=self.view.zoomFactor())

    def fit_frame(self,observed):
        if self.kind!="exobiology":return super().fit_frame(observed)
        if observed.get("fits") is True and observed.get("bioScrollbars") is False:return True
        self.hide()
        zoom=self.view.zoomFactor()
        if zoom>.5:
            dims=[observed.get(k) for k in ("viewportWidth","viewportHeight","contentWidth","contentHeight")]
            if any(type(v) not in (int,float) or not math.isfinite(v) for v in dims):dims=[0]*4
            self.view.setZoomFactor(exobiology_overflow_zoom(zoom,*dims))
            self.report(event="studio_auto_fit",title=self.title,scale=self.view.zoomFactor(),reason="exceptional_bio_overflow")
        else:
            self.report(event="studio_panel_too_small",title=self.title,scale=zoom)
        return False

    def tick(self,frame):
        if not self.loaded:return
        projected=projection(frame,self.kind)
        if self.kind=="discoveryAlerts" and not self.allowed(frame,self.kind):
            projected={"schema":1,"connected":False}
        def scope_for(projected):
            s=projected.get("survey")
            if not s:return None
            if self.kind=="discoveryAlerts":
                major=s["discoveries"].get("banner")
                return (s["system"],"bio" if major["kind"] in ("hmc_bio","bio_signals") else major["kind"],major["name"],major["timestamp"]) if major else None
            e=s.get("expedition",{})
            b=s.get("biology",{})
            return (s["system"],s["historicalOnly"],e.get("startedAt"),b.get("body"),b.get("species"),(s.get("bodyIntel") or {}).get("name"))
        scope=scope_for(projected)
        if self.kind=="exobiology" and not self.pending:self.configure_bio_scale()
        self.begin_presentation(frame,self.kind,scope!=self.body,strict=self.kind=="discoveryAlerts")
        if self.kind=="discoveryAlerts" and scope is None:
            self.hide()
        if self.pending:
            if time.monotonic()-self.started>2:self.shutdown(self.kind+"_render_timeout",True)
            return
        if projected==self.last:return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="window.renderSurveyInstruments(JSON.parse("+json.dumps(raw)+"));"
        script+="JSON.stringify({...Object.fromEntries("+json.dumps(FIELDS[self.kind])+""".map(k=>[k,document.getElementById(k).textContent])),
          fits:document.documentElement.scrollWidth<=innerWidth+1 && document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1,
          viewportWidth:innerWidth,viewportHeight:innerHeight,contentWidth:document.documentElement.scrollWidth,contentHeight:Math.ceil(document.querySelector('main').getBoundingClientRect().bottom),
          bioRosterCount:document.querySelectorAll('#bioRoster .bio-roster-entry').length,
          bioScrollbars:innerWidth>document.documentElement.clientWidth||innerHeight>document.documentElement.clientHeight,
          discoveryPhase:document.getElementById("discoveryBanner").closest(".panel").dataset.alertPhase||""})"""
        def done(raw):
            self.pending=False
            if self.box.closed:
                self.hide()
                return
            try:
                result=json.loads(raw)
                if type(result.get("fits")) is not bool or any(result.get(k)!=v for k,v in expected(projected,self.kind).items()):
                    raise ValueError("survey_instrument_mismatch")
                if self.kind=="exobiology":
                    b=(projected.get("survey") or {}).get("biology") or {}
                    if result.get("bioRosterCount")!=len(b.get("roster",[])) or type(result.get("bioScrollbars")) is not bool:
                        raise ValueError("bio_layout_mismatch")
                if self.kind=="discoveryAlerts":
                    banner=(projected.get("survey") or {}).get("discoveries",{}).get("banner")
                    if result.get("discoveryPhase")!=(banner.get("phase","active") if banner else ""):
                        raise ValueError("discovery_phase_mismatch")
            except (ValueError,TypeError,AttributeError):
                self.shutdown(self.kind+"_invalid_render",True)
                return
            current=self.box.current()
            latest=projection(current,self.kind)
            if self.kind=="discoveryAlerts" and not self.allowed(current,self.kind):latest={"schema":1,"connected":False}
            same=latest==projected
            before=self.view.zoomFactor()
            if not self.fit_frame(result):
                self.last=projected if same and before<=.5 else None
                return
            self.last=projected if same else None
            if self.kind=="discoveryAlerts" and (scope is None or not same or not self.allowed(current,self.kind)):
                self.hide()
            else:
                self.finish_presentation(self.kind,same or scope is not None and scope_for(latest)==scope,scope)
            if self.kind=="exobiology":result["bioZoom"]=self.view.zoomFactor()
            self.report(event=self.kind+"_frame",visible=self.widget.isVisible(),**result)
        self.page.runJavaScript(script,0,done)

class ExplorationPanel(SurveyInstrumentPanel):
    kind="explorationSummary"
    title="Mongrel HUD | Exploration Summary"
    template=staticmethod(lambda root:survey_instrument_html(root,"explorationSummary"))

class ExobiologyPanel(SurveyInstrumentPanel):
    kind="exobiology"
    title="Mongrel HUD | Exobiology"
    template=staticmethod(lambda root:survey_instrument_html(root,"exobiology"))


class BodyIntelligencePanel(SurveyInstrumentPanel):
    kind="bodyIntelligence"
    title="Mongrel HUD | Body Intelligence"
    template=staticmethod(lambda root:survey_instrument_html(root,"bodyIntelligence"))

class DiscoveryAlertsPanel(SurveyInstrumentPanel):
    kind="discoveryAlerts"
    title="Mongrel HUD | Discovery Alerts"
    template=staticmethod(lambda root:survey_instrument_html(root,"discoveryAlerts"))


class DiscoveryLogPanel(SurveyInstrumentPanel):
    kind="discoveryLog"
    title="Mongrel HUD | Exploration Discovery Log"
    template=staticmethod(lambda root:survey_instrument_html(root,"discoveryLog"))
