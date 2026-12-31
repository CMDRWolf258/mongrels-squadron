"""Public EDDN subscriber. Fixed destination, volatile prices, no upload path."""
import argparse
from collections import Counter, OrderedDict
from contextlib import nullcontext
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import re
import threading
import time
import zlib

import zmq

RELAY = "tcp://eddn.edcd.io:9500"
SCHEMA = "https://eddn.edcd.io/schemas/commodity/3"
MAX_FRAME = 512 * 1024
MAX_INFLATED = 1024 * 1024
MAX_RESPONSE = 2 * 1024 * 1024
MAX_AGE = 86400
MAX_STATIONS = 20000
MAX_BYTES = 48 * 1024 * 1024


class Rejected(ValueError):
    """Only fixed, local reason codes can reach aggregate diagnostics."""


def encode(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate field")
    return result


def label(value):
    return isinstance(value, str) and 0 < len(value) <= 160 and value.isprintable() and bool(value.strip())


def quantity(value):
    return type(value) is int and 0 <= value <= 2147483647


def parse(frame, now):
    if len(frame) > MAX_FRAME:
        raise Rejected("oversize")
    stream = zlib.decompressobj()
    raw = stream.decompress(frame, MAX_INFLATED + 1)
    if not stream.eof or stream.unused_data or len(raw) > MAX_INFLATED:
        raise Rejected("inflateLimit")
    if b"commodity" not in raw:
        return "other", None
    envelope = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    if not isinstance(envelope, dict) or envelope.get("$schemaRef") != SCHEMA:
        return "other", None
    header = envelope["header"]
    version = header.get("gameversion")
    if not isinstance(version, str) or not (version == "CAPI-Live-market" or
            re.fullmatch(r"4(?:\.\d{1,9}){1,4}", version)):
        return "unsupported", None
    row = envelope["message"]
    market, system, station = row["marketId"], row["systemName"], row["stationName"]
    if type(market) is not int or not 0 < market < 2**63 or not label(system) or not label(station):
        raise Rejected("station")
    if "carrier" in str(row.get("stationType", "")).lower() or "carrierDockingAccess" in row:
        return "mobile", None
    stamp = row["timestamp"]
    if not isinstance(stamp, str) or len(stamp) > 40 or "T" not in stamp:
        raise Rejected("timestamp")
    date = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if date.tzinfo is None:
        raise Rejected("timezone")
    observed = int(date.timestamp()*1000)
    if not 0 <= now*1000-observed <= MAX_AGE*1000:
        return "outsideWindow", None
    items = row["commodities"]
    if items == []:
        return "empty", None
    if not isinstance(items, list) or len(items) > 512:
        raise Rejected("items")
    orders = {}
    for item in items:
        symbol = item["name"]
        if not isinstance(symbol, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,100}", symbol):
            raise Rejected("symbol")
        key = symbol.lower().replace("_", "")
        values = [item[k] for k in ("buyPrice", "sellPrice", "stock", "demand")]
        if not key or key in orders:
            raise Rejected("duplicateSymbol")
        for field in ("buyPrice","sellPrice","stock","demand","meanPrice"):
            if not quantity(item[field]):
                raise Rejected(field)
        if any(level != "" and (type(level) is not int or not 0 <= level <= 3)
               for level in (item["stockBracket"], item["demandBracket"])):
            raise Rejected("bracket")
        orders[key] = values
    # No uploader IDs, software, journal metadata, or raw frames survive.
    key = str(market)
    return "market", (key, observed, encode({"id": key, "system": system, "station": station,
                                             "observed": observed, "orders": orders}))


class Markets:
    def __init__(self, capacity=MAX_STATIONS, budget=MAX_BYTES):
        self.capacity, self.budget = capacity, budget
        self.by_id = OrderedDict()
        self.size = 0
        self.stats = Counter()
        self.lock = threading.Lock()
        self.last_market = self.last_frame = 0
        self.started = time.monotonic()
        self.cpu_start = time.process_time()

    def accept(self, frame, now=None):
        now = time.time() if now is None else now
        cause = "structure"
        try:
            reason, item = parse(frame, now)
        except Rejected as exc:
            cause = str(exc)
            reason, item = "invalid", None
        except (zlib.error, ValueError, UnicodeError, KeyError, AttributeError,
                OverflowError, TypeError, OSError, RecursionError):
            reason, item = "invalid", None
        with self.lock:
            self.stats.update(frames=1, compressedBytes=len(frame))
            self.stats[reason] += 1
            if reason != "invalid":
                self.last_frame = now
            else:
                self.stats["rejected_"+cause] += 1
            if not item:
                return
            key, observed, packed = item
            self.last_market = now
            previous = self.by_id.get(key)
            if previous and previous[0] >= observed:
                self.stats["olderOrDuplicate"] += 1
                return
            if len(packed) > self.budget:
                return
            if previous:
                self.size -= len(self.by_id.pop(key)[1])
            while self.by_id and (len(self.by_id) >= self.capacity or self.size + len(packed) > self.budget):
                self.size -= len(self.by_id.popitem(last=False)[1][1])
                self.stats["evicted"] += 1
            self.by_id[key] = (observed, packed)
            self.size += len(packed)
            self.stats["stored"] += 1

    def lookup(self, ids, now=None):
        if (not isinstance(ids, list) or len(ids) > 200 or
                any(not isinstance(k, str) or not re.fullmatch("[1-9][0-9]{0,18}", k) for k in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("ids")
        now = time.time() if now is None else now
        rows, used, truncated = [], 0, False
        with self.lock:
            online = (self.last_market > 0 and 0 <= now-self.last_market <= 300
                      and 0 <= now-self.last_frame <= 90)
            for key in ids if online else ():
                cached = self.by_id.get(key)
                if not cached or not 0 <= now*1000-cached[0] <= MAX_AGE*1000:
                    continue
                used += 1 + len(cached[1])
                if used > MAX_RESPONSE - 1024:
                    truncated = True
                    break
                rows.append(cached[1])
            status = {"online": online, "partial": truncated, "frames": self.stats["frames"],
                      "markets": self.stats["market"], "retained": len(self.by_id),
                      "uptime": int(time.monotonic()-self.started)}
        return encode(status)[:-1] + b',"stations":[' + b",".join(rows) + b"]}"

    def summary(self):
        with self.lock:
            return dict(self.stats, retained=len(self.by_id), payloadBytes=self.size,
                        cpuSeconds=round(time.process_time()-self.cpu_start, 3),
                        seconds=round(time.monotonic()-self.started, 1))


def listen(markets, stop, endpoint=RELAY, *, shared=None):
    with (nullcontext(shared) if shared is not None else zmq.Context()) as context:
        while not stop.is_set():
            try:
                with context.socket(zmq.SUB) as sub:
                    sub.setsockopt(zmq.LINGER, 0)
                    sub.setsockopt(zmq.RCVHWM, 64)
                    sub.setsockopt(zmq.MAXMSGSIZE, MAX_FRAME)
                    sub.setsockopt(zmq.SUBSCRIBE, b"")
                    sub.connect(endpoint)
                    last = time.monotonic()
                    while not stop.is_set():
                        if sub.poll(500):
                            frame = sub.recv()
                            # EDDN uses single-part messages.
                            if sub.getsockopt(zmq.RCVMORE):
                                while sub.getsockopt(zmq.RCVMORE) and not stop.is_set():
                                    sub.recv()
                                continue
                            markets.accept(frame)
                            last = time.monotonic()
                        elif time.monotonic()-last > 90:
                            break
            except zmq.ZMQError:
                pass
            stop.wait(2)


def handler_for(markets):
    class Handler(BaseHTTPRequestHandler):
        timeout = 3

        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != "/lookup" or self.headers.get("Transfer-Encoding"):
                return self.send_error(404)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 8192:
                    raise ValueError("size")
                request = json.loads(self.rfile.read(length), object_pairs_hook=unique)
                if not isinstance(request, dict) or set(request) != {"ids"}:
                    raise ValueError("request")
                payload = markets.lookup(request["ids"])
            except (ValueError, TypeError, OSError, RecursionError):
                return self.send_error(400)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, choices=range(1,121), metavar="SECONDS")
    args = parser.parse_args()
    if args.sample is None:
        # A deadline is required even if the Worker stops ticking.
        deadline = int(os.environ["PILOT_UNTIL"])
        if not 0 < deadline-time.time() <= 86400:
            raise SystemExit("Missing or invalid pilot deadline")
    cache, stop = Markets(), threading.Event()
    worker = threading.Thread(target=listen,args=(cache,stop),daemon=True)
    worker.start()
    try:
        if args.sample:
            stop.wait(args.sample)
        else:
            with HTTPServer(("0.0.0.0",8080),handler_for(cache)) as server:
                server.timeout = 1
                report_at = time.monotonic()+300
                while time.time()<deadline and worker.is_alive():
                    server.handle_request()
                    if time.monotonic()>=report_at:
                        print(json.dumps(cache.summary()),flush=True)
                        report_at=time.monotonic()+300
    finally:
        stop.set()
        worker.join(3)
        print(json.dumps(cache.summary()),flush=True)


if __name__=="__main__":
    main()
