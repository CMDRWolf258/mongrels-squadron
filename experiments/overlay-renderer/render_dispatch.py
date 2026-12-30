"""Per-instrument idle dispatch gate for the GUI-thread immutable display frame.

Correlate only display inputs consumed by each instrument. Survey projections
are shared with the live renderers, after receiver validation. No time sampling,
display validation, freshness, or visibility authority lives here.
Unknown future instruments are always dispatched until explicitly supported.
"""
COMMON=("schema","connected","currentSystem","presentationPanels","presentationPaused")
PANEL_INPUTS={
    "navigation":("navigation","savedNavigation"),
    "surfaceNavigation":("coordinateNavigation","raceGuidance"),
    "miningCompass":("mining","miningNavigation","miningPresentation"),
    "dss":("survey",),
    "cargo":("cargo","logisticsFlight"),
    "explorationSummary":("survey",),"exobiology":("survey",),
    "bodyIntelligence":("survey",),"discoveryAlerts":("survey",),"discoveryLog":("survey",),
    **{key:(key,) for key in ("own","target","targetLoadout","miningIntel","notes","routeItinerary","bounties","carrier","logistics",
        "miningSession","mission","trade","scoutBoard","scoutNearby","localIntel",
        "factionAlerts","orderAlerts")}
}
KNOWN_FRAME_FIELDS=frozenset(COMMON+("activityFocus",)).union(*(frozenset(fields) for fields in PANEL_INPUTS.values()))

SURVEY_INSTRUMENTS=frozenset(("explorationSummary","exobiology","bodyIntelligence","discoveryAlerts","discoveryLog"))
SURVEY_FIELDS=("verifiedSystem","system","historicalOnly")

def _pick(value,keys):
    return {k:value[k] for k in keys if k in value}

def dss_projection(frame):
    """The existing director display projection; exclude independently shown instruments."""
    survey=frame.get("survey")
    if frame.get("connected") is not True or not isinstance(survey,dict):
        return {"schema":1,"connected":False}
    panels=frame.get("presentationPanels",())
    if "survey" in panels:
        survey={k:v for k,v in survey.items() if k not in ("expedition","bodyIntel","discoveries")
                and not (k=="overview" and "explorationSummary" in panels)
                and not (k=="biology" and "exobiology" in panels)}
    if survey.get("director") is not None:
        survey={k:v for k,v in survey.items() if k not in ("overview","biology")}
    return {"schema":1,"connected":True,"survey":survey}

def survey_instrument_projection(frame,kind):
    """Only data for this instrument, including identity and transition evidence."""
    s=frame.get("survey")
    if frame.get("connected") is not True or not isinstance(s,dict):
        return {"schema":1,"connected":False}
    if kind not in SURVEY_INSTRUMENTS:
        raise ValueError("unknown survey instrument")
    result=_pick(s,SURVEY_FIELDS)
    if kind=="explorationSummary":
        if not s.get("overview") and not s.get("expedition"):
            return {"schema":1,"connected":False}
        result.update(_pick(s,("overview",)))
        if "expedition" in s:
            result["expedition"]=_pick(s["expedition"],("active","startedAt","estimate","countedScans","countedMaps"))
    elif kind=="exobiology":
        if not s.get("biology") and not (s.get("expedition") or {}).get("active"):
            return {"schema":1,"connected":False}
        result.update(_pick(s,("biology",)))
        if "expedition" in s:
            result["expedition"]=_pick(s["expedition"],("active","startedAt","exobiology"))
    elif kind=="bodyIntelligence":
        if "bodyIntel" not in s:return {"schema":1,"connected":False}
        result["bodyIntel"]=s["bodyIntel"]
    else:
        if "discoveries" not in s:return {"schema":1,"connected":False}
        discoveries=s["discoveries"]
        if kind=="discoveryAlerts":
            # Keep the entire validated banner, especially phase, identity
            # and timestamp. Log changes must never restart a banner.
            if not discoveries.get("banner"):return {"schema":1,"connected":False}
            result["discoveries"]={"banner":discoveries["banner"]}
        else:
            # The selected log is authoritative even if it is empty.
            # Explicitly exclude banner phase and the short recent list
            # when a full log is provided.
            field="log" if "log" in discoveries else "events"
            result["discoveries"]=_pick(discoveries,(field,"count"))
    return {"schema":1,"connected":True,"survey":result}

def inputs(key,frame):
    fields=PANEL_INPUTS.get(key)
    if fields is None or any(name not in KNOWN_FRAME_FIELDS for name in frame):return None
    # A different window's selection must not invalidate this instrument.
    # Distinguish the explicit unified allowlist from legacy preview frames
    # without an allowlist; DSS's related survey membership is handled by
    # its actual display projection below.
    focus_key={"dss":"survey","miningCompass":"mining"}.get(key,key)
    common=tuple((name in frame,frame.get(name)) for name in COMMON
                 if name!="presentationPanels")
    common+=(("presentationPanels" in frame,focus_key in frame.get("presentationPanels",())),)
    focus=(focus_key in frame.get("activityFocus",()),)
    if key=="dss":return common+(dss_projection(frame),)+focus
    if key in SURVEY_INSTRUMENTS:return common+(survey_instrument_projection(frame,key),)+focus
    return common+tuple((name in frame,frame.get(name)) for name in fields)+focus

def settled(panel):
    # A fit retry clears last; an asynchronous DOM/target-animation callback
    # keeps pending true. Neither may ever be suppressed by this gate.
    if not (panel.loaded and not panel.pending and panel.last is not None
            and not getattr(panel,"alert_pending",False)):
        return False
    # These two panels calculate stable zoom using their live viewport.
    # A resize must still run their tick even if their data is unchanged.
    if getattr(panel,"kind",None)=="exobiology":
        geometry=(panel.view.width(),panel.view.height())
        if min(geometry)>0 and geometry!=panel.bio_fit_geometry:return False
    elif getattr(panel,"director_fit",None) is not None and isinstance(panel.last,dict):
        if (panel.last.get("survey") or {}).get("director") is not None:
            geometry=(panel.view.width(),panel.view.height())
            if min(geometry)>0 and geometry!=panel.director_fit[0]:return False
    return True

class RenderDispatch:
    def __init__(self,*,diagnostic=False):
        self._settled={}
        self._frame=None
        self._tokens={}
        self._diagnostic=diagnostic
        self._counts={}

    def visit(self,key,frame,draw,is_settled):
        # Only the receiver's immutable snapshots can be used here: these
        # tokens retain bounded read-only field references, never raw events.
        if frame is not self._frame:
            self._frame=frame
            self._tokens.clear()
        if key not in self._tokens:
            self._tokens[key]=inputs(key,frame)
        token=self._tokens[key]
        previous=self._settled.get(key)
        if token is not None and is_settled() and (previous is token or previous==token):
            # Drop references to a previous identical panel slice when a new
            # frame has arrived. Subsequent ticks compare identical tokens.
            self._settled[key]=token
            if self._diagnostic:self._count(key,1)
            return False
        self._settled.pop(key,None)
        if self._diagnostic:self._count(key,0)
        draw(frame)
        if token is not None and is_settled():
            self._settled[key]=token
        return True

    def _count(self,key,index):
        row=self._counts.setdefault(key,[0,0])
        row[index]+=1

    def summary(self):
        return {key:{"dispatched":row[0],"skipped":row[1]} for key,row in self._counts.items()}
