"""Bounded local frame channel for the experimental overlay renderer.

No network, credentials, commands or production integration. The producer
passes projected display frames only; the receiver revalidates the shape.
One latest frame, no unbounded queue, no replay after feed expiry.
"""
import json
import math
import re
from threading import Lock
import time
from frame_contract import navigation_frame, mapping, label
from race_guidance_frame import sanitize_race_guidance
from mining_frame import number, CENTRAL_SYSTEM, sanitize_mining_navigation
from commodity_labels import commodity_display
from survey_frame import sanitize_survey
from combat_frame import sanitize_own, sanitize_target, sanitize_bounties,sanitize_loadout
from carrier_frame import sanitize_carrier
from logistics_frame import sanitize_logistics
from logistics_flight_frame import sanitize_flight
from cargo_mining_frame import sanitize_cargo, sanitize_session
from operations_frame import sanitize_mission, sanitize_trade
from scout_intel_frame import sanitize_board, sanitize_local
from alerts_frame import sanitize_alerts
from utility_frame import sanitize_mining_intel,sanitize_itinerary,sanitize_notes

MAX_BYTES=16384
UNIFIED_MAX_BYTES=65536

def checked_limit(limit):
    if limit not in (MAX_BYTES,UNIFIED_MAX_BYTES): raise ValueError('unsupported_frame_limit')
    return limit

MAX_AGE=5.0
OFFLINE={"schema":1,"connected":False,"currentSystem":None}
# Display-only transient marker; never carries telemetry or authority.
PAUSED={**OFFLINE,"presentationPaused":True}
PAUSE_AGE=5.0
PASSIVE_PAUSE_FIELDS=("own","survey","cargo","miningSession","carrier","logistics","mission","trade","scoutBoard","scoutNearby","localIntel","bounties","miningIntel","notes","activityFocus")
PASSIVE_PAUSE_PANELS=frozenset(PASSIVE_PAUSE_FIELDS+("explorationSummary","exobiology","bodyIntelligence","discoveryLog","survey"))


def sanitize_coordinate_navigation(value, frame):
    if not frame["connected"] or not isinstance(value,dict):
        return None
    name, system, body = (label(value.get(k)) for k in ("name","system","body"))
    identity, state = value.get("id"), value.get("state")
    if (not name or not system or not body or system != frame.get("currentSystem")
            or not body.casefold().startswith((system+" ").casefold())
            or not isinstance(identity,str) or not re.fullmatch(r"[0-9a-f]{32}",identity)
            or state not in ("active","held","arrived")):
        return None
    distance=number(value.get("distance"),0,math.pi*1e10)
    bearing=number(value.get("bearing"),0,360)
    relative=number(value.get("relative"),-180,180) if bearing is not None else None
    if state=="arrived":
        if distance is None: return None
        bearing=relative=None
    return dict(id=identity,name=name,system=system,body=body,state=state,
                distance=distance,bearing=bearing,relative=relative)


