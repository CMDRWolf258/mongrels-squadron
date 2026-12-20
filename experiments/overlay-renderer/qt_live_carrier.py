"""Development-only output window, consuming HUD-computed carrier timing."""
import json
import time
from qt_live_mining import MiningPanel

PHASES={"plotted":"JUMP PLOTTED","scheduled":"JUMP PLOTTED","lockdown":"PAD LOCKDOWN",
        "transit":"IN TRANSIT (EST.)","jump_expected":"IN TRANSIT (EST.)",
        "estimated_cooldown":"COOLDOWN (EST.)","cooldown":"CARRIER COOLDOWN",
        "ready":"READY TO JUMP","estimated_ready":"ESTIMATED READY",
        "cancelled":"JUMP CANCELLED","unverified":"JUMP UNVERIFIED"}

def carrier_html(root):
    html=(root/"experiments/overlay-renderer/carrier-showcase.html").read_text(encoding="utf-8")
    start=html.index("window.carrierFixture=")
    end=html.index("</script>",start)
    return (html[:start]+"renderCarrier({schema:1,connected:false});\n"+html[end:]).replace(
        '<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>', "")

def projection(frame):
    data=frame.get("carrier")
    if frame.get("connected") is True and isinstance(data,dict):
        return {"schema":1,"connected":True,"carrier":data}
    return {"schema":1,"connected":False}

def expected(frame):
    c=frame.get("carrier",{})
    r=c.get("route",{})
    t=c.get("timing",{})
    phase=PHASES.get(t.get("status"),"AWAITING CARRIER ACTIVITY")
    seconds=t.get("remainingSeconds")
    clock="—"
    if seconds is not None:
        hours,rem=divmod(seconds,3600)
        mins,secs=divmod(rem,60)
        clock=(f"{hours:02d}:" if hours else "")+f"{mins:02d}:{secs:02d}"
    evidence=("ESTIMATED / UNVERIFIED" if t.get("estimated") else
              "JOURNAL OBSERVED" if t.get("source")=="owner" else "ROUTE OBSERVATION") if t else "—"
    return {"state":"OWNER SCOPED" if c else "OFFLINE","phaseName":phase,"clock":clock,
            "progress":f'{r["completedJumps"]} / {r["totalJumps"]}' if r else "—","evidence":evidence}

def carrier_scope(projected):
    c=projected.get("carrier")
    if not c: return None
    t=c.get("timing",{})
    r=c.get("route",{})
    # A timer phase, verification badge or completed-jump counter is a
    # data update, not a different carrier route; keep the panel steady.
    if r:return ("route",r.get("destination"),r.get("totalJumps"))
    return ("timing",t.get("source"),t.get("destinationSystem"))

class CarrierPanel(MiningPanel):
    title="Mongrel HUD | Advanced Carrier Preview"
    template=staticmethod(carrier_html)

    def on_load(self,ok):
        if not ok:
            self.shutdown("carrier_page_load_failed",True)
            return
        self.loaded=True
        self.page.setVisible(True)
        self.report(event="carrier_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded: return
        projected=projection(frame)
        scope=carrier_scope(projected)
        self.begin_presentation(frame,"carrier",scope!=self.body)
        if self.pending:
            if time.monotonic()-self.started>2: self.shutdown("carrier_render_timeout",True)
            return
        if projected==self.last: return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="window.renderCarrier(JSON.parse("+json.dumps(raw)+"))"
        script+="""; JSON.stringify({
          ...Object.fromEntries(['state','phaseName','clock','progress','evidence'].map(k=>[k,document.getElementById(k).textContent])),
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
                if type(observed.get("fits")) is not bool or any(observed.get(k)!=v for k,v in expected(projected).items()):
                    raise ValueError("carrier_render_mismatch")
            except (ValueError,TypeError,AttributeError):
                self.shutdown("carrier_invalid_render",True)
                return
            latest=projection(self.box.current())
            same=latest==projected
            same_scope=scope is not None and carrier_scope(latest)==scope
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=projected if same and before<=.5 else None
                return
            self.last=projected if same else None
            # A clock update while Chromium renders is not a loss of context.
            self.finish_presentation("carrier",same or same_scope,scope)
            self.report(event="carrier_frame",visible=self.widget.isVisible(),**expected(projected))
        self.page.runJavaScript(script,0,done)
