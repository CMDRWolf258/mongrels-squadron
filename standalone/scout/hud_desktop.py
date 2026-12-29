"""Bounded same-Windows-account desktop HUD mailbox; never a LAN/controller API.

The HUD owns its settings and executes only named, idempotent desired-state
operations on its Tk thread. A transient session and request ID prevent replay
across restart/update. This is local-account IPC, not an authentication boundary
against other processes already running as that Windows user.
"""
from collections import deque
from pathlib import Path
import json
import math
import os
import re
import secrets
import stat
import tempfile
import time

MAX_BYTES=4096
SURFACE_REQUEST_BYTES=16*1024
SURFACE_RESPONSE_BYTES=512*1024
TTL=6
LEGACY_PROFILES=("combat","navigation","surface","exploration")
PROFILES=(*LEGACY_PROFILES,"ax","onfoot")
ACTIONS=frozenset(("window","studio","advanced_on","advanced_off","legacy_on","legacy_off",
                   "retry","show","hide","lock","unlock","check_update","install_update",
                   *("profile_"+p for p in PROFILES)))
BOOLS=("advanced","legacyDisabled","legacyAvailable","masterVisible","locked","studioOpen",
       "updateBusy","updateOffered","updateReady","scoutConnected")
RENDERER_STATES=frozenset(("idle","hidden","starting","running","invalid_layout","child_exited",
    "monitor_changed","start_failed","changed_during_start","failed","stale","unresponsive",
    "health_timeout","health_closed","health_startup_timeout","health_readiness_lost","health_unavailable","protocol_error","unknown"))
RESULTS={"accepted":"Request accepted by Advanced HUD.","blocked":"HUD is busy or the option is unavailable.",
         "failed":"HUD could not apply the request. Check its desktop window."}

def management_root():
    base=os.environ.get("LOCALAPPDATA")
    return Path(base)/"MongrelHUD-Candidate"/"desktop-management" if base else None

def _linked(path):
    try:
        info=path.lstat()
        return stat.S_ISLNK(info.st_mode) or bool(getattr(info,"st_file_attributes",0)&0x400)
    except FileNotFoundError:
        return False

def _safe_root(root):
    if root is None or _linked(root) or _linked(root.parent):
        raise OSError("desktop management directory unavailable")

def _read(root,name,limit=MAX_BYTES):
    try:
        _safe_root(root)
        path=root/name
        info=path.lstat()
        if _linked(path) or not stat.S_ISREG(info.st_mode) or info.st_size>limit:
            return None
        with path.open("rb") as stream:
            raw=stream.read(limit+1)
        if len(raw)>limit:return None
        value=json.loads(raw)
        return value if isinstance(value,dict) else None
    except (OSError,ValueError,TypeError,RecursionError):
        return None

def _write(root,name,value,limit=MAX_BYTES):
    _safe_root(root)
    root.mkdir(parents=True,exist_ok=True)
    _safe_root(root)
    path=root/name
    if _linked(path):raise OSError("desktop management file unavailable")
    raw=json.dumps(value,allow_nan=False,ensure_ascii=True,separators=(",",":")).encode("ascii")
    if len(raw)>limit:raise ValueError("desktop management message too large")
    fd,tmp=tempfile.mkstemp(prefix=".hud-desktop-",suffix=".tmp",dir=root)
    try:
        with os.fdopen(fd,"wb") as stream:stream.write(raw)
        os.replace(tmp,path)
    finally:
        try:os.unlink(tmp)
        except FileNotFoundError:pass

def _identifier(value):
    return isinstance(value,str) and re.fullmatch(r"[0-9a-f]{32}",value) is not None

def _fresh(at,now):
    try:return type(at) in (float,int) and math.isfinite(at) and 0<=now-at<=TTL
    except OverflowError:return False

