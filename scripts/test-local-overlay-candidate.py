"""Pure-data checks for the owner's source-only builder."""
from pathlib import Path
import sys
import tempfile

from build_local_overlay_candidate import LAB, starter_layout
sys.path.insert(0, str(LAB))
from studio_layout import load, save, validate_runtime_profiles, visible_keys

layout = starter_layout()
assert layout["enabled"] is True
assert validate_runtime_profiles(layout) == layout
for profile, instrument in (
    ("combat", "own"), ("navigation", "navigation"),
    ("surface", "miningCompass"), ("exploration", "dss"),
):
    assert set(visible_keys(layout, profile)) == {"logistics", instrument}
    left = layout["profiles"][profile][instrument]
    right = layout["profiles"][profile]["logistics"]
    assert left["x"] + left["width"] <= right["x"]
    assert right["x"] + right["width"] <= 1
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)/"studio-layout.json"
    save(path, layout)
    assert load(path) == layout
print("Owner starter layout validated and round-tripped")
