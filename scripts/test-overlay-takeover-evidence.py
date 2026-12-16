"""Pure policy tests: no installed legacy overlay is suppressed."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"))
from takeover_evidence import proof_for,eligible_navigation
from renderer_health import HealthLease,encode_health
from host import fixtures
from frame_transport import OFFLINE

nav=fixtures()[0][0]
proof=proof_for(nav)
assert isinstance(proof,str) and len(proof)==64
row={"loaded":True,"pending":False,"visible":True,"verified":True,"proof":proof}
args={"opt_in":True,"locked":True,"legacy_visible":True,"profile_matches":True,
      "capturing":False,"healthy":True,"row":row,"frame":nav}
assert eligible_navigation(**args)==frozenset(("navcourse",))
for key in ("opt_in","locked","legacy_visible","profile_matches","healthy"):
    assert not eligible_navigation(**{**args,key:False})
assert not eligible_navigation(**{**args,"capturing":True})
for key in ("loaded","visible","verified"):
    assert not eligible_navigation(**{**args,"row":{**row,key:False}})
assert not eligible_navigation(**{**args,"row":{**row,"pending":True}})
assert not eligible_navigation(**{**args,"row":{k:v for k,v in row.items() if k!="proof"}})
assert not eligible_navigation(**{**args,"frame":OFFLINE})
for frame in (fixtures()[1][0],fixtures()[2][0],fixtures()[4][0]):
    assert proof_for(frame) is None
changed={**nav,"navigation":{**nav["navigation"],"nextSystem":"A different system"}}
assert proof_for(changed)!=proof
assert not eligible_navigation(**{**args,"frame":changed})
clock=[0.]
lease=HealthLease(["navigation"],clock=lambda:clock[0])
assert lease.push(encode_health(1,{"navigation":row}))
assert eligible_navigation(**{**args,"row":lease.snapshot()["navigation"]})
clock[0]=2.1
assert not eligible_navigation(**{**args,"row":lease.snapshot().get("navigation")})
for key,bad in (("navigation",{**row,"proof":"invalid"}),("navigation",{**row,"verified":False}),("own",row)):
    try: encode_health(1,{key:bad})
    except ValueError: pass
    else: raise AssertionError("invalid proof accepted")
print("Navigation takeover evidence: opt-in, lock, scope, exact frame, stale lease and legacy-only states passed")
