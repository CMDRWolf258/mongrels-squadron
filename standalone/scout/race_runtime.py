"""Local practice race runtime; no movement, navigation, HTTP or sharing.

Gate direction is determined by course legs, not ship heading. Intersections
are estimates from consecutive observations, never extrapolation.
"""
from copy import deepcopy
from uuid import uuid4
import math

from race_courses import identity,normalize,FIELDS,same_body,preview,number,AIRCRAFT

MAX_GAP=5.0
MAX_SPEED={"Ship":2500.,"Fighter":2500.,"SRV":150.}
MAX_RUN=86400.

def dot(a,b):return sum(x*y for x,y in zip(a,b))
def scale(v,s):return tuple(x*s for x in v)
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def length(v):return math.sqrt(dot(v,v))
def unit(v):
    n=length(v)
    if n<1e-10:raise ValueError("Checkpoint leg direction is ambiguous.")
    return scale(v,1/n)

def vector(p):
    lat,lon=math.radians(p["latitude"]),math.radians(p["longitude"])
    return (math.cos(lat)*math.cos(lon),math.cos(lat)*math.sin(lon),math.sin(lat))

def tangent(center,other):
    return unit(add(other,scale(center,-dot(center,other))))

def angle(a,b):
    return 2*math.asin(min(1.,length(add(a,scale(b,-1)))/2))

def gates(course):
    points=course["checkpoints"];centers=list(map(vector,points));result=[]
    for index,(point,center) in enumerate(zip(points,centers)):
        normal=(scale(tangent(center,centers[index-1]),-1)
                if index or course["layout"]=="Circuit" else tangent(center,centers[1]))
        result.append((point,center,normal))
    return result

def intersection(gate,a,b,planet_radius,vehicle):
    """Return forward intersection fraction, or None for an unqualified gate.

    Horizontal interpolation is shortest-arc, altitude linear in its own
    datum. Radius datum uses the local rigid ring plane; terrain datum is
    only an approximate clearance band, not a fixed world-space ring.
    """
    p,c,n=gate
    u,v=vector(a),vector(b)
    x,y=dot(u,n),dot(v,n)
    theta=angle(u,v)
    if not (x<0<=y and 1e-12<theta<math.pi-1e-8):return None
    fraction=math.atan2(-x*math.sin(theta),y-x*math.cos(theta))/theta
    if not 0<=fraction<=1:return None
    h=unit(add(scale(u,math.sin((1-fraction)*theta)/math.sin(theta)),scale(v,math.sin(fraction*theta)/math.sin(theta))))
    if dot(h,c)<=0:return None
    lateral=angle(h,c)*planet_radius
    if vehicle=="SRV":return fraction if lateral<=p["radius"] else None
    datum=p["altitudeDatum"]
    if a.get("altitudeDatum")!=datum or b.get("altitudeDatum")!=datum:return None
    z=a["altitude"]+(b["altitude"]-a["altitude"])*fraction
    if datum=="radius":
        if planet_radius+z<=0:return None
        # Exact distance from a point on the interpolated plane to the ring
        # center. Vertical is radial at the gate; lateral is perpendicular.
        center=scale(c,planet_radius+p["altitude"])
        offset=add(scale(h,planet_radius+z),scale(center,-1))
        miss=length(offset)
    else:
        miss=math.hypot(lateral,z-p["altitude"])
    return fraction if miss<=p["radius"] else None

def sample_key(p):
    return (p["sourceTime"],p["latitude"],p["longitude"],p.get("altitude"),p.get("altitudeDatum"))

def prepare_course(course):
    """Validate practice readiness independently of live telemetry."""
    model=deepcopy(course)
    model.update(normalize({k:course[k] for k in FIELDS}))
    radius=identity(model)["planetRadius"]
    if not preview(model)["ready"]:
        minimum=preview(model)["minimum"]
        raise ValueError(f"Add at least {minimum} checkpoints before practice.")
    if radius is None:
        raise ValueError("Capture a checkpoint with the planet radius before practice.")
    if model["vehicle"] in AIRCRAFT:
        for p in model["checkpoints"]:
            if "altitudeDatum" not in p:raise ValueError("Set an altitude reference and height for every flight gate.")
            if p["altitudeDatum"]=="radius" and radius+p["altitude"]<=0:
                raise ValueError("A fixed-height gate must be above the planet center.")
    return model,radius,gates(model)