def public_state(value):
    """Strict allowlist for native → WebView. IDs and filesystem details never cross."""
    if not isinstance(value,dict):return None
    if (type(value.get("build")) is not int or not 1<=value["build"]<=10**9
            or value.get("profile") not in PROFILES
            or any(type(value.get(k)) is not bool for k in BOOLS)):
        return None
    # Older HUDs never advertised the two newer modes. Keep their authority
    # at the original four, and require an exact explicit capability list
    # before selecting either additional profile.
    offered=value.get("profileOptions")
    profiles=PROFILES if offered==list(PROFILES) else LEGACY_PROFILES
    if value["profile"] not in profiles:return None
    renderer=value.get("renderer")
    message=value.get("updateMessage")
    message=message if isinstance(message,str) and len(message)<=180 and all(c.isprintable() for c in message) else ""
    result={"build":value["build"],"profile":value["profile"],"profileOptions":list(profiles),"renderer":renderer if isinstance(renderer,str) and renderer in RENDERER_STATES else "unknown",
            "updateMessage":message,**{k:value[k] for k in BOOLS}}
    if value.get("surfaceNavigation") is True:result["surfaceNavigation"]=True
    # Optional field preserves compatibility with prior HUD/Scout builds.
    if type(value.get("studioLaunching")) is bool:result["studioLaunching"]=value["studioLaunching"]
    studio_message=value.get("studioMessage")
    if isinstance(studio_message,str) and len(studio_message)<=180 and all(c.isprintable() for c in studio_message):
        result["studioMessage"]=studio_message
    studio_percent=value.get("studioPercent")
    if result.get("studioLaunching") is True and type(studio_percent) is int and 0<=studio_percent<=100:
        result["studioPercent"]=studio_percent
    percent=value.get("downloadPercent")
    if value["updateBusy"] and type(percent) is int and 0<=percent<=100:result["downloadPercent"]=percent
    return result

def status_at(root,now):
    raw=_read(root,"status.json")
    if (not raw or type(raw.get("schema")) is not int or raw["schema"]!=1 or not _identifier(raw.get("session")) or not _fresh(raw.get("at"),now)):
        return None
    state=public_state(raw.get("state"))
    if state is None:return None
    ack=raw.get("ack")
    if ack is not None:
        if (not isinstance(ack,dict) or not _identifier(ack.get("id"))
                or not isinstance(ack.get("result"),str) or ack["result"] not in RESULTS):
            return None
        ack={"id":ack["id"],"result":ack["result"]}
    return {"session":raw["session"],"state":state,"ack":ack}

def allowed(state,action):
    if not isinstance(action,str) or action not in ACTIONS or not state:return False
    if action=="window":return True
    if state["updateBusy"]:return False
    if action=="install_update":return state["updateOffered"] or state["updateReady"]
    if state["updateReady"]:return False
    if action=="check_update":return True
    if action.startswith("profile_"):
        return action.removeprefix("profile_") in state.get("profileOptions",LEGACY_PROFILES)
    if action=="retry":return state["advanced"]
    if action=="studio":return not state["studioOpen"]
    if action.startswith("legacy_"):return state["legacyAvailable"]
    return True

