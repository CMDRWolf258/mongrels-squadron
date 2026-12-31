"""All local. Exercise a real PUB/SUB socket and the read-only lookup server."""
import http.client
import json
from pathlib import Path
import sys
import threading
import time
from datetime import datetime, timezone
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"workers"/"eddn-market"))
from listener import (HTTPServer, Markets, MAX_INFLATED, SCHEMA, handler_for, listen, zmq, zlib)


def sample(market=1001, age=30, version="4.1.0.3", **override):
    instant=datetime.fromtimestamp(time.time()-age,timezone.utc).isoformat()
    def order(name,buy,sell,stock,demand):
        return dict(name=name,buyPrice=buy,sellPrice=sell,meanPrice=60,stock=stock,
                    demand=demand,stockBracket=2,demandBracket=1)
    items=[order("gold",10,5,2000,0),order("silver",100,200,0,4936)] if market==1001 else [
           order("gold",150,200,0,6000),order("silver",10,5,2000,0)]
    return {"$schemaRef":SCHEMA,"header":dict(uploaderID="PRIVATE",softwareName="Fixture",softwareVersion="1",
            gameversion=version,gamebuild="",gatewayTimestamp=datetime.now(timezone.utc).isoformat()),
            "message":{**dict(marketId=market,systemName="Home",stationType="Coriolis",
                stationName="Station "+str(market),timestamp=instant,commodities=items),**override}}


def wire(raw):
    return zlib.compress(json.dumps(raw).encode())


def validation():
    cache=Markets(capacity=2)
    for bad in [b"broken",wire(sample())[:-1],wire(sample())+b"junk",
                zlib.compress(b"a"*(MAX_INFLATED+1)),zlib.compress(b'{"commodity":true,"commodity":42}')]:
        cache.accept(bad)
    for bad in [sample(version="3.8.0.1"),sample(version="CAPI-Legacy-market"),sample(version=""),
                sample(version="4.1.0 beta"),sample(stationType="FleetCarrier"),sample(market=True),
                sample(age=-120),sample(age=87000),sample(timestamp="2026-12-30T02:10:00"),
                sample(commodities=[]),sample(stationName=" "),sample(commodities=[None]),
                {**sample(),"$schemaRef":SCHEMA+"/test"}, {**sample(),"$schemaRef":SCHEMA+"0"}]:
        cache.accept(wire(bad))
    for field,value in [("stock",True),("stock",-1),("buyPrice",2.3),("name","gold"),
                        ("name","_gold"),("sellPrice",None),("stockBracket",4),("demand",1<<40)]:
        bad=sample()
        bad["message"]["commodities"][1][field]=value
        cache.accept(wire(bad))
    assert not cache.by_id and not json.loads(cache.lookup(["1001"]))["online"]
    one=sample(age=60)
    cache.accept(wire(one))
    cache.accept(wire(one))
    cache.accept(wire(sample(age=70)))
    assert cache.stats["olderOrDuplicate"]==2
    reply=cache.lookup(["1001"])
    assert b"PRIVATE" not in reply and b"software" not in reply and b"gatewayTimestamp" not in reply
    assert json.loads(reply)["stations"][0]["orders"]["gold"]==[10,5,2000,0]
    assert json.loads(reply)["stations"][0]["observed"]==int(datetime.fromisoformat(one["message"]["timestamp"]).timestamp()*1000)
    assert not json.loads(cache.lookup(["1001"],now=time.time()+91))["stations"]
    cache.accept(wire(sample(market=1002,version="CAPI-Live-market")))
    cache.accept(wire(sample(market=1003)))
    assert len(cache.by_id)==2 and cache.stats["evicted"]==1 and "1001" not in cache.by_id
    # Oversized lookup responses retain only complete stations.
    with patch("listener.MAX_RESPONSE",1025+len(cache.by_id["1002"][1])):
        limited=json.loads(cache.lookup(["1002","1003"]))
        assert limited["partial"] and limited["stations"]==[json.loads(cache.by_id["1002"][1])]
    assert not json.loads(cache.lookup(["1002","1003"]))["partial"]
    for invalid in [None,{},[1002],["1002","1002"],["0"],["7"]*201]:
        try:
            cache.lookup(invalid)
        except ValueError:
            continue
        raise AssertionError(invalid)
    assert len(cache.by_id)==2
    tiny=Markets(budget=1)
    tiny.accept(wire(sample()))
    assert not tiny.by_id


def roundtrip(node=False):
    cache,stop=Markets(),threading.Event()
    with zmq.Context() as ctx, ctx.socket(zmq.PUB) as publisher:
        publisher.linger=0
        publisher.bind("inproc://market-fixture")
        thread=threading.Thread(target=listen,args=(cache,stop,"inproc://market-fixture"),
                                kwargs={"shared":ctx},daemon=True)
        thread.start()
        try:
            messages=[wire(sample(market=i)) for i in (1001,1002)]
            limit=time.monotonic()+5
            while time.monotonic()<limit and cache.summary()["retained"]!=2:
                publisher.send_multipart([messages[0],wire(sample(market=1004))])
                for m in messages:
                    publisher.send(m)
                time.sleep(.04)
            assert cache.summary()["retained"]==2
        finally:
            stop.set()
            thread.join(2)
        assert not thread.is_alive()
    with HTTPServer(("127.0.0.1",0),handler_for(cache)) as server:
        if node:
            print(server.server_port,flush=True)
            # Only the companion JS test starts this local server.
            server.timeout=2
            end=time.monotonic()+15
            while time.monotonic()<end:
                server.handle_request()
            return
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            for path,content,expected in [("/lookup",{"ids":["1001"]},200),("/lookup",{"ids":[],"name":"X"},400),
                                            ("/write",{"ids":[]},404),("/lookup",{"ids":[1]},400)]:
                conn=http.client.HTTPConnection(*server.server_address,timeout=2)
                conn.request("POST", path, json.dumps(content))
                response=conn.getresponse()
                assert response.status==expected
                data=response.read()
                if expected==200:
                    assert len(json.loads(data)["stations"])==1
                conn.close()
        finally:
            server.shutdown()
            worker.join()


def probe():
    # No raw frames, uploader identifiers or station names in CI logs.
    import subprocess
    cache, stop=Markets(),threading.Event()
    thread=threading.Thread(target=listen,args=(cache,stop),daemon=True)
    # Begin the first lookup during reception. Waiting until the end of
    # the sample would give the existing sources up to 45 seconds to catch up.
    with subprocess.Popen(["node","scripts/compare-eddn-sample.mjs"],stdin=subprocess.PIPE) as child:
        thread.start()
        try:
            deadline=time.monotonic()+45
            seen=set()
            while time.monotonic()<deadline and not stop.wait(0.2):
                with cache.lock:
                    ids=[key for key in cache.by_id if key not in seen][:32]
                if not ids:
                    continue
                for row in json.loads(cache.lookup(ids))["stations"]:
                    seen.add(row["id"])
                    child.stdin.write(json.dumps(row).encode()+b"\n")
                    child.stdin.flush()
        finally:
            stop.set()
            thread.join(3)
            child.stdin.close()
        print(json.dumps(cache.summary()),flush=True)
        try:
            if child.wait(timeout=55):
                raise RuntimeError("Market comparison failed")
        except subprocess.TimeoutExpired:
            child.kill()
            raise


if __name__=="__main__":
    if "--serve" in sys.argv:
        roundtrip(True)
    elif "--probe" in sys.argv:
        probe()
    else:
        validation()
        roundtrip()
        print("EDDN local ZeroMQ, zlib bounds, duplicate, freshness, eviction and HTTP checks passed.")
