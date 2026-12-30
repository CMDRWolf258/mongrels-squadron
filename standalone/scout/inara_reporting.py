"""Direct, per-commander Inara integration. No raw journals, CAPI or website relay.

Contract: https://inara.cz/elite/inara-api-docs/
This build can run a local projection. Live transport also requires the
exact application identifier to be approved by Inara's operator.
"""
from collections import deque
from datetime import datetime, timezone
import hashlib
import http.client
import json
import math
from pathlib import Path
import re
import threading
import time

from inventory import stamp
from release_policy import REPORTING_CAPABLE
from website_credentials import CredentialStore, dpapi
from website_identity import website_tls_context

APP_NAME = "Mongrel Scout"
APP_VERSION = "1.0.0"
APPROVED = False
GROUPS = ("travel", "progress")
RANKS = ("Combat", "Trade", "Explore", "CQC", "Soldier", "Exobiologist", "Federation", "Empire")
MAX_PENDING = 128
BATCH = 32
MAX_REPLY = 512 * 1024


def utc():
    return datetime.now(timezone.utc)


def clean(value, limit=128):
    return isinstance(value, str) and 0 < len(value) <= limit and value == value.strip() and value.isprintable()


def owner(name, fid):
    if clean(name, 80) and isinstance(fid, str) and re.fullmatch(r"F?[1-9][0-9]{0,19}", fid):
        return name, "F" + fid.lstrip("F")
    return None


def valid_key(value):
    return clean(value, 512) and value.isascii() and len(value) >= 8 and not any(c.isspace() for c in value)


def protect(raw, encrypt):
    return dpapi(raw, encrypt, entropy_bytes=b"MongrelScout/Inara/v1")


class InaraStore(CredentialStore):
    """One encrypted opt-in per Windows profile, fenced to the journal name and FID."""
    def __init__(self, root, codec=protect):
        self.path = Path(root) / "inara-owner.dpapi"
        self.codec = codec

    @staticmethod
    def valid(raw):
        try:
            value = json.loads(raw)
            return (isinstance(value, dict) and set(value) == {"name","fid","key","groups","user"}
                    and owner(value["name"], value["fid"]) == (value["name"], value["fid"])
                    and valid_key(value["key"]) and type(value["user"]) is int and value["user"] > 0
                    and isinstance(value["groups"], list) and 1 <= len(value["groups"]) <= 2
                    and all(group in GROUPS for group in value["groups"]))
        except (ValueError, TypeError, RecursionError):
            return False


def number(value, low, high):
    return type(value) in (float, int) and low <= value <= high and math.isfinite(value)


def positive(value):
    return type(value) is int and 0 < value < (1 << 63)