class HudEndpoint:
    """HUD-side, single owner; invoked from the existing UI refresh thread."""
    def __init__(self,root,*,clock=time.time,monotonic=time.monotonic):
        self.root=root
        self.clock=clock
        self.monotonic=monotonic
        self.session=secrets.token_hex(16)
        self.next_tick=0
        self.ack=None
        self.seen=deque(maxlen=16)
        self.surface_seen=deque(maxlen=32)
        self.closed=False

    def tick(self,observe,apply,surface=None):
        if self.closed or self.root is None:return
        tick=self.monotonic()
        if tick<self.next_tick:return
        self.next_tick=tick+1
        try:
            now=self.clock()
            state=public_state(observe())
            if state is None:return
            request=_read(self.root,"request.json")
            if (request and type(request.get("schema")) is int and request["schema"]==1 and request.get("session")==self.session
                    and _identifier(request.get("id")) and _fresh(request.get("at"),now)
                    and request["id"] not in self.seen
                    and isinstance(request.get("action"),str) and request["action"] in ACTIONS):
                # Consume before invoking any operation, even on failure.
                self.seen.append(request["id"])
                result="blocked"
                try:
                    if allowed(state,request["action"]):
                        result="accepted" if apply(request["action"]) is not False else "blocked"
                except Exception:
                    result="failed"
                self.ack={"id":request["id"],"result":result}
                state=public_state(observe())
                if state is None:return
            _write(self.root,"status.json",{"schema":1,"session":self.session,"at":self.clock(),"state":state,"ack":self.ack})
            if callable(surface) and state.get("surfaceNavigation") is True:self._surface_tick(surface,now)
        except Exception:
            # Never take down overlay rendering for a damaged local mailbox.
            pass

    def _surface_tick(self, apply, now):
        """Separate explicit, session-bound request/response; no private list heartbeat."""
        request=_read(self.root,"surface-request.json",SURFACE_REQUEST_BYTES)
        if (not request or set(request)!={"schema","session","id","at","request"}
                or type(request["schema"]) is not int or request["schema"]!=1 or request["session"]!=self.session
                or not _identifier(request["id"]) or not _fresh(request["at"],now)
                or request["id"] in self.surface_seen or not isinstance(request["request"],dict)
                or not _identifier(request["request"].get("ownerContext"))):
            return
        self.surface_seen.append(request["id"])
        try:
            result=apply(request["request"])
            if not isinstance(result,dict):raise ValueError("invalid surface result")
        except Exception:
            result={"ok":False,"error":"Surface request failed"}
        _write(self.root,"surface-response.json",{"schema":1,"session":self.session,"id":request["id"],
            "at":self.clock(),"ownerContext":request["request"]["ownerContext"],"result":result},SURFACE_RESPONSE_BYTES)

    def close(self):
        self.closed=True
        try:
            current=_read(self.root,"status.json")
            if current and current.get("session")==self.session:
                (self.root/"status.json").unlink()
            response=_read(self.root,"surface-response.json",SURFACE_RESPONSE_BYTES)
            if response and response.get("session")==self.session:(self.root/"surface-response.json").unlink()
        except (OSError,TypeError):pass

class ScoutClient:
    """One outstanding explicit request; never replay automatically."""
    def __init__(self,root,*,clock=time.time):
        self.root=root
        self.clock=clock
        self.pending=None
        self.message=""

    def _refresh(self):
        now=self.clock()
        data=status_at(self.root,now)
        if self.pending:
            session,request_id,deadline=self.pending
            ack=data.get("ack") if data and data["session"]==session else None
            if ack and ack["id"]==request_id:
                self.message=RESULTS[ack["result"]]
                self.pending=None
            elif (data and data["session"]!=session) or not 0<=deadline-now<=TTL:
                self.message="HUD changed or did not confirm the request. Check the HUD before retrying."
                self.pending=None
        return data

    def view(self):
        data=self._refresh()
        return {"available":data is not None,"pending":self.pending is not None,
                "message":self.message,"state":data["state"] if data else None}

    def request(self,action):
        data=self._refresh()
        if self.pending or not data or not isinstance(action,str) or not allowed(data["state"],action):return False
        now=self.clock()
        request_id=secrets.token_hex(16)
        try:
            _write(self.root,"request.json",{"schema":1,"session":data["session"],"at":now,"id":request_id,"action":action})
        except (OSError,ValueError):
            self.message="Could not send the local HUD request."
            return False
        self.pending=(data["session"],request_id,now+TTL)
        self.message="Waiting for Advanced HUD confirmation…"
        return True

def deck_view(value):
    """Revalidate even native-projected fields at renderer boundary."""
    value=value if isinstance(value,dict) else {}
    state=public_state(value.get("state")) if value.get("available") is True else None
    message=value.get("message")
    if message not in ("",*RESULTS.values(),"HUD changed or did not confirm the request. Check the HUD before retrying.",
                       "Could not send the local HUD request.","Waiting for Advanced HUD confirmation…"):
        message=""
    return {"available":state is not None,"pending":value.get("pending") is True,
            "message":message,"state":state}



