"""Output-only surface preview panel using the shared Qt profile and stream."""
import json
import time
from pathlib import Path
from activity_focus import opacity as activity_opacity

def mining_html(root):
    """Reuse the flagship template, remove all survey and synthetic content."""
    html = (root/"experiments/overlay-renderer/flagship-showcase.html").read_text(encoding="utf-8")
    start = html.index('<section class="panel" aria-label="Exploration target director preview">')
    end = html.index("</section>", start) + len("</section>")
    html = html[:start] + html[end:]
    start = html.index("  const s=live&&f.survey")
    end = html.index("\n}\nwindow.renderShowcase", start)
    html = html[:start] + html[end:]
    start = html.index("window.showcaseFixture=")
    end = html.index("</script>", start)
    html = html[:start] + "renderShowcase({schema:1,connected:false});\n" + html[end:]
    return html.replace('<div class="preview">OVERLAY LAB · SYNTHETIC DATA ONLY · NO LIVE CONTROLS</div>', "")

def projection(frame):
    mining = frame.get("mining")
    intent=frame.get("miningNavigation")
    mode=frame.get("miningPresentation")
    if "presentationPanels" in frame and "mining" not in frame["presentationPanels"]:
        return {"schema":1,"connected":False}
    if frame.get("connected") is True and (mode=="standby" or isinstance(mining,dict) or isinstance(intent,dict)):
        result={"schema":1,"connected":True}
        if mode in ("standby","waiting","active"):
            result["miningPresentation"]=mode
        if mode=="standby":
            return result
        if isinstance(mining,dict): result["mining"]=mining
        if isinstance(intent,dict): result["miningNavigation"]=intent
        return result
    return {"schema":1,"connected":False}

def motion_identity(mining):
    return tuple(mining.get(key,{}).get("motionScope") for key in ("center","deposit"))

