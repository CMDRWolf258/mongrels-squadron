"""Source capture regression without game, Tk or a live Scout."""
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
import ast
import sys
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "experiments/overlay-renderer"))
from surface_observation import SurfaceObservation, OFFLINE

time = [100.]
state = {"system":{"address":"123","name":"Sol"},
         "status":{"bodyName":"Sol 3 A","latitude":0,"longitude":0,"planetRadius":1000,"heading":0}}
source = SimpleNamespace(data=state, connected=True)
app = SimpleNamespace(lock=RLock(), snapshot=source, last_scout_success_monotonic=100.)
observer = SurfaceObservation(app, clock=lambda: time[0])
target = {"systemName":"Sol","systemAddress":"123","body":"Sol 3 A","signal":1,
          "latitude":0,"longitude":0,"commodity":"Platinum"}
nav = {"target":target,"targetType":"deposit","distance":0,"bearing":0,"relative":0}
assert observer.current() == OFFLINE
observer(source,state,1,None,nav)
frame = observer.current()
assert frame["mining"]["deposit"]["nav"]["distance"] == 0
frame["mining"]["deposit"]["nav"]["distance"] = 999
assert observer.current()["mining"]["deposit"]["nav"]["distance"] == 0
observer()
assert observer.current() == OFFLINE
observer(source,state,1,None,nav)
time[0] += 1.1
assert observer.current() == OFFLINE
time[0] = 101.2
app.last_scout_success_monotonic = time[0]
assert observer.current() == OFFLINE
app.snapshot = SimpleNamespace(data=state, connected=True)
observer(source,state,1,None,nav)
assert observer.current() == OFFLINE
observer(app.snapshot,state,1,None,nav)
assert observer.current()["connected"]
app.snapshot.connected = False
assert observer.current() == OFFLINE
app.snapshot.connected = True
app.last_scout_success_monotonic = 95.
observer(app.snapshot,state,1,None,nav)
assert observer.current() == OFFLINE

# Exercise the actual HUD's optional callback boundary without importing Tk
# or instantiating the application and its normal background workers.
tree = ast.parse((root/"downloads/mongrel-hud/mongrel_hud.py").read_text(encoding="utf-8"))
cls = next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="MongrelHudApp")
fn = next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="_notify_surface_preview")
namespace = {}
exec(compile(ast.Module(body=[fn],type_ignores=[]),"<hud observer boundary>","exec"),namespace)
notify = namespace["_notify_surface_preview"]
notify(SimpleNamespace())
calls = []
def failing(*args):
    calls.append(args)
    if args:
        raise RuntimeError("fixture")
notify(SimpleNamespace(surface_preview_observer=failing),source,state)
assert calls == [(source,state),()]
print("Surface capture: latest-only, immutable, snapshot race, hide, expiry, disconnect and optional HUD observer passed")
