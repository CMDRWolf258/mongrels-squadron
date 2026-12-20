"""Independent, read-only Surveyor instruments in the existing unified renderer."""
import json
import math
import time
from decimal import Decimal, ROUND_HALF_UP
from qt_live_mining import MiningPanel

LABELS={"explorationSummary":"Exploration summary preview","exobiology":"Exobiology preview"}
FIELDS={
    "explorationSummary":("expState","expSystem","expKnown","expScanned","expMapped","expSystemValue","expSession","expTotal","expCounts"),
    "exobiology":("bioState","bioBody","bioFocus","bioSpecies","bioSamples","bioDistance","bioSpacing","bioBearing","bioValue","bioSession","bioDone","bioTotal","bioBonus","bioSold","bioUncertain"),
}

def survey_instrument_html(root,kind):
    if kind not in LABELS: raise ValueError("invalid survey instrument")
    html=(root/"experiments/overlay-renderer/survey-instruments.html").read_text(encoding="utf-8")
    for key,label in LABELS.items():
        marker='<section class="panel" aria-label="'+label+'">'
        if html.count(marker)!=1: raise ValueError("missing survey section")
        if key!=kind: html=html.replace(marker,marker[:-1]+' hidden>')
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
    else:
        if not s.get("biology") and not (s.get("expedition") or {}).get("active"):
            return {"schema":1,"connected":False}
        keys=("verifiedSystem","system","historicalOnly","biology","expedition")
    return {"schema":1,"connected":True,"survey":{k:s[k] for k in keys if k in s}}

def qty(value):
    return f"{value:,}" if value is not None else "—"

def credits(value,estimate=True):
    return ("~" if estimate else "")+qty(value)+" Cr" if value is not None else "—"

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
            qty(overview.get("scanned")),qty(overview.get("mapped")),credits(overview.get("estimate")),
            status,credits(session.get("estimate")) if active else "—",
            qty(session.get("countedScans"))+" SCANS · "+qty(session.get("countedMaps"))+" MAPS" if active else "—")))
    bio=s.get("biology") or {}
    totals=(session.get("exobiology") or {}) if active else {}
    sample=bio.get("samples")
    req,near=bio.get("requiredMeters"),bio.get("nearestMeters")
    met=near is not None and req is not None and near>=req
    def metric(v):
        # Source distance is floored to one decimal place. JS locale
        # formatting is equivalent for the bounded values in this field.
        return format(Decimal(str(v)).quantize(Decimal("0.1"),rounding=ROUND_HALF_UP),",.1f").removesuffix(".0")
    spacing=metric(near)+" / "+metric(req)+" m FROM NEAREST RECORDED SAMPLE" if near is not None else "—"
    distance=("SAMPLE COMPLETE" if sample==3 else
              ("DISTANCE MET · FIND NEXT SPECIMEN" if met else f"MOVE {math.ceil(req-near):,} m FARTHER") if near is not None else
              f"SPACING REQUIRED · {metric(req)} m · POSITION UNAVAILABLE" if req is not None else "—")
    bearing=bio.get("nearestBearing")
    direction=f"NEAREST SAMPLE BEARING {math.floor(bearing+.5)%360:03d}° · NORTH REFERENCE" if near is not None and bearing is not None else "—"
    focus=(("SURFACE BODY" if bio["focus"]=="surface" else "LAST OBSERVED")+
           (" · "+qty(bio["signals"])+" SIGNALS" if "signals" in bio else "")) if bio else "—"
    return dict(zip(FIELDS[kind],(state,bio.get("body","—"),focus,
        bio.get("species","No active recorded specimen") if bio else "—",
        f"{sample} / 3" if sample is not None else "—",distance,spacing,direction,
        credits(bio.get("baseEstimate")),status,qty(totals.get("completedSpecies")),credits(totals.get("estimatedBase")),
        credits(totals.get("potentialFirstLoggedBonus")),credits(totals.get("confirmedVistaSales"),False),
        qty(totals["uncertainValues"])+" SPECIES WITH UNCERTAIN VALUE" if totals.get("uncertainValues",0)>0 else "")))

class SurveyInstrumentPanel(MiningPanel):
    def on_load(self,ok):
        if not ok:
            self.shutdown(self.kind+"_page_load_failed",True)
            return
        self.loaded=True
        self.page.setVisible(True)
        self.report(event=self.kind+"_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded:return
        projected=projection(frame,self.kind)
        def scope_for(projected):
            s=projected.get("survey")
            if not s:return None
            e=s.get("expedition",{})
            b=s.get("biology",{})
            return (s["system"],s["historicalOnly"],e.get("startedAt"),b.get("body"),b.get("species"))
        scope=scope_for(projected)
        self.begin_presentation(frame,self.kind,scope!=self.body)
        if self.pending:
            if time.monotonic()-self.started>2:self.shutdown(self.kind+"_render_timeout",True)
            return
        if projected==self.last:return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="window.renderSurveyInstruments(JSON.parse("+json.dumps(raw)+"));"
        script+="JSON.stringify({...Object.fromEntries("+json.dumps(FIELDS[self.kind])+""".map(k=>[k,document.getElementById(k).textContent])),
          fits:document.documentElement.scrollWidth<=innerWidth+1 && document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1})"""
        def done(raw):
            self.pending=False
            if self.box.closed:
                self.hide()
                return
            try:
                result=json.loads(raw)
                if type(result.get("fits")) is not bool or any(result.get(k)!=v for k,v in expected(projected,self.kind).items()):
                    raise ValueError("survey_instrument_mismatch")
            except (ValueError,TypeError,AttributeError):
                self.shutdown(self.kind+"_invalid_render",True)
                return
            latest=projection(self.box.current(),self.kind)
            same=latest==projected
            before=self.view.zoomFactor()
            if not self.fit_frame(result):
                self.last=projected if same and before<=.5 else None
                return
            self.last=projected if same else None
            self.finish_presentation(self.kind,same or scope is not None and scope_for(latest)==scope,scope)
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
