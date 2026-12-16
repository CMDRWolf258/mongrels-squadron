"""Carrier director display contract and shared transport regression."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from carrier_frame import carrier_frame,sanitize_carrier
from frame_transport import encode,decode
from host import fixtures

owner="123456"
journey={"carrierId":owner,"status":"active","paused":False,"completedJumps":7,
         "totalJumps":18,"remainingJumps":11,"destination":"Diaba","nextSystem":"Next",
         "remainingDistance":4280,"estimatedTritiumRemaining":1036,
         "cooldown":{"status":"cooldown","remainingSeconds":40,"estimated":False}}
live={"status":"plotted","estimated":True,"remainingSeconds":547,"padStatus":"upcoming",
      "padRemainingSeconds":347,"destinationSystem":"Next","private":"not display"}
def project(**kwargs):
    return carrier_frame(**{"connected":True,"age":0,"owner_id":owner,"journey_id":owner,
                            "live_id":owner,"live":live,"journey":journey,**kwargs})
frame=project()
carrier=frame["carrier"]
assert carrier["route"]["completedJumps"]==7
assert carrier["timing"]=={"status":"plotted","estimated":True,"source":"owner",
    "remainingSeconds":547,"destinationSystem":"Next","padStatus":"upcoming","padRemainingSeconds":347}
assert "carrierId" not in carrier["route"]
assert project(live_id="654321")["carrier"]["timing"]["source"]=="route"
assert "route" not in project(journey_id="654321")["carrier"]
assert "carrier" not in project(owner_id="")
assert "carrier" not in project(age=5.1)
assert project(connected=False)=={"schema":1,"connected":False}
assert "carrier" not in project(live_id="654321",journey_id="654321")
assert project(live={**live,"estimated":False})["carrier"]["timing"]["source"]=="route"
assert "padRemainingSeconds" not in project(live={**live,"padRemainingSeconds":999})["carrier"]["timing"]
assert "route" not in project(journey={**journey,"remainingJumps":12})["carrier"]
assert "route" not in project(journey={**journey,"completedJumps":True})["carrier"]
complete={**journey,"status":"completed","completedJumps":18,"remainingJumps":0,
          "nextSystem":"","remainingDistance":0,"estimatedTritiumRemaining":0}
both=project(journey=complete)["carrier"]
assert both["route"]["completedJumps"]==18 and both["timing"]["status"]=="plotted"
assert both["route"]["remainingDistance"]==0
cancel=project(live={"status":"cancelled","estimated":False,"padStatus":"open"})["carrier"]
assert cancel["timing"]=={"status":"cancelled","estimated":False,"source":"owner"}
assert cancel["route"]["completedJumps"]==7
manual=project(live={},journey={**journey,"cooldown":{"status":"ready","estimated":True,"remainingSeconds":0}})["carrier"]
assert manual["timing"]["estimated"] is True and manual["timing"]["source"]=="route"
for status in ("transit","estimated_cooldown","estimated_ready","unverified"):
    p=project(live={**live,"status":status})["carrier"]
    assert p["route"]["completedJumps"]==7 and p["timing"]["estimated"]
nav=fixtures()[0][0]
combined={**nav,"carrier":carrier}
assert decode(encode(combined))==combined
assert decode(encode({**combined,"carrier":{**carrier,"private":"secret"}}))==combined
assert "carrier" not in decode(encode({**combined,"connected":False}))
assert sanitize_carrier(carrier,True)==carrier
print("Carrier projection: owner scope, route progress, estimated timing, cancellation and transport passed")
