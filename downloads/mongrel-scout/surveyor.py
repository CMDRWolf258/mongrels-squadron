"""Mongrel Surveyor: local-only, journal-authoritative exploration ledger.

No HTTP, Frontier upload, Cloudflare reads, or dependence on MongrelHUD.
This module intentionally distinguishes the commander's observations from external
catalog intelligence. Values are *experimental estimates*, not sale guarantees.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

SURVEY_EVENTS = frozenset({
    "FSDJump", "Location", "CarrierJump", "FSSDiscoveryScan",
    "FSSAllBodiesFound", "Scan", "SAAScanComplete", "FSSBodySignals",
    "SAASignalsFound", "SellExplorationData", "MultiSellExplorationData",
    "ScanOrganic", "SellOrganicData", "Disembark", "CodexEntry",
})
PLANET_K = {
    "Metal rich body": (21790, 105678),
    "Ammonia world": (96932, 0),
    "Class I gas giant": (1656, 0),
    "Class II gas giant": (9654, 0),
    "High metal content body": (9654, 100677),
    "Water world": (64831, 116295),
    "Earthlike body": (64831, 116295),
}
Q = 0.56591828
MODEL = "eddiscovery-core-equivalent-3.3-plus-apache2-v1"

def _bio_signal_count(body: Mapping[str, Any]) -> int:
    """Frontier FSS/DSS journal biological counts, never a species identification."""
    result = 0
    for signal in body.get("signals") or []:
        if not isinstance(signal, Mapping):
            continue
        kind = _text(signal.get("type")).casefold()
        if "biolog" in kind:
            result += max(0, _int(signal.get("count")) or 0)
    return result


def _hmc_bio_alert(body: Mapping[str, Any]) -> bool:
    planet = _text(body.get("planetClass")).casefold().replace("-", " ")
    return planet in {"high metal content body", "high metal content world"} and _bio_signal_count(body) > 0


def _primary_arrival_star(body: Mapping[str, Any], system_name: str) -> bool:
    """Recognize an arrival star in both single- and multi-star journal naming.

    Frontier Scan's WasDiscovered is *per body*, not a guaranteed system
    first-discovery award. A named "System A" star can be the primary despite
    BodyID != 0; B/C, planets, and other names must never imply system first.
    """
    if not _text(body.get("starType")):
        return False
    name = _text(body.get("name")).casefold()
    system = _text(system_name).casefold()
    if not name or not system:
        return False
    return (_text(body.get("bodyId")) == "0"
            or name == system
            or name == system + " a")


def _live_exploration_alerts(system: Mapping[str, Any],
                             bodies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Correct legacy misclassified live A-star alerts without replaying scans.

    Only reclassify an existing *live visit* alert with original personal
    Scan WasDiscovered=false evidence. Historical stored scans by themselves
    never generate cockpit notifications.
    """
    rows = system.get("explorationAlerts")
    if not isinstance(rows, list):
        return []
    bodies_by_id = {str(b.get("bodyId") or ""): b for b in bodies}
    corrected = []
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        row = raw
        if raw.get("kind") == "first_discovery_body":
            body = bodies_by_id.get(_text(raw.get("bodyId")))
            if (body and body.get("wasDiscovered") is False
                    and body.get("personallyScanned")
                    and _primary_arrival_star(body, _text(system.get("name")))):
                row = dict(raw, kind="first_discovery_system",
                           id="first_discovery_system:" + _text(raw.get("bodyId")))
        corrected.append(row)
    return corrected


DISCOVERY_ALERT_KINDS = ("first_discovery_system", "first_discovery_body", "hmc_bio", "bio_signals", "high_value_body")