class MiningPanel:
    title = "Mongrel HUD | Advanced Mining Preview"
    template = staticmethod(mining_html)

    def __init__(self, root, profile, area, box, report, shutdown, *, slots=2, slot=1, placement=None):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QWidget,QVBoxLayout
        from PySide6.QtWebEngineCore import QWebEnginePage
        from PySide6.QtWebEngineWidgets import QWebEngineView
        self.box, self.report, self.shutdown = box, report, shutdown
        self.loaded, self.pending, self.last, self.started = False, False, None, 0
        self.body = None
        self.ghost = False
        self.presentation_allowed = False
        self.base_opacity = placement.get("opacity",1.0) if placement else 1.0
        self._focus_opacity=self.base_opacity
        self._focus_animation=None
        self._focus_motion=(placement or {}).get("motion","system")=="on"
        self.widget = QWidget(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|
            Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowTransparentForInput|
            Qt.WindowType.WindowDoesNotAcceptFocus)
        self.widget.setWindowTitle(self.title)
        self.widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        width = min(460, (area.width()-20*(slots+1))//slots)
        x = area.x()+20+slot*(area.width()-40-width)//(slots-1)
        self.widget.setGeometry(*(placement['rect'] if placement else (x,area.y()+60,width,min(600,area.height()-60))))
        layout = QVBoxLayout(self.widget)
        layout.setContentsMargins(0,0,0,0)
        self.view = QWebEngineView(self.widget)
        self.view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.view.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.page = QWebEnginePage(profile,self.view)
        self.page.setBackgroundColor(QColor(0,0,0,0))
        self.view.setPage(self.page)
        layout.addWidget(self.view)
        layout.activate()
        self.view.resize(self.widget.size())
        self.page.setVisible(True)
        self.view.loadFinished.connect(self.on_load)
        if (placement or {}).get("motion","system")=="system":
            self.view.loadFinished.connect(self._check_focus_motion)
        html=self.template(root)
        if placement:
            from appearance import appearance_html
            html=appearance_html(html,placement["appearance"],placement["motion"])
            self.widget.setWindowOpacity(placement.get("opacity",1.0))
            self.view.setZoomFactor(placement["scale"])
            self.report(event="studio_window",title=self.title,rect=self.widget.geometry().getRect(),scale=self.view.zoomFactor(),opacity=self.widget.windowOpacity(),visible=self.widget.isVisible())
        self.view.setHtml(html)

    def on_load(self, ok):
        if not ok:
            self.shutdown("mining_page_load_failed",True)
            return
        self.loaded = True
        self.page.setVisible(True)
        self.report(event="mining_ready",visible=self.widget.isVisible())

    def fit_frame(self,observed):
        from layout_fit import fit_or_reduce
        return fit_or_reduce(observed,self.view,self.hide,self.report,self.title)

    @staticmethod
    def allowed(frame,key):
        return frame.get("connected") is True and key in frame.get("presentationPanels",())

    def _check_focus_motion(self,ok):
        if ok:
            self.page.runJavaScript("!window.matchMedia('(prefers-reduced-motion: reduce)').matches",0,
                lambda value:setattr(self,"_focus_motion",value is True))

    def _cancel_focus_animation(self):
        animation=getattr(self,"_focus_animation",None)
        if animation is not None:
            self._focus_animation=None
            animation.stop()
            animation.deleteLater()

    def dim(self):
        if self.ghost and getattr(self,"_focus_opacity",None) is None:return
        self._cancel_focus_animation()
        self.ghost=True
        self._focus_opacity=None
        self.widget.setWindowOpacity(self.base_opacity*.20)

    def focus_opacity(self,frame,key):
        desired=activity_opacity(frame,key,self.base_opacity)
        previous=getattr(self,"_focus_opacity",None)
        if previous==desired:
            return
        self._cancel_focus_animation()
        self._focus_opacity=desired
        def report(animated=False):
            if previous is not None or desired!=self.base_opacity:
                self.report(event="activity_opacity",title=self.title,dimmed=desired!=self.base_opacity,
                            opacity=getattr(self.widget,"windowOpacity",lambda:desired)(),animated=animated)
        # Fade passive information, but immediately restore prominence
        # when relevance/permission changes. Never animate a ghost upwards.
        if (previous is not None and previous>desired and self.widget.isVisible()
                and getattr(self,"_focus_motion",False)):
            from PySide6.QtCore import QPropertyAnimation,QEasingCurve
            animation=QPropertyAnimation(self.widget,b"windowOpacity",self.widget)
            animation.setDuration(200)
            animation.setStartValue(self.widget.windowOpacity())
            animation.setEndValue(desired)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._focus_animation=animation
            def finished():
                if self._focus_animation is animation:
                    self._focus_animation=None
                    report(animated=True)
                    animation.deleteLater()
            animation.finished.connect(finished)
            animation.start()
        else:
            self.widget.setWindowOpacity(desired)
            report()

    def begin_presentation(self,frame,key,changed,*,strict=False):
        allowed=self.allowed(frame,key)
        if allowed!=self.presentation_allowed:
            self.last=None
            self.presentation_allowed=allowed
        if "presentationPanels" in frame and not allowed:
            if self.widget.isVisible(): self.hide()
            return
        if self.widget.isVisible() and not changed and not self.ghost:
            desired=activity_opacity(frame,key,self.base_opacity)
            if getattr(self,"_focus_opacity",None)!=desired:
                self.focus_opacity(frame,key)
        if self.widget.isVisible() and (changed or self.ghost and not allowed):
            if allowed and not strict:
                self.dim()
            else:
                self.hide()

    def finish_presentation(self,key,same,scope,*,same_scope=False):
        if getattr(self,"fault",None):
            self.hide()
            return
        latest=self.box.current()
        allowed=self.allowed(latest,key)
        if "presentationPanels" in latest and not allowed:
            self.hide()
            return
        if (same or same_scope) and scope is not None:
            self.body=scope
            self.ghost=False
            self.focus_opacity(latest,key)
            if not self.widget.isVisible():self.widget.show()
        elif allowed:
            if same:
                # The validated offline projection contains placeholders, not
                # previous ship/target/cargo values. Clarify idle vs disconnect.
                self.body=None
                message={"target":"NO TARGET","cargo":"WAITING FOR CARGO"}.get(key,"STANDBY")
                self.page.runJavaScript("for(const e of document.querySelectorAll('.state,.status')){if(e.textContent==='OFFLINE'){const label="+json.dumps(message)+";if(typeof writeOverlayText==='function')writeOverlayText(e,label);else e.textContent=label}}",0)
                self.dim()
                if not self.widget.isVisible():self.widget.show()
            elif self.widget.isVisible():
                self.dim()
        else:
            self.hide()

    def hide(self):
        self._cancel_focus_animation()
        self.widget.hide()
        self.page.setVisible(True)
        self.body = None
        self.ghost = False
        self._focus_opacity=self.base_opacity
        self.widget.setWindowOpacity(self.base_opacity)

    def tick(self, frame):
        if not self.loaded:
            return
        projected = projection(frame)
        mining=projected.get("mining",{})
        intent=projected.get("miningNavigation",{})
        body=mining.get("body")
        waiting=bool(intent and not any(mining.get(k,{}).get("nav") for k in ("center","deposit")))
        scope=(intent.get("body"),intent.get("signal"),intent.get("commodity")) if intent else (body,mining.get("signal"),mining.get("deposit",{}).get("commodity")) if body else None
        if scope is not None:
            scope=(scope,motion_identity(mining))
        mode=projected.get("miningPresentation")
        if mode:
            scope=(mode,scope)
        self.begin_presentation(frame,"mining",scope!=self.body,strict=bool(mode))
        if ("presentationPanels" in frame and not self.allowed(frame,"mining")) or frame.get("connected") is not True:
            self.hide()
            # Still monitor pending work, but never expose its obsolete result.
        if self.pending:
            if time.monotonic()-self.started > 2:
                self.shutdown("mining_render_timeout",True)
            return
        if projected == self.last:
            return
        self.page.setVisible(True)
        self.pending, self.started = True, time.monotonic()
        raw = json.dumps(projected, ensure_ascii=True,allow_nan=False)
        script = "window.renderShowcase(JSON.parse("+json.dumps(raw)+"))"
        script += """; JSON.stringify({
            state:document.getElementById('miningStatus').textContent,
            body:document.getElementById('miningBody').textContent,
            fits:document.documentElement.scrollWidth<=innerWidth+1 &&
                document.querySelector('main').getBoundingClientRect().bottom<=innerHeight+1,
            sideBySide:(()=>{const c=document.getElementById('center').getBoundingClientRect(),d=document.getElementById('deposit').getBoundingClientRect();return d.left>=c.right-1&&Math.abs(d.top-c.top)<=1})(),
            centerMode:document.querySelector('#center .mode').textContent,
            depositMode:document.querySelector('#deposit .mode').textContent
        })"""
        def done(raw):
            self.pending = False
            if self.box.closed:
                self.hide()
                return
            try:
                observed = json.loads(raw)
                expected = ("SELECT MINING SITE" if mode=="standby" else
                            ("ACQUIRING FIX" if intent.get("status")=="active" else "NAVIGATE TO SITE") if waiting else
                            "ACQUIRING FIX" if mode=="waiting" else "BODY VERIFIED" if body else "OFFLINE")
                expected_body=intent.get("body") if waiting else body
                if (observed.get("state") != expected or observed.get("body") != (expected_body or "—")
                        or type(observed.get("fits")) is not bool or observed.get("sideBySide") is not True):
                    raise ValueError("mining_render_mismatch")
                for field,kind in (("centerMode","center"),("depositMode","deposit")):
                    nav = projected.get("mining",{}).get(kind,{}).get("nav",{})
                    pointer_mode = "RELATIVE" if "relative" in nav else "NORTH-UP" if "bearing" in nav else "NO FIX"
                    if observed.get(field) != pointer_mode:
                        raise ValueError("mining_mode_mismatch")
            except (ValueError,TypeError,AttributeError):
                self.shutdown("mining_invalid_render",True)
                return
            latest=projection(self.box.current())
            same=latest==projected
            # A fresh position update for the same selected site must not
            # dim a valid compass while Chromium is finishing the prior frame.
            newest=latest.get("mining",{})
            latest_intent=latest.get("miningNavigation",{})
            newest_waiting=bool(latest_intent and not any(newest.get(k,{}).get("nav") for k in ("center","deposit")))
            comparison_scope=scope[1] if mode else scope
            same_site=bool(comparison_scope is not None and latest.get("miningPresentation")==mode and waiting==newest_waiting and
                           ((intent and intent==latest_intent and (waiting or body==newest.get("body")))
                            or (not intent and not latest_intent and comparison_scope[0]==(newest.get("body"),newest.get("signal"),newest.get("deposit",{}).get("commodity"))))
                           and motion_identity(mining)==motion_identity(newest)
                           and all(bool(mining.get(k,{}).get("nav"))==bool(newest.get(k,{}).get("nav")) for k in ("center","deposit")))
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=projected if same and before<=.5 else None
                return
            self.last = projected if same else None
            if mode or "presentationPanels" in self.box.current():
                # Recheck permission after Chromium's asynchronous render. A
                # stale callback must not revive a manually hidden instrument.
                if self.allowed(self.box.current(),"mining") and (same or same_site):
                    self.body=scope
                    if mode in ("standby","waiting") or scope is None:
                        self.dim()
                    else:
                        self.ghost=False
                        self.focus_opacity(self.box.current(),"mining")
                    if not self.widget.isVisible():self.widget.show()
                else:
                    self.hide()
                    if not same:
                        self.last=None
            else:
                self.finish_presentation("mining",same or same_site,scope)
            self.report(event="mining_frame",state=observed["state"],visible=self.widget.isVisible(),
                        ghost=self.ghost,opacity=self.widget.windowOpacity(),
                        centerMode=observed["centerMode"],depositMode=observed["depositMode"],sideBySide=observed["sideBySide"])
        self.page.runJavaScript(script,0,done)
