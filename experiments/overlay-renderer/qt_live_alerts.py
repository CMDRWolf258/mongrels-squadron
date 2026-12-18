"""Output-only alerts; no acknowledgment or dismissal actions."""
import json
import time
from qt_live_mining import MiningPanel

CONFIG={"factionAlerts":("Faction alerts preview","Order alerts preview","faction"),
        "orderAlerts":("Order alerts preview","Faction alerts preview","order")}

def alerts_html(root,kind):
    _,other,prefix=CONFIG[kind]
    html=(root/"experiments/overlay-renderer/alerts-showcase.html").read_text(encoding="utf-8")
    marker='<section class="panel" aria-label="'+other+'">'
    if html.count(marker)!=1: raise ValueError("missing_section")
    html=html.replace(marker,marker[:-1]+" hidden>")
    start=html.index("window.alertsFixture=")
    end=html.index("</script>",start)
    script="""window.renderFittedAlerts=function(frame){
      const kind=KIND,prefix=PREFIX,d=frame[kind];
      let n=d?.alerts?.length||0;
      const fits=()=>document.documentElement.scrollWidth<=innerWidth+1 &&
          document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1;
      while(true){
        const view=d?{...frame,[kind]:{...d,alerts:d.alerts.slice(0,n),
          omitted:d.omitted+d.alerts.length-n}}:frame;
        window.renderAlerts(view);
        if(fits()||!n)break;
        n--;
      }
      const el=id=>document.getElementById(prefix+id);
      return JSON.stringify({state:el("State").textContent,total:el("Count").textContent,
        ack:el("Ack").textContent,lamp:el("Lamp").dataset.new,
        count:el("Rows").querySelectorAll(".entry").length,
        critical:el("Rows").querySelectorAll('[data-severity="CRITICAL"][data-ack="false"]').length,
        note:el("Note").textContent,fits:fits()});
    };
    window.renderFittedAlerts({schema:1,connected:false});
"""
    script=script.replace("KIND",json.dumps(kind)).replace("PREFIX",json.dumps(prefix))
    return (html[:start]+script+html[end:]).replace(
        '<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>', "").replace(
        "</style>","[hidden]{display:none!important}\n</style>")

def projection(frame,kind):
    d=frame.get(kind)
    if isinstance(d,dict) and (frame.get("connected") is True or d.get("state") in ("STALE / UNVERIFIED","SAVED / UNVERIFIED")):
        return {"schema":1,"connected":frame["connected"],kind:d}
    return {"schema":1,"connected":False}

def expected(d):
    if not d: return {"state":"OFFLINE","total":"—","ack":"","lamp":"false"}
    if d["state"]!="CURRENT":
        return {"state":d["state"],"total":f'{d["total"]:,} HISTORICAL',"ack":"","lamp":"false"}
    return {"state":"CURRENT","total":f'{d["new"]:,} NEW',
            "ack":f'{d["total"]:,} LISTED · {d["acknowledged"]:,} ACK'+
                (f' · {d["unknown"]:,} ACK UNKNOWN' if d["unknown"] else ""),
            "lamp":"true" if d["new"] else "false"}

class AlertPanel(MiningPanel):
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
        # Hide changed alert evidence before rendering, so an old critical notice
        # or acknowledgment cannot survive a source change during a pending callback.
        if self.widget.isVisible() and projected!=self.last: self.hide()
        if self.pending:
            if time.monotonic()-self.started>2: self.shutdown(self.kind+"_render_timeout",True)
            return
        if projected==self.last: return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="window.renderFittedAlerts(JSON.parse("+json.dumps(raw)+"))"
        def done(raw):
            self.pending=False
            if self.box.closed:
                self.hide()
                return
            try:
                observed=json.loads(raw)
                wanted=expected(d)
                if type(observed.get("fits")) is not bool or any(observed.get(k)!=v for k,v in wanted.items()):
                    raise ValueError("alert_render_mismatch")
                rows=(d or {}).get("alerts",[])
                n=observed["count"]
                if type(n) is not int or not 0<=n<=len(rows): raise ValueError("invalid_count")
                omitted=(d or {}).get("omitted",0)+len(rows)-n
                if omitted and f"{omitted} additional alerts not shown." not in observed["note"]:
                    raise ValueError("unreported_omission")
                critical=sum(r.get("severity")=="CRITICAL" and r.get("acknowledged") is not True for r in rows[:n])
                if observed["critical"]!=critical: raise ValueError("critical_state_mismatch")
            except (ValueError,TypeError,AttributeError,KeyError):
                self.shutdown(self.kind+"_invalid_render",True)
                return
            same=projection(self.box.current(),self.kind)==projected
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=projected if same and before<=.5 else None
                return
            self.last=projected if same else None
            if same and d:
                self.widget.show()
            else: self.hide()
            self.report(event=self.kind+"_frame",visible=self.widget.isVisible(),count=n,critical=critical,**wanted)
        self.page.runJavaScript(script,0,done)

class FactionAlertsPanel(AlertPanel):
    kind="factionAlerts"
    title="Mongrel HUD | Advanced Faction Alerts"
    template=staticmethod(lambda root:alerts_html(root,"factionAlerts"))

class OrderAlertsPanel(AlertPanel):
    kind="orderAlerts"
    title="Mongrel HUD | Advanced Daily Order Changes"
    template=staticmethod(lambda root:alerts_html(root,"orderAlerts"))
