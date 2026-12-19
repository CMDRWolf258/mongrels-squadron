"""Raven Colonial API adapter and construction cart calculations.

Network reads are isolated from the EDMC journal callback and HUD render loop.
Raven is authoritative; all quantities are outstanding tonnes, not original BOM.
"""
from __future__ import annotations

import json
import hashlib
import os
import sqlite3
from contextlib import closing
import tempfile
from pathlib import Path
import re
from collections import defaultdict, deque
from datetime import datetime, timezone
from urllib.parse import quote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

API_ROOT = "https://ravencolonial.net"
MAX_RESPONSE = 4 * 1024 * 1024
# English market names and categories, matched by Frontier's commodity symbols.
# Reference: EDCD/FDevIDs commodity.csv, blob cc352808c6823b15cad60f04378196d9a01ab65b
# https://github.com/EDCD/FDevIDs/blob/master/commodity.csv
# Includes the standard commodity catalog (not rare-goods catalogs).
_COMMODITY_REFERENCE = (
    ("Platinum", "Metals", "Platinum"),
    ("Palladium", "Metals", "Palladium"),
    ("Gold", "Metals", "Gold"),
    ("Silver", "Metals", "Silver"),
    ("Bertrandite", "Minerals", "Bertrandite"),
    ("Indite", "Minerals", "Indite"),
    ("Gallite", "Minerals", "Gallite"),
    ("Coltan", "Minerals", "Coltan"),
    ("Uraninite", "Minerals", "Uraninite"),
    ("Lepidolite", "Minerals", "Lepidolite"),
    ("Cobalt", "Metals", "Cobalt"),
    ("Rutile", "Minerals", "Rutile"),
    ("Bauxite", "Minerals", "Bauxite"),
    ("Water", "Chemicals", "Water"),
    ("Beryllium", "Metals", "Beryllium"),
    ("Indium", "Metals", "Indium"),
    ("Gallium", "Metals", "Gallium"),
    ("Tantalum", "Metals", "Tantalum"),
    ("Uranium", "Metals", "Uranium"),
    ("Lithium", "Metals", "Lithium"),
    ("Titanium", "Metals", "Titanium"),
    ("Copper", "Metals", "Copper"),
    ("Aluminium", "Metals", "Aluminium"),
    ("Algae", "Foods", "Algae"),
    ("FruitAndVegetables", "Foods", "Fruit and Vegetables"),
    ("Grain", "Foods", "Grain"),
    ("Animalmeat", "Foods", "Animal Meat"),
    ("Fish", "Foods", "Fish"),
    ("FoodCartridges", "Foods", "Food Cartridges"),
    ("SyntheticMeat", "Foods", "Synthetic Meat"),
    ("Tea", "Foods", "Tea"),
    ("Coffee", "Foods", "Coffee"),
    ("Leather", "Textiles", "Leather"),
    ("NaturalFabrics", "Textiles", "Natural Fabrics"),
    ("SyntheticFabrics", "Textiles", "Synthetic Fabrics"),
    ("Polymers", "Industrial Materials", "Polymers"),
    ("Semiconductors", "Industrial Materials", "Semiconductors"),
    ("Superconductors", "Industrial Materials", "Superconductors"),
    ("HydrogenFuel", "Chemicals", "Hydrogen Fuel"),
    ("MineralOil", "Chemicals", "Mineral Oil"),
    ("Explosives", "Chemicals", "Explosives"),
    ("Pesticides", "Chemicals", "Pesticides"),
    ("AgriculturalMedicines", "Medicines", "Agri-Medicines"),
    ("PerformanceEnhancers", "Medicines", "Performance Enhancers"),
    ("BasicMedicines", "Medicines", "Basic Medicines"),
    ("BasicNarcotics", "Legal Drugs", "Narcotics"),
    ("Tobacco", "Legal Drugs", "Tobacco"),
    ("Beer", "Legal Drugs", "Beer"),
    ("Wine", "Legal Drugs", "Wine"),
    ("Liquor", "Legal Drugs", "Liquor"),
    ("PowerGenerators", "Machinery", "Power Generators"),
    ("WaterPurifiers", "Machinery", "Water Purifiers"),
    ("HeliostaticFurnaces", "Machinery", "Microbial Furnaces"),
    ("MineralExtractors", "Machinery", "Mineral Extractors"),
    ("CropHarvesters", "Machinery", "Crop Harvesters"),
    ("MarineSupplies", "Machinery", "Marine Equipment"),
    ("ComputerComponents", "Technology", "Computer Components"),
    ("HazardousEnvironmentSuits", "Technology", "H.E. Suits"),
    ("Robotics", "Technology", "Robotics"),
    ("AutoFabricators", "Technology", "Auto-Fabricators"),
    ("AnimalMonitors", "Technology", "Animal Monitors"),
    ("AquaponicSystems", "Technology", "Aquaponic Systems"),
    ("AdvancedCatalysers", "Technology", "Advanced Catalysers"),
    ("TerrainEnrichmentSystems", "Technology", "Land Enrichment Systems"),
    ("PersonalWeapons", "Weapons", "Personal Weapons"),
    ("BattleWeapons", "Weapons", "Battle Weapons"),
    ("ReactiveArmour", "Weapons", "Reactive Armour"),
    ("NonLethalWeapons", "Weapons", "Non-Lethal Weapons"),
    ("DomesticAppliances", "Consumer Items", "Domestic Appliances"),
    ("ConsumerTechnology", "Consumer Items", "Consumer Technology"),
    ("Clothing", "Consumer Items", "Clothing"),
    ("Slaves", "Slavery", "Slaves"),
    ("Biowaste", "Waste", "Biowaste"),
    ("ToxicWaste", "Waste", "Toxic Waste"),
    ("ChemicalWaste", "Waste", "Chemical Waste"),
    ("Scrap", "Waste", "Scrap"),
    ("ProgenitorCells", "Medicines", "Progenitor Cells"),
    ("CombatStabilisers", "Medicines", "Combat Stabilisers"),
    ("ResonatingSeparators", "Technology", "Resonating Separators"),
    ("BioReducingLichen", "Technology", "Bioreducing Lichen"),
    ("AtmosphericExtractors", "Machinery", "Atmospheric Processors"),
    ("Drones", "NonMarketable", "Limpets"),
    ("USSCargoBlackBox", "Salvage", "Black Box"),
    ("USSCargoTradeData", "Salvage", "Trade Data"),
    ("USSCargoMilitaryPlans", "Salvage", "Military Plans"),
    ("USSCargoAncientArtefact", "Salvage", "Ancient Artefact"),
    ("USSCargoRareArtwork", "Salvage", "Rare Artwork"),
    ("USSCargoExperimentalChemicals", "Salvage", "Experimental Chemicals"),
    ("USSCargoRebelTransmissions", "Salvage", "Rebel Transmissions"),
    ("USSCargoPrototypeTech", "Salvage", "Prototype Tech"),
    ("USSCargoTechnicalBlueprints", "Salvage", "Technical Blueprints"),
    ("ImperialSlaves", "Slavery", "Imperial Slaves"),
    ("UnknownArtifact", "Salvage", "Thargoid Sensor"),
    ("AiRelics", "Salvage", "AI Relics"),
    ("Hafnium178", "Metals", "Hafnium 178"),
    ("Painite", "Minerals", "Painite"),
    ("Antiquities", "Salvage", "Antiquities"),
    ("MilitaryIntelligence", "Salvage", "Military Intelligence"),
    ("Osmium", "Metals", "Osmium"),
    ("SAP8CoreContainer", "Salvage", "SAP 8 Core Container"),
    ("TrinketsOfFortune", "Consumer Items", "Trinkets of Hidden Fortune"),
    ("WreckageComponents", "Salvage", "Wreckage Components"),
    ("EncriptedDataStorage", "Salvage", "Encrypted Data Storage"),
    ("OccupiedCryoPod", "Salvage", "Occupied Escape Pod"),
    ("PersonalEffects", "Salvage", "Personal Effects"),
    ("ComercialSamples", "Salvage", "Commercial Samples"),
    ("TacticalData", "Salvage", "Tactical Data"),
    ("AssaultPlans", "Salvage", "Assault Plans"),
    ("EncryptedCorrespondence", "Salvage", "Encrypted Correspondence"),
    ("DiplomaticBag", "Salvage", "Diplomatic Bag"),
    ("ScientificResearch", "Salvage", "Scientific Research"),
    ("ScientificSamples", "Salvage", "Scientific Samples"),
    ("PoliticalPrisoner", "Salvage", "Political Prisoners"),
    ("Hostage", "Salvage", "Hostages"),
    ("LargeExplorationDataCash", "Salvage", "Large Survey Data Cache"),
    ("SmallExplorationDataCash", "Salvage", "Small Survey Data Cache"),
    ("AntiqueJewellery", "Salvage", "Antique Jewellery"),
    ("PreciousGems", "Salvage", "Precious Gems"),
    ("EarthRelics", "Salvage", "Earth Relics"),
    ("GeneBank", "Salvage", "Gene Bank"),
    ("TimeCapsule", "Salvage", "Time Capsule"),
    ("Cryolite", "Minerals", "Cryolite"),
    ("Goslarite", "Minerals", "Goslarite"),
    ("Moissanite", "Minerals", "Moissanite"),
    ("Pyrophyllite", "Minerals", "Pyrophyllite"),
    ("Lanthanum", "Metals", "Lanthanum"),
    ("Thallium", "Metals", "Thallium"),
    ("Bismuth", "Metals", "Bismuth"),
    ("Thorium", "Metals", "Thorium"),
    ("CeramicComposites", "Industrial Materials", "Ceramic Composites"),
    ("SyntheticReagents", "Chemicals", "Synthetic Reagents"),
    ("NerveAgents", "Chemicals", "Nerve Agents"),
    ("SurfaceStabilisers", "Chemicals", "Surface Stabilisers"),
    ("BootlegLiquor", "Legal Drugs", "Bootleg Liquor"),
    ("GeologicalEquipment", "Machinery", "Geological Equipment"),
    ("ThermalCoolingUnits", "Machinery", "Thermal Cooling Units"),
    ("BuildingFabricators", "Machinery", "Building Fabricators"),
    ("MuTomImager", "Technology", "Muon Imager"),
    ("StructuralRegulators", "Technology", "Structural Regulators"),
    ("Landmines", "Weapons", "Landmines"),
    ("SkimerComponents", "Machinery", "Skimmer Components"),
    ("EvacuationShelter", "Consumer Items", "Evacuation Shelter"),
    ("GeologicalSamples", "Salvage", "Geological Samples"),
    ("MetaAlloys", "Industrial Materials", "Meta-Alloys"),
    ("Taaffeite", "Minerals", "Taaffeite"),
    ("Jadeite", "Minerals", "Jadeite"),
    ("UnstableDataCore", "Salvage", "Unstable Data Core"),
    ("DamagedEscapePod", "Salvage", "Damaged Escape Pod"),
    ("Praseodymium", "Metals", "Praseodymium"),
    ("Bromellite", "Minerals", "Bromellite"),
    ("Samarium", "Metals", "Samarium"),
    ("LowTemperatureDiamond", "Minerals", "Low Temperature Diamonds"),
    ("HydrogenPeroxide", "Chemicals", "Hydrogen Peroxide"),
    ("LiquidOxygen", "Chemicals", "Liquid oxygen"),
    ("MethanolMonohydrateCrystals", "Minerals", "Methanol Monohydrate Crystals"),
    ("LithiumHydroxide", "Minerals", "Lithium Hydroxide"),
    ("MethaneClathrate", "Minerals", "Methane Clathrate"),
    ("InsulatingMembrane", "Industrial Materials", "Insulating Membrane"),
    ("CMMComposite", "Industrial Materials", "CMM Composite"),
    ("CoolingHoses", "Industrial Materials", "Micro-weave Cooling Hoses"),
    ("NeofabricInsulation", "Industrial Materials", "Neofabric Insulation"),
    ("ArticulationMotors", "Machinery", "Articulation Motors"),
    ("HNShockMount", "Machinery", "HN Shock Mount"),
    ("EmergencyPowerCells", "Machinery", "Emergency Power Cells"),
    ("PowerConverter", "Machinery", "Power Converter"),
    ("PowerGridAssembly", "Machinery", "Energy Grid Assembly"),
    ("PowerTransferConduits", "Machinery", "Power Transfer Bus"),
    ("RadiationBaffle", "Machinery", "Radiation Baffle"),
    ("ExhaustManifold", "Machinery", "Exhaust Manifold"),
    ("ReinforcedMountingPlate", "Machinery", "Reinforced Mounting Plate"),
    ("HeatsinkInterlink", "Machinery", "Heatsink Interlink"),
    ("MagneticEmitterCoil", "Machinery", "Magnetic Emitter Coil"),
    ("ModularTerminals", "Machinery", "Modular Terminals"),
    ("Nanobreakers", "Technology", "Nanobreakers"),
    ("TelemetrySuite", "Technology", "Telemetry Suite"),
    ("MicroControllers", "Technology", "Micro Controllers"),
    ("IonDistributor", "Machinery", "Ion Distributor"),
    ("DiagnosticSensor", "Technology", "Hardware Diagnostic Sensor"),
    ("UnknownArtifact2", "Salvage", "Thargoid Probe"),
    ("ConductiveFabrics", "Textiles", "Conductive Fabrics"),
    ("MilitaryGradeFabrics", "Textiles", "Military Grade Fabrics"),
    ("AdvancedMedicines", "Medicines", "Advanced Medicines"),
    ("MedicalDiagnosticEquipment", "Technology", "Medical Diagnostic Equipment"),
    ("SurvivalEquipment", "Consumer Items", "Survival Equipment"),
    ("DataCore", "Salvage", "Data Core"),
    ("MysteriousIdol", "Salvage", "Mysterious Idol"),
    ("ProhibitedResearchMaterials", "Salvage", "Prohibited Research Materials"),
    ("AntimatterContainmentUnit", "Salvage", "Antimatter Containment Unit"),
    ("SpacePioneerRelics", "Salvage", "Space Pioneer Relics"),
    ("FossilRemnants", "Salvage", "Fossil Remnants"),
    ("AncientRelic", "Salvage", "Guardian Relic"),
    ("AncientOrb", "Salvage", "Guardian Orb"),
    ("AncientCasket", "Salvage", "Guardian Casket"),
    ("AncientTablet", "Salvage", "Guardian Tablet"),
    ("AncientUrn", "Salvage", "Guardian Urn"),
    ("AncientTotem", "Salvage", "Guardian Totem"),
    ("UnknownResin", "Salvage", "Thargoid Resin"),
    ("UnknownBiologicalMatter", "Salvage", "Thargoid Biological Matter"),
    ("UnknownTechnologySamples", "Salvage", "Thargoid Technology Samples"),
    ("UnknownArtifact3", "Salvage", "Thargoid Link"),
    ("ThargoidHeart", "Salvage", "Thargoid Heart"),
    ("ThargoidTissueSampleType1", "Salvage", "Thargoid Cyclops Tissue Sample"),
    ("ThargoidTissueSampleType2", "Salvage", "Thargoid Basilisk Tissue Sample"),
    ("ThargoidTissueSampleType3", "Salvage", "Thargoid Medusa Tissue Sample"),
    ("ThargoidScoutTissueSample", "Salvage", "Thargoid Scout Tissue Sample"),
    ("AncientKey", "Salvage", "Ancient Key"),
    ("ThargoidTissueSampleType4", "Salvage", "Thargoid Hydra Tissue Sample"),
    ("M_TissueSample_Fluid", "Salvage", "Mollusc Fluid"),
    ("M_TissueSample_Soft", "Salvage", "Mollusc Soft Tissue"),
    ("M_TissueSample_Nerves", "Salvage", "Mollusc Brain Tissue"),
    ("S_TissueSample_Cells", "Salvage", "Pod Core Tissue"),
    ("S_TissueSample_Surface", "Salvage", "Pod Dead Tissue"),
    ("S_TissueSample_Core", "Salvage", "Pod Surface Tissue"),
    ("P_ParticulateSample", "Salvage", "Anomaly Particles"),
    ("S9_TissueSample_Shell", "Salvage", "Pod Tissue"),
    ("M3_TissueSample_Membrane", "Salvage", "Mollusc Membrane"),
    ("M3_TissueSample_Mycelium", "Salvage", "Mollusc Mycelium"),
    ("M3_TissueSample_Spores", "Salvage", "Mollusc Spores"),
    ("S6_TissueSample_Mesoglea", "Salvage", "Pod Mesoglea"),
    ("S6_TissueSample_Cells", "Salvage", "Pod Outer Tissue"),
    ("S6_TissueSample_Coenosarc", "Salvage", "Pod Shell Tissue"),
    ("Rhodplumsite", "Minerals", "Rhodplumsite"),
    ("Serendibite", "Minerals", "Serendibite"),
    ("Monazite", "Minerals", "Monazite"),
    ("Musgravite", "Minerals", "Musgravite"),
    ("Benitoite", "Minerals", "Benitoite"),
    ("Grandidierite", "Minerals", "Grandidierite"),
    ("Alexandrite", "Minerals", "Alexandrite"),
    ("Opal", "Minerals", "Void Opal"),
    ("RockforthFertiliser", "Chemicals", "Rockforth Fertiliser"),
    ("AgronomicTreatment", "Chemicals", "Agronomic Treatment"),
    ("Tritium", "Chemicals", "Tritium"),
    ("OnionHeadC", "Legal Drugs", "Onionhead Gamma Strain"),
    ("AncientRelicTG", "Salvage", "Unclassified Relic"),
    ("ThargoidTissueSampleType5", "Salvage", "Thargoid Orthrus Tissue Sample"),
    ("ThargoidGeneratorTissueSample", "Salvage", "Caustic Tissue Sample"),
    ("UnocuppiedEscapePod", "Salvage", "Unoccupied Escape Pod"),
    ("ThargoidTissueSampleType6", "Salvage", "Thargoid Glaive Tissue Sample"),
    ("ThargoidTissueSampleType7", "Salvage", "Thargoid Scythe Tissue Sample"),
    ("ThargoidTissueSampleType9a", "Salvage", "Titan Deep Tissue Sample"),
    ("ThargoidTissueSampleType9b", "Salvage", "Titan Tissue Sample"),
    ("ThargoidTissueSampleType9c", "Salvage", "Titan Partial Tissue Sample"),
    ("ThargoidTissueSampleType10a", "Salvage", "Titan Maw Deep Tissue Sample"),
    ("ThargoidTissueSampleType10b", "Salvage", "Titan Maw Tissue Sample"),
    ("ThargoidTissueSampleType10c", "Salvage", "Titan Maw Partial Tissue Sample"),
    ("UnknownSack", "Salvage", "Protective Membrane Scrap"),
    ("ThargoidPod", "Salvage", "Xenobiological Prison Pod"),
    ("CoralSap", "Salvage", "Coral Sap"),
    ("UnknownMineral", "Salvage", "Impure Spire Mineral"),
    ("UnknownRefinedMineral", "Salvage", "Semi-Refined Spire Mineral"),
    ("ThargoidTitanDriveComponent", "Salvage", "Titan Drive Component"),
    ("ThargoidCystSpecimen", "Salvage", "Cyst Specimen"),
    ("ThargoidBoneFragments", "Salvage", "Bone Fragments"),
    ("ThargoidOrganSample", "Salvage", "Organ Sample"),
    ("Steel", "Metals", "Steel"),
    ("Haematite", "Minerals", "Haematite"),
    ("CuratedCommodity", "Industrial Materials", "Curated Commodity Package"),
    ("Iridium", "Metals", "Iridium"),
    ("Helium", "Chemicals", "Helium"),
    ("Helium3", "Chemicals", "Helium-3"),
    ("Bastnasite", "Minerals", "Bastnasite"),
    ("Deuterium", "Minerals", "Deuterium"),
    ("Thortveitite", "Minerals", "Thortveitite"),
    ("QuartzPyroxenite", "Minerals", "Quartz Pyroxenite"),
    ("Olivine", "Minerals", "Olivine"),
    ("PericlaseDunite", "Minerals", "Periclase Dunite"),
    ("Sapphire", "Minerals", "Sapphire"),
    ("Diamond", "Minerals", "Diamond"),
    ("Ruby", "Minerals", "Ruby"),
    ("Magnesite", "Minerals", "Magnesite"),
)
# Market category order is alphabetical, except unknown/unmarketable items last.
CATEGORIES = ["Chemicals","Consumer Items","Foods","Industrial Materials","Legal Drugs","Machinery","Medicines","Metals","Minerals","Salvage","Slavery","Technology","Textiles","Waste","Weapons"]
CATEGORIES += ["NonMarketable", "Other"]