def project(event):
    """Allowlist fields, with each update retaining its actual journal time."""
    kind = event.get("event")
    if kind in ("Location", "FSDJump", "CarrierJump", "Docked"):
        if not clean(event.get("StarSystem")):
            return
        data = {"starsystemName": event["StarSystem"]}
        pos = event.get("StarPos")
        if pos is not None:
            if not isinstance(pos, list) or len(pos) != 3 or not all(number(n,-1e6,1e6) for n in pos):
                return
            data["starsystemCoords"] = list(pos)
        if kind == "FSDJump":
            if not number(event.get("JumpDist"), 0.000001, 1e6) or not pos:
                return
            data["jumpDistance"] = event["JumpDist"]
        if kind == "CarrierJump" and event.get("Docked") is not True:
            return
        if kind in ("Docked", "CarrierJump") or (kind == "Location" and event.get("Docked") is True):
            if not clean(event.get("StationName")) or not positive(event.get("MarketID")):
                return
            data.update(stationName=event["StationName"], marketID=event["MarketID"])
        if kind in ("FSDJump","Docked"):
            if event.get("Dropship") is True:
                data["isTaxiDropship"] = True
            elif event.get("Taxi") is True:
                data["isTaxiShuttle"] = True
        method = {"Location":"setCommanderTravelLocation", "FSDJump":"addCommanderTravelFSDJump",
                  "Docked":"addCommanderTravelDock", "CarrierJump":"addCommanderTravelCarrierJump"}[kind]
        return "travel", method, data
    if kind in ("Rank", "Promotion", "Progress"):
        rows = []
        for rank in RANKS:
            value = event.get(rank)
            if type(value) is not int:
                continue
            if kind == "Progress":
                if 0 <= value <= 100:
                    rows.append({"rankName": rank.lower(), "rankProgress": value / 100})
            elif 0 <= value <= (14 if rank in ("Empire","Federation") else 13):
                rows.append({"rankName":rank.lower(), "rankValue":value})
        if rows:
            return "progress", "setCommanderRankPilot", rows
    if kind == "Reputation":
        rows = [{"majorfactionName": k.lower(), "majorfactionReputation": event[k]/100}
                for k in ("Empire","Federation","Alliance") if number(event.get(k),-100,100)]
        if rows:
            return "progress", "setCommanderReputationMajorFaction", rows
    if kind == "EngineerProgress":
        raw = event.get("Engineers",[event])
        if not isinstance(raw,list) or not 1 <= len(raw) <= 128:
            return
        rows = []
        for row in raw:
            if not isinstance(row,dict) or not clean(row.get("Engineer")):
                continue
            stage = row.get("Progress")
            if stage not in ("Invited","Acquainted","Unlocked","Barred"):
                continue
            out = {"engineerName":row["Engineer"], "rankStage":stage}
            if stage == "Unlocked" and positive(row.get("Rank")) and row["Rank"] <= 5:
                out["rankValue"] = row["Rank"]
            rows.append(out)
        if rows:
            return "progress", "setCommanderRankEngineer", rows


def request_for(identity, key, events):
    return {"header":{"appName":APP_NAME,"appVersion":APP_VERSION,"isBeingDeveloped":True,
                      "APIkey":key,"commanderName":identity[0],"commanderFrontierID":identity[1]},
            "events":[{**event,"eventCustomID":i} for i,event in enumerate(events,1)]}


def send(payload):
    """Only this function touches the network. No redirects, API echoes or HTTP retries."""
    if APPROVED is not True or REPORTING_CAPABLE is not True:
        raise PermissionError("Inara is not enabled in this build")
    body = json.dumps(payload,allow_nan=False,separators=(",",":")).encode()
    if len(body)>256*1024:
        raise ValueError("Batch too large")
    connection = http.client.HTTPSConnection("inara.cz",443,timeout=10,context=website_tls_context())
    try:
        connection.request("POST","/inapi/v1/",body,{"User-Agent":"MongrelScout/"+APP_VERSION,
                           "Content-Type":"application/json","Accept":"application/json"})
        response=connection.getresponse()
        if response.status!=200:
            raise OSError("Inara request unconfirmed")
        raw=response.read(MAX_REPLY+1)
        if not 0<len(raw)<=MAX_REPLY:
            raise ValueError("Invalid response size")
        return json.loads(raw.decode("utf-8"))
    finally:
        connection.close()


def validate(response, count, account=None):
    """Match every receipt by eventCustomID. An HTTP 200 alone proves nothing."""
    if not isinstance(response,dict):
        raise ValueError()
    header=response.get("header")
    if not isinstance(header,dict) or header.get("eventStatus")!=200:
        raise ValueError()
    user=header.get("eventData",{}).get("userID")
    if not positive(user) or (account is not None and account!=user):
        raise ValueError()
    results=response.get("events")
    if not isinstance(results,list) or len(results)!=count:
        raise ValueError()
    matched={}
    for row in results:
        if not isinstance(row,dict) or not positive(row.get("eventCustomID")):
            raise ValueError()
        event_id=row["eventCustomID"]
        if event_id in matched or event_id>count or type(row.get("eventStatus")) is not int:
            raise ValueError()
        matched[event_id]=row
    return user,matched


