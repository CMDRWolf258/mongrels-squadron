"""Output-only compact instruments, verified through actual displayed DOM."""
import json
import re
import textwrap
import time
from qt_live_mining import MiningPanel

SECTIONS={"miningIntel":"Mining intel preview","notes":"Notes preview","routeItinerary":"Route itinerary preview"}

def utility_html(root,key):
    html=(root/"experiments/overlay-renderer/utility-instruments.html").read_text(encoding="utf-8")
    html=re.sub(r'<section\b[^>]*\baria-label="([^"]+)"[^>]*>',lambda m:m[0] if m[1]==SECTIONS[key] else m[0][:-1]+" hidden>",html)
    start=html.index("/* UTILITY_FIXTURES */")
    end=html.index("</script>",start)
    return (html[:start]+f"renderUtility({json.dumps(key)},{json.dumps(display_model(key,None))});\n"+html[end:]).replace('<div class="preview">SYNTHETIC PREVIEW</div>',"")

def display_model(key,data,current_system=None):
    model={"status":"STANDBY","subject":"","summary":"","cue":"","rows":[],"omitted":0,
           "unit":{"miningIntel":"deposits","notes":"lines","routeItinerary":"stops"}[key]}
    if key=="notes":
        model["status"]="LOCAL"
        if not isinstance(data,str) or not data.strip():
            model["summary"]="No saved notes."
            return model
        lines=[]
        for line in data.split("\n"):
            lines.extend(textwrap.wrap(line,100,replace_whitespace=False,drop_whitespace=False) or [""])
        model["rows"]=[[line,"","","note"] for line in lines[:24]]
        model["omitted"]=max(0,len(lines)-24)
        return model
    if not isinstance(data,dict):
        model["summary"]="Select a mining location on the current body." if key=="miningIntel" else "Awaiting a verified active flight plan."
        return model
    if key=="miningIntel":
        rows=data["rows"];signal=data.get("signal")
        model["subject"]=data["body"]
        if signal is None:model["summary"]="Select a mining location.";return model
        model["summary"]=f"Signal #{signal} · {data['total']} saved deposit"+("s" if data["total"]!=1 else "")
        model["status"]="NEAREST FIRST" if rows and all("distance" in r for r in rows) else "POSITION UNAVAILABLE" if rows else "NO DEPOSITS"
        # Prioritize an explicitly selected target beyond the nearest five.
        if len(rows)==6:rows=[rows[-1],*rows[:-1]]
        for r in rows:
            d=r.get("distance")
            distance="—" if d is None else f"{d:,.0f} m" if d<1000 else f"{d/1000:,.1f} km"
            details=[]
            if "rigs" in r:details.append(f"{r['rigs']} rigs")
            if r["selected"]:details.append("TARGET · OUTSIDE NEAREST FIVE" if len(rows)==6 and r is rows[0] else "TARGET")
            if r["preferred"]:details.append("PREFERRED")
            if r.get("note"):details.append(r["note"])
            model["rows"].append([r["commodity"],distance," · ".join(details),"selected" if r["selected"] else ""])
        model["omitted"]=data["total"]-len(rows)
        return model
    exact=data["routeType"]=="galaxy_exact_jumps"
    model["status"]="GALAXY ROUTE" if exact else "NEUTRON ROUTE"
    model["subject"]="Destination: "+data["destination"]
    count=data["remaining"]
    model["summary"]=f"{count} "+("jump" if count==1 else "jumps" if exact else "waypoints")+" ahead" if exact else f"{count} replot waypoint"+("s" if count!=1 else "")+" ahead"
    f=data.get("nextFuel")
    if data["refuelPending"]:model["cue"]="REFUEL NOW · HOLD ROUTE"
    elif data.get("arrival"):
        title={"destination":"DESTINATION REACHED","neutron":"NEUTRON WAYPOINT REACHED","fuel":"FUEL STOP REACHED","waypoint":"WAYPOINT REACHED"}[data["arrival"]]
        model["cue"]=title+(" · "+current_system if current_system else "")
    if exact:
        if f:model["summary"]+=f" · Fuel stop in {f['ahead']} jump"+("s" if f["ahead"]!=1 else "")+": "+f["system"]
        elif not data["refuelPending"]:model["summary"]+=" · No further planned fuel stop"
    else:model["summary"]+=" · Exact fuel-stop planning unavailable"
    if not count:model["status"]="ARRIVED"
    for i,r in enumerate(data["rows"]):
        label="FUEL STOP" if r["fuelStop"] else "NEUTRON" if r["neutron"] else "NEXT" if not i else ""
        tone="fuel" if r["fuelStop"] else "neutron" if r["neutron"] else "selected" if not i else ""
        model["rows"].append([f"{r['index']:02d} · {r['system']}",label,"NEXT" if not i and label!="NEXT" else "",tone])
    model["omitted"]=count-len(data["rows"])
    return model

