"""Versioned, privacy-minimal heartbeat. No telemetry, actions or credentials.

Health is evidence of a responding event loop and reported window state, not
proof of game focus, click-through, correct pixels or safe legacy suppression.
"""
import json
import re
import time
from threading import Lock
from studio_layout import PANELS,UNIFIED_LIMIT

MAX_HEALTH_BYTES=4096
HEALTH_TTL=2.0

def message(sequence,panels):
    return validate({"schema":1,"sequence":sequence,"panels":panels},set(panels))

def validate(data,expected):
    if not isinstance(data,dict) or set(data)!={"schema","sequence","panels"} or type(data["schema"]) is not int or data["schema"]!=1:
        raise ValueError("invalid health schema")
    if type(data["sequence"]) is not int or not 1<=data["sequence"]<=2**53-1:
        raise ValueError("invalid health sequence")
    rows=data["panels"]
    if not isinstance(rows,dict) or set(rows)!=set(expected) or not 1<=len(rows)<=UNIFIED_LIMIT or not set(rows)<=set(PANELS):
        raise ValueError("invalid health panel inventory")
    flags={"loaded","pending","visible","verified"}
    for key,row in rows.items():
        if not isinstance(row,dict) or set(row) not in (flags,flags|{"proof"},flags|{"fault"}) or any(type(row[k]) is not bool for k in flags):
            raise ValueError("invalid health flags")
        if "fault" in row and (row["fault"] is not True or any(row[k] for k in flags)):
            raise ValueError("invalid quarantined panel")
        if "proof" in row and (key!="navigation" or not isinstance(row["proof"],str) or not re.fullmatch(r"[0-9a-f]{64}",row["proof"]) or row["verified"] is not True):
            raise ValueError("invalid navigation proof")
        if row["verified"] and (not row["loaded"] or row["pending"] or not row["visible"]):
            raise ValueError("inconsistent verification")
        if row["visible"] and not row["loaded"]:
            raise ValueError("unloaded visible panel")
    return data

def encode_health(sequence,panels):
    raw=json.dumps(message(sequence,panels),ensure_ascii=True,separators=(",",":")).encode("ascii")
    if len(raw)>MAX_HEALTH_BYTES: raise ValueError("oversize health")
    return raw+b"\n"

class HealthLease:
    def __init__(self,expected,clock=time.monotonic):
        self.expected=frozenset(expected)
        if not 1<=len(self.expected)<=UNIFIED_LIMIT or not self.expected<=set(PANELS):
            raise ValueError("invalid expected panels")
        self.clock=clock
        self.lock=Lock()
        self.sequence=0
        self.received=None
        self.rows={}
        self.closed=False

    def push(self,raw):
        try:
            if not isinstance(raw,bytes) or not raw.endswith(b"\n") or len(raw)>MAX_HEALTH_BYTES+1:
                raise ValueError("invalid health length")
            data=validate(json.loads(raw),self.expected)
        except (ValueError,TypeError,UnicodeError,RecursionError):
            self.close()
            return False
        with self.lock:
            if self.closed: return False
            if data["sequence"]<=self.sequence:
                self.closed=True
                self.rows={}
                self.received=None
                return False
            self.sequence=data["sequence"]
            self.rows=data["panels"]
            self.received=self.clock()
            return True

    def snapshot(self):
        with self.lock:
            age=self.clock()-self.received if self.received is not None else None
            if self.closed or age is None or not 0<=age<=HEALTH_TTL:
                self.rows={}
                self.received=None
                return {}
            return {key:dict(row) for key,row in self.rows.items()}

    def close(self):
        with self.lock:
            self.closed=True
            self.rows={}
            self.received=None

def read_health(stream,lease):
    try:
        while True:
            raw=stream.readline(MAX_HEALTH_BYTES+2)
            if not raw or not lease.push(raw): return
    except (OSError,ValueError):
        pass
    finally:
        lease.close()
