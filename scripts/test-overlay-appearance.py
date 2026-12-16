"""Reject arbitrary HTML/CSS input at the experimental appearance boundary."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"
sys.path.insert(0,str(root))
from appearance import appearance_html,APPEARANCES,MOTION
import runpy
sync=runpy.run_path(str(root.parents[1]/"scripts/sync-overlay-style.py"))
for name in sync["TEMPLATES"]:
    html=(root/name).read_text(encoding="utf-8")
    for appearance in APPEARANCES:
        for motion in MOTION:
            updated=appearance_html(html,appearance,motion)
            assert updated.count('data-appearance="'+appearance+'" data-motion="'+motion+'"')==1
            assert updated.replace(' data-appearance="'+appearance+'" data-motion="'+motion+'"',"",1)==html
    for appearance,motion in (("invalid","system"),('"><script>',"off"),("standard","invalid")):
        try: appearance_html(html,appearance,motion)
        except ValueError: pass
        else: raise AssertionError("unqualified appearance")
assert not sync["sync"]()
print("All nine templates accept only reviewed appearance/motion presets and synchronized styling.")
