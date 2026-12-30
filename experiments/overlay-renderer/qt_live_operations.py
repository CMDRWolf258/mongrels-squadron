"""Output-only squadron operations preview; no site writes or route activation."""
import json
import time
from qt_live_mining import MiningPanel

def operations_html(root,kind):
    if kind not in ("mission","trade"): raise ValueError("invalid_operations_panel")
    html=(root/"experiments/overlay-renderer/operations-showcase.html").read_text(encoding="utf-8")
    other="Trade route preview" if kind=="mission" else "Mission control preview"
    marker='<section class="panel" aria-label="'+other+'">'
    if html.count(marker)!=1: raise ValueError("missing_section")
    html=html.replace(marker,marker[:-1]+" hidden>")
    start=html.index("window.operationsFixture=")
    end=html.index("</script>",start)
    replacement="""window.renderFittedOperations=function(frame){
      const kind=KIND,key=kind==="mission"?"orders":"routes",d=frame[kind];
      let n=d?.[key]?.length||0;
      const fits=()=>document.documentElement.scrollWidth<=innerWidth+1 &&
          document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1;
      while(true){
        const view=d?{...frame,[kind]:{...d,[key]:d[key].slice(0,n),
          omitted:d.omitted+d[key].length-n}}:frame;
        window.renderOperations(view);
        if(fits()||!n)break;
        n--;
      }
      return JSON.stringify({state:document.getElementById(kind+"State").textContent,
        total:document.getElementById(kind==="mission"?"orderCount":"routeCount").textContent,
        count:document.querySelectorAll("#"+key+" > .entry").length,
        note:document.getElementById(kind+"Note").textContent,
        progress:document.querySelectorAll("#"+key+" .track").length,
        profits:document.querySelectorAll("#"+key+" .profit").length,fits:fits()});
    };
    window.renderFittedOperations({schema:1,connected:false});
"""
    return (html[:start]+replacement.replace("KIND",json.dumps(kind))+html[end:]).replace(
        '<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>', "").replace(
        "</style>","[hidden]{display:none!important}\n</style>")

def projection(frame,kind):
    d=frame.get(kind)
    if isinstance(d,dict) and (frame.get("connected") is True or d.get("state") in ("STALE / UNVERIFIED","SAVED / UNVERIFIED")):
        return {"schema":1,"connected":frame["connected"],kind:d}
    return {"schema":1,"connected":False}

def expected(frame,kind):
    d=frame.get(kind)
    if not d: return {"state":"OFFLINE","total":"—"}
    total=d.get("total")
    noun="ORDER" if kind=="mission" else "ROUTE"
    # Independently check the exact visible count label, including unknown
    # historical totals. Do not relax state, count or metric qualification.
    return {"state":d["state"],"total":(f"{total:,}" if total is not None else "—")+" "+noun+("" if total==1 else "S")}

def operation_scope(frame,kind):
    d=projection(frame,kind).get(kind)
    if not d:return None
    if kind=="mission":
        identities=tuple((r.get("system"),r.get("task"),r.get("faction"),r.get("workCycleEndsAt")) for r in d.get("orders",()))
    else:
        identities=tuple((r.get("title"),tuple((leg.get("commodity"),leg.get("sourceSystem"),leg.get("sourceStation"),
            leg.get("destinationSystem"),leg.get("destinationStation")) for leg in r.get("legs",()))) for r in d.get("routes",()))
    return (frame.get("currentSystem"),d["state"],d.get("filter"),identities)

class OperationsPanel(MiningPanel):
    def on_load(self,ok):
        if not ok:
            self.shutdown(self.kind+"_page_load_failed",True)
            return
        self.loaded=True
        self.page.setVisible(True)
        self.report(event=self.kind+"_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded: return
        projected=projection(frame,self.kind)
        d=projected.get(self.kind)
        scope=operation_scope(frame,self.kind)
        self.begin_presentation(frame,self.kind,scope!=self.body)
        if self.pending:
            if time.monotonic()-self.started>2: self.shutdown(self.kind+"_render_timeout",True)
            return
        if projected==self.last: return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="window.renderFittedOperations(JSON.parse("+json.dumps(raw)+"))"
        def done(raw):
            self.pending=False
            if self.box.closed:
                self.hide()
                return
            try:
                observed=json.loads(raw)
                if type(observed.get("fits")) is not bool or any(observed.get(k)!=v for k,v in expected(projected,self.kind).items()):
                    raise ValueError("operations_render_mismatch")
                n=observed["count"]
                key="orders" if self.kind=="mission" else "routes"
                if type(n) is not int or not 0<=n<=len((d or {}).get(key,[])): raise ValueError("invalid_count")
                omitted=(d or {}).get("omitted",0)+len((d or {}).get(key,[]))-n
                if omitted and f"{omitted} additional entries not shown." not in observed["note"]:
                    raise ValueError("unreported_omission")
                if (not d or d["state"]!="CURRENT") and (observed["progress"] or observed["profits"]):
                    raise ValueError("unverified_current_metrics")
            except (ValueError,TypeError,AttributeError,KeyError):
                self.shutdown(self.kind+"_invalid_render",True)
                return
            latest=self.box.current()
            same=projection(latest,self.kind)==projected
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=projected if same and before<=.5 else None
                return
            self.last=projected if same else None
            self.finish_presentation(self.kind,same,scope,same_scope=scope is not None and operation_scope(latest,self.kind)==scope)
            self.report(event=self.kind+"_frame",visible=self.widget.isVisible(),count=n,
                        progress=observed["progress"],profits=observed["profits"],**expected(projected,self.kind))
        self.page.runJavaScript(script,0,done)

class MissionPanel(OperationsPanel):
    kind="mission"
    title="Mongrel HUD | Advanced Mission Control"
    template=staticmethod(lambda root:operations_html(root,"mission"))

class TradePanel(OperationsPanel):
    kind="trade"
    title="Mongrel HUD | Advanced Trader's Outpost"
    template=staticmethod(lambda root:operations_html(root,"trade"))
