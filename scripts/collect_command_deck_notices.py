"""Collect distribution notices from the exact installed preview dependencies."""
from importlib.metadata import distribution
from pathlib import Path
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

pending=["pywebview","truststore"]
seen=set()
sections=["Command Deck and native website TLS — installed Python dependency notices",
          "Microsoft Edge WebView2 runtime is supplied by Windows or Microsoft's installer; it is not installed by Scout."]
while pending:
    name=pending.pop()
    key=canonicalize_name(name)
    if key in seen:
        continue
    seen.add(key)
    dist=distribution(name)
    meta=dist.metadata
    parts=[f"\n=== {meta['Name']} {dist.version} ===",
           "License expression: "+str(meta.get("License-Expression") or meta.get("License") or "See included notices")]
    for item in sorted(dist.files or (),key=str):
        if not any(part.lower().startswith(("license","copying","notice","third-party","third_party")) for part in item.parts):
            continue
        path=Path(dist.locate_file(item))
        if path.is_file() and path.stat().st_size<=2*1024*1024:
            parts.extend([str(item),path.read_text(encoding="utf-8",errors="replace")])
    sections.extend(parts)
    for raw in dist.requires or ():
        req=Requirement(raw)
        if req.marker is None or req.marker.evaluate({"extra":""}):
            pending.append(req.name)
output=Path("dist-deck-notices")
output.mkdir(exist_ok=True)
(output/"COMMAND-DECK-NOTICES.txt").write_text("\n".join(sections),encoding="utf-8")