def commodity_key(value):
    text = str(value or "").strip().strip("$;")
    return re.sub(r"[^a-z0-9]", "", re.sub(r"_name$", "", text, flags=re.I).lower())

# Display aliases only: keep Raven/journal quantity and reporting keys unchanged.
LABELS = {}
for _symbol, _category, _name in _COMMODITY_REFERENCE:
    LABELS[commodity_key(_symbol)] = (_category, _name)
    LABELS[commodity_key(_name)] = (_category, _name)

def commodity_label(key, info=None):
    """Prefer verified English market names; never replace abbreviations with symbols."""
    category, name = LABELS.get(key, ("Other", "Unrecognized commodity"))
    if isinstance(info, dict):
        live_name = str(info.get("name") or "").strip()
        live_category = str(info.get("category") or "").strip()
        # Do not let a raw lowercase journal symbol undo the canonical
        # name. A verified live label may supply a capitalization variant.
        if live_name and live_name.casefold() == name.casefold() and not live_name.islower():
            name = live_name
        elif key not in LABELS and live_name and not live_name.startswith("$") and not live_name.lower().endswith("_name;"):
            if re.search(r"[\s.-]", live_name) or (live_name[0].isupper() and live_name[1:].islower()):
                name = live_name
        if key not in LABELS and live_category and not live_category.startswith("$"):
            category = live_category
    return category, name

