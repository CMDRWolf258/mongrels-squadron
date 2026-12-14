"""Opt-in HUD exploration source selection, bounded local reads and command guard.

Only the GUI thread owns tick/render/selection. HTTP command workers share
a small lock with source selection; no network call holds that lock.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from time import monotonic

from hud_comparison import validate_connection, mapping
from surveyor_view import fetch_surveyor, unavailable, display

POLL_INTERVAL=2.0
SAMPLE_MAX_AGE=5.0
PANELS={"surveyor","surveyor_dss","surveyor_body","surveyor_bio","surveyor_alert","surveyor_log"}
ALERT_PANELS={"surveyor_alert","surveyor_log"}


class SourceConflict(ValueError):
    pass


class OverlaySource:
    def __init__(self,fetcher=fetch_surveyor,clock=monotonic,worker=None):
        self.fetcher=fetcher
        self.clock=clock
        self.worker=worker or ThreadPoolExecutor(max_workers=1,thread_name_prefix="DevSurveyorOverlay")
        self.lock=Lock()
        self.connection=None
        self.closed=False
        self.inflight_commands=0
        self.command_lease=None
        self.generation=0
        self.future=None
        self.future_generation=None
        self.last_attempt=None
        self.sample=None
        self.sample_at=None

    @property
    def active(self):
        with self.lock:
            return self.connection is not None

    def select(self,endpoint,token):
        validate_connection(endpoint,token)
        with self.lock:
            if self.closed or self.inflight_commands or self.command_lease is not None:
                raise SourceConflict("Finish or close the current Surveyor command before switching")
            self.connection=(endpoint,token)
            self.generation+=1
        self.sample=self.sample_at=self.last_attempt=None

    def disable(self):
        with self.lock:
            if self.command_lease is not None:
                raise SourceConflict("Finish or close the standalone command window before restoring EDMC")
            self.connection=None
            self.generation+=1
        self.sample=self.sample_at=self.last_attempt=None

    def begin_command(self):
        """Pin the exact selected loopback source until the dialog closes."""
        with self.lock:
            if self.closed or self.connection is None or self.inflight_commands or self.command_lease is not None:
                raise SourceConflict("Select standalone exploration overlays before opening commands")
            lease=object()
            self.command_lease=lease
            return lease,self.connection[0]

    def end_command(self,lease):
        with self.lock:
            if self.command_lease is lease:
                self.command_lease=None

    def production_command(self,call,*args,**kwargs):
        with self.lock:
            if self.closed or self.connection is not None or self.command_lease is not None:
                raise SourceConflict("Standalone overlay selected; EDMC Surveyor controls blocked. Use Scout desktop or explicitly restore EDMC.")
            self.inflight_commands+=1
        try:
            return call(*args,**kwargs)
        finally:
            with self.lock:
                self.inflight_commands-=1

    def tick(self):
        """Called by existing HUD GUI refresh; at most one loopback request."""
        if self.closed:
            return
        if self.future is not None and self.future.done():
            try:
                result=self.future.result()
            except Exception:
                result=unavailable("connection_unavailable")
            self.future=None
            if self.active and self.future_generation==self.generation:
                self.sample=result
                # Include request time in sample age; slow responses cannot
                # extend a stale observation's visibility.
                self.sample_at=self.last_attempt
        if not self.active or self.future is not None:
            return
        now=self.clock()
        if self.last_attempt is not None and now-self.last_attempt<POLL_INTERVAL:
            return
        self.last_attempt=now
        self.future_generation=self.generation
        self.future=self.worker.submit(self.fetcher,*self.connection)

    def view(self):
        if not self.active:
            return unavailable("disabled")
        if self.sample is None or self.sample_at is None:
            return unavailable("waiting")
        if self.clock()-self.sample_at>SAMPLE_MAX_AGE:
            return unavailable("stale_publication")
        return self.sample

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed=True
            self.connection=None
            self.command_lease=None
            self.generation+=1
        self.sample=self.sample_at=None
        self.worker.shutdown(wait=False,cancel_futures=True)


def cr(value):
    return display(value)+" Cr" if type(value) is int else "Unknown"


def compact_rows(panel,view):
    """Bounded compact rows: never repurpose historical data as live alerts."""
    if panel not in PANELS:
        return []
    if panel in ALERT_PANELS:
        return [("Live discovery alerts unavailable","Historical source")]
    if view.get("status")!="historical_ready":
        return [("Standalone data unavailable",display(view.get("status")))]
    survey=mapping(view.get("survey"))
    detail=mapping(survey.get("systemDetail"))
    credits=mapping(view.get("credits"))
    rows=[("System",display(detail.get("name"))),("Replay",display(survey.get("status")))]
    if panel=="surveyor":
        rows.extend([("System estimate",cr(detail.get("currentSystemEstimate"))),
            ("Scanned / mapped",display(detail.get("personallyScannedBodies"))+" / "+display(detail.get("personallyMappedBodies"))),
            ("Expedition cartographics",cr(credits.get("estimate"))),
            ("Expedition bio base",cr(credits.get("bioBaseEstimate"))),
            ("Possible bio bonus",cr(credits.get("bioPossibleBonus")))])
    elif panel=="surveyor_dss":
        advisor=mapping(detail.get("mappingAdvisor"))
        rows.append(("Eligible targets",display(advisor.get("eligibleCount"))))
        for target in advisor.get("targets",[])[:3]:
            rows.append((str(target["rank"])+". "+target["name"],
                cr(target["dssGainMin"])+" – "+cr(target["dssGainMax"])))
            rows.append(("Arrival distance",display(target["distanceLs"])+" ls" if target["distanceLs"] is not None else "Unknown"))
        if advisor:
            rows.append(("Other candidates",display(max(0,advisor["eligibleCount"]-min(3,len(advisor["targets"]))))))
    elif panel=="surveyor_body":
        bodies=detail.get("bodies",[])
        for body in bodies[:4]:
            rows.append((body["name"] or "Body "+body["bodyId"],cr(body["currentValue"])))
            rows.append((body["planetClass"] or body["starType"] or "Unknown class",
                "Mapped" if body["personallyMapped"] else "Scanned" if body["personallyScanned"] else "Unconfirmed"))
        if detail:
            rows.append(("Other body rows",display(detail["bodyCountTruncated"]+max(0,len(bodies)-4))))
    elif panel=="surveyor_bio":
        bio=mapping(detail.get("exobiology"))
        rows.append(("Completed base estimate",cr(bio.get("currentSystemCompletedEstimate"))))
        for body in bio.get("biologicalBodies",[])[:3]:
            rows.append((body["bodyName"] or "Body "+body["bodyId"],display(body["signals"])+" signals"))
            for sample in body["sampledSpecies"][:2]:
                rows.append((sample["species"] or sample["speciesId"],str(sample["samples"])+"/3 · "+cr(sample["estimatedBaseValue"])))
            rows.append(("Other species rows",display(body["speciesTruncated"]+max(0,len(body["sampledSpecies"])-2))))
        if bio:
            rows.append(("Other bio bodies",display(bio["biologicalBodiesTruncated"]+max(0,len(bio["biologicalBodies"])-3))))
    return rows


def render_overlay(app,canvas,panel,scale,view):
    """Use existing panel geometry and drawing primitives, not production data."""
    titles={"surveyor":"MONGREL SURVEYOR","surveyor_dss":"DSS TARGET DIRECTOR",
        "surveyor_body":"BODY INTELLIGENCE","surveyor_bio":"EXOBIOLOGY",
        "surveyor_alert":"EXPLORATION ALERTS","surveyor_log":"DISCOVERY LOG"}
    canvas.delete("all")
    width=round(548*scale)
    y=app._draw_title(canvas,titles[panel],scale,width)
    app._draw_text(canvas,9*scale,y,"STANDALONE DEV · HISTORICAL · READ-ONLY",scale,9,"#56d7ef",True)
    y+=23*scale
    for name,value in compact_rows(panel,view):
        app._draw_text(canvas,9*scale,y,app.clip_line(name,31),scale,10,"#d9edf5")
        app._draw_text(canvas,width-9*scale,y,app.clip_line(value,34),scale,10,"#56d7ef",True,"ne")
        y+=23*scale
    canvas.configure(width=max(40,width),height=max(24,round(y+8*scale)))
