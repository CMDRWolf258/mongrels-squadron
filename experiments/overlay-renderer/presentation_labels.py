"""Independent native verification of known body, atmosphere and equipment labels.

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
# Atmospheric codes may omit the word Atmosphere and use compact spelling.
# Preserve any explicit thickness/temperature, rather than inferring either.
GASES = ("Carbon Dioxide", "Carbon Dioxide-Rich", "Ammonia", "Ammonia-Rich", "Ammonia and Oxygen", "Water",
         "Water-Rich", "Methane", "Methane-Rich", "Nitrogen", "Nitrogen-Rich", "Oxygen",
         "Oxygen-Rich", "Helium", "Helium-Rich", "Hydrogen", "Hydrogen-Rich",
         "Sulphur Dioxide", "Sulphur Dioxide-Rich", "Silicate Vapour", "Metallic Vapour",
         "Argon", "Argon-Rich", "Neon", "Neon-Rich")
ATMOSPHERE = _catalog(["No Atmosphere", "Suitable for Water-Based Life", "Suitable for Ammonia-Based Life"])
ATMOSPHERE["none"] = "No Atmosphere"
for prefix in ("", "Thin ", "Thick ", "Hot ", "Hot Thin ", "Hot Thick ", "Thin Hot ", "Thick Hot "):
    for gas in GASES:
        kind = prefix + gas
        text = kind + " Atmosphere"
        for spelling in (kind, kind.replace("Sulphur", "Sulfur"), kind.replace("Vapour", "Vapor")):
            ATMOSPHERE[_key(spelling)] = text
            ATMOSPHERE[_key(spelling + " Atmosphere")] = text

# Exact weapon identities correspond to the existing engineering catalogue.
# The UI never changes journal IDs, grades, loadouts or observations.
WEAPON_TYPES = {
    "wpn_s_pistol_kinetic_sauto": "Karma P-15",
    "wpn_m_assaultrifle_kinetic_fauto": "Karma AR-50",
    "wpn_m_submachinegun_kinetic_fauto": "Karma C-44",
    "wpn_m_launcher_rocket_sauto": "Karma L-6",
    "wpn_m_assaultrifle_laser_fauto": "TK Aphelion",
    "wpn_m_submachinegun_laser_fauto": "TK Eclipse",
    "wpn_s_pistol_laser_sauto": "TK Zenith",
    "wpn_m_sniper_plasma_charged": "Manticore Executioner",
    "wpn_s_pistol_plasma_charged": "Manticore Tormentor",
    "wpn_m_shotgun_plasma_doublebarrel": "Manticore Intimidator",
    "wpn_m_assaultrifle_plasma_fauto": "Manticore Oppressor",
    "humanoid": "Unarmed", "humanoid_unarmed": "Unarmed", "humanoid_fists": "Unarmed",
    "humanoid_empty_hands": "Unarmed", "humanoid_no_weapon": "Unarmed",
    "humanoid_holstered": "Unarmed", "humanoid_none": "Unarmed",
    "unarmed": "Unarmed", "fists": "Unarmed",
}
WEAPON = {_key(k):v for k,v in WEAPON_TYPES.items()} | _catalog(WEAPON_TYPES.values())


def display_label(kind, value):
    if not isinstance(value, str) or not re.fullmatch(r"[\x20-\x7e]+", value) or "<" in value or ">" in value:
        return value
    catalog = {"body": BODY, "atmosphere": ATMOSPHERE, "weapon": WEAPON}.get(kind)
    if catalog is None:
        return value
    token = re.sub(r"^\$|;$", "", value.strip())
    if kind == "weapon":
        token = re.sub(r"_class[1-5]$", "", re.sub(r"_name$", "", token, flags=re.I), flags=re.I)
        known = catalog.get(_key(token))
        if known:
            return known
        if re.fullmatch(r"(?:wpn_|humanoid)[a-z0-9_]+",token,re.I):
            return "Unknown Weapon / Tool"
    return catalog.get(_key(token), value)
