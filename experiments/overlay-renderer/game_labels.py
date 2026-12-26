"""Display-only, field-scoped labels. Never use for keys or gameplay authority."""
import re
from frame_contract import label
from logistics_frame import display_label

# Existing controller dataShipType catalog, plus Scout's explicit new-ship
# aliases. No speculation about unknown IDs.
SHIP_TYPES = {
    'panthermkii': 'Panther Clipper Mk II',
    'caspianexplorer': 'Caspian Explorer',
    'corsair': 'Corsair',
    'type8': 'Type-8 Transporter',
    'type9': 'Type-9 Heavy',
    'type7': 'Type-7 Transporter',
    'type6': 'Type-6 Transporter',
    'type9_military': 'Type-10 Defender',
    'anaconda': 'Anaconda',
    'cutter': 'Imperial Cutter',
    'federation_corvette': 'Federal Corvette',
    'empire_courier': 'Imperial Courier',
    'empire_eagle': 'Imperial Eagle',
    'empire_trader': 'Imperial Clipper',
    'federation_dropship': 'Federal Dropship',
    'federation_dropship_mkii': 'Federal Assault Ship',
    'federation_gunship': 'Federal Gunship',
    'independant_trader': 'Keelback',
    'diamondback': 'Diamondback Scout',
    'diamondbackxl': 'Diamondback Explorer',
    'asp': 'Asp Explorer',
    'asp_scout': 'Asp Scout',
    'krait_mkii': 'Krait Mk II',
    'krait_light': 'Krait Phantom',
    'python_nx': 'Python Mk II',
    'python': 'Python',
    'typex': 'Alliance Chieftain',
    'typex_2': 'Alliance Crusader',
    'typex_3': 'Alliance Challenger',
    'viper': 'Viper Mk III',
    'viper_mkiv': 'Viper Mk IV',
    'cobra_mkiii': 'Cobra Mk III',
    'cobra_mkiv': 'Cobra Mk IV',
    'cobra_mkv': 'Cobra Mk V',
    'mamba': 'Mamba',
    'dolphin': 'Dolphin',
    'belugaliner': 'Beluga Liner',
    'orca': 'Orca',
    'sidewinder': 'Sidewinder',
    'eagle': 'Eagle',
    'hauler': 'Hauler',
    'adder': 'Adder',
    'vulture': 'Vulture',
    'mandalay': 'Mandalay',
    "mediumsmuggler01": "Copperhead",
    "anacondamkii": "Anaconda Mk II",
}

def _key(value):
    return re.sub(r"[^a-z0-9]", "", value.casefold())

SHIP_LABELS={_key(k):v for k,v in SHIP_TYPES.items()}
SHIP_LABELS.update({_key(v):v for v in SHIP_TYPES.values()})

def _readable(value):
    """Only identifier-shaped ASCII strings get separator/case cleanup."""
    value=display_label(value)
    if not value or not value.isascii():return value
    raw=re.sub(r"_name$", "", value.strip("$;"), flags=re.I)
    if "_" not in raw and " " in raw:return value
    raw=re.sub(r"[_]+", " ", raw)
    raw=re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", raw)
    return display_label(" ".join(w[:1].upper()+w[1:] if w.islower() else w for w in raw.split())) or value

def ship_display(value):
    # Already localized labels and player names stay unchanged; this helper
    # is applied only to the ship TYPE field.
    value=label(value)
    if not value:return None
    raw=re.sub(r"_name$", "",value.strip("$;"),flags=re.I)
    if raw.isascii() and _key(raw) in SHIP_LABELS:return SHIP_LABELS[_key(raw)]
    # Unknown readable ship models are not reconstructed or guessed.
    return _readable(value)

def _catalog(*values):
    return {_key(v):v for v in values}

STATES=_catalog("None","Boom","Bust","Civil Liberty","Civil Unrest","Civil War",
    "War","Election","Expansion","Investment","Retreat","Lockdown","Famine",
    "Outbreak","Infrastructure Failure","Pirate Attack","Terrorist Attack",
    "Natural Disaster","Public Holiday","Drought","Technological Leap","Historic Event",
    "Blight","Trade War","Cold War")
GOVERNMENTS=_catalog("Democracy","Dictatorship","Corporate","Communism","Confederacy",
    "Cooperative","Feudal","Patronage","Prison Colony","Theocracy","Criminal","None")
# Existing controller law-and-disorder government display policy.
GOVERNMENTS["anarchy"]="Criminal"
ALLEGIANCES=_catalog("Federation","Empire","Alliance","Independent","Pilots Federation","None")
ECONOMIES=_catalog("Agriculture","Industrial","High Tech","Extraction","Refinery","Tourism",
    "Military","Service","Colony","Terraforming","Prison","Repair","Rescue","None")
COORDINATE_SOURCES=_catalog("Journal","Live Scout","EDSM","Spansh","System Catalog","Journal Coordinates")

def enum_display(value,kind):
    value=display_label(value)
    if not value:return None
    catalogs={"state":STATES,"government":GOVERNMENTS,"allegiance":ALLEGIANCES,
              "economy":ECONOMIES,"coordinateSource":COORDINATE_SOURCES}
    raw=value.strip("$;")
    raw=re.sub(r"^(?:"+{"state":"faction_state|factionstate","government":"government",
                        "allegiance":"allegiance","economy":"economy",
                        "coordinateSource":"coordinate_source"}[kind]+r")_", "", raw, flags=re.I)
    if raw.isascii():
        known=catalogs[kind].get(_key(raw))
        if known:return known
    # Avoid inventing labels for localized prose; clean evident tokens only.
    return _readable(raw) if raw!=value or "_" in raw or " " not in raw else value

def security_display(raw,localized=None):
    """Mirror the controller's established security policy, never guess a level."""
    raw=display_label(raw)
    localized=display_label(localized)
    key=(raw or "").casefold().strip("$;")
    match=re.fullmatch(r"(?:system_security_|galaxy_map_security_)?(high|medium|low)(?:[ _](criminal|lawful|security)| \((criminal|lawful)\))?",key)
    if match:
        level=match.group(1).capitalize()
        qualifier=match.group(2) or match.group(3)
        return level+(" (Criminal)" if qualifier=="criminal" else
                      " (Lawful)" if key.startswith("system_security_") or qualifier=="lawful" else "")
    if key in ("galaxy_map_info_state_anarchy","anarchy"):
        return localized if localized and not localized.startswith("$") else "Anarchy"
    if localized and localized!=raw:return security_display(localized)
    if raw and (raw.startswith("$") or key.startswith(("system_security","galaxy_map"))):return None
    return raw

def government_display(raw,localized=None):
    raw=display_label(raw)
    localized=display_label(localized)
    key=re.sub(r"^government_", "", (raw or "").strip("$;"),flags=re.I).casefold()
    if key in ("anarchy","criminal"):return "Criminal"
    return enum_display(localized if localized and not localized.startswith("$") else raw,"government")