class UtilityPanel(MiningPanel):
    def on_load(self,ok):
        if not ok:self.shutdown(self.kind+"_page_load_failed",True);return
        self.loaded=True
        self.page.setVisible(True)
        self.report(event=self.kind+"_ready",visible=self.widget.isVisible())

    def allowed(self,frame,key):
        if key=="notes":return key in frame.get("presentationPanels",()) and isinstance(frame.get(key),str)
        return super().allowed(frame,key)

    def scope(self,frame):
        data=frame.get(self.kind)
        if self.kind=="notes":return "local notes" if isinstance(data,str) and data.strip() else None
        if not isinstance(data,dict):return None
        if self.kind=="miningIntel":return (frame.get("currentSystem"),data["body"],data.get("signal")) if data.get("signal") is not None else None
        return (data["destination"],data["routeType"]) if data else None

    def model(self,frame):
        data=frame.get(self.kind) if self.allowed(frame,self.kind) else None
        return display_model(self.kind,data,frame.get("currentSystem") if self.kind=="routeItinerary" else None)

    def tick(self,frame):
        if not self.loaded:return
        scope=self.scope(frame) if self.allowed(frame,self.kind) else None
        model=self.model(frame)
        self.begin_presentation(frame,self.kind,scope!=self.body,strict=True)
        if self.pending:
            if time.monotonic()-self.started>2:self.shutdown(self.kind+"_render_timeout",True)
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
                omitted=observed["omitted"]-model["omitted"]
                if (type(observed["omitted"]) is not int or not 0<=omitted<=len(model["rows"])
                        or any(observed[k]!=model[k] for k in ("status","subject","summary","cue"))
                        or observed["rows"]!=model["rows"][:len(model["rows"])-omitted]
                        or type(observed["fits"]) is not bool):raise ValueError("utility_render_mismatch")
            except (ValueError,TypeError,KeyError):
                self.shutdown(self.kind+"_invalid_render",True);return
            latest=self.box.current()
            same=self.model(latest)==model
            before=self.view.zoomFactor()
            if not self.fit_frame(observed):
                self.last=model if same and before<=.5 else None
                return
            self.last=model if same else None
            # Moving a few metres updates distances faster than Chromium may
            # acknowledge a frame. A valid same-body/site render is still safe
            # to show; do not repeatedly dim the intel on each position update.
            same_site=(self.kind=="miningIntel" and scope is not None
                       and self.allowed(latest,self.kind) and self.scope(latest)==scope)
            self.finish_presentation(self.kind,same or same_site,scope)
            # Do not emit personal note text or local deposit labels in logs.
            self.report(event=self.kind+"_frame",state=model["status"],visible=self.widget.isVisible(),rowCount=len(observed["rows"]),omitted=observed["omitted"])
        self.page.runJavaScript("renderUtility("+json.dumps(self.kind)+",JSON.parse("+json.dumps(raw)+"))",0,done)

class MiningIntelPanel(UtilityPanel):
    kind="miningIntel"
    title="Mongrel HUD | Advanced Mining Intel"
    template=staticmethod(lambda root:utility_html(root,"miningIntel"))

class NotesPanel(UtilityPanel):
    kind="notes"
    title="Mongrel HUD | Advanced Notes"
    template=staticmethod(lambda root:utility_html(root,"notes"))

class RouteItineraryPanel(UtilityPanel):
    kind="routeItinerary"
    title="Mongrel HUD | Advanced Route Itinerary"
    template=staticmethod(lambda root:utility_html(root,"routeItinerary"))