class InaraCollector:
    """Tracks session identity on replay, but submits only qualified live appends."""
    def __init__(self):
        self.feed=None
        self.epoch=None
        self.reset()

    def reset(self):
        self.version=None
        self.identity=self.candidate=None
        self.crew=False
        if self.feed is not None:
            self.feed.select(self.epoch,None)

    def attach(self, feed, epoch):
        if self.feed is not feed or self.epoch!=epoch:
            self.feed,self.epoch=feed,epoch
            self.feed.select(epoch,self.identity)

    def observe(self, event, live, now):
        kind=event.get("event")
        if kind=="Fileheader":
            from journal_reader import live_version
            version=event.get("gameversion")
            if event.get("beta") or not live_version(version):
                self.reset()
                return
            if version!=self.version or event.get("part",1)==1:
                self.reset()
            self.version=version
            return
        if kind=="Shutdown":
            self.reset()
            return
        if kind in ("Commander","LoadGame","JoinACrew","QuitACrew"):
            if kind=="Commander":
                self.candidate=owner(event.get("Name"),event.get("FID"))
                self.crew=False
            self.identity=None
            if (kind=="LoadGame" and self.version and not event.get("beta")
                    and event.get("gameversion",self.version)==self.version
                    and event.get("GameMode") in ("Open","Solo","Group")):
                name=event.get("Commander")
                candidate=owner(name,event.get("FID"))
                if not candidate and "FID" not in event and self.candidate and name==self.candidate[0]:
                    candidate=self.candidate
                if candidate and (not self.candidate or candidate==self.candidate):
                    self.identity=candidate
                self.candidate=None
                self.crew=False
            if kind in ("JoinACrew","QuitACrew"):
                self.crew=True
                self.candidate=None
            self.feed.select(self.epoch,self.identity)
            return
        if (not live or not self.identity or self.crew or
                kind not in ("Location","Docked","FSDJump","CarrierJump","Rank","Promotion",
                             "Progress","EngineerProgress","Reputation")):
            return
        if self.feed.preview_owner!=self.identity and self.feed.bound!=self.identity:
            return
        when=stamp(event.get("timestamp"))
        if when is None or not 0 <= (now-when).total_seconds()<=120:
            return
        if "FID" in event and owner(self.identity[0],event["FID"])!=self.identity:
            self.reset()
            return
        if "Commander" in event and event["Commander"]!=self.identity[0]:
            self.reset()
            return
        item=project(event)
        if item:
            group,method,data=item
            self.feed.offer(self.epoch,self.identity,group,
                {"eventName":method,"eventTimestamp":event["timestamp"],"eventData":data},when,now)