def quantity(value):
    if isinstance(value, bool):
        raise ValueError("invalid_quantity")
    if isinstance(value, int) or isinstance(value, str) and re.fullmatch(r"-?\d+", value):
        return max(0, int(value))
    raise ValueError("invalid_quantity")

def cargo_map(value):
    if not isinstance(value, dict):
        raise ValueError("invalid_cargo_map")
    out = {}
    for name, count in value.items():
        key = commodity_key(name)
        if not key or key in out:
            raise ValueError("invalid_commodity_key")
        out[key] = quantity(count)
    return out

def project_view(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("buildId"), str) or not raw["buildId"]:
        raise ValueError("invalid_project")
    links = raw.get("linkedFC")
    if links is None:
        links = []
    if not isinstance(links, list):
        raise ValueError("invalid_carrier_links")
    carriers = []
    for link in links:
        if not isinstance(link, dict) or not re.fullmatch(r"\d{1,20}", str(link.get("marketId") or "")):
            raise ValueError("invalid_carrier_link")
        market = str(link["marketId"])
        if market not in carriers:
            carriers.append(market)
    project = {"id": raw["buildId"], "name": str(raw.get("buildName") or raw["buildId"]),
            "buildType": str(raw.get("buildType") or "").strip(),
            "system": str(raw.get("systemName") or ""), "marketId": str(raw.get("marketId") or ""),
            "complete": raw.get("complete") is True, "need": cargo_map(raw.get("commodities")),
            "carriers": carriers}
    # maxNeed is Raven's total required cargo, also populated from the
    # construction depot's absolute RequiredAmount observations.
    total=raw.get("maxNeed")
    if type(total) is int and 0<total<=10**9 and sum(project["need"].values())<=total:
        project["maxNeed"]=total
    return project

