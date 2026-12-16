"""Bounded local frame channel for the experimental overlay renderer.

No network, credentials, commands or production integration. The producer
passes projected display frames only; the receiver revalidates the shape.
One latest frame, no unbounded queue, no replay after feed expiry.
"""
import json
import math
from threading import Lock
import time
from frame_contract import navigation_frame

MAX_BYTES=16384
MAX_AGE=5.0
OFFLINE={"schema":1,"connected":False,"currentSystem":None}

def sanitize(frame):
    if not isinstance(frame,dict) or type(frame.get("schema")) is not int or frame["schema"]!=1:
        raise ValueError("invalid_frame_schema")
    if type(frame.get("connected")) is not bool:
        raise ValueError("invalid_connection")
    nav=frame.get("navigation")
    if isinstance(nav,dict):
        nav={**nav,"currentSystem":frame.get("currentSystem")}
    state={"system":{"name":frame.get("currentSystem")},"navigation":nav,
           "savedNavigation":frame.get("savedNavigation")}
    return navigation_frame(state,connected=frame["connected"],age=0)

def encode(frame):
    raw=json.dumps(sanitize(frame),ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    if len(raw)>MAX_BYTES:
        raise ValueError("frame_too_large")
    return raw+b"\n"

def decode(raw):
    if not isinstance(raw,bytes) or not raw.endswith(b"\n") or len(raw)>MAX_BYTES+1:
        raise ValueError("invalid_frame_length")
    return sanitize(json.loads(raw))

class LatestFrame:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.lock=Lock()
        self.frame=None
        self.received=None
        self.closed=False
    def push(self,raw):
        try:
            frame=decode(raw)
        except (ValueError,TypeError,UnicodeError,RecursionError):
            self.invalidate()
            return False
        with self.lock:
            if self.closed: return False
            self.frame=frame
            self.received=self.clock()
            return True
    def invalidate(self):
        with self.lock:
            self.frame=None
            self.received=None
    def close(self):
        with self.lock:
            self.closed=True
            self.frame=None
            self.received=None
    def current(self):
        with self.lock:
            age=self.clock()-self.received if self.received is not None else None
            if self.closed or self.frame is None or age is None or not math.isfinite(age) or not 0<=age<=MAX_AGE:
                self.frame=None
                self.received=None
                return dict(OFFLINE)
            # Copy the tiny bounded frame; caller cannot mutate shared state.
            return json.loads(json.dumps(self.frame))

def read_stream(stream,mailbox):
    """Read an inherited binary stream; oversized/truncated/invalid input
    terminates this receiver. EOF removes guidance immediately."""
    try:
        while True:
            raw=stream.readline(MAX_BYTES+2)
            if not raw or not mailbox.push(raw):
                return
    finally:
        mailbox.close()
