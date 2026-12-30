"""Native on-foot Mission placement, display-only and profile isolated."""
import json,time
from qt_live_mining import MiningPanel

OUTCOMES={"MissionCompleted":"Completed","MissionFailed":"Failed","MissionAbandoned":"Abandoned"}
def foot_missions_html(root):
    html=(root/"experiments/overlay-renderer/onfoot-missions.html").read_text(encoding="utf-8")
    start=html.index("window.footMissionFixture=");end=html.index("</script>",start)
    return (html[:start]+"renderFootMissions({connected:false});\n"+html[end:]).replace(
        '<div class="preview">SYNTHETIC PREVIEW</div>', "")

def projection(frame):
    data=frame.get("mission")
    if frame.get("connected") is True and isinstance(data,dict) and data.get("mode")=="FOOT":
        return {"schema":1,"connected":True,"mission":data}
    return {"schema":1,"connected":False}

def display_rows(rows):
    result=[]
    for r in rows:
        dest=" · ".join(v for v in (r.get("destinationSettlement") or r.get("destinationStation"),r.get("destinationSystem")) if v) or "Destination unverified"
        deadline=("Deadline passed · outcome unconfirmed" if r["deadlinePassed"] else f"Due in {r['minutesRemaining']:,} min") if "expiry" in r else "Deadline unknown"
        details=[]
        if r.get("target"):details.append("Target: "+r["target"])
        if r.get("targetType"):details.append("Type: "+r["targetType"])
        if "targetCount" in r:details.append(f"Targets required: {r['targetCount']:,}")
        if "delivery" in r:details.append(f"Depot delivery: {r['delivery']['delivered']:,} / {r['delivery']['required']:,}")
        if "taggedCarried" in r:details.append(f"{r['taggedCarried']:,} mission-tagged carried")
        result.append([r["name"],dest,"CURRENT SYSTEM" if r["local"] else "",deadline,details or ["Objective progress unverified"]])
    return result

def foot_mission_scope(frame):
    data=projection(frame).get("mission")
    return (frame.get("currentSystem"),data["state"]) if data else None

class FootMissionPanel(MiningPanel):
    kind="mission"
    title="Mongrel HUD | On-foot Mission Intelligence"
    template=staticmethod(foot_missions_html)

    def on_load(self,ok):
        if not ok:self.shutdown("foot_missions_page_load_failed",True);return
        self.loaded=True;self.page.setVisible(True)
        self.report(event="mission_ready",visible=self.widget.isVisible())

    def tick(self,frame):
        if not self.loaded:return
        projected=projection(frame);data=projected.get("mission")
        scope=foot_mission_scope(frame)
        self.begin_presentation(frame,self.kind,scope!=self.body,strict=True)
        if self.pending:
            if time.monotonic()-self.started>2:self.shutdown("foot_missions_render_timeout",True)
            return
        signature=(projected,scope)
        if signature==self.last:return
        self.pending,self.started=True,time.monotonic()
        self.page.setVisible(True)
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False)
        def done(raw):
            self.pending=False
            if self.box.closed:self.hide();return
            try:
                observed=json.loads(raw)
                state=data["state"] if data else "OFFLINE";ready=state=="OBSERVED"
                rows=display_rows(data["rows"]) if ready else []
                shown=observed["rows"];omitted=observed["omitted"]
                outcome=data.get("latestOutcome") if ready else None
                expected_omitted=(data["rowsOmitted"] if ready else 0)+len(rows)-len(shown)
                if (not isinstance(shown,list) or len(shown)>len(rows) or shown!=rows[:len(shown)]
                        or type(omitted) is not int or omitted!=expected_omitted
                        or observed["omissionText"]!=(f"+ {omitted:,} more identified mission"+("" if omitted==1 else "s") if omitted else "")
                        or observed["mode"]!="FOOT" or observed["title"]!="ON-FOOT MISSIONS" or observed["state"]!=state
                        or observed["total"]!=(data["activeCount"] if ready else None)
                        or observed["other"]!=(f"{data['otherCount']:,} other / unclassified active" if ready else "")
                        or observed["coverage"]!=(("Full observed journal board" if data["fullBoard"] else "Partial journal coverage") if ready else "")
                        or observed["outcome"]!=(OUTCOMES[outcome["outcome"]]+": "+outcome["name"] if outcome else "")
                        or type(observed["fits"]) is not bool):
                    raise ValueError("foot_mission_render_mismatch")
            except (ValueError,TypeError,KeyError,AttributeError):
                self.shutdown("foot_missions_invalid_render",True);return
            latest=self.box.current()
            same=projection(latest)==projected and latest.get("currentSystem")==frame.get("currentSystem")
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=signature if same and before<=.5 else None
                return
            self.last=signature if same else None
            self.finish_presentation(self.kind,same,scope,same_scope=scope is not None and foot_mission_scope(latest)==scope)
            self.report(event="mission_frame",visible=self.widget.isVisible(),mode="FOOT",state=state,
                        total=observed["total"],rows=shown,omitted=omitted,outcome=observed["outcome"])
        self.page.runJavaScript("renderFootMissions(JSON.parse("+json.dumps(raw)+"))",0,done)
