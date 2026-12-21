"""Independent Exploration Target Director, no valuation or game actions."""
import json
import time
import math
from qt_live_mining import MiningPanel

def survey_html(root):
    html = (root/"experiments/overlay-renderer/flagship-showcase.html").read_text(encoding="utf-8")
    start = html.index('<section class="panel" aria-label="Surface navigation preview">')
    end = html.index("</section>",start)+len("</section>")
    html = html[:start]+html[end:]
    start = html.index("const compass=")
    end = html.index("function renderShowcase",start)
    html = html[:start]+html[end:]
    start = html.index("  const m=live&&f.mining")
    end = html.index("  const s=live&&f.survey",start)
    html = html[:start]+html[end:]
    start = html.index("window.showcaseFixture=")
    end = html.index("</script>",start)
    html = html[:start]+"renderShowcase({schema:1,connected:false});\n"+html[end:]
    return html.replace('<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>', "").replace(
        "</style>", "html,body{overflow:hidden} .panel:not([data-director=true]) .world,.panel:not([data-director=true]) .meta{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}\n</style>")

def projection(frame):
    survey = frame.get("survey")
    if frame.get("connected") is True and isinstance(survey,dict):
        if "survey" in frame.get("presentationPanels",()):
            survey={k:v for k,v in survey.items() if k not in ("expedition","bodyIntel","discoveries")
                    and not (k=="overview" and "explorationSummary" in frame["presentationPanels"])
                    and not (k=="biology" and "exobiology" in frame["presentationPanels"])}
        if survey.get("director") is not None:
            survey={k:v for k,v in survey.items() if k not in ("overview","biology")}
        return {"schema":1,"connected":True,"survey":survey}
    return {"schema":1,"connected":False}


def compact_name(name,system):
    return name[len(system)+1:] if system and name.casefold().startswith((system+" ").casefold()) else name


def target_gain(r):
    a,b=r.get("dssGainMin"),r.get("dssGainMax")
    return f"+{a:,}–{b:,} Cr" if a is not None and b is not None else "GAIN UNKNOWN"


def target_distance(r):
    return f'{math.floor(r["distanceLs"]+.5):,} ls' if r.get("distanceLs") is not None else "DISTANCE UNKNOWN"


def expected_director(d,system):
    if d is None:return None
    def bio_value(r):
        a,b=r.get("bioBaseMin"),r.get("bioBaseMax")
        if r["collectionComplete"]:return "COLLECTED"
        if a is None:return "VALUE UNKNOWN"
        return f"~{a:,}"+(f"–{b:,}" if a!=b else "")+" Cr"
    def bio_progress(r):
        return f'{r["completed"]:,}/{r["signals"]:,} COMPLETE' if r["signals"] else f'{r["completed"]:,} COLLECTED'
    def bio_indicator(r):
        return f'{r["signals"]:,} BIO' if r["signals"] else "BIO OBSERVED"
    def map_tag(r):
        n=r["bioSignals"]
        return "" if n is None else "BIO OBSERVED" if n==0 else f"{n:,} BIO"+(" · COLLECTED" if r["bioComplete"] else "")
    coverage={"complete":"COMPLETE","unknown":"UNVALUED","partial":"PARTIAL BASE","modeled":"MODELED BASE","identified":"IDENTIFIED BASE"}
    maps=[[r["name"],compact_name(r["name"],system),target_gain(r),r["planetClass"]+" · "+target_distance(r)+
           (" · FIRST MAP CANDIDATE" if r["firstMappingCandidate"] else ""),map_tag(r)] for r in d["mappingTargets"]]
    bios=[[r["name"],compact_name(r["name"],system),bio_value(r),bio_indicator(r)+" · "+bio_progress(r)+" · "+target_distance(r)+" · "+coverage[r["coverage"]],
           "DSS "+target_gain(r) if r["dssGainMin"] is not None else ""] for r in d["bioTargets"]]
    def more(n,rows):
        return f"+ {n-len(rows):,} MORE" if n>len(rows) else ""
    return {"mappingHidden":d["mode"]=="biology","bioHidden":d["mode"]=="cartography",
            "mapCount":f'{d["mappingTotal"]:,} CANDIDATES',"bioCount":f'{d["bioTotal"]:,} WORLDS',
            "mapMore":more(d["mappingTotal"],maps),"bioMore":more(d["bioTotal"],bios),"mapping":maps,"biology":bios}

