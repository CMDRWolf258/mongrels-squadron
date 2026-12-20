"""Independent DSS target director, no ranking or game actions."""
import json
import time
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
        "</style>", ".world,.meta{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}\n</style>")

def projection(frame):
    survey = frame.get("survey")
    if frame.get("connected") is True and isinstance(survey,dict):
        if "survey" in frame.get("presentationPanels",()):
            survey={k:v for k,v in survey.items() if k not in ("expedition","bodyIntel","discoveries")
                    and not (k=="overview" and "explorationSummary" in frame["presentationPanels"])
                    and not (k=="biology" and "exobiology" in frame["presentationPanels"])}
        return {"schema":1,"connected":True,"survey":survey}
    return {"schema":1,"connected":False}

class SurveyPanel(MiningPanel):
    title = "Mongrel HUD | Advanced DSS Preview"
    template = staticmethod(survey_html)

    def on_load(self,ok):
        if not ok:
            self.shutdown("survey_page_load_failed",True)
            return
        self.loaded = True
        self.page.setVisible(True)
        self.report(event="survey_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded:
            return
        projected = projection(frame)
        survey = projected.get("survey")
        scope = (survey["system"],survey["historicalOnly"]) if survey else None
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
            fits:document.documentElement.scrollWidth<=innerWidth+1 &&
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
                rows=survey["targets"] if survey else []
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
                if (observed.get("overview")!=summary or observed.get("biology")!=bio_expected
                        or observed.get("state")!=expected or observed.get("system")!=(survey["system"] if survey else "—")
                        or observed.get("ranks")!=[row["rank"] for row in rows]
                        or observed.get("names")!=[row["name"] for row in rows]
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
                        visible=self.widget.isVisible(),count=len(rows),overview=observed["overview"],biology=observed["biology"])
        self.page.runJavaScript(script,0,done)
