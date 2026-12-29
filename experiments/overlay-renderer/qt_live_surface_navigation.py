"""Output-only surface compass, independent from mining and galaxy routes."""
import json
import math
import time
from frame_transport import sanitize_coordinate_navigation
from race_guidance_frame import sanitize_race_guidance,MAX_AGE as RACE_AGE
from qt_live_mining import MiningPanel
from surface_navigation_template import KEY,surface_html

def projection(frame):
    allowed=frame.get("connected") is True and KEY in frame.get("presentationPanels",())
    result={"schema":1,"connected":allowed}
    if allowed:
        result["currentSystem"]=frame.get("currentSystem")
        coord=sanitize_coordinate_navigation(frame.get("coordinateNavigation"),result)
        if coord is not None:result["coordinateNavigation"]=coord
        race=sanitize_race_guidance(frame.get("raceGuidance"),result)
        if race is not None:result["raceGuidance"]=race
    return result

def scope_for(model):
    race=model.get("raceGuidance")
    if race:return ("race",race["runId"],race["lap"],race["index"],race["state"])
    row=model.get("coordinateNavigation")
    return (row["id"],row["system"],row["body"],row["state"]) if row else None

def expected_status(model):
    race=model.get("raceGuidance")
    if race:
        return {"finished":"COMPLETE","waiting":"POSITION WAIT","heading":"HEADING WAIT","height":"HEIGHT REF WAIT","approach":"REAPPROACH"}.get(
            race["state"],"ARMED" if race["phase"]=="armed" else "RACING")
    row=model.get("coordinateNavigation")
    if not row:return "STANDBY" if model["connected"] else "OFFLINE"
    return {"active":"ACTIVE","held":"POSITION HELD","arrived":"ARRIVED"}[row["state"]]

def verified(model,observed):
    """Verify the actual displayed text, visibility and rounded distances."""
    race=model.get("raceGuidance")
    if race:
        if (not isinstance(observed,dict) or type(observed.get("fits")) is not bool
                or observed.get("race") is not True or observed.get("surface") is not False or observed.get("route") is not False
                or observed.get("gate")!=("COURSE COMPLETE" if race["phase"]=="finished" else f'GATE {race["index"]} / {race["count"]}')):
            return False
        # Source expiry during an asynchronous page callback is a valid
        # fail-closed presentation, not a renderer health failure.
        stale=observed.get("status")=="POSITION STALE"
        if stale:
            return (race.get("observedAt") is not None and time.time()-race["observedAt"]>=RACE_AGE-.1
                    and observed.get("ring") is False and observed.get("raceDistance")=="—")
        visible=race["state"]=="live" and abs(race["relative"])<90
        return observed.get("status")==expected_status(model) and observed.get("ring") is visible
    if (not isinstance(observed,dict) or type(observed.get("fits")) is not bool
            or observed.get("status")!=expected_status(model)
            or observed.get("surface") is not True or observed.get("route") is not False):
        return False
    row=model.get("coordinateNavigation") or {}
    distance=row.get("distance")
    bearing=row.get("bearing")
    if observed.get("name")!=row.get("name","No verified surface target") or observed.get("body")!=row.get("body","—"):
        return False
    if observed.get("bearing")!=("—" if bearing is None else f"{math.floor(bearing+.5)%360:03d}°"):
        return False
    if distance is None:
        if observed.get("distance")!="—":return False
    else:
        unit,mult,tolerance=(" km",1000,5.001) if distance>=1000 else (" m",1,.501)
        text=observed.get("distance")
        if not isinstance(text,str) or not text.endswith(unit):return False
        try:value=float(text[:-len(unit)])*mult
        except ValueError:return False
        if not math.isfinite(value) or abs(value-distance)>tolerance:return False
    # A live/held position with unavailable heading cannot show a guessed
    # pointer. Coincidence/arrival should show a check instead of an arrow.
    arrived=row.get("state")=="arrived"
    pointer=bool(row and not arrived and row.get("relative") is not None)
    return observed.get("check") is arrived and observed.get("pointer") is pointer

class SurfaceNavigationPanel(MiningPanel):
    kind=KEY
    title="Mongrel HUD | Advanced Surface Navigation"
    template=staticmethod(surface_html)

    def on_load(self,ok):
        if not ok:self.shutdown("surface_navigation_page_load_failed",True);return
        self.loaded=True
        self.page.setVisible(True)
        self.report(event=self.kind+"_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded:return
        model=projection(frame)
        scope=scope_for(model)
        # Suppress an old bearing immediately when the scope/state changes.
        self.begin_presentation(frame,self.kind,scope!=self.body,strict=True)
        if self.pending:
            if time.monotonic()-self.started>2:self.shutdown("surface_navigation_render_timeout",True)
            return
        if model==self.last:return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(model,ensure_ascii=True,allow_nan=False)
        def done(value):
            self.pending=False
            if self.box.closed:self.hide();return
            try:
                observed=json.loads(value)
                if not verified(model,observed):raise ValueError("surface_navigation_render_mismatch")
            except (ValueError,TypeError,KeyError):
                self.shutdown("surface_navigation_invalid_render",True);return
            latest=projection(self.box.current())
            same=latest==model
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=model if same and before<=.5 else None
                return
            self.last=model if same else None
            # A newer heading on the exact same target/state does not require
            # blanking the window while the next qualified frame catches up.
            same_scope=scope is not None and scope_for(latest)==scope
            self.finish_presentation(self.kind,same or same_scope,scope)
            self.report(event=self.kind+"_frame",state=expected_status(model),visible=self.widget.isVisible(),
                        pointer=observed["pointer"],check=observed["check"],
                        race=observed.get("race",False),ring=observed.get("ring",False),
                        heading=observed.get("raceHeading") if observed.get("race") else None,
                        height=observed.get("raceHeight") if observed.get("race") else None,
                        transform=observed.get("raceTransform") if observed.get("race") else None,
                        snap=observed.get("raceSnap") if observed.get("race") else None)
        self.page.runJavaScript("renderSurfaceOrRace(JSON.parse("+json.dumps(raw)+""")); JSON.stringify({
          status:document.getElementById('state').textContent,
          name:document.getElementById('surfaceName').textContent,
          body:document.getElementById('surfaceBody').textContent,
          distance:document.getElementById('surfaceDistance').textContent,
          bearing:document.getElementById('surfaceBearing').textContent,
          surface:!document.getElementById('surfaceFace').hidden,
          route:!document.getElementById('routeFace').hidden,
          race:!document.getElementById('raceFace').hidden,
          gate:document.getElementById('raceGate').textContent,
          ring:getComputedStyle(document.getElementById('raceRing')).display!=='none' && !document.getElementById('raceFace').hidden && document.getElementById('raceRing').getBoundingClientRect().width>0,
          raceDistance:document.getElementById('raceDistance').textContent,
          raceHeading:document.getElementById('raceHeading').textContent,
          raceHeight:document.getElementById('raceHeight').textContent,
          raceTransform:document.getElementById('raceRing').style.transform,
          raceSnap:document.getElementById('raceRing').classList.contains('snap'),
          pointer:getComputedStyle(document.getElementById('surfacePointer')).visibility==='visible',
          check:!document.getElementById('surfaceCheck').hidden,
          fits:document.documentElement.scrollWidth<=innerWidth+1 &&
               document.querySelector('.shell').getBoundingClientRect().bottom<=innerHeight+1
        })""",0,done)
