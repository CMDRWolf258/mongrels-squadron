"""Per-instrument idle dispatch gate for the GUI-thread immutable display frame.

Correlate only display inputs consumed by each instrument. No data conversion,
time sampling, display validation, freshness, or visibility authority lives here.
Unknown future instruments are always dispatched until explicitly supported.
"""
COMMON=("schema","connected","currentSystem","presentationPanels")
PANEL_INPUTS={
    "navigation":("navigation","savedNavigation"),
    "miningCompass":("mining","miningNavigation","miningPresentation"),
    "dss":("survey",),
    "explorationSummary":("survey",),"exobiology":("survey",),
    "bodyIntelligence":("survey",),"discoveryAlerts":("survey",),"discoveryLog":("survey",),
    **{key:(key,) for key in ("own","target","targetLoadout","miningIntel","notes","routeItinerary","bounties","carrier","logistics","cargo",
        "miningSession","mission","trade","scoutBoard","scoutNearby","localIntel",
        "factionAlerts","orderAlerts")}
}
KNOWN_FRAME_FIELDS=frozenset(COMMON+("activityFocus",)).union(*(frozenset(fields) for fields in PANEL_INPUTS.values()))

def inputs(key,frame):
    fields=PANEL_INPUTS.get(key)
    if fields is None or any(name not in KNOWN_FRAME_FIELDS for name in frame):return None
    # The entire presentation list is deliberate: DSS also uses the presence
    # of independent exploration/exobiology instruments to adjust its content.
    focus_key={"dss":"survey","miningCompass":"mining"}.get(key,key)
    return tuple((name in frame,frame.get(name)) for name in COMMON+fields)+(focus_key in frame.get("activityFocus",()),)

def settled(panel):
    # A fit retry clears last; an asynchronous DOM/target-animation callback
    # keeps pending true. Neither may ever be suppressed by this gate.
    return panel.loaded and not panel.pending and panel.last is not None and not getattr(panel,"alert_pending",False)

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
