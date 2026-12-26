"""Reject arbitrary HTML/CSS input at the experimental appearance boundary."""
from pathlib import Path
import sys
import subprocess
root=Path(__file__).resolve().parents[1]/"experiments/overlay-renderer"
sys.path.insert(0,str(root))
from appearance import appearance_html,APPEARANCES,MOTION
import runpy
sync=runpy.run_path(str(root.parents[1]/"scripts/sync-overlay-style.py"))
for name in sync["TEMPLATES"]:
    html=(root/name).read_text(encoding="utf-8")
    script=html.split("<script>",1)[1].split("</script>",1)[0]
    assert script.count("function writeOverlayText(")==1
    subprocess.run(["node","--check","-"],input=script,text=True,encoding="utf-8",check=True)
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
# The shared function changes only presentation; repeated status writes are
# inert, unknown labels remain neutral, and no text is interpreted as markup.
subprocess.run(["node","-"],input=(root/"shared-status.js").read_text(encoding="utf-8")+"""
const assert=require('node:assert/strict');
let writes=0, stored="";
const chip={matches:()=>true,dataset:{},get textContent(){return stored},set textContent(v){stored=v;writes++}};
for(const [label,tone] of [
  ["OFFLINE","neutral"],["NO TARGET","neutral"],["HISTORICAL","neutral"],
  ["LAST OBSERVED","neutral"],["CURRENT","live"],["BODY VERIFIED","live"],
  ["REFUEL REQUIRED","attention"],["STALE / UNVERIFIED","attention"],["FAILED","attention"],
  ["CONFIRM WITH RAVEN","attention"],["ARRIVED","positive"],["<b>unknown</b>","neutral"]
]){
  writeOverlayText(chip,label);
  assert.equal(chip.textContent,label);assert.equal(chip.dataset.tone,tone);
  const before=writes;writeOverlayText(chip,label);assert.equal(writes,before);
}
const other={matches:()=>false,dataset:{},textContent:""};
writeOverlayText(other,"ARRIVED");assert.equal(other.textContent,"ARRIVED");
assert.deepEqual(other.dataset,{});
""",text=True,encoding="utf-8",check=True)
print("All 12 templates accept only reviewed presets, synchronized styling and valid offline scripts; status tones and text-only updates passed.")
