"""Offline mining frame contract regression."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/overlay-renderer"))
from mining_frame import mining_frame, CENTRAL_ADDRESS, CENTRAL_SYSTEM

state = {"system":{"address":CENTRAL_ADDRESS,"name":CENTRAL_SYSTEM},
         "status":{"bodyName":CENTRAL_SYSTEM+" 3 A","latitude":0,"longitude":0,
                   "planetRadius":1000000,"heading":0}}
target = {"systemName":CENTRAL_SYSTEM,"systemAddress":"","body":"3a","signal":2,
          "latitude":0,"longitude":0,"commodity":"Platinum","notes":"private","id":123}
nav = {"targetType":"deposit","target":target,"distance":0,"bearing":0,"relative":0}
center = {**nav,"targetType":"center"}
def project(s=state, n=nav, c=center, **kw):
    return mining_frame(s, **{"connected":True,"age":0,"signal":2,
                               "location_nav":c,"deposit_nav":n,**kw})
frame = project()
assert frame["mining"]["deposit"] == {"commodity":"Platinum","nav":{"distance":0,"bearing":0,"relative":0}}
assert frame["mining"]["center"] == {"nav":{"distance":0,"bearing":0,"relative":0}}
assert not any(k in json.dumps(frame) for k in ('"notes"', '"id"', '"latitude"', '"systemAddress"'))
assert project(age=5.01) == {"schema":1,"connected":False}
assert project(connected=False) == {"schema":1,"connected":False}
assert project(age=-1) == {"schema":1,"connected":False}
assert "mining" not in project({**state,"status":{**state["status"],"bodyName":"Other 3 A"}})
assert "mining" not in project({**state,"system":{**state["system"],"address":"123"}})
assert "deposit" not in project(n={**nav,"target":{**target,"body":"4a"}})["mining"]
assert "deposit" not in project(n={**nav,"target":{**target,"signal":3}})["mining"]
assert "deposit" not in project(n={**nav,"target":{**target,"systemAddress":"123"}})["mining"]
assert "deposit" not in project(n={**nav,"targetType":"center"})["mining"]
assert "deposit" not in project(n={**nav,"target":{**target,"latitude":True}})["mining"]
assert "deposit" not in project(signal=None)["mining"]
no_heading = {**state,"status":{**state["status"],"heading":None}}
assert project(no_heading)["mining"]["deposit"]["nav"] == {"distance":0,"bearing":0}
no_radius = {**state,"status":{**state["status"],"planetRadius":None}}
assert project(no_radius)["mining"]["deposit"] == {"commodity":"Platinum"}
assert "nav" not in project(n={**nav,"distance":float("nan"),"bearing":360})["mining"]["deposit"]
local = {"system":{"name":"Other","address":"123"},"status":{**state["status"],"bodyName":"Other 3 A"}}
local_nav = {**nav,"target":{**target,"systemName":"Other","systemAddress":"123","body":"Other 3 A"}}
assert project(local,local_nav)["mining"]["localOnly"] is True
assert project(local,local_nav)["mining"]["deposit"]["nav"]["distance"] == 0
assert "deposit" not in project(local,{**local_nav,"target":{**local_nav["target"],"body":"3a"}})["mining"]
print("Mining frame contract: scope, signal, zero, freshness, heading, privacy and unknown observations passed")