def sanitize(frame):
    if not isinstance(frame,dict) or type(frame.get("schema")) is not int or frame["schema"]!=1:
        raise ValueError("invalid_frame_schema")
    if type(frame.get("connected")) is not bool:
        raise ValueError("invalid_connection")
    if frame==PAUSED: return dict(PAUSED)
    nav=frame.get("navigation")
    if isinstance(nav,dict):
        nav={**nav,"currentSystem":frame.get("currentSystem")}
    state={"system":{"name":frame.get("currentSystem")},"navigation":nav,
           "savedNavigation":frame.get("savedNavigation")}
    result = navigation_frame(state,connected=frame["connected"],age=0)
    if "presentationPanels" not in frame or (isinstance(frame["presentationPanels"],list) and "surfaceNavigation" in frame["presentationPanels"]):
        coordinates=sanitize_coordinate_navigation(frame.get("coordinateNavigation"),result)
        if coordinates is not None: result["coordinateNavigation"]=coordinates
        # Race guidance is permitted only for an explicitly selected surface panel.
        if isinstance(frame.get("presentationPanels"),list) and "surfaceNavigation" in frame["presentationPanels"]:
            race=sanitize_race_guidance(frame.get("raceGuidance"),result)
            if race is not None:result["raceGuidance"]=race
    mining = sanitize_mining(frame.get("mining"), result)
    if mining is not None:
        result["mining"] = mining
    intent=sanitize_mining_navigation(frame.get("miningNavigation"),result["connected"])
    if intent is not None: result["miningNavigation"]=intent
    survey = sanitize_survey(frame.get("survey"),result)
    if survey is not None:
        result["survey"] = survey
    own = sanitize_own(frame.get("own"),result["connected"])
    target = sanitize_target(frame.get("target"),result["connected"])
    if own is not None:
        result["own"] = own
    if target is not None:
        result["target"] = target
    loadout=sanitize_loadout(frame.get("targetLoadout"),result["connected"])
    if loadout is not None: result["targetLoadout"]=loadout
    bounties=sanitize_bounties(frame.get("bounties"),result["connected"])
    if bounties is not None: result["bounties"]=bounties
    carrier = sanitize_carrier(frame.get("carrier"),result["connected"])
    if carrier is not None:
        result["carrier"] = carrier
    logistics = sanitize_logistics(frame.get("logistics"),result["connected"])
    if logistics is not None:
        result["logistics"] = logistics
    flight = sanitize_flight(frame.get("logisticsFlight"),result["connected"])
    if flight is not None: result["logisticsFlight"]=flight
    cargo = sanitize_cargo(frame.get("cargo"),result["connected"])
    session = sanitize_session(frame.get("miningSession"),result["connected"])
    if cargo is not None:
        result["cargo"] = cargo
    if session is not None:
        result["miningSession"] = session
    mission = sanitize_mission(frame.get("mission"),result["connected"])
    trade = sanitize_trade(frame.get("trade"),result["connected"])
    if mission is not None:
        result["mission"] = mission
    if trade is not None:
        result["trade"] = trade
    board = sanitize_board(frame.get("scoutBoard"),result["connected"])
    nearby = sanitize_board(frame.get("scoutNearby"),result["connected"],True)
    intel = sanitize_local(frame.get("localIntel"),result)
    for key,value in (("scoutBoard",board),("scoutNearby",nearby),("localIntel",intel)):
        if value is not None: result[key]=value
    for kind,key in (("faction","factionAlerts"),("orders","orderAlerts")):
        value=sanitize_alerts(frame.get(key),result["connected"],kind)
        if value is not None: result[key]=value
    rank=sanitize_mining_intel(frame.get("miningIntel"),result)
    if rank is not None:result["miningIntel"]=rank
    itinerary=sanitize_itinerary(frame.get("routeItinerary"),result)
    if itinerary is not None:result["routeItinerary"]=itinerary
    # Notes are local and only cross the pipe with explicit panel permission.
    permission=frame.get("presentationPanels")
    if isinstance(permission,list) and "notes" in permission:
        notes=sanitize_notes(frame.get("notes"))
        if notes is not None:result["notes"]=notes
    # Optional rendering permission is independent of data presence. Older
    # preview clients omit it and retain their existing hide-on-idle behavior.
    allowed=frame.get("presentationPanels")
    if result["connected"] and isinstance(allowed,list):
        keys=("navigation","surfaceNavigation","mining","survey","own","target","carrier","logistics","cargo",
              "miningSession","mission","trade","scoutBoard","scoutNearby","localIntel",
              "factionAlerts","orderAlerts","bounties","explorationSummary","exobiology","bodyIntelligence","discoveryAlerts","discoveryLog","targetLoadout","miningIntel","routeItinerary","notes")
        result["presentationPanels"]=[k for k in keys if k in allowed]
        if "mining" in result["presentationPanels"]:
            mode=frame.get("miningPresentation")
            if mode=="standby":
                result.pop("mining",None)
                result.pop("miningNavigation",None)
                result["miningPresentation"]="standby"
            elif mode in ("waiting","active"):
                m=result.get("mining") or {}
                has_target=bool(intent or any(isinstance(m.get(k),dict) for k in ("center","deposit")))
                has_fix=any(bool((m.get(k) or {}).get("nav")) for k in ("center","deposit"))
                if has_target:
                    result["miningPresentation"]="active" if has_fix else "waiting"
                else:
                    result.pop("mining",None)
                    result["miningPresentation"]="standby"
    if not result["connected"] and "notes" in result:result["presentationPanels"]=["notes"]
    from activity_focus import DIMMABLE
    focus=frame.get("activityFocus")
    if isinstance(focus,list) and result.get("presentationPanels"):
        clean=[k for k in DIMMABLE if k in focus and k in result["presentationPanels"]]
        if clean: result["activityFocus"]=clean
    if "miningPresentation" in frame and "mining" not in result.get("presentationPanels",()):
        result.pop("mining",None)
        result.pop("miningNavigation",None)
    return result