# Single bounded last-good requirements file. No credentials, carrier stock,
# journal data, delivery previews, or reporting ledger.
OFFLINE_MAX_BYTES = 256 * 1024
OFFLINE_MAX_AGE = 7 * 86400

def _offline_path():
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
    return base / "MongrelScout" / "raven-requirements.json"

def _offline_owner(commander):
    if not isinstance(commander,str) or not commander.strip():
        raise ValueError("missing_commander")
    return hashlib.sha256(commander.strip().casefold().encode()).hexdigest()

def offline_fresh(snapshot):
    try:
        stamp = datetime.fromisoformat(snapshot["updatedAt"].replace("Z","+00:00"))
        if stamp.tzinfo is None:
            return False
        age = (datetime.now(timezone.utc)-stamp).total_seconds()
        return 0 <= age <= OFFLINE_MAX_AGE
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return False

def _offline_requirements(snapshot):
    if not isinstance(snapshot,dict) or not offline_fresh(snapshot):
        raise ValueError("invalid_offline_snapshot")
    def label(value, limit, required=False):
        if not isinstance(value,str) or len(value)>limit or (required and not value.strip()):
            raise ValueError("invalid_offline_label")
        return value
    raw = snapshot.get("projects")
    if not isinstance(raw,list) or len(raw)>100:
        raise ValueError("invalid_offline_projects")
    projects = []
    for p in raw:
        if not isinstance(p,dict) or p.get("complete") is True:
            raise ValueError("invalid_offline_project")
        needs = p.get("need")
        if not isinstance(needs,dict) or len(needs)>250 or any(
                not isinstance(k,str) or not re.fullmatch(r"[a-z0-9]{1,80}",k)
                or type(v) is not int or not 0 <= v <= 10**9 for k,v in needs.items()):
            raise ValueError("invalid_offline_need")
        projects.append({"id":label(p.get("id"),180,True),"name":label(p.get("name"),200,True),
            "system":label(p.get("system"),140),"buildType":label(p.get("buildType",""),100),
            "need":dict(needs)})
    ids = {p["id"] for p in projects}
    if len(ids)!=len(projects):
        raise ValueError("duplicate_offline_project")
    primary, hidden = snapshot.get("primary",""), snapshot.get("hidden",[])
    if not isinstance(primary,str) or (primary and primary not in ids) or not isinstance(hidden,list) or len(hidden)>1000 or any(not isinstance(h,str) for h in hidden):
        raise ValueError("invalid_offline_selection")
    return {"projects":projects,"primary":primary,"hidden":[h for h in hidden if h in ids],
            "updatedAt":snapshot["updatedAt"]}