class SurveyPanel(MiningPanel):
    title = "Mongrel HUD | Advanced DSS Preview"
    template = staticmethod(survey_html)

    def on_load(self,ok):
        if not ok:
            self.shutdown("survey_page_load_failed",True)
            return
        self.loaded = True
        self.preferred_zoom=self.view.zoomFactor()
        self.director_fit=None
        self.page.setVisible(True)
        self.report(event="survey_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded:
            return
        projected = projection(frame)
        survey = projected.get("survey")
        scope = (survey["system"],survey["historicalOnly"]) if survey else None
        director=survey.get("director") if survey else None
        if director is not None and not self.pending:
            geometry=(self.view.width(),self.view.height())
            fit=(geometry,director["mode"],director["mappingCount"],director["bioCount"])
            if min(geometry)>0 and fit!=self.director_fit:
                self.director_fit=fit
                count=(director["mappingCount"] if director["mode"]!="biology" else 0)+(director["bioCount"] if director["mode"]!="cartography" else 0)
                zoom=max(.5,min(self.preferred_zoom,geometry[0]/340,geometry[1]/(108+49*count)))
                if abs(self.view.zoomFactor()-zoom)>.001:self.view.setZoomFactor(zoom);self.last=None
        self.begin_presentation(frame,"survey",scope!=self.body)
        if self.pending:
            if time.monotonic()-self.started>2:
                self.shutdown("survey_render_timeout",True)
            return
        if projected==self.last:
            return
        self.page.setVisible(True)
        self.pending,self.started=True,time.monotonic()
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="window.renderShowcase(JSON.parse("+json.dumps(raw)+"))"
        script += """; JSON.stringify({
            state:document.getElementById('surveyStatus').textContent,
            system:document.getElementById('surveySystem').textContent,
            ranks:Array.from(document.querySelectorAll('#targets .rank'),e=>Number(e.textContent)),
            names:Array.from(document.querySelectorAll('#targets .world'),e=>e.textContent),
            gains:Array.from(document.querySelectorAll('#targets .gain'),e=>e.textContent),
            overview:document.getElementById('surveyOverview').hidden?null:{
                known:document.getElementById('surveyKnown').textContent,
                scanned:document.getElementById('surveyScanned').textContent,
                mapped:document.getElementById('surveyMapped').textContent,
                estimate:document.getElementById('surveyEstimate').textContent
            },
            biology:document.getElementById('bioCard').hidden?null:{
                body:document.getElementById('bioBody').textContent,
                species:document.getElementById('bioSpecies').textContent,
                samples:document.getElementById('bioSamples').textContent,
                met:document.getElementById('bioDistance').dataset.met
            },
            director:document.querySelector('[aria-label="Exploration target director preview"]').dataset.director==="true"?{
                mappingHidden:document.getElementById('directorMapping').hidden,
                bioHidden:document.getElementById('directorBio').hidden,
                mapCount:document.getElementById('directorMappingCount').textContent,
                bioCount:document.getElementById('directorBioCount').textContent,
                mapMore:document.getElementById('more').textContent,
                bioMore:document.getElementById('directorBioMore').textContent,
                mapping:Array.from(document.querySelectorAll('#targets .priority'),e=>[e.dataset.name,e.querySelector('.world').textContent,e.querySelector('.gain').textContent,e.querySelector('.meta').textContent,e.querySelector('.director-tag')?.textContent||""]),
                biology:Array.from(document.querySelectorAll('#bioTargets .bio-target'),e=>[e.dataset.name,e.querySelector('.bio-world').textContent,e.querySelector('.bio-gain').textContent,e.querySelector('.bio-meta').textContent,e.querySelector('.bio-tag')?.textContent||""])
            }:null,
            fits:document.documentElement.scrollWidth<=innerWidth+1 &&
                innerWidth<=document.documentElement.clientWidth+1 && innerHeight<=document.documentElement.clientHeight+1 &&
                document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1
        })"""
        def done(raw):
            self.pending=False
            if self.box.closed:
                self.hide()
                return
            try:
                observed=json.loads(raw)
                expected="HISTORICAL" if survey and survey["historicalOnly"] else "LOCAL SCAN" if survey else "OFFLINE"
                rows=director["mappingTargets"] if director else survey["targets"] if survey else []
                gains=["GAIN UNKNOWN" if row["dssGainMin"] is None else
                       f'+{row["dssGainMin"]:,}–{row["dssGainMax"]:,} Cr' for row in rows]
                overview=survey.get("overview") if survey else None
                biology=survey.get("biology") if survey else None
                def count(k):
                    return f'{overview[k]:,}' if k in overview else "—"
                summary=({"known":count("known")+" / "+count("reported"),"scanned":count("scanned"),
                          "mapped":count("mapped"),"estimate":f'~{overview["estimate"]:,} Cr' if "estimate" in overview else "—"}
                         if overview else None)
                bio_expected=({"body":biology["body"],"species":biology.get("species","No active recorded specimen"),
                               "samples":f'{biology["samples"]} / 3' if "samples" in biology else "—",
                               "met":str("nearestMeters" in biology and biology["nearestMeters"]>=biology["requiredMeters"]).lower()}
                              if biology else None)
                names=[compact_name(row["name"],survey["system"]) if director else row["name"] for row in rows]
                if (observed.get("director")!=expected_director(director,survey["system"] if survey else None)
                        or observed.get("overview")!=summary or observed.get("biology")!=bio_expected
                        or observed.get("state")!=expected or observed.get("system")!=(survey["system"] if survey else "—")
                        or observed.get("ranks")!=[row["rank"] for row in rows]
                        or observed.get("names")!=names
                        or observed.get("gains")!=gains or type(observed.get("fits")) is not bool):
                    raise ValueError("survey_render_mismatch")
            except (ValueError,TypeError,AttributeError):
                self.shutdown("survey_invalid_render",True)
                return
            same=projection(self.box.current())==projected
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=projected if same and before<=.5 else None
                return
            self.last=projected if same else None
            latest=projection(self.box.current()).get("survey")
            same_scope=scope is not None and latest is not None and (latest["system"],latest["historicalOnly"])==scope
            self.finish_presentation("survey",same or same_scope,scope)
            self.report(event="survey_frame",state=observed["state"],
                        visible=self.widget.isVisible(),count=len(rows),overview=observed["overview"],biology=observed["biology"],
                        director=observed["director"],fits=observed["fits"],zoom=self.view.zoomFactor())
        self.page.runJavaScript(script,0,done)