def sanitize_mining(value, frame):
    """Receiver-side display allowlist; source must verify actual body IDs.
    
    Reject contradictory system/body and mode, never expose source records.
    Missing mining does not invalidate a legitimate navigation frame.
    """
    value = mapping(value)
    system = label(frame.get("currentSystem"))
    body = label(value.get("body"))
    if (frame.get("connected") is not True or value.get("verifiedBody") is not True
            or not system or not body or not body.casefold().startswith((system+" ").casefold())
            or type(value.get("localOnly")) is not bool
            or value["localOnly"] != (system.casefold() != CENTRAL_SYSTEM.casefold())):
        return None
    result = {"verifiedBody":True,"body":body,"localOnly":value["localOnly"]}
    signal = value.get("signal")
    if type(signal) is not int or not 1 <= signal <= 1000000:
        return result
    result["signal"] = signal
    for kind in ("center","deposit"):
        target = value.get(kind)
        if not isinstance(target,dict):
            continue
        clean = {}
        token=target.get("motionScope")
        if isinstance(token,str) and re.fullmatch(r"[a-f0-9]{16}",token):
            clean["motionScope"]=token
        if kind == "deposit" and (commodity:=commodity_display(target.get("commodity"))):
            clean["commodity"] = commodity
        nav = mapping(target.get("nav"))
        values = {}
        distance = number(nav.get("distance"),0,1e10)
        bearing = number(nav.get("bearing"),0,360)
        relative = number(nav.get("relative"),-180,180)
        if distance is not None:
            values["distance"] = distance
        if bearing is not None and bearing < 360:
            values["bearing"] = bearing
            if relative is not None:
                values["relative"] = relative
        if values:
            clean["nav"] = values
        result[kind] = clean
    return result