class InaraReporter:
    """One bounded, volatile sender. No network or credential work on the reader."""
    def __init__(self, root, *, capable=False, transport=send, store=None):
        self.available=bool(capable and REPORTING_CAPABLE is True and APPROVED is True)
        self.store=store or InaraStore(root)
        self.transport=transport
        self.lock=threading.Condition()
        self.epoch=self.generation=0
        self.identity=self.bound=self.preview_owner=None
        self.waiting_preview=False
        self.groups=()
        self.queue=deque()
        self.preview=deque(maxlen=16)
        self.seen=deque(maxlen=512)
        self.sent=self.dropped=self.warnings=0
        self.last=""
        self.next_send=self.next_link=0
        self.thread=None
        self.closed=self.verifying=self.sending=self.paused=False
        self.issue=""
        self.revision=None
        if self.available:
            stored,status=self.store.load()
            if status=="loaded":
                self._bind(json.loads(stored))
            elif status!="missing":
                self.issue="Saved key unreadable. Remove it to reconnect."

    def _bind(self,saved):
        self.bound=(saved["name"],saved["fid"])
        self.groups=tuple(saved["groups"])
        self.revision=self.store.revision()
        self.user=saved["user"]
        self.paused=False
        self.issue=""

    def _clear(self):
        self.generation+=1
        self.dropped+=len(self.queue)
        self.queue.clear()
        self.preview.clear()
        self.preview_owner=None
        self.waiting_preview=False
        self.seen.clear()
        self.verifying=False
        self.lock.notify_all()

    def select(self,epoch,identity):
        with self.lock:
            if self.closed or epoch!=self.epoch or identity==self.identity:
                return
            armed=self.waiting_preview
            self._clear()
            self.identity=identity
            if armed and identity:
                self.preview_owner=identity

    def change_directory(self):
        with self.lock:
            self.epoch+=1
            self.identity=None
            self._clear()

    def close(self):
        with self.lock:
            self.closed=True
            self._clear()

    def start_preview(self,identity,groups):
        with self.lock:
            if (self.closed or self.bound or self.verifying or identity!=self.identity
                    or not groups or not all(g in GROUPS for g in groups)):
                return False
            self._clear()
            self.preview_owner=identity
            self.waiting_preview=identity is None
            self.groups=tuple(groups)
            self.issue=""
            return True

    def disconnect(self):
        with self.lock:
            self._clear()
            self.groups=()
            self.bound=None
            self.paused=False
            self.issue=""
            self.sent=self.warnings=self.dropped=0
            self.last=""
            if self.available:
                try:
                    self.store.remove()
                except OSError:
                    self.issue="Stopped for this run. Removal failed. Retry before reopening Scout."
                    return False
            return True

    def connect(self,identity,key,groups):
        with self.lock:
            if (not self.available or self.closed or self.bound or self.verifying or self.sending or
                    not identity or identity!=self.identity or not valid_key(key) or not groups
                    or not all(g in GROUPS for g in groups) or time.monotonic()<self.next_link):
                return False
            self._clear()
            self.issue=""
            self.verifying=True
            self.next_link=time.monotonic()+60
            self.next_send=max(self.next_send,self.next_link)
            # Verify only the key's own profile. A named search can match
            # another user's profile and cannot establish ownership.
            threading.Thread(target=self._verify,args=(self.generation,identity,key,tuple(groups)),
                             name="ScoutInaraVerify",daemon=True).start()
            return True

    def _verify(self,generation,identity,key,groups):
        error="Profile check failed. Check your Inara key and try again in a minute."
        try:
            event={"eventName":"getCommanderProfile","eventTimestamp":utc().strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "eventData":{}}
            with self.lock:
                if generation!=self.generation or self.closed:
                    return
            user,rows=validate(self.transport(request_for(identity,key,[event])),1)
            row=rows[1]
            profile=row.get("eventData",{})
            error="The Inara profile could not be matched to this commander. Nothing enabled."
            if (row["eventStatus"]!=200 or profile.get("userID")!=user or
                    not clean(profile.get("commanderName"),80) or
                    profile["commanderName"].casefold()!=identity[0].casefold()):
                raise ValueError()
            with self.lock:
                if generation!=self.generation or identity!=self.identity or self.closed:
                    return
                saved=dict(name=identity[0],fid=identity[1],key=key,groups=groups,user=user)
                error="Windows could not save the key. Reporting is off."
                self.store.save(json.dumps(saved,ensure_ascii=True))
                self._bind(saved)
        except Exception:
            with self.lock:
                if generation==self.generation:
                    self.issue=error
        finally:
            with self.lock:
                if generation==self.generation:
                    self.verifying=False

    def view(self,detail=False):
        with self.lock:
            if self.verifying:
                status="Checking the personal Inara profile…"
            elif self.issue:
                status=self.issue
            elif self.waiting_preview:
                status="Local preview · Waiting for a Live commander"
            elif self.preview_owner:
                status="Local preview · Nothing is sent or saved"
            elif self.bound:
                status=("Waiting for the linked commander" if self.identity!=self.bound else
                        "Sending batch" if self.sending else "Linked · Waiting for new events")
            elif not self.identity:
                status="Waiting for a Live commander"
            elif not self.available:
                status="Local preview only · Live connection unavailable"
            else:
                status="Off · Connect your own Inara account"
            result=dict(available=self.available,enabled=bool(self.bound and self.bound==self.identity and not self.paused),
                        status=status,preview=len(self.preview),pending=len(self.queue),sent=self.sent,
                        lastSuccess=self.last,dropped=self.dropped,warnings=self.warnings)
            if detail:
                result.update(identity=self.identity,bound=self.bound,groups=self.groups,
                              previewing=bool(self.preview_owner or self.waiting_preview),events=list(self.preview),
                              verifying=self.verifying,issue=self.issue,paused=self.paused)
            return result

    def offer(self,epoch,identity,group,event,observed,now):
        with self.lock:
            if (self.closed or epoch!=self.epoch or identity!=self.identity or not identity
                    or group not in self.groups or not 0<=(now-observed).total_seconds()<=120):
                return
            preview=self.preview_owner==identity
            if not preview and (not self.available or self.paused or self.bound!=identity):
                return
            raw=json.dumps(event,sort_keys=True,allow_nan=False,ensure_ascii=True).encode()
            digest=hashlib.sha256(raw).digest()
            if digest in self.seen:
                return
            self.seen.append(digest)
            if len(raw)>32768:
                self.dropped+=1
                return
            if preview:
                self.preview.append(event)
                return
            if len(self.queue)>=MAX_PENDING:
                self.queue.popleft()
                self.dropped+=1
            if not self.queue:
                self.next_send=max(self.next_send,time.monotonic()+12)
            self.queue.append((observed,event,len(raw)))
            if self.thread is None:
                self.thread=threading.Thread(target=self._run,name="ScoutInara",daemon=True)
                self.thread.start()
            self.lock.notify_all()

    def _run(self):
        while True:
            with self.lock:
                if self.closed:
                    return
                if not self.queue or self.paused:
                    self.lock.wait()
                    continue
                delay=self.next_send-time.monotonic()
                if delay>0:
                    self.lock.wait(delay)
                    continue
                batch=[]
                total=0
                while self.queue and len(batch)<BATCH and total+self.queue[0][2]<=192*1024:
                    observed,event,size=self.queue.popleft()
                    if not 0<=(utc()-observed).total_seconds()<=600:
                        self.dropped+=1
                        continue
                    batch.append(event)
                    total+=size
                if not batch:
                    continue
                generation,identity,user=self.generation,self.bound,self.user
                self.sending=True
                self.next_send=time.monotonic()+60
            accepted=warnings=0
            issue="No confirmed receipt. Paused to prevent duplicate uploads. Disconnect and reconnect to resume."
            try:
                stored,status=self.store.load()
                if status!="loaded":
                    raise ValueError()
                saved=json.loads(stored)
                revision=self.store.revision()
                with self.lock:
                    if (self.closed or generation!=self.generation or self.identity!=identity
                            or revision!=self.revision or saved["user"]!=user or
                            (saved["name"],saved["fid"])!=identity or tuple(saved["groups"])!=self.groups):
                        raise ValueError()
                _,rows=validate(self.transport(request_for(identity,saved["key"],batch)),len(batch),user)
                accepted=sum(row["eventStatus"] in (200,202) for row in rows.values())
                warnings=sum(row["eventStatus"]==202 for row in rows.values())
                issue="" if accepted==len(batch) else "Some events were rejected. Paused. Disconnect and reconnect to resume."
            except Exception:
                pass  # Never include exception strings or server messages in the UI/log.
            finally:
                with self.lock:
                    self.sending=False
                    if generation==self.generation:
                        self.sent+=accepted
                        self.warnings+=warnings
                        self.dropped+=len(batch)-accepted
                        if accepted:
                            self.last=utc().strftime("%Y-%m-%dT%H:%M:%SZ")
                        if issue:
                            self.issue=issue
                            self.paused=True
                            self.dropped+=len(self.queue)
                            self.queue.clear()
                    self.lock.notify_all()