def surface_view_for_scout(value,owner):
    """Validate the private native response before it reaches the dialog."""
    if not isinstance(value,dict) or value.get("ownerContext")!=owner:return None
    def label(v,limit,required=True):
        return isinstance(v,str) and len(v)<=limit and (not required or bool(v.strip())) and all(x.isprintable() for x in v)
    def number(v,lo,hi):
        return type(v) in (int,float) and lo<=v<=hi
    def point(row):
        return (isinstance(row,dict) and _identifier(row.get("id")) and label(row.get("name"),80)
                and label(row.get("system"),180) and label(row.get("body"),220)
                and number(row.get("latitude"),-90,90) and number(row.get("longitude"),-180,180)
                and number(row.get("arrivalRadius"),1,10000))
    revision=value.get("savedRevision")
    if revision is not None and (not isinstance(revision,str) or not re.fullmatch(r"(?:empty|[0-9a-f]{64})",revision)):return None
    context=value.get("context")
    if context is not None and not _identifier(context):return None
    body=value.get("body")
    if body is not None and not label(body,220):return None
    rows=value.get("savedDestinations")
    if not isinstance(rows,list) or len(rows)>100 or (revision is None and rows):return None
    categories=("General","Mining","Exploration","Scenic","Colonization","Canyon","Landing site","Racing")
    for r in rows:
        if (not point(r) or not label(r.get("notes"),500,False) or r.get("category") not in categories
                or type(r.get("favorite")) is not bool):return None
    if len({r["id"] for r in rows})!=len(rows):return None
    t=value.get("target");g=value.get("guidance")
    if t is not None and not point(t):return None
    if g is not None and (t is None or not isinstance(g,dict) or g.get("state") not in ("active","held","arrived")):return None
    problem=value.get("savedProblem","")
    if not label(problem,180,False):return None
    keys=("id","name","system","body","latitude","longitude","arrivalRadius")
    return {"ownerContext":owner,"context":context,"body":body,"savedRevision":revision,"savedProblem":problem,
            "savedDestinations":[{k:r[k] for k in (*keys,"notes","category","favorite")} for r in rows],
            "target":{k:t[k] for k in keys} if t else None,"guidance":{"state":g["state"]} if g else None}

class SurfaceClient:
    """Scout native-only local request. No automatic retries or action replay."""
    def __init__(self,root,*,clock=time.time):
        self.root=root
        self.clock=clock
        self.pending=None

    def send(self,request,owner_context):
        if self.pending or not _identifier(owner_context) or not isinstance(request,dict):return False
        data=status_at(self.root,self.clock())
        if not data or data["state"].get("surfaceNavigation") is not True:return False
        now=self.clock();request_id=secrets.token_hex(16)
        try:
            _write(self.root,"surface-request.json",{"schema":1,"session":data["session"],
                "id":request_id,"at":now,"request":{**request,"ownerContext":owner_context}},SURFACE_REQUEST_BYTES)
        except (OSError,ValueError,TypeError):return False
        self.pending=(data["session"],request_id,owner_context,now+TTL)
        return True

    def receive(self,owner_context):
        """None is still waiting; a failure is explicit and never retries."""
        if self.pending is None:return None
        session,request_id,owner,deadline=self.pending
        now=self.clock()
        data=status_at(self.root,now)
        if owner_context!=owner or not data or data["session"]!=session or not 0<=deadline-now<=TTL:
            self.pending=None
            return {"ok":False,"error":"Commander or HUD session changed, or HUD did not confirm. Refresh before retrying."}
        result=_read(self.root,"surface-response.json",SURFACE_RESPONSE_BYTES)
        if (not result or result.get("schema")!=1 or result.get("session")!=session
                or result.get("id")!=request_id or result.get("ownerContext")!=owner
                or not _fresh(result.get("at"),now)):return None
        self.pending=None
        try:(self.root/"surface-response.json").unlink()
        except OSError:pass
        answer=result.get("result")
        if isinstance(answer,dict):
            if answer.get("ok") is True:
                view=surface_view_for_scout(answer.get("view"),owner)
                if view is not None:return {"ok":True,"view":view}
            elif answer.get("ok") is False and isinstance(answer.get("error"),str):
                return {"ok":False,"error":answer["error"][:180]}
        return {"ok":False,"error":"Invalid local response"}
