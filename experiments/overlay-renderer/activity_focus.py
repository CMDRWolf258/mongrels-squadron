"""Conservative presentation-only focus; never authorizes or changes panel data."""
from datetime import datetime,timezone
from cargo_mining_frame import cargo_mining_frame
from combat_frame import combat_frame
from survey_frame import observed_time

# Only these passive instruments can be dimmed with verified context.
DIMMABLE=("survey","explorationSummary","exobiology","bodyIntelligence",
          "discoveryLog","miningSession","bounties","cargo","target","targetLoadout","logistics")
DIM_FACTOR=.42
STABLE_SECONDS=2.0

def mapping(value):
    return value if isinstance(value,dict) else {}

def recent(stamp,now,seconds):
    when=observed_time(stamp)
    return when is not None and 0<=(now-when).total_seconds()<=seconds

def candidates(frame,snapshot,modes,age,now=None):
    if frame.get("connected") is not True or snapshot.get("source")!="standalone-scout-hud-compatibility":
        return ()
    allowed=frame.get("presentationPanels",())
    selected={k for k in DIMMABLE if k in allowed and modes.get("dss" if k=="survey" else k)=="intelligent"}
    if not selected: return ()
    now=now or datetime.now(timezone.utc)
    status=mapping(snapshot.get("status"))
    fresh_status=status.get("association")=="current_journal_session" and recent(status.get("timestamp"),now,30)
    # Independent of which related instruments the operator has selected.
    session=mapping(frame.get("miningSession"))
    if not session:
        session=mapping(cargo_mining_frame(snapshot,connected=True,age=age,now=now).get("miningSession"))
    mining=session.get("status")=="active" and recent(mapping(snapshot.get("miningSession")).get("lastAt"),now,120)
    target=mapping(frame.get("target"))
    if not target:
        target=mapping(combat_frame(snapshot,connected=True,age=age,now=now).get("target"))
    danger=fresh_status and status.get("inDanger") is True
    survey=mapping(frame.get("survey"))
    biology=mapping(survey.get("biology"))
    body=mapping(survey.get("bodyIntel"))
    expedition=mapping(survey.get("expedition"))
    focused=body.get("focus") in ("surface","destination") or biology.get("focus") in ("surface","destination")
    bio_work=biology.get("samples") in (1,2) or (biology.get("focus") in ("surface","destination") and bool(biology.get("signals")))
    surface=fresh_status and status.get("onFootOnPlanet") is True
    travel=(fresh_status and status.get("supercruise") is True and mapping(frame.get("navigation")).get("active") is True
            and not (focused or mining or danger or target or surface))
    # A targeted ship is not proof of combat. Mining equipment deployment
    # also is not combat. Only danger is positive tactical evidence.
    unrelated=mining or danger or travel
    dim=set()
    if session.get("status")=="ended": dim.add("miningSession")
    if fresh_status and not danger and not target and (mining or travel or surface):
        dim.update(("target","targetLoadout","bounties"))
    if survey.get("historicalOnly") is True or (unrelated and not focused and not expedition.get("active")):
        dim.update(("survey","explorationSummary","discoveryLog"))
    if not bio_work and (survey.get("historicalOnly") is True or (unrelated and not focused and not surface)):
        dim.add("exobiology")
    if not focused and (survey.get("historicalOnly") is True or unrelated):
        dim.add("bodyIntelligence")
    cargo=mapping(frame.get("cargo"))
    logistics=mapping(snapshot.get("colonization"))
    if (cargo.get("used")==0 and cargo.get("partial") is not True and recent(cargo.get("updatedAt"),now,120)
            and "missionNeeds" in cargo and not cargo.get("missionNeeds") and not mining
            and not logistics.get("enabled") and (danger or surface)):
        dim.add("cargo")
    # A completed project is passive, but a report error, pending delivery,
    # unknown remaining quantity or active construction never is.
    delivery=mapping(frame.get("logistics"))
    if (delivery.get("state")=="CURRENT" and delivery.get("remaining")==0
            and delivery.get("construction") is False and not delivery.get("rows")):
        dim.add("logistics")
    return tuple(k for k in DIMMABLE if k in selected and k in dim)

class FocusLatch:
    """Require continuous evidence before dimming; restore immediately."""
    def __init__(self):
        self.scope=None
        self.since={}
    def update(self,keys,scope,clock):
        if scope!=self.scope:
            self.scope=scope
            self.since.clear()
        self.since={k:self.since.get(k,clock) for k in keys}
        return [k for k in DIMMABLE if k in self.since and clock-self.since[k]>=STABLE_SECONDS]

def opacity(frame,key,base):
    return base*DIM_FACTOR if (frame.get("connected") is True and key in DIMMABLE
            and key in frame.get("presentationPanels",()) and key in frame.get("activityFocus",())) else base