def _exploration_alert_counts(system: Mapping[str, Any],
                              bodies: list[dict[str, Any]]) -> dict[str, int]:
    """Lifetime of the current live visit only; adjust a legacy primary-A cue.

    Preserve the counter even when its older detail rows have rolled off the
    local 512-entry cap. An old 32-entry visit can only count what survived.
    """
    kinds = DISCOVERY_ALERT_KINDS
    rows = system.get("explorationAlerts")
    rows = [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
    stored = system.get("explorationAlertCounts")
    if not rows and not stored:
        return {}
    counts = ({kind: max(0, int(stored.get(kind) or 0)) for kind in kinds}
              if isinstance(stored, dict)
              else {kind: sum(row.get("kind") == kind for row in rows) for kind in kinds})
    body_map = {_text(body.get("bodyId")): body for body in bodies}
    for row in rows:
        if row.get("kind") != "first_discovery_body":
            continue
        body = body_map.get(_text(row.get("bodyId")))
        if (body and body.get("wasDiscovered") is False
                and body.get("personallyScanned")
                and _primary_arrival_star(body, _text(system.get("name")))):
            counts["first_discovery_body"] = max(0, counts["first_discovery_body"] - 1)
            counts["first_discovery_system"] += 1
    return {key:value for key,value in counts.items() if key in kinds[:3] or value}


def _record_exploration_alert(system: dict[str, Any], kind: str, body: Mapping[str, Any],
                              timestamp: str, details: Mapping[str, Any] | None = None) -> None:
    """One alert per discovery category/body this visit; bounded local storage."""
    body_id = _text(body.get("bodyId"))
    if not body_id or not timestamp or not _text(body.get("name")) or kind not in DISCOVERY_ALERT_KINDS:
        return
    entries = system.get("explorationAlerts")
    entries = list(entries) if isinstance(entries, list) else []
    alert_id = kind + ":" + body_id
    # A signal may precede the body's class. Upgrade the existing biological
    # entry in place if later journal data identifies it as HMC; never count it twice.
    if kind in {"bio_signals", "hmc_bio"}:
        existing = next((row for row in entries if isinstance(row, dict)
                         and row.get("bodyId") == body_id and row.get("kind") in {"bio_signals","hmc_bio"}), None)
        if existing is not None:
            if existing.get("kind") == "bio_signals" and kind == "hmc_bio":
                counts = system.get("explorationAlertCounts")
                if not isinstance(counts, dict):
                    counts = {key:sum(isinstance(row,dict) and row.get("kind")==key for row in entries)
                              for key in DISCOVERY_ALERT_KINDS}
                counts["bio_signals"] = max(0, int(counts.get("bio_signals") or 0)-1)
                counts["hmc_bio"] = max(0, int(counts.get("hmc_bio") or 0))+1
                system["explorationAlertCounts"] = counts
                existing.update(kind=kind,id=alert_id)
            existing["biologicalSignals"] = max(int(existing.get("biologicalSignals") or 0), _bio_signal_count(body))
            system["explorationAlerts"] = entries
            return
    if any(isinstance(row, Mapping) and row.get("id") == alert_id for row in entries):
        return
    # Backfill counts for a live visit started by the previous Scout release.
    # Stored counts grow independently of the bounded detail log so the
    # number folded beneath the latest 10 stays accurate on large surveys.
    counts = system.get("explorationAlertCounts")
    if not isinstance(counts, dict):
        counts = {key: sum(isinstance(entry, Mapping) and entry.get("kind") == key
                           for entry in entries)
                  for key in DISCOVERY_ALERT_KINDS}
    counts[kind] = max(0, int(counts.get(kind) or 0)) + 1
    system["explorationAlertCounts"] = counts
    entries.append({
        "id": alert_id,
        "kind": kind,
        "bodyId": body_id,
        "name": _text(body.get("name"))[:140],
        "biologicalSignals": _bio_signal_count(body) if kind in {"hmc_bio","bio_signals"} else 0,
        "timestamp": timestamp,
        "isFirstFootfallConfirmed": False,
        "speciesConfirmed": False,
        **(dict(details) if details else {}),
    })
    system["explorationAlerts"] = entries[-512:]



# Frontier journal schema: ScanOrganic(Log/Sample/Analyse), SAASignalsFound.Genuses,
# SellOrganicData.BioData. Source: Frontier Journal Manual v37, Odyssey sections.
# Values below are a deliberately small, individually attributable reference set,
# NOT a complete BioInsights prediction model. Unknown values remain UNKNOWN.
# 2025-26 community references: INARA biological survey reports and ED journal.
# Independently published Vista Genomics base payouts, *not* first-footfall
# bonuses or proof of unclaimed data. Do not treat partial catalog as complete.
BIO_PRICE_SOURCE = "https://ed-dsn.net/en/vista-genomics-values/"
BIO_REFERENCE_VALUES = {
    "Aleoida Arcus": 7252500,
    "Aleoida Coronamus": 6284600,
    "Aleoida Gravis": 12934900,
    "Aleoida Laminiae": 3385200,
    "Aleoida Spica": 3385200,
    "Bacterium Acies": 1000000,
    "Bacterium Alcyoneum": 1658500,
    "Bacterium Aurasus": 1000000,
    "Bacterium Bullaris": 1152500,
    "Bacterium Cerbrus": 1689800,
    "Bacterium Informem": 8418000,
    "Bacterium Tela": 1949000,
    "Bacterium Nebulus": 5289900,
    "Bacterium Vesicula": 1000000,
    "Cactoida Cortexum": 3667600,
    "Cactoida Lapis": 2483600,
    "Cactoida Peperatis": 2483600,
    "Cactoida Pullulanta": 3667600,
    "Cactoida Vermis": 16202800,
    "Clypeus Lacrimam": 8418000,
    "Clypeus Margaritus": 11873200,
    "Clypeus Speculumi": 16202800,
    "Electricae Pluma": 6284600,
    "Fungoida Bullarum": 3703200,
    "Fungoida Gelata": 3330300,
    "Fungoida Setisis": 1670100,
    "Fungoida Stabitis": 2680300,
    "Osseus Cornibus": 1483000,
    "Osseus Discus": 12934900,
    "Osseus Fractus": 4027800,
    "Osseus Pellebantus": 9739000,
    "Osseus Pumice": 3156300,
    "Osseus Spiralis": 2404700,
    "Stratum Araneamus": 2448900,
    "Stratum Cucumisis": 16202800,
    "Stratum Excutitus": 2448900,
    "Stratum Frigus": 2637500,
    "Stratum Laminamus": 2788300,
    "Stratum Limaxus": 1362000,
    "Stratum Paleas": 1362000,
    "Stratum Tectonicas": 19010800,
    "Tubus Conifer": 2415500,
    "Tubus Cavas": 11873200,
    "Tubus Compagibus": 7774700,
    "Tubus Rosarium": 2637500,
    "Tubus Sororibus": 5727600,
    "Tussock Albata": 3252500,
    "Tussock Capillum": 7025800,
    "Tussock Caputus": 3472400,
    "Tussock Catena": 1766600,
    "Tussock Cultro": 1766600,
    "Tussock Divisa": 1766600,
    "Tussock Ignis": 1849000,
    "Tussock Pennata": 5853800,
    "Tussock Pennatis": 1000000,
    "Tussock Propagito": 1000000,
    "Tussock Serrati": 4447100,
    "Tussock Stigmasis": 19010800,
    "Tussock Triticum": 7774700,
    "Tussock Ventusa": 3227700,
    "Tussock Virgam": 14313700,
    # Complete published DSN/Canonn lookup; habitat prediction is a separate catalog.
    "Amphora plant": 1628800,
    "Anemone": 1499900,
    "Bacterium Omentum": 4638900,
    "Bacterium Scopulum": 4934500,
    "Bacterium Verrata": 3897000,
    "Bacterium Volu": 7774700,
    "Bark Mounds": 1471900,
    "Brain Tree": 1593700,
    "Concha Aureolas": 7774700,
    "Concha Biconcavis": 19010800,
    "Concha Labiata": 2352400,
    "Concha Renibus": 4572400,
    "Crystalline Shards": 1628800,
    "Electricae Radialem": 6284600,
    "Fonticulua Campestris": 1000000,
    "Fonticulua Digitos": 1804100,
    "Fonticulua Fluctus": 20000000,
    "Fonticulua Lapida": 3111000,
    "Fonticulua Segmentatus": 19010800,
    "Fonticulua Upupam": 5727600,
    "Frutexa Acus": 7774700,
    "Frutexa Collum": 1639800,
    "Frutexa Fera": 1632500,
    "Frutexa Flabellum": 1808900,
    "Frutexa Flammasis": 10326000,
    "Frutexa Metallicum": 1632500,
    "Frutexa Sponsae": 5988000,
    "Fumerola Aquatis": 6284600,
    "Fumerola Carbosis": 6284600,
    "Fumerola Extremus": 16202800,
    "Fumerola Nitris": 7500900,
    "Recepta Conditivus": 14313700,
    "Recepta Deltahedronix": 16202800,
    "Recepta Umbrux": 12934900,
    "Sinuous Tubers": 1514500,
}
BIO_REFERENCE_MODEL = "dsn-vista-genomics-base-2026-10-published-table-v1"

# Only distances independently established for these genera are exposed.
BIO_GENETIC_DISTANCES_M = {"Stratum": 500, "Bacterium": 500, "Osseus": 800, "Electricae": 1000}


def _biological_name(raw: Any, local: Any = None) -> str:
    # A Frontier $Codex_ token is an identifier, not a human-readable species.
    name = _text(local)
    if name:
        return name[:120]
    value = _text(raw)
    return value[:120] if value and not value.startswith("$") else ""


def _biological_identity(event: Mapping[str, Any]) -> tuple[str, str, str, str]:
    genus_id = _text(event.get("Genus"))[:120]
    species_id = _text(event.get("Species"))[:120]
    genus = _biological_name(genus_id, event.get("Genus_Localised"))
    species = _biological_name(species_id, event.get("Species_Localised"))
    return genus_id, species_id, genus, species


def _biological_genuses(rows: Any) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    if isinstance(rows, list):
        for item in rows[:64]:
            if not isinstance(item, Mapping):
                continue
            token = _text(item.get("Genus"))[:120]
            name = _biological_name(token, item.get("Genus_Localised"))
            if token and not any(x["id"] == token for x in found):
                found.append({"id": token, "name": name})
    return found


def _biological_position(position: Any, *, body_name: str, system_address: str,
                         timestamp: str) -> dict[str, Any] | None:
    """Only attach a live on-foot Status position with matching body/system/time.

    Older journals do not contain authoritative scan coordinates. Unknown
    geometry stays unknown rather than pretending it is ready for next sample.
    """
    if not isinstance(position, Mapping) or not body_name:
        return None
    if (position.get("systemAddress") != system_address or
        _text(position.get("bodyName")).casefold() != body_name.casefold() or
        position.get("onFootOnPlanet") is not True or position.get("hasLatLong") is not True):
        return None
    try:
        t1 = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        t2 = datetime.fromisoformat(_text(position.get("timestamp")).replace("Z", "+00:00"))
        if abs((t1 - t2).total_seconds()) > 15:
            return None
    except (ValueError, TypeError, OverflowError):
        return None
    lat, lon, radius = (_number(position.get(k)) for k in ("latitude", "longitude", "planetRadius"))
    if lat is None or lon is None or radius is None or not (-90 <= lat <= 90 and -180 <= lon <= 180 and radius > 0):
        return None
    return {"latitude": lat, "longitude": lon, "radius": radius, "observedAt": _text(position.get("timestamp"))}


def _bio_active_species_id(body: Mapping[str, Any]) -> str:
    """Upgrade old local records without resuming abandoned specimens on new data.

    Pre-feature SQLite bodies do not have bioActiveSpeciesId. Use the latest
    incomplete record exactly once as the best supported prior active scan.
    After any new Log/Analyse the explicit marker is authoritative.
    """
    if "bioActiveSpeciesId" in body:
        return _text(body.get("bioActiveSpeciesId"))
    rows = body.get("bioSamples")
    if not isinstance(rows, Mapping):
        return ""
    partial = [(key, row) for key, row in rows.items()
               if isinstance(row, Mapping) and not row.get("completed")
               and 0 < int(row.get("samples") or 0) < 3]
    if not partial:
        return ""
    return str(max(partial, key=lambda pair: _text(pair[1].get("lastScanAt")))[0])


def _biological_apply(body: dict[str, Any], event: Mapping[str, Any],
                      position: Any, system_address: str, timestamp: str) -> None:
    genus_id, species_id, genus, species = _biological_identity(event)
    kind = _text(event.get("ScanType")).casefold()
    if not species_id or kind not in {"log", "sample", "analyse"}:
        return
    rows = body.get("bioSamples")
    rows = dict(rows) if isinstance(rows, dict) else {}
    if "bioActiveSpeciesId" not in body:
        body["bioActiveSpeciesId"] = _bio_active_species_id(body)
    # The genetic sampler carries one active species. A new first sample
    # discards any earlier unfinished species; completed organisms remain.
    if kind == "log" and body.get("bioActiveSpeciesId") != species_id:
        rows = {key: value for key, value in rows.items()
                if isinstance(value, dict) and value.get("completed")}
    if kind == "log":
        body["bioActiveSpeciesId"] = species_id
    if kind == "sample" and body.get("bioActiveSpeciesId") != species_id:
        return  # no first scan of this species, do not resurrect abandoned work
    # Species token is stable across localization changes; one species/body.
    record = dict(rows.get(species_id) or {})
    if record.get("completed") and kind != "analyse":
        return
    progress = {"log": 1, "sample": 2, "analyse": 3}[kind]
    existing = int(record.get("samples") or 0)
    if kind == "sample" and existing < 1:
        # Missing first journal sample: stage is not independently proven.
        progress = 0
    elif kind == "analyse":
        progress = 3  # completion is authoritative even if earlier events missing
    record.update({
        "genusId": genus_id, "speciesId": species_id, "genus": genus,
        "species": species, "variant": _biological_name(event.get("Variant"), event.get("Variant_Localised")),
        "samples": max(existing, progress),
        "completed": kind == "analyse" or bool(record.get("completed")),
        "lastScanAt": timestamp,
        "estimatedBaseValue": BIO_REFERENCE_VALUES.get(species),
        "valuationSource": BIO_REFERENCE_MODEL if species in BIO_REFERENCE_VALUES else "unknown",
        "geneticDistanceMeters": BIO_GENETIC_DISTANCES_M.get(genus),
    })
    place = _biological_position(position, body_name=_text(body.get("name")),
                                 system_address=system_address, timestamp=timestamp)
    if place and kind in {"log", "sample", "analyse"}:
        positions = list(record.get("samplePositions") or [])
        if len(positions) < 3:
            positions.append(place)
            record["samplePositions"] = positions
    rows[species_id] = record
    body["bioSamples"] = rows
    if kind == "analyse":
        body["bioActiveSpeciesId"] = None



# Curated original interoperability rules from public species habitat references.
# This is NOT copied from any GPL/AGPL predictor or its bundled database.
# Explicit source URLs are exposed to the HUD and tests. More biological genera
# will be added as habitat parameters are independently corroborated.
BIO_HABITAT_VERSION = "mongrel-habitats-2026-10-stage4-v1"
BIO_HABITAT_SOURCES = {
    "Stratum": "https://ed-dsn.net/en/stratum_en/",
    "Aleoida": "https://ed-dsn.net/en/aleoida_en/",
    "Osseus": "https://ed-dsn.net/en/osseus_en/",
    "Clypeus": "https://ed-dsn.net/en/clypeus_en/",
    "Electricae": "https://ed-dsn.net/en/electricae_en/",
    "Bacterium": "https://ed-dsn.net/en/bacterium_en/",
    "Cactoida": "https://ed-dsn.net/en/cactoida_en/",
    "Fungoida": "https://ed-dsn.net/en/fungoida_en/",
    "Tubus": "https://ed-dsn.net/en/tubus_en/",
    "Tussock": "https://ed-dsn.net/en/tussock_en/",
}
# Planet classes and atmospheres are canonicalized by _bio_atmosphere/_bio_world.
# A "None" criterion means unknown/unrestricted, NOT an assertion of absence.
# Upper bounds are inclusive as community tables commonly state "between".
# Worlds: H=high metal content, R=rocky, RI=rocky ice, I=icy.
# Atmos: CO2=carbon dioxide, NH3=ammonia, H2O=water,
# SO2=sulphur dioxide, O2=oxygen, AR=argon, N2=nitrogen, CH4=methane,
# HE=helium, NE=neon. Rich atmospheres map to the same gas family.
BIO_HABITAT_RULES = [
    # genus, species, worlds, atmospheres, min K, max K, max g, extra constraint
    ("Stratum", "Tectonicas", "H", "CO2 NH3 H2O SO2 O2", 165, None, None, ""),
    ("Stratum", "Araneamus", "R", "SO2", 165, None, None, ""),
    ("Stratum", "Cucumisis", "R", "SO2 CO2", 190, None, None, ""),
    ("Stratum", "Excutitus", "R", "SO2 CO2", 165, 190, None, ""),
    ("Stratum", "Frigus", "R", "SO2 CO2", 190, None, None, ""),
    ("Stratum", "Laminamus", "R", "NH3", 165, None, None, ""),
    ("Stratum", "Limaxus", "R", "SO2 CO2", 165, 190, None, ""),
    ("Stratum", "Paleas", "R", "NH3 H2O CO2", None, None, None, ""),
    ("Aleoida", "Arcus", "R H", "CO2", 175, 180, 0.27, ""),
    ("Aleoida", "Coronamus", "R H", "CO2", 180, 190, 0.27, ""),
    ("Aleoida", "Gravis", "R H", "CO2", 190, 195, 0.27, ""),
    ("Aleoida", "Laminiae", "R H", "NH3", None, None, 0.27, ""),
    ("Aleoida", "Spica", "R H", "NH3", None, None, 0.27, ""),
    ("Osseus", "Cornibus", "R H", "CO2", 180, 195, 0.27, ""),
    ("Osseus", "Discus", "R H", "H2O", None, None, 0.27, ""),
    ("Osseus", "Fractus", "R H", "CO2", 180, 190, 0.27, ""),
    ("Osseus", "Pellebantus", "R H", "CO2", 190, 195, 0.27, ""),
    ("Osseus", "Pumice", "R H RI", "CH4 AR N2", None, None, 0.27, ""),
    ("Osseus", "Spiralis", "R H", "NH3", None, None, 0.27, ""),
    ("Clypeus", "Lacrimam", "R H", "CO2 H2O", 190, None, 0.27, ""),
    ("Clypeus", "Margaritus", "R H", "CO2 H2O", 190, None, 0.27, ""),
    ("Clypeus", "Speculumi", "R H", "CO2 H2O", 190, None, 0.27, "parent_star_distance"),
    ("Electricae", "Pluma", "I", "HE NE AR", None, None, 0.27, "parent_star_luminosity"),
    # Deep Space Network individual species summaries, uncertainty-aware.
    ("Bacterium", "Acies", "*", "NE", None, None, None, ""),
    ("Bacterium", "Alcyoneum", "*", "NH3", None, None, None, ""),
    ("Bacterium", "Aurasus", "*", "CO2", None, None, None, ""),
    ("Bacterium", "Bullaris", "*", "CH4", None, None, None, ""),
    ("Bacterium", "Cerbrus", "*", "H2O SO2", None, None, None, ""),
    ("Bacterium", "Informem", "*", "N2", None, None, None, ""),
    ("Bacterium", "Nebulus", "*", "HE", None, None, None, ""),
    ("Bacterium", "Vesicula", "*", "AR", None, None, None, ""),
    ("Bacterium", "Tela", "*", "*", None, None, None, "tela_volcanism"),
    # Volcanic species are deferred until sufficiently precise volcanic class
    # matching; a mere 'has volcanism' flag is not a verified match.
    ("Cactoida", "Cortexum", "R H", "CO2", 180, 195, 0.27, ""),
    ("Cactoida", "Lapis", "R H", "NH3", None, None, 0.27, ""),
    ("Cactoida", "Peperatis", "R H", "NH3", None, None, 0.27, ""),
    ("Cactoida", "Pullulanta", "R H", "CO2", 180, 195, 0.27, ""),
    ("Cactoida", "Vermis", "R H", "H2O", None, None, 0.27, ""),
    ("Fungoida", "Bullarum", "*", "AR", None, None, 0.27, ""),
    ("Fungoida", "Gelata", "*", "CO2 H2O", None, None, 0.27, ""),
    ("Fungoida", "Setisis", "*", "NH3 CH4", None, None, 0.27, ""),
    ("Fungoida", "Stabitis", "*", "CO2 H2O", None, None, 0.27, ""),
    # Tubus: thin atmosphere and very low gravity, source DSN Tubus.
    ("Tubus", "Cavas", "R", "CO2", 160, 190, 0.15, ""),
    ("Tubus", "Compagibus", "R", "CO2", 160, 190, 0.15, ""),
    ("Tubus", "Conifer", "R", "CO2", 160, 190, 0.15, ""),
    ("Tubus", "Rosarium", "R", "NH3", 160, None, 0.15, ""),
    ("Tubus", "Sororibus", "H", "NH3 CO2", 160, 190, 0.15, ""),
    # Tussock: rocky worlds only, low gravity; temperature-specific CO2 forms.
    ("Tussock", "Albata", "R", "CO2", 175, 180, 0.27, ""),
    ("Tussock", "Capillum", "R", "CH4 AR", None, None, 0.27, ""),
    ("Tussock", "Caputus", "R", "CO2", 180, 190, 0.27, ""),
    ("Tussock", "Catena", "R", "NH3", None, None, 0.27, ""),
    ("Tussock", "Cultro", "R", "NH3", None, None, 0.27, ""),
    ("Tussock", "Divisa", "R", "NH3", None, None, 0.27, ""),
    ("Tussock", "Ignis", "R", "CO2", 160, 170, 0.27, ""),
    ("Tussock", "Pennata", "R", "CO2", 145, 155, 0.27, ""),
    ("Tussock", "Pennatis", "R", "CO2", None, 195, 0.27, ""),
    ("Tussock", "Propagito", "R", "CO2", None, 195, 0.27, ""),
    ("Tussock", "Serrati", "R", "CO2", 170, 175, 0.27, ""),
    ("Tussock", "Stigmasis", "R", "SO2", None, None, 0.27, ""),
    ("Tussock", "Triticum", "R", "CO2", 190, 195, 0.27, ""),
    ("Tussock", "Ventusa", "R", "CO2", 155, 160, 0.27, ""),
    ("Tussock", "Virgam", "R", "H2O", None, None, 0.27, ""),
]

BIO_GENETIC_DISTANCES_M.update({
    "Aleoida": 150, "Cactoida": 300, "Clypeus": 150,
    "Concha": 150, "Fonticulua": 500, "Frutexa": 150,
    "Fumerola": 100, "Fungoida": 300, "Recepta": 150,
    "Tubus": 800, "Tussock": 200,
})
BIO_DISTANCE_SOURCE = "https://github-wiki-see.page/m/njthomson/SrvSurvey/wiki/Organic-Scanning"


def _bio_world(planet: str) -> str:
    normalized = _text(planet).casefold().replace("-", " ")
    return {
        "high metal content body": "H",
        "high metal content world": "H",
        "rocky body": "R", "rocky world": "R",
        "rocky ice body": "RI", "rocky ice world": "RI",
        "rocky icy body": "RI", "icy body": "I", "icy world": "I",
    }.get(normalized, "")


def _bio_atmosphere(value: Any) -> tuple[str, bool | None]:
    """Parse Frontier descriptive Atmosphere or compact AtmosphereType."""
    raw = _text(value).casefold().replace("-", " ").replace("_", " ").strip()
    if not raw:
        return "", None
    if raw in {"no atmosphere", "none", "noatmosphere"}:
        return "", False
    thin = True if "thin" in raw.split() else False if "thick" in raw.split() else None
    for token in ("atmosphere", "rich", "hot", "thin", "thick"):
        raw = raw.replace(token, " ")
    key = "".join(raw.split()).replace("sulfur", "sulphur")
    return {
        "carbondioxide": "CO2", "ammonia": "NH3", "water": "H2O",
        "sulphurdioxide": "SO2", "oxygen": "O2", "argon": "AR",
        "nitrogen": "N2", "methane": "CH4", "helium": "HE", "neon": "NE",
    }.get(key, ""), thin


def _bio_gas_evidence(body: Mapping[str, Any]) -> tuple[str, bool | None]:
    # AtmosphereType names the gas but cannot prove thin/thick atmosphere.
    gas, thin = _bio_atmosphere(body.get("atmosphere"))
    typed, _ = _bio_atmosphere(body.get("atmosphereType"))
    if not gas:
        gas = typed
    if not gas:
        composition = body.get("atmosphereComposition")
        if isinstance(composition, list):
            eligible = [x for x in composition if isinstance(x, Mapping)
                        and _number(x.get("Percent")) is not None]
            eligible.sort(key=lambda x: _number(x.get("Percent")) or 0, reverse=True)
            if eligible and (_number(eligible[0].get("Percent")) or 0) >= 50:
                gas, _ = _bio_atmosphere(eligible[0].get("Name"))
    return gas, thin


def _bio_predict(body: Mapping[str, Any]) -> dict[str, Any]:
    """Pure bounded advisory; never asserts a first footfall or identified species.

    Observed Frontier SAASignalsFound genera narrow the candidates, but the
    species remain unconfirmed until a ScanOrganic observation.
    """
    genera = body.get("biologicalGenuses") if isinstance(body.get("biologicalGenuses"), list) else []
    observed = {
        _text(row.get("name")).casefold() for row in genera
        if isinstance(row, Mapping) and _text(row.get("name"))
    }
    samples = body.get("bioSamples") if isinstance(body.get("bioSamples"), Mapping) else {}
    confirmed_species = {
        _text(row.get("genus")).casefold(): _text(row.get("species"))
        for row in samples.values() if isinstance(row, Mapping)
        and _text(row.get("genus")) and _text(row.get("species"))
    }
    count = _bio_signal_count(body)
    # No Frontier biological evidence: do not generate speculative suggestions.
    if count <= 0 and not observed and not confirmed_species:
        return {"status": "no_biological_evidence", "candidates": [], "ruleCoverage": "partial"}

    world, atmosphere = _bio_world(body.get("planetClass")), _bio_gas_evidence(body)
    gas, thin = atmosphere
    temperature = _number(body.get("surfaceTemperature"))
    gravity_ms2 = _number(body.get("surfaceGravity"))
    gravity_g = gravity_ms2 / 9.80665 if gravity_ms2 is not None else None
    candidates: list[dict[str, Any]] = []
    for genus, epithet, worlds, gases, low, high, max_gravity, extra in BIO_HABITAT_RULES:
        if observed and genus.casefold() not in observed:
            continue
        if genus.casefold() in confirmed_species:
            continue
        missing: list[str] = []
        if world:
            if worlds != "*" and world not in worlds.split():
                continue
        else:
            missing.append("planet_class")
        if thin is False:
            continue
        if thin is None:
            missing.append("thin_atmosphere")
        if gas:
            if gases != "*" and gas not in gases.split():
                continue
        else:
            missing.append("atmosphere_gas")
        # Fungoida Gelata/Stabitis require 180-195 K with CO2 but not water.
        effective_high = high
        if genus == "Fungoida" and epithet in {"Gelata", "Stabitis"}:
            if gas == "CO2":
                low, effective_high = 180, 195
            elif not gas:
                missing.append("atmosphere_dependent_temperature")
        # Stratum Paleas needs >165 K under NH3/CO2, but is also recorded
        # under water atmospheres without a confirmed minimum threshold.
        # An unknown gas must not be promoted to an unconditional prediction.
        effective_low = 165 if genus == "Stratum" and epithet == "Paleas" and gas in {"NH3", "CO2"} else low
        if genus == "Stratum" and epithet == "Paleas" and not gas:
            missing.append("atmosphere_dependent_temperature")
        if temperature is None:
            if effective_low is not None or effective_high is not None:
                missing.append("surface_temperature")
        else:
            if effective_low is not None and temperature < effective_low:
                continue
            if effective_high is not None and temperature > effective_high:
                continue
        if max_gravity is not None:
            if gravity_g is None:
                missing.append("surface_gravity")
            elif gravity_g > max_gravity:
                continue
        if extra == "tela_volcanism":
            volcanic = _text(body.get("volcanism")).casefold()
            if not volcanic:
                missing.append("volcanism_type")
            elif volcanic in {"no volcanism", "none"}:
                continue
            elif not any(kind in volcanic for kind in ("helium", "iron", "silicate", "ammonia")):
                continue
        elif extra:
            missing.append(extra)  # unverified parent-star conditions
        if body.get("landable") is False:
            continue
        if body.get("landable") is None:
            missing.append("landability")
        name = genus + " " + epithet
        candidates.append({
            "genus": genus, "species": name,
            "status": "compatible" if not missing else "insufficient_data",
            "missing": missing,
            "estimatedBase": BIO_REFERENCE_VALUES.get(name),
            "geneticDistanceMeters": BIO_GENETIC_DISTANCES_M.get(genus),
            "sourceUrl": BIO_HABITAT_SOURCES[genus],
            "baseValueSourceUrl": BIO_PRICE_SOURCE if name in BIO_REFERENCE_VALUES else None,
        })
    # Highest known-value candidates first, but UNKNOWN values never mean zero.
    candidates.sort(key=lambda row: (
        row["status"] != "compatible",
        -(row["estimatedBase"] or 0),
        row["species"],
    ))
    return {
        "status": (
            "observed_species" if confirmed_species else
            "dss_genus_filtered" if observed else "signal_based"
        ),
        "candidates": candidates[:40],
        "candidateCount": len(candidates),
        "ruleCoverage": "partial",  # 10 genera, still missing region/star/volcanic rules
        "knownGenera": sorted(BIO_HABITAT_SOURCES),
        "model": BIO_HABITAT_VERSION,
        "planetEvidence": {
            "world": world or None, "atmosphereGas": gas or None,
            "thinAtmosphere": thin, "temperatureK": temperature,
            "gravityG": round(gravity_g, 4) if gravity_g is not None else None,
        },
        "valueBounds": None,   # partial species coverage => cannot safely cap earnings
        "firstFootfallBonus": "unknown_not_claimed",
    }


def _bio_species_by_genus(body: Mapping[str, Any], prediction: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """DSS genus roster with per-genus *partial model* payout ranges.

    Species become exact only from a matching CodexEntry/ScanOrganic event.
    Unmodeled genera are still shown, with unknown values.
    """
    if prediction is None:
        prediction = _bio_predict(body)
    candidates = prediction.get("candidates") or []
    observed = body.get("biologicalGenuses") if isinstance(body.get("biologicalGenuses"), list) else []
    roster = {_text(g.get("name")): _text(g.get("id")) for g in observed
              if isinstance(g, Mapping) and _text(g.get("name"))}
    if not roster:
        roster = {str(c.get("genus")): "" for c in candidates if c.get("genus")}
    sample_records = body.get("bioSamples") if isinstance(body.get("bioSamples"), dict) else {}
    identified = body.get("bioIdentified") if isinstance(body.get("bioIdentified"), dict) else {}
    for rec in sample_records.values():
        if isinstance(rec, Mapping) and _text(rec.get("genus")):
            roster[_text(rec.get("genus"))] = _text(rec.get("genusId"))
    for genus in identified:
        roster.setdefault(genus, "")
    result = []
    for genus in sorted(roster, key=str.casefold):
        records = [dict(r) for r in sample_records.values() if isinstance(r, Mapping)
                   and _text(r.get("genus")).casefold() == genus.casefold()]
        active = next((r for r in records if not r.get("completed") and
                       _text(r.get("speciesId")) == _bio_active_species_id(body)), None)
        complete = next((r for r in records if r.get("completed")), None)
        codex = identified.get(genus)
        exact = active or complete or (dict(codex) if isinstance(codex, dict) else None)
        if exact:
            name = _text(exact.get("species"))
            base = BIO_REFERENCE_VALUES.get(name)
            sample_complete = bool(complete)
            result.append({"genus": genus, "species": name,
                           "exact": True, "identification": exact.get("source", "ScanOrganic"),
                           "variant": _text(exact.get("variant")),
                           "sampleComplete": sample_complete,
                           "sampleStatus": ("completed" if sample_complete else
                                            "sampling" if active else "identified"),
                           "minBase": base, "maxBase": base,
                           "rangeCoverage": "identified_species"})
            continue
        matching = [c for c in candidates if _text(c.get("genus")).casefold() == genus.casefold()]
        values = [c["estimatedBase"] for c in matching if type(c.get("estimatedBase")) is int]
        # Genus values exist independently of habitat predictions. For a
        # currently-unmodeled genus, use the *unfiltered published* genus
        # range, never claim those species are environmentally compatible.
        fallback = not matching and not values
        if fallback:
            values = [price for species, price in BIO_REFERENCE_VALUES.items()
                      if species.split(" ", 1)[0].casefold() == genus.casefold()]
        result.append({"genus": genus, "species": None, "exact": False,
                       "minBase": min(values) if values else None,
                       "maxBase": max(values) if values else None,
                       "rangeCoverage": (
                           "partial_habitat_catalog" if matching
                           else "unfiltered_published_genus" if values
                           else "unmodeled_genus"
                       ),
                       "possibleSpecies": len(matching) if matching else None})
    return result


def _bio_codex_identity(event: Mapping[str, Any]) -> tuple[str, str] | None:
    """Resolve localized 'Species - Variant' to known, valued species."""
    if _text(event.get("Category")) != "$Codex_Category_Biology;":
        return None
    localized = _text(event.get("Name_Localised")).strip()
    if not localized:
        return None
    for name in sorted(BIO_REFERENCE_VALUES, key=len, reverse=True):
        if localized.casefold() == name.casefold():
            return name, ""
        for delimiter in (" - ", " – ", " — "):
            if localized.casefold().startswith((name + delimiter).casefold()):
                variant = localized[len(name + delimiter):].strip()
                if variant:
                    return name, variant
    return None


def _bio_record_codex(body: dict[str, Any], event: Mapping[str, Any]) -> None:
    """Frontier Codex variants identify species without genetic samples.

    Not all repeated composition scans generate a fresh CodexEntry.
    """
    identity = _bio_codex_identity(event)
    if not identity:
        return
    name, variant = identity
    genus = name.split(" ", 1)[0]
    documented = body.get("biologicalGenuses")
    if not (isinstance(documented, list) and any(
        _text(g.get("name")).casefold() == genus.casefold() for g in documented if isinstance(g, Mapping)
    )) and _bio_signal_count(body) <= 0:
        return
    identified = body.get("bioIdentified") if isinstance(body.get("bioIdentified"), dict) else {}
    identified[genus] = {
        "species": name, "variant": variant,
        "source": "Frontier CodexEntry", "identifiedAt": _text(event.get("timestamp")),
        "entryId": event.get("EntryID"),
    }
    body["bioIdentified"] = identified


def _biological_opportunity(body: Mapping[str, Any]) -> dict[str, Any] | None:
    count = _bio_signal_count(body)
    samples = body.get("bioSamples") if isinstance(body.get("bioSamples"), dict) else {}
    genera = body.get("biologicalGenuses") if isinstance(body.get("biologicalGenuses"), list) else []
    if not count and not genera and not samples:
        return None
    confirmed = [dict(x) for x in genera if isinstance(x, Mapping)]
    current = [dict(x) for x in samples.values() if isinstance(x, Mapping)]
    hmc = _text(body.get("planetClass")).casefold() in {"high metal content body", "high metal content world"}
    contains_stratum = any("stratum" in _text(g.get("name")).casefold() for g in confirmed)
    for sample in current:
        # Revalue historical SQLite records on read: a specimen completed
        # before its species entered the price catalog must not stay UNKNOWN.
        latest_base = BIO_REFERENCE_VALUES.get(_text(sample.get("species")))
        if latest_base is not None:
            sample["estimatedBaseValue"] = latest_base
            sample["valuationSource"] = BIO_REFERENCE_MODEL
        footfall_likely = body.get("ourFirstFootfall") is True
        base = sample.get("estimatedBaseValue")
        sample["footfallStatus"] = (
            "first_footfall_indicated" if footfall_likely else
            "previous_footfall_recorded" if body.get("wasFootfalled") is True else
            "unverified"
        )
        # FIRST LOGGED (5x total) is not guaranteed by first footfall.
        sample["firstLoggedBonusEstimate"] = base * 4 if isinstance(base, int) and footfall_likely else None
        sample["firstLoggedTotalEstimate"] = base * 5 if isinstance(base, int) and footfall_likely else None
        sample["bonusStatus"] = "possible_first_logged_not_guaranteed" if footfall_likely else "unverified"
    prediction = _bio_predict(body)
    return {
        "footfallStatus": (
            "first_footfall_indicated" if body.get("ourFirstFootfall") is True else
            "previous_footfall_recorded" if body.get("wasFootfalled") is True else
            "unverified"
        ),
        "bodyId": _text(body.get("bodyId")),
        "bodyName": _text(body.get("name")),
        "signals": count,
        "confirmedGenuses": confirmed,
        "sampledSpecies": current,
        "activeSpeciesId": _bio_active_species_id(body),
        "genusOverview": _bio_species_by_genus(body, prediction),
        "identification": "dss_genuses_confirmed" if confirmed else "species_observed" if current else "signals_only",
        "hmcBiologicalOpportunity": hmc and count > 0,
        "possibleStratum": hmc and count > 0 and not confirmed,
        "confirmedStratumGenus": contains_stratum,
        "predictionCertainty": "species_confirmed" if current else "genus_confirmed_species_unknown" if confirmed else "unresolved",
        "estimatedCompleteBase": sum(int(x.get("estimatedBaseValue") or 0) for x in current if x.get("completed")),
        "knownValueCoverage": sum(bool(x.get("completed") and x.get("estimatedBaseValue") is not None) for x in current),
        "prediction": prediction,
    }


def _biological_sale_rows(event: Mapping[str, Any]) -> tuple[list[dict[str, Any]], int, int]:
    entries = event.get("BioData")
    base = bonus = 0
    rows: list[dict[str, Any]] = []
    if not isinstance(entries, list):
        return [], 0, 0
    for item in entries[:300]:
        if not isinstance(item, Mapping):
            continue
        value, extra = _int(item.get("Value")), _int(item.get("Bonus"))
        if value is None or extra is None or min(value, extra) < 0:
            continue
        _gid, sid, genus, species = _biological_identity(item)
        rows.append({"speciesId": sid, "genus": genus, "species": species,
                     "value": value, "bonus": extra})
        base += value
        bonus += extra
    return rows, base, bonus

def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _int(value: Any) -> int | None:
    try:
        if value is None or isinstance(value, bool):
            return None
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _number(value: Any) -> float | None:
    try:
        if value is None or isinstance(value, bool):
            return None
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _flag(event: Mapping[str, Any], field: str) -> bool | None:
    return event[field] if isinstance(event.get(field), bool) else None


def _value(body: Mapping[str, Any], mapped: bool, efficient: bool) -> int | None:
    """EDDiscovery-equivalent modern scan estimate for a journal-observed body.

    Formula and evaluation order adapted from EDDiscovery/EliteDangerousCore
    EliteDangerous/FrontierData/Enumerations/EstimatedValues.cs
    Copyright 2021-2023 EDDiscovery development team, Apache-2.0.
    https://github.com/EDDiscovery/EliteDangerousCore
    NOT a claim that the underlying body was sold or first-credited.

    EDDiscovery has version-specific historic formulas; this entry point uses
    the 3.3+ model for current expedition display, with Odyssey mapping bonus.
    Missing mass is treated as 1 Earth/solar mass as EDDiscovery does.
    """
    star = _text(body.get("starType"))
    planet = _text(body.get("planetClass"))
    if not star and not planet:
        return None
    mass = _number(body.get("stellarMass") if star else body.get("massEM"))
    mass = mass if mass is not None and mass > 0 else 1.0
    if star:
        kind = star.upper()
        if kind.startswith("D"):
            k = 14057.0
        elif kind in {"N", "H"}:
            k = 22628.0
        elif kind in {"SUPERMASSIVEBLACKHOLE", "SUPERMASSIVE BLACK HOLE"}:
            k = 33.5678
        else:
            k = 1200.0
        base = k + mass * k / 66.25
        return int(base * 2.6) if body.get("wasDiscovered") is False else int(base)

    # Frontier: "Sudarsky class I gas giant". Table: "Class I gas giant".
    canonical = planet.casefold().removeprefix("sudarsky ").strip()
    table = {
        "metal rich body": (21790.0, 65631.0),
        "metal-rich body": (21790.0, 65631.0),
        "ammonia world": (96932.0, 0.0),
        "class i gas giant": (1656.0, 0.0),
        "class ii gas giant": (9654.0, 100677.0),
        "high metal content body": (9654.0, 100677.0),
        "high metal content world": (9654.0, 100677.0),
        "water world": (64831.0, 116295.0),
        "earthlike body": (181126.0, 0.0),
        "earth-like world": (181126.0, 0.0),
    }
    k, terra_bonus = table.get(canonical, (300.0, 93328.0))
    terraform = _text(body.get("terraformState")).casefold()
    is_terraformable = terraform in {
        "terraformable", "candidate for terraforming", "candidate for terraforming.",
    }
    if is_terraformable:
        k += terra_bonus
    base = max(k * (1.0 + Q * mass**0.2), 500.0)

    if not mapped:
        return int(base * 2.6) if body.get("wasDiscovered") is False else int(base)

    # Mirrors EDDiscovery 3.3+ WasDiscovered / WasMapped evaluation, including
    # the rare condition: WasDiscovered=false, WasMapped=true (PR31).
    was_disc = body.get("wasDiscovered")
    was_map = body.get("wasMapped")
    odyssey = body.get("odysseyValueMode") is not False

    def _mapped_value(multiplier: float, first_discovery: bool = False) -> int:
        mapped_base = base * multiplier
        if odyssey:
            mapped_base += max(mapped_base * 0.3, 555.0)
        if first_discovery:
            mapped_base *= 2.6
        if efficient:
            mapped_base *= 1.25
        return int(mapped_base)

    if was_disc is False and was_map is True:
        return _mapped_value(3.3333333) if mapped else int(base)
    if was_disc is False and was_map is False:
        return _mapped_value(3.699622554, first_discovery=True)
    if was_map is False:
        return _mapped_value(8.0956)
    if was_disc is False:
        # Earlier FD flag without confirmed prior mapping state.
        return int(base * 2.6)
    return _mapped_value(3.3333333)

def _body_view(body: dict[str, Any]) -> dict[str, Any]:
    owned_scan = bool(body.get("personallyScanned"))
    owned_map = bool(body.get("personallyMapped"))
    scan = _value(body, mapped=False, efficient=False) if owned_scan else None
    efficiency = body.get("mappingEfficiency")
    is_star = bool(body.get("starType"))
    mapped_min = None if is_star else _value(body, mapped=True, efficient=False)
    mapped_max = None if is_star else _value(body, mapped=True, efficient=True)
    mapped = mapped_max if efficiency is not False else mapped_min
    # No credit is projected from an externally reported body or a navigation
    # beacon record the commander has not scanned personally.
    current = mapped if owned_map else scan
    extra = max(0, mapped - scan) if owned_scan and not owned_map and mapped is not None and scan is not None else None
    extra_min = max(0, mapped_min - scan) if owned_scan and not owned_map and mapped_min is not None and scan is not None else None
    extra_max = max(0, mapped_max - scan) if owned_scan and not owned_map and mapped_max is not None and scan is not None else None
    result = dict(body)
    result.pop("cartoEmptyBaseline",None)
    result.pop("cartoNamedBaseline",None)
    result.update({
        "currentValue": current,
        "mappedValue": mapped,
        "mappingGain": extra,
        "mappingGainMin": extra_min,
        "mappingGainMax": extra_max,
        "mappedValueMin": mapped_min,
        "mappedValueMax": mapped_max,
        "valuationConfidence": "community_estimate_not_sale_value" if current is not None else "unvalued",
        "valueModel": MODEL,
        "estimated": True,
        "mappedValueAssumesEfficient": efficiency is None and not owned_map,
        "mappingStatus": "not_applicable" if is_star else "mapped_by_you" if owned_map else (
            "previously_mapped" if body.get("wasMapped") is True else
            "potential_first_mapping" if body.get("wasMapped") is False else "unknown"
        ),
    })
    return result


ADVISOR_MODEL = "journal-confirmed-mapping-gain-distance-v1"


def _mapping_advisor(bodies: list[dict[str, Any]], *, limit: int = 8) -> dict[str, Any]:
    """Rank *personally scanned*, not-yet-DSS-mapped planets only.

    Score is a relative decision aid, NOT an ETA or credits-per-hour figure:
    estimated basic/efficient DSS gain with a moderate logarithmic discount
    for distance from the system's arrival star. Unknown distances are marked
    as such and never represented as measured route travel.
    """
    ranked: list[dict[str, Any]] = []
    unvalued = 0
    for body in bodies:
        # Catalog-only and NavBeaconDetail scans cannot prove this commander
        # scanned the world. Stars, completed DSS scans and unpriced bodies
        # are deliberately omitted from the ranked recommendations.
        if (
            not body.get("personallyScanned")
            or body.get("personallyMapped")
            or body.get("starType")
            or not _text(body.get("planetClass"))
        ):
            continue

        low = _int(body.get("mappingGainMin"))
        high = _int(body.get("mappingGainMax"))
        if low is None or high is None or low <= 0 or high < low:
            unvalued += 1
            continue
        distance = _number(body.get("distanceLs"))
        known_distance = distance is not None and distance >= 0
        # Travel in supercruise isn't linear in light seconds. This modest
        # discount is explicitly only a heuristic, not a trip-time model.
        travel_weight = (1.0 + 0.55 * math.log10(1 + distance / 500.0)
                         if known_distance else 1.15)
        typical_gain = (low + high) / 2
        score = typical_gain / travel_weight

        tags: list[str] = []
        if body.get("wasMapped") is False:
            tags.append("Potential first mapping")
        if body.get("terraformState") == "Terraformable":
            tags.append("Terraformable")
        if body.get("planetClass") in {"Earthlike body", "Water world", "Ammonia world"}:
            tags.append("High-value body class")
        if known_distance and distance <= 500:
            tags.append("Near arrival star")
        if not known_distance:
            tags.append("Distance unconfirmed")
        if not tags:
            tags.append("Estimated DSS gain")
        ranked.append({
            "bodyId": _text(body.get("bodyId")),
            "name": _text(body.get("name")) or "Unnamed body",
            "planetClass": _text(body.get("planetClass")),
            "distanceLs": round(distance, 1) if known_distance else None,
            "distanceStatus": "journal_confirmed_from_arrival" if known_distance else "unknown",
            "dssGainMin": low,
            "dssGainMax": high,
            "firstMappingCandidate": body.get("wasMapped") is False,
            "tier": "high" if low >= 200_000 else "medium" if low >= 50_000 else "low",
            "reasons": tags[:3],
            "_score": score,
        })

    # Stable tie-breaker ensures HUD doesn't reshuffle identically scored
    # bodies after restarts or duplicated historical journal imports.
    ranked.sort(key=lambda row: (
        -row["_score"], -row["dssGainMin"],
        row["name"].casefold(), row["bodyId"],
    ))
    total = len(ranked)
    for index, row in enumerate(ranked, 1):
        row.pop("_score", None)
        row["rank"] = index
    return {
        "model": ADVISOR_MODEL,
        "status": "ranked" if ranked else "no_valued_unmapped_scans",
        "source": "commander_frontier_journal_only",
        "rankingBasis": "provisional_dss_gain_and_arrival_distance_heuristic_not_eta",
        "eligibleCount": total,
        "unvaluedScans": unvalued,
        "distanceUnknownCount": sum(row["distanceLs"] is None for row in ranked),
        "potentialGainMin": sum(row["dssGainMin"] for row in ranked),
        "potentialGainMax": sum(row["dssGainMax"] for row in ranked),
        "targets": ranked[:limit],
        "targetsTruncated": max(0, total - limit),
    }


DIRECTOR_LIMIT = 128  # compact rows, deliberately separate from legacy eight-row advisor


def _director_value_order(row):
    """Known remaining base subtotal first; never rank unknown as zero."""
    low = row["bioBaseMin"]
    return (low is None, -(row["bioBaseMax"] or 0), -(low or 0),
            -(row["remainingSignals"] if row["remainingSignals"] is not None else row["signals"]),
            row["distanceLs"] is None, row["distanceLs"] or 0, row["name"].casefold())


def _target_director(bodies, advisor, biological):
    """Current-system visit planning; no payout or navigation authority.

    Do not sum alternative, predicted genera on signals-only worlds. Only
    identified species and actually observed DSS genera may contribute to the
    remaining base subtotal. Omissions/partial catalogs are explicitly marked.
    """
    by_id = {_text(b.get("bodyId")): b for b in bodies if _text(b.get("bodyId"))}
    bios = {}
    for b in biological:
        body_id = _text(b.get("bodyId"))
        body = by_id.get(body_id)
        name = _text(b.get("bodyName"))
        if not body or not name or name != _text(body.get("name")) or body.get("landable") is False:
            continue
        signals = b.get("signals")
        if type(signals) is not int or signals < 0:
            continue
        confirmed = {_text(g.get("name")).casefold() for g in b.get("confirmedGenuses", [])
                     if _text(g.get("name"))}
        samples = b.get("sampledSpecies", [])
        done = {_text(r.get("genus")).casefold() for r in samples
                if r.get("completed") is True and _text(r.get("genus"))}
        # Codex identification does not count as a collected specimen.
        complete = signals > 0 and len(done) >= signals and not (confirmed - done)
        remaining = max(0, signals - len(done)) if signals > 0 else None
        valued = []
        for r in b.get("genusOverview", []):
            genus = _text(r.get("genus")).casefold()
            if not genus or genus in done or r.get("sampleComplete") is True:
                continue
            if r.get("exact") is not True and genus not in confirmed:
                continue
            lo, hi = r.get("minBase"), r.get("maxBase")
            if type(lo) is int and type(hi) is int and 0 < lo <= hi:
                valued.append((lo, hi, r.get("exact") is True))
        low = sum(v[0] for v in valued) if valued and not complete else None
        high = sum(v[1] for v in valued) if valued and not complete else None
        coverage = ("complete" if complete else "unknown" if low is None else
                    "partial" if remaining is None or len(valued) != remaining or len(confirmed - done) > len(valued) else
                    "identified" if all(v[2] for v in valued) else "modeled")
        distance = _number(body.get("distanceLs"))
        min_gain, max_gain = body.get("mappingGainMin"), body.get("mappingGainMax")
        has_mapping = (body.get("personallyScanned") is True and not body.get("personallyMapped")
                       and not body.get("starType") and type(min_gain) is int and type(max_gain) is int
                       and 0 < min_gain <= max_gain)
        bios[body_id] = {
            "name": name, "planetClass": _text(body.get("planetClass")) or "Unknown body class",
            "distanceLs": round(distance, 1) if distance is not None and distance >= 0 else None,
            "signals": signals, "completed": len(done), "remainingSignals": remaining,
            "collectionComplete": complete, "bioBaseMin": low, "bioBaseMax": high,
            "coverage": coverage, "dssGainMin": min_gain if has_mapping else None,
            "dssGainMax": max_gain if has_mapping else None,
            "hmc": b.get("hmcBiologicalOpportunity") is True,
        }
    mapping = []
    for r in advisor["targets"]:
        bio = bios.get(r["bodyId"])
        mapping.append({k: r[k] for k in ("rank", "name", "planetClass", "distanceLs", "dssGainMin", "dssGainMax",
                        "firstMappingCandidate")} | {"bioSignals": bio["signals"] if bio else None,
                        "bioComplete": bio["collectionComplete"] if bio else False})
    ordered = sorted(bios.values(), key=lambda row: (row["collectionComplete"], *_director_value_order(row)))
    return {"schema": 1, "mappingTotal": advisor["eligibleCount"], "mappingUnvalued": advisor["unvaluedScans"],
            "mappingTargets": mapping[:DIRECTOR_LIMIT], "bioTotal": len(ordered),
            "bioIncompleteTotal": sum(not r["collectionComplete"] for r in ordered),
            "bioTargets": ordered[:DIRECTOR_LIMIT]}


def _countable_fss_body(body: Mapping[str, Any]) -> bool:
    """Asteroid-belt cluster Scan records are NOT FSS stellar-body counts."""
    name = _text(body.get("name")).casefold()
    star = _text(body.get("starType")).casefold()
    klass = _text(body.get("planetClass")).casefold()
    return not (
        "belt cluster" in name or "asteroid cluster" in name
        or "belt cluster" in klass or "asteroid cluster" in klass
        or star in {"asteroidcluster", "beltcluster"}
    )


class Surveyor:
    SURVEY_EVENTS = SURVEY_EVENTS

    def __init__(self, db_path: str | Path | None = None):
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
        self.path = Path(db_path) if db_path else base / "MongrelScout" / "surveyor.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS events (
                    commander TEXT NOT NULL, digest TEXT NOT NULL,
                    PRIMARY KEY(commander, digest)
                );
                CREATE TABLE IF NOT EXISTS systems (
                    commander TEXT NOT NULL, address TEXT NOT NULL,
                    info TEXT NOT NULL, PRIMARY KEY(commander, address)
                );
                CREATE TABLE IF NOT EXISTS bodies (
                    commander TEXT NOT NULL, address TEXT NOT NULL,
                    body_id TEXT NOT NULL, info TEXT NOT NULL,
                    PRIMARY KEY(commander, address, body_id)
                );
                CREATE TABLE IF NOT EXISTS meta (
                    commander TEXT PRIMARY KEY, active_address TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sales (
                    commander TEXT NOT NULL, digest TEXT NOT NULL,
                    total INTEGER NOT NULL, timestamp TEXT NOT NULL,
                    PRIMARY KEY(commander, digest)
                );
                CREATE TABLE IF NOT EXISTS carto_sale_audit (
                    commander TEXT NOT NULL, digest TEXT NOT NULL,
                    timestamp TEXT NOT NULL, batch_key TEXT NOT NULL,
                    scope TEXT NOT NULL, model TEXT NOT NULL,
                    estimate INTEGER, base INTEGER, bonus INTEGER, paid INTEGER,
                    known_systems INTEGER NOT NULL, reported_systems INTEGER NOT NULL,
                    prior_unattributed INTEGER NOT NULL,
                    PRIMARY KEY(commander, digest)
                );
                CREATE INDEX IF NOT EXISTS ix_carto_audit_latest
                    ON carto_sale_audit(commander,timestamp);
                CREATE INDEX IF NOT EXISTS ix_carto_audit_batch
                    ON carto_sale_audit(commander,batch_key);
                -- Append-only user-attested empty-portfolio checkpoints. No
                -- synthetic sale receipts or edits to historical credits.
                CREATE TABLE IF NOT EXISTS carto_checkpoints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, commander TEXT NOT NULL,
                    confirmed_at TEXT NOT NULL, capture_id TEXT NOT NULL,
                    dock_key TEXT NOT NULL, model TEXT NOT NULL,
                    estimate INTEGER, base INTEGER, bonus INTEGER, paid INTEGER,
                    receipts INTEGER NOT NULL, unpriced INTEGER NOT NULL,
                    qualification TEXT NOT NULL, sale_cursor INTEGER NOT NULL,
                    audit_cursor INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_carto_checkpoints
                    ON carto_checkpoints(commander,id);
                CREATE TABLE IF NOT EXISTS expeditions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    commander TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    ended_at TEXT
                );
                CREATE INDEX IF NOT EXISTS ix_expeditions_active
                    ON expeditions(commander, ended_at);
                CREATE TABLE IF NOT EXISTS expedition_credits (
                    expedition_id INTEGER NOT NULL,
                    digest TEXT NOT NULL,
                    address TEXT NOT NULL,
                    body_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    amount INTEGER NOT NULL,
                    PRIMARY KEY(expedition_id, digest)
                );
                CREATE TABLE IF NOT EXISTS expedition_exclusions (
                    expedition_id INTEGER NOT NULL, address TEXT NOT NULL,
                    marked_at TEXT NOT NULL, cutoff_rowid INTEGER NOT NULL DEFAULT 0,
                    cutoff_bio_rowid INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(expedition_id, address)
                );
                CREATE TABLE IF NOT EXISTS expedition_prestart_scopes (
                    expedition_id INTEGER NOT NULL, address TEXT NOT NULL,
                    PRIMARY KEY(expedition_id, address)
                );
                CREATE TABLE IF NOT EXISTS expedition_prestart_candidates (
                    expedition_id INTEGER NOT NULL, address TEXT NOT NULL,
                    body_id TEXT NOT NULL, name TEXT NOT NULL,
                    observed_at TEXT NOT NULL, amount INTEGER NOT NULL,
                    PRIMARY KEY(expedition_id, address, body_id)
                );
                CREATE TABLE IF NOT EXISTS bio_sales (
                    commander TEXT NOT NULL, digest TEXT NOT NULL,
                    base INTEGER NOT NULL, bonus INTEGER NOT NULL,
                    details TEXT NOT NULL, timestamp TEXT NOT NULL,
                    PRIMARY KEY(commander,digest)
                );
                CREATE TABLE IF NOT EXISTS expedition_bio_sales (
                    expedition_id INTEGER NOT NULL, digest TEXT NOT NULL,
                    amount INTEGER NOT NULL, timestamp TEXT NOT NULL,
                    PRIMARY KEY(expedition_id,digest)
                );
                CREATE TABLE IF NOT EXISTS expedition_bio_credits (
                    expedition_id INTEGER NOT NULL, address TEXT NOT NULL,
                    body_id TEXT NOT NULL, species_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL, base INTEGER,
                    PRIMARY KEY(expedition_id,address,body_id,species_id)
                );
                -- Additive local expedition observation journal. No credit/accounting writes.
                CREATE TABLE IF NOT EXISTS expedition_log (
                    expedition_id INTEGER NOT NULL, kind TEXT NOT NULL,
                    item_key TEXT NOT NULL, occurred_at TEXT NOT NULL,
                    address TEXT NOT NULL, system_name TEXT NOT NULL,
                    body_id TEXT NOT NULL, body_name TEXT NOT NULL, detail TEXT NOT NULL,
                    PRIMARY KEY(expedition_id,kind,item_key)
                );
                CREATE INDEX IF NOT EXISTS ix_expedition_log_time
                    ON expedition_log(expedition_id,occurred_at);
                CREATE TABLE IF NOT EXISTS carto_reference (
                    commander TEXT NOT NULL,
                    address TEXT NOT NULL,
                    observed_actual INTEGER NOT NULL,
                    model_estimate INTEGER NOT NULL,
                    recorded_at TEXT NOT NULL,
                    PRIMARY KEY(commander,address)
                );
            """)
            # Additive upgrade only. Older exclusions retain their timestamp
            # semantics because their original biological row boundary is unknown.
            conn.execute("BEGIN IMMEDIATE")
            columns = {row[1] for row in conn.execute("PRAGMA table_info(expedition_exclusions)")}
            if "cutoff_bio_rowid" not in columns:
                conn.execute("ALTER TABLE expedition_exclusions ADD COLUMN cutoff_bio_rowid INTEGER NOT NULL DEFAULT 0")

    @contextmanager
    def _connect(self):
        # Transaction contexts commit or roll back, but do not close SQLite.
        # Release every handle before the caller can reset or remove the ledger.
        with closing(sqlite3.connect(self.path, timeout=5)) as conn, conn:
            conn.row_factory = sqlite3.Row
            yield conn

    @staticmethod
    def _load(conn: sqlite3.Connection, table: str, cmdr: str, address: str, body_id: str | None = None) -> dict[str, Any]:
        if table == "systems":
            row = conn.execute(
                "SELECT info FROM systems WHERE commander=? AND address=?", (cmdr, address)
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT info FROM bodies WHERE commander=? AND address=? AND body_id=?",
                (cmdr, address, body_id),
            ).fetchone()
        return json.loads(row["info"]) if row else {}

    @staticmethod
    def _save(conn: sqlite3.Connection, table: str, cmdr: str, address: str, info: dict[str, Any], body_id: str | None = None) -> None:
        encoded = json.dumps(info, separators=(",", ":"), ensure_ascii=False)
        if table == "systems":
            conn.execute(
                "INSERT INTO systems VALUES (?,?,?) ON CONFLICT(commander,address) DO UPDATE SET info=excluded.info",
                (cmdr, address, encoded),
            )
        else:
            conn.execute(
                "INSERT INTO bodies VALUES (?,?,?,?) ON CONFLICT(commander,address,body_id) DO UPDATE SET info=excluded.info",
                (cmdr, address, body_id, encoded),
            )

    @staticmethod
    def _carto_checkpoint(conn, commander):
        return conn.execute("SELECT * FROM carto_checkpoints WHERE commander=? ORDER BY id DESC LIMIT 1",
                            (commander,)).fetchone()

    @staticmethod
    def _carto_increment(raw, viewed, cutoff, named=False):
        """Newly acquired personal scan/DSS value since a verified empty point.

        Repeat scans and changes to already sold model metadata do not make
        a body payable again. Mapping an earlier scan earns only its increment.
        None means new unpriced data, not zero. False means no new data.
        """
        if not _countable_fss_body(raw) or _text(raw.get("lastDataAcquiredAt")) <= cutoff:
            return False
        baseline = raw.get("cartoEmptyBaseline")
        named_baseline = raw.get("cartoNamedBaseline")
        if named and isinstance(named_baseline,dict) and _text(named_baseline.get("at"))>cutoff:
            baseline=named_baseline
        baseline = baseline if isinstance(baseline, dict) else {}
        scan, mapped = bool(raw.get("personallyScanned")), bool(raw.get("personallyMapped"))
        if not (scan and not baseline.get("scan") or mapped and not baseline.get("mapped")):
            return False
        value = viewed.get("currentValue")
        previous = baseline.get("value")
        if type(value) is not int or (baseline.get("scan") or baseline.get("mapped")) and type(previous) is not int:
            return None
        # Unknown probe efficiency is an upper-bound mapping estimate. It
        # remains useful for display but cannot qualify a calibration interval.
        return max(0, value - (previous if type(previous) is int else 0))

    def confirm_carto_empty(self, commander, capture_id, dock_key):
        """Commit only after the native owner confirms an observed empty UC
        portfolio in the same qualified dock context. A first or interrupted
        checkpoint establishes a baseline, not a calibration sample.
        """
        if not commander or not isinstance(capture_id,str) or not capture_id or not isinstance(dock_key,str) or not dock_key:
            raise ValueError("carto_checkpoint_context")
        with self.lock, self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            previous = self._carto_checkpoint(conn,commander)
            now = self._utc_now()
            sale_cursor = conn.execute("SELECT COALESCE(MAX(rowid),0) FROM sales WHERE commander=?", (commander,)).fetchone()[0]
            audit_cursor = conn.execute("SELECT COALESCE(MAX(rowid),0) FROM carto_sale_audit WHERE commander=?", (commander,)).fetchone()[0]
            # A repeated confirmation in the same dock without new sale receipts
            # is harmless/idempotent. Restarting capture can still re-establish
            # a baseline after a genuine coverage break.
            if previous is not None and previous["capture_id"]==capture_id and previous["dock_key"]==dock_key and previous["sale_cursor"]==sale_cursor and previous["audit_cursor"]==audit_cursor:
                return dict(previous)
            if previous is not None and now <= previous["confirmed_at"]:
                raise ValueError("carto_checkpoint_time")
            estimate=0
            unpriced=0
            # Keep only a latest body baseline, not a duplicate full ledger per
            # trip. Historical bodies and their original flags remain intact.
            for row in conn.execute("SELECT address,body_id,info FROM bodies WHERE commander=?", (commander,)):
                raw=json.loads(row["info"])
                viewed=_body_view(raw)
                if previous is not None:
                    increment=self._carto_increment(raw,viewed,previous["confirmed_at"])
                    if increment is None or (increment is not False and raw.get("personallyMapped") and raw.get("mappingEfficiency") is None):
                        unpriced+=1
                    if type(increment) is int:
                        estimate+=increment
                baseline={"scan":bool(raw.get("personallyScanned")), "mapped":bool(raw.get("personallyMapped")),
                          "value":viewed.get("currentValue")}
                if (baseline!=raw.get("cartoEmptyBaseline") and (baseline["scan"] or baseline["mapped"])) or "cartoNamedBaseline" in raw:
                    raw.pop("cartoNamedBaseline",None)
                    raw["cartoEmptyBaseline"]=baseline
                    self._save(conn,"bodies",commander,row["address"],raw,row["body_id"])
            base=bonus=paid=None
            receipts=0
            status="baseline"
            if previous is not None:
                # Match every receipt in this interval against the prospective
                # audit. Neither a historical sale nor a missing amount can be
                # promoted into a calibration sample. Row boundaries also catch
                # another receipt with the same timestamp as the checkpoint.
                rows=conn.execute(
                    "SELECT a.*,s.total AS authoritative,s.rowid AS sale_row FROM carto_sale_audit a "
                    "LEFT JOIN sales s ON s.commander=a.commander AND s.digest=a.digest "
                    "WHERE a.commander=? AND a.rowid>? ORDER BY a.rowid",
                    (commander,previous["audit_cursor"])).fetchall()
                count=conn.execute("SELECT COUNT(*) FROM sales WHERE commander=? AND rowid>?",
                                   (commander,previous["sale_cursor"])).fetchone()[0]
                receipts=len(rows)
                complete=(receipts==count and all(
                    r["sale_row"] is not None and r["sale_row"]>previous["sale_cursor"]
                    and r["timestamp"]>=previous["confirmed_at"] and r["timestamp"]<=now
                    and r["model"]==MODEL and r["base"] is not None and r["bonus"] is not None
                    and r["paid"] is not None and r["paid"]==r["authoritative"] for r in rows))
                if complete and rows:
                    base=sum(r["base"] for r in rows);bonus=sum(r["bonus"] for r in rows);paid=sum(r["paid"] for r in rows)
                if previous["capture_id"]!=capture_id or previous["model"]!=MODEL:
                    status="coverage_gap"
                elif not complete or not rows:
                    status="incomplete_receipts" if count or rows or estimate else "no_activity"
                elif unpriced:
                    status="unpriced_data"
                elif any(self._carto_amount(v) is None for v in (estimate,base,bonus,paid,base+bonus)):
                    status="incomplete_receipts"
                    base=bonus=paid=None
                elif estimate<1000000 or base+bonus<1000000:
                    status="small_sample"
                else:
                    status="qualified"
            conn.execute("INSERT INTO carto_checkpoints(commander,confirmed_at,capture_id,dock_key,model,estimate,base,bonus,paid,receipts,unpriced,qualification,sale_cursor,audit_cursor) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (commander,now,capture_id,dock_key,MODEL,self._carto_amount(estimate) if previous is not None else None,
                          self._carto_amount(base),self._carto_amount(bonus),self._carto_amount(paid),receipts,unpriced,status,sale_cursor,audit_cursor))
            # Derived unsold balance only. Do not delete discoveries, touch
            # lifetime payments or alter expedition/biology accounting.
            for row in conn.execute("SELECT address,info FROM systems WHERE commander=?", (commander,)):
                info=json.loads(row["info"])
                if info.get("estimatedOutstanding")!=0 or info.get("valueCoverage")!=0 or info.get("cartoUncertainOutstanding",0)!=0:
                    info["estimatedOutstanding"]=0
                    info["valueCoverage"]=0
                    info["cartoUncertainOutstanding"]=0
                    self._save(conn,"systems",commander,row["address"],info)
            return dict(self._carto_checkpoint(conn,commander))

    def _revalue_system(self, conn: sqlite3.Connection, commander: str, address: str) -> None:
        info = self._load(conn, "systems", commander, address)
        checkpoint = self._carto_checkpoint(conn,commander)
        cutoff = checkpoint["confirmed_at"] if checkpoint is not None else ""
        sold_at = max(_text(info.get("lastKnownSaleAt")),cutoff)
        total = 0
        counted = 0
        uncertain = 0
        for row in conn.execute(
            "SELECT info FROM bodies WHERE commander=? AND address=?", (commander, address)
        ):
            raw = json.loads(row["info"])
            body = _body_view(raw)
            acquired_at = _text(body.get("lastDataAcquiredAt"))
            if sold_at and acquired_at and acquired_at <= sold_at:
                continue
            value = self._carto_increment(raw,body,cutoff,named=True) if checkpoint is not None else body["currentValue"]
            if checkpoint is not None and (value is None or (value is not False and raw.get("personallyMapped") and raw.get("mappingEfficiency") is None)):
                uncertain += 1
            if type(value) is int:
                total += value
                counted += 1
        info["estimatedOutstanding"] = total
        info["valueCoverage"] = counted
        if checkpoint is not None:
            info["cartoUncertainOutstanding"] = uncertain
        self._save(conn, "systems", commander, address, info)

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    @staticmethod
    def _active_expedition(conn: sqlite3.Connection, commander: str) -> sqlite3.Row | None:
        return conn.execute(
            "SELECT id,started_at FROM expeditions WHERE commander=? AND ended_at IS NULL "
            "ORDER BY id DESC LIMIT 1", (commander,),
        ).fetchone()


    def _capture_prestart_candidates(self, conn: sqlite3.Connection, commander: str,
                                     session: sqlite3.Row, address: str) -> None:
        """Freeze recent, unsold, journal-observed body estimates at expedition start.

        For pre-upgrade active expeditions, the first snapshot also captures
        eligible records. No new historic data gets auto-credited: each body
        requires an explicit selection. A frozen estimate prevents a later DSS
        mapping from making the original scan disappear or double-counting it.
        """
        if not address:
            return
        claimed = conn.execute(
            "INSERT OR IGNORE INTO expedition_prestart_scopes VALUES (?,?)",
            (session["id"], address),
        ).rowcount
        if not claimed:
            return
        try:
            started = datetime.fromisoformat(session["started_at"].replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            return
        system = self._load(conn, "systems", commander, address)
        checkpoint = self._carto_checkpoint(conn,commander)
        cutoff = checkpoint["confirmed_at"] if checkpoint is not None else ""
        sold_at = max(_text(system.get("lastKnownSaleAt")),cutoff)
        for row in conn.execute(
            "SELECT body_id,info FROM bodies WHERE commander=? AND address=?",
            (commander, address),
        ):
            raw = json.loads(row["info"])
            viewed = _body_view(raw)
            acquired = _text(raw.get("lastDataAcquiredAt"))
            amount = self._carto_increment(raw,viewed,cutoff,named=True) if checkpoint is not None else _int(viewed.get("currentValue"))
            if not viewed.get("personallyScanned") or amount is None or amount <= 0:
                continue
            if not acquired or (sold_at and acquired <= sold_at):
                continue
            try:
                observed = datetime.fromisoformat(acquired.replace("Z", "+00:00"))
                age = (started - observed).total_seconds()
            except (ValueError, TypeError):
                continue
            if not 0 <= age <= 86400:  # no unrelated old discoveries
                continue
            conn.execute(
                "INSERT OR IGNORE INTO expedition_prestart_candidates "
                "(expedition_id,address,body_id,name,observed_at,amount) "
                "VALUES (?,?,?,?,?,?)",
                (session["id"], address, row["body_id"],
                 _text(raw.get("name")) or ("Body " + row["body_id"]),
                 acquired, amount),
            )

    @staticmethod
    def _prestart_digest(address: str, body_id: str) -> str:
        return hashlib.sha256(("prestart-scan:" + address + ":" + body_id).encode("utf-8")).hexdigest()

    def control(self, commander: str, action: str, value: Any = None) -> dict[str, Any]:
        """Local-only user choices. Never remove scans or modify sold records.

        'mark_existing' acts as a *time cutoff*: previously credited values for
        this system are excluded, while new scans/DSS gains remain eligible.
        """
        cmdr = _text(commander)
        if not cmdr:
            raise ValueError("commander_unavailable")
        if action not in {"start", "end", "mark_existing", "undo_existing", "include_previous"}:
            raise ValueError("invalid_expedition_action")
        with self.lock, self._connect() as conn:
            active = self._active_expedition(conn, cmdr)
            if action == "start":
                if active is None:
                    conn.execute(
                        "INSERT INTO expeditions(commander,started_at) VALUES (?,?)",
                        (cmdr, self._utc_now()),
                    )
            elif active is None:
                raise ValueError("expedition_not_active")
            elif action == "end":
                conn.execute(
                    "UPDATE expeditions SET ended_at=? WHERE id=?",
                    (self._utc_now(), active["id"]),
                )
            else:
                row = conn.execute(
                    "SELECT active_address FROM meta WHERE commander=?", (cmdr,),
                ).fetchone()
                address = row["active_address"] if row else ""
                if not address:
                    raise ValueError("current_system_unavailable")
                if action == "include_previous":
                    if (not isinstance(value, dict)
                            or _text(value.get("systemAddress")) != address
                            or not isinstance(value.get("bodyIds"), list)
                            or not 1 <= len(value["bodyIds"]) <= 30
                            or any(not isinstance(body_id, str) or not body_id
                                   or len(body_id) > 80 for body_id in value["bodyIds"])):
                        raise ValueError("invalid_prestart_selection")
                    self._capture_prestart_candidates(conn, cmdr, active, address)
                    blocked = conn.execute(
                        "SELECT 1 FROM expedition_exclusions WHERE expedition_id=? AND address=?",
                        (active["id"], address),
                    ).fetchone()
                    if blocked:
                        raise ValueError("prior_data_excluded_undo_first")
                    for body_id in set(value["bodyIds"]):
                        candidate = conn.execute(
                            "SELECT observed_at,amount FROM expedition_prestart_candidates "
                            "WHERE expedition_id=? AND address=? AND body_id=?",
                            (active["id"], address, body_id),
                        ).fetchone()
                        if candidate is None:
                            raise ValueError("prestart_scan_unavailable")
                        conn.execute(
                            "INSERT OR IGNORE INTO expedition_credits "
                            "(expedition_id,digest,address,body_id,occurred_at,kind,amount) "
                            "VALUES (?,?,?,?,?,?,?)",
                            (active["id"], self._prestart_digest(address, body_id),
                             address, body_id, candidate["observed_at"], "PriorScan",
                             candidate["amount"]),
                        )
                elif action == "mark_existing":
                    # Preserve the earliest cutoff across repeat clicks.
                    cutoff = conn.execute(
                        "SELECT COALESCE(MAX(rowid),0) FROM expedition_credits "
                        "WHERE expedition_id=? AND address=?",
                        (active["id"], address),
                    ).fetchone()[0]
                    bio_cutoff = conn.execute(
                        "SELECT COALESCE(MAX(rowid),0) FROM expedition_bio_credits "
                        "WHERE expedition_id=? AND address=?",
                        (active["id"], address),
                    ).fetchone()[0]
                    conn.execute(
                        "INSERT OR IGNORE INTO expedition_exclusions "
                        "(expedition_id,address,marked_at,cutoff_rowid,cutoff_bio_rowid) VALUES (?,?,?,?,?)",
                        (active["id"], address, self._utc_now(), cutoff, bio_cutoff),
                    )
                else:
                    conn.execute(
                        "DELETE FROM expedition_exclusions WHERE expedition_id=? AND address=?",
                        (active["id"], address),
                    )
            row = conn.execute(
                "SELECT active_address FROM meta WHERE commander=?", (cmdr,),
            ).fetchone()
            return self._snapshot(conn, cmdr, row["active_address"] if row else "")

    def _expedition_view(self, conn: sqlite3.Connection, commander: str,
                         active_address: str) -> dict[str, Any]:
        session = self._active_expedition(conn, commander)
        if session is None:
            return {
                "active": False, "startedAt": None, "estimate": 0,
                "currentSystemGain": 0, "existingDataExcluded": False,
                "prestartCandidates": [],
                "countedScans": 0, "countedMaps": 0,
                "exobiology": {"completedSpecies": 0, "estimatedBase": 0,
                               "potentialFirstLoggedBonus": 0, "potentialTotal": 0,
                               "confirmedVistaSales": 0, "uncertainValues": 0},
            }
        self._capture_prestart_candidates(conn, commander, session, active_address)
        excluded = {
            row["address"]: (row["marked_at"], row["cutoff_rowid"], row["cutoff_bio_rowid"])
            for row in conn.execute(
                "SELECT address,marked_at,cutoff_rowid,cutoff_bio_rowid FROM expedition_exclusions "
                "WHERE expedition_id=?", (session["id"],),
            )
        }
        total, local, scans, maps = 0, 0, 0, 0
        for row in conn.execute(
            "SELECT rowid,address,occurred_at,kind,amount FROM expedition_credits WHERE expedition_id=?",
            (session["id"],),
        ):
            # A system exclusion ignores *existing* credited work, not the
            # future Scan/SAAScanComplete journal events after the button.
            cutoff = excluded.get(row["address"])
            if cutoff and (row["rowid"] <= cutoff[1] or row["occurred_at"] < cutoff[0]):
                continue
            amount = max(0, int(row["amount"]))
            total += amount
            if row["address"] == active_address:
                local += amount
            if row["kind"] in {"Scan", "PriorScan"}:
                scans += 1
            elif row["kind"] == "SAAScanComplete":
                maps += 1
        bio_base = bio_bonus = bio_count = unknown = 0
        for row in conn.execute(
            "SELECT rowid,address,body_id,species_id,occurred_at,base FROM expedition_bio_credits "
            "WHERE expedition_id=?", (session["id"],),
        ):
            cutoff = excluded.get(row["address"])
            if cutoff and (row["rowid"] <= cutoff[2] or row["occurred_at"] < cutoff[0]):
                continue
            bio_count += 1
            origin = self._load(conn, "bodies", commander, row["address"], row["body_id"])
            recorded = origin.get("bioSamples")
            specimen = recorded.get(row["species_id"]) if isinstance(recorded, dict) else None
            current_price = BIO_REFERENCE_VALUES.get(_text(specimen.get("species"))) if isinstance(specimen, dict) else None
            base_value = current_price if current_price is not None else row["base"]
            if base_value is None:
                unknown += 1
                continue
            base = max(0, int(base_value))
            bio_base += base
            if origin.get("ourFirstFootfall") is True:
                bio_bonus += base * 4  # possible first-logged, NEVER guaranteed
        prior_candidates = []
        if active_address:
            for candidate in conn.execute(
                "SELECT body_id,name,observed_at,amount FROM expedition_prestart_candidates "
                "WHERE expedition_id=? AND address=? ORDER BY observed_at DESC LIMIT 80",
                (session["id"], active_address),
            ):
                already_added = conn.execute(
                    "SELECT 1 FROM expedition_credits WHERE expedition_id=? AND digest=?",
                    (session["id"], self._prestart_digest(active_address, candidate["body_id"])),
                ).fetchone()
                if not already_added:
                    prior_candidates.append({
                        "bodyId": candidate["body_id"], "name": candidate["name"],
                        "observedAt": candidate["observed_at"], "estimatedValue": candidate["amount"],
                    })
        sold = conn.execute(
            "SELECT COALESCE(SUM(amount),0) FROM expedition_bio_sales "
            "WHERE expedition_id=?", (session["id"],),
        ).fetchone()[0]
        return {
            "active": True, "startedAt": session["started_at"],
            "estimate": total, "currentSystemGain": local,
            "existingDataExcluded": active_address in excluded,
            "prestartCandidates": prior_candidates,
            "currentSystemCutoff": excluded[active_address][0] if active_address in excluded else None,
            "countedScans": scans, "countedMaps": maps,
            "exobiology": {
                "completedSpecies": bio_count, "estimatedBase": bio_base,
                "potentialFirstLoggedBonus": bio_bonus,
                "potentialTotal": bio_base + bio_bonus,
                "confirmedVistaSales": int(sold or 0), "uncertainValues": unknown,
                "basis": "completed_since_start_not_proof_of_unsold",
                "bonusBasis": "possible_first_logged_if_eligible",
                "salesBasis": "sold_during_expedition_not_origin_reconciled",
            },
            "valueMeaning": "estimated_new_scan_and_mapping_gains_not_guaranteed_unsold",
        }

    @staticmethod
    def _record_expedition_log(conn, session, kind, key, timestamp, address, system_name,
                               body_id="", body_name="", detail=""):
        """Store only explicit live observations, deduplicated within an expedition.

        No raw journal payload, no synthetic payout, no retroactive discoveries.
        The authoritative scan/bio credits and sales remain in their original tables.
        """
        if session is None or not timestamp or not key:
            return
        try:
            observed = datetime.fromisoformat(timestamp.replace("Z","+00:00"))
            started = datetime.fromisoformat(session["started_at"].replace("Z","+00:00"))
            if observed.tzinfo is None or started.tzinfo is None or observed <= started:
                return
        except (ValueError,TypeError,AttributeError):
            return
        conn.execute(
            "INSERT OR IGNORE INTO expedition_log VALUES (?,?,?,?,?,?,?,?,?)",
            (session["id"], kind, key, timestamp, address, _text(system_name)[:180],
             _text(body_id)[:80], _text(body_name)[:180], _text(detail)[:180]),
        )

    def _apply_readback(self, conn: sqlite3.Connection, commander: str, active: str,
                        defer_snapshot: bool) -> dict[str, Any]:
        if not defer_snapshot:
            return self._snapshot(conn, commander, active)
        # Snapshot normally freezes pre-expedition candidates at the first
        # observation of each system. Preserve that write at the same event
        # boundary, even if several live arrivals/maps share a journal drain.
        session = self._active_expedition(conn, commander)
        if session is not None:
            self._capture_prestart_candidates(conn, commander, session, active)
        return {"applied": True}

    @staticmethod
    def _carto_amount(value: Any) -> int | None:
        # Journal amounts must be explicit. Missing fields aren't zero credits.
        return value if type(value) is int and 0 <= value <= 10**15 else None

    def _audit_carto_sale(self, conn, commander, digest, event, address, dock):
        """Freeze prospective diagnostic evidence before any sale reconciliation.

        Never infer the set of sold systems from MultiSell.Discovered, or use
        an earlier portfolio estimate as if it described a single page.
        These rows do not change credits, valuation formulas or outstanding data.
        """
        timestamp = event.get("timestamp")
        try:
            sold = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            if sold.tzinfo is None:
                return
        except (AttributeError, TypeError, ValueError):
            return
        names = event.get("Systems") if event.get("event") == "SellExplorationData" else None
        named = isinstance(names, list) and 0 < len(names) <= 1000
        requested = []
        if named:
            requested = [_text(item.get("SystemName") if isinstance(item, Mapping) else item).casefold()
                         if isinstance(item, (str, Mapping)) else "" for item in names]
        scope = "named_partial" if named else "portfolio"
        batch = "receipt:" + digest
        checkpoint = self._carto_checkpoint(conn,commander)
        if not named and isinstance(dock, Mapping):
            market = dock.get("marketId")
            try:
                docked = datetime.fromisoformat(dock.get("timestamp", "").replace("Z", "+00:00"))
                if (isinstance(market, str) and market.isascii() and market.isdigit()
                        and 0 < int(market) < 2**64 and docked.tzinfo is not None and docked <= sold):
                    parts = [address, market, docked.isoformat(), MODEL]
                    if checkpoint is not None:
                        parts.append(checkpoint["id"])
                    material = json.dumps(parts, separators=(",", ":"))
                    batch = "dock:" + hashlib.sha256(material.encode()).hexdigest()
            except (AttributeError, TypeError, ValueError, OverflowError):
                pass
        earlier = conn.execute(
            "SELECT estimate,known_systems,reported_systems,prior_unattributed "
            "FROM carto_sale_audit WHERE commander=? AND batch_key=? "
            "ORDER BY rowid LIMIT 1", (commander, batch)).fetchone()
        if earlier is not None:
            estimate, known, reported, prior = tuple(earlier)
        else:
            prior = int(conn.execute(
                "SELECT EXISTS(SELECT 1 FROM sales s LEFT JOIN carto_sale_audit a "
                "ON a.commander=s.commander AND a.digest=s.digest WHERE s.commander=? "
                "AND s.rowid>? AND (a.digest IS NULL OR (a.scope!='named' AND a.batch_key!=?)))",
                (commander, checkpoint["sale_cursor"] if checkpoint is not None else 0,batch)).fetchone()[0])
            # One pass over the same stored estimates used by the unsold balance,
            # only at the first receipt in a sale group, never on HUD polling.
            values = {}
            portfolio = covered = 0
            for row in conn.execute("SELECT info FROM systems WHERE commander=?", (commander,)):
                info = json.loads(row["info"])
                value = self._carto_amount(info.get("estimatedOutstanding"))
                coverage = self._carto_amount(info.get("valueCoverage"))
                if named:
                    name = _text(info.get("name")).casefold()
                    if name in requested:
                        values.setdefault(name, []).append(value if coverage and value is not None else None)
                elif coverage and value is not None:
                    portfolio += value
                    covered += 1
            if named:
                matched = [values[name][0] for name in set(requested) if name
                           and len(values.get(name, [])) == 1 and values[name][0] is not None]
                known, reported = len(matched), len(requested)
                estimate = self._carto_amount(sum(matched)) if matched else None
                if known == reported:
                    scope = "named"
            else:
                known, reported = covered, 0
                estimate = self._carto_amount(portfolio) if covered else None
        conn.execute("INSERT INTO carto_sale_audit VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (commander, digest, timestamp, batch, scope, MODEL, estimate,
                      self._carto_amount(event.get("BaseValue")),
                      self._carto_amount(event.get("Bonus")),
                      self._carto_amount(event.get("TotalEarnings")), known, reported, prior))

    def apply(self, commander: str, event: Mapping[str, Any], fallback_system: str = "",
              fallback_address: Any = None, *, historic: bool = False,
              position: Any = None, defer_snapshot: bool = False,
              carto_dock: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
        """Apply journal truth; batch callers may request one snapshot after the drain.

        Deferral affects only readback, not live alerts, accounting or commits.
        """
        kind = _text(event.get("event"))
        commander = _text(commander)
        if not commander or kind not in SURVEY_EVENTS:
            return None
        serialized = json.dumps(dict(event), sort_keys=True, separators=(",", ":"), default=str)
        digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        with self.lock, self._connect() as conn:
            inserted = conn.execute(
                "INSERT OR IGNORE INTO events(commander,digest) VALUES (?,?)", (commander, digest)
            ).rowcount
            if not inserted:
                # Reprocess historically ignored species-variant Codex events
                # safely, without replaying scans or crediting transactions.
                if kind != "CodexEntry" or _bio_codex_identity(event) is None:
                    return None
            row = conn.execute(
                "SELECT active_address FROM meta WHERE commander=?", (commander,)
            ).fetchone()
            active = row["active_address"] if row else ""
            # Explicit SystemAddress always outranks EDMC fallback context.
            address = _text(event.get("SystemAddress") or fallback_address or active)
            if kind in {"FSDJump", "Location", "CarrierJump"} and address and not historic:
                conn.execute(
                    "INSERT INTO meta VALUES (?,?) ON CONFLICT(commander) DO UPDATE SET active_address=excluded.active_address",
                    (commander, address),
                )
                active = address
            if kind == "SellOrganicData":
                rows, base, bonus = _biological_sale_rows(event)
                if rows:
                    conn.execute(
                        "INSERT OR IGNORE INTO bio_sales VALUES (?,?,?,?,?,?)",
                        (commander, digest, base, bonus,
                         json.dumps(rows, separators=(",", ":")), _text(event.get("timestamp"))),
                    )
                    session = self._active_expedition(conn, commander)
                    timestamp = _text(event.get("timestamp"))
                    if session is not None and not historic and timestamp >= session["started_at"]:
                        conn.execute(
                            "INSERT OR IGNORE INTO expedition_bio_sales VALUES (?,?,?,?)",
                            (session["id"], digest, base+bonus, timestamp),
                        )
                # A station sale has NO originating body/system address.
                # Record confirmed cash but do not guess which body to clear.
                return self._apply_readback(conn, commander, active, defer_snapshot)
            if not address:
                return self._apply_readback(conn, commander, active, defer_snapshot)
            system = self._load(conn, "systems", commander, address)
            # A new live arrival begins a fresh alert visit. Historical journal
            # replay must not clear or synthesize a live cockpit notification.
            if not historic and kind in {"FSDJump", "CarrierJump", "Location"}:
                system["explorationAlerts"] = []
                system["explorationAlertCounts"] = {}
            name = _text(event.get("StarSystem") or event.get("SystemName") or fallback_system or system.get("name"))
            if name:
                system["name"] = name
            system["address"] = address
            timestamp = _text(event.get("timestamp"))
            if not historic and kind in {"FSDJump", "CarrierJump", "Location"}:
                system["explorationVisitStartedAt"] = timestamp
            if timestamp and timestamp >= _text(system.get("lastObservedAt")):
                system["lastObservedAt"] = timestamp
            # Future live observations only. Existing migrations remain read-only
            # evidence in the journal browser; don't manufacture discovery history.
            log_session = self._active_expedition(conn, commander) if inserted and not historic else None
            def log(kind, key, body_id="", body_name="", detail=""):
                self._record_expedition_log(conn, log_session, kind, key, timestamp,
                                            address, name, body_id, body_name, detail)
            if log_session is not None:
                if kind in {"FSDJump", "CarrierJump", "Location"}:
                    log("system", address)
                if kind == "CodexEntry":
                    # Codex events may have no body ID (space-based phenomena).
                    entry = _text(event.get("Name_Localised") or event.get("Name"))[:120]
                    category = _text(event.get("SubCategory_Localised") or event.get("Category_Localised")
                                     or event.get("SubCategory") or event.get("Category"))[:60]
                    if entry:
                        codex_body=_text(event.get("BodyID"))
                        log("codex", address + ":" + codex_body + ":" + entry, codex_body,
                            _text(event.get("BodyName")), " · ".join(x for x in (entry,category) if x))
            if kind == "FSSDiscoveryScan":
                count = _int(event.get("BodyCount"))
                if count is not None and count >= 0:
                    system["bodyCount"] = count
                system["honked"] = True
            if kind == "FSSAllBodiesFound":
                system["fssComplete"] = True
                count = _int(event.get("Count"))
                if count is not None:
                    system["bodyCount"] = count
                log("survey_complete", address,
                    detail=f"{count} reported bodies" if count is not None and count>=0 else "")
            revalue_systems = set()
            if kind in {"SellExplorationData", "MultiSellExplorationData"}:
                if not historic:
                    # Diagnostic failures must never block the authoritative payout.
                    conn.execute("SAVEPOINT carto_accuracy")
                    try:
                        self._audit_carto_sale(conn, commander, digest, event, address, carto_dock)
                    except (ValueError, TypeError, OverflowError, sqlite3.Error, RecursionError):
                        conn.execute("ROLLBACK TO carto_accuracy")
                    finally:
                        conn.execute("RELEASE carto_accuracy")
                amount = _int(event.get("TotalEarnings"))
                if amount is not None and amount >= 0:
                    conn.execute(
                        "INSERT INTO sales VALUES (?,?,?,?)",
                        (commander, digest, amount, timestamp),
                    )
                # SellExplorationData.Systems identifies sold systems. The
                # MultiSellExplorationData.Discovered list is *not* exhaustive;
                # it must never clear all those systems' estimated balances.
                sold_systems = event.get("Systems") if kind == "SellExplorationData" else None
                for entry in sold_systems if isinstance(sold_systems, list) else []:
                    sale_name = _text(entry.get("SystemName")) if isinstance(entry, Mapping) else _text(entry)
                    if not sale_name:
                        continue
                    for record in conn.execute("SELECT address,info FROM systems WHERE commander=?", (commander,)).fetchall():
                        previous = json.loads(record["info"])
                        if previous.get("name", "").casefold() == sale_name.casefold():
                            previous["lastKnownSaleAt"] = max(timestamp, _text(previous.get("lastKnownSaleAt")))
                            previous["salesPartiallyReconciled"] = True
                            checkpoint = self._carto_checkpoint(conn,commander)
                            if checkpoint is not None and timestamp>checkpoint["confirmed_at"] and not historic:
                                for b in conn.execute("SELECT body_id,info FROM bodies WHERE commander=? AND address=?",
                                                      (commander,record["address"])):
                                    raw=json.loads(b["info"])
                                    if (_text(raw.get("lastDataAcquiredAt"))<=timestamp and
                                            (raw.get("personallyScanned") or raw.get("personallyMapped"))):
                                        raw["cartoNamedBaseline"]={"at":timestamp,"scan":bool(raw.get("personallyScanned")),
                                                                    "mapped":bool(raw.get("personallyMapped")),"value":_body_view(raw)["currentValue"]}
                                        self._save(conn,"bodies",commander,record["address"],raw,b["body_id"])
                            self._save(conn, "systems", commander, record["address"], previous)
                            revalue_systems.add(record["address"])
                            if record["address"] == address:
                                system.update(previous)
            if kind in {"Scan", "SAAScanComplete", "FSSBodySignals", "SAASignalsFound", "ScanOrganic", "Disembark", "CodexEntry"}:
                raw_id = event.get("Body") if kind == "ScanOrganic" else event.get("BodyID")
                body_id = _text(raw_id) if raw_id is not None else ""
                if body_id:
                    body = self._load(conn, "bodies", commander, address, body_id)
                    # Determine the incremental value *before* changing this
                    # body's personal observation state. Prior scans are never
                    # counted a second time by re-scanning a known system.
                    prior = _body_view(body)
                    prior_footfall = body.get("ourFirstFootfall") is True
                    body["bodyId"] = body_id
                    body["systemAddress"] = address
                    body["name"] = _text(event.get("BodyName")) or body.get("name", "")
                    if kind == "ScanOrganic" and not body["name"] and not historic and isinstance(position, Mapping):
                        # ScanOrganic provides Body ID but no BodyName. If Scan
                        # history is missing, use *fresh matching* on-foot Status
                        # rather than inventing a body label or dropping GPS.
                        status_body = _text(position.get("bodyName"))
                        if status_body and _biological_position(
                            position, body_name=status_body,
                            system_address=address, timestamp=timestamp,
                        ):
                            body["name"] = status_body
                    if kind == "Scan":
                        for src, dest in (
                            ("PlanetClass", "planetClass"), ("StarType", "starType"),
                            ("TerraformState", "terraformState"), ("DistanceFromArrivalLS", "distanceLs"),
                            ("MassEM", "massEM"), ("StellarMass", "stellarMass"),
                            ("Landable", "landable"), ("SurfaceGravity", "surfaceGravity"),
                            ("SurfaceTemperature", "surfaceTemperature"), ("Atmosphere", "atmosphere"),
                            ("AtmosphereType", "atmosphereType"), ("AtmosphereComposition", "atmosphereComposition"),
                            ("Volcanism", "volcanism"),
                        ):
                            if src in event and event[src] is not None and event[src] != "":
                                body[dest] = event[src]
                        for src, dest in (("WasDiscovered", "wasDiscovered"), ("WasMapped", "wasMapped")):
                            value = _flag(event, src)
                            if value is not None and body.get(dest) is None:
                                # Preserve the original discovery/mapping condition;
                                # repeat scans after personal mapping must not erase it.
                                body[dest] = value
                        if type(event.get("WasFootfalled")) is bool and body.get("wasFootfalled") is None:
                            body["wasFootfalled"] = event["WasFootfalled"]
                        body["scanType"] = _text(event.get("ScanType"))
                        # Some versions of Scan contain verified Genuses before
                        # SAASignalsFound. Preserve that Frontier evidence.
                        if isinstance(event.get("Genuses"), list) and event["Genuses"]:
                            body["biologicalGenuses"] = _biological_genuses(event["Genuses"])
                            body["genusSource"] = "Frontier Scan"
                        if body["scanType"] not in {"NavBeaconDetail", "External"}:
                            body["personallyScanned"] = True
                            if not prior.get("personallyScanned") or not body.get("lastDataAcquiredAt") or self._carto_checkpoint(conn,commander) is None:
                                body["lastDataAcquiredAt"] = max(timestamp, _text(body.get("lastDataAcquiredAt")))
                    elif kind == "SAAScanComplete":
                        body["personallyMapped"] = True
                        used, target = _int(event.get("ProbesUsed")), _int(event.get("EfficiencyTarget"))
                        if used is not None and target is not None:
                            body["mappingEfficiency"] = used <= target
                        if not prior.get("personallyMapped") or not body.get("lastDataAcquiredAt") or self._carto_checkpoint(conn,commander) is None:
                            body["lastDataAcquiredAt"] = max(timestamp, _text(body.get("lastDataAcquiredAt")))
                    elif kind == "Disembark":
                        if event.get("OnPlanet") is True:
                            if event.get("FirstFootfall") is True:
                                body["ourFirstFootfall"] = True
                            elif body.get("wasFootfalled") is False:
                                # Prior Scan said no earlier footfall, and this
                                # Commander stepped out onto that world.
                                body["ourFirstFootfall"] = True
                    elif kind == "CodexEntry":
                        if not inserted:
                            # Already recognized Codex observations stay
                            # idempotent; only historical previously ignored
                            # variants are eligible for one repair.
                            matched = _bio_codex_identity(event)
                            known = body.get("bioIdentified") if isinstance(body.get("bioIdentified"), dict) else {}
                            prior_codex = known.get(matched[0].split(" ", 1)[0]) if matched else None
                            if (isinstance(prior_codex, dict) and matched
                                    and prior_codex.get("species") == matched[0]
                                    and _text(prior_codex.get("variant")) == matched[1]):
                                return None
                        _bio_record_codex(body, event)
                    elif kind == "ScanOrganic":
                        _biological_apply(body, event, None if historic else position, address, timestamp)
                        if body.get("wasFootfalled") is False and not historic:
                            body["ourFirstFootfall"] = True
                        if not historic and address == active:
                            system["lastOrganicBodyId"] = body_id
                        session = self._active_expedition(conn, commander)
                        if (kind == "ScanOrganic" and not historic and session is not None
                                and timestamp > session["started_at"]
                                and _text(event.get("ScanType")).casefold() == "analyse"):
                            _, species_id, _, species = _biological_identity(event)
                            if species_id:
                                conn.execute(
                                    "INSERT OR IGNORE INTO expedition_bio_credits "
                                    "(expedition_id,address,body_id,species_id,occurred_at,base) "
                                    "VALUES (?,?,?,?,?,?)",
                                    (session["id"], address, body_id, species_id, timestamp,
                                     BIO_REFERENCE_VALUES.get(species)),
                                )
                    else:
                        if kind == "SAASignalsFound" and isinstance(event.get("Genuses"), list) and event["Genuses"]:
                            body["biologicalGenuses"] = _biological_genuses(event["Genuses"])
                            body["genusSource"] = "Frontier SAASignalsFound"
                        signals = event.get("Signals")
                        if isinstance(signals, list):
                            body["signals"] = [
                                {"type": _text(s.get("Type_Localised") or s.get("Type")),
                                 "count": _int(s.get("Count"))}
                                for s in signals if isinstance(s, Mapping)
                            ]
                    self._save(conn, "bodies", commander, address, body, body_id)
                    if log_session is not None:
                        body_key = address + ":" + body_id
                        title = body.get("name") or ("Body " + body_id)
                        if kind == "Scan" and body.get("personallyScanned") and not prior.get("personallyScanned"):
                            viewed = _body_view(body)
                            planet = _text(viewed.get("planetClass"))
                            if event.get("WasDiscovered") is False:
                                first_kind = "first_system" if _primary_arrival_star(body,name) else "first_body"
                                log(first_kind, address if first_kind=="first_system" else body_key, body_id,title)
                            if planet and (planet.casefold() in {"earthlike body","earth-like world","water world","ammonia world"}
                                           or (type(viewed.get("mappingGainMin")) is int and viewed["mappingGainMin"] >= 1000000)):
                                low,high=viewed.get("mappingGainMin"),viewed.get("mappingGainMax")
                                detail=planet
                                if type(low) is int and type(high) is int and 0<low<=high:
                                    detail+=f" · DSS est. {low:,}–{high:,} Cr"
                                log("high_value",body_key,body_id,title,detail)
                        if kind in {"FSSBodySignals","SAASignalsFound"} and isinstance(event.get("Signals"),list):
                            count = _bio_signal_count(body)
                            if count > 0:
                                log("bio_signals",body_key,body_id,title,f"{count} biological signals")
                        if kind in {"Disembark","ScanOrganic"} and body.get("ourFirstFootfall") is True and not prior_footfall:
                            log("first_footfall",body_key,body_id,title)
                    if (not historic and address == active and timestamp
                            and timestamp >= _text(system.get("explorationVisitStartedAt"))):
                        # Flags in the new Scan event are stronger evidence than
                        # old persisted flags. Don't replay previous first claims.
                        if (kind == "Scan" and event.get("WasDiscovered") is False
                                and body.get("personallyScanned") and not prior.get("personallyScanned")):
                            first_kind = ("first_discovery_system"
                                          if _primary_arrival_star(body, _text(system.get("name")))
                                          else "first_discovery_body")
                            _record_exploration_alert(system, first_kind, body, timestamp)
                        if kind == "Scan" and body.get("scanType") not in {"NavBeaconDetail","External"} and not body.get("personallyMapped"):
                            viewed = _body_view(body)
                            planet = _text(viewed.get("planetClass"))
                            low,high = viewed.get("mappingGainMin"),viewed.get("mappingGainMax")
                            if planet and (planet.casefold() in {"earthlike body","earth-like world","water world","ammonia world"}
                                           or type(low) is int and low >= 1000000):
                                details = {"planetClass":planet}
                                if type(low) is int and type(high) is int and 0 < low <= high:
                                    details.update(dssGainMin=low,dssGainMax=high)
                                _record_exploration_alert(system,"high_value_body",body,timestamp,details)
                        # A new FSS/DSS signals event, not an old scan timestamp,
                        # is the authoritative discovery. A subsequent personal
                        # scan may upgrade an existing generic biological entry.
                        signals_live = kind in {"FSSBodySignals","SAASignalsFound"} and isinstance(event.get("Signals"),list)
                        bio_already = any(isinstance(row,dict) and row.get("bodyId")==body_id and row.get("kind") in {"bio_signals","hmc_bio"}
                                          for row in system.get("explorationAlerts") or [])
                        if (signals_live or kind=="Scan" and bio_already) and _bio_signal_count(body)>0:
                            _record_exploration_alert(system,"hmc_bio" if _hmc_bio_alert(body) else "bio_signals",body,timestamp)
                    if not historic and kind in {"Scan", "SAAScanComplete"} and address == active:
                        system["lastSurveyedBodyId"] = body_id
                    revalue_systems.add(address)
                    session = self._active_expedition(conn, commander)
                    # Journal timestamps are Frontier UTC. Never infer earnings
                    # from historic scans older than the user-pressed start.
                    if session is not None and timestamp and timestamp > session["started_at"]:
                        after = _body_view(body)
                        amount = 0
                        if kind == "Scan" and not prior.get("personallyScanned") and after.get("personallyScanned"):
                            amount = max(0, _int(after.get("currentValue")) or 0)
                        elif kind == "SAAScanComplete" and not prior.get("personallyMapped"):
                            # Mapping old, already-scanned data earns only the
                            # *new DSS increment*, never the earlier scan value.
                            full = _int(after.get("currentValue"))
                            scan = _int(prior.get("currentValue"))
                            if scan is None and prior.get("personallyScanned"):
                                scan = _int(_value(prior, mapped=False, efficient=False))
                            if full is not None and scan is not None:
                                amount = max(0, full - scan)
                        if amount:
                            conn.execute(
                                "INSERT OR IGNORE INTO expedition_credits "
                                "(expedition_id,digest,address,body_id,occurred_at,kind,amount) "
                                "VALUES (?,?,?,?,?,?,?)",
                                (session["id"], digest, address, body_id, timestamp, kind, amount),
                            )
                        elif log_session is not None and kind in {"Scan","SAAScanComplete"}:
                            # Preserve genuinely new but unvalued observations, not
                            # duplicate the credit rows that the browser already uses.
                            scanned = kind=="Scan" and not prior.get("personallyScanned") and after.get("personallyScanned")
                            mapped = kind=="SAAScanComplete" and not prior.get("personallyMapped")
                            if scanned or mapped:
                                log("scan" if scanned else "map",address+":"+body_id,body_id,body.get("name"))
            self._save(conn, "systems", commander, address, system)
            for touched in revalue_systems:
                self._revalue_system(conn, commander, touched)
            # Bulk historical replay must not calculate an all-system HUD
            # snapshot on every journal line; one snapshot after import is
            # sufficient and avoids work scaling quadratically with history.
            if historic:
                return {"imported": True}
            return self._apply_readback(conn, commander, active or address, defer_snapshot)

    def expire_intelligence(self, commander: str, address: str) -> None:
        """Permit a deliberate user refresh without deleting prior catalog facts."""
        with self.lock, self._connect() as conn:
            addr = _text(address)
            system = self._load(conn, "systems", _text(commander), addr)
            intel = system.get("intelligence")
            if isinstance(intel, dict):
                intel["expiresAt"] = 0
                system["intelligence"] = intel
                self._save(conn, "systems", _text(commander), addr, system)

    def cached_intelligence(self, commander: str, address: str) -> dict[str, Any] | None:
        """Cache survives restarts; expiration never destroys a previous result."""
        with self.lock, self._connect() as conn:
            system = self._load(conn, "systems", _text(commander), _text(address))
        intel = system.get("intelligence")
        return dict(intel) if isinstance(intel, dict) else None

    def set_intelligence(self, commander: str, address: str,
                         details: Mapping[str, Any], ttl_seconds: int = 43200) -> dict[str, Any]:
        """Store derived community facts, never synthesize journal scans/earnings."""
        with self.lock, self._connect() as conn:
            addr = _text(address)
            system = self._load(conn, "systems", _text(commander), addr)
            if not addr or not system:
                return self._snapshot(conn, _text(commander), addr)
            intel = dict(details)
            intel["fetchedAt"] = int(time.time())
            intel["expiresAt"] = int(time.time()) + max(600, min(86400, int(ttl_seconds)))
            system["intelligence"] = intel
            self._save(conn, "systems", _text(commander), addr, system)
            row = conn.execute("SELECT active_address FROM meta WHERE commander=?", (_text(commander),)).fetchone()
            return self._snapshot(conn, _text(commander), row["active_address"] if row else addr)

    def set_eddiscovery_history(self, commander: str, system_name: str,
                                address: str, data: Mapping[str, Any]) -> dict[str, Any]:
        """Cache EDDiscovery's *historical* personal scan record separately.

        Do not synthesize journal events, first-claim awards, or expedition
        earnings from this optional external application's prior scans.
        """
        cmdr, addr = _text(commander), _text(address)
        if not cmdr or not addr.isdecimal() or not _text(system_name):
            raise ValueError("invalid_edd_system_identity")
        if str(data.get("systemAddress") or "") != addr or not data.get("verifiedSystemIdentity"):
            raise ValueError("unverified_edd_history")
        if data.get("sourceSystem", "").casefold() != system_name.casefold():
            raise ValueError("edd_history_system_mismatch")
        with self.lock, self._connect() as conn:
            system = self._load(conn, "systems", cmdr, addr)
            if system.get("name") and _text(system["name"]).casefold() != system_name.casefold():
                raise ValueError("edd_history_current_system_mismatch")
            system["address"] = addr
            system["name"] = system_name
            # Limit local JSON size; never accept journal records or arbitrary
            # metadata through the EDDiscovery sidecar.
            limited = dict(data)
            limited["bodies"] = list(data.get("bodies") or [])[:200]
            limited["recordedAt"] = self._utc_now()
            system["eddiscoveryHistory"] = limited
            self._save(conn, "systems", cmdr, addr, system)
            row = conn.execute("SELECT active_address FROM meta WHERE commander=?",
                               (cmdr,)).fetchone()
            return self._snapshot(conn, cmdr, row["active_address"] if row else addr)

    def record_carto_reference(self, commander: str, observed_actual: Any, system_name: str = "") -> dict[str, Any]:
        """Record a manual Universal Cartographics quote as a calibration reference.

        Manual quotes never mark exploration data sold, affect expedition credit,
        or pretend to be Frontier journal payout events.
        """
        cmdr = _text(commander)
        actual = _int(observed_actual)
        if not cmdr or actual is None or not 0 <= actual <= 2_000_000_000:
            raise ValueError("invalid_carto_quote")
        with self.lock, self._connect() as conn:
            row = conn.execute(
                "SELECT active_address FROM meta WHERE commander=?", (cmdr,),
            ).fetchone()
            address = row["active_address"] if row else ""
            if system_name:
                matches = [
                    row["address"] for row in conn.execute(
                        "SELECT address,info FROM systems WHERE commander=?", (cmdr,),
                    ) if _text(json.loads(row["info"]).get("name")).casefold() == _text(system_name).casefold()
                ]
                if len(matches) != 1:
                    raise ValueError("quote_system_unavailable_or_ambiguous")
                address = matches[0]
            if not address:
                raise ValueError("current_system_unavailable")
            # Store the uncalibrated raw model, not a prior correction.
            with self._connect() as ref_conn:
                system_snap = self._snapshot(ref_conn, cmdr, address)
            model = system_snap.get("currentSystemBaseEstimate")
            if type(model) is not int or model <= 0:
                raise ValueError("system_estimate_unavailable")
            conn.execute(
                "INSERT INTO carto_reference VALUES (?,?,?,?,?) "
                "ON CONFLICT(commander,address) DO UPDATE SET "
                "observed_actual=excluded.observed_actual, model_estimate=excluded.model_estimate, "
                "recorded_at=excluded.recorded_at",
                (cmdr, address, actual, model, self._utc_now()),
            )
            return self._snapshot(conn, cmdr, address)

    def snapshot(self, commander: str) -> dict[str, Any]:
        with self.lock, self._connect() as conn:
            row = conn.execute(
                "SELECT active_address FROM meta WHERE commander=?", (_text(commander),)
            ).fetchone()
            return self._snapshot(conn, _text(commander), row["active_address"] if row else "")

    def _snapshot(self, conn: sqlite3.Connection, commander: str, active: str) -> dict[str, Any]:
        current = self._load(conn, "systems", commander, active) if active else {}
        bodies = []
        if active:
            bodies = [
                _body_view(json.loads(row["info"])) for row in conn.execute(
                    "SELECT info FROM bodies WHERE commander=? AND address=?", (commander, active)
                )
            ]
        countable_bodies = [body for body in bodies if _countable_fss_body(body)]
        director_advisor = _mapping_advisor(countable_bodies, limit=DIRECTOR_LIMIT)
        advisor = {**director_advisor, "targets": director_advisor["targets"][:8],
                   "targetsTruncated": max(0, director_advisor["eligibleCount"] - 8)}
        bodies.sort(key=lambda body: (-(body.get("mappingGain") or 0), body.get("name", "")))
        known_current = [b["currentValue"] for b in bodies if b["currentValue"] is not None]
        firsts = [b for b in countable_bodies if b.get("personallyScanned") and b.get("wasDiscovered") is False]
        primary = next((b for b in bodies
                        if _primary_arrival_star(b, _text(current.get("name")))), None)
        if primary and primary.get("wasDiscovered") is False:
            discovery = "potential_first_arrival_star"
        elif primary and primary.get("wasDiscovered") is True:
            discovery = "previously_discovered_arrival_star"
        elif firsts:
            discovery = "new_body_candidates"
        else:
            discovery = "unknown"
        unsold = covered = uncertain = 0
        for row in conn.execute("SELECT info FROM systems WHERE commander=?", (commander,)):
            estimate = json.loads(row["info"])
            unsold += max(0, _int(estimate.get("estimatedOutstanding")) or 0)
            covered += max(0, _int(estimate.get("valueCoverage")) or 0)
            uncertain += max(0,_int(estimate.get("cartoUncertainOutstanding")) or 0)
        sale_total = conn.execute(
            "SELECT COALESCE(SUM(total),0) AS total FROM sales WHERE commander=?", (commander,)
        ).fetchone()["total"]
        checkpoint = self._carto_checkpoint(conn,commander)
        pending_sale = bool(conn.execute("SELECT 1 FROM sales WHERE commander=? AND rowid>? LIMIT 1",
                           (commander,checkpoint["sale_cursor"])).fetchone()) if checkpoint is not None else bool(sale_total)
        comparisons = conn.execute(
            "SELECT address,observed_actual,model_estimate FROM carto_reference WHERE commander=?",
            (commander,),
        ).fetchall()
        current_ref = next((row for row in comparisons if row["address"] == active), None)
        # Calibrate only after several distinct, manually entered systems.
        # One example is evidence of a gap, not a universal multiplier.
        ratios = sorted(
            max(0.5, min(3.0, row["observed_actual"] / row["model_estimate"]))
            for row in comparisons if row["model_estimate"] > 0 and row["observed_actual"] > 0
        )
        # Reference ratios are diagnostics, NOT a correction: observed
        # Frontier differences can include first discovery, full-system,
        # Powerplay and sale-context factors that vary by system.
        # Do not silently multiply unrelated worlds by a global factor.
        median_reference_ratio = ratios[len(ratios) // 2] if len(ratios) >= 3 else None
        bio_rows = [_biological_opportunity(body) for body in bodies]
        bio_rows = [row for row in bio_rows if row is not None]
        # Confirmed sale accounting is independent from UC cartographics.
        bio_sales = conn.execute(
            "SELECT COALESCE(SUM(base),0) AS base, COALESCE(SUM(bonus),0) AS bonus, "
            "COUNT(*) AS count FROM bio_sales WHERE commander=?", (commander,)
        ).fetchone()
        current_raw = sum(known_current) if known_current else None
        estimated_quote = current_raw
        return {
            "schemaVersion": 1,
            "exobiology": {
                "source": "frontier_journal_local",
                "model": BIO_REFERENCE_MODEL,
                "habitatModel": BIO_HABITAT_VERSION,
                "baseValueSource": BIO_PRICE_SOURCE,
                "valuedSpeciesInCatalog": len(BIO_REFERENCE_VALUES),
                "habitatRuleCount": len(BIO_HABITAT_RULES),
                "distanceSource": BIO_DISTANCE_SOURCE,
                "valueCatalogComplete": False,
                "biologicalBodies": bio_rows[:60],
                "biologicalBodiesTruncated": max(0, len(bio_rows) - 60),
                "confirmedSalesLifetime": bio_sales["base"] + bio_sales["bonus"],
                "confirmedBaseLifetime": bio_sales["base"],
                "confirmedBonusLifetime": bio_sales["bonus"],
                "saleEvents": bio_sales["count"],
                "outstandingEstimate": None,
                "outstandingStatus": "not_reconciled_by_origin",
                "currentSystemCompletedEstimate": sum(row["estimatedCompleteBase"] for row in bio_rows),
                "currentSystemValuedCompletedCount": sum(row["knownValueCoverage"] for row in bio_rows),
                "note": "Species not identified until organic journal observation; genus and signals are separate evidence. Sales lack body identity.",
            },
            "source": "frontier_journal_local",
            "commander": commander,
            "system": current or None,
            "discoveryStatus": discovery,
            "intelligence": current.get("intelligence") if current else None,
            "eddiscoveryHistory": current.get("eddiscoveryHistory") if current else None,
            "explorationAlertSchema": 2,
            "explorationAlerts": _live_exploration_alerts(current, bodies) if current else [],
            "explorationAlertCounts": _exploration_alert_counts(current, bodies) if current else {},
            "knownBodies": len(countable_bodies),
            "personallyScannedBodies": sum(bool(b.get("personallyScanned")) for b in countable_bodies),
            "personallyMappedBodies": sum(bool(b.get("personallyMapped")) for b in countable_bodies),
            "asteroidClusterScansExcluded": len(bodies) - len(countable_bodies),
            "potentialFirstBodies": len(firsts),
            "currentSystemKnownEstimates": sum(known_current),
            "currentSystemEstimate": estimated_quote,
            "currentSystemBaseEstimate": current_raw,
            "currentSystemEstimateMeaning": (
                "observed_scans_excludes_unmeasured_system_completion_and_sale_modifiers"
            ),
            "cartographicsComparison": {
                "actualQuote": current_ref["observed_actual"] if current_ref else None,
                "modelAtQuote": current_ref["model_estimate"] if current_ref else None,
                "references": len(ratios),
                "diagnosticMedianRatio": round(median_reference_ratio, 4) if median_reference_ratio else None,
                "calibrationFactor": None,
                "calibrationReady": False,
                "calibrationStatus": "reference_only_pending_bonus_model_validation",
                "note": "Manual quotes are not proof of sold data or guaranteed future payouts",
            },
            "expedition": self._expedition_view(conn, commander, active),
            "currentSystemValueCoverage": len(known_current),
            "additionalMappingPotential": sum(b.get("mappingGainMax") or 0 for b in bodies),
            "additionalMappingPotentialMin": sum(b.get("mappingGainMin") or 0 for b in bodies),
            "additionalMappingPotentialMax": sum(b.get("mappingGainMax") or 0 for b in bodies),
            "mappingAdvisor": advisor,
            "targetDirector": _target_director(countable_bodies, director_advisor, bio_rows),
            "confirmedSalesLifetime": sale_total,
            "confirmedSalesBasis": "Frontier journal TotalEarnings; may include bonuses",
            "unsoldEstimate": unsold if covered or checkpoint is not None and not uncertain else None,
            "unsoldValueCoverage": covered,
            "unsoldEstimateStatus": (
                "incomplete_sale_reconciliation" if pending_sale else
                "incomplete_valuation" if checkpoint is not None and uncertain else
                "estimated_from_confirmed_empty_checkpoint" if checkpoint is not None else "estimated_from_scanned_journal_bodies"
            ),
            "cartographicEstimateExcludes": [
                "system_completion_bonuses", "powerplay_or_station_modifiers",
                "sale_page_effects", "unscanned_bodies",
            ],
            "valueModel": MODEL,
            "valuesAreEstimates": True,
            "bodies": bodies[:40],
            "bodyCountTruncated": max(0, len(bodies)-40),
        }