def encode(frame,limit=MAX_BYTES):
    limit=checked_limit(limit)
    projected=sanitize(frame)
    raw=json.dumps(projected,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    if len(raw)>limit and "logisticsFlight" in projected:
        # Optional new advisory must never displace existing independent instruments.
        projected.pop("logisticsFlight")
        raw=json.dumps(projected,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    if len(raw)>limit:
        raise ValueError("frame_too_large")
    return raw+b"\n"

# The normal fast path remains identical. On a producer-side bad optional
# group/size overflow, rebuild a bounded frame from independent groups.
# The receiver still uses strict decode; no relaxation for malformed wire.
RESILIENT_GROUPS=(
    ("navigation","savedNavigation","routeItinerary"),
    ("own",),("target",),("targetLoadout",),
    ("coordinateNavigation","raceGuidance"),("survey",),
    ("mining","miningNavigation","miningPresentation"),
    ("cargo",),("miningSession",),("carrier",),("logistics",),
    ("mission",),("trade",),("bounties",),("scoutBoard",),("scoutNearby",),
    ("localIntel",),("factionAlerts",),("orderAlerts",),("miningIntel",),
    ("notes",),("activityFocus",),("logisticsFlight",),
)
def encode_resilient(frame,limit=MAX_BYTES,on_drop=lambda key:None):
    try:
        return encode(frame,limit)
    except (ValueError,TypeError,AttributeError,KeyError,OverflowError,RecursionError):
        pass
    if type(frame.get("connected")) is not bool or type(frame.get("schema")) is not int or frame["schema"]!=1:
        raise ValueError("invalid_frame_base")
    base={k:frame[k] for k in ("schema","connected","currentSystem","presentationPanels") if k in frame}
    raw=encode(base,limit)
    for group in RESILIENT_GROUPS:
        parts={k:frame[k] for k in group if k in frame}
        if not parts:continue
        candidate=base|parts
        try:
            trial=encode(candidate,limit)
        except (ValueError,TypeError,AttributeError,KeyError,OverflowError,RecursionError):
            on_drop(group[0])
        else:
            raw=trial
            base=candidate
    return raw


def decode(raw,limit=MAX_BYTES):
    limit=checked_limit(limit)
    if not isinstance(raw,bytes) or not raw.endswith(b"\n") or len(raw)>limit+1:
        raise ValueError("invalid_frame_length")
    return sanitize(json.loads(raw))

class LatestFrame:
    def __init__(self,clock=time.monotonic,limit=MAX_BYTES):
        self.limit=checked_limit(limit)
        self.clock=clock
        self.lock=Lock()
        self.frame=None
        self.wire=None
        self.received=None
        self.closed=False
        self.presentation_live=None
        self.presentation_live_at=None
        self.presentation_pause_at=None
    def push(self,raw):
        # The normal producer emits canonical sanitized bytes. For an exact
        # repeat of that *validated* wire payload only, refresh receipt time
        # without parsing/projecting/serializing it again. Noncanonical input
        # is never retained, even when it projects to the same display frame.
        with self.lock:
            if self.closed: return False
            if type(raw) is bytes and self.wire is not None and raw==self.wire:
                self.received=self.clock()
                if self.presentation_pause_at is None and self.presentation_live is not None:
                    self.presentation_live_at=self.received
                return True
        try:
            frame=decode(raw,self.limit)
            # Store only the validated canonical display payload. Serialize once
            # per accepted frame, not again for every instrument read.
            canonical=json.dumps(frame,ensure_ascii=True,allow_nan=False,separators=(',',':'))
            wire=canonical.encode("ascii")+b"\n"
        except (ValueError,TypeError,UnicodeError,RecursionError):
            self.invalidate()
            return False
        with self.lock:
            if self.closed: return False
            now=self.clock()
            if self.received is None or not 0<=now-self.received<=PAUSE_AGE:
                self.presentation_live=self.presentation_live_at=self.presentation_pause_at=None
            self.frame=canonical
            self.wire=wire if raw==wire else None
            self.received=now
            if frame==PAUSED:
                if self.presentation_pause_at is None:self.presentation_pause_at=self.received
            else:
                self.presentation_pause_at=None
                self.presentation_live=canonical if frame.get("connected") is True else None
                self.presentation_live_at=now if self.presentation_live is not None else None
            return True
    def invalidate(self):
        with self.lock:
            self.frame=None
            self.wire=None
            self.received=None
            self.presentation_live=self.presentation_live_at=self.presentation_pause_at=None
    def close(self):
        with self.lock:
            self.closed=True
            self.frame=None
            self.wire=None
            self.received=None
            self.presentation_live=self.presentation_live_at=self.presentation_pause_at=None
    def presentation_snapshot(self):
        """Atomically read freshness token and the bounded pause predecessor.

        Two independent lock acquisitions would allow recovery between the
        token and predecessor read, manufacturing an offline frame.
        """
        with self.lock:
            now=self.clock()
            age=now-self.received if self.received is not None else None
            if self.closed or self.frame is None or age is None or not math.isfinite(age) or not 0<=age<=MAX_AGE:
                self.frame=None
                self.wire=None
                self.received=None
                self.presentation_live=self.presentation_live_at=self.presentation_pause_at=None
                return None,None
            # The child cannot extend the grace by repeated paused frames.
            # Bound it to the last genuinely connected frame, even if the
            # parent transport stalls immediately before catch-up.
            pause=self.presentation_live if self.presentation_pause_at is not None and self.presentation_live_at is not None and 0<=now-self.presentation_live_at<=PAUSE_AGE else None
            return self.frame,pause

    def _current_canonical(self):
        return self.presentation_snapshot()[0]

    def current(self):
        # Preserve the public, independently mutable copy contract.
        canonical=self._current_canonical()
        return json.loads(canonical) if canonical is not None else dict(OFFLINE)


def _readonly(*args,**kwargs):
    raise TypeError("renderer_frame_read_only")


class _ReadOnlyDict(dict):
    """JSON-compatible internal view; disallow ordinary mutation."""
    __slots__=()
    __init__=__setitem__=__delitem__=clear=pop=popitem=setdefault=update=__ior__=_readonly


class _ReadOnlyList(list):
    __slots__=()
    __init__=__setitem__=__delitem__=append=clear=extend=insert=pop=remove=reverse=sort=__iadd__=__imul__=_readonly


def _freeze(value):
    if isinstance(value,dict):
        result=dict.__new__(_ReadOnlyDict)
        dict.__init__(result,((key,_freeze(item)) for key,item in value.items()))
        return result
    if isinstance(value,list):
        result=list.__new__(_ReadOnlyList)
        list.__init__(result,(_freeze(item) for item in value))
        return result
    return value


class RendererFrameReader:
    """One GUI-thread reader, sharing just the latest immutable decoded frame.

    Native panel ticks, render callbacks and health pulses use this display-only
    view. Every read still checks the mailbox's freshness under its lock. No
    renderer may mutate the shared snapshot; the public LatestFrame.current()
    method continues returning independent mutable copies for other callers.
    """
    def __init__(self,mailbox):
        self.mailbox=mailbox
        self._token=None
        self._view=_freeze(OFFLINE)
        self._pause_source=None
        self._pause_view=_freeze(OFFLINE)

    @property
    def closed(self):
        return self.mailbox.closed

    def current(self):
        token,source=self.mailbox.presentation_snapshot()
        if token!=self._token:
            self._view=_freeze(json.loads(token) if token is not None else OFFLINE)
            self._token=token
        if self._view==PAUSED:
            if source!=self._pause_source:
                self._pause_source=source
                frame=json.loads(source) if source is not None else OFFLINE
                if frame.get("connected") and isinstance(frame.get("presentationPanels"),list):
                    passive={k:frame[k] for k in PASSIVE_PAUSE_FIELDS if k in frame}
                    passive.update(schema=1,connected=True,currentSystem=frame.get("currentSystem"),
                        presentationPaused=True,presentationPanels=[k for k in frame["presentationPanels"] if k in PASSIVE_PAUSE_PANELS and k!="survey"])
                    if "activityFocus" in passive:
                        passive["activityFocus"]=[k for k in passive["activityFocus"] if k in passive["presentationPanels"]]
                    self._pause_view=_freeze(passive)
                else:self._pause_view=_freeze(OFFLINE)
            return self._pause_view
        if self._pause_source is not None:
            self._pause_source=None
            self._pause_view=_freeze(OFFLINE)
        return self._view

def read_stream(stream,mailbox):
    """Read an inherited binary stream; oversized/truncated/invalid input
    terminates this receiver. EOF removes guidance immediately."""
    try:
        while True:
            raw=stream.readline(mailbox.limit+2)
            if not raw or not mailbox.push(raw):
                return
    finally:
        mailbox.close()
