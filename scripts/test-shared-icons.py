"""Validate checked-in original icon sprite and semantic registry offline."""
from pathlib import Path
import json
import re
from xml.etree import ElementTree as ET
root=Path(__file__).resolve().parents[1]/"shared/icons"
manifest=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
assert manifest["schema"]==1
svg=ET.parse(root/"mongrel.svg").getroot()
ns="{http://www.w3.org/2000/svg}"
assert svg.tag==ns+"svg"
ids=[s.get("id") for s in svg]
assert len(ids)==len(set(ids))==len(manifest["icons"])
assert set(ids)=={r["symbol"] for r in manifest["icons"]}
for row in manifest["icons"]:
    assert re.fullmatch(r"[a-z][a-z0-9-]+",row["id"])
    assert row["symbol"]=="mongrel-"+row["id"]
    assert row["origin"]=="original-mongrel" and row["status"]=="local-original"
    assert row["source"]=="shared/icons/mongrel.svg"
assert all(c["status"]=="review-required" for c in manifest["candidates"])
allowed={ns+x for x in ("svg","symbol","g","path","circle")}
attributes={"id","viewBox","fill","stroke","stroke-width","stroke-linecap","stroke-linejoin","d","cx","cy","r"}
for node in svg.iter():
    assert node.tag in allowed
    assert set(node.attrib)<=attributes
    assert not any("url(" in value.lower() for value in node.attrib.values())
    if node.tag==ns+"symbol":
        assert node.get("viewBox")==manifest["viewBox"] and len(node)>0
print(f"Validated {len(ids)} original shared icon symbols, no external references or scripts.")
