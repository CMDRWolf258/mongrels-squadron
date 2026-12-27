"""Reject arbitrary HTML/CSS input at the experimental appearance boundary."""
from pathlib import Path
import sys
import subprocess
from html.parser import HTMLParser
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
# Every isolated instrument exposes exactly one status element; Discovery
# Alerts uses a deliberately compact banner rather than a header.
from studio_preview import TEMPLATES,preview_html
from studio_layout import default_panel
class StatusNodes(HTMLParser):
    def __init__(self):
        super().__init__();self.stack=[];self.matches=0
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        visible=any(t=="section" and "hidden" not in a for t,a in self.stack)
        chrome=any(t=="header" or "discovery-meta" in a.get("class","").split() for t,a in self.stack)
        if visible and chrome and (set(attrs.get("class","").split())&{"state","status"} or attrs.get("id")=="state"):
            self.matches+=1
        if tag not in {"meta","link","img","input","br","hr","source","wbr","area","base","col","embed","param","track"}:
            self.stack.append((tag,attrs))
    def handle_startendtag(self,tag,attrs): pass
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:];break
for key in TEMPLATES:
    parser=StatusNodes();parser.feed(preview_html(root.parents[1],key,default_panel()))
    assert parser.matches==1,(key,parser.matches)

# The shared function changes only presentation; repeated status writes are
# inert, unknown labels remain neutral, and no text is interpreted as markup.
subprocess.run(["node","-"],input=(root/"shared-status.js").read_text(encoding="utf-8")+"""
const assert=require('node:assert/strict');
let writes=0, stored="";
const chip={matches:()=>true,dataset:{},get textContent(){return stored},set textContent(v){stored=v;writes++}};
for(const [label,tone,emphasis] of [
  ["OFFLINE","neutral","operational"],["NO TARGET","neutral","operational"],
  ["HISTORICAL","neutral","operational"],["LAST OBSERVED","neutral","operational"],
  ["CURRENT","live","source"],["OBSERVED","live","source"],["LOCAL SCAN","live","source"],
  ["LOCAL TELEMETRY","live","source"],["JOURNAL OBSERVED","live","source"],
  ["BODY VERIFIED","live","operational"],["OWNER SCOPED","live","operational"],
  ["OBSERVED HOLD","live","operational"],["TRANSFER TRACKED","live","operational"],
  ["ACTIVE","live","operational"],["ROUTE ACTIVE","live","operational"],
  ["KNOWN SHIP CARGO","attention","operational"],["REFUEL REQUIRED","attention","operational"],
  ["SAVED / UNVERIFIED","attention","operational"],["STALE / UNVERIFIED","attention","operational"],
  ["FAILED","attention","operational"],["CONFIRM WITH RAVEN","attention","operational"],
  ["ARRIVED","positive","operational"],["<b>unknown</b>","neutral","operational"]
]){
  writeOverlayText(chip,label);
  assert.equal(chip.textContent,label);assert.equal(chip.dataset.tone,tone);
  assert.equal(chip.dataset.emphasis,emphasis);
  const before=writes;writeOverlayText(chip,label);assert.equal(writes,before);
}
const other={matches:()=>false,dataset:{},textContent:""};
writeOverlayText(other,"ARRIVED");assert.equal(other.textContent,"ARRIVED");
assert.deepEqual(other.dataset,{});
""",text=True,encoding="utf-8",check=True)
print("All 14 templates accept only reviewed presets, synchronized styling and valid offline scripts; status tones and text-only updates passed.")

runpy.run_path(str(root.parents[1]/"scripts/test-presentation-labels.py"))["run"]()

runpy.run_path(str(root.parents[1]/"scripts/test-overlay-instrument-layout.py"))["run"]()

runpy.run_path(str(root.parents[1]/"scripts/test-overlay-operations-layout.py"))["run"]()
