"""Output-only Scout Intelligence windows. All evidence comes from projected frames."""
import json
import time
from qt_live_mining import MiningPanel

CONFIG={
    "scoutBoard":("Scout board preview","jobs","boardState","boardNote","jobs"),
    "scoutNearby":("Nearby jobs preview","jobs","nearState","nearNote","nearby"),
    "localIntel":("Local intelligence preview","factions","localState","localNote","factions"),
}

def intel_html(root,kind):
    section,key,state,note,container=CONFIG[kind]
    html=(root/"experiments/overlay-renderer/scout-intel-showcase.html").read_text(encoding="utf-8")
    for other in CONFIG.values():
        if other[0]==section: continue
        marker='<section class="panel" aria-label="'+other[0]+'">'
        if html.count(marker)!=1: raise ValueError("missing_section")
        html=html.replace(marker,marker[:-1]+" hidden>")
    start=html.index("window.scoutIntelFixture=")
    end=html.index("</script>",start)
    script="""window.renderFittedIntel=function(frame){
      const kind=KIND,[section,key,state,note,container]=CONFIG,d=frame[kind];
      let n=d?.[key]?.length||0;
      const fits=()=>document.documentElement.scrollWidth<=innerWidth+1 &&
          document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1;
      while(true){
        const view=d&&Array.isArray(d[key])?{...frame,[kind]:{...d,[key]:d[key].slice(0,n),
          omitted:(d.omitted||0)+d[key].length-n}}:frame;
        window.renderScoutIntel(view);
        if(fits()||!n)break;
        n--;
      }
      if(kind==="localIntel"&&d&&!Array.isArray(d.factions)){
        document.getElementById(note).textContent+=" · Faction list unavailable";
      }
      return JSON.stringify({state:document.getElementById(state).textContent,
        count:document.querySelectorAll("#"+container+" > .entry").length,
        note:document.getElementById(note).textContent,
        available:document.getElementById("available").textContent,
        origin:document.getElementById("origin").textContent,
        system:document.getElementById("localSystem").textContent,
        security:document.getElementById("security").textContent,
        rewardText:[...document.querySelectorAll("#jobs .reward")].map(x=>x.textContent),
        fits:fits()});
    };
    window.renderFittedIntel({schema:1,connected:false});
"""
    script=script.replace("KIND",json.dumps(kind)).replace("CONFIG",json.dumps(CONFIG[kind]))
    return (html[:start]+script+html[end:]).replace(
        '<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>', "").replace(
        "</style>","[hidden]{display:none!important}.line{grid-template-columns:minmax(0,1fr) minmax(0,40%)}.line>:last-child{text-align:right;overflow-wrap:anywhere}\n</style>")

def projection(frame,kind):
    d=frame.get(kind)
    if isinstance(d,dict) and (frame.get("connected") is True or
            kind=="scoutBoard" and d.get("state")=="STALE / UNVERIFIED"):
        return {"schema":1,"connected":frame["connected"],kind:d}
    return {"schema":1,"connected":False}

def intel_scope(frame,kind):
    d=projection(frame,kind).get(kind)
    return (frame.get("currentSystem"),d.get("state"),d.get("origin"),d.get("originSource"),d.get("system")) if d else None

class IntelPanel(MiningPanel):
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
        scope=intel_scope(frame,self.kind)
        self.begin_presentation(frame,self.kind,scope!=self.body)
        if self.pending:
            if time.monotonic()-self.started>2: self.shutdown(self.kind+"_render_timeout",True)
            return
        if projected==self.last: return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="window.renderFittedIntel(JSON.parse("+json.dumps(raw)+"))"
        def done(raw):
            self.pending=False
            if self.box.closed:
                self.hide()
                return
            try:
                observed=json.loads(raw)
                state=("JOURNAL OBSERVED" if self.kind=="localIntel" else d["state"]) if d else "OFFLINE"
                if type(observed.get("fits")) is not bool or observed.get("state")!=state:
                    raise ValueError("intel_render_mismatch")
                key=CONFIG[self.kind][1]
                rows=(d or {}).get(key,[])
                n=observed["count"]
                if type(n) is not int or not 0<=n<=len(rows): raise ValueError("invalid_count")
                omitted=(d or {}).get("omitted",0)+len(rows)-n
                noun="factions" if self.kind=="localIntel" else "jobs"
                if omitted and f"{omitted} additional {noun} not shown." not in observed["note"]:
                    raise ValueError("unreported_omission")
                if self.kind=="scoutBoard" and d:
                    available=(d.get("summary") or {}).get("available") if state=="CURRENT" else None
                    if observed["available"]!=(f"{available:,}" if available is not None else "—"):
                        raise ValueError("invalid_available")
                    if state!="CURRENT" and any(v!="—" for v in observed["rewardText"]):
                        raise ValueError("unverified_rewards")
                if self.kind=="scoutNearby" and d and observed["origin"]!="FROM "+d["origin"]+" · "+d["originSource"]:
                    raise ValueError("invalid_origin")
                if self.kind=="localIntel" and d and (observed["system"]!=d["system"] or
                        observed["security"]!=(d.get("security") or "—")):
                    raise ValueError("invalid_local_system")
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
            self.finish_presentation(self.kind,same,scope,same_scope=scope is not None and intel_scope(latest,self.kind)==scope)
            self.report(event=self.kind+"_frame",visible=self.widget.isVisible(),state=state,count=n,
                        available=observed["available"],origin=observed["origin"],system=observed["system"])
        self.page.runJavaScript(script,0,done)

class ScoutBoardPanel(IntelPanel):
    kind="scoutBoard"
    title="Mongrel HUD | Advanced Scout Board"
    template=staticmethod(lambda root:intel_html(root,"scoutBoard"))

class ScoutNearbyPanel(IntelPanel):
    kind="scoutNearby"
    title="Mongrel HUD | Advanced Nearby Scout Jobs"
    template=staticmethod(lambda root:intel_html(root,"scoutNearby"))

class LocalIntelPanel(IntelPanel):
    kind="localIntel"
    title="Mongrel HUD | Advanced System Intelligence"
    template=staticmethod(lambda root:intel_html(root,"localIntel"))
