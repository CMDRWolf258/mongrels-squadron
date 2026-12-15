"""Classify real offline endpoint responses using Scout's actual delivery parser."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from report_delivery import classify
from dataclasses import asdict
rows=json.load(sys.stdin)
print(json.dumps([asdict(classify("activity",r["payload"],r["status"],r["raw"].encode("utf-8"))) for r in rows]))
