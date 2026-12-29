"""Conservative presentation-only focus; never authorizes or changes panel data."""
from datetime import datetime,timezone
from cargo_mining_frame import cargo_mining_frame
from frame_contract import fresh
from survey_frame import observed_time

# Only these passive instruments can be dimmed with verified context.
DIMMABLE=("survey","explorationSummary","exobiology","bodyIntelligence",
          "discoveryLog","miningSession","bounties","cargo","target","targetLoadout","logistics")
DIM_FACTOR=.42
STABLE_SECONDS=2.0
MAX_SAMPLE_GAP=1.5
STUDIO_DIMMABLE=frozenset("dss" if k=="survey" else k for k in DIMMABLE)

def mapping(value):
    return value if isinstance(value,dict) else {}

def recent(stamp,now,seconds):
    when=observed_time(stamp)
    return when is not None and 0<=(now-when).total_seconds()<=seconds

def candidates(frame,snapshot,modes,age,now=None):
    if not fresh(frame.get("connected"),age) or snapshot.get("source")!="standalone-scout-hud-compatibility":
        return ()
    allowed=frame.get("presentationPanels",())
    selected={k for k in DIMMABLE if k in allowed and modes.get("dss" if k=="survey" else k)=="intelligent"}
    if not selected: return ()
    now=now or datetime.now(timezone.utc)
    status=mapping(snapshot.get("status"))
    system=mapping(snapshot.get("system"))
    fresh_status=(status.get("association")=="current_journal_session"
                  and system.get("address") is not None
                  and status.get("systemAddress")==system["address"]
                  and recent(status.get("timestamp"),now,30))
    # Independent of which related instruments the operator has selected.
    session=mapping(frame.get("miningSession"))
    if not session:
        session=mapping(cargo_mining_frame(snapshot,connected=True,age=age,now=now).get("miningSession"))
    mining=session.get("status")=="active" and recent(mapping(snapshot.get("miningSession")).get("lastAt"),now,120)
    # A failed/expired projection is not proof that the pilot cleared a
    # target. Protect any reported target; require a supported observation.
    capabilities=snapshot.get("supportedCapabilities")
    no_target=(isinstance(capabilities,list) and "combatTarget" in capabilities
               and "target" in snapshot and snapshot["target"] is None
               and not frame.get("target"))
    danger=fresh_status and status.get("inDanger") is True
    quiet=fresh_status and status.get("inDanger") is False
    survey=mapping(frame.get("survey"))
    biology=mapping(survey.get("biology"))
    body=mapping(survey.get("bodyIntel"))
    expedition=mapping(survey.get("expedition"))
    fss=(fresh_status and status.get("supercruise") is True
         and type(status.get("guiFocus")) is int and status["guiFocus"]==9)
    # A currently observed FSS session is active exploration, even with a
    # plotted flight route. Prevent travel dimming between individual scans.
    focused=fss or body.get("focus") in ("surface","destination") or biology.get("focus") in ("surface","destination")
    bio_work=biology.get("samples") in (1,2) or (biology.get("focus") in ("surface","destination") and bool(biology.get("signals")))
    # Surface work may be exploration OR mining. Do not treat being
    # landed, in an SRV, or on foot as evidence against exploration.
    surface=fresh_status and any(status.get(k) is True for k in ("landed","inSrv","onFootOnPlanet"))
    docked=fresh_status and any(status.get(k) is True for k in ("docked","onFootInStation","onFootInHangar","onFootSocialSpace"))
    cruise=fresh_status and status.get("supercruise") is True
    docking=mapping(snapshot.get("docking"))
    approaching=(quiet and not (surface or cruise or docked)
                 and docking.get("status") in ("requested","granted")
                 and recent(docking.get("timestamp"),now,45))
    # Contradictory location flags do not qualify as a passive activity.
    consistent=sum(bool(x) for x in (surface,docked,cruise))<=1
    idle_context=quiet and consistent and (mining or cruise or surface or docked or approaching)
    travel=(quiet and consistent and cruise and mapping(frame.get("navigation")).get("active") is True
            and not (focused or bio_work or mining or not no_target))
    station_work=quiet and consistent and (docked or approaching) and not surface
    # A target or mining equipment is not evidence of combat. Only the
    # positively observed danger flag qualifies as tactical evidence.
    unrelated=(quiet and consistent and mining) or danger or travel or station_work
    dim=set()
    if session.get("status")=="ended": dim.add("miningSession")
    if idle_context and no_target:
        dim.update(("target","bounties"))
        if mapping(frame.get("targetLoadout")).get("mode") not in ("AX","FOOT"):dim.add("targetLoadout")
    if survey.get("historicalOnly") is True or (unrelated and not focused and not bio_work and not expedition.get("active") and not surface):
        dim.update(("survey","explorationSummary","discoveryLog"))
    if not bio_work and (survey.get("historicalOnly") is True or (unrelated and not focused and not surface and not expedition.get("active"))):
        dim.add("exobiology")
    if not focused and not bio_work and (survey.get("historicalOnly") is True or (unrelated and not surface and not expedition.get("active"))):
        dim.add("bodyIntelligence")
    cargo=mapping(frame.get("cargo"))
    logistics=mapping(snapshot.get("colonization"))
    if (cargo.get("used")==0 and cargo.get("partial") is not True and recent(cargo.get("updatedAt"),now,120)
            and "missionNeeds" in cargo and not cargo.get("missionNeeds") and not mining
            and not logistics.get("enabled") and not frame.get("logisticsFlight") and (danger or surface)):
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
        self.reset()
    def reset(self):
        self.scope=None
        self.clock=None
        self.since={}
    def update(self,keys,scope,clock):
        if scope is None:
            self.reset()
            return []
        if (scope!=self.scope or self.clock is None
                or not 0<=clock-self.clock<=MAX_SAMPLE_GAP):
            self.since.clear()
        self.scope=scope
        self.clock=clock
        self.since={k:self.since.get(k,clock) for k in keys}
        return [k for k in DIMMABLE if k in self.since and clock-self.since[k]>=STABLE_SECONDS]

def opacity(frame,key,base):
    return base*DIM_FACTOR if (frame.get("connected") is True and key in DIMMABLE
            and key in frame.get("presentationPanels",()) and key in frame.get("activityFocus",())) else base
