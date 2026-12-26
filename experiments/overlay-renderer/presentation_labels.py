"""Independent native verification of known body/atmosphere display labels.

The renderer's JavaScript and the verifier must agree on exact text. This
module never changes frames, identifiers or presentation authorization.
The presentation regression compares the complete catalog with the JS source.
"""
import re


def _key(value):
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _catalog(values):
    return {_key(value): value for value in values}


BODY = _catalog([
    "High Metal Content Body", "High Metal Content World", "Metal-Rich Body", "Metal-Rich World",
    "Earth-like Body", "Earth-like World", "Water World", "Ammonia World", "Rocky Body", "Rocky World",
    "Rocky Ice Body", "Rocky Ice World", "Icy Body", "Icy World", "Class I Gas Giant", "Class II Gas Giant",
    "Class III Gas Giant", "Class IV Gas Giant", "Class V Gas Giant", "Gas Giant With Water-Based Life",
    "Gas Giant With Ammonia-Based Life", "Water Giant", "Helium-Rich Gas Giant", "Helium Gas Giant",
    "Neutron Star", "Black Hole", "Supermassive Black Hole", "White Dwarf", "Asteroid Cluster",
])
ATMOSPHERE = _catalog(["No Atmosphere"] + [
    prefix + gas + " Atmosphere"
    for prefix in ("", "Thin ", "Thick ")
    for gas in ("Carbon Dioxide", "Carbon Dioxide-Rich", "Ammonia", "Ammonia-Rich", "Water",
                "Water-Rich", "Methane", "Methane-Rich", "Nitrogen", "Nitrogen-Rich", "Oxygen",
                "Oxygen-Rich", "Helium", "Hydrogen", "Sulphur Dioxide", "Silicate Vapour",
                "Metallic Vapour", "Argon", "Argon-Rich", "Neon", "Neon-Rich")
])


def display_label(kind, value):
    if not isinstance(value, str) or not re.fullmatch(r"[\x20-\x7e]+", value):
        return value
    catalog = {"body": BODY, "atmosphere": ATMOSPHERE}.get(kind)
    if catalog is None:
        return value
    token = re.sub(r"^\$|;$", "", value.strip())
    return catalog.get(_key(token), value)
