"""Output-only combat instruments, sharing the existing Qt application."""
import json
import time
from qt_live_mining import MiningPanel

def combat_html(root,kind):
    if kind not in ("own","target"):
        raise ValueError("invalid_combat_panel")
    html=(root/"experiments/overlay-renderer/ship-combat-showcase.html").read_text(encoding="utf-8")
    remove="Target preview" if kind=="own" else "Own ship preview"
    start=html.index('<section class="panel" aria-label="'+remove+'">')
    end=html.index("</section>",start)+len("</section>")
    html=html[:start]+html[end:]
    if kind=="target":
        start=html.index('for(const [i,name] of ["SYS","ENG","WEP"].entries())')
        end=html.index("function renderShipCombat",start)
        html=html[:start]+html[end:]
        start=html.index("  const own=live&&")
        end=html.index("  const t=live&&",start)
    else:
        start=html.index("  const t=live&&")
        end=html.index("\n}\nwindow.renderShipCombat",start)
    html=html[:start]+html[end:]
    start=html.index("window.shipCombatFixture=")
    end=html.index("</script>",start)
    html=html[:start]+"renderShipCombat({schema:1,connected:false});\n"+html[end:]
    return html.replace('<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>', "").replace("</style>",
        ".name{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}\n</style>")

def project(frame,kind):
    data=frame.get(kind)
    if frame.get("connected") is True and isinstance(data,dict):
        return {"schema":1,"connected":True,kind:data}
    return {"schema":1,"connected":False}

def expected(frame,kind):
    data=frame.get(kind)
    if not data:
        return "OFFLINE","—",None
    if kind=="own":
        ship=data["ship"]
        return data["telemetryMode"],ship.get("name") or ship.get("type"),(
            "up" if ship.get("shieldsUp") is True else "down" if ship.get("shieldsUp") is False else "unknown")
    return "OBSERVED",data.get("pilotName") or data.get("ship"),None

class CombatPanel(MiningPanel):
    def on_load(self,ok):
        if not ok:
            self.shutdown(self.kind+"_page_load_failed",True)
            return
        self.loaded=True
        self.page.setVisible(True)
        self.report(event=self.kind+"_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded:
            return
        projected=project(frame,self.kind)
        data=projected.get(self.kind)
        state,name,shield=expected(projected,self.kind)
        scope=(name,state,frame.get("currentSystem"),
               data.get("ship") if self.kind=="target" else data["ship"].get("type")) if data else None
        if self.widget.isVisible() and scope!=self.body:
            self.hide()
        if self.pending:
            if time.monotonic()-self.started>2:
                self.shutdown(self.kind+"_render_timeout",True)
            return
        signature=(projected,frame.get("currentSystem"))
        if signature==self.last:
            return
        self.page.setVisible(True)
        self.pending,self.started=True,time.monotonic()
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        script="window.renderShipCombat(JSON.parse("+json.dumps(raw)+"))"
        name_id="shipName" if self.kind=="own" else "targetName"
        script+=f"""; JSON.stringify({{
            state:document.getElementById('{self.kind}State').textContent,
            name:document.getElementById('{name_id}').textContent,
            shield:document.getElementById('shieldValue')?.dataset.state??null,
            fits:document.documentElement.scrollWidth<=innerWidth+1 &&
                document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1
        }})"""
        def done(raw):
            self.pending=False
            if self.box.closed:
                self.hide()
                return
            try:
                observed=json.loads(raw)
                if (observed.get("state")!=state or observed.get("name")!=name
                        or type(observed.get("fits")) is not bool
                        or self.kind=="own" and observed.get("shield")!=(shield or "unknown")):
                    raise ValueError("combat_render_mismatch")
            except (ValueError,TypeError,AttributeError):
                self.shutdown(self.kind+"_invalid_render",True)
                return
            latest=self.box.current()
            same=project(latest,self.kind)==projected and latest.get("currentSystem")==frame.get("currentSystem")
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=signature if same and before<=.5 else None
                return
            self.last=signature if same else None
            if same and scope:
                self.body=scope
                self.widget.show()
            else:
                self.hide()
            self.report(event=self.kind+"_frame",state=state,visible=self.widget.isVisible())
        self.page.runJavaScript(script,0,done)

class OwnShipPanel(CombatPanel):
    kind="own"
    title="Mongrel HUD | Advanced Ship Preview"
    template=staticmethod(lambda root:combat_html(root,"own"))

class TargetPanel(CombatPanel):
    kind="target"
    title="Mongrel HUD | Advanced Target Preview"
    template=staticmethod(lambda root:combat_html(root,"target"))