class RaceRun:
    """One explicitly armed, frozen course revision. Approximate local timing."""
    def __init__(self,course,fix,*,approach=None):
        self.run_id=uuid4().hex
        self.course,self.radius,self.gates=prepare_course(course)
        self.phase="armed";self.reason="Cross the start in the forward direction."
        self.next_index=0;self.lap=1;self.started=None;self.lap_start=None
        self.laps=[];self.elapsed=None;self.last_split=None
        self.pending_scope=None
        if self.matches(fix):
            self.token=fix["scopeToken"];self.last=deepcopy(fix)
            self.last_seen=fix["sampleTime"]
        else:
            # A same-body, eligible authoring report can queue arming while
            # the stationary game is not producing five-second live samples.
            # It is NEVER a crossing sample. No timing or HUD target can start
            # before a new strictly qualified observation proves the scope.
            if fix is not None or not self.matches(approach):
                raise ValueError("Arm in the matching race vehicle on this course body, out of glide and not landed.")
            token=approach.get("scopeToken")
            if not isinstance(token,tuple) or len(token)!=3:
                raise ValueError("Waiting for verified race position.")
            self.pending_scope=token
            self.token=self.last=self.last_seen=None
            self.reason="Armed — waiting for a fresh approach position. Timing has not started."
        # Bounded, run-local diagnostics. No coordinates, raw samples, or
        # series are retained here, and these counters never qualify a gate.
        self._segments=0;self._gap_sum=0.;self._max_gap=0.
        self._moving_segments=0;self._last_motion_seen=self.last_seen
        self._max_motion_gap=0.;self._max_span=0.;self._reacquisitions=0
        self._crossings=0;self._crossing_max_gap=0.;self._crossing_max_span=0.
        self._wide_crossings=0

    def telemetry_quality(self):
        """Receipt-time observations, not rendering FPS or exact flight path."""
        return {
            "segments":self._segments,
            "meanFixGap":self._gap_sum/self._segments if self._segments else None,
            "maxFixGap":self._max_gap if self._segments else None,
            "movingSegments":self._moving_segments,
            "maxMotionGap":self._max_motion_gap if self._moving_segments else None,
            "maxPositionSpan":self._max_span if self._segments else None,
            "reacquisitions":self._reacquisitions,
            "crossings":self._crossings,
            "maxCrossingGap":self._crossing_max_gap if self._crossings else None,
            "maxCrossingSpan":self._crossing_max_span if self._crossings else None,
            "wideCrossings":self._wide_crossings,
        }

    @property
    def active(self):return self.phase in ("armed","running")

    def matches(self,fix):
        try:
            return (fix is not None and fix["eligible"] is True
                    and fix["vehicle"]==self.course["vehicle"]
                    and same_body(self.course,identity(fix)) and fix["planetRadius"] is not None
                    and abs(self.radius-fix["planetRadius"])<=max(1.,self.radius*1e-6))
        except (ValueError,KeyError,TypeError,AttributeError):return False

    def abort(self,reason="Practice cancelled."):
        if self.active:self.phase="aborted";self.reason=reason

    def update(self,fix,now):
        if not self.active:return
        if self.pending_scope is not None:
            if fix is None:return
            token=fix.get("scopeToken")
            if (not self.matches(fix) or not isinstance(token,tuple) or len(token)!=3
                    or token!=self.pending_scope):
                self.abort("Body, vehicle or journal session changed — re-arm.");return
            self.pending_scope=None
            self.token=token;self.last=deepcopy(fix)
            self.last_seen=fix["sampleTime"];self._last_motion_seen=self.last_seen
            self.reason="Fresh approach acquired. Cross the start forward."
            return
        if self.phase=="running":self.elapsed=max(0.,now-self.started)
        gap=now-self.last_seen>MAX_GAP
        if gap and self.phase=="running":
            self.abort("Position update gap — re-arm to practice again.");return
        if self.started is not None and now-self.started>MAX_RUN:
            self.abort("Practice exceeded the maximum session duration.");return
        if fix is None:
            if gap:self.reason="Waiting for a fresh approach position before the start."
            return
        if not self.matches(fix) or fix["scopeToken"]!=self.token:
            self.abort("Body, vehicle or journal session changed — re-arm.");return
        if sample_key(fix)==sample_key(self.last):
            if gap:self.reason="Waiting for a fresh approach position before the start."
            return
        source_dt=fix["sourceTime"]-self.last["sourceTime"]
        if source_dt<0:
            self.abort("Position discontinuity — re-arm.");return
        if gap or (self.phase=="armed" and source_dt>MAX_GAP):
            # An armed but not yet started pilot may wait indefinitely.
            # Never time a start over an unobserved approach.
            self.last=deepcopy(fix);self.last_seen=fix["sampleTime"]
            self._reacquisitions+=1;self._last_motion_seen=self.last_seen
            self.reason="Fresh approach acquired. Cross the start forward."
            return
        dt=fix["sampleTime"]-self.last["sampleTime"]
        if not 0<dt<=MAX_GAP or not 0<=source_dt<=MAX_GAP:
            self.abort("Position discontinuity — re-arm.");return
        a,b=self.last,fix
        distance=angle(vector(a),vector(b))*self.radius
        if a.get("altitudeDatum")==b.get("altitudeDatum")=="radius":
            if min(self.radius+a["altitude"],self.radius+b["altitude"])<=0:
                self.abort("Invalid radius-relative altitude — re-arm.");return
            distance=length(add(scale(vector(a),self.radius+a["altitude"]),scale(vector(b),-self.radius-b["altitude"])))
        # Timestamp resolution and coordinate quantization warrant a small
        # allowance. Do not bridge implausible jumps or teleportation.
        if distance>MAX_SPEED[self.course["vehicle"]]*(max(dt,source_dt)+1)+50:
            self.abort("Implausible position jump — re-arm.");return
        self._segments+=1;self._gap_sum+=dt
        self._max_gap=max(self._max_gap,dt);self._max_span=max(self._max_span,distance)
        # Timestamp-only changes can be frequent while the position fields
        # remain unchanged. Count position updates separately. A terrain-
        # relative altitude change is observable, not absolute displacement.
        za,zb=a.get("altitude"),b.get("altitude")
        altitude_changed=(a.get("altitudeDatum") is not None
                          and a.get("altitudeDatum")==b.get("altitudeDatum")
                          and type(za) in (float,int) and type(zb) in (float,int)
                          and math.isfinite(za) and math.isfinite(zb) and abs(za-zb)>.001)
        if distance>.001 or altitude_changed:
            self._moving_segments+=1
            self._max_motion_gap=max(self._max_motion_gap,b["sampleTime"]-self._last_motion_seen)
            self._last_motion_seen=b["sampleTime"]
        self.last=deepcopy(fix);self.last_seen=fix["sampleTime"]
        after=-1.
        for _ in range(len(self.gates)+1):
            gate=self.gates[self.next_index]
            if self.course["vehicle"] in AIRCRAFT:
                datum=gate[0]["altitudeDatum"]
                if a.get("altitudeDatum")!=datum or b.get("altitudeDatum")!=datum:
                    self.reason="Waiting for matching altitude reference ("+datum+"). Gate not credited."
                    break
            f=intersection(gate,a,b,self.radius,self.course["vehicle"])
            if f is None or f<=after+1e-9:break
            self._crossings+=1
            self._crossing_max_gap=max(self._crossing_max_gap,dt)
            self._crossing_max_span=max(self._crossing_max_span,distance)
            # A sample segment wider than a gate's diameter is a useful
            # interpolation warning, not a different gate acceptance rule.
            if distance>2*gate[0]["radius"]:self._wide_crossings+=1
            after=f
            at=a["sampleTime"]+dt*f
            if self.phase=="armed":
                self.phase="running";self.started=self.lap_start=at;self.next_index=1
            else:
                self.last_split=at-self.started
                if self.course["layout"]=="Point-to-point" and self.next_index==len(self.gates)-1:
                    self.finish(at);break
                if self.course["layout"]=="Circuit" and self.next_index==0:
                    self.laps.append(at-self.lap_start)
                    if self.lap==self.course["laps"]:
                        self.finish(at);break
                    self.lap+=1;self.lap_start=at
                self.next_index=(self.next_index+1)%len(self.gates)
            self.reason="Forward checkpoint crossing recorded."
        if self.phase=="running":self.elapsed=max(0.,now-self.started)

    def finish(self,at):
        self.elapsed=at-self.started
        self.phase="finished";self.reason="Practice complete · estimated time."