def save_offline_requirements(commander, snapshot, path=None):
    path = Path(path) if path is not None else _offline_path()
    tmp = None
    try:
        value = _offline_requirements(snapshot)
        payload = json.dumps({"version":1,"owner":_offline_owner(commander),"snapshot":value},
                             ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
        if len(payload)>OFFLINE_MAX_BYTES:
            raise ValueError("offline_snapshot_too_large")
        path.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".raven-requirements-",delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(payload)
        os.replace(tmp,path)
        return True
    except (OSError, ValueError, TypeError, OverflowError):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        return False
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

def load_offline_requirements(commander, path=None):
    path = Path(path) if path is not None else _offline_path()
    try:
        with path.open("rb") as stream:
            raw = stream.read(OFFLINE_MAX_BYTES+1)
        if len(raw)>OFFLINE_MAX_BYTES:
            return None
        payload = json.loads(raw)
        if (not isinstance(payload,dict) or payload.get("version")!=1
                or payload.get("owner")!=_offline_owner(commander)):
            return None
        return _offline_requirements(payload["snapshot"])
    except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        return None

def offline_cart_view(snapshot, cargo, *, source="raven", selected=()):
    # Never suitable for reporting, completion or delivery previews.
    view = cart_view({**snapshot,"projects":[{**p,"carriers":[]} for p in snapshot["projects"]],
                      "stocks":{}},cargo,source=source,selected=selected)
    for row in view["rows"]:
        row.update(carrier=None,carrierKnownStock=None,carrierUnknown=True,fulfilled=False,
                   toCollect=None,available=None)
    view.update(showCarrier=False,toCollect=None,collectionTrips=None,deliveryTrips=None,
                marketKnown=False)
    return view

class RavenSyncError(RuntimeError):
    """An explicitly sanitized error safe to display on the paired controller."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class RavenClient:
    def __init__(self, key=""):
        self.key = str(key or "").strip()
        self.opener = build_opener(_NoRedirect())

    def request(self, path, method="GET", body=None, missing=None):
        if not path.startswith("/api/"):
            raise ValueError("invalid_raven_path")
        headers = {"Accept": "application/json", "User-Agent": "MongrelScout/colonization"}
        if self.key and (method != "GET" or path == "/api/cmdr/"):
            headers["rcc-key"] = self.key
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, separators=(",", ":")).encode()
        req = Request(API_ROOT + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=10) as reply:
                raw = reply.read(MAX_RESPONSE + 1)
                if len(raw) > MAX_RESPONSE:
                    raise ValueError("raven_response_too_large")
                if not raw.strip():
                    return None
                if path.endswith("/primary"):
                    try:
                        return json.loads(raw)
                    except (ValueError, UnicodeError):
                        return raw.decode("utf-8").strip()
                if method != "GET":
                    return True
                return json.loads(raw)
        except HTTPError as exc:
            if exc.code == 404 and missing is not None:
                return missing
            # Never include the URL, response body, commander name or API key.
            raise RavenSyncError(f"HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError):
            raise RavenSyncError("Network or TLS connection failed") from None
        except (ValueError, UnicodeError):
            raise RavenSyncError("Invalid response format") from None

    def snapshot(self, commander):
        path = "/api/cmdr/" + quote(commander, safe="")
        def read(stage, suffix, missing=None):
            try:
                return self.request(path + suffix, missing=missing)
            except RavenSyncError as exc:
                raise RavenSyncError(f"{stage}: {exc}") from None
        raw = read("Active projects", "/active", [])
        if not isinstance(raw, list):
            raise RavenSyncError("Active projects: unexpected response format")
        try:
            projects = [project_view(p) for p in raw if not (isinstance(p, dict) and p.get("complete") is True)]
        except (ValueError, TypeError, KeyError):
            raise RavenSyncError("Active projects: invalid project data") from None
        ids = [p["id"] for p in projects]
        if len(set(ids)) != len(ids):
            raise RavenSyncError("Active projects: duplicate project IDs")
        primary = read("Primary project", "/primary", "")
        if primary is not None and not isinstance(primary, str):
            raise RavenSyncError("Primary project: unexpected response format")
        primary = str(primary or "").strip()
        # Mirror SRVSurvey: ignore a primary that is no longer active.
        if primary not in ids:
            primary = ""
        hidden = read("Hidden projects", "/hiddenIDs", [])
        if hidden is None:
            hidden = []
        if not isinstance(hidden, list) or any(not isinstance(x, str) for x in hidden):
            raise RavenSyncError("Hidden projects: unexpected response format")
        stocks = {}
        for market in sorted({fc for p in projects for fc in p["carriers"]}):
            try:
                fc = self.request("/api/fc/" + market)
                if not isinstance(fc, dict) or str(fc.get("marketId") or market) != market:
                    raise ValueError("invalid_carrier")
                stocks[market] = cargo_map(fc.get("cargo"))
            except Exception:
                stocks[market] = None
        return {"projects": projects, "primary": primary, "hidden": hidden, "stocks": stocks,
                "updatedAt": datetime.now(timezone.utc).isoformat()}

def _carrier_coverage(projects, stocks, commodity):
    """Maximum eligible coverage; a shared carrier cannot satisfy two builds twice."""
    graph = defaultdict(dict)
    source, sink = ("source",), ("sink",)
    def edge(a, b, cap):
        graph[a][b] = cap
        graph[b].setdefault(a, 0)
    unknown = False
    total = sum(p["need"].get(commodity, 0) for p in projects)
    carriers = {fc for p in projects if p["need"].get(commodity, 0) for fc in p["carriers"]}
    stock_total = 0
    for fc in sorted(carriers):
        inventory = stocks.get(fc)
        if inventory is None:
            unknown = True
            continue
        available = inventory.get(commodity, 0)
        stock_total += available
        edge(source, ("fc", fc), available)
    for p in projects:
        need = p["need"].get(commodity, 0)
        if not need:
            continue
        node = ("project", p["id"])
        edge(node, sink, need)
        for fc in p["carriers"]:
            if stocks.get(fc) is not None:
                edge(("fc", fc), node, total)
    flow = 0
    while True:
        prev = {source: None}
        q = deque([source])
        while q and sink not in prev:
            a = q.popleft()
            for b, capacity in graph[a].items():
                if capacity > 0 and b not in prev:
                    prev[b] = a
                    q.append(b)
        if sink not in prev:
            break
        b, amount = sink, total
        while b != source:
            a = prev[b]
            amount = min(amount, graph[a][b])
            b = a
        b = sink
        while b != source:
            a = prev[b]
            graph[a][b] -= amount
            graph[b][a] += amount
            b = a
        flow += amount
    return stock_total, flow, unknown

def cart_view(snapshot, cargo, market=None, *, source="raven", selected=(), construction=False):
    """Build a JSON-safe cart using Scout's current corrected ship cargo."""
    projects = snapshot.get("projects", [])
    primary = snapshot.get("primary")
    chosen = set(selected) if source == "manual" else ({primary} if primary else {p["id"] for p in projects} - set(snapshot.get("hidden", [])))
    projects = [p for p in projects if p["id"] in chosen]
    stocks = snapshot.get("stocks", {})
    hold_known = (isinstance(cargo, dict) and bool(cargo.get("updatedAt"))
                  and isinstance(cargo.get("items"), list))
    hold = {}
    if hold_known:
        try:
            for row in cargo["items"]:
                if not isinstance(row, dict) or not isinstance(row.get("key"), str):
                    raise ValueError("invalid_hold_row")
                key = commodity_key(row["key"])
                if not key or "count" not in row:
                    raise ValueError("invalid_hold_row")
                # Mission-reserved commodities cannot be promised to construction.
                amount = max(0, quantity(row["count"]) - quantity(row.get("missionCount", 0)))
                hold[key] = hold.get(key, 0) + amount
        except (TypeError, ValueError):
            hold_known = False
            hold.clear()
    need = defaultdict(int)
    for p in projects:
        for key, amount in p["need"].items():
            if amount > 0:
                need[key] += amount
    rows = []
    show_fc = any(p["carriers"] for p in projects)
    for key, amount in need.items():
        info = market.get(key) if market is not None else None
        category, name = commodity_label(key, info)
        in_ship = hold.get(key, 0)
        fc, covered, unknown = _carrier_coverage(projects, stocks, key)
        rows.append({"key": key, "name": name, "category": category, "need": amount,
                     "ship": in_ship if hold_known else None, "carrier": fc if not unknown else None,
                     "carrierKnownStock": fc, "carrierUnknown": unknown,
                     "available": None if market is None else bool(info and info.get("supply", 0) > 0),
                     "marketOrder": info.get("order") if info else None,
                     "fulfilled": hold_known and in_ship >= amount,
                     "toCollect": max(0, amount - covered - in_ship) if hold_known and not unknown else None})
    category_order = {name: i for i, name in enumerate(CATEGORIES)}
    if construction:
        rows.sort(key=lambda r: r["name"].casefold())
    else:
        rows.sort(key=lambda r: (category_order.get(r["category"], 99), r["category"].casefold(),
                                 r["name"].casefold(), r["key"]))
    remaining = sum(r["need"] for r in rows)
    collect = sum(r["toCollect"] for r in rows if r["toCollect"] is not None)
    incomplete_inventory = not hold_known or any(r["carrierUnknown"] for r in rows)
    cap = cargo.get("capacity") if isinstance(cargo, dict) else None
    capacity = cap if type(cap) is int and cap > 0 else None
    trips = lambda n: (n + capacity - 1) // capacity if capacity else (0 if n == 0 else None)
    return {"projects": [{"id": p["id"], "name": p["name"], "buildType": p.get("buildType", ""), "system": p["system"]} for p in projects],
            "availableProjects": [{"id": p["id"], "name": p["name"], "buildType": p.get("buildType", ""), "system": p["system"]} for p in snapshot.get("projects", [])],
            "primary": primary, "rows": rows, "showShip": any((r["ship"] or 0) > 0 for r in rows),
            "showCarrier": show_fc, "remaining": remaining, "toCollect": None if incomplete_inventory else collect,
            "collectionTrips": None if incomplete_inventory else trips(collect), "deliveryTrips": trips(remaining),
            "capacity": capacity, "construction": construction, "marketKnown": market is not None,
            "holdKnown": hold_known, "updatedAt": snapshot.get("updatedAt")}


def matches_construction_dock(projects, dock_market, system):
    """Infer a construction dock only from a unique active site and system."""
    market = str(dock_market or "")
    if not re.fullmatch(r"[0-9]{1,20}", market) or not isinstance(system, str) or not system.strip():
        return False
    matches = [p for p in projects if p.get("marketId") == market
               and p.get("complete") is False
               and isinstance(p.get("system"), str)
               and p["system"].casefold() == system.casefold()]
    return len(matches) == 1


def completion_target(projects, dock_market, system, entry):
    """Only a live game-confirmed completion with a unique exact site identity."""
    market = str(dock_market or "")
    if (entry.get("event") != "ColonisationConstructionDepot"
            or entry.get("ConstructionComplete") is not True
            or not re.fullmatch(r"\d{1,20}", market)
            or str(entry.get("MarketID") or "") != market
            or not str(system or "").strip()):
        return None
    matches = [p for p in projects if p.get("marketId") == market
               and str(p.get("system") or "").casefold() == str(system).casefold()
               and p.get("complete") is False]
    if len(matches) != 1:
        return None
    return ("completion", matches[0]["id"], {"marketId": market, "system": str(system)})


def verify_completion(client, target):
    """A missing active project is not proof: read its explicit completion state."""
    if not target or target[0] != "completion":
        return False
    _, project_id, identity = target
    raw = client.request("/api/project/" + quote(project_id, safe=""))
    return (isinstance(raw, dict) and raw.get("buildId") == project_id
            and str(raw.get("marketId") or "") == identity["marketId"]
            and str(raw.get("systemName") or "").casefold() == identity["system"].casefold()
            and raw.get("complete") is True)


class RavenCompletionUncertain(RavenSyncError):
    def __init__(self, target):
        super().__init__("Raven project completion not confirmed")
        self.target = target


def reporting_request(projects, commander, dock_market, system, entry, *, require_system=False):
    """Translate a live journal event into a documented Raven write.

    Never create projects, link carriers, or guess a dock. Completion requires
    an explicit true game event and exact market/system identity.
    Depot snapshots replace outstanding requirements; contribution only credits
    history. Carrier stock is changed solely by explicit cargo movements.
    """
    dock_market = str(dock_market or "")
    if not re.fullmatch(r"\d{1,20}", dock_market):
        return None
    event = entry.get("event")
    supplied = entry.get("MarketID")
    if supplied is not None and str(supplied) != dock_market:
        return None
    if require_system and event in ("ColonisationConstructionDepot", "ColonisationContribution"):
        # A Raven planning project may have no system yet. It is valid for
        # read-only requirements, but standalone delivery must never infer
        # its location from the journal or market ID alone. Keep unknown
        # same-market candidates in the ambiguity check.
        if not isinstance(system,str) or not system.strip():
            return None
        candidates = [p for p in projects if p["marketId"] == dock_market
                      and not p["complete"]
                      and (not p["system"].strip() or p["system"].casefold() == system.casefold())]
        if len(candidates) != 1 or not candidates[0]["system"].strip():
            return None
    if event == "ColonisationConstructionDepot" and entry.get("ConstructionComplete") is True:
        target = completion_target(projects, dock_market, system, entry)
        return ("POST", "/api/project/" + quote(target[1], safe="") + "/complete", None) if target else None
    if event in ("ColonisationConstructionDepot", "ColonisationContribution"):
        if supplied is None:
            return None
        matches = [p for p in projects if p["marketId"] == dock_market
                   and (not p["system"] or p["system"].casefold() == str(system).casefold())
                   and not p["complete"]]
        if len(matches) != 1:
            return None
        project = matches[0]
        path = "/api/project/" + quote(project["id"], safe="")
        if event == "ColonisationContribution":
            contributions = entry.get("Contributions")
            if not isinstance(contributions, list) or not contributions:
                return None
            body = defaultdict(int)
            for row in contributions:
                key = commodity_key(row.get("Name"))
                amount = quantity(row.get("Amount"))
                if not key or amount <= 0:
                    raise ValueError("invalid_contribution")
                body[key] += amount
            return "POST", path + "/contribute/" + quote(commander, safe=""), dict(body)
        resources = entry.get("ResourcesRequired")
        if not isinstance(resources, list) or not resources:
            return None
        need, total = {}, 0
        for row in resources:
            key = commodity_key(row.get("Name"))
            required = quantity(row.get("RequiredAmount"))
            provided = quantity(row.get("ProvidedAmount"))
            if not key or key in need or provided > required:
                raise ValueError("invalid_depot")
            need[key] = required - provided
            total += required
        # An incomplete journal snapshot must not erase a known outstanding item.
        if not set(k for k, v in project["need"].items() if v > 0).issubset(need):
            return None
        return "PATCH", path, {"buildId": project["id"], "commodities": need,
                                "maxNeed": total, "colonisationConstructionDepot": dict(entry)}
    if not any(dock_market in p["carriers"] for p in projects if not p["complete"]):
        return None
    delta = defaultdict(int)
    if event == "CargoTransfer":
        transfers = entry.get("Transfers")
        if not isinstance(transfers, list):
            return None
        for row in transfers:
            direction = str(row.get("Direction") or "").casefold()
            if direction not in ("tocarrier", "toship"):
                continue
            key = commodity_key(row.get("Type"))
            amount = quantity(row.get("Count"))
            if key and amount:
                delta[key] += amount if direction == "tocarrier" else -amount
    elif event in ("MarketBuy", "MarketSell") and supplied is not None:
        key = commodity_key(entry.get("Type"))
        amount = quantity(entry.get("Count"))
        if key and amount:
            delta[key] += amount if event == "MarketSell" else -amount
    else:
        return None
    body = {k: v for k, v in delta.items() if v}
    return ("PATCH", "/api/fc/" + dock_market + "/cargo", body) if body else None


def depot_requirements_match(projects, request):
    """An exact, unchanged absolute depot observation is not a delivery.

    Compare the total as well as all nonzero requirements. Missing totals
    and changed quantities still require the existing absolute update.
    """
    if not request or request[0] != "PATCH" or not isinstance(request[2], dict):
        return False
    body = request[2]
    if "colonisationConstructionDepot" not in body:
        return False
    matches = [p for p in projects if p["id"] == body["buildId"]]
    if len(matches) != 1 or matches[0].get("maxNeed") != body["maxNeed"]:
        return False
    return ({k: v for k, v in matches[0]["need"].items() if v}
            == {k: v for k, v in body["commodities"].items() if v})


def preview_live_event(snapshot, commander, dock_market, system, entry, *, require_system=False):
    """Display confirmed local journal changes before Raven's write/read round trip.

    Copy only the affected project or known carrier inventory. The caller retains
    the last server snapshot separately and reconciles with a fresh read after
    reporting completes. This function never writes to Raven.
    """
    request = reporting_request(snapshot.get("projects", []), commander, dock_market, system, entry,
                                require_system=require_system)
    if request is None:
        return snapshot
    method, path, body = request
    if path.endswith("/complete"):
        # Do not remove the active project before Raven verifies closure.
        return snapshot
    if path.startswith("/api/fc/") and path.endswith("/cargo"):
        market = str(dock_market)
        old = snapshot.get("stocks", {}).get(market)
        if not isinstance(old, dict):
            return snapshot
        # An inconsistent or unknown starting stock must not become a made-up balance.
        if any(old.get(key, 0) + delta < 0 for key, delta in body.items()):
            return snapshot
        stock = dict(old)
        for key, delta in body.items():
            stock[key] = stock.get(key, 0) + delta
        return {**snapshot, "stocks": {**snapshot["stocks"], market: stock}}
    pending = {key: dict(values) for key, values in snapshot.get("_deliveryPending", {}).items()}
    depot_times = dict(snapshot.get("_deliveryDepotTimes", {}))
    if entry.get("event") == "ColonisationConstructionDepot":
        project_id = body["buildId"]
        projects = [{**p, "need": dict(body["commodities"])} if p["id"] == project_id else p
                    for p in snapshot["projects"]]
        if project_id in pending:
            pending[project_id] = {key: body["commodities"].get(key, 0) for key in pending[project_id]}
        depot_times[project_id] = str(entry.get("timestamp") or "")
        return {**snapshot, "projects": projects, "_deliveryPending": pending, "_deliveryDepotTimes": depot_times}
    if entry.get("event") == "ColonisationContribution":
        matches = [p for p in snapshot["projects"] if p["marketId"] == str(dock_market)
                   and (not p["system"] or p["system"].casefold() == str(system).casefold()) and not p["complete"]]
        if len(matches) != 1:
            return snapshot
        project = matches[0]
        project_id = project["id"]
        stamp = str(entry.get("timestamp") or "")
        # A same-time or later absolute depot observation may already include
        # this contribution. Prefer that observation to another subtraction.
        if stamp and depot_times.get(project_id, "") >= stamp:
            return snapshot
        need = dict(project["need"])
        changed = {}
        for key, amount in body.items():
            if need.get(key, 0) > 0:
                need[key] = max(0, need[key] - amount)
                changed[key] = need[key]
        if not changed:
            return snapshot
        pending.setdefault(project_id, {}).update(changed)
        projects = [{**p, "need": need} if p["id"] == project_id else p for p in snapshot["projects"]]
        return {**snapshot, "projects": projects, "_deliveryPending": pending}
    return snapshot


def delivery_preview_reconciled(authoritative, preview):
    """Require the same positive evidence as delivery reporting verification.

    A newer contribution from another commander may reduce need further.
    A missing project or commodity is not proof that our estimate is correct.
    """
    return all(report_target_verified(authoritative, ("project", project_id, expected))
               for project_id, expected in preview.get("_deliveryPending", {}).items())


def report_verification_target(before, after, commander, dock_market, system, entry, *, require_system=False):
    """Capture only a quantity that the confirmed journal event can substantiate."""
    request = reporting_request(before.get("projects", []), commander, dock_market, system, entry,
                                require_system=require_system)
    if request is None:
        return None
    method, path, body = request
    if path.endswith("/complete"):
        return completion_target(before.get("projects", []), dock_market, system, entry)
    if path.startswith("/api/fc/") and path.endswith("/cargo"):
        stock = after.get("stocks", {}).get(str(dock_market))
        if after is before or not isinstance(stock, dict):
            return None
        return ("carrier", str(dock_market), {key: stock.get(key, 0) for key in body})
    if entry.get("event") == "ColonisationConstructionDepot":
        return ("project", body["buildId"], dict(body["commodities"]))
    if entry.get("event") == "ColonisationContribution" and after is not before:
        projects = [p for p in before.get("projects", []) if p["marketId"] == str(dock_market)
                    and (not p["system"] or p["system"].casefold() == str(system).casefold()) and not p["complete"]]
        if len(projects) != 1:
            return None
        project = projects[0]
        pending = after.get("_deliveryPending", {}).get(project["id"], {})
        if all(project["need"].get(key, 0) > 0 and key in pending for key in body):
            return ("project", project["id"], {key: pending[key] for key in body})
    return None


def report_target_verified(snapshot, target):
    """Verify quantities, not receipt of a particular HTTP write."""
    if not target:
        return False
    kind, identity, expected = target
    if not expected:
        return False
    if kind == "completion":
        return any(t == target for t in snapshot.get("_verifiedCompletions", []))
    if kind == "carrier":
        stock = snapshot.get("stocks", {}).get(identity)
        return isinstance(stock, dict) and all(stock.get(key, 0) == value for key, value in expected.items())
    if kind == "project":
        if any(t[0] == "completion" and t[1] == identity for t in snapshot.get("_verifiedCompletions", [])):
            return True
        matches = [p for p in snapshot.get("projects", []) if p["id"] == identity]
        # Missing active projects are not proof of completion: they may have
        # been removed or unlinked. Require an actual matching observation.
        if len(matches) != 1:
            return False
        need = matches[0].get("need")
        return isinstance(need, dict) and all(
            (key in need and need[key] <= value) or (matches[0].get("complete") is True and need.get(key, 0) == 0)
            for key, value in expected.items())
    return False


def report_live_event(client, commander, dock_market, system, entry, ledger_path=None, *, require_system=False, distinguish_duplicate=False):
    """Record before sending: ambiguous HTTP failures must never replay deltas.

    Identical journal events can be replayed by EDMC. Retain a durable fingerprint
    and fail closed rather than invent a second movement. A manual Raven inventory
    reconciliation is required after an ambiguous delivery response.
    """
    if not client.key:
        raise ValueError("raven_reporting_key_required")
    # The caller checks live session and captured dock before dispatch.
    raw = client.request("/api/cmdr/" + quote(commander, safe="") + "/active", missing=[])
    if not isinstance(raw, list):
        raise ValueError("invalid_active_projects")
    projects = [project_view(p) for p in raw]
    request = reporting_request(projects, commander, dock_market, system, entry,
                                require_system=require_system)
    if request is None:
        return "ignored"
    method, path, body = request
    target = completion_target(projects, dock_market, system, entry) if path.endswith("/complete") else None
    # Completion is irreversible. Deduplicate by Raven project identity rather
    # than timestamp: a later identical game observation must not send it again.
    evidence = ["completion", target[1]] if target else [commander.casefold(), dock_market, entry]
    fingerprint = hashlib.sha256(json.dumps(evidence, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
    db = Path(ledger_path) if ledger_path else base / "MongrelScout" / "raven-reporting.sqlite3"
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db, timeout=5)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, status TEXT NOT NULL)")
        # Standalone already read the actual Raven requirements. Do not PATCH
        # them merely because the player re-opened an unchanged depot menu.
        # Never skip a previously pending fingerprint (it still needs review).
        if require_system and depot_requirements_match(projects, request):
            prior = connection.execute("SELECT status FROM events WHERE id=?", (fingerprint,)).fetchone()
            if prior is None:
                return "ignored"
            if distinguish_duplicate:
                return "already_sent" if prior[0] == "sent" else "pending_duplicate"
            return "duplicate"
        inserted = connection.execute("INSERT OR IGNORE INTO events VALUES (?, 'pending')", (fingerprint,)).rowcount
        prior = connection.execute("SELECT status FROM events WHERE id=?", (fingerprint,)).fetchone()
    if not inserted and not target:
        if distinguish_duplicate:
            return "already_sent" if prior and prior[0]=="sent" else "pending_duplicate"
        return "duplicate"
    # An error after sending is ambiguous. Leave pending and surface it; do not retry.
    if target:
        try:
            if inserted:
                client.request(path, method=method, body=body)
            if not verify_completion(client, target):
                raise RavenCompletionUncertain(target)
        except Exception:
            raise RavenCompletionUncertain(target) from None
    else:
        client.request(path, method=method, body=body)
    with closing(sqlite3.connect(db, timeout=5)) as connection, connection:
        connection.execute("UPDATE events SET status='sent' WHERE id=?", (fingerprint,))
    return "sent"
