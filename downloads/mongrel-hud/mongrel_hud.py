from __future__ import annotations

import copy
import ctypes
from ctypes import wintypes
import difflib
import hashlib
import http.client
import ipaddress
import json
import math
import os
import queue
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import tarfile
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
import wave
import zipfile
from array import array
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse, quote, urlencode


# Discover optional OCR without importing NumPy/ONNX or loading Windows DLLs
# on the UI startup path. Actual imports and model creation run on the worker.
import importlib.util
np = ImageEnhance = ImageGrab = ImageOps = RapidOCR = None
try:
    OCR_AVAILABLE = all(importlib.util.find_spec(name) is not None
                        for name in ("numpy","PIL","rapidocr_onnxruntime"))
except (ImportError,ValueError):
    OCR_AVAILABLE = False

def _load_ocr_runtime():
    global np, ImageEnhance, ImageGrab, ImageOps, RapidOCR
    if RapidOCR is None:
        import numpy as numpy_module
        from PIL import ImageEnhance as enhance, ImageGrab as grab, ImageOps as ops
        from rapidocr_onnxruntime import RapidOCR as engine
        np,ImageEnhance,ImageGrab,ImageOps,RapidOCR=numpy_module,enhance,grab,ops,engine
    return RapidOCR

try:
    from zeroconf import ServiceInfo, Zeroconf
    MDNS_AVAILABLE = True
except Exception:
    ServiceInfo = None
    Zeroconf = None
    MDNS_AVAILABLE = False

# MONGREL_GAME_CATALOG_START
DISPLAY_GAME_CATALOG = {'body': {'ammoniaworld': 'Ammonia World',
          'asteroidcluster': 'Asteroid Cluster',
          'blackhole': 'Black Hole',
          'classigasgiant': 'Class I Gas Giant',
          'classiigasgiant': 'Class II Gas Giant',
          'classiiigasgiant': 'Class III Gas Giant',
          'classivgasgiant': 'Class IV Gas Giant',
          'classvgasgiant': 'Class V Gas Giant',
          'earthlikebody': 'Earth-like Body',
          'earthlikeworld': 'Earth-like World',
          'gasgiantwithammoniabasedlife': 'Gas Giant With Ammonia-Based Life',
          'gasgiantwithwaterbasedlife': 'Gas Giant With Water-Based Life',
          'heliumgasgiant': 'Helium Gas Giant',
          'heliumrichgasgiant': 'Helium-Rich Gas Giant',
          'highmetalcontentbody': 'High Metal Content Body',
          'highmetalcontentworld': 'High Metal Content World',
          'icybody': 'Icy Body',
          'icyworld': 'Icy World',
          'metalrichbody': 'Metal-Rich Body',
          'metalrichworld': 'Metal-Rich World',
          'neutronstar': 'Neutron Star',
          'rockybody': 'Rocky Body',
          'rockyicebody': 'Rocky Ice Body',
          'rockyiceworld': 'Rocky Ice World',
          'rockyworld': 'Rocky World',
          'supermassiveblackhole': 'Supermassive Black Hole',
          'watergiant': 'Water Giant',
          'waterworld': 'Water World',
          'whitedwarf': 'White Dwarf'},
 'commodity': {'advancedcatalysers': 'Advanced Catalysers',
               'advancedmedicines': 'Advanced Medicines',
               'agriculturalmedicines': 'Agri-Medicines',
               'agrimedicines': 'Agri-Medicines',
               'agronomictreatment': 'Agronomic Treatment',
               'airelics': 'AI Relics',
               'alexandrite': 'Alexandrite',
               'algae': 'Algae',
               'aluminium': 'Aluminium',
               'ancientartefact': 'Ancient Artefact',
               'ancientcasket': 'Guardian Casket',
               'ancientkey': 'Ancient Key',
               'ancientorb': 'Guardian Orb',
               'ancientrelic': 'Guardian Relic',
               'ancientrelictg': 'Unclassified Relic',
               'ancienttablet': 'Guardian Tablet',
               'ancienttotem': 'Guardian Totem',
               'ancienturn': 'Guardian Urn',
               'animalmeat': 'Animal Meat',
               'animalmonitors': 'Animal Monitors',
               'anomalyparticles': 'Anomaly Particles',
               'antimattercontainmentunit': 'Antimatter Containment Unit',
               'antiquejewellery': 'Antique Jewellery',
               'antiquities': 'Antiquities',
               'aquaponicsystems': 'Aquaponic Systems',
               'articulationmotors': 'Articulation Motors',
               'assaultplans': 'Assault Plans',
               'atmosphericextractors': 'Atmospheric Processors',
               'atmosphericprocessors': 'Atmospheric Processors',
               'autofabricators': 'Auto-Fabricators',
               'basicmedicines': 'Basic Medicines',
               'basicnarcotics': 'Narcotics',
               'bastnasite': 'Bastnasite',
               'battleweapons': 'Battle Weapons',
               'bauxite': 'Bauxite',
               'beer': 'Beer',
               'benitoite': 'Benitoite',
               'bertrandite': 'Bertrandite',
               'beryllium': 'Beryllium',
               'bioreducinglichen': 'Bioreducing Lichen',
               'biowaste': 'Biowaste',
               'bismuth': 'Bismuth',
               'blackbox': 'Black Box',
               'bonefragments': 'Bone Fragments',
               'bootlegliquor': 'Bootleg Liquor',
               'bromellite': 'Bromellite',
               'buildingfabricators': 'Building Fabricators',
               'caustictissuesample': 'Caustic Tissue Sample',
               'ceramiccomposites': 'Ceramic Composites',
               'chemicalwaste': 'Chemical Waste',
               'clothing': 'Clothing',
               'cmmcomposite': 'CMM Composite',
               'cobalt': 'Cobalt',
               'coffee': 'Coffee',
               'coltan': 'Coltan',
               'combatstabilisers': 'Combat Stabilisers',
               'comercialsamples': 'Commercial Samples',
               'commercialsamples': 'Commercial Samples',
               'computercomponents': 'Computer Components',
               'conductivefabrics': 'Conductive Fabrics',
               'consumertechnology': 'Consumer Technology',
               'coolinghoses': 'Micro-weave Cooling Hoses',
               'copper': 'Copper',
               'coralsap': 'Coral Sap',
               'cropharvesters': 'Crop Harvesters',
               'cryolite': 'Cryolite',
               'curatedcommodity': 'Curated Commodity Package',
               'curatedcommoditypackage': 'Curated Commodity Package',
               'cystspecimen': 'Cyst Specimen',
               'damagedescapepod': 'Damaged Escape Pod',
               'datacore': 'Data Core',
               'deuterium': 'Deuterium',
               'diagnosticsensor': 'Hardware Diagnostic Sensor',
               'diamond': 'Diamond',
               'diplomaticbag': 'Diplomatic Bag',
               'domesticappliances': 'Domestic Appliances',
               'drones': 'Limpets',
               'earthrelics': 'Earth Relics',
               'emergencypowercells': 'Emergency Power Cells',
               'encripteddatastorage': 'Encrypted Data Storage',
               'encryptedcorrespondence': 'Encrypted Correspondence',
               'encrypteddatastorage': 'Encrypted Data Storage',
               'energygridassembly': 'Energy Grid Assembly',
               'evacuationshelter': 'Evacuation Shelter',
               'exhaustmanifold': 'Exhaust Manifold',
               'experimentalchemicals': 'Experimental Chemicals',
               'explosives': 'Explosives',
               'fish': 'Fish',
               'foodcartridges': 'Food Cartridges',
               'fossilremnants': 'Fossil Remnants',
               'fruitandvegetables': 'Fruit and Vegetables',
               'gallite': 'Gallite',
               'gallium': 'Gallium',
               'genebank': 'Gene Bank',
               'geologicalequipment': 'Geological Equipment',
               'geologicalsamples': 'Geological Samples',
               'gold': 'Gold',
               'goslarite': 'Goslarite',
               'grain': 'Grain',
               'grandidierite': 'Grandidierite',
               'guardiancasket': 'Guardian Casket',
               'guardianorb': 'Guardian Orb',
               'guardianrelic': 'Guardian Relic',
               'guardiantablet': 'Guardian Tablet',
               'guardiantotem': 'Guardian Totem',
               'guardianurn': 'Guardian Urn',
               'haematite': 'Haematite',
               'hafnium178': 'Hafnium 178',
               'hardwarediagnosticsensor': 'Hardware Diagnostic Sensor',
               'hazardousenvironmentsuits': 'H.E. Suits',
               'heatsinkinterlink': 'Heatsink Interlink',
               'heliostaticfurnaces': 'Microbial Furnaces',
               'helium': 'Helium',
               'helium3': 'Helium-3',
               'hesuits': 'H.E. Suits',
               'hnshockmount': 'HN Shock Mount',
               'hostage': 'Hostages',
               'hostages': 'Hostages',
               'hydrogenfuel': 'Hydrogen Fuel',
               'hydrogenperoxide': 'Hydrogen Peroxide',
               'imperialslaves': 'Imperial Slaves',
               'impurespiremineral': 'Impure Spire Mineral',
               'indite': 'Indite',
               'indium': 'Indium',
               'insulatingmembrane': 'Insulating Membrane',
               'iondistributor': 'Ion Distributor',
               'iridium': 'Iridium',
               'jadeite': 'Jadeite',
               'landenrichmentsystems': 'Land Enrichment Systems',
               'landmines': 'Landmines',
               'lanthanum': 'Lanthanum',
               'largeexplorationdatacash': 'Large Survey Data Cache',
               'largesurveydatacache': 'Large Survey Data Cache',
               'leather': 'Leather',
               'lepidolite': 'Lepidolite',
               'limpet': 'Limpet',
               'limpets': 'Limpets',
               'liquidoxygen': 'Liquid Oxygen',
               'liquor': 'Liquor',
               'lithium': 'Lithium',
               'lithiumhydroxide': 'Lithium Hydroxide',
               'lowtemperaturediamond': 'Low Temperature Diamonds',
               'lowtemperaturediamonds': 'Low Temperature Diamonds',
               'm3tissuesamplemembrane': 'Mollusc Membrane',
               'm3tissuesamplemycelium': 'Mollusc Mycelium',
               'm3tissuesamplespores': 'Mollusc Spores',
               'magnesite': 'Magnesite',
               'magneticemittercoil': 'Magnetic Emitter Coil',
               'marineequipment': 'Marine Equipment',
               'marinesupplies': 'Marine Equipment',
               'medicaldiagnosticequipment': 'Medical Diagnostic Equipment',
               'metaalloys': 'Meta-Alloys',
               'methaneclathrate': 'Methane Clathrate',
               'methanolmonohydratecrystals': 'Methanol Monohydrate Crystals',
               'microbialfurnaces': 'Microbial Furnaces',
               'microcontrollers': 'Micro Controllers',
               'microweavecoolinghoses': 'Micro-weave Cooling Hoses',
               'militarygradefabrics': 'Military Grade Fabrics',
               'militaryintelligence': 'Military Intelligence',
               'militaryplans': 'Military Plans',
               'mineralextractors': 'Mineral Extractors',
               'mineraloil': 'Mineral Oil',
               'modularterminals': 'Modular Terminals',
               'moissanite': 'Moissanite',
               'molluscbraintissue': 'Mollusc Brain Tissue',
               'molluscfluid': 'Mollusc Fluid',
               'molluscmembrane': 'Mollusc Membrane',
               'molluscmycelium': 'Mollusc Mycelium',
               'molluscsofttissue': 'Mollusc Soft Tissue',
               'molluscspores': 'Mollusc Spores',
               'monazite': 'Monazite',
               'mtissuesamplefluid': 'Mollusc Fluid',
               'mtissuesamplenerves': 'Mollusc Brain Tissue',
               'mtissuesamplesoft': 'Mollusc Soft Tissue',
               'muonimager': 'Muon Imager',
               'musgravite': 'Musgravite',
               'mutomimager': 'Muon Imager',
               'mysteriousidol': 'Mysterious Idol',
               'nanobreakers': 'Nanobreakers',
               'narcotics': 'Narcotics',
               'naturalfabrics': 'Natural Fabrics',
               'neofabricinsulation': 'Neofabric Insulation',
               'nerveagents': 'Nerve Agents',
               'nonlethalweapons': 'Non-Lethal Weapons',
               'occupiedcryopod': 'Occupied Escape Pod',
               'occupiedescapepod': 'Occupied Escape Pod',
               'olivine': 'Olivine',
               'onionheadc': 'Onionhead Gamma Strain',
               'onionheadgammastrain': 'Onionhead Gamma Strain',
               'opal': 'Void Opal',
               'organsample': 'Organ Sample',
               'osmium': 'Osmium',
               'painite': 'Painite',
               'palladium': 'Palladium',
               'performanceenhancers': 'Performance Enhancers',
               'periclasedunite': 'Periclase Dunite',
               'personaleffects': 'Personal Effects',
               'personalweapons': 'Personal Weapons',
               'pesticides': 'Pesticides',
               'platinum': 'Platinum',
               'podcoretissue': 'Pod Core Tissue',
               'poddeadtissue': 'Pod Dead Tissue',
               'podmesoglea': 'Pod Mesoglea',
               'podoutertissue': 'Pod Outer Tissue',
               'podshelltissue': 'Pod Shell Tissue',
               'podsurfacetissue': 'Pod Surface Tissue',
               'podtissue': 'Pod Tissue',
               'politicalprisoner': 'Political Prisoners',
               'politicalprisoners': 'Political Prisoners',
               'polymers': 'Polymers',
               'powerconverter': 'Power Converter',
               'powergenerators': 'Power Generators',
               'powergridassembly': 'Energy Grid Assembly',
               'powertransferbus': 'Power Transfer Bus',
               'powertransferconduits': 'Power Transfer Bus',
               'pparticulatesample': 'Anomaly Particles',
               'praseodymium': 'Praseodymium',
               'preciousgems': 'Precious Gems',
               'progenitorcells': 'Progenitor Cells',
               'prohibitedresearchmaterials': 'Prohibited Research Materials',
               'protectivemembranescrap': 'Protective Membrane Scrap',
               'prototypetech': 'Prototype Tech',
               'pyrophyllite': 'Pyrophyllite',
               'quartzpyroxenite': 'Quartz Pyroxenite',
               'radiationbaffle': 'Radiation Baffle',
               'rareartwork': 'Rare Artwork',
               'reactivearmour': 'Reactive Armour',
               'rebeltransmissions': 'Rebel Transmissions',
               'reinforcedmountingplate': 'Reinforced Mounting Plate',
               'resonatingseparators': 'Resonating Separators',
               'rhodplumsite': 'Rhodplumsite',
               'robotics': 'Robotics',
               'rockforthfertiliser': 'Rockforth Fertiliser',
               'ruby': 'Ruby',
               'rutile': 'Rutile',
               's6tissuesamplecells': 'Pod Outer Tissue',
               's6tissuesamplecoenosarc': 'Pod Shell Tissue',
               's6tissuesamplemesoglea': 'Pod Mesoglea',
               's9tissuesampleshell': 'Pod Tissue',
               'samarium': 'Samarium',
               'sap8corecontainer': 'SAP 8 Core Container',
               'sapphire': 'Sapphire',
               'scientificresearch': 'Scientific Research',
               'scientificsamples': 'Scientific Samples',
               'scrap': 'Scrap',
               'semiconductors': 'Semiconductors',
               'semirefinedspiremineral': 'Semi-Refined Spire Mineral',
               'serendibite': 'Serendibite',
               'silver': 'Silver',
               'skimercomponents': 'Skimmer Components',
               'skimmercomponents': 'Skimmer Components',
               'slaves': 'Slaves',
               'smallexplorationdatacash': 'Small Survey Data Cache',
               'smallsurveydatacache': 'Small Survey Data Cache',
               'spacepioneerrelics': 'Space Pioneer Relics',
               'steel': 'Steel',
               'stissuesamplecells': 'Pod Core Tissue',
               'stissuesamplecore': 'Pod Surface Tissue',
               'stissuesamplesurface': 'Pod Dead Tissue',
               'structuralregulators': 'Structural Regulators',
               'superconductors': 'Superconductors',
               'surfacestabilisers': 'Surface Stabilisers',
               'survivalequipment': 'Survival Equipment',
               'syntheticfabrics': 'Synthetic Fabrics',
               'syntheticmeat': 'Synthetic Meat',
               'syntheticreagents': 'Synthetic Reagents',
               'taaffeite': 'Taaffeite',
               'tacticaldata': 'Tactical Data',
               'tantalum': 'Tantalum',
               'tea': 'Tea',
               'technicalblueprints': 'Technical Blueprints',
               'telemetrysuite': 'Telemetry Suite',
               'terrainenrichmentsystems': 'Land Enrichment Systems',
               'thallium': 'Thallium',
               'thargoidbasilisktissuesample': 'Thargoid Basilisk Tissue Sample',
               'thargoidbiologicalmatter': 'Thargoid Biological Matter',
               'thargoidbonefragments': 'Bone Fragments',
               'thargoidcyclopstissuesample': 'Thargoid Cyclops Tissue Sample',
               'thargoidcystspecimen': 'Cyst Specimen',
               'thargoidgeneratortissuesample': 'Caustic Tissue Sample',
               'thargoidglaivetissuesample': 'Thargoid Glaive Tissue Sample',
               'thargoidheart': 'Thargoid Heart',
               'thargoidhydratissuesample': 'Thargoid Hydra Tissue Sample',
               'thargoidlink': 'Thargoid Link',
               'thargoidmedusatissuesample': 'Thargoid Medusa Tissue Sample',
               'thargoidorgansample': 'Organ Sample',
               'thargoidorthrustissuesample': 'Thargoid Orthrus Tissue Sample',
               'thargoidpod': 'Xenobiological Prison Pod',
               'thargoidprobe': 'Thargoid Probe',
               'thargoidresin': 'Thargoid Resin',
               'thargoidscouttissuesample': 'Thargoid Scout Tissue Sample',
               'thargoidscythetissuesample': 'Thargoid Scythe Tissue Sample',
               'thargoidsensor': 'Thargoid Sensor',
               'thargoidtechnologysamples': 'Thargoid Technology Samples',
               'thargoidtissuesampletype1': 'Thargoid Cyclops Tissue Sample',
               'thargoidtissuesampletype10a': 'Titan Maw Deep Tissue Sample',
               'thargoidtissuesampletype10b': 'Titan Maw Tissue Sample',
               'thargoidtissuesampletype10c': 'Titan Maw Partial Tissue Sample',
               'thargoidtissuesampletype2': 'Thargoid Basilisk Tissue Sample',
               'thargoidtissuesampletype3': 'Thargoid Medusa Tissue Sample',
               'thargoidtissuesampletype4': 'Thargoid Hydra Tissue Sample',
               'thargoidtissuesampletype5': 'Thargoid Orthrus Tissue Sample',
               'thargoidtissuesampletype6': 'Thargoid Glaive Tissue Sample',
               'thargoidtissuesampletype7': 'Thargoid Scythe Tissue Sample',
               'thargoidtissuesampletype9a': 'Titan Deep Tissue Sample',
               'thargoidtissuesampletype9b': 'Titan Tissue Sample',
               'thargoidtissuesampletype9c': 'Titan Partial Tissue Sample',
               'thargoidtitandrivecomponent': 'Titan Drive Component',
               'thermalcoolingunits': 'Thermal Cooling Units',
               'thorium': 'Thorium',
               'thortveitite': 'Thortveitite',
               'timecapsule': 'Time Capsule',
               'titandeeptissuesample': 'Titan Deep Tissue Sample',
               'titandrivecomponent': 'Titan Drive Component',
               'titanium': 'Titanium',
               'titanmawdeeptissuesample': 'Titan Maw Deep Tissue Sample',
               'titanmawpartialtissuesample': 'Titan Maw Partial Tissue Sample',
               'titanmawtissuesample': 'Titan Maw Tissue Sample',
               'titanpartialtissuesample': 'Titan Partial Tissue Sample',
               'titantissuesample': 'Titan Tissue Sample',
               'tobacco': 'Tobacco',
               'toxicwaste': 'Toxic Waste',
               'tradedata': 'Trade Data',
               'trinketsoffortune': 'Trinkets of Hidden Fortune',
               'trinketsofhiddenfortune': 'Trinkets of Hidden Fortune',
               'tritium': 'Tritium',
               'unclassifiedrelic': 'Unclassified Relic',
               'unknownartifact': 'Thargoid Sensor',
               'unknownartifact2': 'Thargoid Probe',
               'unknownartifact3': 'Thargoid Link',
               'unknownbiologicalmatter': 'Thargoid Biological Matter',
               'unknownmineral': 'Impure Spire Mineral',
               'unknownrefinedmineral': 'Semi-Refined Spire Mineral',
               'unknownresin': 'Thargoid Resin',
               'unknownsack': 'Protective Membrane Scrap',
               'unknowntechnologysamples': 'Thargoid Technology Samples',
               'unoccupiedescapepod': 'Unoccupied Escape Pod',
               'unocuppiedescapepod': 'Unoccupied Escape Pod',
               'unstabledatacore': 'Unstable Data Core',
               'uraninite': 'Uraninite',
               'uranium': 'Uranium',
               'usscargoancientartefact': 'Ancient Artefact',
               'usscargoblackbox': 'Black Box',
               'usscargoexperimentalchemicals': 'Experimental Chemicals',
               'usscargomilitaryplans': 'Military Plans',
               'usscargoprototypetech': 'Prototype Tech',
               'usscargorareartwork': 'Rare Artwork',
               'usscargorebeltransmissions': 'Rebel Transmissions',
               'usscargotechnicalblueprints': 'Technical Blueprints',
               'usscargotradedata': 'Trade Data',
               'voidopal': 'Void Opal',
               'voidopals': 'Void Opals',
               'water': 'Water',
               'waterpurifiers': 'Water Purifiers',
               'wine': 'Wine',
               'wreckagecomponents': 'Wreckage Components',
               'xenobiologicalprisonpod': 'Xenobiological Prison Pod'},
 'design': {'aegle': 'Aegle',
            'aerecura': 'Aerecura',
            'aergia': 'Aergia',
            'alala': 'Alala',
            'alastor': 'Alastor',
            'aletheia': 'Aletheia',
            'ananke': 'Ananke',
            'angelia': 'Angelia',
            'annona': 'Annona',
            'antevorta': 'Antevorta',
            'apate': 'Apate',
            'aphrodite': 'Aphrodite',
            'apollo': 'Apollo',
            'ares': 'Ares',
            'artemis': 'Artemis',
            'asclepius': 'Asclepius',
            'asteria': 'Asteria',
            'asteroid': 'Asteroid',
            'astraeus': 'Astraeus',
            'athena': 'Athena',
            'atropos': 'Atropos',
            'bacchus': 'Bacchus',
            'bellona': 'Bellona',
            'bia': 'Bia',
            'caelus': 'Caelus',
            'caerus': 'Caerus',
            'ceres': 'Ceres',
            'chronos': 'Chronos',
            'clotho': 'Clotho',
            'coeus': 'Coeus',
            'comus': 'Comus',
            'consus': 'Consus',
            'decima': 'Decima',
            'dectruss': 'Dec Truss',
            'demeter': 'Demeter',
            'dicaeosyne': 'Dicaeosyne',
            'dione': 'Dione',
            'dionysus': 'Dionysus',
            'dodec': 'Dodec',
            'dodona': 'Dodona',
            'dualtruss': 'Dual Truss',
            'dysnomia': 'Dysnomia',
            'eirene': 'Eirene',
            'enodia': 'Enodia',
            'enyo': 'Enyo',
            'erebus': 'Erebus',
            'eunomia': 'Eunomia',
            'eunostus': 'Eunostus',
            'eupraxia': 'Eupraxia',
            'euthenia': 'Euthenia',
            'fauna': 'Fauna',
            'fontus': 'Fontus',
            'fornax': 'Fornax',
            'fufluns': 'Fufluns',
            'gaea': 'Gaea',
            'gelos': 'Gelos',
            'harmonia': 'Harmonia',
            'hedone': 'Hedone',
            'hephaestus': 'Hephaestus',
            'hera': 'Hera',
            'hermes': 'Hermes',
            'hestia': 'Hestia',
            'ichnaea': 'Ichnaea',
            'io': 'Io',
            'ioke': 'Ioke',
            'janus': 'Janus',
            'lachesis': 'Lachesis',
            'laverna': 'Laverna',
            'mantus': 'Mantus',
            'mefitis': 'Mefitis',
            'meteope': 'Meteope',
            'minerva': 'Minerva',
            'minthe': 'Minthe',
            'molae': 'Molae',
            'necessitas': 'Necessitas',
            'nemesis': 'Nemesis',
            'nomos': 'Nomos',
            'nona': 'Nona',
            'notruss': 'No Truss',
            'ocellus': 'Ocellus',
            'opis': 'Opis',
            'opora': 'Opora',
            'orcus': 'Orcus',
            'ourea': 'Ourea',
            'palici': 'Palici',
            'pasithea': 'Pasithea',
            'pheobe': 'Pheobe',
            'phorcys': 'Phorcys',
            'picumnus': 'Picumnus',
            'pistis': 'Pistis',
            'plutus': 'Plutus',
            'poena': 'Poena',
            'polemos': 'Polemos',
            'ponos': 'Ponos',
            'porrima': 'Porrima',
            'poseidon': 'Poseidon',
            'prometheus': 'Prometheus',
            'providentia': 'Providentia',
            'quadtruss': 'Quad Truss',
            'quinttruss': 'Quint Truss',
            'silenus': 'Silenus',
            'soter': 'Soter',
            'tartarus': 'Tartarus',
            'telluse': 'Tellus E',
            'tethys': 'Tethys',
            'vacuna': 'Vacuna',
            'vesta': 'Vesta',
            'vulcan': 'Vulcan',
            'zeus': 'Zeus'},
 'ship': {'adder': 'Adder',
          'alliancechallenger': 'Alliance Challenger',
          'alliancechieftain': 'Alliance Chieftain',
          'alliancecrusader': 'Alliance Crusader',
          'anaconda': 'Anaconda',
          'anacondamkii': 'Anaconda Mk II',
          'asp': 'Asp Explorer',
          'aspexplorer': 'Asp Explorer',
          'aspscout': 'Asp Scout',
          'belugaliner': 'Beluga Liner',
          'caspianexplorer': 'Caspian Explorer',
          'cobramkiii': 'Cobra Mk III',
          'cobramkiv': 'Cobra Mk IV',
          'cobramkv': 'Cobra Mk V',
          'copperhead': 'Copperhead',
          'corsair': 'Corsair',
          'cutter': 'Imperial Cutter',
          'diamondback': 'Diamondback Scout',
          'diamondbackexplorer': 'Diamondback Explorer',
          'diamondbackscout': 'Diamondback Scout',
          'diamondbackxl': 'Diamondback Explorer',
          'dolphin': 'Dolphin',
          'eagle': 'Eagle',
          'empirecourier': 'Imperial Courier',
          'empireeagle': 'Imperial Eagle',
          'empiretrader': 'Imperial Clipper',
          'federalassaultship': 'Federal Assault Ship',
          'federalcorvette': 'Federal Corvette',
          'federaldropship': 'Federal Dropship',
          'federalgunship': 'Federal Gunship',
          'federationcorvette': 'Federal Corvette',
          'federationdropship': 'Federal Dropship',
          'federationdropshipmkii': 'Federal Assault Ship',
          'federationgunship': 'Federal Gunship',
          'hauler': 'Hauler',
          'imperialclipper': 'Imperial Clipper',
          'imperialcourier': 'Imperial Courier',
          'imperialcutter': 'Imperial Cutter',
          'imperialeagle': 'Imperial Eagle',
          'independanttrader': 'Keelback',
          'keelback': 'Keelback',
          'kraitlight': 'Krait Phantom',
          'kraitmkii': 'Krait Mk II',
          'kraitphantom': 'Krait Phantom',
          'mamba': 'Mamba',
          'mandalay': 'Mandalay',
          'mediumsmuggler01': 'Copperhead',
          'orca': 'Orca',
          'pantherclippermkii': 'Panther Clipper Mk II',
          'panthermkii': 'Panther Clipper Mk II',
          'python': 'Python',
          'pythonmkii': 'Python Mk II',
          'pythonnx': 'Python Mk II',
          'sidewinder': 'Sidewinder',
          'type10defender': 'Type-10 Defender',
          'type6': 'Type-6 Transporter',
          'type6transporter': 'Type-6 Transporter',
          'type7': 'Type-7 Transporter',
          'type7transporter': 'Type-7 Transporter',
          'type8': 'Type-8 Transporter',
          'type8transporter': 'Type-8 Transporter',
          'type9': 'Type-9 Heavy',
          'type9heavy': 'Type-9 Heavy',
          'type9military': 'Type-10 Defender',
          'typex': 'Alliance Chieftain',
          'typex2': 'Alliance Crusader',
          'typex3': 'Alliance Challenger',
          'viper': 'Viper Mk III',
          'vipermkiii': 'Viper Mk III',
          'vipermkiv': 'Viper Mk IV',
          'vulture': 'Vulture'}}
def display_game_label(kind,value):
    # Only type/name fields at presentation boundaries; preserve custom text.
    import re
    if not isinstance(value,str) or not re.fullmatch(r"[ -~]+",value) or "<" in value or ">" in value:
        return value
    raw=value.strip().strip("$;")
    primary=kind=="design" and raw.lower().endswith(" (primary)")
    if primary:
        raw=raw[:-10]
    if kind in ("ship","commodity"):
        raw=re.sub(r"_name$","",raw,flags=re.I)
    result=DISPLAY_GAME_CATALOG.get(kind,{}).get(re.sub(r"[^a-z0-9]","",raw.lower()))
    return result+(" (Primary)" if primary else "") if result else value
# MONGREL_GAME_CATALOG_END

APP_VERSION = "0.18.83"
DEPOSIT_DUPLICATE_METERS = 300.0
SCOUT_STATE_URL = "http://127.0.0.1:43857/v1/state"
SCOUT_MATERIALS_URL = "http://127.0.0.1:43857/v1/materials"
SCOUT_ODYSSEY_URL = "http://127.0.0.1:43857/v1/odyssey-materials"
SCOUT_ENGINEERING_TRIP_URL = "http://127.0.0.1:43857/v1/engineering-trip"
SCOUT_EVENTS_URL = "http://127.0.0.1:43857/v1/events"
SCOUT_ALERT_ACK_URL = "http://127.0.0.1:43857/v1/site-feed/ack"
SCOUT_CARGO_PRIORITY_URL = "http://127.0.0.1:43857/v1/cargo-priority"
SCOUT_ROUTE_CONTROL_URL = "http://127.0.0.1:43857/v1/route"
SCOUT_BOOKMARK_URL = "http://127.0.0.1:43857/v1/personal-bookmarks"
SCOUT_SQUAD_BOOKMARK_URL = "http://127.0.0.1:43857/v1/squad-bookmarks"
SCOUT_SURVEYOR_CONTROL_URL = "http://127.0.0.1:43857/v1/exploration/control"
SCOUT_COLONIZATION_CONTROL_URL = "http://127.0.0.1:43857/v1/colonization/control"
SCOUT_MINING_REPORT_URL = "http://127.0.0.1:43857/v1/mining/report"
SCOUT_MINING_CENTER_URL = "http://127.0.0.1:43857/v1/mining/center"
MINING_DATA_URL = "http://127.0.0.1:43857/v1/mining/data"
MINING_CENTERS_URL = "http://127.0.0.1:43857/v1/mining/centers"
MINING_HEALTH_URL = "http://127.0.0.1:43857/v1/mining/health"
MINING_SYSTEMS_URL = "http://127.0.0.1:43857/v1/mining/systems"
TEN16_SYSTEM = "NGC 2546 Sector UZ-G d10-16"
TEN16_ID64 = "560820275507"
MINING_REFRESH_SECONDS = 60.0
# Schema health and separate production export were explicitly verified by
# the owner. Off-system shared READS are user-initiated and cached only when the
# browser opens; reporting stays local unless the user presses Share with Squad.
MULTI_MINING_REMOTE_READS_ENABLED = True
SURFACE_MINING_COMMODITIES = (
    "Alexandrite",
    "Deuterium",
    "Diamonds",
    "Gold",
    "Grandidierite",
    "Helium",
    "Iridium",
    "Jadeite",
    "LTD",
    "Monazite",
    "Olivine",
    "Osmium",
    "Palladium",
    "Periclase Dunite",
    "Platinum",
    "Quartz Pyroxenite",
    "Rhodplumsite",
    "Ruby",
    "Sapphire",
    "Serendibite",
    "Tantalum",
    "Thorium",
    "Thortveitite",
    "Uraninite",
)
CONTROLLER_HOST = "0.0.0.0"
CONTROLLER_PORT = 43858
CONTROLLER_HOSTNAME = "mongrel-hud.local"
CONTROLLER_STABLE_URL = f"http://{CONTROLLER_HOSTNAME}:{CONTROLLER_PORT}"
PAIRING_COOKIE_MAX_AGE = 60 * 60 * 24 * 365
MAX_TRUSTED_CONTROLLER_TOKENS = 8
UPDATE_RELEASE_API = "https://api.github.com/repos/CMDRWolf258/mongrels-squadron/releases/tags/mongrel-hud-latest"
UPDATE_ASSET_NAME = "MongrelHUD-Windows.zip"
UPDATE_DOWNLOAD_PREFIX = "https://github.com/CMDRWolf258/mongrels-squadron/releases/download/"
POLL_SECONDS = 0.20
# A local response may be interrupted while another request is in flight.
# Retry only a short transport interruption, never an explicit unavailable
# response, and never renew the existing five-second observation lease.
SCOUT_STATE_RETRY_TIMEOUT = 0.35
SCOUT_STATE_RETRY_MAX_AGE = 2.0
SCOUT_PRESENTATION_GRACE = 5.0  # Same as Scout bridge and child; never renew telemetry authority.
SCOUT_EVENT_WORK_SECONDS = 0.50
SCOUT_EVENT_WORK_LIMIT = 16
SCOUT_EVENT_PROBE_SECONDS = 2.0  # Recheck unchanged queues without delaying new events.

def scout_transport_interrupted(exc):
    reason=exc.reason if isinstance(exc,urllib.error.URLError) else exc
    return not isinstance(exc,urllib.error.HTTPError) and isinstance(reason,(
        TimeoutError,ConnectionResetError,BrokenPipeError,
        http.client.RemoteDisconnected,http.client.IncompleteRead))


def scout_idle_wait(exc):
    """No live telemetry is an expected state, not proof of a game process."""
    if isinstance(exc,urllib.error.HTTPError):
        return exc.code == 503
    reason=exc.reason if isinstance(exc,urllib.error.URLError) else exc
    return scout_transport_interrupted(exc) or isinstance(reason,ConnectionRefusedError)


def scout_desktop_status(connected, wait_kind, pause_until, now):
    """Presentation only; counters remain in the local diagnostics API."""
    if connected:
        return "Scout: CONNECTED"
    if type(pause_until) in (int,float) and now < pause_until:
        return "Scout: RECONNECTING"
    if wait_kind == "error":
        return "Scout: DATA UNAVAILABLE · Check Scout"
    return "Scout: WAITING FOR LIVE DATA"


TARGET_SCAN_DURATION = 3.0
TARGET_SCAN_FRAMES = 10
TARGET_SCAN_RECENT_LIMIT = 4
TARGET_CAPTURE_REGION = (0.16, 0.25, 0.70, 0.985)
HUD_CYAN = "#8ce7ff"
HUD_WHITE = "#f7fdff"
HUD_MUTED = "#a9c8d3"
HUD_COLONIZATION_UNAVAILABLE = "#606a72"
HUD_DIM = "#355664"
HUD_SHADOW = "#071319"
HUD_RENDER_SCALE = 1.18
HUD_RED = "#ff4d55"
HUD_AMBER = "#ffb229"
HUD_GREEN = "#67e39a"
HUD_BLUE = "#55aef7"

TACTICAL_MODULES = {
    "Pulse Laser": "offense",
    "Burst Laser": "offense",
    "Beam Laser": "offense",
    "Multi-Cannon": "offense",
    "Cannon": "offense",
    "Fragment Cannon": "offense",
    "Rail Gun": "offense",
    "Plasma Accelerator": "offense",
    "Missile Rack": "offense",
    "Seeker Missile Rack": "offense",
    "Pack-Hound Missile Rack": "offense",
    "Mine Launcher": "offense",
    "Torpedo Pylon": "offense",
    "Shock Cannon": "offense",
    "Enzyme Missile Rack": "offense",
    "Advanced Multi-Cannon": "offense",
    "Advanced Missile Rack": "offense",
    "AX Multi-Cannon": "offense",
    "AX Missile Rack": "offense",
    "Guardian Gauss Cannon": "offense",
    "Guardian Plasma Charger": "offense",
    "Guardian Shard Cannon": "offense",
    "Cytoscrambler": "offense",
    "Enforcer Cannon": "offense",
    "Imperial Hammer": "offense",
    "Pacifier Frag-Cannon": "offense",
    "Retributor": "offense",
    "Shield Generator": "defense",
    "Prismatic Shield Generator": "defense",
    "Bi-Weave Shield Generator": "defense",
    "Shield Cell Bank": "defense",
    "Shield Booster": "defense",
    "Chaff Launcher": "defense",
    "Point Defence": "defense",
    "Heatsink Launcher": "defense",
    "Heat Sink Launcher": "defense",
    "Electronic Countermeasure": "defense",
    "ECM": "defense",
    "Hull Reinforcement Package": "defense",
    "Module Reinforcement Package": "defense",
    "Guardian Shield Reinforcement Package": "defense",
    "Fighter Hangar": "special",
    "FSD Interdictor": "special",
    "Hatch Breaker Limpet Controller": "special",
    "Manifest Scanner": "special",
    "Kill Warrant Scanner": "special",
    "Frame Shift Wake Scanner": "special",
    "Wake Scanner": "special",
    "Pulse Wave Analyser": "special",
    "Mining Laser": "special",
    "Abrasion Blaster": "special",
    "Seismic Charge Launcher": "special",
    "Sub-Surface Displacement Missile": "special",
    "Collector Limpet Controller": "special",
    "Prospector Limpet Controller": "special",
    "Repair Limpet Controller": "special",
    "Fuel Transfer Limpet Controller": "special",
    "Research Limpet Controller": "special",
    "Recon Limpet Controller": "special",
}

CORE_MODULES = (
    "Cargo Hatch",
    "Drive",
    "Thrusters",
    "Power Plant",
    "Frame Shift Drive",
    "Life Support",
    "Power Distributor",
    "Sensors",
    "Shield Generator",
    "Fuel Tank",
    "Cargo Rack",
    "Docking Computer",
    "Advanced Docking Computer",
    "Supercruise Assist",
    "Auto Field-Maintenance Unit",
    "Fuel Scoop",
    "Planetary Vehicle Hangar",
    "Detailed Surface Scanner",
    "Discovery Scanner",
    "Refinery",
)
MODULE_VOCABULARY = tuple(dict.fromkeys((*CORE_MODULES, *TACTICAL_MODULES.keys())))
MODULE_LOOKUP = {" ".join(name.upper().replace("-", " ").split()): name for name in MODULE_VOCABULARY}

PANEL_IDS = ("own", "target", "subsystems", "bounties", "cargo", "colonization", "surface", "miningintel", "miningsession", "surveyor", "surveyor_dss", "surveyor_body", "surveyor_alert", "surveyor_log", "surveyor_bio", "mission", "trade", "scoutboard", "scoutnearby", "alerts", "orderalerts", "notes", "navcourse", "navsteps", "navsignal", "navfuel", "navscout", "navcarrier")
VALID_PROFILES = ("combat", "surface", "navigation", "exploration", "ax", "onfoot")
PANEL_TITLES = {
    "own": "OWN SHIP",
    "target": "TARGET",
    "subsystems": "TARGET LOADOUT",
    "bounties": "BOUNTIES",
    "cargo": "CARGO",
    "colonization": "COLONIZATION LOGISTICS",
    "surface": "SURFACE NAVIGATION",
    "miningintel": "MINING INTEL",
    "miningsession": "MINING SESSION",
    "surveyor": "EXPEDITION TELEMETRY",
    "surveyor_dss": "EXPLORATION TARGET DIRECTOR",
    "surveyor_body": "BODY INTELLIGENCE",
    "surveyor_alert": "EXPLORATION ALERTS",
    "surveyor_log": "EXPLORATION DISCOVERY LOG",
    "surveyor_bio": "BIOLOGICAL INTELLIGENCE",
    "mission": "MISSION CONTROL",
    "trade": "TRADER'S OUTPOST",
    "scoutboard": "SCOUT BOARD",
    "scoutnearby": "NEAREST SCOUT JOBS",
    "alerts": "FACTION ALERTS",
    "orderalerts": "DAILY ORDER CHANGES",
    "notes": "NOTES",
    "navcourse": "ROUTE DIRECTOR",
    "navsteps": "ROUTE WAYPOINTS",
    "navsignal": "WAYPOINT SIGNAL",
    "navfuel": "FUEL STATUS",
    "navscout": "SCOUT NETWORK",
    "navcarrier": "FLEET CARRIER DIRECTOR",
}


VOICE_PROVIDER_SYSTEM = "system"
VOICE_PROVIDER_WINRT = "winrt"
VOICE_PROVIDER_KOKORO = "kokoro"
VOICE_PROVIDER_LABELS = {
    VOICE_PROVIDER_SYSTEM: "Windows Legacy (System.Speech)",
    VOICE_PROVIDER_WINRT: "Windows Modern (WinRT)",
    VOICE_PROVIDER_KOKORO: "Local Neural · Kokoro",
}
VOICE_PROVIDER_IDS = frozenset(VOICE_PROVIDER_LABELS)

VOICE_ROLE_ANNOUNCEMENT = "announcement"
VOICE_ROLE_ATC = "atc"
VOICE_ROLE_IDS = frozenset((VOICE_ROLE_ANNOUNCEMENT, VOICE_ROLE_ATC))
VOICE_ROLE_LABELS = {
    VOICE_ROLE_ANNOUNCEMENT: "Carrier announcements",
    VOICE_ROLE_ATC: "Carrier ATC",
}

ACOUSTIC_REMOTE = "remote_radio"
ACOUSTIC_LOCAL = "local_comms"
ACOUSTIC_PA = "carrier_pa"
ACOUSTIC_HANGAR = "hangar_pa"
ACOUSTIC_PROFILE_IDS = frozenset((ACOUSTIC_REMOTE, ACOUSTIC_LOCAL, ACOUSTIC_PA, ACOUSTIC_HANGAR))
ACOUSTIC_PROFILE_LABELS = {
    ACOUSTIC_REMOTE: "Remote radio",
    ACOUSTIC_LOCAL: "Local carrier comms",
    ACOUSTIC_PA: "Carrier interior PA",
    ACOUSTIC_HANGAR: "Carrier hangar PA",
}

LOCAL_COMMS_CLEAN = "clean"
LOCAL_COMMS_LIGHT = "light"
LOCAL_COMMS_BLEND = "blend"
LOCAL_COMMS_GRITTY = "gritty"
LOCAL_COMMS_CHARACTER_IDS = frozenset((LOCAL_COMMS_CLEAN, LOCAL_COMMS_LIGHT, LOCAL_COMMS_BLEND, LOCAL_COMMS_GRITTY))

KOKORO_PACK_ID = "kokoro-multi-lang-v1_0"
KOKORO_PACK_DOWNLOAD_BYTES = 374_712_769
KOKORO_ENGINE_VERSION = "1.13.8"
KOKORO_ENGINE_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/v1.13.8/sherpa-onnx-v1.13.8-win-x64-shared-MT-Release.tar.bz2"
KOKORO_ENGINE_SHA256 = "6dffdc715a4465b989446a6105265d2cb345e7101591a17d35534b6758f6e8df"
KOKORO_ENGINE_BYTES = 24_805_859
KOKORO_MODEL_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2"
KOKORO_MODEL_SHA256 = "c5f7e2d2caf082bc1d20fb70334a61d99d20b484500aad32e7cf84c128ea3298"
KOKORO_MODEL_BYTES = 349_906_910
KOKORO_ENGLISH_VOICES = (
    ("af_alloy", 0, "Alloy", "Female", "en-US"),
    ("af_aoede", 1, "Aoede", "Female", "en-US"),
    ("af_bella", 2, "Bella", "Female", "en-US"),
    ("af_heart", 3, "Heart", "Female", "en-US"),
    ("af_jessica", 4, "Jessica", "Female", "en-US"),
    ("af_kore", 5, "Kore", "Female", "en-US"),
    ("af_nicole", 6, "Nicole", "Female", "en-US"),
    ("af_nova", 7, "Nova", "Female", "en-US"),
    ("af_river", 8, "River", "Female", "en-US"),
    ("af_sarah", 9, "Sarah", "Female", "en-US"),
    ("af_sky", 10, "Sky", "Female", "en-US"),
    ("am_adam", 11, "Adam", "Male", "en-US"),
    ("am_echo", 12, "Echo", "Male", "en-US"),
    ("am_eric", 13, "Eric", "Male", "en-US"),
    ("am_fenrir", 14, "Fenrir", "Male", "en-US"),
    ("am_liam", 15, "Liam", "Male", "en-US"),
    ("am_michael", 16, "Michael", "Male", "en-US"),
    ("am_onyx", 17, "Onyx", "Male", "en-US"),
    ("am_puck", 18, "Puck", "Male", "en-US"),
    ("am_santa", 19, "Santa", "Male", "en-US"),
    ("bf_alice", 20, "Alice", "Female", "en-GB"),
    ("bf_emma", 21, "Emma", "Female", "en-GB"),
    ("bf_isabella", 22, "Isabella", "Female", "en-GB"),
    ("bf_lily", 23, "Lily", "Female", "en-GB"),
    ("bm_daniel", 24, "Daniel", "Male", "en-GB"),
    ("bm_fable", 25, "Fable", "Male", "en-GB"),
    ("bm_george", 26, "George", "Male", "en-GB"),
    ("bm_lewis", 27, "Lewis", "Male", "en-GB"),
)
KOKORO_VOICE_SIDS = {key: sid for key, sid, _name, _gender, _culture in KOKORO_ENGLISH_VOICES}


CARRIER_VOICE_CUES: dict[str, dict[str, Any]] = {
    "docking.requested": {"label": "Docking request", "role": VOICE_ROLE_ATC, "enabled": False, "minDelay": 7.0, "maxDelay": 10.0, "cooldown": 20.0, "phrase": "Docking request transmitted to {carrier}."},
    "docking.granted": {"label": "Docking granted", "role": VOICE_ROLE_ATC, "enabled": True, "minDelay": 5.0, "maxDelay": 7.0, "cooldown": 20.0, "phrase": "Docking clearance confirmed. Proceed to {pad}."},
    "docking.docked": {"label": "Docked / welcome", "role": VOICE_ROLE_ATC, "enabled": True, "minDelay": 3.0, "maxDelay": 5.0, "cooldown": 20.0, "phrase": "Welcome aboard {carrier}, Commander."},
    "docking.undocked": {"label": "Undocked / departure", "role": VOICE_ROLE_ATC, "enabled": True, "minDelay": 4.0, "maxDelay": 6.0, "cooldown": 20.0, "phrase": "Departure complete. Clear of {carrier}. Safe flying, Commander."},
    "carrier.jump_request": {"label": "Jump scheduled", "role": VOICE_ROLE_ANNOUNCEMENT, "enabled": True, "minDelay": 3.0, "maxDelay": 5.0, "cooldown": 30.0, "phrase": "{carrier} jump plotted for {destination}. Departure sequence scheduled."},
    "carrier.countdown_10": {"label": "10-minute departure", "role": VOICE_ROLE_ANNOUNCEMENT, "enabled": True, "minDelay": 0.0, "maxDelay": 0.0, "cooldown": 30.0, "leadSeconds": 600.0, "phrase": "{carrier} departure in {minutes} minutes. All Commanders should conclude surface and flight operations."},
    "carrier.countdown_5": {"label": "5-minute departure", "role": VOICE_ROLE_ANNOUNCEMENT, "enabled": True, "minDelay": 0.0, "maxDelay": 0.0, "cooldown": 30.0, "leadSeconds": 300.0, "phrase": "{carrier} departure in {minutes} minutes. All personnel and vessels prepare for jump."},
    "carrier.jump_cancelled": {"label": "Jump cancelled", "role": VOICE_ROLE_ANNOUNCEMENT, "enabled": True, "minDelay": 2.0, "maxDelay": 3.0, "cooldown": 30.0, "phrase": "Carrier jump cancelled. Flight operations returning to normal."},
    "carrier.jump": {"label": "Jump complete", "role": VOICE_ROLE_ANNOUNCEMENT, "enabled": True, "minDelay": 8.0, "maxDelay": 11.0, "cooldown": 30.0, "phrase": "{carrier} has arrived in {destination}. Jump complete."},
    "carrier.cooldown_ready": {"label": "Ready for next jump", "role": VOICE_ROLE_ANNOUNCEMENT, "enabled": True, "minDelay": 0.0, "maxDelay": 0.0, "cooldown": 30.0, "offsetSeconds": 180.0, "phrase": "{carrier} jump cooldown complete. Carrier is ready to plot the next jump."},
}

# Starter personality pools. These intentionally begin small; once carrier
# identity/relationship selection is proven in live play, the library can grow
# without changing the routing architecture.
CARRIER_DIALOGUE_POOLS: dict[str, dict[str, dict[str, tuple[str, ...]]]] = {
    "personal": {
        "owner": {
            "docking.granted": (
                "Docking clearance confirmed. Proceed to {pad}.",
                "Welcome back, Commander. {pad} is ready for you.",
                "Clearance granted. Bring her in to {pad}, Commander.",
            ),
            "docking.docked": (
                "Welcome home, Commander.",
                "Welcome back aboard {carrier}, Commander.",
                "{carrier} has you. Good to have you home, Commander {commander}.",
            ),
            "docking.undocked": (
                "Departure complete. Clear of {carrier}. Safe flying, Commander.",
                "You are clear of {carrier}. See you when you get back, Commander.",
                "Departure corridor clear. Good hunting, Commander.",
            ),
            "carrier.jump_request": (
                "{carrier} jump plotted for {destination}. Departure sequence scheduled.",
                "Course locked for {destination}. Carrier departure sequence is now active.",
                "{destination} is plotted. Preparing {carrier} for departure.",
            ),
            "carrier.jump": (
                "{carrier} has arrived in {destination}. Jump complete.",
                "Jump complete. Welcome to {destination}, Commander.",
                "Transit complete. {carrier} is now on station in {destination}.",
            ),
            "carrier.cooldown_ready": (
                "{carrier} jump cooldown complete. Carrier is ready to plot the next jump.",
                "Frame shift systems have recycled. {carrier} is ready for another jump.",
            ),
        },
        "squadmate": {
            "docking.granted": (
                "Docking clearance confirmed. Proceed to {pad}.",
                "Clearance granted, Commander. {pad} is ready.",
                "Mongrel traffic recognized. Proceed to {pad}.",
            ),
            "docking.docked": (
                "Welcome aboard {carrier}, Commander.",
                "Welcome aboard. Always good to have another Mongrel on deck.",
                "{carrier} welcomes you aboard, Commander. Make yourself at home.",
            ),
            "docking.undocked": (
                "Departure complete. Clear of {carrier}. Safe flying, Commander.",
                "You are clear to depart. Fly dangerous, Mongrel.",
                "Departure corridor clear. We'll keep a pad open for you.",
            ),
        },
    },
    "mongrels": {
        "owner": {
            "docking.granted": (
                "Command clearance granted. Proceed to {pad}.",
                "Carrier command recognized. {pad} is yours.",
            ),
            "docking.docked": (
                "Carrier command aboard. Welcome back, Commander {commander}.",
                "Welcome aboard. The pack is accounted for.",
            ),
            "docking.undocked": (
                "Command vessel clear. Good hunting, Commander.",
                "Departure complete. Bring something interesting back.",
            ),
        },
        "squadmate": {
            "docking.granted": (
                "Mongrel transponder recognized. Proceed to {pad}.",
                "Pack traffic has priority. Clearance granted for {pad}.",
                "Docking clearance confirmed, Mongrel. Proceed to {pad}.",
            ),
            "docking.docked": (
                "Welcome aboard {carrier}. Another Mongrel is always welcome.",
                "Mongrel aboard. Welcome home to the pack, Commander.",
                "Welcome aboard, Commander. Try not to chew on anything expensive.",
            ),
            "docking.undocked": (
                "Clear of {carrier}. Go make the squad look good.",
                "Departure complete. Fly dangerous, Mongrel.",
                "You are clear. The pack will be here when you get back.",
            ),
        },
    },
    "professional": {
        "owner": {
            "docking.granted": (
                "Docking clearance confirmed. Proceed to {pad}.",
                "Clearance granted. Approach {pad} when ready.",
            ),
            "docking.docked": (
                "Docking complete. Welcome aboard {carrier}, Commander.",
                "{carrier} confirms secure docking. Welcome aboard.",
            ),
            "docking.undocked": (
                "Departure complete. Clear of {carrier}.",
                "You are clear of the carrier. Safe travels, Commander.",
            ),
        },
        "squadmate": {
            "docking.granted": (
                "Docking clearance confirmed. Proceed to {pad}.",
                "Clearance granted, Commander. Continue to {pad}.",
            ),
            "docking.docked": (
                "Docking complete. Welcome aboard {carrier}.",
                "Welcome aboard {carrier}, Commander.",
            ),
            "docking.undocked": (
                "Departure complete. Safe flying, Commander.",
                "You are clear of {carrier}. Safe travels.",
            ),
        },
    },
    "generic": {
        "visitor": {
            "docking.granted": (
                "Docking clearance confirmed. Proceed to {pad}.",
                "Clearance granted. Continue to {pad}.",
            ),
            "docking.docked": (
                "Docking complete. Welcome aboard.",
                "Welcome aboard, Commander.",
            ),
            "docking.undocked": (
                "Departure complete. Safe flying, Commander.",
                "You are clear of the carrier. Safe travels.",
            ),
        },
    },
}

SPOKEN_SYSTEM_ALIASES = {
    TEN16_SYSTEM.casefold(): "10-16",
}


def spoken_system_name(value: Any) -> str:
    name = " ".join(str(value or "").split())
    if not name:
        return ""
    alias = SPOKEN_SYSTEM_ALIASES.get(name.casefold())
    if alias:
        return alias
    if re.match(r"^HIP\s+\d+", name, flags=re.IGNORECASE):
        return name
    tail = name.rsplit(" ", 1)[-1]
    if " " in name and re.fullmatch(r"[A-Za-z]+\d*-\d+", tail):
        return tail
    return name


def _normalized_voice_identity(value: Any, fallback: dict[str, Any] | None = None) -> dict[str, str]:
    raw = value if isinstance(value, dict) else {}
    base = fallback if isinstance(fallback, dict) else {}
    provider = str(raw.get("voiceProvider", base.get("voiceProvider", VOICE_PROVIDER_SYSTEM)) or VOICE_PROVIDER_SYSTEM).strip().lower()
    if provider not in VOICE_PROVIDER_IDS:
        provider = VOICE_PROVIDER_SYSTEM
    name = " ".join(str(raw.get("voiceName", base.get("voiceName", "")) or "").split())[:160]
    voice_id = " ".join(str(raw.get("voiceId", base.get("voiceId", "")) or "").split())[:512]
    if provider == VOICE_PROVIDER_SYSTEM and not voice_id and name:
        voice_id = name
    return {"voiceProvider": provider, "voiceId": voice_id, "voiceName": name}


def default_voice_settings() -> dict[str, Any]:
    identity = {"voiceProvider": VOICE_PROVIDER_SYSTEM, "voiceId": "", "voiceName": ""}
    return {
        "enabled": True,
        "carrierPa": True,
        "volume": 75,
        "rate": 0,
        "localCommsCharacter": LOCAL_COMMS_BLEND,
        # Legacy mirror: announcement identity stays available at the old keys.
        **identity,
        "roles": {
            VOICE_ROLE_ANNOUNCEMENT: dict(identity),
            VOICE_ROLE_ATC: dict(identity),
        },
        "concourseVoices": [
            {**dict(identity), "enabled": True},
            {**dict(identity), "enabled": False},
            {**dict(identity), "enabled": False},
            {**dict(identity), "enabled": False},
        ],
        "cues": {key: dict(value) for key, value in CARRIER_VOICE_CUES.items()},
    }


def normalized_voice_settings(value: Any) -> dict[str, Any]:
    defaults = default_voice_settings()
    raw = value if isinstance(value, dict) else {}
    try:
        volume = int(raw.get("volume", defaults["volume"]))
    except (TypeError, ValueError):
        volume = int(defaults["volume"])
    try:
        rate = int(raw.get("rate", defaults["rate"]))
    except (TypeError, ValueError):
        rate = int(defaults["rate"])

    # Migrate every pre-0.14 single-voice configuration into both roles.
    legacy_identity = _normalized_voice_identity(raw, defaults)
    raw_roles = raw.get("roles") if isinstance(raw.get("roles"), dict) else {}
    announcement = _normalized_voice_identity(raw_roles.get(VOICE_ROLE_ANNOUNCEMENT), legacy_identity)
    atc = _normalized_voice_identity(raw_roles.get(VOICE_ROLE_ATC), legacy_identity)
    raw_concourse = raw.get("concourseVoices") if isinstance(raw.get("concourseVoices"), list) else []
    concourse_voices = []
    for index in range(4):
        default_enabled = index == 0
        raw_slot = raw_concourse[index] if index < len(raw_concourse) and isinstance(raw_concourse[index], dict) else {}
        identity_slot = _normalized_voice_identity(raw_slot, announcement)
        identity_slot["enabled"] = bool(raw_slot.get("enabled", default_enabled))
        concourse_voices.append(identity_slot)

    out = {
        "enabled": bool(raw.get("enabled", defaults["enabled"])),
        "carrierPa": bool(raw.get("carrierPa", defaults["carrierPa"])),
        "volume": max(0, min(100, volume)),
        "rate": max(-3, min(3, rate)),
        "localCommsCharacter": (
            str(raw.get("localCommsCharacter") or defaults["localCommsCharacter"]).strip().lower()
            if str(raw.get("localCommsCharacter") or defaults["localCommsCharacter"]).strip().lower() in LOCAL_COMMS_CHARACTER_IDS
            else defaults["localCommsCharacter"]
        ),
        "voiceProvider": announcement["voiceProvider"],
        "voiceId": announcement["voiceId"],
        "voiceName": announcement["voiceName"],
        "roles": {
            VOICE_ROLE_ANNOUNCEMENT: announcement,
            VOICE_ROLE_ATC: atc,
        },
        "concourseVoices": concourse_voices,
        "cues": {},
    }
    raw_cues = raw.get("cues") if isinstance(raw.get("cues"), dict) else {}
    for cue, base in CARRIER_VOICE_CUES.items():
        row = raw_cues.get(cue) if isinstance(raw_cues.get(cue), dict) else {}
        try:
            minimum = float(row.get("minDelay", base["minDelay"]))
        except (TypeError, ValueError):
            minimum = float(base["minDelay"])
        try:
            maximum = float(row.get("maxDelay", base["maxDelay"]))
        except (TypeError, ValueError):
            maximum = float(base["maxDelay"])
        try:
            cooldown = float(row.get("cooldown", base["cooldown"]))
        except (TypeError, ValueError):
            cooldown = float(base["cooldown"])
        minimum = max(0.0, min(60.0, minimum))
        maximum = max(minimum, min(60.0, maximum))
        phrase = str(row.get("phrase") if "phrase" in row else base.get("phrase") or "")
        phrase = " ".join(phrase.replace("\r", " ").replace("\n", " ").split())[:600]
        if not phrase:
            phrase = str(base.get("phrase") or "")
        cue_row = {
            "label": base["label"],
            "role": str(base.get("role") or VOICE_ROLE_ANNOUNCEMENT),
            "enabled": bool(row.get("enabled", base["enabled"])),
            "minDelay": round(minimum, 1),
            "maxDelay": round(maximum, 1),
            "cooldown": round(max(0.0, min(300.0, cooldown)), 1),
            "phrase": phrase,
            "defaultPhrase": str(base.get("phrase") or ""),
        }
        if "leadSeconds" in base:
            cue_row["leadSeconds"] = float(base["leadSeconds"])
        if "offsetSeconds" in base:
            try:
                offset = float(row.get("offsetSeconds", base["offsetSeconds"]))
            except (TypeError, ValueError):
                offset = float(base["offsetSeconds"])
            cue_row["offsetSeconds"] = round(max(0.0, min(900.0, offset)), 1)
        out["cues"][cue] = cue_row
    return out


def public_endpoint(value: Any) -> str:
    try:
        parsed = urlparse(str(value or ""))
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return ""
        host = parsed.hostname
        if ":" in host:
            host = f"[{host}]"
        if parsed.port:
            host += f":{parsed.port}"
        path = re.sub(r"mscout_[A-Za-z0-9_-]+", "[redacted]", parsed.path or "/")
        return f"{parsed.scheme}://{host}{path}"[:300]
    except (TypeError, ValueError):
        return ""


def safe_error_code(value: Any) -> str:
    return value if isinstance(value, str) and "mscout_" not in value and re.fullmatch(r"[a-z0-9][a-z0-9_.:-]{0,119}", value) else ""


def _route_copy_context(state):
    nav = state.get("navigation") or {}
    route = (state.get("siteFeed") or {}).get("navigationRoute") or {}
    ship = state.get("ship") or {}
    context = {"sessionId":state.get("sessionId"),"routeId":route.get("id"),
               "activatedAt":route.get("activatedAt"),"waypointIndex":nav.get("waypointIndex"),
               "nextSystem":nav.get("nextSystem"),"commander":state.get("commander"),
               "shipId":str(ship.get("shipId") or ""),"ship":ship.get("name")}
    if (not all(isinstance(context[k],str) and 0<len(context[k])<=180
                for k in ("sessionId","routeId","activatedAt","nextSystem","commander","ship"))
            or type(context["waypointIndex"]) is not int
            or not 0<=context["waypointIndex"]<512):
        return None
    return context

def scout_diagnostics(payload: Any, endpoint: str, bridge_status: int | None, fallback: str, response_format: str = "json") -> dict[str, Any]:
    fields = payload if isinstance(payload, dict) else {}
    upstream = fields.get("upstreamStatus")
    upstream = upstream if type(upstream) is int and 100 <= upstream <= 599 else None
    error_code = safe_error_code(fields.get("errorCode")) or safe_error_code(fields.get("error")) or fallback
    request_id = fields.get("requestId")
    request_id = request_id if isinstance(request_id, str) and "mscout_" not in request_id and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", request_id) else ""
    format_value = fields.get("responseFormat")
    format_value = format_value if format_value in {"json", "invalid_json", "html", "text", "unknown", ""} else response_format
    parts = []
    if bridge_status is not None:
        parts.append(f"Scout HTTP {bridge_status}")
    if upstream is not None:
        parts.append(f"upstream HTTP {upstream}")
    if error_code:
        parts.append(f"Cloudflare {error_code}" if error_code in {"1101", "1102"} else error_code)
    # Never copy raw response bodies or exception messages into diagnostics.
    return {
        "bridgeEndpoint": public_endpoint(endpoint),
        "bridgeStatus": bridge_status,
        "endpoint": public_endpoint(fields.get("endpoint")) or public_endpoint(endpoint),
        "upstreamStatus": upstream,
        "errorCode": error_code,
        "requestId": request_id,
        "responseFormat": format_value,
        "detail": " · ".join(parts) if parts else "Connection failed",
    }


class HudRequestError(Exception):
    def __init__(self, diagnostics: dict[str, Any], status: int = 502):
        self.diagnostics = diagnostics
        self.status = status if 400 <= status <= 599 else 502
        self.error_code = str(diagnostics.get("errorCode") or "scout_request_failed")
        super().__init__(str(diagnostics.get("detail") or self.error_code))


def request_scout_json(request: Any, error_code: str, timeout: float = 10.0) -> dict[str, Any]:
    endpoint = request.full_url if isinstance(request, urllib.request.Request) else str(request)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = int(getattr(response, "status", 200) or 200)
            try:
                payload = json.load(response)
            except (ValueError, UnicodeError) as exc:
                diagnostics = scout_diagnostics(None, endpoint, status, "invalid_scout_json", "invalid_json")
                raise HudRequestError(diagnostics) from exc
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read(16384).decode("utf-8"))
            response_format = "json"
        except (ValueError, UnicodeError, OSError):
            payload = None
            content_type = str(exc.headers.get("Content-Type", "") if exc.headers else "").lower()
            response_format = "invalid_json" if "json" in content_type else "html" if "html" in content_type else "text" if "text/" in content_type else "unknown"
        diagnostics = scout_diagnostics(payload, endpoint, exc.code, error_code, response_format)
        raise HudRequestError(diagnostics, exc.code) from exc
    except HudRequestError:
        raise
    except Exception as exc:
        reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        category = type(reason).__name__
        category = category if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", category) else "NetworkError"
        diagnostics = scout_diagnostics(None, endpoint, None, f"network:{category}", "")
        diagnostics["detail"] = f"Connection failed ({category})"
        raise HudRequestError(diagnostics) from exc
    if not isinstance(payload, dict) or payload.get("ok") is not True:
        diagnostics = scout_diagnostics(payload, endpoint, status, error_code)
        upstream = diagnostics.get("upstreamStatus")
        raise HudRequestError(diagnostics, upstream if isinstance(upstream, int) else 502)
    return payload


def _validated_mining_center(value: Any, *, body: str | None = None, signal: int | None = None, require_central_id: bool = True) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("invalid_mining_center_response")
    center = dict(value)
    raw_id, raw_signal = center.get("id"), center.get("signal")
    valid_id = type(raw_id) is int or isinstance(raw_id, str) and raw_id.isdecimal()
    if (require_central_id and not valid_id) or (not require_central_id and raw_id is not None and not valid_id) or not (type(raw_signal) is int or isinstance(raw_signal, str) and raw_signal.isdecimal()):
        raise ValueError("invalid_mining_center_response")
    if valid_id:
        center["id"] = int(raw_id)
    center["signal"] = int(raw_signal)
    center_body = str(center.get("body") or "").strip().lower()
    if (require_central_id and center["id"] <= 0) or (valid_id and center["id"] < 0) or center["signal"] <= 0 or not re.fullmatch(r"\d+[a-z]*", center_body):
        raise ValueError("invalid_mining_center_response")
    if (body is not None and center_body != body.strip().lower()) or (signal is not None and center["signal"] != signal):
        raise ValueError("invalid_mining_center_response")
    for field, bound in (("latitude", 90), ("longitude", 180)):
        raw = center.get(field)
        if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
            raise ValueError("invalid_mining_center_response")
        try:
            number = float(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid_mining_center_response") from exc
        if not math.isfinite(number) or abs(number) > bound:
            raise ValueError("invalid_mining_center_response")
        center[field] = number
    center["body"] = center_body
    center["systemName"] = str(center.get("systemName") or TEN16_SYSTEM).strip()
    center["systemAddress"] = str(center.get("systemAddress") or "").strip()
    if center["systemAddress"]:
        if center["systemAddress"] != TEN16_ID64:
            raise ValueError("invalid_mining_center_response")
        # The exact journal system address establishes the host system even
        # when an earlier report retained an outdated display name.
        center["systemName"] = TEN16_SYSTEM
    elif center["systemName"].casefold() != TEN16_SYSTEM.casefold():
        raise ValueError("invalid_mining_center_response")
    else:
        center["systemAddress"]=TEN16_ID64
    return center


def canonical_mining_center(value: Any, *, body: str | None = None, signal: int | None = None) -> dict[str, Any]:
    return _validated_mining_center(value, body=body, signal=signal)


def canonical_multisystem_center(value: Any, expected_address: str) -> dict[str, Any]:
    """Validate off-system center without relaxing the legacy 10-16 validator."""
    if not isinstance(value, dict):
        raise ValueError("invalid_mining_center_response")
    addr = str(value.get("systemAddress") or "").strip()
    name = str(value.get("systemName") or "").strip()
    body = str(value.get("body") or "").strip()
    if not (addr == expected_address and re.fullmatch(r"[0-9]{1,20}", addr)
            and name and body.casefold().startswith((name + " ").casefold())):
        raise ValueError("invalid_mining_center_response")
    try:
        ident, signal = int(value.get("id")), int(value.get("signal"))
        lat, lon = float(value.get("latitude")), float(value.get("longitude"))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("invalid_mining_center_response") from exc
    if not (ident >= 2000000000 and 1 <= signal <= 999
            and math.isfinite(lat) and abs(lat) <= 90
            and math.isfinite(lon) and abs(lon) <= 180):
        raise ValueError("invalid_mining_center_response")
    return {
        "id": ident, "signal": signal, "body": body, "bodyType": value.get("bodyType"),
        "systemName": name, "systemAddress": addr, "latitude": lat,
        "longitude": lon, "source": "multisystem", "updatedAt": value.get("updatedAt"),
    }


# Historical central deposits are never installed into active mining data.
MINING_REFERENCE_AGE = 30 * 86400
MINING_REFERENCE_SYSTEMS = 8
MINING_REFERENCE_ROWS = 500
MINING_REFERENCE_BYTES = 512 * 1024

def _mining_reference_rows(rows, address, system_name):
    if (not isinstance(rows,list) or not re.fullmatch(r"[0-9]{1,20}",address)
            or not isinstance(system_name,str) or not 1 <= len(system_name.strip()) <= 160):
        return []
    result = []
    seen = set()
    for row in rows[:2000]:
        if not isinstance(row,dict):
            continue
        if str(row.get("systemAddress") or "") != address or str(row.get("systemName") or "").casefold()!=system_name.casefold():
            continue
        body = row.get("body")
        commodity = row.get("commodity")
        if (not isinstance(body,str) or not 1<=len(body.strip())<=200
                or not isinstance(commodity,str) or not 1<=len(commodity.strip())<=100):
            continue
        full = body.casefold().startswith((system_name+" ").casefold())
        if not full and not (address==TEN16_ID64 and re.fullmatch(r"[a-z]?\s*\d+(?:\s*[a-z]+)?",body,re.I)):
            continue
        try:
            ident, signal = row.get("id"), row.get("signal")
            lat, lon = row.get("latitude"),row.get("longitude")
            if (type(ident) is not int or not 0<ident<2**53 or ident in seen
                    or type(signal) is not int or not 1<=signal<=999
                    or type(lat) not in (int,float) or type(lon) not in (int,float)
                    or not math.isfinite(lat) or not math.isfinite(lon)
                    or not -90<=lat<=90 or not -180<=lon<=180):
                continue
        except (ValueError,TypeError,OverflowError):
            continue
        rigs = row.get("rigs")
        result.append({"id":ident,"systemAddress":address,"systemName":system_name,
            "body":body,"commodity":commodity,"signal":signal,"latitude":lat,"longitude":lon,
            "rigs":rigs if type(rigs) is int and 0<=rigs<=100 else None})
        seen.add(ident)
        if len(result)>=MINING_REFERENCE_ROWS:
            break
    return result

def _mining_reference_entries(value, now=None):
    now = time.time() if now is None else now
    if not isinstance(value,dict) or len(value)>MINING_REFERENCE_SYSTEMS:
        return {}
    result = {}
    for address,entry in value.items():
        if not isinstance(address,str) or not isinstance(entry,dict):
            continue
        name, stamp = entry.get("systemName"),entry.get("retrievedAt")
        if (type(stamp) not in (int,float) or not math.isfinite(stamp)
                or not 0<=now-stamp<=MINING_REFERENCE_AGE):
            continue
        rows = _mining_reference_rows(entry.get("rows"),address,name)
        if rows:
            result[address]={"systemName":name,"retrievedAt":stamp,"rows":rows}
    return result

def cached_mining_center(value: Any) -> dict[str, Any]:
    # Older saved, measured coordinates may predate a confirmed central ID.
    # Keep them only as an explicit outage fallback, never an API/save success.
    center = _validated_mining_center(value, require_central_id=False)
    center["cacheOnly"] = not (type(center.get("id")) is int and center["id"] > 0)
    return center


def default_layout() -> dict[str, Any]:
    return {
        "locked": True,
        "masterVisible": True,
        "panels": {
            "own": {"x": 40, "y": 70, "visible": True, "scale": 1.0, "profiles": ["combat"]},
            "target": {"x": 40, "y": 270, "visible": True, "scale": 1.0, "profiles": ["combat"]},
            "bounties": {"x": 40, "y": 455, "visible": True, "scale": 1.0, "profiles": ["combat"]},
            "cargo": {"x": 420, "y": 455, "visible": False, "scale": 0.9, "profiles": ["combat", "surface"]},
            "colonization": {"x": 40, "y": 80, "visible": True, "scale": 0.9, "profiles": ["combat", "surface", "navigation", "exploration"]},
            "subsystems": {"x": 760, "y": 70, "visible": True, "scale": 1.0, "profiles": ["combat"]},
            "surface": {"x": 40, "y": 70, "visible": True, "scale": 1.0, "profiles": ["surface"]},
            "miningintel": {"x": 40, "y": 350, "visible": True, "scale": 0.9, "profiles": ["surface"]},
            "miningsession": {"x": 450, "y": 70, "visible": False, "scale": 0.9, "profiles": ["combat", "surface"]},
            "surveyor": {"x": 40, "y": 70, "visible": True, "scale": 0.95, "profiles": ["exploration"]},
            "surveyor_dss": {"x": 610, "y": 70, "visible": True, "scale": 0.95, "profiles": ["exploration"]},
            "surveyor_body": {"x": 610, "y": 410, "visible": True, "scale": 0.95, "profiles": ["exploration"]},
            "surveyor_alert": {"x": 40, "y": 510, "visible": True, "scale": 0.95, "profiles": ["exploration"]},
            "surveyor_log": {"x": 1470, "y": 310, "visible": True, "scale": 0.9, "profiles": ["exploration"]},
            "surveyor_bio": {"x": 1170, "y": 70, "visible": True, "scale": 0.95, "profiles": ["exploration"]},
            "mission": {"x": 1260, "y": 70, "visible": True, "scale": 0.9, "profiles": ["combat", "surface"]},
            "trade": {"x": 1260, "y": 315, "visible": False, "scale": 0.9, "profiles": ["combat", "surface"]},
            "scoutboard": {"x": 1260, "y": 540, "visible": False, "scale": 0.9, "profiles": ["combat", "surface"]},
            "scoutnearby": {"x": 1260, "y": 790, "visible": False, "scale": 0.9, "profiles": ["combat", "surface"]},
            "alerts": {"x": 760, "y": 560, "visible": True, "scale": 1.0, "profiles": ["combat", "surface"]},
            "orderalerts": {"x": 760, "y": 880, "visible": True, "scale": 1.0, "profiles": ["combat", "surface"]},
            "notes": {"x": 40, "y": 650, "visible": False, "scale": 1.0, "profiles": ["combat", "surface"]},
            "navcourse": {"x": 40, "y": 70, "visible": True, "scale": 1.0, "profiles": ["navigation"]},
            "navsignal": {"x": 40, "y": 310, "visible": True, "scale": 1.0, "profiles": ["navigation"]},
            "navfuel": {"x": 40, "y": 470, "visible": True, "scale": 0.9, "profiles": ["navigation"]},
            "navsteps": {"x": 950, "y": 70, "visible": True, "scale": 0.9, "profiles": ["navigation"]},
            "navscout": {"x": 950, "y": 400, "visible": True, "scale": 0.9, "profiles": ["navigation"]},
        "navcarrier": {"x": 950, "y": 670, "visible": True, "scale": 0.9, "profiles": ["navigation"]},
        },
    }


def normalized_layout(value: Any) -> dict[str, Any]:
    defaults = default_layout()
    layout = value if isinstance(value, dict) else {}
    out = {
        "locked": bool(layout.get("locked", defaults["locked"])),
        "masterVisible": bool(layout.get("masterVisible", defaults["masterVisible"])),
        "panels": {},
    }
    panels = layout.get("panels") if isinstance(layout.get("panels"), dict) else {}
    for panel_id in PANEL_IDS:
        base = defaults["panels"][panel_id]
        raw = panels.get(panel_id) if isinstance(panels.get(panel_id), dict) else {}
        try:
            scale = float(raw.get("scale", base["scale"]))
        except (TypeError, ValueError):
            scale = float(base["scale"])
        try:
            x = int(raw.get("x", base["x"]))
        except (TypeError, ValueError):
            x = int(base["x"])
        try:
            y = int(raw.get("y", base["y"]))
        except (TypeError, ValueError):
            y = int(base["y"])
        raw_profiles = raw.get("profiles")
        if isinstance(raw_profiles, list):
            profiles = [profile for profile in VALID_PROFILES if profile in raw_profiles]
            if panel_id == "surveyor" and profiles == ["surface", "navigation"]:
                # The old single Surveyor panel default was Surface/Navigation.
                # Move only that exact legacy default to the new Exploration
                # workspace. Preserve any custom profile assignments.
                profiles = ["exploration"]
        else:
            profiles = list(base.get("profiles") or VALID_PROFILES)
        if not profiles:
            profiles = list(base.get("profiles") or VALID_PROFILES)
        out["panels"][panel_id] = {
            "x": x,
            "y": y,
            "visible": bool(raw.get("visible", base["visible"])),
            "scale": max(0.75, min(1.5, scale)),
            "profiles": profiles,
        }
        # Legacy layouts retain their saved left position until the first
        # successful cart render initializes the persistent right edge.
        if panel_id == "colonization" and type(raw.get("rightEdge")) is int:
            out["panels"][panel_id]["rightEdge"] = raw["rightEdge"]
    return out


def colonization_panel_geometry(panel: dict[str, Any], width: int) -> tuple[int, int]:
    """Return left coordinate and persistent right edge for the cart only."""
    edge = panel.get("rightEdge")
    if type(edge) is not int:
        edge = int(panel["x"]) + width
    return edge - width, edge


def overlay_monitor_rectangles():
    """Physical desktop monitor rectangles, including negative secondary origins."""
    if sys.platform != "win32":
        return []
    user32 = ctypes.windll.user32
    rects = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                       ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    @callback_type
    def collect(monitor, dc, rect, data):
        r = rect.contents
        if r.right > r.left and r.bottom > r.top:
            rects.append((int(r.left), int(r.top), int(r.right), int(r.bottom)))
        return True
    if not user32.EnumDisplayMonitors(None, None, collect, 0):
        return []
    return rects


def overlay_position_reachable(panel_id, panel, width, rects):
    """A panel is recoverable by dragging if part of its top header is on a monitor."""
    width = max(1, int(width or 320))
    x, y = int(panel["x"]), int(panel["y"])
    if panel_id == "colonization" and type(panel.get("rightEdge")) is int:
        if width and panel.get("rightEdge") is not None:
            x = panel["rightEdge"] - width
    grip_width = min(width, 60)
    return any(min(x + width, r) - max(x, l) >= grip_width
               and min(y + 24, b) - max(y, t) >= 16
               for l,t,r,b in rects)


def resource_path(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


def local_ipv4() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return str(sock.getsockname()[0])
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def controller_connection_urls(address: str | None = None) -> tuple[str, str | None]:
    """Return only local controller URLs; never include a PIN or pairing token."""
    try:
        ip = ipaddress.IPv4Address(local_ipv4() if address is None else address)
        if ip.is_loopback or ip.is_unspecified or ip.is_multicast or int(ip) == 0xffffffff:
            return CONTROLLER_STABLE_URL, None
    except (OSError, ValueError):
        return CONTROLLER_STABLE_URL, None
    return CONTROLLER_STABLE_URL, f"http://{ip}:{CONTROLLER_PORT}"


def controller_qr_matrix(url: str) -> tuple[tuple[bool, ...], ...]:
    """Encode a local URL using the OpenCV dependency already shipped for OCR."""
    # Import only when the user requests connection help, off the Tk thread.
    import cv2
    matrix = cv2.QRCodeEncoder_create().encode(url)
    # Add a four-module quiet zone even if the encoder includes its own margin.
    rows = tuple((False,) * 4 + tuple(int(pixel) == 0 for pixel in row)
                 + (False,) * 4 for row in matrix)
    blank = (False,) * len(rows[0])
    return (blank,) * 4 + rows + (blank,) * 4


def controller_qr_photo(master, matrix):
    """Keep modules sharp at an integer scale, with no interpolation."""
    photo = tk.PhotoImage(master=master, width=len(matrix[0]), height=len(matrix))
    photo.put(" ".join("{" + " ".join("#000000" if dark else "#ffffff"
                                     for dark in row) + "}" for row in matrix))
    return photo.zoom(6, 6)



def version_tuple(value: Any) -> tuple[int, ...]:
    text = str(value or "").strip().lstrip("vV")
    match = re.fullmatch(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", text)
    if not match:
        return ()
    return tuple(int(part or 0) for part in match.groups())


def update_from_release_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("invalid_release_payload")
    title = str(payload.get("name") or payload.get("tag_name") or "")
    match = re.search(r"\bv?(\d+\.\d+\.\d+)\b", title, flags=re.IGNORECASE)
    version = match.group(1) if match else ""
    assets = payload.get("assets")
    assets = assets if isinstance(assets, list) else []
    asset = next((row for row in assets if isinstance(row, dict) and str(row.get("name") or "") == UPDATE_ASSET_NAME), None)
    if not version or asset is None:
        raise ValueError("release_metadata_incomplete")
    url = str(asset.get("browser_download_url") or "")
    digest = str(asset.get("digest") or "")
    if not url.startswith(UPDATE_DOWNLOAD_PREFIX):
        raise ValueError("release_download_url_rejected")
    if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise ValueError("release_digest_missing")
    return {
        "version": version,
        "url": url,
        "digest": digest.lower(),
        "size": int(asset.get("size") or 0),
    }


def _powershell_quote(value: Any) -> str:
    return "'" + str(value or "").replace("'", "''") + "'"


def _powershell_release_json() -> dict[str, Any]:
    if os.name != "nt":
        raise RuntimeError("windows_required")
    script = (
        "$ErrorActionPreference='Stop';$ProgressPreference='SilentlyContinue';"
        "$headers=@{'User-Agent'='MongrelHUD-" + APP_VERSION + "'};"
        "$r=Invoke-RestMethod -UseBasicParsing -Headers $headers -Uri "
        + _powershell_quote(UPDATE_RELEASE_API)
        + ";$r|ConvertTo-Json -Depth 8 -Compress"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True,
        text=True,
        timeout=20,
        creationflags=flags,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("update_check_failed")
    try:
        value = json.loads(result.stdout)
    except Exception as exc:
        raise RuntimeError("update_check_invalid_json") from exc
    if not isinstance(value, dict):
        raise RuntimeError("update_check_invalid_json")
    return value


def _powershell_download(url: str, destination: Path) -> None:
    if os.name != "nt":
        raise RuntimeError("windows_required")
    if not str(url).startswith(UPDATE_DOWNLOAD_PREFIX):
        raise RuntimeError("update_download_url_rejected")
    destination.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "$ErrorActionPreference='Stop';$ProgressPreference='SilentlyContinue';"
        "Invoke-WebRequest -UseBasicParsing -Headers @{'User-Agent'='MongrelHUD-" + APP_VERSION + "'} -Uri "
        + _powershell_quote(url)
        + " -OutFile "
        + _powershell_quote(str(destination))
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True,
        text=True,
        timeout=180,
        creationflags=flags,
        check=False,
    )
    if result.returncode != 0 or not destination.is_file():
        raise RuntimeError("update_download_failed")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _start_mdns_service() -> tuple[Any, Any] | None:
    if not MDNS_AVAILABLE or Zeroconf is None or ServiceInfo is None:
        return None
    address = local_ipv4()
    if address == "127.0.0.1":
        return None
    zeroconf = None
    try:
        info = ServiceInfo(
            "_http._tcp.local.",
            "Mongrel HUD._http._tcp.local.",
            addresses=[socket.inet_aton(address)],
            port=CONTROLLER_PORT,
            properties={"path": "/", "version": APP_VERSION},
            server=CONTROLLER_HOSTNAME + ".",
        )
        zeroconf = Zeroconf()
        zeroconf.register_service(info)
        return zeroconf, info
    except Exception:
        try:
            zeroconf.close()
        except Exception:
            pass
        return None


def _stop_mdns_service(handle: tuple[Any, Any] | None) -> None:
    if not handle:
        return
    zeroconf, info = handle
    try:
        zeroconf.unregister_service(info)
    except Exception:
        pass
    try:
        zeroconf.close()
    except Exception:
        pass


def body_key(state: dict[str, Any]) -> str:
    status = state.get("status") or {}
    system = state.get("system") or {}
    address = str(system.get("address") or "").strip()
    body = str(status.get("bodyName") or "").strip()
    return f"{address}|{body.casefold()}" if address and body else ""


def short_body_name(state: dict[str, Any]) -> str:
    status = state.get("status") or {}
    system = state.get("system") or {}
    body = " ".join(str(status.get("bodyName") or "").split())
    system_name = " ".join(str(system.get("name") or "").split())
    if system_name and body.casefold().startswith((system_name + " ").casefold()):
        body = body[len(system_name):].strip()
    match = re.search(r"(\d+)\s*([A-Za-z]+)?$", body)
    if match:
        return f"{match.group(1)}{(match.group(2) or '').lower()}"
    return body


def local_mining_scope(state: dict[str, Any]) -> dict[str, str] | None:
    """Identity for personal mining in any star system.

    Use Frontier's numeric system ID64 AND the *full* body name. Shortened
    planet labels like '3a' repeat across systems and cannot identify a site.
    Never infer an identity from the last visited system or a display label.
    """
    if not isinstance(state, dict):
        return None
    system = state.get("system") or {}
    status = state.get("status") or {}
    if not isinstance(system, dict) or not isinstance(status, dict):
        return None
    address = str(system.get("address") or "").strip()
    name = " ".join(str(system.get("name") or "").split())
    body = " ".join(str(status.get("bodyName") or "").split())
    if not (re.fullmatch(r"[0-9]{1,20}", address) and 0<int(address)<2**64 and name and body):
        return None
    # A stale Status BodyName from a previous system is not a valid target.
    if not body.casefold().startswith((name + " ").casefold()):
        return None
    return {
        "key": f"{address}:{body.casefold()}",
        "systemAddress": address,
        "systemName": name,
        "bodyName": body,
    }


def local_mining_point(state: dict[str, Any]) -> dict[str, Any]:
    """Require a scoped system/body and plausible current surface coordinates."""
    scope = local_mining_scope(state)
    if scope is None:
        raise ValueError("surface_body_identity_unavailable")
    status = state.get("status") or {}
    lat, lon = status.get("latitude"), status.get("longitude")
    if any(isinstance(value, bool) or not isinstance(value, (int, float))
           or not math.isfinite(float(value)) for value in (lat, lon)):
        raise ValueError("surface_position_unavailable")
    if abs(float(lat)) > 90 or abs(float(lon)) > 180:
        raise ValueError("surface_position_unavailable")
    radius = status.get("planetRadius")
    if isinstance(radius, bool) or not isinstance(radius, (int, float)) \
            or not math.isfinite(float(radius)) or radius <= 0:
        radius = None
    return {
        "scope": scope,
        "latitude": float(lat),
        "longitude": float(lon),
        "planetRadius": float(radius) if radius is not None else None,
    }


def body_type_for_short_name(body: str) -> str:
    value = str(body or "").strip()
    if re.fullmatch(r"\d+", value):
        return "planet"
    if re.fullmatch(r"\d+[A-Za-z]+", value):
        return "moon"
    return ""


def great_circle_nav(lat1: float, lon1: float, lat2: float, lon2: float, radius_m: float, heading: float | None = None) -> dict[str, float]:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = p2 - p1
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    central = 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1 - a)))
    y = math.sin(dlon) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dlon)
    bearing = (math.degrees(math.atan2(y, x)) + 360.0) % 360.0
    out = {"distance": max(0.0, radius_m) * central, "bearing": bearing}
    if heading is not None:
        out["relative"] = ((bearing - heading + 540.0) % 360.0) - 180.0
    return out



def bio_focus_body(survey: Any, status: Any) -> dict[str, Any] | None:
    """Select a biological body without trusting a cross-system destination."""
    if not isinstance(survey, dict):
        return None
    bio = survey.get("exobiology")
    rows = bio.get("biologicalBodies") if isinstance(bio, dict) else None
    if not isinstance(rows, list):
        return None
    bodies = [x for x in rows if isinstance(x, dict)]
    if not bodies:
        return None
    active = status if isinstance(status, dict) else {}
    system = survey.get("system") if isinstance(survey.get("system"), dict) else {}
    # The active on-foot body is the safest live context; no persisted selection
    # survives system changes and no community-only body can be selected.
    current = str(active.get("bodyName") or "").strip().casefold()
    scoped = (bool(str(system.get("address") or ""))
              and str(active.get("systemAddress") or "") == str(system.get("address")))
    if current and scoped and active.get("hasLatLong") is True:
        for body in bodies:
            if str(body.get("bodyName") or "").strip().casefold() == current:
                return body
    # A live organic scan is a stronger indication of the biology focus
    # than the last planet's FSS/Scan cartographics body.
    last_id = system.get("lastOrganicBodyId")
    for body in bodies:
        if last_id is not None and str(body.get("bodyId")) == str(last_id):
            return body
    last_id = system.get("lastSurveyedBodyId")
    for body in bodies:
        if last_id is not None and str(body.get("bodyId")) == str(last_id):
            return body
    # During an organic survey the latest record wins. If not sampling, prefer
    # bodies with Frontier-confirmed genera and then compatible candidates.
    def score(body: dict[str, Any]) -> tuple[Any, ...]:
        samples = body.get("sampledSpecies") if isinstance(body.get("sampledSpecies"), list) else []
        times = [str(x.get("lastScanAt") or "") for x in samples if isinstance(x, dict)]
        prediction = body.get("prediction") if isinstance(body.get("prediction"), dict) else {}
        top = [x for x in prediction.get("candidates") or [] if isinstance(x, dict)]
        plausible = [x for x in top if x.get("status") == "compatible"]
        return (bool(times), max(times, default=""),
                bool(body.get("confirmedGenuses")),
                max((x.get("estimatedBase") or 0 for x in plausible), default=0),
                int(body.get("signals") or 0))
    return max(bodies, key=score)


def bio_genetic_guidance(survey: Any, status: Any) -> dict[str, Any]:
    """Measured distance from latest known sample; never a predicted location.

    No new polling. Uses the existing great_circle_nav primitive and Scout's
    most recent on-foot Status.json telemetry, bounded by UTC freshness.
    """
    body = bio_focus_body(survey, status)
    if body is None:
        return {"status": "no_biological_body"}
    specimens = body.get("sampledSpecies")
    specimens = specimens if isinstance(specimens, list) else []
    active_id = str(body.get("activeSpeciesId") or "")
    rows = [x for x in specimens if isinstance(x, dict) and
            0 < int(x.get("samples") or 0) < 3 and not x.get("completed")]
    rows = [x for x in rows if str(x.get("speciesId") or "") == active_id] if "activeSpeciesId" in body else rows
    if not rows:
        return {"status": "no_active_sample", "bodyName": str(body.get("bodyName") or "")}
    sample = max(rows, key=lambda x: str(x.get("lastScanAt") or ""))
    out: dict[str, Any] = {
        "status": "distance_unavailable", "species": str(sample.get("species") or "Unknown"),
        "samples": int(sample.get("samples") or 0),
        "bodyName": str(body.get("bodyName") or ""),
        "requiredMeters": sample.get("geneticDistanceMeters"),
    }
    target = sample.get("samplePositions")
    target = target[-1] if isinstance(target, list) and target and isinstance(target[-1], dict) else None
    if not target or not isinstance(out["requiredMeters"], (int, float)):
        return out
    if not isinstance(status, dict) or status.get("hasLatLong") is not True:
        return out
    system = survey.get("system") if isinstance(survey, dict) else None
    if not isinstance(system, dict) or not system.get("address") or (
        str(status.get("systemAddress") or "") != str(system["address"])
    ):
        return out  # Never use an unscoped/stale on-foot fix from another system.
    if str(status.get("bodyName") or "").strip().casefold() != out["bodyName"].strip().casefold():
        return out
    try:
        observed = datetime.fromisoformat(str(status.get("timestamp") or "").replace("Z", "+00:00"))
        if observed.tzinfo is None or abs((datetime.now(timezone.utc) - observed).total_seconds()) > 30:
            return out
        lat, lon = float(status["latitude"]), float(status["longitude"])
        prior_lat, prior_lon = float(target["latitude"]), float(target["longitude"])
        radius = float(target["radius"])
        current_radius = float(status["planetRadius"])
        if not (all(math.isfinite(x) for x in (lat, lon, prior_lat, prior_lon, radius, current_radius))
                and abs(lat) <= 90 and abs(prior_lat) <= 90
                and abs(lon) <= 180 and abs(prior_lon) <= 180
                and radius > 0 and abs(radius-current_radius) / radius <= 0.01):
            return out
    except (TypeError, ValueError, OverflowError, KeyError):
        return out
    distance = great_circle_nav(prior_lat, prior_lon, lat, lon, radius).get("distance")
    out["distanceMeters"] = round(distance, 1)
    out["remainingMeters"] = max(0.0, round(float(out["requiredMeters"]) - distance, 1))
    out["status"] = "genetic_distance_met" if distance >= float(out["requiredMeters"]) else "move_farther"
    return out


def format_distance(meters: float | None) -> str:
    if meters is None:
        return "—"
    if meters < 1000:
        return f"{meters:.0f} m"
    if meters < 100000:
        return f"{meters / 1000:.2f} km"
    return f"{meters / 1000:.1f} km"


def relative_text(value: float | None) -> str:
    if value is None:
        return ""
    if abs(value) <= 5:
        return "AHEAD"
    return f"{abs(value):.0f}° {'RIGHT' if value > 0 else 'LEFT'}"


def iso_age(value: str | None) -> str:
    if not value:
        return "?"
    try:
        observed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        seconds = max(0, int((datetime.now(timezone.utc) - observed).total_seconds()))
    except Exception:
        return "?"
    if seconds < 60:
        return f"{seconds}s"
    return f"{seconds // 60}m"



def mission_order_view(mission, selected="all", context=""):
    """Stable HUD's read-only display scope; never substitute capped row counts for totals."""
    def norm(v):return " ".join(v.split()).casefold() if isinstance(v,str) else ""
    def count(v):return v if type(v) is int and 0<=v<=10**7 else None
    raw=mission.get("orders")
    rows=[r for r in raw if isinstance(r,dict)] if isinstance(raw,list) else []
    total=count(mission.get("orderCount"))
    if total is not None and total<len(rows):total=None
    if selected!="all":
        wanted=norm(selected)
        systems=mission.get("systems")
        names={norm(v) for v in systems if isinstance(v,str)} if isinstance(systems,list) else set()
        names.update(norm(r.get("system")) for r in rows)
        if wanted not in names and total==len(rows):selected="all"
    if selected!="all":
        wanted=norm(selected)
        filtered=[r for r in rows if norm(r.get("system"))==wanted]
        coverage=mission.get("orderCoverage")
        coverage=coverage if isinstance(coverage,dict) else {}
        counts=coverage.get("systemCounts")
        qualified=(total is not None and count(coverage.get("total"))==total and
                    count(coverage.get("returned"))==len(rows) and count(coverage.get("omitted"))==total-len(rows))
        matches=[count(r.get("count")) for r in counts if isinstance(r,dict) and norm(r.get("system"))==wanted] if qualified and isinstance(counts,list) else []
        scoped=matches[0] if len(matches)==1 and matches[0] is not None and len(filtered)<=matches[0]<=total else None
        total=len(filtered) if total==len(rows) else scoped
        rows=filtered
    priority={"critical":0,"urgent":0,"high":1,"priority":1,"normal":2,"standard":2,"medium":2,"low":3}
    def key(r):
        rank=priority.get(norm(r.get("priority")),4)
        local=bool(norm(context) and norm(r.get("system"))==norm(context))
        return (0 if rank==0 else 1 if local else 2,rank,not local,norm(r.get("system")),norm(r.get("id")),norm(r.get("task")))
    return sorted(rows,key=key),total,selected

def mission_hidden_label(total,returned,displayed):
    if total is None:
        return (f"AT LEAST {returned-displayed} MORE · " if returned>displayed else "")+"ADDITIONAL ORDERS UNKNOWN · WEBSITE MISSION CONTROL"
    omitted=total-displayed
    return f"{omitted} MORE ORDERS · WEBSITE MISSION CONTROL" if omitted>0 else ""

def mission_read_current(feed,status,progress=None,now=None,cycle_end=None):
    if not isinstance(status,dict) or status.get("ok") is not True:return False
    now=now or datetime.now(timezone.utc)
    def fresh(value,limit):
        try:
            age=(now-datetime.fromisoformat(str(value).replace("Z","+00:00"))).total_seconds()
            return -5<=age<=limit
        except (ValueError,TypeError,OverflowError):return False
    if not fresh(feed.get("generatedAt"),300):return False
    if cycle_end:
        try:
            if now>=datetime.fromisoformat(str(cycle_end).replace("Z","+00:00")):return False
        except (ValueError,TypeError,OverflowError):return False
    return progress is None or (progress.get("coverageState")=="complete" and fresh(progress.get("observedAt"),600))


def normalized_module_text(value: Any) -> str:
    text = str(value or "").upper()
    for source, target in (("0", "O"), ("|", "I")):
        text = text.replace(source, target)
    text = text.replace("-", " ")
    return " ".join("".join(ch if ch.isalnum() or ch == " " else " " for ch in text).split())


def match_module_name(value: Any) -> str | None:
    text = normalized_module_text(value)
    if not text or text in {"NAME", "HEALTH", "POWER", "SUB TARGETS", "SUBTARGETS", "TARGET"}:
        return None
    exact = MODULE_LOOKUP.get(text)
    if exact:
        return exact
    contained = [canonical for key, canonical in MODULE_LOOKUP.items() if len(key) >= 5 and key in text]
    if contained:
        return max(contained, key=len)
    best_name = None
    best_score = 0.0
    for key, canonical in MODULE_LOOKUP.items():
        score = difflib.SequenceMatcher(None, text, key, autojunk=False).ratio()
        if score > best_score:
            best_score = score
            best_name = canonical
    return best_name if best_score >= 0.72 else None


def _merge_module_frame(merged: list[str], current: list[str]) -> list[str]:
    if not merged:
        return list(current)
    if not current:
        return list(merged)

    # A frame already fully represented adds nothing. Likewise, a wider frame
    # can safely replace a narrower one without multiplying modules.
    for start in range(0, max(1, len(merged) - len(current) + 1)):
        if merged[start:start + len(current)] == current:
            return list(merged)
    for start in range(0, max(1, len(current) - len(merged) + 1)):
        if current[start:start + len(merged)] == merged:
            return list(current)

    max_overlap = min(len(merged), len(current))
    for size in range(max_overlap, 0, -1):
        if merged[-size:] == current[:size]:
            return merged + current[size:]
        if current[-size:] == merged[:size]:
            return current[:-size] + merged

    # OCR can miss one line between captures, so allow a strong edge-adjacent
    # sequence match in either direction. This supports scrolling up OR down.
    forward = difflib.SequenceMatcher(None, merged[-14:], current, autojunk=False).find_longest_match(
        0, min(14, len(merged)), 0, len(current)
    )
    if forward.size >= 2 and forward.b <= 2 and forward.a + forward.size >= max(1, min(14, len(merged)) - 2):
        return merged + current[forward.b + forward.size:]

    reverse = difflib.SequenceMatcher(None, current[-14:], merged, autojunk=False).find_longest_match(
        0, min(14, len(current)), 0, len(merged)
    )
    if reverse.size >= 2 and reverse.b <= 2 and reverse.a + reverse.size >= max(1, min(14, len(current)) - 2):
        prefix_end = max(0, len(current) - 14 + reverse.a)
        return current[:prefix_end] + merged

    # No trustworthy overlap means the user's scroll outran the capture or OCR
    # changed too much. Skipping one uncertain frame is safer than inventing
    # duplicate hardpoints/modules.
    return list(merged)


def stitch_module_frames(frames: list[list[str]]) -> list[str]:
    merged: list[str] = []
    for frame in frames:
        current = [name for name in frame if name]
        if current:
            merged = _merge_module_frame(merged, current)
    return merged


def tactical_module_groups(
    modules: list[str],
    frames: list[list[str]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    groups = {"offense": [], "defense": [], "special": []}
    stitched_counts = {key: Counter() for key in groups}
    evidence_counts = {key: Counter() for key in groups}
    order = {key: [] for key in groups}

    def identity(module: str) -> tuple[str, str] | None:
        category = TACTICAL_MODULES.get(module)
        if not category:
            return None
        canonical = "Heatsink Launcher" if module == "Heat Sink Launcher" else module
        return category, canonical

    def remember(category: str, canonical: str) -> None:
        if canonical not in order[category]:
            order[category].append(canonical)

    for module in modules:
        matched = identity(module)
        if not matched:
            continue
        category, canonical = matched
        remember(category, canonical)
        stitched_counts[category][canonical] += 1

    # The ordered stitcher is deliberately conservative and may reject a frame
    # when the user jumps between non-overlapping sections or scrolls through
    # the list more than once. Tactical intel should never lose a module that
    # OCR actually recognized, so retain the maximum count seen in any single
    # frame as independent evidence. Using MAX instead of SUM prevents repeated
    # views of the same section from multiplying module counts.
    for frame in frames or []:
        frame_counts = {key: Counter() for key in groups}
        for module in frame:
            matched = identity(module)
            if not matched:
                continue
            category, canonical = matched
            remember(category, canonical)
            frame_counts[category][canonical] += 1
        for category in groups:
            for canonical, count in frame_counts[category].items():
                evidence_counts[category][canonical] = max(evidence_counts[category][canonical], count)

    for category in groups:
        groups[category] = [
            {
                "name": name,
                "count": max(stitched_counts[category][name], evidence_counts[category][name]),
            }
            for name in order[category]
        ]
    return groups



def _instrument_value(value: Any, unit: str, decimals: int) -> str:
    if type(value) not in (int, float) or not 0 <= value <= 2**53-1 or not math.isfinite(value):
        return "—"
    if decimals == 0 and int(value) != value:
        return "—"
    return f"{value:,.{decimals}f} {unit}"


def _instrument_fuel(main: Any, reserve: Any) -> str:
    main_text = _instrument_value(main, "t", 1)
    if main_text == "—":
        return main_text
    if _instrument_value(reserve, "t", 1) == "—":
        return main_text + " (main only)"
    return _instrument_value(main + reserve, "t", 1)


def _carrier_cooldown(completed_at: str, *, now: datetime | None = None) -> dict[str, Any]:
    """Game-minute-aligned cooldown: 10:34:15 → 10:38:00 UTC."""
    try:
        completed = datetime.fromisoformat(str(completed_at).replace("Z", "+00:00"))
        if completed.tzinfo is None:
            raise ValueError("timezone_required")
        completed = completed.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return {"status": "unknown", "remainingSeconds": None, "readyAt": None, "flashReady": False}
    ready = completed.replace(second=0, microsecond=0) + timedelta(minutes=4)
    current = now or datetime.now(timezone.utc)
    remaining = max(0, math.ceil((ready - current).total_seconds()))
    return {"status": "cooldown" if remaining else "ready", "remainingSeconds": remaining,
            "readyAt": ready.isoformat().replace("+00:00", "Z"),
            "flashReady": ready <= current < ready + timedelta(seconds=9)}



def _carrier_scheduled_timing(departure_at: str, *, now: datetime | None = None) -> dict[str, Any]:
    """A CarrierJumpRequest has a *scheduled* departure, never an actual arrival.

    Carrier animation/transit is approximately 75s; the ready estimate is
    conservatively tagged unverified throughout. No route progress changes.
    """
    try:
        departure = datetime.fromisoformat(str(departure_at).replace("Z", "+00:00"))
        if departure.tzinfo is None:
            raise ValueError("timezone_required")
        departure = departure.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return {"status": "unknown", "remainingSeconds": None, "readyAt": None,
                "flashReady": False, "estimated": True}
    arrival = departure + timedelta(seconds=75)
    # Reuse the *same minute-aligned rule* as a verified arrival. Departure
    # may have nonzero seconds during load spikes.
    ready = arrival.replace(second=0, microsecond=0) + timedelta(minutes=4)
    current = now or datetime.now(timezone.utc)
    if current < departure:
        status, until = "scheduled", departure
    elif current < arrival:
        status, until = "jump_expected", arrival
    elif current < ready:
        status, until = "estimated_cooldown", ready
    elif current < ready + timedelta(hours=2):
        status, until = "estimated_ready", ready
    else:
        status, until = "unverified", ready
    return {
        "status": status,
        "remainingSeconds": max(0, math.ceil((until-current).total_seconds())),
        "departureAt": departure.isoformat().replace("+00:00", "Z"),
        "estimatedArrivalAt": arrival.isoformat().replace("+00:00", "Z"),
        "readyAt": ready.isoformat().replace("+00:00", "Z"),
        "flashReady": ready <= current < ready + timedelta(seconds=9),
        "estimated": True,
    }



# Source: carrier docking lockdown occurs at T-minus 03:20 to scheduled
# departure. Treat the countdown as estimated if Frontier updates the slot.
CARRIER_PAD_LOCKDOWN_LEAD_SECONDS = 3 * 60 + 20


def _carrier_live_status(record: Any, *, now: datetime | None = None) -> dict[str, Any]:
    """Live owner-carrier phase, independent of the selected route's progress.

    A scheduled jump estimates future phases but never proves arrival.
    """
    current = now or datetime.now(timezone.utc)
    empty = {"status": "unknown", "label": "NO CURRENT CARRIER JUMP",
             "detail": "Awaiting a carrier journal event", "estimated": False,
             "flashReady": False, "remainingSeconds": None,
             "padStatus": "unknown", "padRemainingSeconds": None,
             "destinationSystem": "", "readyAt": None}
    if not isinstance(record, dict):
        return empty
    destination = str(record.get("destinationSystem") or "")[:140]
    cancelled = str(record.get("cancelledAt") or "")
    arrival = str(record.get("arrivedAt") or "")
    schedule = str(record.get("departureAt") or "")
    output = dict(empty)
    output["destinationSystem"] = destination
    if cancelled:
        try:
            cancelled_at = datetime.fromisoformat(cancelled.replace("Z", "+00:00"))
            if cancelled_at.tzinfo is None:
                return empty
            # Do not display an old cancellation indefinitely.
            if current >= cancelled_at.astimezone(timezone.utc) + timedelta(minutes=15):
                return empty
        except ValueError:
            return empty
        output.update(status="cancelled", label="JUMP CANCELLED",
                      detail="Carrier departure request cancelled", padStatus="open")
        return output
    if arrival:
        cooldown = _carrier_cooldown(arrival, now=current)
        if cooldown["status"] == "unknown":
            return empty
        output.update(cooldown)
        output.update(
            label=("COOLDOWN COMPLETE · READY TO JUMP"
                   if cooldown["status"] == "ready" else "CARRIER COOLDOWN"),
            detail="Confirmed CarrierJump",
            estimated=False, padStatus="open")
        return output
    if not schedule:
        return empty
    timing = _carrier_scheduled_timing(schedule, now=current)
    if timing["status"] == "unknown":
        return empty
    output.update(timing)
    output["estimated"] = True
    departure_at = datetime.fromisoformat(str(timing["departureAt"]).replace("Z", "+00:00"))
    lock_at = departure_at - timedelta(seconds=CARRIER_PAD_LOCKDOWN_LEAD_SECONDS)
    until_lock = math.ceil((lock_at - current).total_seconds())
    if current < lock_at:
        output.update(status="plotted", label="JUMP PLOTTED",
                      detail="Scheduled departure · unverified",
                      padStatus="upcoming", padRemainingSeconds=max(0, until_lock))
    elif current < departure_at:
        output.update(status="lockdown", label="PAD LOCKDOWN · JUMP IMMINENT",
                      detail="Scheduled departure · unverified",
                      padStatus="locked", padRemainingSeconds=0)
    elif timing["status"] == "jump_expected":
        output.update(status="transit", label="IN TRANSIT (EST.)",
                      detail="Departure reached · arrival not verified",
                      padStatus="locked", padRemainingSeconds=0)
    elif timing["status"] == "estimated_cooldown":
        output.update(status="estimated_cooldown", label="CARRIER COOLDOWN (EST.)",
                      detail="Carrier arrival not verified",
                      padStatus="open", padRemainingSeconds=0)
    elif timing["status"] == "estimated_ready":
        output.update(status="estimated_ready", label="ESTIMATED READY · VERIFY CARRIER",
                      detail="Scheduled jump not independently confirmed",
                      padStatus="open", padRemainingSeconds=0)
    else:
        output.update(status="unverified", label="JUMP STATUS UNVERIFIED",
                      detail="No confirmed arrival received",
                      padStatus="unknown", padRemainingSeconds=None)
    return output


def _carrier_route_identity(value: Any) -> str:
    name = str(value or "").strip()
    if not 2 <= len(name) <= 140 or not re.fullmatch(r"[\w .+()'-]{2,140}", name, re.UNICODE):
        raise ValueError("carrier_journey_invalid_system")
    return name


def _carrier_journey_create(route: Any, carrier_id: str, now: datetime) -> dict[str, Any]:
    if not isinstance(route, dict) or route.get("status") != "ready" or route.get("routeType") != "fleet_carrier":
        raise ValueError("carrier_route_not_ready")
    waypoints = route.get("waypoints")
    if not isinstance(waypoints, list) or not 2 <= len(waypoints) <= 512:
        raise ValueError("carrier_route_invalid_waypoints")
    def measured(value: Any, upper: float) -> float:
        if type(value) not in (int, float) or not 0 <= value <= upper or not math.isfinite(value):
            raise ValueError("carrier_route_invalid_waypoints")
        return float(value)
    normalized = []
    for row in waypoints:
        if not isinstance(row, dict):
            raise ValueError("carrier_route_invalid_waypoints")
        restock = row.get("restockAmount")
        must_restock = row.get("mustRestock") is True
        normalized.append({
            "system": _carrier_route_identity(row.get("system")),
            "distance": measured(row.get("distance"), 500.01),
            "fuelUsed": measured(row.get("fuelUsed"), 1000),
            "fuelInTank": measured(row.get("fuelInTank"), 1000),
            "mustRestock": must_restock,
            "restockAmount": measured(0 if restock is None and not must_restock else restock, 5000),
            "hasIcyRing": row.get("hasIcyRing") is True,
            "pristine": row.get("pristine") is True,
        })
    source, destination = _carrier_route_identity(route.get("source")), _carrier_route_identity(route.get("destination"))
    if normalized[0]["system"].casefold() != source.casefold() or normalized[-1]["system"].casefold() != destination.casefold():
        raise ValueError("carrier_route_mismatched_endpoints")
    if normalized[0]["distance"] != 0 or normalized[0]["fuelUsed"] != 0:
        raise ValueError("carrier_route_invalid_waypoints")
    route_id = str(route.get("id") or "")
    if not re.fullmatch(r"[0-9a-fA-F-]{24,64}", route_id):
        raise ValueError("carrier_route_invalid_id")
    timestamp = now.isoformat().replace("+00:00", "Z")
    return {
        "id": route_id, "routeType": "fleet_carrier", "status": "active",
        "source": source, "destination": destination, "waypoints": normalized,
        "carrierId": carrier_id if re.fullmatch(r"\d{4,24}", carrier_id or "") else "",
        "completedIndex": 0, "completedAt": None, "completedVia": "start",
        "startedAt": timestamp, "updatedAt": timestamp, "paused": False,
        "scheduledDepartureAt": None, "scheduledDestination": None,
        "scheduledRequestAt": None,
        "totalDistance": sum(row["distance"] for row in normalized),
        "totalTritiumUsed": sum(row["fuelUsed"] for row in normalized),
    }


def _carrier_journey_snapshot(journey: Any, now: datetime | None = None) -> dict[str, Any] | None:
    if not isinstance(journey, dict) or not isinstance(journey.get("waypoints"), list):
        return None
    current = now or datetime.now(timezone.utc)
    rows = journey["waypoints"]
    completed = int(journey.get("completedIndex") or 0)
    if not rows or completed < 0 or completed >= len(rows):
        return None
    result = dict(journey)
    result["waypoints"] = [dict(row) for row in rows]
    result["totalJumps"] = len(rows) - 1
    result["completedJumps"] = completed
    result["remainingJumps"] = len(rows) - 1 - completed
    result["nextSystem"] = str(rows[completed + 1].get("system") or "") if completed + 1 < len(rows) else ""
    result["remainingDistance"] = sum(float(row.get("distance") or 0) for row in rows[completed + 1:])
    result["estimatedTritiumRemaining"] = sum(float(row.get("fuelUsed") or 0) for row in rows[completed + 1:])
    schedule = str(journey.get("scheduledDepartureAt") or "")
    expected_destination = str(journey.get("scheduledDestination") or "")
    next_destination = result["nextSystem"]
    if (schedule and journey.get("status") == "active" and not journey.get("paused")
            and next_destination and expected_destination.casefold() == next_destination.casefold()):
        result["cooldown"] = _carrier_scheduled_timing(schedule, now=current)
    else:
        result["cooldown"] = _carrier_cooldown(str(journey.get("completedAt") or ""), now=current)
        result["cooldown"]["estimated"] = str(journey.get("completedVia") or "") == "manual"
    return result



def _normalize_saved_carrier_plan(route: Any, now: datetime | None = None) -> dict[str, Any]:
    """Persist the actual ready jump manifest, not a 24h Spansh pointer.

    The same strict waypoint validation used by START ROUTE prevents malformed
    remote payloads from corrupting the locally persisted HUD state.
    """
    current = now or datetime.now(timezone.utc)
    validated = _carrier_journey_create(route, "", current)
    def tonne(key: str, upper: int) -> int:
        value = route.get(key)
        if isinstance(value, bool) or value is None:
            return 0
        try:
            number = int(value)
        except (ValueError, TypeError, OverflowError):
            return 0
        return number if number >= 0 and number <= upper else 0
    rows = validated["waypoints"]
    plan = {
        "ok": True, "status": "ready", "routeType": "fleet_carrier",
        "id": validated["id"], "source": validated["source"],
        "destination": validated["destination"],
        "waypoints": rows, "waypointCount": len(rows),
        "totalDistance": validated["totalDistance"],
        "totalTritiumUsed": validated["totalTritiumUsed"],
        "restockStops": sum(1 for row in rows if row["mustRestock"]),
        "departureRestockTritium": rows[0]["restockAmount"],
        "plannedRestockTritium": sum(row["restockAmount"] for row in rows),
        "usedCapacity": tonne("usedCapacity", 25000),
        "tankFuel": tonne("tankFuel", 1000),
        "storedTritium": tonne("storedTritium", 25000),
        "determineTritium": route.get("determineTritium") is True,
        "savedAt": current.isoformat().replace("+00:00", "Z"),
    }
    if len(json.dumps(plan, allow_nan=False, ensure_ascii=False)) > 200000:
        raise ValueError("carrier_route_saved_plan_too_large")
    return plan


# Independent, cumulative recovery archive for personally saved mining locations.
# Never back up credentials, Scout data, general state, or other members' cache.
MINING_RECOVERY_LIMIT = 32 * 1024 * 1024
_MINING_RECOVERY_COLLECTIONS = {"deposits": "localMiningDeposits", "centers": "localMiningCenters",
                                "receipts": "deposits"}
_MINING_ARCHIVE_ACK = {"approved", "existing", "saved", "pending", "duplicate_review"}


def _mining_recovery_record(kind, row):
    """Validated, narrowly scoped recovery row and physical identity."""
    if not isinstance(row, dict):
        raise ValueError("invalid mining recovery row")
    system = row.get("system" if kind == "receipts" else "systemName")
    body, address = row.get("body"), str(row.get("systemAddress") or "")
    sig, lat, lon = row.get("signal"), row.get("latitude"), row.get("longitude")
    if (not isinstance(system, str) or not 0 < len(system) <= 160
            or not isinstance(body, str) or not 0 < len(body) <= 240
            or not re.fullmatch(r"[0-9]{1,20}", address) or not 0 < int(address) < 2**64
            or type(sig) is not int or not 1 <= sig <= 999
            or any(type(v) not in (float, int) or not math.isfinite(v) for v in (lat, lon))
            or abs(lat) > 90 or abs(lon) > 180):
        raise ValueError("invalid mining recovery position")
    if kind == "receipts":
        if address != TEN16_ID64 or system.casefold() != TEN16_SYSTEM.casefold():
            raise ValueError("invalid legacy receipt")
        if row.get("remoteStatus") not in _MINING_ARCHIVE_ACK:
            raise ValueError("unconfirmed legacy receipt")
        scope = f"{address}:{body.casefold()}"
    else:
        if row.get("storage") != "local_only":
            raise ValueError("not a personal local location")
        scope = local_mining_scope({"system": {"address": address, "name": system}, "status": {"bodyName": body}})
        if scope is None or row.get("scopeKey") != scope["key"]:
            raise ValueError("invalid mining recovery scope")
        scope = scope["key"]
    clean = {"systemName": system, "systemAddress": address, "body": body, "signal": sig,
             "latitude": float(lat) or 0.0, "longitude": float(lon) or 0.0}
    if kind != "receipts":
        clean.update(scopeKey=scope, storage="local_only")
    identity = [kind, scope, sig]
    if kind != "centers":
        commodity, rigs = row.get("commodity"), row.get("rigs")
        min_rigs, max_rigs = (0, 100) if kind == "receipts" else (1, 7)
        if not isinstance(commodity, str) or not 0 < len(commodity.strip()) <= 90 or type(rigs) is not int or not min_rigs <= rigs <= max_rigs:
            raise ValueError("invalid mining recovery commodity")
        clean.update(commodity=commodity.strip(), rigs=rigs)
        identity.extend([commodity.strip().casefold(), clean["latitude"], clean["longitude"]])
        notes = row.get("notes")
        if isinstance(notes, str):
            clean["notes"] = notes[:1600]
        radius = row.get("planetRadius")
        clean["planetRadius"] = float(radius) if type(radius) in (float, int) and math.isfinite(radius) and radius > 0 else None
    if kind == "receipts":
        clean["system"] = system
        clean["remoteStatus"] = row["remoteStatus"]
    else:
        if kind == "deposits":
            clean["needsReview"] = row.get("needsReview") is True
            phase = row.get("archiveSyncState")
            if phase in ("queued", "sending", "uncertain", "acknowledged"):
                clean["archiveSyncState"] = phase
            if row.get("reviewStatus") == "confirmed_distinct":
                clean["reviewStatus"] = "confirmed_distinct"
        if row.get("sharedStatus") in _MINING_ARCHIVE_ACK:
            clean["sharedStatus"] = row["sharedStatus"]
            for field in ("sharedId", "sharedReportId"):
                value = row.get(field)
                if type(value) is int and 0 < value < 2**64 or isinstance(value, str) and 0 < len(value) <= 100:
                    clean[field] = value
    for field in ("reportedAt", "updatedAt", "reviewedAt", "sharedAcknowledgedAt"):
        value = row.get(field)
        if isinstance(value, str) and len(value) <= 64:
            clean[field] = value
    key = hashlib.sha256(json.dumps(identity, separators=(",", ":"), ensure_ascii=True).encode("ascii")).hexdigest()
    return key, clean


def _mining_recovery_bytes(archive):
    return json.dumps(archive, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


# Private sync carries only geometry and personal mining metadata. No local
# IDs, receipt, archive queue, account token, navigation selection or history.
def _personal_mining_entry(kind,row):
    _, checked = _mining_recovery_record(kind,row)
    if kind not in ("deposits","centers"):
        raise ValueError("mining_sync_invalid_kind")
    fields=("systemName","systemAddress","body","signal","latitude","longitude","scopeKey","storage")
    safe={f:checked[f] for f in fields}
    if kind=="deposits":
        notes=re.sub(r"mscout_[A-Za-z0-9_-]{43}","[redacted]",checked.get("notes",""))
        notes=re.sub(r"[\x00-\x1f\x7f]"," ",notes)
        safe.update(commodity=checked["commodity"],rigs=checked["rigs"],notes=notes,planetRadius=checked.get("planetRadius"))
    # Website accepts canonical ID64 strings and bounded clean text only.
    if (not re.fullmatch(r"[1-9][0-9]{0,19}",safe["systemAddress"])
            or any(re.search(r"[\x00-\x1f\x7f]|mscout_[A-Za-z0-9_-]{43}",v) for v in safe.values() if isinstance(v,str))):
        raise ValueError("mining_sync_invalid_row")
    json.dumps(safe,ensure_ascii=False,allow_nan=False).encode("utf-8")
    # Cross-language wire identity: normalized scope, integer signal, ASCII
    # commodity case and exact IEEE-754 coordinate bytes. The HUD separately
    # validates its existing recovery identity before merging.
    import struct
    identity=[kind,safe["scopeKey"],str(safe["signal"])]
    if kind=="deposits":
        identity.extend([re.sub(r"[A-Z]",lambda m:m[0].lower(),safe["commodity"]),
                         struct.pack(">d",safe["latitude"] or 0.0).hex(),
                         struct.pack(">d",safe["longitude"] or 0.0).hex()])
    key=hashlib.sha256(json.dumps(identity,ensure_ascii=False,separators=(",",":")).encode("utf-8")).hexdigest()
    return {"kind":kind,"key":key,"row":safe}


def _personal_mining_response(value,command):
    if (not isinstance(value,dict) or set(value)!={"ok","ownerId","commander","acknowledged","conflicts","rows","nextCursor","more","capacity"}
            or value["ok"] is not True or value["ownerId"]!=command["expectedOwnerId"]
            or not isinstance(value["commander"],str) or value["commander"].casefold()!=command["expectedCommander"].casefold()
            or type(value["more"]) is not bool or type(value["capacity"]) is not bool):
        raise ValueError("mining_sync_invalid_response")
    sent={r["key"] for r in command["rows"]}
    ack,conflicts=value["acknowledged"],value["conflicts"]
    if (not isinstance(ack,list) or not isinstance(conflicts,list) or any(not isinstance(k,str) for k in ack+conflicts)
            or len(set(ack))!=len(ack) or len(set(conflicts))!=len(conflicts) or not set(conflicts)<=set(ack)<=sent
            or value["capacity"]!=(len(ack)<len(sent))):
        raise ValueError("mining_sync_invalid_response")
    rows=value["rows"]
    if not isinstance(rows,list) or len(rows)>12 or (value["more"] and len(rows)!=12):
        raise ValueError("mining_sync_invalid_response")
    imported={"schema":1,"savedAt":datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),
              "deposits":{},"centers":{},"receipts":{}}
    previous=command["cursor"]
    seen=set()
    for entry in rows:
        if (not isinstance(entry,dict) or set(entry)!={"seq","key","kind","row"} or type(entry["seq"]) is not int
                or not previous<entry["seq"]<2**53 or entry["kind"] not in ("deposits","centers")):
            raise ValueError("mining_sync_invalid_response")
        checked=_personal_mining_entry(entry["kind"],entry["row"])
        if checked!={k:entry[k] for k in ("kind","key","row")} or checked["key"] in seen:
            raise ValueError("mining_sync_invalid_response")
        seen.add(checked["key"])
        key,row=_mining_recovery_record(checked["kind"],checked["row"])
        imported[checked["kind"]].setdefault(key,row)
        previous=entry["seq"]
    if type(value["nextCursor"]) is not int or value["nextCursor"]!=previous:
        raise ValueError("mining_sync_invalid_response")
    return imported,ack,conflicts


class MiningRecovery:
    """Durable location-only ledger; previous copy remains recoverable."""
    def __init__(self, state_path):
        self.path = state_path.with_name(state_path.stem + "-mining-recovery.json")
        self.previous = self.path.with_name(state_path.stem + "-mining-recovery.previous.json")
        self.archive = {"schema": 1, "savedAt": None, "deposits": {}, "centers": {}, "receipts": {}}
        self.blocked = False
        self.write_problem = False
        self.repair = False
        self.last_attempt = 0.0
        self.source = None
        self.live = {kind: {} for kind in _MINING_RECOVERY_COLLECTIONS}
        self.invalid = 0
        self._status = {}
        primary = self._read(self.path)
        previous = self._read(self.previous)
        if primary is not None:
            self.archive = primary
            # Previous is an independent recovery copy. Never discard unique
            # records if a primary backup was unexpectedly replaced/rolled back.
            if previous is not None:
                for kind in _MINING_RECOVERY_COLLECTIONS:
                    for key, row in previous[kind].items():
                        if key not in self.archive[kind]:
                            self.archive[kind][key] = row
                            self.repair = True
            else:
                self.repair = True
        elif previous is not None:
            self.archive = previous
            self.repair = True
        elif self.path.exists() or self.previous.exists():
            self.blocked = True
        self._refresh_status()

    @staticmethod
    def decode(raw):
        """Validate the complete location-only export, including every key."""
        if not 0 < len(raw) <= MINING_RECOVERY_LIMIT:
            raise ValueError("mining_import_size_invalid")
        def unique_pairs(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate backup key")
                result[key] = value
            return result
        def invalid_constant(value):
            raise ValueError("nonfinite backup value")
        value = json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=invalid_constant)
        if (not isinstance(value, dict) or set(value) != {"schema","savedAt","deposits","centers","receipts"}
                or type(value["schema"]) is not int or value["schema"] != 1
                or not isinstance(value["savedAt"], str) or not 0 < len(value["savedAt"]) <= 64):
            raise ValueError("invalid backup schema")
        clean = {"schema": 1, "savedAt": value["savedAt"]}
        for kind in _MINING_RECOVERY_COLLECTIONS:
            if not isinstance(value[kind], dict):
                raise ValueError("invalid backup collection")
            clean[kind] = {}
            for key, row in value[kind].items():
                actual, checked = _mining_recovery_record(kind, row)
                if key != actual or row != checked:
                    raise ValueError("invalid backup record")
                clean[kind][key] = checked
        # Also reject malformed Unicode that cannot be saved/exported.
        _mining_recovery_bytes(clean)
        return clean

    @staticmethod
    def _read(path):
        try:
            with path.open("rb") as stream:
                return MiningRecovery.decode(stream.read(MINING_RECOVERY_LIMIT + 1))
        except (OSError, ValueError, TypeError, OverflowError, RecursionError):
            return None

    @staticmethod
    def _write(path, raw):
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + "." + secrets.token_hex(8) + ".tmp")
        try:
            with temporary.open("xb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(path)
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass

    def _refresh_status(self):
        missing = {kind: len(self.archive[kind].keys() - self.live[kind].keys())
                   for kind in ("deposits", "centers")}
        # A revision fences a restore confirmation against new live locations
        # or a newer backup. No personal coordinate rows in the polling payload.
        token = hashlib.sha256(_mining_recovery_bytes({
            "archive": self.archive, "live": {kind: sorted(self.live[kind]) for kind in ("deposits", "centers")}
        })).hexdigest()
        systems = sorted({row["systemName"] for kind in ("deposits", "centers")
                          for key, row in self.archive[kind].items() if key not in self.live[kind]}, key=str.casefold)
        self._status = {"state": "review" if self.blocked or self.write_problem or self.invalid else
                                  "protected" if self.archive["savedAt"] else "empty",
                        "available": bool(self.archive["savedAt"]), "revision": token,
                        "lastSavedAt": self.archive["savedAt"], "invalidRows": self.invalid,
                        "problem": "unreadable" if self.blocked else "write_failed" if self.write_problem else
                                   "invalid_rows" if self.invalid else "",
                        "deposits": len(self.archive["deposits"]), "centers": len(self.archive["centers"]),
                        "receipts": len(self.archive["receipts"]),
                        "recoverableDeposits": missing["deposits"], "recoverableCenters": missing["centers"],
                        "recoverableSystems": systems[:8], "moreSystems": max(0, len(systems)-8)}
    def status(self):
        return dict(self._status)

    def capture(self, data):
        """Call after durable state save or on startup. Empty state never prunes."""
        source = {kind: data.get(collection, []) for kind, collection in _MINING_RECOVERY_COLLECTIONS.items()}
        now = time.monotonic()
        if source == self.source and not self.repair and not self.write_problem:
            return
        if source == self.source and self.write_problem and now - self.last_attempt < 15:
            return
        self.last_attempt = now
        # A deep copy only when mining fields change; ordinary HUD state writes
        # do not serialize or write the recovery archive again.
        import copy
        self.source = copy.deepcopy(source)
        invalid = 0
        live = {kind: {} for kind in _MINING_RECOVERY_COLLECTIONS}
        for kind, rows in source.items():
            if not isinstance(rows, list):
                invalid += 1
                continue
            for row in rows:
                try:
                    key, checked = _mining_recovery_record(kind, row)
                    live[kind][key] = checked
                except (ValueError, TypeError, OverflowError, RecursionError):
                    invalid += 1
        self.live, self.invalid = live, invalid
        if self.blocked:
            self._refresh_status()
            return
        updated = {**self.archive, **{kind: {**self.archive[kind]} for kind in _MINING_RECOVERY_COLLECTIONS}}
        for kind, rows in live.items():
            for key, row in rows.items():
                old = updated[kind].get(key)
                # A restored/rolled-back copy may not include a later receipt.
                # Preserve the previous acknowledgement without re-arming it.
                if old and kind == "centers" and old.get("updatedAt", "") > row.get("updatedAt", ""):
                    continue  # An older restored state cannot replace a newer saved center.
                same_point = old and all(old.get(field) == row.get(field) for field in ("latitude", "longitude"))
                if same_point and old.get("sharedStatus") and (
                        not row.get("sharedStatus")
                        or old.get("sharedAcknowledgedAt", "") > row.get("sharedAcknowledgedAt", "")):
                    row = {**row, **{field: old[field] for field in
                        ("sharedStatus","sharedId","sharedReportId","sharedAcknowledgedAt","archiveSyncState") if field in old}}
                updated[kind][key] = row
        if updated == self.archive and not self.repair:
            self.write_problem = False
            self._refresh_status()
            return
        updated["savedAt"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        try:
            raw = _mining_recovery_bytes(updated)
            if len(raw) > MINING_RECOVERY_LIMIT:
                raise OSError("mining recovery capacity exceeded")
            # Preserve a validated pre-change copy, or two copies at first save.
            # Keep malformed files for manual inspection rather than erasing.
            for path in (self.path, self.previous):
                if path.exists() and self._read(path) is None:
                    quarantine = path.with_name(path.name + ".damaged-" + secrets.token_hex(8))
                    path.replace(quarantine)
            self._write(self.previous, _mining_recovery_bytes(self.archive) if self.archive["savedAt"] else raw)
            self._write(self.path, raw)
            self.archive, self.repair, self.write_problem = updated, False, False
        except (OSError, ValueError, TypeError, OverflowError, RecursionError):
            self.write_problem = True
        self._refresh_status()

    def missing(self, revision):
        if not isinstance(revision, str) or revision != self._status["revision"]:
            raise ValueError("mining_recovery_changed_refresh")
        if self.blocked or not self.archive["savedAt"]:
            raise ValueError("mining_recovery_unavailable")
        return {kind: [dict(row) for key, row in self.archive[kind].items() if key not in self.live[kind]]
                for kind in ("deposits", "centers")}

    def export(self):
        if self.blocked or not self.archive["savedAt"]:
            raise ValueError("mining_recovery_unavailable")
        return _mining_recovery_bytes(self.archive)


class HudStateError(OSError):
    """A previously saved state is unavailable; never start writers on defaults."""
    def __init__(self, path, reason, revision=None):
        self.path, self.reason, self.revision = Path(path), reason, revision
        super().__init__(f"HUD saved state {reason}. No reset performed: {self.path}")


def _state_revision(path):
    try:
        st = path.stat()
        return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns
    except FileNotFoundError:
        return None


def _state_atomic_write(path, raw, *, expected=None, check=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="."+path.name+"-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        if check and _state_revision(path) != expected:
            raise HudStateError(path, "changed while HUD was running")
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def _normalized_target_director_settings(raw):
    raw = raw if isinstance(raw, dict) else {}
    return {"mode": raw.get("mode") if raw.get("mode") in ("combined","cartography","biology") else "combined",
            "mappingCount": raw["mappingCount"] if type(raw.get("mappingCount")) is int and 1<=raw["mappingCount"]<=5 else 3,
            "bioCount": raw["bioCount"] if type(raw.get("bioCount")) is int and 1<=raw["bioCount"]<=5 else 3,
            "bioSort": raw.get("bioSort") if raw.get("bioSort") in ("value","signals","distance") else "value",
            "showCompleted": raw.get("showCompleted") is True}


_STATE_PREFERENCE_KEYS = ("profile","layout","voice","voiceProfiles","notes","missionSystem",
                          "discoveryLogLimit","targetDirectorSettings","miningCompassMode")


def _state_preferences(data):
    # Deliberately excludes device authorization, telemetry/cursors, routes,
    # delivery/report queues, mining records and personal sync consent.
    profile = data.get("profile")
    notes = data.get("notes")
    mission = data.get("missionSystem")
    voices = data.get("voiceProfiles")
    voices = voices if isinstance(voices,dict) else {}
    limit = str(data.get("discoveryLogLimit") or "10")
    compass = data.get("miningCompassMode")
    return {"profile": profile if profile in VALID_PROFILES else "combat",
            "layout": normalized_layout(data.get("layout")),
            "voice": normalized_voice_settings(data.get("voice")),
            "voiceProfiles": {key:normalized_voice_settings(value) for key,value in voices.items()
                              if isinstance(key,str) and 0<len(key)<=110 and isinstance(value,dict)},
            "notes": notes if isinstance(notes, str) else "",
            "missionSystem": mission if isinstance(mission, str) else "all",
            "discoveryLogLimit": limit if limit in ("5","10","15","all") else "10",
            "targetDirectorSettings": _normalized_target_director_settings(data.get("targetDirectorSettings")),
            "miningCompassMode": compass if compass in ("automatic","always") else "automatic"}


class LocalStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.preferences_path = self.path.with_name(self.path.stem + "-preferences-recovery.json")
        self.storage_problem = ""
        self._saved_preferences = None
        self._saved_preferences_input = None
        self.lock = threading.RLock()
        self.data: dict[str, Any] = {"profile": "combat", "sites": {}, "activeSite": None, "activeMiningLocationSignal": None, "activeMiningSiteId": None, "miningCenters": [], "deposits": [], "bounty": {"unclaimed": 0}, "eventCursor": {"sessionId": "", "seq": 0}, "layout": default_layout(), "notes": "", "missionSystem": "all", "controllerAuth": {"tokenHashes": []}, "voice": default_voice_settings(), "voiceSchedule": []}
        self.load()
        try:
            self.data["layout"] = normalized_layout(self.data.get("layout"))
            self.data["voice"] = normalized_voice_settings(self.data.get("voice"))
        except (ValueError, TypeError, OverflowError, RecursionError) as exc:
            raise HudStateError(self.path, "damaged", self._revision) from exc
        self.mining_recovery = MiningRecovery(self.path)
        self.mining_recovery.capture(self.data)
        auth = self.data.get("controllerAuth")
        hashes = auth.get("tokenHashes") if isinstance(auth, dict) else []
        hashes = hashes if isinstance(hashes, list) else []
        self.data["controllerAuth"] = {
            "tokenHashes": [
                value.lower() for value in hashes
                if isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value)
            ][-MAX_TRUSTED_CONTROLLER_TOKENS:]
        }

        if self._revision is not None:
            self._backup_preferences()

    def load(self) -> None:
        try:
            revision = _state_revision(self.path)
            if revision is None:
                # A missing file with evidence of a previous installation is
                # not a fresh installation. Never silently discard its state.
                evidence = (self.preferences_path, self.path.with_suffix(".tmp"),
                            self.path.with_name(self.path.stem+"-mining-recovery.json"),
                            self.path.with_name(self.path.stem+"-mining-recovery.previous.json"))
                if any(_state_revision(p) is not None for p in evidence) or any(
                        self.path.parent.glob("."+self.path.name+"-*.tmp")):
                    raise HudStateError(self.path, "missing", None)
                self._revision = None
                return
            raw = self.path.read_bytes()
            if _state_revision(self.path) != revision:
                raise HudStateError(self.path, "changed during load")
        except HudStateError:
            raise
        except OSError as exc:
            raise HudStateError(self.path, "unreadable") from exc
        try:
            def unique_pairs(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError("duplicate state key")
                    result[key] = value
                return result
            value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs)
            if (not isinstance(value, dict)
                    or any(key in value and not isinstance(value[key], dict)
                           for key in ("layout","voice","controllerAuth","eventCursor","bounty"))
                    or any(key in value and not isinstance(value[key], list)
                           for key in ("localMiningDeposits","localMiningCenters","deposits","miningCenters","voiceSchedule"))):
                raise ValueError("invalid state container")
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise HudStateError(self.path, "damaged", revision) from exc
        self._revision = revision
        self.data.update(value)

    def _backup_preferences(self):
        # Compare only the small allowlisted projection, not the growing
        # event/mining ledger. Do not write a second file on every event.
        try:
            observed = {key:self.data.get(key) for key in _STATE_PREFERENCE_KEYS}
            if observed == self._saved_preferences_input:
                self.storage_problem = ""
                return
            prefs = _state_preferences(observed)
            if prefs != self._saved_preferences:
                raw = json.dumps({"schema":1,"preferences":prefs}, ensure_ascii=False,
                                 allow_nan=False, indent=2).encode("utf-8")
                _state_atomic_write(self.preferences_path, raw)
                self._saved_preferences = prefs
            self._saved_preferences_input = copy.deepcopy(observed)
            self.storage_problem = ""
        except (OSError, ValueError, TypeError, OverflowError, RecursionError):
            # The primary commit succeeded. Do not claim it failed or roll
            # back in memory. The next successful save retries this backup.
            self.storage_problem = "Preferences recovery backup unavailable"

    @classmethod
    def recovery_preferences(cls, error):
        if error.reason not in ("missing", "damaged"):
            raise error
        path = error.path.with_name(error.path.stem+"-preferences-recovery.json")
        value = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(value, dict) or set(value) != {"schema","preferences"}
                or type(value["schema"]) is not int or value["schema"] != 1
                or not isinstance(value["preferences"], dict)
                or set(value["preferences"]) != set(_STATE_PREFERENCE_KEYS)):
            raise ValueError("Invalid local preferences recovery copy")
        clean = _state_preferences(value["preferences"])
        if clean != value["preferences"]:
            raise ValueError("Invalid local preferences recovery copy")
        return clean

    @classmethod
    def recover_preferences(cls, error):
        """Local desktop-confirmed recovery only; no prior authority restored."""
        clean = cls.recovery_preferences(error)
        path = error.path
        if _state_revision(path) != error.revision:
            raise HudStateError(path, "changed before recovery")
        if error.revision is not None:
            raw = path.read_bytes()
            if _state_revision(path) != error.revision:
                raise HudStateError(path, "changed before recovery")
            # Keep exact damaged bytes, including unknown fields, in the
            # same private folder before writing any replacement state.
            retained = path.with_name(path.name+".damaged-"+secrets.token_hex(8))
            _state_atomic_write(retained, raw)
        clean["controllerAuth"] = {"tokenHashes":[]}
        clean["voiceSchedule"] = []
        # Recovery is not a new installation. Do not let the Advanced HUD
        # re-import obsolete stable voice profiles after an explicit repair.
        clean["advancedVoiceImportV1"] = True
        _state_atomic_write(path, json.dumps(clean, ensure_ascii=False, allow_nan=False,
                                             indent=2).encode("utf-8"),
                            expected=error.revision, check=True)
        return cls(path)

    def save(self) -> None:
        with self.lock:
            try:
                raw = json.dumps(self.data, ensure_ascii=False, indent=2).encode("utf-8")
                _state_atomic_write(self.path, raw, expected=self._revision, check=True)
            except OSError:
                self.storage_problem = "HUD state not saved; check storage or restart HUD"
                raise
            try:
                self._revision = _state_revision(self.path)
                if self._revision is None:
                    raise OSError("saved state unavailable")
            except OSError:
                # Activation has committed. Block further replacement until
                # a fresh load verifies the file rather than reporting a false
                # pre-commit failure to the event/permission caller.
                self._revision = ("unverified",)
                self.storage_problem = "HUD state committed; restart HUD to verify storage"
                return
            self._backup_preferences()
            self.mining_recovery.capture(self.data)

    def personal_mining_config(self):
        cfg=self.data.get("personalMiningSync")
        if (not isinstance(cfg,dict) or cfg.get("schema")!=1 or type(cfg.get("enabled")) is not bool
                or not isinstance(cfg.get("ownerId"),str) or not cfg["ownerId"]
                or not isinstance(cfg.get("commander"),str) or not cfg["commander"]
                or not isinstance(cfg.get("epoch"),str) or not re.fullmatch(r"[a-f0-9]{32}",cfg["epoch"])
                or type(cfg.get("cursor")) is not int or not 0<=cfg["cursor"]<2**53
                or not isinstance(cfg.get("pending"),dict) or not isinstance(cfg.get("conflicts"),list)):
            return None
        return cfg

    def set_personal_mining_config(self,cfg):
        before=self.data.get("personalMiningSync")
        self.data["personalMiningSync"]=cfg
        try:
            self.save()
        except (OSError,ValueError,TypeError,OverflowError):
            if before is None:
                self.data.pop("personalMiningSync",None)
            else:
                self.data["personalMiningSync"]=before
            raise

    def personal_mining_status(self):
        with self.lock:
            cfg=self.personal_mining_config()
            if not cfg:
                return {"enabled":False,"state":"review" if "personalMiningSync" in self.data else "off","commander":"","pending":0,"conflicts":0,"lastSuccessAt":None,"problem":"invalid_local_sync_config" if "personalMiningSync" in self.data else ""}
            return {"enabled":cfg["enabled"],"state":"off" if not cfg["enabled"] else
                    "review" if cfg.get("capacity") or cfg["conflicts"] else "syncing" if cfg["pending"] or cfg.get("more") or not cfg.get("lastSuccessAt") else "connected",
                    "commander":cfg["commander"],"allSystemsConsent":cfg.get("allSystemsConsent") is True,"pending":len(cfg["pending"]),"conflicts":len(cfg["conflicts"]),
                    "lastSuccessAt":cfg.get("lastSuccessAt"),"problem":"storage_capacity" if cfg.get("capacity") else ""}

    def stage_personal_mining(self,kind,row,commander):
        # Called only in the same durable save as a newly captured location.
        # Restores/imports and any other commander's capture do not opt in.
        cfg=self.personal_mining_config()
        if (not cfg or not cfg["enabled"] or not isinstance(row,dict)
                or (cfg.get("allSystemsConsent") is not True and row.get("systemAddress")==TEN16_ID64)
                or not isinstance(commander,str) or commander.casefold()!=cfg["commander"].casefold()):
            return
        try:
            entry=_personal_mining_entry(kind,row)
        except (ValueError,TypeError,OverflowError,RecursionError):
            return
        pending=dict(cfg["pending"])
        pending.setdefault(entry["key"],entry)
        self.data["personalMiningSync"]={**cfg,"pending":pending}

    def mining_recovery_status(self):
        with self.lock:
            return self.mining_recovery.status()

    def mining_recovery_export(self):
        with self.lock:
            return self.mining_recovery.export()

    def restore_mining_recovery(self, revision):
        """Merge missing locations locally. No network, selection or report queue."""
        with self.lock:
            self.mining_recovery.capture(self.data)
            return self._merge_mining_locations(self.mining_recovery.missing(revision))

    def _import_mining_plan(self, imported, raw_digest):
        """Inspect under the state lock; a preview never saves or changes live data."""
        recovery = self.mining_recovery
        if recovery.blocked:
            raise ValueError("mining_import_backup_unreadable")
        live = {}
        for kind in ("deposits", "centers"):
            rows = self.data.get(_MINING_RECOVERY_COLLECTIONS[kind], [])
            if not isinstance(rows, list):
                raise ValueError("mining_recovery_live_data_invalid")
            live[kind] = {}
            for row in rows:
                try:
                    key, clean = _mining_recovery_record(kind, row)
                except (ValueError, TypeError, OverflowError, RecursionError):
                    raise ValueError("mining_recovery_live_data_invalid") from None
                live[kind][key] = clean
        missing = {"deposits": [], "centers": []}
        already = {"deposits": 0, "centers": 0}
        backup_only = {"deposits": 0, "centers": 0}
        conflicting_centers = 0
        # Do not replace destination records or its independent recovery copy.
        combined = {**recovery.archive, **{kind: {**recovery.archive[kind]}
                                           for kind in _MINING_RECOVERY_COLLECTIONS}}
        combined["savedAt"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        for kind in missing:
            for key, row in live[kind].items():
                combined[kind].setdefault(key, row)
            for key, row in imported[kind].items():
                prior = live[kind].get(key) or recovery.archive[kind].get(key)
                if prior is not None:
                    already[kind] += 1
                    if key not in live[kind]:
                        backup_only[kind] += 1
                    if kind == "centers" and any(row[f] != prior[f] for f in ("latitude", "longitude")):
                        conflicting_centers += 1
                    continue
                # Foreign receipts have no locally verified owner or signature.
                # Import the position and notes, not remote confirmation or a
                # prior queue/permission. Imported rows cannot auto-publish.
                safe = {field: value for field, value in row.items() if field not in
                        ("sharedStatus", "sharedId", "sharedReportId", "sharedAcknowledgedAt", "archiveSyncState")}
                if kind == "deposits":
                    safe["archiveSyncState"] = "uncertain"
                missing[kind].append(safe)
                combined[kind][key] = safe
        if len(_mining_recovery_bytes(combined)) > MINING_RECOVERY_LIMIT:
            raise ValueError("mining_import_backup_capacity")
        # Bind the exact uploaded bytes and current destination, not a browser
        # supplied list or counts. A changed local set requires a fresh preview.
        revision = hashlib.sha256(_mining_recovery_bytes({
            "file": raw_digest, "backup": recovery.status()["revision"],
            "live": live,
        })).hexdigest()
        plan = {"ok": True, "revision": revision, "sourceSavedAt": imported["savedAt"],
                "addDeposits": len(missing["deposits"]), "addCenters": len(missing["centers"]),
                "existingDeposits": already["deposits"], "existingCenters": already["centers"],
                "backupOnlyDeposits": backup_only["deposits"], "backupOnlyCenters": backup_only["centers"],
                "conflictingCenters": conflicting_centers, "ignoredReceipts": len(imported["receipts"])}
        return plan, missing

    def import_mining_recovery(self, raw, *, revision=None, apply=False):
        """A stateless preview/merge; no retained upload, credentials or cloud mutation."""
        try:
            imported = MiningRecovery.decode(raw)
        except (ValueError, TypeError, OverflowError, RecursionError):
            raise ValueError("mining_import_invalid_backup") from None
        digest = hashlib.sha256(raw).hexdigest()
        with self.lock:
            plan, missing = self._import_mining_plan(imported, digest)
            if not apply:
                return plan
            if (not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{64}", revision)
                    or not secrets.compare_digest(revision, plan["revision"])):
                raise ValueError("mining_import_changed_preview_again")
            result = self._merge_mining_locations(missing)
            return {**result, **{"importedDeposits": result["restoredDeposits"],
                                  "importedCenters": result["restoredCenters"],
                                  "existingDeposits": plan["existingDeposits"],
                                  "existingCenters": plan["existingCenters"],
                                  "ignoredReceipts": plan["ignoredReceipts"]}}

    def _merge_mining_locations(self, missing):
        """Lock-owned merge of already validated missing records."""
        keys = ("localMiningDeposits", "localMiningCenters", "nextLocalMiningId")
        original = {k: self.data[k] for k in keys if k in self.data}
        rows = {kind: self.data.get(_MINING_RECOVERY_COLLECTIONS[kind], []) for kind in missing}
        if any(not isinstance(value, list) for value in rows.values()):
            raise ValueError("mining_recovery_live_data_invalid")
        reservations = [row.get("id") for value in rows.values() for row in value if isinstance(row, dict)]
        reservations.extend([self.data.get("activeSite"), self.data.get("activeMiningSiteId")])
        selections = self.data.get("localMiningSelections")
        if isinstance(selections, dict):
            reservations.extend(row.get("siteId") for row in selections.values() if isinstance(row, dict))
        pending = self.data.get("miningBrowserPendingNavigation")
        if isinstance(pending, dict):
            reservations.extend(row.get("id") for row in (pending.get("center"), pending.get("deposit")) if isinstance(row, dict))
        ids = {int(value) for value in reservations if str(value).isdigit()}
        if not any(missing.values()):
            return {"ok": True, "restoredDeposits": 0, "restoredCenters": 0,
                    "miningRecovery": self.mining_recovery.status()}
        try:
            counter = max(1000000000, int(self.data.get("nextLocalMiningId") or 0), max(ids, default=0) + 1)
        except (ValueError, TypeError, OverflowError):
            counter = max(1000000000, max(ids, default=0) + 1)
        at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        for kind, additions in missing.items():
            merged = list(rows[kind])
            for row in additions:
                row["id"] = counter
                counter += 1
                row["recoveredAt"] = at
                # A missing state file cannot prove that a previously
                # queued/sending/manual report was never accepted. Keep
                # recovered rows available for navigation only until review.
                if kind == "deposits":
                    row["archiveSyncState"] = "acknowledged" if row.get("sharedStatus") else "uncertain"
                else:
                    row["recoveredVerifyArchive"] = not bool(row.get("sharedStatus"))
                merged.append(row)
            self.data[_MINING_RECOVERY_COLLECTIONS[kind]] = merged
        if any(missing.values()):
            self.data["nextLocalMiningId"] = counter
            try:
                self.save()
            except OSError:
                for key in keys:
                    if key in original:
                        self.data[key] = original[key]
                    else:
                        self.data.pop(key, None)
                raise
        return {"ok": True, "restoredDeposits": len(missing["deposits"]),
                "restoredCenters": len(missing["centers"]), "miningRecovery": self.mining_recovery.status()}

@dataclass
class ScoutSnapshot:
    data: dict[str, Any]
    connected: bool = False
    error: str = ""



# No diagnostics polling of providers. Retain only the last outcome and success
# time of each existing request type, never the URL, body or exception text.
_provider_lock = threading.Lock()
_provider_health = {}
PROVIDERS = ("Spansh", "EDData", "Raven", "EliteHub Vault")


def failure_kind(exc):
    code = getattr(exc, "code", None)
    reason = getattr(exc, "reason", exc)
    if code in (401, 403):
        return "authentication failed"
    if code == 429:
        return "rate limited"
    if isinstance(reason, (TimeoutError, socket.timeout)) or code in (408, 504):
        return "timeout"
    if isinstance(reason, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(reason):
        return "TLS validation failed"
    if isinstance(reason, socket.gaierror):
        return "DNS failure"
    if isinstance(reason, (ValueError, TypeError)):
        return "invalid response"
    return "unavailable"


def note_provider(provider, exc=None):
    with _provider_lock:
        now = time.time()
        last = _provider_health.get(provider, {}).get("last")
        _provider_health[provider] = {"name": provider, "state": failure_kind(exc) if exc else "connected",
                                     "attempt": now, "last": last if exc else now}


def local_intelligence(action, value=None, *, standalone=False):
    """Direct loopback only. Never follow a redirect, use a proxy or return a secret."""
    root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share")
    root = root / "MongrelScoutStandaloneDev" / "intelligence-live" if standalone else root / "MongrelScout"
    conn = http.client.HTTPConnection("127.0.0.1", 43857, timeout=2)
    try:
        with (root / "intelligence.key").open("rb") as stream:
            key = stream.read(65)
        if not re.fullmatch(b"[0-9a-f]{64}", key):
            return {"error": "not configured"}
        data = json.dumps({"action": action, "value": value}, allow_nan=False, separators=(",", ":")).encode()
        if len(data) > 2200000:
            return {"error": "large report"}
        conn.request("POST", "/v1/intelligence", body=data,
                     headers={"Content-Type": "application/json", "X-Mongrel-Intelligence": key.decode()})
        response = conn.getresponse()
        if response.status != 200:
            return {"error": {403: "authentication failed", 404: "incompatible", 409: "disabled"}.get(
                response.status, "unavailable")}
        result = json.loads(response.read(3 * 1024 * 1024))
        if isinstance(result, dict) and result.get("ok") is True:
            return {"ok": True, "result": result.get("result")}
        return {"error": "invalid response"}
    except FileNotFoundError:
        return {"error": "not configured"}
    except (OSError, ValueError, TypeError, RecursionError, http.client.HTTPException) as exc:
        return {"error": failure_kind(exc)}
    finally:
        conn.close()


def standalone_source(state):
    return state.get("source")=="standalone-scout-hud-compatibility"

def intelligence_compatible(state,minimum):
    if standalone_source(state):
        return "localIntelligence" in (state.get("supportedCapabilities") or [])
    return version_tuple(state.get("pluginVersion"))>=minimum

def intelligence_for(state,action,value=None):
    if standalone_source(state):
        return local_intelligence(action,value,standalone=True)
    return local_intelligence(action,value)

def stored_directory(address, name, state=None):
    saved = intelligence_for(state or {},"recall", {"address": address, "name": name}).get("result")
    data = saved.get("data") if isinstance(saved, dict) else None
    if (not isinstance(data, dict) or str(data.get("address")) != address
            or str(data.get("name")).casefold() != name.casefold()
            or not isinstance(saved.get("fetchedAt"), (float, int))):
        return {}
    return saved



def activity_snapshot(app, body):
    if not isinstance(body,dict) or set(body)-{"category","query"}:
        raise ValueError("invalid_activity_filter")
    category, query = body.get("category","all"),body.get("query","")
    if (category not in ("all","travel","trade","mining","combat","missions","exploration")
            or not isinstance(query,str) or len(query)>80):
        raise ValueError("invalid_activity_filter")
    with app.lock:
        connected, scout = app.snapshot.connected, dict(app.snapshot.data)
    if not connected:
        return {"ok":True,"problem":"disconnected"}
    if not intelligence_compatible(scout,(1,14,21)):
        return {"ok":True,"problem":"disabled" if standalone_source(scout) else "incompatible"}
    answer = intelligence_for(scout,"activity",{"category":category,"query":query})
    data = answer.get("result")
    if not isinstance(data,dict) or data.get("disabled"):
        return {"ok":True,"problem":"disabled" if isinstance(data,dict) and data.get("disabled") else answer.get("error") or "unavailable"}
    if not isinstance(data.get("rows"),list) or len(data["rows"])>50:
        return {"ok":True,"problem":"invalid response"}
    return {"ok":True,"activity":data}


def connection_health(app, scout, connected, now):
    """Passive health projection; timestamps are observations, not service SLAs."""
    def epoch(value):
        dt = display_service_time(value)
        return dt.timestamp() if dt else None
    def row(name,state,last=None,attempt=None,detail=None):
        return {"name":name,"state":state,"last":last,"attempt":attempt,"detail":detail}
    def status(value):
        return value if isinstance(value,dict) else {}
    def observed(name, report, stamp, retained=False, success_limit=300):
        attempt = epoch(report.get("updatedAt"))
        if not connected:
            return row(name,"unknown",stamp,attempt,"Scout bridge unavailable; upstream not verified")
        if report.get("ok") is True:
            return row(name,"connected" if attempt is not None and 0<=now-attempt<=success_limit else "last known",stamp,attempt)
        if not attempt:
            return row(name,"unknown",stamp,None,"No completed check")
        code = safe_error_code(report.get("errorCode")) or safe_error_code(report.get("error"))
        http = report.get("upstreamStatus")
        label = "authentication failed" if http in (401,403) else "rate limited" if http==429 else "timeout" if http in (408,504) else "unavailable"
        if not 0<=now-attempt<=success_limit:
            label = "last known failure"
        detail = ("HTTP "+str(http) if type(http) is int and 100<=http<=599 else "")
        if code and code not in ("not_started",):
            detail += (" · " if detail else "")+code
        if retained:
            detail += (" · " if detail else "")+"Historical data retained"
        return row(name,label,stamp,attempt,detail or None)

    feed, report = status(scout.get("siteFeed")),status(scout.get("siteFeedStatus"))
    saved = status(scout.get("savedSquadron"))
    feed_time = epoch(feed.get("generatedAt")) or epoch(saved.get("generatedAt"))
    result = [observed("Squadron website feed",report,feed_time,bool(feed or saved),900)]
    cf = safe_error_code(report.get("errorCode")) or safe_error_code(report.get("error"))
    checked = epoch(report.get("updatedAt"))
    if connected and cf in ("1101","1102","cloudflare_1101","cloudflare_1102") and checked:
        result.append(row("Cloudflare upstream", "unavailable" if 0<=now-checked<=900 else "last known failure",
                          None,checked,"Website request reported "+cf+"; not a global outage check"))
    else:
        result.append(row("Cloudflare upstream","unknown",None,None,"No separate probe; website errors only"))
    with app.mining_lock:
        mining = dict(app.mining_status)
    for key,label in (("deposits","Shared mining deposits"),("centers","Shared mining centers")):
        data = dict(status(mining.get(key+"Diagnostics")))
        data.update(ok=mining.get(key+"Ok"),updatedAt=mining.get(key+"CheckedAt",mining.get("updatedAt")))
        # The report time is the attempt, not the last successful record time.
        stamp = epoch(data.get("updatedAt")) if data["ok"] is True else None
        retained = key=="centers" and mining.get("centersSource")=="cache"
        result.append(observed(label,data,stamp,retained,300))
    with app.sourcing_lock:
        job = dict(app.sourcing_job)
    stamp = epoch(job.get("completedAt"))
    if job.get("status")=="running":
        result.append(row("Spansh market sourcing","checking",None,None,"Existing search in progress"))
    elif stamp:
        failed = bool(job.get("failedQueries")) or job.get("status")=="failed"
        label = ("last known failure" if failed else "last known") if not 0<=now-stamp<=300 else ("partial or failed" if failed else "last known")
        result.append(row("Spansh market sourcing",label,None,stamp,
                          "Last search included failed queries" if failed else "Last search completed; may use cached results"))
    else:
        result.append(row("Spansh market sourcing","unknown",None,None,"No completed search recorded"))
    result.append(row("Spansh route planning","unknown",None,None,"No independent route-provider observation; see Route Director"))
    return result


def intelligence_snapshot(app, action):
    if action not in ("status", "incremental", "full", "cancel", "export"):
        raise ValueError("invalid_intelligence_action")
    with app.lock:
        connected = app.snapshot.connected
        scout = app.snapshot.data
        last = getattr(app, "last_scout_success", None)
    version = scout.get("pluginVersion")
    transport = ""
    if not connected:
        transport = "disconnected"
    elif not intelligence_compatible(scout,(1,14,18)):
        transport = "disabled" if standalone_source(scout) else "incompatible"
    if not transport and action != "status":
        outcome = intelligence_for(scout,action, APP_VERSION if action == "export" else None)
        transport = outcome.get("error")
    answer = {} if transport else intelligence_for(scout,"status")
    transport = transport or answer.get("error")
    stats = answer.get("result") or {}
    if not isinstance(stats, dict):
        stats, transport = {}, "invalid response"
    now = time.time()

    def health(name, state, stamp=None, detail=None):
        return {"name": name, "state": state, "last": stamp, "detail": detail}

    def epoch(value):
        dt = display_service_time(value)
        return dt.timestamp() if dt else None

    stamp = epoch(scout.get("updatedAt")) or epoch((scout.get("status") or {}).get("timestamp"))
    edmc = "unknown" if not connected or stamp is None else "stale" if now - stamp > 300 else "connected"
    raven = scout.get("colonization") or {}
    adapter = ("unknown" if not connected or "enabled" not in raven else
               "disabled" if not raven["enabled"] else "stale" if raven.get("stale") else
               "unavailable" if raven.get("error") else "connected" if raven.get("connected") else "unknown")
    adapter_note = None
    if adapter in {"unavailable", "stale"}:
        # The adapter may have retained a previous snapshot. Forward only
        # recognized error classes, never its message, URL or credentials.
        message = str(raven.get("error", ""))
        for pattern, label in (("HTTP 401", "authentication failed"), ("HTTP 403", "authentication failed"),
                               ("HTTP 429", "rate limited"), ("HTTP 504", "timeout"),
                               ("Network or TLS", "network or TLS failure"), ("invalid project", "invalid response")):
            if pattern in message:
                adapter_note = "Cached totals retained" if adapter == "stale" else None
                adapter = label
                break
    disk = transport or ("unavailable" if not stats.get("ready") or stats.get("error") else
                         "recovered" if stats.get("recovered") else "connected")
    scan = stats.get("scan") or {}
    rows = [
        health("Scout journal" if standalone_source(scout) else "EDMC journal", edmc, stamp),
        health("Scout", transport if transport in ("incompatible", "disconnected") else "connected", last, version),
        health("HUD", "connected", now, APP_VERSION),
        health("iPad controller", "connected", now, "Paired request"),
        health("Local storage", disk, now if stats.get("ready") else None),
        health("Evidence", transport or ("disabled" if not stats.get("enabled") else
               "interrupted" if stats.get("dropped") or disk == "unavailable" else "connected"), epoch(stats.get("lastLive"))),
        health("Journal scan", transport or ("disabled" if not stats.get("enabled") else scan.get("state", "unknown")),
               (stats.get("sources") or {}).get("history")),
        health("Raven adapter", adapter, epoch(raven.get("updatedAt")), adapter_note),
    ]
    with _provider_lock:
        for provider in PROVIDERS:
            row = dict(_provider_health.get(provider) or health(provider, "unknown"))
            if row.get("attempt") and now - row["attempt"] > 300:
                row["state"] = "last known" if row["state"]=="connected" else "last known failure"
            rows.append(row)
    rows.extend(connection_health(app, scout, connected, now))
    # Commodity sourcing in this release uses Spansh. Never probe a dormant service.
    rows.append(health("Ardent Insight", "not configured", detail="This HUD uses Spansh for sourcing."))
    return {"ok": True, "health": rows, "store": stats, "problem": transport, "action": action}


# Read-only sourcing uses the existing direct Spansh station query.
SPANSH_STATION_SEARCH = "https://spansh.co.uk/api/stations/search"
# The station search and field schema are also used by SRVSurvey and COVAS:NEXT.
SPANSH_STATION_TYPES = (
    "Asteroid base", "Coriolis Starport", "Dockable Planet Station",
    "Dodec Starport", "Mega ship", "Ocellus Starport", "Orbis Starport",
    "Outpost", "Planetary Outpost", "Planetary Port", "Settlement",
    "Surface Settlement",
)
SOURCING_TTL = 300
SOURCING_MAX_MATERIALS = 40

# Typed trader lookup, independent from commodity markets and the HUD frame.
TRADER_TYPES = ("Raw", "Manufactured", "Encoded")
TRADER_RADII = (25, 50, 100, 250, 500)
TRADER_TTL = 300

def material_trader_origin(state):
    system = state.get("system") or {}
    session, commander = state.get("sessionId"), state.get("commander")
    address = str(system.get("address") or "")
    if (not standalone_source(state) or not isinstance(session, str) or not session
            or not isinstance(commander, str) or not commander
            or not re.fullmatch(r"[1-9][0-9]{0,19}", address)):
        raise ValueError("trader_origin_unavailable")
    return (session, commander, address, _validate_clipboard_system_name(system.get("name")))

def material_trader_payload(origin, kind, radius, pad):
    if kind not in TRADER_TYPES or type(radius) is not int or radius not in TRADER_RADII or pad not in ("any", "large"):
        raise ValueError("invalid_trader_filters")
    filters = {"type": {"value": list(SPANSH_STATION_TYPES)},
               "material_trader": {"value": [kind]},
               "distance": {"min": "0", "max": str(radius)}}
    if pad == "large":
        filters["has_large_pad"] = {"value": True}
    return {"reference_system": origin[3], "filters": filters,
            "sort": [{"distance": {"direction": "asc"}}], "size": 100, "page": 0}

def normalize_material_traders(data, kind, radius, pad):
    if not isinstance(data, dict) or not isinstance(data.get("results"), list) or len(data["results"]) > 100:
        raise ValueError("unexpected_trader_response")
    rows = {}
    rejected = 0
    for station in data["results"]:
        if not isinstance(station, dict):
            rejected += 1
            continue
        # The API's material_trader filter is typed. If the returned station
        # also reports a conflicting type, never present it as a match.
        typed = station.get("material_trader")
        if typed is not None and typed != kind:
            rejected += 1
            continue
        name, system = display_text(station.get("name")), display_text(station.get("system_name"))
        mid = str(station.get("market_id") or "")
        distance = display_number(station.get("distance"))
        arrival = display_number(station.get("distance_to_arrival"))
        station_type = station.get("type")
        if (not name or not system or not re.fullmatch(r"[1-9][0-9]{0,19}", mid)
                or station_type not in SPANSH_STATION_TYPES or distance is None
                or not 0 <= distance <= radius):
            rejected += 1
            continue
        large = station.get("has_large_pad") is True or (type(station.get("large_pads")) is int and station["large_pads"] > 0)
        if large:
            size = "Large"
        elif type(station.get("medium_pads")) is int and station["medium_pads"] > 0:
            size = "Medium"
        elif type(station.get("small_pads")) is int and station["small_pads"] > 0:
            size = "Small"
        else:
            size = "No large pad reported" if station.get("has_large_pad") is False else "Pad unknown"
        if pad == "large" and not large:
            rejected += 1
            continue
        row = {"marketId": mid, "station": name, "system": system, "type": station_type,
               "trader": kind, "distance": distance, "arrival": arrival if arrival is not None and arrival >= 0 else None,
               "pad": size}
        prior = rows.get(mid)
        if prior is not None and prior != row:
            raise ValueError("conflicting_trader_identity")
        rows[mid] = row
    if data["results"] and not rows:
        raise ValueError("unexpected_trader_response")
    ranked = sorted(rows.values(), key=lambda r: (r["distance"], r["arrival"] if r["arrival"] is not None else float("inf"), r["system"].casefold(), r["station"].casefold()))
    return {"rows": ranked[:20], "partial": rejected > 0 or len(data["results"]) == 100,
            "matches": len(ranked)}

def fetch_material_traders(origin, kind, radius, pad):
    payload = material_trader_payload(origin, kind, radius, pad)
    req = urllib.request.Request(SPANSH_STATION_SEARCH, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Accept": "application/json", "Content-Type": "application/json",
                 "User-Agent": f"MongrelHUD/{APP_VERSION} (material trader lookup)"})
    raw = sourcing_verified_read(req)
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError("trader_response_too_large")
    return normalize_material_traders(json.loads(raw), kind, radius, pad)


def sourcing_request(state, body):
    cart = state.get("colonization") or {}
    if cart.get("offlineSnapshot"):
        raise ValueError("raven_requirements_unverified")
    if not cart.get("enabled") or not cart.get("projects"):
        raise ValueError("select_raven_projects_first")
    systems = sorted({str(p.get("system") or "") for p in (cart.get("projects") or []) + (cart.get("availableProjects") or []) if p.get("system")})
    reference = body.get("reference", "project")
    if reference == "current":
        system = (state.get("system") or {}).get("name")
    elif reference == "project":
        system = body.get("system") or (systems[0] if len(systems) == 1 else None)
        if system not in systems:
            raise ValueError("select_construction_system")
    elif reference == "custom":
        system = body.get("system")
    else:
        raise ValueError("invalid_reference")
    system = _validate_clipboard_system_name(system)
    radius, pad, days = body.get("radius", 50), body.get("pad", 3), body.get("days", 7)
    if type(radius) is not int or radius not in (0, 25, 50, 100, 200):
        raise ValueError("invalid_search_radius")
    if type(pad) is not int or pad not in (1, 2, 3):
        raise ValueError("invalid_pad_size")
    if type(days) is not int or days not in (0, 1, 3, 7, 30):
        raise ValueError("invalid_market_age")
    commodity = body.get("commodity", "all")
    needs = {}
    provisional = not cart.get("holdKnown") or bool(cart.get("stale"))
    for row in cart.get("rows") or []:
        key = str(row.get("key") or "")
        if not re.fullmatch(r"[a-z0-9]{1,80}", key):
            continue
        if commodity != "all" and commodity != key:
            continue
        need = row.get("need")
        if type(need) is not int or need <= 0:
            continue
        uncertain = not cart.get("holdKnown") or bool(row.get("carrierUnknown")) or bool(cart.get("stale"))
        qty = need if uncertain else row.get("toCollect")
        provisional = provisional or uncertain
        if commodity != "all":
            # Explicit material lookup also works when stock already covers it.
            qty = qty if type(qty) is int and qty > 0 else need
        if type(qty) is int and qty > 0:
            needs[key] = {"name": str(row.get("name") or key), "quantity": qty}
    if not needs:
        raise ValueError("no_materials_to_source")
    if len(needs) > SOURCING_MAX_MATERIALS:
        raise ValueError("select_single_material")
    return {"system": system, "radius": radius, "pad": pad, "days": days,
            "needs": needs, "provisional": provisional}

def spansh_sourcing_payload(request, key):
    name = request["needs"][key]["name"]
    filters = {
        "type": {"value": list(SPANSH_STATION_TYPES)},
        "distance": {"min": "0", "max": str(request["radius"])},
        "market": [{"name": name, "supply": {"value": ["1", "999999999"], "comparison": "<=>"}}],
    }
    if request["radius"] == 0:
        filters["system_name"] = {"value": request["system"]}
    if request["pad"] == 3:
        filters["has_large_pad"] = {"value": True}
    if request["days"]:
        filters["market_updated_at"] = {"comparison": "<=>",
                                        "value": [f"now-{request['days']}d", "now"]}
    return {"reference_system": request["system"], "filters": filters,
            "sort": [{"distance": {"direction": "asc"}}], "size": 100, "page": 0}


def sourcing_tls_context():
    """Use OS trust plus an explicitly packaged, current public CA bundle."""
    context = ssl.create_default_context()
    try:
        import certifi
    except ImportError:
        # Source-only developer installations may not have build dependencies.
        if getattr(sys, "frozen", False):
            raise RuntimeError("Packaged certificate bundle missing")
    else:
        context.load_verify_locations(cafile=certifi.where())
    return context


def sourcing_certificate_error(exc):
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    return reason if isinstance(reason, ssl.SSLCertVerificationError) else None


def sourcing_verified_read(req):
    provider = {"spansh.co.uk": "Spansh", "api.eddata.dev": "EDData",
                "ravencolonial.net": "Raven"}.get(urlparse(req.full_url).hostname)
    try:
        data = _read_verified_https(req)
    except (OSError, RuntimeError, ValueError) as exc:
        if provider:
            note_provider(provider, exc)
        raise
    if provider:
        note_provider(provider)
    return data


def _read_verified_https(req, timeout=12, max_bytes=8 * 1024 * 1024):
    # Normal HTTPS validation always applies. Use Windows' native chain
    # builder only for missing-issuer errors; never retry invalid names,
    # expired certificates, or explicitly distrusted certificates.
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=sourcing_tls_context()) as response:
            return response.read(max_bytes + 1)
    except (urllib.error.URLError, ssl.SSLCertVerificationError) as exc:
        reason = sourcing_certificate_error(exc)
        if sys.platform != "win32" or reason is None or reason.verify_code not in (2, 20, 21):
            raise
        try:
            import truststore
        except ImportError:
            raise exc
        native = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        native.check_hostname = True
        native.verify_mode = ssl.CERT_REQUIRED
        with urllib.request.urlopen(req, timeout=timeout, context=native) as response:
            return response.read(max_bytes + 1)


# Public reference images from Raven Colonial / SRVSurvey, credited in the controller.
# A fixed allowlist prevents the companion from acting as a general URL proxy.
RAVEN_FACILITY_IMAGES = {
    "aerecura": "aerecura.jpg",
    "aergia": "aergia.jpg",
    "aegle": "aegle.jpg",
    "alala": "alala.jpg",
    "alastor": "alastor.jpg",
    "aletheia": "aletheia.jpg",
    "ananke": "ananke.jpg",
    "angelia": "angelia.jpg",
    "annona": "annona.jpg",
    "antevorta": "antevorta.jpg",
    "apate": "apate.jpg",
    "aphrodite": "aphrodite.jpg",
    "apollo": "apollo.jpg",
    "ares": "ares.jpg",
    "artemis": "artemis.jpg",
    "asclepius": "asclepius.jpg",
    "asteria": "asteria.jpg",
    "asteroid": "asteroid.jpg",
    "astraeus": "astraeus.jpg",
    "athena": "athena.jpg",
    "atropos": "atropos.jpg",
    "bacchus": "bacchus.jpg",
    "bellona": "bellona.jpg",
    "bia": "bia.jpg",
    "caelus": "caelus.jpg",
    "caerus": "caerus.jpg",
    "ceres": "ceres.jpg",
    "chronos": "chronos.jpg",
    "clotho": "clotho.jpg",
    "coeus": "coeus.jpg",
    "comus": "comus.jpg",
    "consus": "consus.jpg",
    "dec_truss": "dec_truss.jpg",
    "decima": "decima.jpg",
    "demeter": "demeter.jpg",
    "dicaeosyne": "dicaeosyne.jpg",
    "dione": "dione.jpg",
    "dionysus": "dionysus.jpg",
    "dodec": "dodec.jpg",
    "dodona": "dodona.jpg",
    "dual_truss": "dual_truss.jpg",
    "dysnomia": "dysnomia.jpg",
    "eirene": "eirene.jpg",
    "enodia": "enodia.jpg",
    "enyo": "enyo.jpg",
    "erebus": "erebus.jpg",
    "eunomia": "eunomia.jpg",
    "eunostus": "eunostus.jpg",
    "eupraxia": "eupraxia.jpg",
    "euthenia": "euthenia.jpg",
    "fauna": "fauna.jpg",
    "fontus": "fontus.jpg",
    "fornax": "fornax.jpg",
    "fufluns": "fufluns.jpg",
    "gaea": "gaea.jpg",
    "gelos": "gelos.jpg",
    "harmonia": "harmonia.jpg",
    "hedone": "hedone.jpg",
    "hephaestus": "hephaestus.jpg",
    "hera": "hera.jpg",
    "hermes": "hermes.jpg",
    "hestia": "hestia.jpg",
    "ichnaea": "ichnaea.jpg",
    "io": "io.jpg",
    "janus": "janus.jpg",
    "ioke": "ioke.jpg",
    "lachesis": "lachesis-thumb.jpg",
    "laverna": "laverna.jpg",
    "mantus": "mantus.jpg",
    "mefitis": "mefitis.jpg",
    "meteope": "meteope.jpg",
    "minerva": "minerva.jpg",
    "minthe": "minthe.jpg",
    "molae": "molae.jpg",
    "necessitas": "necessitas-thumb.jpg",
    "nemesis": "nemesis-thumb.jpg",
    "no_truss": "no_truss.jpg",
    "nomos": "nomos.jpg",
    "nona": "nona.jpg",
    "ocellus": "ocellus.jpg",
    "opis": "opis.jpg",
    "opora": "opora.jpg",
    "orcus": "orcus.jpg",
    "ourea": "ourea.jpg",
    "palici": "palici.jpg",
    "pasithea": "pasithea.jpg",
    "pheobe": "pheobe.jpg",
    "phorcys": "phorcys.jpg",
    "picumnus": "picumnus.jpg",
    "pistis": "pistis.jpg",
    "plutus": "plutus.jpg",
    "poena": "poena.jpg",
    "polemos": "polemos.jpg",
    "ponos": "ponos.jpg",
    "porrima": "porrima.jpg",
    "poseidon": "poseidon.jpg",
    "prometheus": "prometheus.jpg",
    "providentia": "providentia.jpg",
    "quad_truss": "quad_truss.jpg",
    "quint_truss": "quint_truss.jpg",
    "silenus": "silenus.jpg",
    "soter": "soter.jpg",
    "tartarus": "tartarus.jpg",
    "tellus_e": "tellus_e.jpg",
    "tethys": "tethys.jpg",
    "vacuna": "vacuna.jpg",
    "vesta": "vesta.jpg",
    "vulcan": "vulcan.jpg",
    "zeus": "zeus.jpg",
}
_raven_photo_cache = {}
_raven_photo_lock = threading.Lock()


def raven_facility_image(key):
    filename = RAVEN_FACILITY_IMAGES.get(key)
    if not filename:
        raise ValueError("unknown_facility_image")
    with _raven_photo_lock:
        cached = _raven_photo_cache.get(key)
        if cached is not None:
            return cached
    req = urllib.request.Request("https://njthomson.github.io/SrvSurvey/colony/" + filename,
                                 headers={"User-Agent": "MongrelHUD/1.0", "Accept": "image/jpeg"})
    raw = sourcing_verified_read(req)
    if not isinstance(raw, bytes) or len(raw) > 2500000 or not raw.startswith(b"\xff\xd8\xff") or not raw.endswith(b"\xff\xd9"):
        raise ValueError("invalid_facility_image")
    with _raven_photo_lock:
        if len(_raven_photo_cache) >= 16:
            _raven_photo_cache.pop(next(iter(_raven_photo_cache)))
        _raven_photo_cache[key] = raw
    return raw


def display_text(value, limit=160):
    return value.strip()[:limit] if isinstance(value, str) else ""


def display_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if -1e16 < value < 1e16 else None


def display_economies(value):
    """Spansh dictionaries already hold percent strengths, not fractions.
    Journal Proportion fields explicitly use fractional units. Never infer
    units from a sum or cap a colonized station at 100 percent.
    """
    rows = []
    if isinstance(value, dict):
        value = [{"name": k, "percentage": v} for k, v in value.items()]
    if not isinstance(value, list):
        return rows
    for item in value[:30]:
        if not isinstance(item, dict):
            continue
        name = display_text(item.get("name") or item.get("Name_Localised") or item.get("Name"))
        if "percentage" in item:
            amount = display_number(item["percentage"])
        else:
            amount = display_number(item.get("Proportion", item.get("proportion")))
            if amount is not None:
                amount *= 100
        if name and amount is not None and amount >= 0:
            rows.append({"name": name, "percent": round(amount, 6)})
    return sorted(rows, key=lambda row: -row["percent"])


def display_materials(value):
    if not isinstance(value, dict):
        return []
    rows = []
    for k,v in list(value.items())[:100]:
        name = display_text(k)
        amount = display_number(v)
        if name and amount is not None and 0 <= amount <= 100:
            rows.append({"name": name, "percent": amount})
    return sorted(rows, key=lambda row: (-row["percent"], row["name"]))


def display_parents(value):
    out = []
    if isinstance(value, list):
        for parent in value[:32]:
            if isinstance(parent, dict):
                for kind, ident in parent.items():
                    if isinstance(ident, int) and not isinstance(ident, bool) and 0 <= ident < 1000000:
                        out.append({"kind": display_text(kind, 30), "id": ident})
    return out


def display_construction_site(station):
    """Exclude temporary construction records from the passive directory only."""
    kind = " ".join(display_text(station.get("type")).casefold().replace("_", " ").replace("-", " ").split())
    name = " ".join(display_text(station.get("name")).casefold().split())
    if "construction" in kind or "colonisation ship" in kind or "colonization ship" in kind:
        return True
    return bool(re.match(r"^(?:(?:orbital|planetary|surface|system) )?construction (?:site|depot)(?:$|\s|:|[-–])", name)
                or re.match(r"^system coloni[sz]ation ship(?:$|\s|:|[-–])", name))


DISPLAY_SERVICE_FLAGS = {
    "blackMarket": "Black Market", "shipyard": "Shipyard", "outfitting": "Outfitting",
    "refuel": "Refuel", "repair": "Repair", "restock": "Restock", "contacts": "Contacts",
    "crewLounge": "Crew Lounge", "interstellarFactors": "Interstellar Factors Contact (retired in Live)",
    "universalCartographics": "Universal Cartographics", "materialTrader": "Material Trader",
    "technologyBroker": "Technology Broker", "searchAndRescue": "Search and Rescue",
    "tuning": "Tuning", "missions": "Missions", "engineer": "Engineer",
    "frontlineSolutions": "Frontline Solutions", "apexInterstellar": "Apex Interstellar",
    "vistaGenomics": "Vista Genomics", "pioneerSupplies": "Pioneer Supplies", "bartender": "Bartender",
}
# Live 4.5 EDDN arrivals, EDCD FDevIDs security.csv. No government or
# contact availability is inferred from a security level.
JOURNAL_SECURITY = {
    "$system_security_high;": "High Security",
    "$system_security_medium;": "Medium Security",
    "$system_security_low;": "Low Security",
    "$galaxy_map_security_low_criminal;": "Low Criminal",
    "$galaxy_map_security_medium_criminal;": "Medium Criminal",
    "$galaxy_map_security_high_criminal;": "High Criminal",
}


def hud_journal_system(state):
    system = state.get("system") or {}
    obs = state.get("journalSystem") or {}
    if (not isinstance(obs, dict) or not isinstance(system, dict)
            or not obs.get("address") or not obs.get("system") or not obs.get("timestamp")
            or str(obs["address"]) != str(system.get("address"))
            or str(obs["system"]).casefold() != str(system.get("name")).casefold()):
        return {}
    raw = display_text(obs.get("security"))
    label = JOURNAL_SECURITY.get(raw.casefold())
    if raw.casefold() == "$galaxy_map_info_state_anarchy;" and str(obs.get("population")) == "0":
        label = "Un-policed"
    return {**obs, "securityLabel": label or display_text(obs.get("securityLocalized")) or raw}


def target_legal_lines(target):
    """Amounts reported by ShipTargeted. Never combine them into a reward."""
    amounts = target.get("legalAmounts")
    if not isinstance(amounts, dict):
        return []
    lines = []
    for prefix, label in (("Global", "GLOBAL"), ("LocalUnconfirmedFaction", "UNCONF. FACTION"),
                          ("LocalUnconfirmedPower", "UNCONF. POWER")):
        for field in ("Bounty", "Fine"):
            value = amounts.get(prefix + field)
            if type(value) in (int, float) and math.isfinite(value) and value > 0:
                lines.append(f"{label} {field.upper()}  {value:,} CR")
    return lines


def display_service_key(value):
    key = re.sub(r"[^a-z0-9]", "", display_text(value).casefold())
    # EDDI 8091117 names this exact Live station-service token.
    return {"underworldcontact": "recordcleaner",
            "interstellarfactors": "interstellarfactorscontact",
            "interstellarfactorscontactretiredinlive": "interstellarfactorscontact",
            "commoditiesmarket": "market", "commoditymarket": "market"}.get(key, key)


def display_service_labels(values):
    if not isinstance(values, list):
        return []
    known = {display_service_key(v): v for v in DISPLAY_SERVICE_FLAGS.values()}
    known["market"] = "Market"
    # Canonicalize explicit service names only; do not infer provider flags.
    known["administrativecontact"] = "Administrative Contact"
    known["recordcleaner"] = "Record Cleaner"
    labels = {}
    for value in values[:120]:
        name = display_text(value.get("name") if isinstance(value, dict) else value)
        key = display_service_key(name)
        if key:
            labels[key] = known.get(key, name)
    return list(labels.values())


def display_service_time(value):
    try:
        stamp = datetime.fromisoformat(display_text(value).replace("Z", "+00:00"))
        return stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp.astimezone(timezone.utc)
    except (ValueError, OverflowError, TypeError):
        return None


def merge_display_station_services(old, row):
    a, b = display_service_time(old.get("servicesUpdatedAt")), display_service_time(row.get("servicesUpdatedAt"))
    if not row.get("servicesKnown"):
        return
    if not old.get("servicesKnown") or (a is not None and b is not None and b > a):
        for key in ("services", "servicesKnown", "servicesUpdatedAt", "servicesSource"):
            old[key] = row[key]
    elif a is not None and b is not None and a > b:
        return
    else:
        # Same observation or incomparable timestamps: keep both reported
        # positive lists, not just the first nonempty record.
        old["services"] = display_service_labels(old["services"] + row["services"])
        if b and not a:
            old["servicesUpdatedAt"] = row["servicesUpdatedAt"]


def enrich_display_eddata_services(report, payload, name, address):
    """Apply explicitly reported flags only to exact, same-system market IDs."""
    if not isinstance(payload, list):
        raise ValueError("invalid_station_service_response")
    stations = {s["marketId"]: s for s in report["stations"] if s.get("marketId")}
    matched, seen = 0, set()
    for row in payload:
        if not isinstance(row, dict) or str(row.get("systemAddress")) != address or display_text(row.get("systemName")).casefold() != name.casefold():
            continue
        mid = str(row.get("marketId") or "")
        s = stations.get(mid)
        if not s or mid in seen or display_text(row.get("stationName")).casefold() != s["name"].casefold():
            continue
        observed = display_service_time(row.get("updatedAt"))
        prior = display_service_time(s.get("servicesUpdatedAt"))
        if observed is None or (prior is not None and observed < prior):
            continue
        flags = [(label, row[key]) for key,label in DISPLAY_SERVICE_FLAGS.items()
                 if key in row and type(row[key]) in (bool, int) and row[key] in (0, 1)]
        if not flags:
            continue
        seen.add(mid)
        existing = {display_service_key(v): v for v in s["services"]}
        for label, flag in flags:
            key = display_service_key(label)
            if flag:
                existing[key] = label
            elif prior is not None and observed > prior:
                existing.pop(key, None)
        s["services"] = list(existing.values())
        s["servicesKnown"] = True
        s["servicesSource"] = "Spansh + EDData" if s.get("servicesSource") == "Spansh" else "EDData"
        s["servicesSupplementAt"] = display_text(row.get("updatedAt"))
        matched += 1
    return matched


def display_system_dump(payload, name, address):
    system = payload.get("system", payload) if isinstance(payload, dict) else {}
    if not isinstance(system, dict) or str(system.get("id64")) != address or display_text(system.get("name")).casefold() != name.casefold():
        raise ValueError("system_identity_mismatch")
    def label(v):
        return display_text(v.get("name")) if isinstance(v, dict) else display_text(v)
    def strings(v):
        return [label(x) for x in v[:120] if label(x)] if isinstance(v, list) else []
    stations, construction_sites = {}, {}
    def add_station(s, body=""):
        if not isinstance(s, dict):
            return
        construction = display_construction_site(s)
        bucket = construction_sites if construction else stations
        n = display_text(s.get("name"))
        if not n:
            return
        mid = str(s.get("marketId") or s.get("id") or "")
        key = mid if mid.isdecimal() else n.casefold()
        pads = s.get("landingPads")
        pads = {k: display_number(pads.get(k)) for k in ("small", "medium", "large")} if isinstance(pads, dict) else {}
        row = {"name": n, "type": display_text(s.get("type")), "buildType": display_text(s.get("buildType")), "marketId": mid if mid.isdecimal() else "", "body": body,
               "distance": display_number(s.get("distanceToArrival")),
               "faction": label(s.get("controllingFaction")), "factionState": label(s.get("controllingFactionState")), "allegiance": label(s.get("allegiance")),
               "government": label(s.get("government")), "primaryEconomy": label(s.get("primaryEconomy") or s.get("economy")),
               "economies": display_economies(s.get("economies")), "services": display_service_labels(s.get("services")),
               "servicesKnown": isinstance(s.get("services"), list), "servicesSource": "Spansh" if isinstance(s.get("services"), list) else "",
               "servicesUpdatedAt": display_text(s.get("updateTime") or s.get("updatedAt")) if isinstance(s.get("services"), list) else "",
               "pads": pads, "updatedAt": display_text(s.get("updateTime") or s.get("updatedAt"))}
        old = bucket.get(key)
        if old:
            # Nested body record can add host identity to a top-level station.
            if body and not old["body"]:
                old["body"] = body
            merge_display_station_services(old, row)
            for k,v in row.items():
                if k.startswith("services"):
                    continue
                if v is not None and v != "" and v != [] and v != {} and not old.get(k):
                    old[k] = v
        elif len(bucket) < (100 if construction else 500):
            bucket[key] = row
    for s in system.get("stations") or []:
        add_station(s)
    bodies = []
    for b in (system.get("bodies") or [])[:500]:
        if not isinstance(b, dict):
            continue
        bn = display_text(b.get("name"))
        if not bn:
            continue
        rings = [{"name": display_text(r.get("name")), "type": display_text(r.get("type"))}
                 for r in (b.get("rings") or [])[:40] if isinstance(r, dict)]
        signals = b.get("signals")
        counts = signals.get("signals") if isinstance(signals, dict) else {}
        bodies.append({"name": bn, "bodyId": display_number(b.get("bodyId")),
                       "type": display_text(b.get("subType") or b.get("type")), "kind": display_text(b.get("type")),
                       "parents": display_parents(b.get("parents")), "mainStar": b.get("mainStar") is True,
                       "materials": display_materials(b.get("materials")), "updatedAt": display_text(b.get("updateTime")),
                       "distance": display_number(b.get("distanceToArrival")), "gravity": display_number(b.get("gravity")),
                       "temperature": display_number(b.get("surfaceTemperature")),
                       "atmosphere": display_text(b.get("atmosphereType")), "volcanism": display_text(b.get("volcanismType")),
                       "landable": b.get("isLandable") if isinstance(b.get("isLandable"), bool) else None,
                       "rings": rings, "reserveLevel": display_text(b.get("reserveLevel")),
                       "signals": {display_text(k): v for k,v in counts.items() if display_number(v) is not None} if isinstance(counts, dict) else {}})
        for s in b.get("stations") or []:
            add_station(s, bn)
    factions = []
    for f in (system.get("factions") or [])[:100]:
        if not isinstance(f, dict) or not display_text(f.get("name")):
            continue
        influence = display_number(f.get("influence"))
        if influence is not None and 0 <= influence <= 1:
            influence = round(influence * 100, 2)
        elif influence is not None and not 0 <= influence <= 100:
            influence = None
        factions.append({"name": display_text(f.get("name")), "influence": influence,
                         "state": label(f.get("state")), "states": strings(f.get("activeStates")),
                         "pending": strings(f.get("pendingStates")), "recovering": strings(f.get("recoveringStates")),
                         "allegiance": label(f.get("allegiance")), "government": label(f.get("government"))})
    return {"name": name, "address": address, "population": display_bgs_population(system.get("population")),
            "security": label(system.get("security")), "allegiance": label(system.get("allegiance")),
            "government": label(system.get("government")), "controllingFaction": label(system.get("controllingFaction")),
            "economy": label(system.get("primaryEconomy")), "power": label(system.get("power")),
            "updatedAt": display_text(system.get("updateTime") or system.get("updatedAt") or system.get("date")),
            "factionsUpdatedAt": display_text((system.get("timestamps") or {}).get("factions")) if isinstance(system.get("timestamps"),dict) else "",
            "bgsFactionsKnown": (isinstance(system.get("factions"),list) and len(factions)==len(system["factions"])
                                 and (bool(factions) and all(f["influence"] is not None for f in factions)
                                      and len({f["name"].casefold() for f in factions})==len(factions)
                                      and abs(sum(f["influence"] for f in factions)-100)<=1
                                      or not factions and display_bgs_population(system.get("population"))==0)),
            "factions": sorted(factions, key=lambda f: -(f["influence"] or 0)),
            "stations": sorted(stations.values(), key=lambda s: (s["distance"] is None, s["distance"] or 0, s["name"].casefold())),
            "constructionSites": sorted(construction_sites.values(), key=lambda s: (s["distance"] is None, s["distance"] or 0, s["name"].casefold())),
            "bodies": bodies}


def raven_design_key(value):
    key = display_text(value).casefold().removesuffix(" (primary)").strip()
    key = {"no truss": "no_truss", "coriolis": "no_truss", "orbis": "apollo"}.get(key, key)
    # A question mark means the Raven architect has not confirmed the design.
    return key if key in RAVEN_FACILITY_IMAGES else ""


def raven_completed_designs(payload, name, address, *, legacy=False):
    """Read the public system design, not the commander's active-project cart."""
    if legacy:
        if not isinstance(payload, list):
            raise ValueError("raven_invalid_completed_sites")
        sites = payload
        body_names = {}
    else:
        if not isinstance(payload, dict) or str(payload.get("id64")) != address or display_text(payload.get("name")).casefold() != name.casefold():
            raise ValueError("raven_system_identity_mismatch")
        sites = payload.get("sites")
        if not isinstance(sites, list):
            raise ValueError("raven_invalid_sites")
        body_names = {b.get("num"): display_text(b.get("name")) for b in (payload.get("bodies") or []) if isinstance(b, dict) and isinstance(b.get("num"), int)}
    records = []
    for site in sites[:1000]:
        if not isinstance(site, dict):
            continue
        if legacy:
            if site.get("complete") is not True or site.get("isMock") is True or display_text(site.get("systemName")).casefold() != name.casefold():
                continue
            if site.get("systemAddress") is not None and str(site["systemAddress"]) != address:
                continue
            label = display_text(site.get("buildName"))
            body = display_text(site.get("bodyName"))
        else:
            if site.get("status") != "complete":
                continue
            label = display_text(site.get("name"))
            body = body_names.get(site.get("bodyNum"), "")
        kind = raven_design_key(site.get("buildType"))
        mid = str(site.get("marketId") or "")
        mid = mid if mid.isdecimal() and int(mid)>0 else ""
        if label and kind:
            records.append({"name": label, "marketId": mid, "body": body, "buildType": kind})
    return records


def apply_raven_designs(report, records):
    stations = report.get("stations") or []
    matched = 0
    def fold(value):
        return " ".join(display_text(value).casefold().split())
    for station in stations:
        kind = fold(station.get("type"))
        if any(x in kind for x in ("carrier", "megaship", "mega ship", "construction", "depot")):
            continue
        mid = station.get("marketId") or ""
        by_id = [r for r in records if mid and r["marketId"] == mid]
        if by_id:
            candidates = by_id
        else:
            # Never match a conflicting market ID by name. Require a unique
            # same-system name and compatible reported host body.
            candidates = [r for r in records if fold(r["name"]) == fold(station.get("name"))
                          and not (mid and r["marketId"] and mid != r["marketId"])
                          and not (r["body"] and station.get("body") and fold(r["body"]) != fold(station["body"]))]
            if sum(fold(s.get("name")) == fold(station.get("name")) for s in stations) != 1:
                candidates = []
        types = {r["buildType"] for r in candidates}
        if len(types) == 1:
            station["buildType"] = next(iter(types))
            station["buildTypeSource"] = "Raven Colonial"
            matched += 1
    return matched


def enrich_display_raven(report, name, address):
    """Optional public read; an unavailable Raven service never removes Spansh data."""
    # Official Raven web client uses this read-only v2 system endpoint.
    url = "https://ravencolonial.net/api/v2/system/" + address
    headers = {"Accept": "application/json", "User-Agent": f"MongrelHUD/{APP_VERSION} (facility identification)"}
    try:
        raw = sourcing_verified_read(urllib.request.Request(url, headers=headers))
        if len(raw) > 8*1024*1024:
            raise ValueError("raven_response_too_large")
        records = raven_completed_designs(json.loads(raw), name, address)
        report["ravenDesigns"] = {"status": "available", "matched": apply_raven_designs(report, records), "reported": len(records)}
    except (OSError, ValueError, RuntimeError):
        # Older systems may still expose completed project refs via the
        # documented legacy endpoint; do not import or mutate Raven.
        try:
            from urllib.parse import quote
            url = "https://ravencolonial.net/api/system/" + quote(name, safe="") + "/complete"
            raw = sourcing_verified_read(urllib.request.Request(url, headers=headers))
            if len(raw) > 8*1024*1024:
                raise ValueError("raven_response_too_large")
            records = raven_completed_designs(json.loads(raw), name, address, legacy=True)
            report["ravenDesigns"] = {"status": "available", "matched": apply_raven_designs(report, records), "reported": len(records)}
        except (OSError, ValueError, RuntimeError) as exc:
            note_provider("Raven", exc)
            report["ravenDesigns"] = {"status": "unavailable", "matched": 0}
    return report



def local_display_directory(state, name, address):
    """Read-only partial current-system evidence, never a provider cache entry."""
    def scoped(row):
        return (isinstance(row,dict) and str(row.get("address") or "")==address
                and display_text(row.get("system")).casefold()==name.casefold()
                and display_bgs_time(row.get("timestamp")) is not None)
    current=state.get("system") or {}
    if str(current.get("address") or "")!=address or display_text(current.get("name")).casefold()!=name.casefold():
        return None
    j=hud_journal_system(state)
    if not scoped(j) or display_bgs_time(j.get("timestamp")) is None:
        j={}
    report={"name":name,"address":address,"source":"Local journal","partial":True,
            "population":display_bgs_population(j.get("population")),"security":j.get("securityLabel",""),
            "government":display_text(j.get("governmentLocalized") or j.get("government")),
            "allegiance":display_text(j.get("allegiance")),"economy":display_text(j.get("economy")),
            "controllingFaction":display_text(j.get("controllingFaction")),"updatedAt":j.get("timestamp",""),
            "factions":[],"stations":[],"bodies":[]}
    for row in (j.get("factions") or [])[:100]:
        if not isinstance(row,dict) or not display_text(row.get("name")):
            continue
        v=display_number(row.get("influence"))
        report["factions"].append({"name":display_text(row["name"]),"influence":v if v is not None and 0<=v<=100 else None,
            "state":display_text(row.get("state")),
            **{k:[display_text(x) for x in row[k][:30] if display_text(x)] if isinstance(row.get(k),list) else [] for k in ("states","pending","recovering")},
            "government":display_text(row.get("government")),"allegiance":display_text(row.get("allegiance")),
            "source":"Local journal","updatedAt":j["timestamp"]})
    station=state.get("journalStation") or {}
    if scoped(station) and display_text(station.get("name")) and str(station.get("marketId") or "").isdecimal():
        row={"name":display_text(station["name"]),"marketId":str(station["marketId"]),"type":display_text(station.get("type")),
             "government":display_text(station.get("governmentLocalized") or station.get("government")),
             "services":display_service_labels(station.get("services")),"servicesKnown":isinstance(station.get("services"),list),
             "servicesSource":"Local journal","servicesUpdatedAt":station["timestamp"],"updatedAt":station["timestamp"],"source":"Local journal"}
        # An unidentified docking type could be a temporary construction site.
        if not display_construction_site(row):
            report["stations"].append(row)
    survey=state.get("exploration") or {}
    sys=survey.get("system") or {}
    if (str(sys.get("address") or "")==address and display_text(sys.get("name")).casefold()==name.casefold()
            and (state.get("explorationStatus") or {}).get("ok") is not False):
        for b in (survey.get("bodies") or [])[:40]:
            if not isinstance(b,dict) or not display_text(b.get("name")):
                continue
            if not (b.get("personallyScanned") is True or b.get("personallyMapped") is True):
                continue
            if b.get("scanType") in ("External","NavBeaconDetail") and b.get("personallyMapped") is not True:
                continue
            ident=str(b.get("bodyId",""))
            if not ident.isdecimal() or int(ident)>=1000000:
                continue
            kind=display_text(b.get("starType") or b.get("planetClass"))
            signals={display_text(x.get("type")):x["count"] for x in (b.get("signals") or [])[:40] if isinstance(x,dict) and display_text(x.get("type")) and type(x.get("count")) is int and x["count"]>=0}
            stamp=display_text(b.get("lastDataAcquiredAt"))
            report["bodies"].append({"name":display_text(b["name"]),"bodyId":int(ident),"type":kind,
                "kind":"Star" if b.get("starType") else "Planet" if b.get("planetClass") else "",
                "distance":display_number(b.get("distanceLs")),"temperature":display_number(b.get("surfaceTemperature")),
                "atmosphere":display_text(b.get("atmosphereType") or b.get("atmosphere")),"volcanism":display_text(b.get("volcanism")),
                "landable":b.get("landable") if type(b.get("landable")) is bool else None,"signals":signals,
                "source":"Local Surveyor","updatedAt":stamp if display_service_time(stamp) else ""})
    return report if j or report["stations"] or report["bodies"] else None


# System and faction record dates are separate from HTTP retrieval dates.
# Only exact-system observations with a valid, non-future provider/journal date
# may supersede known values. No merge here changes reporting, routing or BGS.
DISPLAY_BGS_FIELDS = ("population", "security", "government", "allegiance", "economy", "controllingFaction")
VAULT_BGS_QUERY = """query DisplayBgs($address: BigInt!) {
  systemBySystemAddress(systemAddress: $address) {
    name systemAddress population updatedAt government allegiance economy security
    controllingFaction { name }
    factionStates(first: 32) {
      totalCount nodes { updatedAt influence activeStates pendingStates recoveringStates
        faction { name government allegiance } }
    }
  }
}"""


def display_bgs_time(value):
    stamp = display_service_time(value)
    return stamp if stamp is not None and stamp <= datetime.now(timezone.utc) else None


def display_bgs_population(value):
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 16:
        value = int(value)
    return value if type(value) is int and 0 <= value <= 9007199254740991 else None


def display_bgs_provenance(report, field):
    meta = report.get("bgsFields") or {}
    if field == "factions":
        explicit = report.get("bgsFactions")
        stamp = report.get("factionsUpdatedAt", report.get("updatedAt"))
    else:
        explicit = meta.get(field)
        stamp = report.get("updatedAt")
    if isinstance(explicit, dict):
        return explicit
    return {"source": report.get("source") or "Spansh", "updatedAt": stamp or ""}


def display_bgs_newer(old, new):
    new_date = display_bgs_time(new.get("updatedAt"))
    old_date = display_bgs_time(old.get("updatedAt"))
    return new_date is not None and (old_date is None or new_date > old_date)


def merge_display_bgs(report, candidate):
    """Return a detached projection. Never persist local data as community evidence."""
    if (not isinstance(candidate, dict) or not isinstance(report, dict)
            or str(report.get("address")) != str(candidate.get("address"))
            or not display_text(report.get("name"))
            or display_text(report.get("name")).casefold() != display_text(candidate.get("name")).casefold()):
        return report
    out = dict(report)
    meta = dict(report.get("bgsFields") or {})
    for field in DISPLAY_BGS_FIELDS:
        val = display_bgs_population(candidate.get(field)) if field == "population" else display_text(candidate.get(field))
        if val is None or val == "":
            continue
        current = display_bgs_population(report.get(field)) if field == "population" else display_text(report.get(field))
        src = display_bgs_provenance(candidate, field)
        if display_bgs_time(src.get("updatedAt")) is not None and (
                current is None or current == "" or display_bgs_newer(display_bgs_provenance(report, field), src)):
            # Capture the directory's unchanged field provenance before replacing individual values.
            meta[field] = dict(src)
            out[field] = val
    if meta:
        out["bgsFields"] = meta
    # Replace the faction roster as one coherent report, never sum mixed-time influences.
    if candidate.get("bgsFactionsKnown") is True and isinstance(candidate.get("factions"), list):
        src = display_bgs_provenance(candidate, "factions")
        if display_bgs_time(src.get("updatedAt")) is not None and (
                report.get("bgsFactionsKnown") is False or not report.get("factions")
                or display_bgs_newer(display_bgs_provenance(report, "factions"), src)):
            out["factions"] = candidate["factions"]
            out["bgsFactions"] = dict(src)
            out["bgsFactionsKnown"] = True
    return out


def local_display_bgs(state, name, address):
    j = hud_journal_system(state)
    if (str(j.get("address")) != address or display_text(j.get("system")).casefold() != name.casefold()
            or display_bgs_time(j.get("timestamp")) is None):
        return None
    stamp = j["timestamp"]
    result = {"name": name, "address": address, "source": "Local journal", "updatedAt": stamp,
              "population": display_bgs_population(j.get("population")),
              "security": display_text(j.get("securityLabel")),
              "government": display_text(j.get("governmentLocalized") or j.get("government")),
              **{k: display_text(j.get(k)) for k in ("allegiance", "economy", "controllingFaction")}}
    rows = j.get("factions")
    if isinstance(rows, list) and len(rows) <= 64:
        factions = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                break
            n = display_text(row.get("name"))
            v = display_number(row.get("influence"))
            if not n or n.casefold() in seen or v is None or not 0 <= v <= 100:
                break
            seen.add(n.casefold())
            factions.append({"name": n, "influence": v, "state": display_text(row.get("state")),
                             "government": display_text(row.get("government")), "allegiance": display_text(row.get("allegiance")),
                             **{k:[display_text(x) for x in row[k][:30] if display_text(x)] if isinstance(row.get(k),list) else [] for k in ("states","pending","recovering")},
                             "source": "Local journal", "updatedAt": stamp})
        if len(factions) == len(rows) and (factions and abs(sum(f["influence"] for f in factions)-100)<=1 or not factions and result["population"] == 0):
            result.update(factions=sorted(factions,key=lambda f:-f["influence"]), bgsFactionsKnown=True)
    return result


def normalize_vault_bgs(payload, name, address):
    """Validate the public GraphQL schema, including exact 64-bit identity."""
    if not isinstance(payload, dict) or payload.get("errors"):
        raise ValueError("vault_graphql_error")
    data = payload.get("data")
    row = data.get("systemBySystemAddress") if isinstance(data, dict) else None
    if (not isinstance(row, dict) or str(row.get("systemAddress")) != address
            or display_text(row.get("name")).casefold() != name.casefold()
            or display_bgs_time(row.get("updatedAt")) is None):
        raise ValueError("vault_system_identity_or_date")
    pop = display_bgs_population(row.get("population"))
    if pop is None:
        raise ValueError("vault_invalid_population")
    controller = row.get("controllingFaction")
    result = {"name": name, "address": address, "source": "EliteHub Vault", "partial": True,
              "updatedAt": display_bgs_time(row["updatedAt"]).isoformat(), "population": pop, "stations": [], "bodies": [], "factions": [],
              **{k: display_text(row.get(k)) for k in ("security", "government", "allegiance", "economy")},
              "controllingFaction": display_text(controller.get("name")) if isinstance(controller, dict) else ""}
    group = row.get("factionStates")
    nodes = group.get("nodes") if isinstance(group, dict) else None
    if (not isinstance(nodes, list) or type(group.get("totalCount")) is not int
            or len(nodes) != group["totalCount"] or len(nodes) > 32 or not nodes):
        return result
    seen, factions, stamps = set(), [], []
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get("faction"), dict):
            return result
        f = node["faction"]
        n = display_text(f.get("name"))
        v = display_number(node.get("influence"))
        stamp = display_bgs_time(node.get("updatedAt"))
        if not n or n.casefold() in seen or stamp is None or v is None or not 0<=v<=1:
            return result
        values = {}
        for src, dst in (("activeStates", "states"), ("pendingStates", "pending"), ("recoveringStates", "recovering")):
            rows = node.get(src)
            if not isinstance(rows, list) or len(rows)>32 or any(not display_text(x) for x in rows):
                return result
            values[dst] = [display_text(x) for x in rows]
        seen.add(n.casefold())
        stamps.append(stamp)
        factions.append({"name":n,"influence":round(v*100, 2),"state":"",
                         "government":display_text(f.get("government")),"allegiance":display_text(f.get("allegiance")),
                         "source":"EliteHub Vault","updatedAt":stamp.isoformat(),**values})
    if abs(sum(f["influence"] for f in factions)-100)>1:
        return result
    result.update(factions=sorted(factions,key=lambda f:-f["influence"]), bgsFactionsKnown=True,
                  bgsFactions={"source":"EliteHub Vault","updatedAt":min(stamps).isoformat()})
    return result


def fetch_display_vault(name, address):
    # Documented anonymous read-only GraphQL; no commander identity, token or telemetry.
    if not re.fullmatch(r"[0-9]{1,20}", address) or not 0 < int(address) < 2**64:
        raise ValueError("system_address_unavailable")
    req = urllib.request.Request("https://vault.elitehub.eu/graphql",
        data=json.dumps({"query":VAULT_BGS_QUERY,"variables":{"address":address}}).encode("utf-8"),
        method="POST",headers={"Accept":"application/json","Content-Type":"application/json",
                               "User-Agent":f"MongrelHUD/{APP_VERSION} (BGS read)"})
    raw = _read_verified_https(req, timeout=4, max_bytes=512*1024)
    if len(raw)>512*1024:
        raise ValueError("vault_response_too_large")
    result = normalize_vault_bgs(json.loads(raw), name, address)
    note_provider("EliteHub Vault")
    return result


def cached_display_vault(app, name, address):
    """One bounded, optional lookup per 15 minutes per system, global 30s gap.
    Called only under the Data Display lock, never from regular telemetry polls.
    """
    cache = getattr(app, "data_display_vault_cache", None)
    if cache is None:
        cache = app.data_display_vault_cache = {}
    key = (address, name.casefold())
    now = time.monotonic()
    old = cache.get(key, {})
    if now-old.get("attempt",float("-inf"))<900 or now-getattr(app,"data_display_vault_attempt",float("-inf"))<30:
        return old.get("data"), old.get("status","waiting")
    app.data_display_vault_attempt = now
    try:
        data = fetch_display_vault(name, address)
        if data is not None:
            data = dict(merge_display_bgs(data,old.get("data")), retrievedAt=time.time())
        result = {"attempt":now,"data":data,"status":"available" if data else "unavailable"}
    except (OSError, ValueError, RuntimeError, TypeError) as exc:
        note_provider("EliteHub Vault",exc)
        result = {"attempt":now,"data":old.get("data"),"status":"cached" if old.get("data") else "unavailable"}
    cache[key] = result
    while len(cache)>12:
        cache.pop(next(iter(cache)))
    return result["data"],result["status"]


def squad_display_bgs(scout, name, address):
    """A detached, exact-system observation from the existing authorized feed."""
    feed=scout.get("siteFeed")
    if not isinstance(feed,dict) or (scout.get("siteFeedStatus") or {}).get("ok") is not True:
        return None
    generated=display_service_time(feed.get("generatedAt"))
    now=datetime.now(timezone.utc)
    if generated is None or not -5<=(now-generated).total_seconds()<=300:
        return None
    rows=feed.get("bgsIntelligence")
    if not isinstance(rows,list) or len(rows)>128:
        return None
    for row in rows:
        if (not isinstance(row,dict) or row.get("address")!=address
                or display_text(row.get("name")).casefold()!=name.casefold()
                or display_bgs_time(row.get("updatedAt")) is None):
            continue
        stamp=row["updatedAt"]
        report={"name":name,"address":address,"source":"Squadron Scout","updatedAt":stamp,
                "population":display_bgs_population(row.get("population")),"partial":True,
                "stations":[],"bodies":[],"factions":[],
                **{k:display_text(row.get(k)) for k in ("security","government","controllingFaction")}}
        values=row.get("factions")
        if row.get("bgsFactionsKnown") is True and isinstance(values,list) and 1<=len(values)<=20:
            factions=[]
            seen=set()
            for f in values:
                if not isinstance(f,dict):
                    break
                n=display_text(f.get("name"))
                v=display_number(f.get("influence"))
                if not n or n.casefold() in seen or v is None or not 0<=v<=100:
                    break
                seen.add(n.casefold())
                states={k:f.get(k) for k in ("states","pending","recovering")}
                if any(not isinstance(arr,list) or len(arr)>12 or any(not display_text(x) for x in arr) for arr in states.values()):
                    break
                factions.append({"name":n,"influence":v,"state":display_text(f.get("state")),
                    "government":display_text(f.get("government")),"source":"Squadron Scout","updatedAt":stamp,**states})
            if len(factions)==len(values) and "regiment of imperial mongrels" in seen and abs(sum(f["influence"] for f in factions)-100)<=1:
                report.update(factions=sorted(factions,key=lambda f:-f["influence"]),bgsFactionsKnown=True)
        return report
    return None


def project_display_bgs(response, scout, name, address, target):
    squad=squad_display_bgs(scout,name,address)
    local=None if target else local_display_directory(scout,name,address)
    if response.get("data") and response.get("status") != "local":
        merged=merge_display_bgs(response["data"],squad)
        if not target:
            merged=merge_display_bgs(merged,local_display_bgs(scout,name,address))
            if merged.get("partial") and local:
                merged={**merged,"stations":local["stations"],"bodies":local["bodies"]}
        return {**response,"data":merged}
    if squad:
        merged=squad
        if not target:
            merged=merge_display_bgs(merged,local_display_bgs(scout,name,address))
            if local:
                merged={**merged,"stations":local["stations"],"bodies":local["bodies"]}
        return {**response,"status":"squad","source":"Squadron Scout","data":merged,"fetchedAt":None}
    if target:
        return response
    if local:
        return {**response,"status":"local","source":"Local journal","data":local,"fetchedAt":None}
    return {**response,"status":"unavailable","source":"Spansh","data":None}


def fetch_display_system(name, address):
    if not address.isascii() or not address.isdecimal() or len(address)>20:
        raise ValueError("system_address_unavailable")
    req = urllib.request.Request("https://spansh.co.uk/api/dump/"+address,
        headers={"Accept":"application/json", "User-Agent":f"MongrelHUD/{APP_VERSION} (system data display)"})
    raw = sourcing_verified_read(req)
    if len(raw)>8*1024*1024:
        raise ValueError("system_response_too_large")
    report = display_system_dump(json.loads(raw), name, address)
    report = enrich_display_raven(report, name, address)
    if report["stations"]:
        # One optional system-wide read per cached report; preserve Spansh on
        # timeout, TLS failure, unexpected payload or missing station records.
        try:
            url = "https://api.eddata.dev/v2/system/name/" + quote(name, safe="") + "/stations"
            raw = sourcing_verified_read(urllib.request.Request(url, headers={"Accept":"application/json", "User-Agent":f"MongrelHUD/{APP_VERSION} (station services)"}))
            if len(raw) > 8*1024*1024:
                raise ValueError("station_services_response_too_large")
            matched = enrich_display_eddata_services(report, json.loads(raw), name, address)
            report["serviceCrosscheck"] = {"status":"available", "matched":matched}
        except (OSError, ValueError, RuntimeError) as exc:
            note_provider("EDData", exc)
            report["serviceCrosscheck"] = {"status":"unavailable", "matched":0}
    return report


def spansh_sourcing_rows(request, key):
    payload = spansh_sourcing_payload(request, key)
    req = urllib.request.Request(SPANSH_STATION_SEARCH,
        data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Accept": "application/json", "Content-Type": "application/json",
                 "User-Agent": f"MongrelHUD/{APP_VERSION} (commodity sourcing)"})
    raw = sourcing_verified_read(req)
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError("market_response_too_large")
    return normalize_spansh_sourcing(json.loads(raw), request, key)


def normalize_spansh_sourcing(data, request, key):
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise ValueError("unexpected_market_response")
    normalize = lambda value: re.sub(r"[^a-z0-9]", "", str(value or "").lower())
    aliases = {normalize(k): k for k in request["needs"]}
    aliases.update({normalize(v["name"]): k for k,v in request["needs"].items()})
    rows = []
    malformed = 0
    for station in data["results"]:
        if not isinstance(station, dict) or not isinstance(station.get("market"), list):
            malformed += 1
            continue
        if station.get("type") not in SPANSH_STATION_TYPES:
            continue
        if station.get("has_large_pad") is True or (type(station.get("large_pads")) is int and station["large_pads"] > 0):
            pad = 3
        elif type(station.get("medium_pads")) is int and station["medium_pads"] > 0:
            pad = 2
        elif type(station.get("small_pads")) is int and station["small_pads"] > 0:
            pad = 1
        else:
            pad = None
        for item in station["market"]:
            if not isinstance(item, dict):
                continue
            material = aliases.get(normalize(item.get("commodity")))
            if material is None:
                continue
            # Spansh buy_price is the price paid by the player to buy supply.
            rows.append({"commodityName": material, "marketId": station.get("market_id"),
                "stationName": station.get("name"), "systemName": station.get("system_name"),
                "stationType": station.get("type"), "maxLandingPadSize": pad,
                "distanceToArrival": station.get("distance_to_arrival"),
                "distance": station.get("distance"), "stock": item.get("supply"),
                "buyPrice": item.get("buy_price"), "updatedAt": station.get("market_updated_at"),
                "_sourcingProvider": "Spansh"})
    if data["results"] and malformed == len(data["results"]):
        raise ValueError("unexpected_market_response")
    return rows


def sourcing_collection_plan(results, needs):
    """Find the fewest stops for attainable quantities within a bounded search."""
    keys = list(needs)
    required = tuple(needs[k]["quantity"] for k in keys)
    def convenience(r):
        return (r["distance"], r["arrival"] if r["arrival"] is not None else math.inf,
                r["system"], r["station"])
    results = sorted(results, key=convenience)
    vectors = []
    for r in results:
        stock = {m["key"]: m["stock"] for m in r["materials"]}
        vectors.append(tuple(min(q, stock.get(k, 0)) for k, q in zip(keys, required)))
    target = tuple(min(q, sum(v[j] for v in vectors)) for j, q in enumerate(required))
    providers = [tuple(i for i, v in enumerate(vectors) if v[j]) for j in range(len(keys))]
    def subtract(rem, v):
        return tuple(max(0, a-b) for a,b in zip(rem,v))
    def score(i, rem):
        return sum(min(a,b)/q for a,b,q in zip(rem,vectors[i],target) if a and q)
    # Feasible starting solution, with redundant stops removed.
    remaining = target
    chosen = []
    unused = set(range(len(results)))
    while any(remaining):
        i = max(unused, key=lambda i: (score(i, remaining), -i))
        chosen.append(i)
        unused.remove(i)
        remaining = subtract(remaining, vectors[i])
    totals = [sum(vectors[i][j] for i in chosen) for j in range(len(keys))]
    for i in chosen[:]:
        if all(t-v >= q for t,v,q in zip(totals,vectors[i],target)):
            chosen.remove(i)
            totals = [t-v for t,v in zip(totals,vectors[i])]
    best = chosen[:]
    # Any completion must contain a provider of every remaining commodity.
    # Explore all such providers for the tightest remaining requirement.
    visited = set()
    deadline = time.monotonic() + 2.0
    aborted = False
    def search(selected, rem):
        nonlocal best, aborted
        if aborted:
            return
        if not any(rem):
            if len(selected) < len(best):
                best = list(selected)
            return
        if len(selected) + 1 >= len(best) or selected in visited:
            return
        if len(visited) >= 20000 or time.monotonic() >= deadline:
            aborted = True
            return
        visited.add(selected)
        choices = []
        lower = 0
        for j, qty in enumerate(rem):
            if not qty:
                continue
            available = [i for i in providers[j] if i not in selected]
            if not available:
                return
            largest = max(vectors[i][j] for i in available)
            lower = max(lower, (qty + largest - 1) // largest)
            if len(selected) + lower >= len(best):
                return
            if sum(vectors[i][j] for i in available) < qty:
                return
            choices.append((len(available), j, available))
        _, _, available = min(choices)
        for i in sorted(available, key=lambda i: (-score(i, rem), i)):
            search(selected | {i}, subtract(rem, vectors[i]))
            if aborted:
                return
    if len(best) > 1:
        search(frozenset(), target)
    # Put scarce, irreplaceable supplies first within the selected plan.
    remaining = target
    pending = set(best)
    plan = []
    while pending:
        def priority(i):
            scarce = sum(min(remaining[j], vectors[i][j]) / target[j] / len(providers[j])
                         for j in range(len(keys)) if remaining[j] and vectors[i][j])
            return (scarce, score(i, remaining), -i)
        i = max(pending, key=priority)
        pending.remove(i)
        allocation = {k: min(q,v) for k,q,v in zip(keys,remaining,vectors[i]) if q and v}
        remaining = subtract(remaining, vectors[i])
        plan.append({**results[i], "planOrder": len(plan)+1, "planCollect": allocation,
                     "planOptimal": not aborted})
    return plan


def aggregate_sourcing(request, batches, *, make_plan=True):
    needs = request["needs"]
    stations = {}
    for rows, local in batches:
        for row in rows:
            if not isinstance(row, dict):
                continue
            key = re.sub(r"[^a-z0-9]", "", str(row.get("commodityName") or "").lower())
            if key not in needs or str(row.get("stationType") or "").casefold() == "fleetcarrier":
                continue
            stock, price, pad = row.get("stock"), row.get("buyPrice"), row.get("maxLandingPadSize")
            if type(stock) is not int or stock <= 0 or type(price) is not int or price <= 0:
                continue
            if type(pad) is not int or pad < request["pad"]:
                continue
            distance = 0 if local else row.get("distance")
            if type(distance) not in (float, int) or not math.isfinite(distance) or not 0 <= distance <= request["radius"]:
                continue
            station, system = row.get("stationName"), row.get("systemName")
            market = str(row.get("marketId") or "")
            if not station or not system or not market.isdigit():
                continue
            try:
                system = _validate_clipboard_system_name(system)
                stamp = datetime.fromisoformat(str(row.get("updatedAt") or "").replace("Z", "+00:00"))
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                age = (datetime.now(timezone.utc) - stamp).total_seconds()
                if age < -300 or (request["days"] and age > request["days"] * 86400):
                    continue
            except (ValueError, TypeError, OverflowError):
                continue
            arrival = row.get("distanceToArrival")
            if type(arrival) not in (float, int) or not math.isfinite(arrival) or arrival < 0:
                arrival = None
            item = stations.setdefault(market, {"station": str(station)[:180], "system": system,
                "distance": distance, "arrival": arrival, "pad": pad,
                "stationType": str(row.get("stationType") or "")[:80], "materials": {}})
            old = item["materials"].get(key)
            if old and old["updatedAt"] >= stamp.isoformat():
                continue
            item["materials"][key] = {"key": key, "name": needs[key]["name"], "need": needs[key]["quantity"],
                "stock": stock, "price": price, "updatedAt": stamp.isoformat(),
                "provider": row.get("_sourcingProvider", "Spansh")}
    results = []
    for item in stations.values():
        materials = sorted(item["materials"].values(), key=lambda r: r["name"].casefold())
        covered = sum(min(r["stock"], r["need"]) for r in materials)
        cost = sum(min(r["stock"], r["need"]) * r["price"] for r in materials)
        results.append({**item, "materials": materials, "covered": covered, "cost": cost,
            "averagePrice": round(cost / covered) if covered else None, "matched": len(materials),
            "updatedAt": min(r["updatedAt"] for r in materials)})
    # Plan over ALL returned candidates before limiting alternatives.
    plan = sourcing_collection_plan(results, needs) if make_plan else []
    # Return a bounded union of convenience, supply and price candidates.
    # Price is a weighted average for the offered subset, not a full-list quote.
    def convenience(r):
        return (-r["matched"], r["distance"], r["arrival"] if r["arrival"] is not None else math.inf, -r["covered"])
    ranked = [sorted(results, key=convenience)[:40],
              sorted(results, key=lambda r: (-r["covered"], *convenience(r)))[:40],
              sorted(results, key=lambda r: (r["averagePrice"], *convenience(r)))[:40]]
    unique = {(item["system"], item["station"]): item for item in plan}
    for group in ranked:
        for item in group:
            unique.setdefault((item["system"], item["station"]), item)
    return list(unique.values())



def historical_sourcing(request, failed_keys, *, standalone=False):
    """Separate same-system local observations; never allocate historical stock."""
    keys = sorted(set(failed_keys) & set(request["needs"]))
    if not keys:
        return []
    value={"system":request["system"], "keys":keys}
    response = local_intelligence("local_market",value,standalone=True) if standalone else local_intelligence("local_market",value)
    rows = response.get("result") if response.get("ok") is True else None
    if not isinstance(rows,list):
        return []
    allowed_types = {"coriolis","coriolisstarport","orbis","orbisstarport","ocellus","ocellusstarport",
        "outpost","asteroidbase","planetaryport","planetaryoutpost","surfaceport","surfaceoutpost",
        "settlement","surfacesettlement","dockableplanetstation","dodec","dodecstarport"}
    filtered = []
    for row in rows[:480]:
        if (not isinstance(row,dict) or row.get("commodityName") not in keys
                or str(row.get("systemName") or "").casefold() != request["system"].casefold()
                or re.sub(r"[^a-z0-9]","",str(row.get("stationType") or "").casefold()) not in allowed_types
                or not re.fullmatch(r"[0-9]{1,20}",str(row.get("systemAddress") or ""))):
            continue
        filtered.append({**row,"distance":0,"distanceToArrival":None,
                         "_sourcingProvider":"Local Scout observation"})
    return aggregate_sourcing(request, [(filtered, False)], make_plan=False)

# Ship deck: fixed single-action catalog, read-only game bindings, and local
# foreground-checked keyboard delivery. One bounded camera-only photo preset;
# no arbitrary macros, unattended input or server-side repeat loops.
DECK_ACTIONS = (
    ("SetSpeedZero","0%","Navigation","Throttle","ship"),
    ("SetSpeed25","25%","Navigation","Throttle","ship"),
    ("SetSpeed50","50%","Navigation","Throttle","ship"),
    ("SetSpeed75","75%","Navigation","Throttle","ship"),
    ("SetSpeed100","100%","Navigation","Throttle","ship"),
    ("UseBoostJuice","Boost","Navigation","Flight","ship"),
    ("Supercruise","Supercruise","Navigation","Flight","ship"),
    ("Hyperspace","Hyperspace jump","Navigation","Flight","ship"),
    ("HyperSuperCombination","Toggle FSD","Navigation","Flight","ship"),
    ("GalaxyMapOpen","Galaxy map","Navigation","Navigation","ship"),
    ("SystemMapOpen","System map","Navigation","Navigation","ship"),
    ("SelectTarget","Target ahead","Navigation","Navigation","ship"),
    ("LandingGearToggle","Landing gear","Navigation","Landing","ship"),
    ("ShipSpotLightToggle","Lights","Navigation","Landing","ship"),
    ("ToggleFlightAssist","Flight assist","Navigation","Landing","ship"),
    ("FocusLeftPanel","Left panel","Navigation","Docking / ship menus","general"),
    ("FocusRightPanel","Right panel","Navigation","Docking / ship menus","general"),
    ("CyclePreviousPanel","Previous tab","Navigation","Docking / ship menus","general"),
    ("CycleNextPanel","Next tab","Navigation","Docking / ship menus","general"),
    ("UI_Up","Up","Navigation","Docking / ship menus","general"),
    ("UI_Down","Down","Navigation","Docking / ship menus","general"),
    ("UI_Left","Left","Navigation","Docking / ship menus","general"),
    ("UI_Right","Right","Navigation","Docking / ship menus","general"),
    ("UI_Select","Select","Navigation","Docking / ship menus","general"),
    ("UI_Back","Back","Navigation","Docking / ship menus","general"),
    ("HeadLookToggle","Headlook","Camera","View","general"),
    ("HeadLookReset","Reset headlook","Camera","View","general"),
    ("CameraSuiteToggle","Camera suite","Camera","View","general"),
    ("VanityCameraScrollLeft","Previous camera","Camera","View","general"),
    ("VanityCameraScrollRight","Next camera","Camera","View","general"),
    ("ToggleFreeCam","Enter free camera","Camera","Free camera","general"),
    ("QuitCamera","Exit free camera","Camera","Free camera","general"),
    ("FixCameraRelativeToggle","Attach / detach camera","Camera","Free camera","general"),
    ("ToggleAdvanceMode","Camera / ship controls","Camera","Free camera","general"),
    ("FreeCamToggleHUD","Toggle camera HUD","Camera","Free camera","general"),
    ("FreeCamSpeedDec","Decrease speed","Camera","Speed","general"),
    ("FreeCamSpeedInc","Increase speed","Camera","Speed","general"),
    ("DeployHardpointToggle","Hardpoints","Combat","Ship systems","ship"),
    ("PlayerHUDModeToggle","Combat / analysis","Combat","Ship systems","ship"),
    ("CycleFireGroupNext","Next fire group","Combat","Ship systems","ship"),
    ("CycleFireGroupPrevious","Previous fire group","Combat","Ship systems","ship"),
    ("SelectHighestThreat","Highest threat","Combat","Targeting","ship"),
    ("CycleNextHostileTarget","Next hostile","Combat","Targeting","ship"),
    ("CycleNextSubsystem","Next subsystem","Combat","Targeting","ship"),
    ("CyclePreviousSubsystem","Previous subsystem","Combat","Targeting","ship"),
    ("IncreaseSystemsPower","Systems pips","Combat","Power distributor","ship"),
    ("IncreaseEnginesPower","Engines pips","Combat","Power distributor","ship"),
    ("IncreaseWeaponsPower","Weapons pips","Combat","Power distributor","ship"),
    ("ResetPowerDistribution","Reset pips","Combat","Power distributor","ship"),
    ("DeployHeatSink","Heat sink","AX","Thermal management","ship"),
    ("ToggleSilentRunning","Silent running","AX","Thermal management","ship"),
    ("UseShieldCell","Shield cell","AX","Defense","ship"),
)
DECK_IDS = {row[0] for row in DECK_ACTIONS}
DECK_KEYS = {**{chr(i):i for i in range(65,91)}, **{str(i):48+i for i in range(10)},
    **{f"F{i}":111+i for i in range(1,25)}, **{f"NUMPAD{i}":96+i for i in range(10)},
    "LSHIFT":0xA0,"RSHIFT":0xA1,"LCTRL":0xA2,"RCTRL":0xA3,"LALT":0xA4,"RALT":0xA5,
    "SPACE":0x20,"TAB":9,"RETURN":13,"ESCAPE":27,"BACKSPACE":8,
    "UP":0x26,"DOWN":0x28,"LEFT":0x25,"RIGHT":0x27,"INSERT":0x2D,"DELETE":0x2E,
    "HOME":0x24,"END":0x23,"PAGEUP":0x21,"PAGEDOWN":0x22,
    "MINUS":0xBD,"EQUALS":0xBB,"COMMA":0xBC,"PERIOD":0xBE,"SLASH":0xBF,
    "BACKSLASH":0xDC,"SEMICOLON":0xBA,"APOSTROPHE":0xDE,"GRAVE":0xC0,
    "LEFTBRACKET":0xDB,"RIGHTBRACKET":0xDD,"NUMPADADD":0x6B,"NUMPADSUBTRACT":0x6D,
    "NUMPADMULTIPLY":0x6A,"NUMPADDIVIDE":0x6F,"NUMPADDECIMAL":0x6E}
DECK_MODIFIERS = {"LSHIFT","RSHIFT","LCTRL","RCTRL","LALT","RALT"}
DECK_ALIASES = {"CTRL":"LCTRL","CONTROL":"LCTRL","SHIFT":"LSHIFT","ALT":"LALT",
    "LEFTCONTROL":"LCTRL","RIGHTCONTROL":"RCTRL","LEFTSHIFT":"LSHIFT","RIGHTSHIFT":"RSHIFT",
    "LEFTALT":"LALT","RIGHTALT":"RALT","ENTER":"RETURN","ESC":"ESCAPE","BACK":"BACKSPACE",
    "PGUP":"PAGEUP","PGDN":"PAGEDOWN","TILDE":"GRAVE","GRAVEACCENT":"GRAVE",
    "NUMPADPLUS":"NUMPADADD","NUMPADMINUS":"NUMPADSUBTRACT","NUMPADSTAR":"NUMPADMULTIPLY",
    "NUMPADSLASH":"NUMPADDIVIDE","NUMPADPERIOD":"NUMPADDECIMAL",
    "UPARROW":"UP","DOWNARROW":"DOWN","LEFTARROW":"LEFT","RIGHTARROW":"RIGHT",
    "ARROWUP":"UP","ARROWDOWN":"DOWN","ARROWLEFT":"LEFT","ARROWRIGHT":"RIGHT",
    "DEL":"DELETE","INS":"INSERT"}
# Explicit physical set-1 scan codes for the dedicated navigation cluster.
# The same low bytes on the numpad are NOT extended keys.
DECK_EXTENDED_NAV_SCANS = {"INSERT":0x52,"DELETE":0x53,"HOME":0x47,"END":0x4F,
    "PAGEUP":0x49,"PAGEDOWN":0x51,"UP":0x48,"DOWN":0x50,"LEFT":0x4B,"RIGHT":0x4D}
DECK_NUMPAD_SCANS = {"NUMPAD0":0x52,"NUMPAD1":0x4F,"NUMPAD2":0x50,"NUMPAD3":0x51,
    "NUMPAD4":0x4B,"NUMPAD5":0x4C,"NUMPAD6":0x4D,"NUMPAD7":0x47,"NUMPAD8":0x48,
    "NUMPAD9":0x49,"NUMPADDECIMAL":0x53}
def deck_key(value):
    value = str(value or "").strip().upper().removeprefix("KEY_")
    value = re.sub(r"^NUMPAD_(?=[0-9]$|ADD$|SUBTRACT$|MULTIPLY$|DIVIDE$|DECIMAL$)", "NUMPAD", value)
    return DECK_ALIASES.get(value, value)

def deck_chord(value):
    if not isinstance(value, str) or len(value)>100:
        raise ValueError("invalid_keyboard_binding")
    parts = [deck_key(k) for k in value.split("+")]
    if (not 1<=len(parts)<=4 or len(set(parts))!=len(parts) or
        any(k not in DECK_KEYS for k in parts) or any(k not in DECK_MODIFIERS for k in parts[:-1])):
        raise ValueError("invalid_keyboard_binding")
    # Exclude OS/application shortcuts; do not deliver arbitrary system commands.
    if any(k in {"LALT","RALT"} for k in parts[:-1]) and parts[-1] in {"TAB","F4","ESCAPE","SPACE"}:
        raise ValueError("system_shortcut_not_allowed")
    if any(k in {"LCTRL","RCTRL"} for k in parts[:-1]) and parts[-1] in {"ESCAPE","DELETE"}:
        raise ValueError("system_shortcut_not_allowed")
    return "+".join(parts)

def deck_parse_binding(node):
    if node is None:
        return ""
    for name in ("Primary","Secondary"):
        key = node.find(name)
        if key is None or key.get("Device")!="Keyboard":
            continue
        mods = key.findall("Modifier")
        if any(m.get("Device")!="Keyboard" for m in mods):
            continue
        try:
            return deck_chord("+".join([m.get("Key","") for m in mods]+[key.get("Key","")]))
        except ValueError:
            continue
    return ""

def deck_bindings(folder):
    import xml.etree.ElementTree as ET
    folder = Path(folder)
    presets = []
    for filename in ("StartPreset.4.start","StartPreset.start"):
        try:
            presets = (folder/filename).read_text(encoding="utf-8-sig").splitlines()
            if presets:
                break
        except (OSError, UnicodeError):
            continue
    presets = [p.strip() for p in presets]
    if not presets:
        return {}, "Active preset not found; map controls manually."
    # Odyssey: general, ship, SRV, on foot. Legacy: single shared preset.
    active = {"general":presets[0],"ship":presets[1] if len(presets)>1 else presets[0]}
    roots = {}
    for path in folder.glob("*.binds"):
        try:
            if path.stat().st_size>2_000_000:
                continue
            root = ET.parse(path).getroot()
            name = root.get("PresetName","")
            for group, preset in active.items():
                if name!=preset and path.stem!=preset:
                    continue
                version = tuple(int(root.get(k,"0")) for k in ("MajorVersion","MinorVersion"))
                roots.setdefault(group,[]).append((version,root))
        except (OSError, ET.ParseError, ValueError):
            continue
    selected = {}
    for group, matches in roots.items():
        matches.sort(key=lambda r:r[0],reverse=True)
        if len(matches)==1 or matches[0][0]>matches[1][0]:
            selected[group]=matches[0][1]
    bindings={}
    for action,_,_,_,group in DECK_ACTIONS:
        root=selected.get(group)
        if root is not None:
            # The real ship camera suite XML tag is PhotoCameraToggle.
            # Preserve our stable action ID and legacy manual overrides.
            chord=deck_parse_binding(root.find("PhotoCameraToggle")) if action=="CameraSuiteToggle" else ""
            if not chord:
                chord=deck_parse_binding(root.find(action))
            if chord:
                bindings[action]=chord
    return bindings, "General: "+active["general"]+" · Ship: "+active["ship"]+(" · Some active files unavailable or ambiguous" if len(selected)<2 else "")

def deck_photo_plan(speed_steps, enter_free):
    if type(speed_steps) is not int or not 0 <= speed_steps <= 8 or type(enter_free) is not bool:
        raise ValueError("invalid_photo_setup_options")
    return ([("CameraSuiteToggle", 0.55)] +
            ([("ToggleFreeCam", 0.40)] if enter_free else []) +
            [("FreeCamToggleHUD", 0.18), ("ToggleAdvanceMode", 0.18)] +
            [("FreeCamSpeedInc", 0.16)] * speed_steps)


def deck_photo_setup(bindings, requested, speed_steps, enter_free):
    plan = deck_photo_plan(speed_steps, enter_free)
    required = {key for key, _ in plan}
    if not isinstance(requested, dict) or set(requested) != required:
        raise ValueError("photo_setup_bindings_changed")
    for key in required:
        if not bindings.get(key):
            raise ValueError("photo_setup_unmapped_" + key)
        if requested[key] != bindings[key]:
            raise ValueError("binding_changed_refresh_deck")
    # Check all chords before sending anything, then preserve the original
    # foreground window across the entire finite sequence.
    hwnd = deck_active_window()
    if not hwnd:
        raise ValueError("elite_must_be_in_foreground")
    for index, (key, delay) in enumerate(plan):
        if deck_active_window() != hwnd:
            raise ValueError("photo_setup_stopped_focus_changed")
        deck_send(bindings[key])
        if index + 1 < len(plan):
            time.sleep(delay)
    return {"ok":True,"sent":"photo_setup","steps":len(plan)}


def deck_active_window():
    if sys.platform!="win32":
        return None
    user=ctypes.windll.user32
    kernel=ctypes.windll.kernel32
    user.GetForegroundWindow.restype=wintypes.HWND
    user.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    hwnd=user.GetForegroundWindow()
    pid=wintypes.DWORD()
    if not hwnd or not user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid)):
        return None
    handle=kernel.OpenProcess(0x1000,False,pid.value)
    if not handle:
        return None
    try:
        size=wintypes.DWORD(32768)
        buf=ctypes.create_unicode_buffer(size.value)
        if kernel.QueryFullProcessImageNameW(handle,0,buf,ctypes.byref(size)) and Path(buf.value).name.casefold()=="elitedangerous64.exe":
            return hwnd
    finally:
        kernel.CloseHandle(handle)
    return None

def deck_scan_code(key, map_virtual_key):
    if key in DECK_EXTENDED_NAV_SCANS:
        return DECK_EXTENDED_NAV_SCANS[key], 0x0009  # SCANCODE | EXTENDEDKEY
    if key in DECK_NUMPAD_SCANS:
        return DECK_NUMPAD_SCANS[key], 0x0008
    scan = map_virtual_key(DECK_KEYS[key], 4)
    if not scan:
        raise ValueError("unsupported_keyboard_key")
    return scan & 255, 8 | (1 if scan >> 8 == 0xE0 else 0)

def deck_send(chord):
    if sys.platform!="win32":
        raise ValueError("windows_input_required")
    keys=deck_chord(chord).split("+")
    user=ctypes.windll.user32
    hwnd=deck_active_window()
    if not hwnd:
        raise ValueError("elite_must_be_in_foreground")
    if any(user.GetAsyncKeyState(DECK_KEYS[k])&0x8000 for k in set(keys)|DECK_MODIFIERS):
        raise ValueError("release_held_keyboard_keys")
    ptr=ctypes.c_size_t
    class KEYBD(ctypes.Structure):
        _fields_=[("vk",wintypes.WORD),("scan",wintypes.WORD),("flags",wintypes.DWORD),("time",wintypes.DWORD),("extra",ptr)]
    class MOUSE(ctypes.Structure):
        _fields_=[("x",wintypes.LONG),("y",wintypes.LONG),("data",wintypes.DWORD),("flags",wintypes.DWORD),("time",wintypes.DWORD),("extra",ptr)]
    class HARDWARE(ctypes.Structure):
        _fields_=[("message",wintypes.DWORD),("low",wintypes.WORD),("high",wintypes.WORD)]
    class PAYLOAD(ctypes.Union):
        _fields_=[("keyboard",KEYBD),("mouse",MOUSE),("hardware",HARDWARE)]
    class INPUT(ctypes.Structure):
        _fields_=[("kind",wintypes.DWORD),("payload",PAYLOAD)]
    user.MapVirtualKeyW.argtypes=[wintypes.UINT,wintypes.UINT]
    user.MapVirtualKeyW.restype=wintypes.UINT
    user.SendInput.argtypes=[wintypes.UINT,ctypes.POINTER(INPUT),ctypes.c_int]
    user.SendInput.restype=wintypes.UINT
    scans=[deck_scan_code(key,user.MapVirtualKeyW) for key in keys]
    def event(scan,flags,up=False):
        item=INPUT(1,PAYLOAD(keyboard=KEYBD(0,scan,flags|(2 if up else 0),0,0)))
        return user.SendInput(1,ctypes.byref(item),ctypes.sizeof(INPUT))==1
    pressed=[]
    release_failed=False
    try:
        for scan,flags in scans:
            if deck_active_window()!=hwnd:
                raise ValueError("elite_focus_changed")
            if not event(scan,flags):
                raise ValueError("windows_input_blocked")
            pressed.append((scan,flags))
        # Allow cockpit UI polling to register dedicated navigation keys.
        time.sleep(0.15 if keys[-1] in DECK_EXTENDED_NAV_SCANS else 0.08)
    finally:
        for scan,flags in reversed(pressed):
            if not event(scan,flags,True):
                release_failed=True
    if release_failed:
        raise ValueError("key_release_failed")
    if deck_active_window()!=hwnd:
        raise ValueError("elite_focus_changed")


def bounty_issuer_amounts(event, key, total):
    """Independently validate the local bridge's optional issuer attribution."""
    rows = event.get(key)
    if not isinstance(rows, list) or not 0 < len(rows) <= 64:
        return None
    amounts = {}
    for row in rows:
        if not isinstance(row, dict):
            return None
        name, amount = row.get("faction"), row.get("amount")
        if (not isinstance(name, str) or not name.strip() or len(name) > 180
                or type(amount) is not int or not 0 < amount <= 9007199254740991):
            return None
        key = name.strip().casefold()
        amounts[key] = amounts.get(key, 0) + amount
    return amounts if sum(amounts.values()) == total <= 9007199254740991 else None


def bounty_faction_scope(state):
    obs = hud_journal_system(state)
    name, commander = obs.get("controllingFaction"), state.get("commander")
    if isinstance(name, str) and name.strip() and len(name) <= 180 and isinstance(commander, str) and commander.strip():
        return (commander.strip().casefold(), str(obs["address"]), name.strip())
    return None


def update_faction_bounties(ledger, event, total, old_amount, new_amount):
    """Lower-bound observed balances only; never allocate unattributed vouchers."""
    owner = event.get("commander")
    owner = owner.strip().casefold() if isinstance(owner, str) else ""
    prior = ledger.get("factions")
    prior = prior if isinstance(prior, dict) else {}
    same = bool(owner and prior.get("commander") == owner)
    raw = prior.get("balances") if same else None
    balances = {k:v for k,v in raw.items() if isinstance(k,str) and len(k)<=180 and type(v) is int and 0<v<=9007199254740991} if isinstance(raw,dict) else {}
    partial = prior.get("partial") is True if same else bool(old_amount or prior.get("partial") is True)
    kind = event.get("type")
    amounts = bounty_issuer_amounts(event, "factionRewards" if kind=="bounty.awarded" else "factionRedemptions", total)
    if not owner:
        balances, partial = {}, True
    elif kind == "ship.died" or not new_amount:
        balances, partial = {}, False
    elif kind == "bounty.awarded":
        if amounts is None:
            partial = True
        elif len(set(balances) | set(amounts)) <= 512:
            for k,v in amounts.items():
                balances[k] = balances.get(k,0)+v
        else:
            partial = True
    elif kind == "bounty.redeemed":
        if amounts is None:
            balances, partial = {}, True
        else:
            for k,v in amounts.items():
                if v > balances.get(k,0):
                    partial = True
                if k in balances:
                    balances[k] = max(0,balances[k]-v)
            balances = {k:v for k,v in balances.items() if v}
    if sum(balances.values()) > new_amount:
        balances, partial = {}, True
    return {"commander":owner,"balances":balances,"partial":partial}


# Manual session targets and private saved destinations are independent of
# mining and the galaxy route director. No additional Status.json reads.
def coordinate_number(value, low, high):
    if type(value) not in (int, float) or not low <= value <= high:
        return None
    return float(value)


def surface_coordinate_owner(state):
    session, commander = state.get("sessionId"), state.get("commander")
    if not isinstance(session, str) or not session or not isinstance(commander, str) or not commander.strip():
        return None
    return session, commander.casefold()


def surface_coordinate_fix(state, connected, age, now):
    if not connected or type(age) not in (int, float) or not 0 <= age <= 5:
        return None
    owner = surface_coordinate_owner(state)
    system, fix, read = (state.get(k) for k in ("system", "surfaceDisplay", "surfaceRead"))
    if not owner or not all(isinstance(x, dict) for x in (system, fix, read)):
        return None
    name, address, body = system.get("name"), str(system.get("address") or ""), fix.get("bodyName")
    if (not isinstance(name, str) or not name or not re.fullmatch(r"[0-9]{1,20}", address) or int(address) <= 0
            or not isinstance(body, str) or not body.casefold().startswith((name+" ").casefold())
            or str(fix.get("systemAddress") or "") != address or fix.get("hasLatLong") is not True):
        return None
    lat = coordinate_number(fix.get("latitude"), -90, 90)
    lon = coordinate_number(fix.get("longitude"), -180, 180)
    mode = read.get("state")
    if lat is None or lon is None or mode not in ("live", "brief_surface_gap", "clock_lead_display_only"):
        return None
    try:
        timestamp = datetime.fromisoformat(fix["surfaceObservedAt"].replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            return None
        lag = now-timestamp.timestamp()
    except (KeyError, AttributeError, TypeError, ValueError, OSError, OverflowError):
        return None
    if not -2 <= lag <= 30 or (lag < 0 and mode != "clock_lead_display_only"):
        return None
    scope = (*owner, address, body.casefold())
    context = hashlib.sha256(json.dumps(scope, ensure_ascii=False).encode()).hexdigest()[:32]
    retained = read.get("retainedFields")
    retained = retained if isinstance(retained, list) else []
    return {"owner": owner, "scope": scope, "context": context, "system": name, "body": body,
            "latitude": lat, "longitude": lon, "heading": coordinate_number(fix.get("heading"), 0, 360),
            "radius": coordinate_number(fix.get("planetRadius"), 1, 1e10),
            "live": mode == "live" and lag >= 0, "retained": retained}


def surface_coordinate_solution(lat, lon, target_lat, target_lon, radius=None, heading=None):
    """Great-circle initial bearing and arc length, not slant distance."""
    a, b = math.radians(lat), math.radians(target_lat)
    delta = math.radians((target_lon-lon+180) % 360-180)
    y = math.sin(delta)*math.cos(b)
    x = math.cos(a)*math.sin(b)-math.sin(a)*math.cos(b)*math.cos(delta)
    dot = math.sin(a)*math.sin(b)+math.cos(a)*math.cos(b)*math.cos(delta)
    cross = math.hypot(x, y)
    angle = math.atan2(cross, dot)
    # Coincident or antipodal points have no unique initial course.
    bearing = math.degrees(math.atan2(y, x)) % 360 if cross > 1e-12 and abs(lat) < 90 else None
    relative = (bearing-heading+180) % 360-180 if bearing is not None and heading is not None else None
    return {"distance": angle*radius if radius is not None else None,
            "bearing": bearing, "relative": relative}



SURFACE_DESTINATION_CATEGORIES = ("General", "Mining", "Exploration", "Scenic", "Colonization", "Canyon", "Landing site", "Racing")
SURFACE_DESTINATION_FIELDS = {"id", "system", "systemAddress", "body", "name", "latitude", "longitude",
                              "arrivalRadius", "category", "notes", "favorite"}
SURFACE_DESTINATION_LIMIT = 100
SURFACE_DESTINATION_BYTES = 256 * 1024


def _destination_text(value, limit, *, required=False):
    return (isinstance(value, str) and len(value) <= limit
            and (not required or bool(value.strip()))
            and all(c.isprintable() for c in value))


def _destination_row(value):
    """Canonical persistent record. No session IDs, credentials or telemetry."""
    if not isinstance(value, dict) or set(value) != SURFACE_DESTINATION_FIELDS:
        raise ValueError("invalid_saved_destination")
    if (not isinstance(value["id"],str) or not re.fullmatch(r"[0-9a-f]{32}",value["id"])
            or not _destination_text(value["system"],120,required=True)
            or not _destination_text(value["body"],180,required=True)
            or not value["body"].casefold().startswith((value["system"]+" ").casefold())
            or not isinstance(value["systemAddress"],str)
            or not re.fullmatch(r"[0-9]{1,20}",value["systemAddress"])
            or not 0<int(value["systemAddress"])<2**64
            or not _destination_text(value["name"],80,required=True)
            or not _destination_text(value["notes"],500)
            or value["category"] not in SURFACE_DESTINATION_CATEGORIES
            or type(value["favorite"]) is not bool):
        raise ValueError("invalid_saved_destination")
    coords = {k:coordinate_number(value[k],low,high) for k,low,high in
              (("latitude",-90,90),("longitude",-180,180),("arrivalRadius",1,10000))}
    if None in coords.values():
        raise ValueError("invalid_saved_destination")
    return {**value, **coords}


class SurfaceDestinationStore:
    """HUD is the sole writer. Private, commander-scoped, bounded atomic files.

    A malformed file fails closed: it is not treated as an empty library.
    Read on commander change or explicit refresh, not on the telemetry tick.
    """
    def __init__(self, root):
        self.root=Path(root)
        self.owner=None
        self.rows=None
        self.problem=""
        self.disk_revision=None

    def _path(self, owner):
        digest=hashlib.sha256(owner.encode("utf-8")).hexdigest()
        return self.root/(digest+".json")

    @staticmethod
    def _revision(raw):
        return hashlib.sha256(raw).hexdigest()

    @staticmethod
    def _read(path):
        try:
            if path.is_symlink() or path.parent.is_symlink():
                raise OSError("linked surface destination file")
            if path.exists() and not path.is_file():
                raise OSError("surface destination path is not a regular file")
            with path.open("rb") as source:
                raw=source.read(SURFACE_DESTINATION_BYTES+1)
        except FileNotFoundError:
            return None
        if len(raw)>SURFACE_DESTINATION_BYTES:
            raise ValueError("surface_destination_file_too_large")
        return raw

    def load(self, owner, *, refresh=False):
        if owner==self.owner and not refresh:
            return
        self.owner=owner
        self.rows=None
        self.problem=""
        self.disk_revision=None
        try:
            raw=self._read(self._path(owner))
            if raw is None:
                self.rows=[]
                return
            data=json.loads(raw)
            if (not isinstance(data,dict) or set(data)!={"schema","destinations"}
                    or type(data["schema"]) is not int or data["schema"]!=1
                    or not isinstance(data["destinations"],list)
                    or len(data["destinations"])>SURFACE_DESTINATION_LIMIT):
                raise ValueError("invalid_surface_destination_file")
            rows=[_destination_row(row) for row in data["destinations"]]
            if len({row["id"] for row in rows})!=len(rows):
                raise ValueError("duplicate_surface_destination")
            self.rows=rows
            self.disk_revision=self._revision(raw)
        except (OSError, ValueError, TypeError, RecursionError, UnicodeError):
            self.problem="Saved destinations unavailable; existing file preserved."

    def revision(self):
        if self.rows is None:return None
        return self.disk_revision or "empty"

    def save(self, owner, revision, rows):
        if owner!=self.owner or self.rows is None or revision!=self.revision():
            raise ValueError("saved_destinations_changed_refresh")
        rows=[_destination_row(row) for row in rows]
        if len(rows)>SURFACE_DESTINATION_LIMIT:
            raise ValueError("saved_destination_limit_reached")
        if len({row["id"] for row in rows})!=len(rows):
            raise ValueError("duplicate_surface_destination")
        raw=json.dumps({"schema":1,"destinations":rows},ensure_ascii=True,allow_nan=False,
                       separators=(",",":")).encode("ascii")
        if len(raw)>SURFACE_DESTINATION_BYTES:
            raise ValueError("saved_destination_limit_reached")
        path=self._path(owner)
        tmp=None
        try:
            self.root.mkdir(parents=True,exist_ok=True)
            current=self._read(path)
            if (self._revision(current) if current is not None else None)!=self.disk_revision:
                self.load(owner,refresh=True)
                raise ValueError("saved_destinations_changed_refresh")
            fd,tmp=tempfile.mkstemp(prefix=".surface-",suffix=".tmp",dir=self.root)
            with os.fdopen(fd,"wb") as stream:
                stream.write(raw);stream.flush();os.fsync(stream.fileno())
            os.replace(tmp,path)
            tmp=None
        except OSError as exc:
            raise ValueError("saved_destination_write_failed") from exc
        finally:
            if tmp is not None:
                try:os.unlink(tmp)
                except OSError:pass
        self.rows=rows
        self.disk_revision=self._revision(raw)


def _surface_owner_context(state, connected, age):
    owner=surface_coordinate_owner(state)
    if not owner or not connected or type(age) not in (int,float) or not 0<=age<=5:
        return None
    return hashlib.sha256(json.dumps(owner,ensure_ascii=False).encode("utf-8")).hexdigest()[:32]


class SurfaceCoordinateNavigation:
    def __init__(self, storage_root=None):
        self.target = None
        self.saved = SurfaceDestinationStore(storage_root) if storage_root is not None else None

    def observe_owner(self, state):
        owner = surface_coordinate_owner(state)
        if self.target and owner != self.target["owner"]:
            self.target = None

    def view(self, state, connected, age, now, *, include_saved=False):
        if connected:
            self.observe_owner(state)
        fix = surface_coordinate_fix(state, connected, age, now)
        result = {"context": fix["context"] if fix and fix["live"] else None,
                  "body": fix["body"] if fix else None, "target": None, "guidance": None}
        if include_saved and self.saved is not None:
            context=_surface_owner_context(state,connected,age)
            result.update(ownerContext=context,savedDestinations=[],savedRevision=None,savedProblem="")
            if context:
                self.saved.load(surface_coordinate_owner(state)[1])
                result.update(savedDestinations=copy.deepcopy(self.saved.rows or []),
                              savedRevision=self.saved.revision(),savedProblem=self.saved.problem)
        target = self.target
        if not target or not connected or surface_coordinate_owner(state) != target["owner"]:
            return result
        result["target"] = {k: target[k] for k in ("name", "system", "body", "latitude", "longitude", "arrivalRadius")}
        if include_saved:
            result["target"].update(id=target["id"],savedId=target.get("savedId"))
        if not fix or fix["scope"] != target["scope"]:
            return result
        solved = surface_coordinate_solution(fix["latitude"], fix["longitude"], target["latitude"],
                                             target["longitude"], fix["radius"], fix["heading"])
        held = not fix["live"] or any(k in fix["retained"] for k in ("planetRadius", "heading"))
        arrived = not held and solved["distance"] is not None and solved["distance"] <= target["arrivalRadius"]
        result["guidance"] = {"id": target["id"], "name": target["name"], "system": target["system"],
                              "body": target["body"], "state": "arrived" if arrived else "held" if held else "active",
                              **{k: round(v, 2) if v is not None and k == "distance" else
                                 round(v, 3) if v is not None else None for k, v in solved.items()}}
        if result["guidance"]["bearing"] is not None:
            result["guidance"]["bearing"] %= 360
        if arrived:
            result["guidance"].update(bearing=None, relative=None)
        return result

    def control(self, body, state, connected, age, now):
        if not isinstance(body,dict):
            raise ValueError("invalid_surface_target_request")
        action = body.get("action")
        if action in ("save","update","delete","select","refresh"):
            return self.saved_control(body,state,connected,age,now)
        if action == "clear" and set(body)=={"action","ownerContext","targetId"}:
            if not _surface_owner_context(state,connected,age) or body["ownerContext"]!=_surface_owner_context(state,connected,age):
                raise ValueError("surface_commander_or_session_changed")
            if not self.target or self.target["owner"]!=surface_coordinate_owner(state) or self.target["id"]!=body["targetId"]:
                raise ValueError("surface_target_changed")
            self.target=None
            return {"ok":True}
        if action == "clear" and set(body) == {"action"}:
            self.target = None
            return {"ok": True}
        if action != "set" or set(body) != {"action", "context", "name", "latitude", "longitude", "arrivalRadius"}:
            raise ValueError("invalid_surface_target_request")
        fix = surface_coordinate_fix(state, connected, age, now)
        if not fix or not fix["live"] or body["context"] != fix["context"]:
            raise ValueError("surface_body_changed_or_position_unavailable")
        lat, lon, radius = (coordinate_number(body[k], lo, hi) for k, lo, hi in
                            (("latitude", -90, 90), ("longitude", -180, 180), ("arrivalRadius", 1, 10000)))
        name = body["name"]
        if (lat is None or lon is None or radius is None or not isinstance(name, str)
                or len(name) > 80 or any(ord(c) < 32 or ord(c) == 127 for c in name)):
            raise ValueError("invalid_surface_target")
        self.target = {k: fix[k] for k in ("owner", "scope", "system", "body")}
        self.target.update(id=secrets.token_hex(16), name=name.strip() or "Surface waypoint",
                           latitude=lat, longitude=lon, arrivalRadius=radius)
        return {"ok": True}

    def saved_control(self, body, state, connected, age, now):
        """One writer and one session target for every explicit input surface."""
        if self.saved is None:
            raise ValueError("saved_destinations_unavailable")
        owner=surface_coordinate_owner(state)
        context=_surface_owner_context(state,connected,age)
        if not context or body.get("ownerContext")!=context:
            raise ValueError("surface_commander_or_session_changed")
        self.observe_owner(state)
        action=body["action"]
        common={"action","ownerContext"}
        if action=="refresh" and set(body)==common:
            self.saved.load(owner[1],refresh=True)
            if self.saved.rows is None:raise ValueError("saved_destinations_unavailable")
            return {"ok":True}
        self.saved.load(owner[1])
        if self.saved.rows is None:
            raise ValueError("saved_destinations_unavailable")
        if body.get("savedRevision")!=self.saved.revision():
            raise ValueError("saved_destinations_changed_refresh")
        common.add("savedRevision")
        fields={"name","latitude","longitude","arrivalRadius","category","notes","favorite"}
        rows=self.saved.rows
        if action=="save" and set(body)==common|fields|{"context"}:
            fix=surface_coordinate_fix(state,connected,age,now)
            if not fix or not fix["live"] or body["context"]!=fix["context"]:
                raise ValueError("surface_body_changed_or_position_unavailable")
            row=_destination_row({"id":secrets.token_hex(16),"system":fix["system"],
                "systemAddress":fix["scope"][2],"body":fix["body"],**{k:body[k] for k in fields}})
            self.saved.save(owner[1],body["savedRevision"],[*rows,row])
            return {"ok":True,"id":row["id"]}
        item=next((row for row in rows if row["id"]==body.get("id")),None)
        if item is None:
            raise ValueError("saved_destination_not_found")
        if action=="select" and set(body)==common|{"id"}:
            # Selection can be made from another system. A matching, verified
            # body fix is still required to generate any compass guidance.
            self.target={"owner":owner,"scope":(*owner,item["systemAddress"],item["body"].casefold()),
                "id":secrets.token_hex(16),"savedId":item["id"],
                **{k:item[k] for k in ("name","system","body","latitude","longitude","arrivalRadius")}}
            return {"ok":True}
        if action=="update" and set(body)==common|fields|{"id"}:
            row=_destination_row({**item,**{k:body[k] for k in fields}})
            self.saved.save(owner[1],body["savedRevision"],[row if r["id"]==item["id"] else r for r in rows])
            # Keep the currently flown target stable; changes take effect on
            # explicit selection, rather than moving a target mid-flight.
            return {"ok":True}
        if action=="delete" and set(body)==common|{"id"}:
            self.saved.save(owner[1],body["savedRevision"],[r for r in rows if r["id"]!=item["id"]])
            if self.target and self.target.get("savedId")==item["id"]:
                self.target=None
            return {"ok":True}
        raise ValueError("invalid_saved_destination_request")


class MongrelHudApp:
    def __init__(self, store: LocalStore, controller_html: str):
        self.store = store
        self.controller_html = controller_html
        self.lock = threading.RLock()
        self.snapshot = ScoutSnapshot({})
        # A generation belongs to this HUD process, not the Scout session.
        # Revisions order samples even when HTTP handlers run concurrently.
        self.controller_generation = secrets.token_hex(16)
        self.controller_revision = 0
        self.navigation_arrival: dict[str, Any] = {}
        self.coordinate_navigation = SurfaceCoordinateNavigation(self.store.path.parent / "surface-destinations")
        self.deck_lock = threading.Lock()
        self.deck_binding_cache = None
        self.data_display_lock = threading.Lock()
        self.data_display_cache = {}
        self.trader_lock = threading.Lock()
        self.trader_cache = {}
        self.sourcing_lock = threading.RLock()
        self.sourcing_job = {}
        self.sourcing_cache = {}
        self.pin = f"{secrets.randbelow(1000000):06d}"
        self.overlay_visible = True
        self.root: tk.Tk | None = None
        self.panel_windows: dict[str, dict[str, Any]] = {}
        self.layout_revision = 0
        self.status_label: tk.Label | None = None
        self.profile_label: tk.Label | None = None
        self.pin_label: tk.Label | None = None
        self.paired_label: tk.Label | None = None
        self.update_label: tk.Label | None = None
        self.update_button: tk.Button | None = None
        self.update_lock = threading.RLock()
        self.update_status: dict[str, Any] = {"checking": False, "installing": False, "available": False, "version": None, "url": None, "digest": None, "error": ""}
        self.exit_for_update = threading.Event()
        self.voice_condition = threading.Condition()
        self.voice_worker_thread: threading.Thread | None = None
        self.voice_worker_starts = 0
        self.voice_pending: list[dict[str, Any]] = []
        self.voice_last_scheduled: dict[str, float] = {}
        self.voice_dialogue_history: dict[str, list[str]] = {}
        self.ambient_context_key = ""
        self.ambient_next_due = 0.0
        self.voice_runtime: dict[str, Any] = {"speaking": False, "lastCue": "", "lastRole": "", "lastAcousticProfile": "", "lastText": "", "lastSpokenAt": "", "lastError": "", "lastErrorAt": "", "lastRequestId": ""}
        self.voice_catalog: list[dict[str, str]] = []
        self.voice_catalog_error = ""
        self.voice_catalog_errors: dict[str, str] = {}
        self.voice_pack_lock = threading.RLock()
        self.voice_pack_status: dict[str, Any] = {
            "pack": "Kokoro",
            "installed": False,
            "active": False,
            "action": "",
            "phase": "checking",
            "progress": 0,
            "message": "Checking local neural voice pack…",
            "error": "",
            "downloadBytes": KOKORO_PACK_DOWNLOAD_BYTES,
            "installedBytes": 0,
        }
        self.run_bounty = 0
        self.run_faction_bounties = {}
        self.run_faction_commander = ""
        self.run_faction_partial = False
        self.run_kills = 0
        self.last_bounty = 0
        self.ocr_lock = threading.RLock()
        self.ocr_init_lock = threading.Lock()
        self.ocr_engine: Any = None
        self.ocr_status = {"available": OCR_AVAILABLE, "ready": False, "error": "" if OCR_AVAILABLE else "ocr_unavailable"}
        self.target_scan_finish = threading.Event()
        self.target_scan_status = {"active": False, "phase": "idle", "progress": 0, "message": "Ready", "error": ""}
        self.recent_targets: list[dict[str, Any]] = []
        self.restored_target_until = 0.0
        self.wanted_flash_until = 0.0
        self._wanted_flash_key = ""
        self._last_target_identity = ""
        self.mining_lock = threading.RLock()
        self.mining_sites: list[dict[str, Any]] = []
        with self.store.lock:
            cached_centers = self.store.data.get("miningCenters")
            cached_centers = cached_centers if isinstance(cached_centers, list) else []
        self.mining_centers: list[dict[str, Any]] = []
        for row in cached_centers:
            try:
                self.mining_centers.append(cached_mining_center(row))
            except ValueError:
                continue
        self.mining_centers_source = "cache" if self.mining_centers else "unavailable"
        self.mining_status = {"ok": False, "updatedAt": None, "error": "not_started"}
        threading.Thread(target=self._warm_ocr, name="MongrelHudOcrWarmup", daemon=True).start()
        threading.Thread(target=self._mining_sync_loop, name="MongrelHudMiningSync", daemon=True).start()
        threading.Thread(target=self._mining_publish_loop, name="MongrelHudMiningPublish", daemon=True).start()
        self.personal_mining_wake=threading.Event()
        self.personal_mining_problem=""
        threading.Thread(target=self._personal_mining_loop, name="MongrelPersonalMiningSync", daemon=True).start()
        self._restore_scheduled_voice()
        threading.Thread(target=self._refresh_voice_pack_status, name="MongrelHudVoicePackCheck", daemon=True).start()
        threading.Thread(target=self._voice_catalog_worker, name="MongrelHudVoiceCatalog", daemon=True).start()
        self._ensure_voice_worker()
        threading.Thread(target=self._ambient_voice_loop, name="MongrelHudAmbientVoice", daemon=True).start()

    def scout_state(self) -> dict[str, Any]:
        with self.lock:
            return json.loads(json.dumps(self.snapshot.data))

    def _scout_display_fields(self, *keys: str) -> dict[str, Any]:
        """Detached, fresh read of only the requested Controller display fields.

        Keep missing keys missing (especially surfaceDisplay). Never reuse a
        Controller's observation for commands, mining selection or authority.
        """
        with self.lock:
            data = self.snapshot.data
            return json.loads(json.dumps({key: data[key] for key in keys if key in data}))

    def _controller_mining_display_state(self) -> dict[str, Any]:
        return self._scout_display_fields("system", "status", "surfaceDisplay")

    def _scout_poll_count(self, key):
        # Fixed keys, aggregate counters only. No journal, exception text,
        # commander identities or credentials in the controller diagnostics.
        with self.lock:
            counts = getattr(self, "_scout_poll_counts", None)
            if counts is None:
                counts = self._scout_poll_counts = {}
            counts[key] = min(2**31-1, counts.get(key, 0)+1)

    def _read_scout_state(self):
        def read(timeout):
            with urllib.request.urlopen(SCOUT_STATE_URL, timeout=timeout) as response:
                data = json.load(response)
            if not isinstance(data,dict) or not isinstance(data.get("sessionId"),str) or not data["sessionId"]:
                raise ValueError("invalid_scout_snapshot")
            return data
        try:
            return read(1.0)
        except (TimeoutError, ConnectionResetError, BrokenPipeError,
                http.client.RemoteDisconnected, http.client.IncompleteRead, urllib.error.URLError) as exc:
            # HTTP errors (especially Scout's 503 invalidation) are NOT local
            # transport interruptions. Refused connections, malformed JSON,
            # and other explicit failures likewise fail closed.
            if not scout_transport_interrupted(exc):
                raise
            with self.lock:
                stamp = getattr(self,"last_scout_success_monotonic",None)
                retry = (self.snapshot.connected is True and type(stamp) in (int,float)
                         and 0<=time.monotonic()-stamp<=SCOUT_STATE_RETRY_MAX_AGE)
            if not retry:
                raise
            self._scout_poll_count("transportRetries")
            data = read(SCOUT_STATE_RETRY_TIMEOUT)
            self._scout_poll_count("transportRecovered")
            return data

    def _scout_display_catchup(self,exc):
        # A notified journal append is not an available command snapshot.
        # The only consumer of this short lease is the Advanced renderer.
        if not isinstance(exc,urllib.error.HTTPError) or exc.code!=503:
            return None
        try:
            detail=json.loads(exc.read(2048))
            if not isinstance(detail,dict) or detail.get("error")!="standalone_journal_catchup":
                return None
            return detail.get("sessionId")
        except (ValueError,TypeError,OSError):
            return None

    def poll_scout(self) -> None:
        failures = 0
        while True:
            try:
                data = self._read_scout_state()
                with self.lock:
                    same_session = self.snapshot.connected and self.snapshot.data.get("sessionId")==data["sessionId"]
                    previous = self.snapshot.data.get("navigation") if same_session else None
                    if not same_session:
                        self.navigation_arrival = {}
                    self._observe_navigation_arrival(previous, data)
                    if hasattr(self, "coordinate_navigation"):
                        self.coordinate_navigation.observe_owner(data)
                    self.snapshot = ScoutSnapshot(data, True, "")
                    self._presentation_pause_until = None
                    self._scout_wait_kind = "connected"
                    self.last_scout_success = time.time()
                    self.last_scout_success_monotonic = time.monotonic()
                failures = 0
                try:
                    self.poll_scout_events(data)
                except Exception:
                    with self.lock:
                        self.scout_event_status = "Event queue unavailable; retrying"
            except Exception as exc:
                idle_wait=scout_idle_wait(exc)
                failures = min(4,failures+1)
                catchup=self._scout_display_catchup(exc)
                with self.lock:
                    # Count one transition away from live data, not each
                    # routine offline poll. Unexpected response errors still
                    # appear in local diagnostic counters.
                    if self.snapshot.connected or not idle_wait:
                        self._scout_poll_count("stateFailures")
                    self._scout_wait_kind = "waiting" if idle_wait else "error"
                    stamp=getattr(self,"last_scout_success_monotonic",None)
                    now=time.monotonic()
                    scoped_catchup=isinstance(catchup,str) and catchup==self.snapshot.data.get("sessionId")
                    # A proven short socket interruption is not an explicit
                    # invalidation. Retain only marked passive presentation
                    # while reconnecting; never retain command/event authority.
                    transport_gap=scout_transport_interrupted(exc)
                    paused=((scoped_catchup or transport_gap)
                        and type(stamp) in (int,float) and 0<=now-stamp<=SCOUT_PRESENTATION_GRACE
                        and (self.snapshot.connected or getattr(self,"_presentation_pause_until",None) is not None))
                    self._presentation_pause_until=stamp+SCOUT_PRESENTATION_GRACE if paused else None
                    if paused:
                        failures=0
                    self.snapshot.connected = False
                    self._scout_event_probe = None
                    self.navigation_arrival = {}
                    self.snapshot.error = str(exc)
                    self.scout_event_status = ("Scout journal catch-up; telemetry paused" if scoped_catchup else "Local transport retry; telemetry paused") if paused else "Scout disconnected; event recovery pending"
            time.sleep(min(2.0,POLL_SECONDS*2**failures))

    def _observe_navigation_arrival(self, previous: Any, data: dict[str, Any]) -> None:
        """Detect a *confirmed* waypoint transition, not an ordinary FSD jump."""
        old = previous if isinstance(previous, dict) else {}
        nav = data.get("navigation") if isinstance(data.get("navigation"), dict) else {}
        if not (nav.get("active") or nav.get("completed")) or not old.get("routeId") or old.get("routeId") != nav.get("routeId"):
            return
        old_index, new_index = old.get("waypointIndex"), nav.get("waypointIndex")
        if (type(old_index) is not int or type(new_index) is not int
                or new_index != old_index + 1):
            return
        route = ((data.get("siteFeed") or {}).get("navigationRoute") or {})
        waypoints = route.get("waypoints") if isinstance(route, dict) else None
        if not isinstance(waypoints, list) or not 0 <= new_index < len(waypoints):
            return
        step = waypoints[new_index]
        if not isinstance(step, dict):
            return
        # Fuel-stop cues require the future fuel-aware planner to explicitly
        # mark a stop. Never interpret every scoopable star as a scheduled stop.
        kind = "fuel" if step.get("fuelStop") is True else "neutron" if step.get("neutron") is True else "waypoint"
        self.navigation_arrival = {
            "routeId": nav["routeId"], "index": new_index,
            "system": str(step.get("system") or "")[:140],
            "kind": kind, "atMonotonic": time.monotonic(),
        }

    def poll_scout_events(self, state: dict[str, Any]) -> None:
        session_id = str(state.get("sessionId") or "")
        if not session_id:
            return
        with self.store.lock:
            cursor = self.store.data.get("eventCursor")
            cursor = cursor if isinstance(cursor,dict) else {}
            seq = cursor.get("seq")
            after = seq if cursor.get("sessionId")==session_id and type(seq) is int and seq>=0 else 0
        # Standalone publishes state.seq and events.latestSeq under the
        # same bridge lock. If the verified queue is fully committed, target
        # and surface changes need only a fresh state read, not another empty
        # HTTP request on this same polling thread. Periodically verify the
        # endpoint itself, immediately fetch any changed/missing sequence,
        # and never shortcut a restart, disconnect, failure or legacy source.
        observed = state.get("seq")
        standalone = (state.get("source") == "standalone-scout-hud-compatibility"
                      and type(observed) is int and observed >= 0)
        probe = getattr(self,"_scout_event_probe",None)
        if (standalone and probe is not None and observed==after
                and probe[:2]==(session_id,after)
                and 0<=time.monotonic()-probe[2]<SCOUT_EVENT_PROBE_SECONDS):
            return
        # An interrupted, invalid or incomplete request must not leave
        # evidence enabling a subsequent shortcut.
        self._scout_event_probe = None
        url = f"{SCOUT_EVENTS_URL}?after={after}&wait=0"
        with urllib.request.urlopen(url, timeout=1.0) as response:
            payload = json.load(response)
        # State and events can belong to different processes during restart.
        if not isinstance(payload,dict) or payload.get("sessionId")!=session_id:
            raise ValueError("scout_event_session_changed")
        latest, events = payload.get("latestSeq"),payload.get("events")
        if (type(latest) is not int or latest<after or not isinstance(events,list)
                or len(events)>256 or payload.get("after")!=after):
            raise ValueError("invalid_scout_event_queue")
        expected = after+1
        gap = bool(events and isinstance(events[0],dict) and type(events[0].get("seq")) is int
                   and events[0]["seq"]>expected)
        if gap:
            expected = events[0]["seq"]
        for event in events:
            if (not isinstance(event,dict) or event.get("sessionId")!=session_id
                    or type(event.get("seq")) is not int or event["seq"]!=expected or expected>latest):
                raise ValueError("invalid_scout_event_sequence")
            expected+=1
        if expected!=latest+1:
            raise ValueError("incomplete_scout_event_queue")
        if gap:
            with self.store.lock:
                old_gap = self.store.data.get("eventRecoveryGap")
                old_ledger = self.store.data.get("bounty")
                self.store.data["eventRecoveryGap"]={"sessionId":session_id,"missing":events[0]["seq"]-after-1}
                ledger = dict(old_ledger or {"unclaimed":0})
                faction = ledger.get("factions") or {}
                ledger["factions"] = {"commander":faction.get("commander",""),"balances":{},"partial":True}
                self.store.data["bounty"] = ledger
                try:
                    self.store.save()
                except Exception:
                    for key,old in (("eventRecoveryGap",old_gap),("bounty",old_ledger)):
                        if old is None: self.store.data.pop(key,None)
                        else: self.store.data[key]=old
                    raise
                self.run_faction_partial = True
        # Keep the validated ordered queue and its durable per-event commit.
        # A burst of travel or other journal events must not starve state
        # polling while each event fsyncs the local HUD store. Yield between
        # completed checkpoints (never during one), then fetch again from
        # the persisted cursor. No uncommitted event is skipped.
        deadline = time.monotonic()+SCOUT_EVENT_WORK_SECONDS
        processed = 0
        for event in events:
            self.process_scout_event(event, cursor={"sessionId":session_id,"seq":event["seq"]})
            processed += 1
            if processed>=SCOUT_EVENT_WORK_LIMIT or time.monotonic()>=deadline:
                break
        catching_up = processed < len(events)
        if catching_up:
            self._scout_poll_count("eventBatchYields")
        elif standalone and observed==latest:
            # All validated events were committed before the marker. It is
            # not a cursor, observation lease or permission to use old state.
            self._scout_event_probe=(session_id,latest,time.monotonic())
        with self.lock:
            self.scout_event_status = ("Event history incomplete; missing events not reconstructed" if self.store.data.get("eventRecoveryGap")
                else "Event queue catching up" if catching_up else "Event queue synchronized")

    def process_scout_event(self, event: dict[str, Any], cursor=None) -> None:
        event_type = str(event.get("type") or "")
        amount = max(0,int(event.get("totalReward") or 0)) if event_type=="bounty.awarded" else max(0,int(event.get("amount") or 0)) if event_type=="bounty.redeemed" else 0
        # Commit persistent bounty changes and event checkpoint together.
        # Downstream cues are best effort, never replayed after checkpoint.
        with self.store.lock:
            old_cursor = self.store.data.get("eventCursor")
            if cursor and isinstance(old_cursor,dict) and old_cursor.get("sessionId")==cursor["sessionId"] and old_cursor.get("seq",0)>=cursor["seq"]:
                return
            had_bounty = "bounty" in self.store.data
            old_bounty = dict(self.store.data.get("bounty") or {})
            if event_type in ("bounty.awarded","bounty.redeemed","ship.died"):
                ledger = self.store.data.setdefault("bounty",{"unclaimed":0})
                old_amount = int(ledger.get("unclaimed") or 0)
                ledger["unclaimed"] = 0 if event_type=="ship.died" else max(0,old_amount+(amount if event_type=="bounty.awarded" else -amount))
                ledger["factions"] = update_faction_bounties(ledger,event,amount,old_amount,ledger["unclaimed"])
            if cursor:
                self.store.data["eventCursor"]=cursor
            if cursor or event_type in ("bounty.awarded","bounty.redeemed","ship.died"):
                try:
                    self.store.save()
                except Exception:
                    if had_bounty:
                        self.store.data["bounty"]=old_bounty
                    else:
                        self.store.data.pop("bounty",None)
                    if cursor:
                        if old_cursor is None:
                            self.store.data.pop("eventCursor",None)
                        else:
                            self.store.data["eventCursor"]=old_cursor
                    raise
            if event_type=="bounty.awarded":
                if amount<=0:
                    return
                self.run_bounty+=amount
                self.run_kills+=1
                self.last_bounty=amount
                owner = event.get("commander")
                owner = owner.strip().casefold() if isinstance(owner,str) else ""
                if owner != self.run_faction_commander:
                    if self.run_faction_commander:
                        self.run_faction_partial = False
                    self.run_faction_commander = owner
                    self.run_faction_bounties = {}
                amounts = bounty_issuer_amounts(event,"factionRewards",amount)
                if not owner or amounts is None or len(set(self.run_faction_bounties)|set(amounts))>512:
                    self.run_faction_partial = True
                else:
                    for k,v in amounts.items():
                        self.run_faction_bounties[k] = self.run_faction_bounties.get(k,0)+v
        self._observe_carrier_live_event(event)
        self._observe_carrier_journey_event(event)
        self.handle_voice_event(event)

    def carrier_live_snapshot(self, state=None) -> dict[str, Any]:
        owner = (self.scout_state() if state is None else state).get("ownerCarrier") or {}
        known_id = str(owner.get("carrierId") or "") if isinstance(owner, dict) else ""
        with self.store.lock:
            record = self.store.data.get("carrierLive")
            if known_id and isinstance(record, dict) and str(record.get("carrierId") or "") != known_id:
                return _carrier_live_status(None)
            return _carrier_live_status(record)

    def _observe_carrier_live_event(self, event: dict[str, Any]) -> None:
        """Track the owner's actual carrier regardless of completed route.

        Never infer a finished jump from DepartureTime, and never treat the
        commander's FSDJump as a carrier event.
        """
        kind = str(event.get("type") or "")
        if kind not in {"carrier.jump_request", "carrier.jump_cancelled", "carrier.jump"}:
            return
        raw_time = str(event.get("timestamp") or "")
        try:
            stamp = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                return
            stamp = stamp.astimezone(timezone.utc)
        except (ValueError, TypeError, OverflowError):
            return
        now = datetime.now(timezone.utc)
        if stamp > now + timedelta(minutes=2):
            return
        if kind == "carrier.jump":
            market_id = str(event.get("marketId") or event.get("carrierId") or "")
        else:
            market_id = str(event.get("carrierId") or "")
        if not re.fullmatch(r"\d{4,24}", market_id):
            return
        owner = self.scout_state().get("ownerCarrier") or {}
        known_id = str(owner.get("carrierId") or "") if isinstance(owner, dict) else ""
        with self.store.lock:
            saved = self.store.data.get("carrierLive")
            record = dict(saved) if isinstance(saved, dict) else {}
            saved_id = str(record.get("carrierId") or "")
            # A new explicit CarrierJumpRequest is an owner action, but every
            # arrival and cancellation needs an already known carrier match.
            if kind == "carrier.jump_request":
                if str(event.get("relationship") or "") != "owner":
                    return
                if known_id and market_id != known_id:
                    return
                if saved_id and market_id != saved_id and not known_id:
                    return
            elif market_id != (known_id or saved_id):
                return
            # A different confirmed owner carrier must not inherit the old
            # carrier's schedule, cancellation or event ordering.
            if saved_id and saved_id != market_id:
                if kind == "carrier.jump_cancelled":
                    return
                record = {}
            prior_time = str(record.get("eventAt") or "")
            try:
                prior = datetime.fromisoformat(prior_time.replace("Z", "+00:00"))
                if prior.tzinfo is not None and stamp < prior.astimezone(timezone.utc):
                    return
            except ValueError:
                pass
            at = stamp.isoformat().replace("+00:00", "Z")
            if kind == "carrier.jump_request":
                departure = self._parse_voice_time(event.get("departureTime"))
                destination = str(event.get("destinationSystem") or "").strip()
                if (not destination or len(destination) > 140 or departure is None
                        or departure < stamp or departure > stamp + timedelta(hours=6)):
                    return
                record = {
                    "carrierId": market_id, "eventAt": at, "requestedAt": at,
                    "destinationSystem": destination,
                    "departureAt": departure.isoformat().replace("+00:00", "Z"),
                    "arrivedAt": None, "cancelledAt": None,
                }
            elif kind == "carrier.jump_cancelled":
                # Never erase status based on an unrelated or late cancellation.
                if not record.get("departureAt") or not record.get("requestedAt") or saved_id != market_id:
                    return
                record.update(eventAt=at, departureAt=None, cancelledAt=at)
            else:
                # CarrierJump is normally emitted when aboard the carrier.
                # Preserve a standalone confirmed arrival even when the route
                # has finished; it supersedes any pending schedule.
                system = str(event.get("system") or "").strip()
                if not system:
                    return
                record.update(carrierId=market_id, eventAt=at, arrivedAt=at,
                              destinationSystem=system, departureAt=None,
                              cancelledAt=None)
            self.store.data["carrierLive"] = record
            self.store.save()


    def carrier_preview_observation(self, owner_id: str) -> dict[str, Any]:
        """Read-only timing/route pair at one instant for the optional renderer."""
        now = datetime.now(timezone.utc)
        with self.store.lock:
            live = self.store.data.get("carrierLive")
            journey = self.store.data.get("carrierJourney")
            live_id = str(live.get("carrierId") or "") if isinstance(live, dict) else ""
            journey_id = str(journey.get("carrierId") or "") if isinstance(journey, dict) else ""
            return {
                "live_id": live_id, "journey_id": journey_id,
                "live": _carrier_live_status(live, now=now) if owner_id and live_id == owner_id else {},
                "journey": _carrier_journey_snapshot(journey, now=now) if owner_id and journey_id == owner_id else None,
            }

    def carrier_journey_snapshot(self) -> dict[str, Any] | None:
        with self.store.lock:
            return _carrier_journey_snapshot(self.store.data.get("carrierJourney"))

    def carrier_journey_control(self, action: str, *, route: Any = None, index: Any = None) -> dict[str, Any]:
        if action not in {"start", "pause", "resume", "end", "confirm"}:
            raise ValueError("carrier_journey_action_invalid")
        now = datetime.now(timezone.utc)
        with self.store.lock:
            if action == "start":
                existing = self.store.data.get("carrierJourney")
                if isinstance(existing, dict) and existing.get("status") == "active":
                    raise ValueError("carrier_journey_already_active")
                owner = self.scout_state().get("ownerCarrier") or {}
                carrier_id = str(owner.get("carrierId") or "") if isinstance(owner, dict) else ""
                journey = _carrier_journey_create(route, carrier_id, now)
                self.store.data["carrierJourney"] = journey
            else:
                journey = self.store.data.get("carrierJourney")
                if not isinstance(journey, dict):
                    raise ValueError("carrier_journey_missing")
                if action == "end":
                    journey["status"] = "ended"
                elif action == "pause":
                    if journey.get("status") != "active":
                        raise ValueError("carrier_journey_not_active")
                    journey["paused"] = True
                elif action == "resume":
                    if journey.get("status") != "active":
                        raise ValueError("carrier_journey_not_active")
                    journey["paused"] = False
                else:
                    if journey.get("status") != "active" or journey.get("paused"):
                        raise ValueError("carrier_journey_not_active")
                    wanted = int(index) if index is not None and not isinstance(index, bool) else -1
                    if wanted != int(journey.get("completedIndex") or 0) + 1 or wanted >= len(journey["waypoints"]):
                        raise ValueError("carrier_journey_confirm_next_only")
                    journey["completedIndex"] = wanted
                    journey["completedAt"] = now.isoformat().replace("+00:00", "Z")
                    journey["completedVia"] = "manual"
                    journey["scheduledDepartureAt"] = None
                    journey["scheduledDestination"] = None
                    journey["scheduledRequestAt"] = None
                    if wanted == len(journey["waypoints"]) - 1:
                        journey["status"] = "completed"
                journey["updatedAt"] = now.isoformat().replace("+00:00", "Z")
            self.store.save()
            return {"ok": True, "carrierJourney": _carrier_journey_snapshot(journey, now)}

    def _observe_carrier_journey_event(self, event: dict[str, Any]) -> None:
        """Owner carrier journal evidence. Planned departure is NOT arrival."""
        kind = str(event.get("type") or "")
        if kind not in {"carrier.jump_request", "carrier.jump_cancelled", "carrier.jump"}:
            return
        try:
            observed_time = datetime.fromisoformat(str(event.get("timestamp") or "").replace("Z", "+00:00"))
            if observed_time.tzinfo is None:
                return
            observed_time = observed_time.astimezone(timezone.utc)
        except (ValueError, TypeError, OverflowError):
            return
        now = datetime.now(timezone.utc)
        with self.store.lock:
            journey = self.store.data.get("carrierJourney")
            if not isinstance(journey, dict) or journey.get("status") != "active":
                return
            carrier_id = str(journey.get("carrierId") or "")
            event_id = str(event.get("carrierId") or "") if kind != "carrier.jump" else str(event.get("marketId") or "")
            rows = journey.get("waypoints") or []
            index = int(journey.get("completedIndex") or 0) + 1
            if index >= len(rows):
                return
            if not carrier_id and kind == "carrier.jump_request":
                # A CarrierJumpRequest comes from managing the commander's own
                # carrier. Bind that explicit ID only for the next route stop,
                # even if CarrierStats has not yet populated ownerCarrier.
                target = str(event.get("destinationSystem") or "").strip()
                if (event.get("relationship") == "owner" and re.fullmatch(r"\d{4,24}", event_id)
                        and target.casefold() == str(rows[index].get("system") or "").casefold()):
                    carrier_id = event_id
            if not carrier_id or event_id != carrier_id:
                return
            try:
                started = datetime.fromisoformat(str(journey.get("startedAt") or "").replace("Z", "+00:00"))
            except ValueError:
                return
            if observed_time < started or observed_time > now + timedelta(minutes=2):
                return
            # Old or replayed arrival/request evidence must not advance a
            # persisted journey or replace a newer schedule, including loops.
            last_arrival = self._parse_voice_time(journey.get("completedAt"))
            if last_arrival is not None and observed_time <= last_arrival:
                return
            if kind == "carrier.jump_request":
                target = str(event.get("destinationSystem") or "").strip()
                if target.casefold() != str(rows[index].get("system") or "").casefold():
                    return
                departure = self._parse_voice_time(event.get("departureTime"))
                if departure is None or departure < observed_time or departure > observed_time + timedelta(hours=6):
                    return
                prior = self._parse_voice_time(journey.get("scheduledRequestAt"))
                if prior and observed_time < prior:
                    return
                if event.get("relationship") != "owner":
                    return
                journey["carrierId"] = carrier_id
                journey["scheduledDepartureAt"] = departure.isoformat().replace("+00:00", "Z")
                journey["scheduledDestination"] = target
                journey["scheduledRequestAt"] = observed_time.isoformat().replace("+00:00", "Z")
            elif kind == "carrier.jump_cancelled":
                scheduled_at = self._parse_voice_time(journey.get("scheduledRequestAt"))
                if not scheduled_at or observed_time < scheduled_at:
                    return
                journey["scheduledDepartureAt"] = None
                journey["scheduledDestination"] = None
                journey["scheduledRequestAt"] = None
            else:
                # CarrierJump is only reported aboard a carrier; never infer it
                # from the CMDR's independent FSDJump or scheduled departure.
                if journey.get("paused"):
                    return
                name = str(event.get("system") or "").strip()
                if name.casefold() != str(rows[index].get("system") or "").casefold():
                    return
                journey["completedIndex"] = index
                journey["completedAt"] = observed_time.isoformat().replace("+00:00", "Z")
                journey["completedVia"] = "journal"
                journey["scheduledDepartureAt"] = None
                journey["scheduledDestination"] = None
                journey["scheduledRequestAt"] = None
                if index == len(rows) - 1:
                    journey["status"] = "completed"
            journey["updatedAt"] = now.isoformat().replace("+00:00", "Z")
            self.store.save()

    @staticmethod
    def _carrier_voice_profile_key(profile: dict[str, Any] | None) -> str:
        if not isinstance(profile, dict):
            return "generic"
        identity = str(profile.get("id") or "").strip()
        if identity:
            return "registry:" + identity[:100]
        market_id = str(profile.get("marketId") or "").strip()
        if market_id and re.fullmatch(r"\d{4,24}", market_id):
            return "market:" + market_id
        callsign = str(profile.get("callsign") or "").strip().upper()
        if callsign and re.fullmatch(r"[A-Z0-9]{3}-[A-Z0-9]{3}", callsign):
            return "callsign:" + callsign
        return "generic"

    def _voice_profile_options(self, *, observation: dict[str, Any] | None = None, current: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        profiles = self._carrier_profiles_for_voice(observation=observation)
        owner = self._owner_carrier_for_voice(observation=observation)
        if owner and not any(str(row.get("marketId") or "") == str(owner.get("carrierId") or "") for row in profiles):
            profiles.append({
                "marketId": owner.get("carrierId"), "name": owner.get("name") or "Own carrier",
                "callsign": owner.get("callsign"), "relationship": "owner", "registered": False,
            })
        current = self.carrier_voice_context(observation=observation) if current is None else current
        if current.get("active") and self._carrier_voice_profile_key(current) not in {self._carrier_voice_profile_key(row) for row in profiles}:
            profiles.append(current)
        choices, seen = [], set()
        for profile in profiles[:100]:
            key = self._carrier_voice_profile_key(profile)
            if key in seen or key == "generic":
                continue
            seen.add(key)
            choices.append({
                "key": key, "name": str(profile.get("name") or profile.get("callsign") or "Carrier"),
                "callsign": str(profile.get("callsign") or ""),
                "ownershipType": str(profile.get("ownershipType") or ""),
            })
        return choices

    def _carrier_profile_by_key(self, key: str, *, observation: dict[str, Any] | None = None, current: dict[str, Any] | None = None) -> dict[str, Any] | None:
        profile = self.carrier_voice_context(observation=observation) if current is None else current
        if key == self._carrier_voice_profile_key(profile):
            return profile
        owner = self._owner_carrier_for_voice(observation=observation)
        for candidate in self._carrier_profiles_for_voice(observation=observation):
            if key == self._carrier_voice_profile_key(candidate):
                return candidate
        if owner and key == self._carrier_voice_profile_key({
            "marketId": owner.get("carrierId"), "callsign": owner.get("callsign"),
        }):
            return {
                "marketId": owner.get("carrierId"), "name": owner.get("name") or "Own carrier",
                "callsign": owner.get("callsign"), "relationship": "owner",
            }
        return None

    def _voice_key_is_owner(self, key: str, *, observation: dict[str, Any] | None = None, current: dict[str, Any] | None = None) -> bool:
        # Legacy HUDs may start without Scout carrier identity. Preserve that
        # unbound local profile only until a named carrier becomes available.
        if key == "generic":
            context = self.carrier_voice_context(observation=observation) if current is None else current
            return not context.get("active") and not self._owner_carrier_for_voice(observation=observation)
        owner = self._owner_carrier_for_voice(observation=observation)
        if not owner:
            return False
        owned_id = str(owner.get("carrierId") or "")
        owned_callsign = self._carrier_callsign(owner.get("callsign"))
        profile = self._carrier_profile_by_key(key, observation=observation, current=current)
        if not profile:
            return False
        return (
            bool(owned_id) and str(profile.get("marketId") or "") == owned_id
        ) or (
            bool(owned_callsign) and self._carrier_callsign(profile.get("callsign")) == owned_callsign
        )

    def voice_settings_snapshot(self, carrier_key: str = "", *, observation: dict[str, Any] | None = None, current: dict[str, Any] | None = None) -> dict[str, Any]:
        key = carrier_key or self._carrier_voice_profile_key(self.carrier_voice_context(observation=observation) if current is None else current)
        profile = self._carrier_profile_by_key(key, observation=observation, current=current)
        with self.store.lock:
            profiles = self.store.data.get("voiceProfiles")
            local = profiles.get(key) if isinstance(profiles, dict) else None
            if isinstance(local, dict):
                settings = normalized_voice_settings(local)
            elif self._voice_key_is_owner(key, observation=observation, current=current):
                # The existing 0.17.0 voice state remains the Pneuma profile.
                # It must never leak into Canine or another member's carrier.
                settings = normalized_voice_settings(self.store.data.get("voice"))
            else:
                settings = default_voice_settings()
                state = self.scout_state() if observation is None else observation
                feed = state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else {}
                libraries = feed.get("carrierDialogue") if isinstance(feed.get("carrierDialogue"), dict) else {}
                published = libraries.get(profile.get("id")) if isinstance(profile, dict) else None
                prefs = published.get("voicePreferences") if isinstance(published, dict) else {}
                if isinstance(prefs, dict):
                    roles = prefs.get("roles") if isinstance(prefs.get("roles"), dict) else {}
                    for role in VOICE_ROLE_IDS:
                        if isinstance(roles.get(role), dict):
                            settings["roles"][role] = _normalized_voice_identity(roles[role])
                    slots = prefs.get("concourseVoices") if isinstance(prefs.get("concourseVoices"), list) else []
                    for index, slot in enumerate(slots[:4]):
                        if isinstance(slot, dict):
                            settings["concourseVoices"][index] = {
                                **_normalized_voice_identity(slot), "enabled": slot.get("enabled") is not False,
                            }
                    cues = prefs.get("cues") if isinstance(prefs.get("cues"), dict) else {}
                    for cue, row in cues.items():
                        if cue in CARRIER_VOICE_CUES and isinstance(row, dict):
                            settings["cues"][cue] = {**settings["cues"][cue],
                                **{field:row[field] for field in ("enabled","minDelay","maxDelay","cooldown","offsetSeconds") if field in row}}
                settings = normalized_voice_settings(settings)
        return json.loads(json.dumps(settings))

    def voice_catalog_snapshot(self) -> list[dict[str, str]]:
        with self.lock:
            return json.loads(json.dumps(self.voice_catalog))

    def _ensure_voice_worker(self) -> bool:
        with self.voice_condition:
            worker = self.voice_worker_thread
            if worker is not None and worker.is_alive():
                return False
            worker = threading.Thread(target=self._voice_loop, name="MongrelHudVoice", daemon=True)
            self.voice_worker_thread = worker
            self.voice_worker_starts += 1
            worker.start()
            self.voice_condition.notify_all()
            return True

    def voice_status_snapshot(self) -> dict[str, Any]:
        with self.voice_condition:
            status = dict(self.voice_runtime)
            status["queued"] = len(self.voice_pending)
            status["workerAlive"] = bool(self.voice_worker_thread and self.voice_worker_thread.is_alive())
            status["workerStarts"] = int(self.voice_worker_starts)
        with self.store.lock:
            schedule = self.store.data.get("voiceSchedule")
            status["scheduled"] = len(schedule) if isinstance(schedule, list) else 0
        with self.lock:
            status["catalogError"] = self.voice_catalog_error
            status["catalogErrors"] = dict(self.voice_catalog_errors)
        acoustic = self._voice_acoustic_profile()
        status["acousticProfile"] = acoustic
        status["acousticLabel"] = ACOUSTIC_PROFILE_LABELS.get(acoustic, acoustic)
        return status

    def set_voice_settings(self, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError("voice_settings_required")
        carrier_key = str(value.get("carrierKey") or self._carrier_voice_profile_key(self.carrier_voice_context()))
        if carrier_key != "generic" and self._carrier_profile_by_key(carrier_key) is None:
            raise ValueError("unknown_voice_carrier")
        current = self.voice_settings_snapshot(carrier_key)
        with self.store.lock:
            for key in ("enabled", "carrierPa", "volume", "rate", "localCommsCharacter"):
                if key in value:
                    current[key] = value[key]

            # Backward-compatible top-level voice updates change the announcement role.
            legacy_keys = ("voiceProvider", "voiceId", "voiceName")
            if any(key in value for key in legacy_keys):
                roles = current.get("roles") if isinstance(current.get("roles"), dict) else {}
                announcement = dict(roles.get(VOICE_ROLE_ANNOUNCEMENT) or {})
                for key in legacy_keys:
                    if key in value:
                        announcement[key] = value[key]
                roles[VOICE_ROLE_ANNOUNCEMENT] = announcement
                current["roles"] = roles
                for key in legacy_keys:
                    if key in value:
                        current[key] = value[key]

            concourse_updates = value.get("concourseVoices")
            if isinstance(concourse_updates, list):
                current_slots = current.get("concourseVoices") if isinstance(current.get("concourseVoices"), list) else []
                merged_slots = []
                for index in range(4):
                    slot = dict(current_slots[index]) if index < len(current_slots) and isinstance(current_slots[index], dict) else {}
                    update = concourse_updates[index] if index < len(concourse_updates) and isinstance(concourse_updates[index], dict) else {}
                    for key in ("voiceProvider", "voiceId", "voiceName", "enabled"):
                        if key in update:
                            slot[key] = update[key]
                    merged_slots.append(slot)
                current["concourseVoices"] = merged_slots

            role_updates = value.get("roles")
            if isinstance(role_updates, dict):
                roles = current.get("roles") if isinstance(current.get("roles"), dict) else {}
                for role, update in role_updates.items():
                    if role not in VOICE_ROLE_IDS or not isinstance(update, dict):
                        continue
                    identity = dict(roles.get(role) or {})
                    for key in legacy_keys:
                        if key in update:
                            identity[key] = update[key]
                    roles[role] = identity
                current["roles"] = roles

            cue_updates = value.get("cues")
            if isinstance(cue_updates, dict):
                merged_cues = current.get("cues") if isinstance(current.get("cues"), dict) else {}
                for cue, update in cue_updates.items():
                    if cue not in CARRIER_VOICE_CUES or not isinstance(update, dict):
                        continue
                    row = dict(merged_cues.get(cue) or CARRIER_VOICE_CUES[cue])
                    for key in ("enabled", "minDelay", "maxDelay", "cooldown", "phrase", "offsetSeconds"):
                        if key in update:
                            row[key] = update[key]
                    merged_cues[cue] = row
                current["cues"] = merged_cues
            normalized = normalized_voice_settings(current)
            profiles = self.store.data.get("voiceProfiles")
            profiles = dict(profiles) if isinstance(profiles, dict) else {}
            profiles[carrier_key] = normalized
            self.store.data["voiceProfiles"] = profiles
            if self._voice_key_is_owner(carrier_key):
                # Preserve original owner's settings for older HUD releases.
                self.store.data["voice"] = normalized
            self.store.save()
        if not normalized["enabled"] or not normalized["carrierPa"]:
            with self.voice_condition:
                self.voice_pending = [row for row in self.voice_pending if bool(row.get("persistentId"))]
                self.voice_condition.notify_all()
        return self.voice_settings_snapshot(carrier_key)

    @staticmethod
    def _voice_role_for_cue(cue: str) -> str:
        role = str(CARRIER_VOICE_CUES.get(cue, {}).get("role") or VOICE_ROLE_ANNOUNCEMENT)
        return role if role in VOICE_ROLE_IDS else VOICE_ROLE_ANNOUNCEMENT

    @staticmethod
    def _voice_identity_for_role(settings: dict[str, Any], role: str) -> dict[str, str]:
        roles = settings.get("roles") if isinstance(settings.get("roles"), dict) else {}
        identity = roles.get(role) if isinstance(roles.get(role), dict) else {}
        if not identity:
            identity = {
                "voiceProvider": settings.get("voiceProvider"),
                "voiceId": settings.get("voiceId"),
                "voiceName": settings.get("voiceName"),
            }
        return _normalized_voice_identity(identity)

    def _owner_carrier_for_voice(self, *, observation: dict[str, Any] | None = None) -> dict[str, Any]:
        state = self.scout_state() if observation is None else observation
        owner = state.get("ownerCarrier")
        return dict(owner) if isinstance(owner, dict) else {}

    def _carrier_profiles_for_voice(self, *, observation: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        state = self.scout_state() if observation is None else observation
        feed = state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else {}
        rows = feed.get("carriers") if isinstance(feed.get("carriers"), list) else []
        return [dict(row) for row in rows if isinstance(row, dict)]

    @staticmethod
    def _carrier_callsign(value: Any) -> str:
        text = " ".join(str(value or "").split()).upper()
        match = re.search(r"\b([A-Z0-9]{3}-[A-Z0-9]{3})\b", text)
        return match.group(1) if match else ""

    @staticmethod
    def _looks_like_fleet_carrier(value: Any) -> bool:
        if not isinstance(value, dict):
            return False
        station_type = str(value.get("stationType") or value.get("type") or "").replace(" ", "").casefold()
        if "fleetcarrier" in station_type or "squadroncarrier" in station_type or "squadcarrier" in station_type:
            return True
        name = value.get("stationName") or value.get("name")
        return bool(MongrelHudApp._carrier_callsign(name))

    @staticmethod
    def _registered_squad_carrier_match(candidate_name: str, profiles: list[dict[str, Any]]) -> dict[str, Any] | None:
        name = " ".join(str(candidate_name or "").split())
        if not name:
            return None
        folded = name.casefold()
        upper = name.upper()
        for row in profiles:
            if str(row.get("ownershipType") or "").casefold() != "squad":
                continue
            callsign = " ".join(str(row.get("callsign") or "").split()).upper()
            carrier_name = " ".join(str(row.get("name") or "").split()).casefold()
            if carrier_name and folded == carrier_name:
                return row
            if callsign and (upper == callsign or re.search(rf"(?<![A-Z0-9]){re.escape(callsign)}(?![A-Z0-9])", upper)):
                return row
        return None

    def _carrier_profile_for_ref(self, value: Any, *, observation: dict[str, Any] | None = None) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            return None
        owner = self._owner_carrier_for_voice(observation=observation)
        owner_id = str(owner.get("carrierId") or "")
        candidate_id = str(value.get("marketId") or value.get("carrierId") or "")
        relationship = str(value.get("relationship") or "").casefold()
        candidate_name = str(value.get("stationName") or value.get("name") or "")
        candidate_callsign = self._carrier_callsign(candidate_name)

        profiles = self._carrier_profiles_for_voice(observation=observation)
        matched = None
        if candidate_id:
            matched = next((row for row in profiles if str(row.get("marketId") or "") == candidate_id), None)
        if matched is None and candidate_callsign:
            matched = next((row for row in profiles if str(row.get("callsign") or "").upper() == candidate_callsign), None)
        if matched is None:
            matched = self._registered_squad_carrier_match(candidate_name, profiles)

        if matched is not None:
            profile = dict(matched)
            if relationship == "owner" or (owner_id and candidate_id and secrets.compare_digest(owner_id, candidate_id)):
                profile["relationship"] = "owner"
            personality = str(profile.get("personality") or "").strip().casefold()
            profile["personality"] = personality if personality in {"personal", "professional", "mongrels"} else ("mongrels" if bool(profile.get("official")) else "personal")
            profile["registered"] = True
            return profile

        if relationship == "owner" or (owner_id and candidate_id and secrets.compare_digest(owner_id, candidate_id)):
            return {
                "marketId": candidate_id or owner_id,
                "callsign": self._carrier_callsign(owner.get("callsign") or candidate_name),
                "name": str(owner.get("name") or candidate_name or owner.get("callsign") or "Own carrier"),
                "commanderName": str((self.scout_state() if observation is None else observation).get("commander") or ""),
                "official": False,
                "relationship": "owner",
                "personality": "personal",
                "registered": False,
            }

        if self._looks_like_fleet_carrier(value):
            return {
                "marketId": candidate_id,
                "callsign": candidate_callsign,
                "name": candidate_name or candidate_callsign or "Fleet Carrier",
                "commanderName": "",
                "official": False,
                "relationship": "visitor",
                "personality": "generic",
                "registered": False,
            }
        return None

    def _carrier_profile_for_event(self, event: dict[str, Any]) -> dict[str, Any] | None:
        direct = {
            "marketId": event.get("marketId") or event.get("carrierId"),
            "carrierId": event.get("carrierId"),
            "stationName": event.get("stationName") or event.get("carrierName"),
            "stationType": event.get("stationType"),
            "relationship": event.get("relationship"),
        }
        profile = self._carrier_profile_for_ref(direct)
        if profile:
            return profile
        carrier = event.get("carrier")
        return self._carrier_profile_for_ref(carrier) if isinstance(carrier, dict) else None

    def carrier_voice_context(self, *, observation: dict[str, Any] | None = None) -> dict[str, Any]:
        state = self.scout_state() if observation is None else observation
        refs = []
        instance = state.get("instanceDestination")
        station = state.get("station")
        docking = state.get("docking") if isinstance(state.get("docking"), dict) else {}
        for value in (instance, station, docking.get("station")):
            profile = self._carrier_profile_for_ref(value, observation=observation)
            if profile:
                profile["active"] = True
                return profile

        owner = state.get("ownerCarrier") if isinstance(state.get("ownerCarrier"), dict) else {}
        if owner:
            profile = self._carrier_profile_for_ref({
                "marketId": owner.get("carrierId"),
                "carrierId": owner.get("carrierId"),
                "stationName": owner.get("callsign") or owner.get("name"),
                "stationType": "Fleet Carrier",
                "relationship": "owner",
            }, observation=observation)
            if profile:
                profile["active"] = False
                return profile
        return {
            "name": "Fleet Carrier",
            "callsign": "",
            "marketId": "",
            "relationship": "visitor",
            "personality": "generic",
            "official": False,
            "registered": False,
            "active": False,
        }

    def _voice_acoustic_profile(self) -> str:
        state = self.scout_state()
        if bool(state.get("supercruise")):
            return ACOUSTIC_REMOTE
        instance = state.get("instanceDestination")
        station = state.get("station")
        docking = state.get("docking") if isinstance(state.get("docking"), dict) else {}
        in_carrier_instance = any(
            self._carrier_profile_for_ref(value) is not None
            for value in (instance, station, docking.get("station"))
        )
        if not in_carrier_instance:
            return ACOUSTIC_REMOTE

        status = state.get("status") if isinstance(state.get("status"), dict) else {}
        if bool(status.get("onFootInHangar")):
            return ACOUSTIC_HANGAR
        if bool(status.get("onFootInStation")) or bool(status.get("onFootSocialSpace")):
            return ACOUSTIC_PA
        return ACOUSTIC_LOCAL

    def _carrier_voice_name(self, event: dict[str, Any]) -> str:
        profile = self._carrier_profile_for_event(event)
        if profile:
            name = " ".join(str(profile.get("name") or "").split())
            if name and not re.fullmatch(r"[A-Z0-9]{3}-[A-Z0-9]{3}", name.upper()):
                return name
        stored_name = " ".join(str(event.get("carrierName") or "").split())
        if stored_name and not re.fullmatch(r"[A-Z0-9]{3}-[A-Z0-9]{3}", stored_name.upper()):
            return stored_name
        return "the carrier"

    def _shared_dialogue_profile(self, carrier_profile: dict[str, Any]) -> dict[str, Any] | None:
        state = self.scout_state()
        feed = state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else {}
        libraries = feed.get("carrierDialogue") if isinstance(feed.get("carrierDialogue"), dict) else {}
        profile_id = str(carrier_profile.get("id") or "")
        shared = libraries.get(profile_id) if profile_id else None
        return dict(shared) if isinstance(shared, dict) else None

    def _shared_dialogue_choice(
        self,
        carrier_profile: dict[str, Any],
        categories: str | tuple[str, ...],
        relationship: str,
    ) -> tuple[str, bool]:
        shared = self._shared_dialogue_profile(carrier_profile)
        if not shared:
            return "", False
        category_set = {categories} if isinstance(categories, str) else {str(item) for item in categories}
        rows = shared.get("lines") if isinstance(shared.get("lines"), list) else []
        relevant = [
            row for row in rows
            if isinstance(row, dict)
            and str(row.get("category") or "") in category_set
            and str(row.get("audience") or "") in {"all", relationship}
        ]
        if not relevant:
            return "", False
        enabled = [row for row in relevant if row.get("enabled") is not False and str(row.get("text") or "").strip()]
        if not enabled:
            return "", True

        identity = str(carrier_profile.get("marketId") or carrier_profile.get("id") or carrier_profile.get("callsign") or "carrier")
        history_key = f"{identity}|{relationship}|{'/'.join(sorted(category_set))}"
        recent = self.voice_dialogue_history.get(history_key, [])
        candidates = [row for row in enabled if str(row.get("id") or row.get("text") or "") not in recent[-2:]] or enabled

        weighted: list[tuple[dict[str, Any], int]] = []
        total = 0
        for row in candidates:
            try:
                weight = int(row.get("weight") or 0)
            except (TypeError, ValueError):
                rarity = str(row.get("rarity") or "common").casefold()
                weight = 6 if rarity == "common" else 3 if rarity == "uncommon" else 1
            weight = max(1, min(20, weight))
            total += weight
            weighted.append((row, total))
        pick = secrets.randbelow(total) if total > 1 else 0
        selected = weighted[-1][0]
        for row, ceiling in weighted:
            if pick < ceiling:
                selected = row
                break
        line_key = str(selected.get("id") or selected.get("text") or "")
        self.voice_dialogue_history[history_key] = (recent + [line_key])[-4:]
        return str(selected.get("text") or "").strip(), True

    def _render_voice_tokens(self, phrase: str, event: dict[str, Any], carrier_profile: dict[str, Any] | None = None) -> str:
        profile = carrier_profile or self._carrier_profile_for_event(event) or self.carrier_voice_context()
        pad = event.get("landingPad")
        pad_text = f"pad {int(pad)}" if isinstance(pad, int) else "your assigned pad"
        destination_raw = event.get("destinationSystem") or event.get("system") or ""
        destination = spoken_system_name(destination_raw) or "your destination"
        system_state = self.scout_state().get("system")
        current_system = spoken_system_name(system_state.get("name") if isinstance(system_state, dict) else "") or destination
        minutes = event.get("minutes")
        if not isinstance(minutes, (int, float)):
            minutes = ""
        feed = self.scout_state().get("siteFeed")
        viewer = feed.get("viewer") if isinstance(feed, dict) and isinstance(feed.get("viewer"), dict) else {}
        preferred_name = " ".join(str(viewer.get("spokenName") or "").split())
        commander = preferred_name or " ".join(str(self.scout_state().get("commander") or event.get("commander") or "").split()) or "Commander"
        carrier_name = " ".join(str(profile.get("name") or profile.get("callsign") or "").split()) if isinstance(profile, dict) else ""
        if not carrier_name:
            carrier_name = self._carrier_voice_name(event)
        replacements = {
            "{carrier}": carrier_name or "the carrier",
            "{destination}": destination,
            "{system}": current_system,
            "{pad}": pad_text,
            "{minutes}": str(int(minutes)) if isinstance(minutes, (int, float)) else str(minutes or ""),
            "{commander}": commander,
        }
        text = str(phrase or "")
        for token, replacement in replacements.items():
            text = text.replace(token, replacement)
        return " ".join(text.split())[:700]

    def _concourse_voice_identity(self, settings: dict[str, Any]) -> dict[str, str]:
        slots = settings.get("concourseVoices") if isinstance(settings.get("concourseVoices"), list) else []
        enabled = [slot for slot in slots if isinstance(slot, dict) and slot.get("enabled") is not False]
        if not enabled:
            return self._voice_identity_for_role(settings, VOICE_ROLE_ANNOUNCEMENT)
        slot = enabled[secrets.randbelow(len(enabled))]
        return _normalized_voice_identity(slot, self._voice_identity_for_role(settings, VOICE_ROLE_ANNOUNCEMENT))

    def _ambient_voice_context(self) -> tuple[str, tuple[str, ...], str, dict[str, Any], dict[str, Any]] | None:
        state = self.scout_state()
        status = state.get("status") if isinstance(state.get("status"), dict) else {}
        carrier = self.carrier_voice_context()
        if not carrier.get("active"):
            return None
        shared = self._shared_dialogue_profile(carrier)
        if not shared:
            return None
        settings = shared.get("settings") if isinstance(shared.get("settings"), dict) else {}
        if settings.get("ambientEnabled") is False:
            return None
        if bool(status.get("onFootInHangar")):
            return ("hangar", ("ambient.hangar",), ACOUSTIC_HANGAR, carrier, settings)
        if bool(status.get("onFootInStation")) or bool(status.get("onFootSocialSpace")):
            return ("concourse", ("ambient.concourse", "bulletin.concourse", "advertisement.concourse"), ACOUSTIC_PA, carrier, settings)
        return None

    def _ambient_voice_loop(self) -> None:
        while True:
            try:
                context = self._ambient_voice_context()
                settings = self.voice_settings_snapshot(self._carrier_voice_profile_key(context[3])) if context else self.voice_settings_snapshot()
                if context is None or not settings.get("enabled") or not settings.get("carrierPa"):
                    self.ambient_context_key = ""
                    self.ambient_next_due = 0.0
                    time.sleep(2.0)
                    continue
                room, categories, acoustic, carrier, shared_settings = context
                relationship = str(carrier.get("relationship") or "visitor")
                context_key = f"{carrier.get('id') or carrier.get('marketId') or carrier.get('callsign')}|{room}|{relationship}"
                now = time.monotonic()
                if room == "hangar":
                    minimum = max(45.0, float(shared_settings.get("hangarMinSeconds") or 120.0))
                    maximum = max(minimum, float(shared_settings.get("hangarMaxSeconds") or 240.0))
                else:
                    minimum = max(45.0, float(shared_settings.get("concourseMinSeconds") or 90.0))
                    maximum = max(minimum, float(shared_settings.get("concourseMaxSeconds") or 210.0))
                if context_key != self.ambient_context_key or self.ambient_next_due <= 0:
                    fraction = secrets.randbelow(1_000_001) / 1_000_000.0 if maximum > minimum else 0.0
                    self.ambient_context_key = context_key
                    self.ambient_next_due = now + minimum + ((maximum - minimum) * fraction)
                elif now >= self.ambient_next_due:
                    phrase, configured = self._shared_dialogue_choice(carrier, categories, relationship)
                    fraction = secrets.randbelow(1_000_001) / 1_000_000.0 if maximum > minimum else 0.0
                    self.ambient_next_due = now + minimum + ((maximum - minimum) * fraction)
                    if configured and phrase:
                        event = {
                            "relationship": relationship,
                            "marketId": carrier.get("marketId"),
                            "stationName": carrier.get("callsign") or carrier.get("name"),
                            "stationType": "Fleet Carrier",
                        }
                        text = self._render_voice_tokens(phrase, event, carrier)
                        identity = self._concourse_voice_identity(settings) if room == "concourse" else self._voice_identity_for_role(settings, VOICE_ROLE_ANNOUNCEMENT)
                        with self.voice_condition:
                            self.voice_pending.append({
                                "cue": f"ambient.{room}",
                                "carrierKey": self._carrier_voice_profile_key(carrier),
                                "role": VOICE_ROLE_ANNOUNCEMENT,
                                "voiceIdentity": identity,
                                "acousticProfile": acoustic,
                                "text": text,
                                "due": time.monotonic(),
                            })
                            self.voice_pending.sort(key=lambda item: float(item.get("due") or 0.0))
                            self.voice_condition.notify_all()
                time.sleep(2.0)
            except Exception:
                time.sleep(5.0)

    def _dialogue_phrase(self, cue: str, event: dict[str, Any], row: dict[str, Any]) -> str:
        configured = str(row.get("phrase") or "")
        default_phrase = str(row.get("defaultPhrase") or CARRIER_VOICE_CUES.get(cue, {}).get("phrase") or "")
        # Any deliberate phrase edit remains a hard local override.
        if configured and configured != default_phrase:
            return configured

        profile = self._carrier_profile_for_event(event) or {
            "relationship": "visitor", "personality": "generic", "id": "unknown"
        }
        personality = str(profile.get("personality") or "generic")
        relationship = str(profile.get("relationship") or "visitor")
        shared_phrase, shared_configured = self._shared_dialogue_choice(profile, cue, relationship)
        if shared_configured:
            return shared_phrase
        pools = CARRIER_DIALOGUE_POOLS.get(personality, {})
        choices = tuple((pools.get(relationship) or {}).get(cue) or ())
        if not choices:
            choices = tuple((CARRIER_DIALOGUE_POOLS.get("generic", {}).get("visitor", {}) or {}).get(cue) or ())
        if not choices:
            return configured or default_phrase

        identity = str(profile.get("marketId") or profile.get("id") or profile.get("callsign") or profile.get("name") or "carrier")
        history_key = f"{identity}|{relationship}|{cue}"
        recent = self.voice_dialogue_history.get(history_key, [])
        available = [phrase for phrase in choices if phrase not in recent[-2:]] or list(choices)
        selected = secrets.choice(available)
        history = (recent + [selected])[-4:]
        self.voice_dialogue_history[history_key] = history
        return selected

    def _voice_text_for_event(self, cue: str, event: dict[str, Any]) -> str:
        if cue == "carrier.cooldown_ready" and event.get("predicted") is True:
            return "Estimated carrier cooldown complete. Please verify availability in Carrier Management."
        settings = self.voice_settings_snapshot(self._carrier_voice_profile_key(self._carrier_profile_for_event(event)))
        row = (settings.get("cues") or {}).get(cue) or {}
        phrase = self._dialogue_phrase(cue, event, row)
        if not phrase:
            return ""
        context = dict(event)
        minutes = context.get("minutes")
        if not isinstance(minutes, (int, float)):
            lead = CARRIER_VOICE_CUES.get(cue, {}).get("leadSeconds")
            if isinstance(lead, (int, float)):
                context["minutes"] = int(round(float(lead) / 60.0))
        return self._render_voice_tokens(phrase, context)

    @staticmethod
    def _parse_voice_time(value: Any) -> datetime | None:
        raw = str(value or "").strip()
        if not raw:
            return None
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    @staticmethod
    def _voice_schedule_context(event: dict[str, Any]) -> dict[str, Any]:
        allowed = ("relationship", "carrierId", "marketId", "stationName", "destinationSystem", "system", "landingPad", "minutes", "carrierName", "predicted")
        out = {key: event.get(key) for key in allowed if event.get(key) is not None}
        return out

    def _persist_scheduled_voice(self, schedule_id: str, cue: str, fire_at: datetime, event: dict[str, Any]) -> None:
        carrier_key = self._carrier_voice_profile_key(self._carrier_profile_for_event(event))
        row = {
            "carrierKey": carrier_key,
            "id": schedule_id,
            "cue": cue,
            "fireAt": fire_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "event": self._voice_schedule_context(event),
        }
        with self.store.lock:
            schedule = self.store.data.get("voiceSchedule")
            schedule = list(schedule) if isinstance(schedule, list) else []
            schedule = [item for item in schedule if isinstance(item, dict) and str(item.get("id") or "") != schedule_id and not (str(item.get("cue") or "") == cue and str(item.get("carrierKey") or "") == carrier_key)]
            schedule.append(row)
            self.store.data["voiceSchedule"] = schedule[-16:]
            self.store.save()

    def _remove_persisted_voice(self, *, schedule_id: str = "", cues: set[str] | None = None, carrier_key: str = "") -> None:
        with self.store.lock:
            schedule = self.store.data.get("voiceSchedule")
            schedule = list(schedule) if isinstance(schedule, list) else []
            filtered = []
            for row in schedule:
                if not isinstance(row, dict):
                    continue
                if schedule_id and str(row.get("id") or "") == schedule_id:
                    continue
                if cues and str(row.get("cue") or "") in cues and (not carrier_key or str(row.get("carrierKey") or "") == carrier_key):
                    continue
                filtered.append(row)
            if filtered != schedule:
                self.store.data["voiceSchedule"] = filtered
                self.store.save()

    def _restore_scheduled_voice(self) -> None:
        with self.store.lock:
            schedule = self.store.data.get("voiceSchedule")
            schedule = list(schedule) if isinstance(schedule, list) else []
        now = datetime.now(timezone.utc)
        keep: list[dict[str, Any]] = []
        for row in schedule:
            if not isinstance(row, dict):
                continue
            cue = str(row.get("cue") or "")
            fire_at = self._parse_voice_time(row.get("fireAt"))
            event = row.get("event") if isinstance(row.get("event"), dict) else {}
            schedule_id = str(row.get("id") or "")
            if cue not in CARRIER_VOICE_CUES or fire_at is None or fire_at <= now or not schedule_id:
                continue
            self._queue_scheduled_voice(cue, event, fire_at, persist=False, schedule_id=schedule_id)
            keep.append(row)
        if keep != schedule:
            with self.store.lock:
                self.store.data["voiceSchedule"] = keep
                self.store.save()

    def _queue_scheduled_voice(self, cue: str, event: dict[str, Any], fire_at: datetime, *, persist: bool = True, schedule_id: str = "") -> bool:
        key = self._carrier_voice_profile_key(self._carrier_profile_for_event(event))
        settings = self.voice_settings_snapshot(key)
        row = (settings.get("cues") or {}).get(cue) or {}
        if cue not in CARRIER_VOICE_CUES or not row.get("enabled"):
            return False
        now_utc = datetime.now(timezone.utc)
        seconds = (fire_at.astimezone(timezone.utc) - now_utc).total_seconds()
        if seconds <= 0.5:
            return False
        if not schedule_id:
            schedule_id = f"{key}:{cue}:{int(fire_at.timestamp())}"
        if persist:
            self._persist_scheduled_voice(schedule_id, cue, fire_at, event)
        with self.voice_condition:
            self.voice_pending = [item for item in self.voice_pending if not (str(item.get("cue") or "") == cue and str(item.get("carrierKey") or "") == key)]
            self.voice_pending.append({
                "cue": cue,
                "carrierKey": key,
                "event": self._voice_schedule_context(event),
                "due": time.monotonic() + seconds,
                "persistentId": schedule_id,
            })
            self.voice_pending.sort(key=lambda item: float(item.get("due") or 0.0))
            self.voice_condition.notify_all()
        return True

    def _queue_configured_voice(self, cue: str, event: dict[str, Any]) -> bool:
        key = self._carrier_voice_profile_key(self._carrier_profile_for_event(event))
        settings = self.voice_settings_snapshot(key)
        if not settings.get("enabled") or not settings.get("carrierPa"):
            return False
        row = (settings.get("cues") or {}).get(cue) or {}
        if not row.get("enabled"):
            return False
        now = time.monotonic()
        cooldown = max(0.0, float(row.get("cooldown") or 0.0))
        with self.voice_condition:
            previous = float(self.voice_last_scheduled.get(key+'|'+cue) or 0.0)
            if previous and now - previous < cooldown:
                return False
            minimum = max(0.0, float(row.get("minDelay") or 0.0))
            maximum = max(minimum, float(row.get("maxDelay") or minimum))
            fraction = secrets.randbelow(1_000_001) / 1_000_000.0 if maximum > minimum else 0.0
            self.voice_last_scheduled[key+'|'+cue] = now
            self.voice_pending.append({
                "cue": cue,
                "carrierKey": key,
                "event": self._voice_schedule_context(event),
                "due": now + minimum + ((maximum - minimum) * fraction),
            })
            self.voice_pending.sort(key=lambda item: float(item.get("due") or 0.0))
            self.voice_condition.notify_all()
        return True

    def _cancel_voice_cues(self, *cues: str, carrier_key: str = "") -> None:
        wanted = {str(cue) for cue in cues if cue}
        if not wanted:
            return
        with self.voice_condition:
            self.voice_pending = [row for row in self.voice_pending if not (str(row.get("cue") or "") in wanted and (not carrier_key or str(row.get("carrierKey") or "") == carrier_key))]
            self.voice_condition.notify_all()
        self._remove_persisted_voice(cues=wanted,carrier_key=carrier_key)

    def _schedule_departure_countdowns(self, event: dict[str, Any]) -> None:
        departure = self._parse_voice_time(event.get("departureTime"))
        if departure is None:
            return
        base_event = self._voice_schedule_context(event)
        base_event["carrierName"] = self._carrier_voice_name(event)
        for cue in ("carrier.countdown_10", "carrier.countdown_5"):
            base = CARRIER_VOICE_CUES[cue]
            lead = float(base.get("leadSeconds") or 0.0)
            context = dict(base_event)
            context["minutes"] = int(round(lead / 60.0))
            fire_at = datetime.fromtimestamp(departure.timestamp() - lead, tz=timezone.utc)
            self._queue_scheduled_voice(cue, context, fire_at)

    def _schedule_cooldown_ready(self, event: dict[str, Any], *, predicted: bool = False) -> None:
        profile = self._carrier_profile_for_event(event)
        settings = self.voice_settings_snapshot(self._carrier_voice_profile_key(profile))
        row = (settings.get("cues") or {}).get("carrier.cooldown_ready") or {}
        if not settings.get("enabled") or not settings.get("carrierPa") or not row.get("enabled"):
            return
        if predicted:
            # Journal DepartureTime already contains server-load-dependent wait.
            departure = self._parse_voice_time(event.get("departureTime"))
            if departure is None:
                return
            estimate = _carrier_scheduled_timing(departure.isoformat())
            fire_at = self._parse_voice_time(estimate.get("readyAt"))
            if fire_at is None:
                return
        else:
            completed = str(event.get("timestamp") or "")
            verified = _carrier_cooldown(completed)
            fire_at = self._parse_voice_time(verified.get("readyAt"))
            if fire_at is None:
                return
        context = self._voice_schedule_context(event)
        context["carrierName"] = self._carrier_voice_name(event)
        context["predicted"] = predicted
        self._queue_scheduled_voice("carrier.cooldown_ready", context, fire_at)

    def handle_voice_event(self, event: dict[str, Any]) -> None:
        cue = str(event.get("type") or "")
        carrier_key = self._carrier_voice_profile_key(self._carrier_profile_for_event(event))
        if cue not in CARRIER_VOICE_CUES:
            if cue in {"docking.denied", "docking.cancelled", "docking.timeout"}:
                self._cancel_voice_cues("docking.requested", "docking.granted", carrier_key=carrier_key)
            return
        if cue in {"carrier.countdown_10", "carrier.countdown_5", "carrier.cooldown_ready"}:
            return
        if self._carrier_profile_for_event(event) is None:
            return

        if cue == "docking.granted":
            self._cancel_voice_cues("docking.requested", carrier_key=carrier_key)
        elif cue == "docking.docked":
            self._cancel_voice_cues("docking.requested", "docking.granted", carrier_key=carrier_key)
        elif cue == "docking.undocked":
            self._cancel_voice_cues("docking.docked", carrier_key=carrier_key)
        elif cue == "carrier.jump_request":
            self._cancel_voice_cues("carrier.jump_request", "carrier.countdown_10", "carrier.countdown_5", "carrier.cooldown_ready", carrier_key=carrier_key)
            self._schedule_departure_countdowns(event)
            # Owner-only: planned readiness is explicitly announced as an estimate.
            owner = self.scout_state().get("ownerCarrier") or {}
            if (isinstance(owner, dict) and str(owner.get("carrierId") or "")
                    and str(owner.get("carrierId")) == str(event.get("carrierId") or "")):
                self._schedule_cooldown_ready(event, predicted=True)
        elif cue == "carrier.jump_cancelled":
            self._cancel_voice_cues("carrier.jump_request", "carrier.countdown_10", "carrier.countdown_5", "carrier.cooldown_ready", carrier_key=carrier_key)
        elif cue == "carrier.jump":
            self._cancel_voice_cues("carrier.jump_request", "carrier.countdown_10", "carrier.countdown_5", "carrier.cooldown_ready", carrier_key=carrier_key)
            self._schedule_cooldown_ready(event)

        self._queue_configured_voice(cue, event)

    def queue_voice_test(self, role: str = VOICE_ROLE_ANNOUNCEMENT, acoustic_profile: str = "", carrier_key: str = "") -> dict[str, Any]:
        if role not in VOICE_ROLE_IDS:
            raise ValueError("voice_role_invalid")
        profile = str(acoustic_profile or "").strip()
        if profile and profile not in ACOUSTIC_PROFILE_IDS:
            raise ValueError("voice_acoustic_profile_invalid")
        carrier = self._carrier_profile_by_key(carrier_key) if carrier_key else self.carrier_voice_context()
        carrier = carrier or self.carrier_voice_context()
        carrier_key = carrier_key or self._carrier_voice_profile_key(carrier)
        name = " ".join(str(carrier.get("name") or carrier.get("callsign") or "").split()) or "Fleet Carrier"
        label = "traffic control" if role == VOICE_ROLE_ATC else "public address"
        request_id = secrets.token_hex(8)
        self._ensure_voice_worker()
        with self.voice_condition:
            self.voice_pending.append({
                "cue": "test",
                "carrierKey": carrier_key,
                "role": role,
                "acousticProfile": profile,
                "text": f"{name} {label} test. Audio link online.",
                "due": time.monotonic(),
                "force": True,
                "requestId": request_id,
            })
            self.voice_pending.sort(key=lambda item: float(item.get("due") or 0.0))
            self.voice_condition.notify_all()
        status = self.voice_status_snapshot()
        status["requestId"] = request_id
        return status

    def queue_voice_cue_test(self, cue: str, carrier_key: str = "") -> dict[str, Any]:
        if cue not in CARRIER_VOICE_CUES:
            raise ValueError("voice_cue_invalid")
        carrier = self._carrier_profile_by_key(carrier_key) if carrier_key else self.carrier_voice_context()
        carrier = carrier or self.carrier_voice_context()
        carrier_key = carrier_key or self._carrier_voice_profile_key(carrier)
        name = " ".join(str(carrier.get("name") or carrier.get("callsign") or "").split()) or "Fleet Carrier"
        event = {
            "relationship": str(carrier.get("relationship") or "visitor"),
            "carrierName": name,
            "marketId": carrier.get("marketId"),
            "stationName": carrier.get("callsign") or name,
            "stationType": "Fleet Carrier",
            "destinationSystem": TEN16_SYSTEM,
            "system": TEN16_SYSTEM,
            "landingPad": 12,
        }
        lead = CARRIER_VOICE_CUES[cue].get("leadSeconds")
        if isinstance(lead, (int, float)):
            event["minutes"] = int(round(float(lead) / 60.0))
        request_id = secrets.token_hex(8)
        self._ensure_voice_worker()
        with self.voice_condition:
            self.voice_pending.append({
                "cue": cue,
                "carrierKey": carrier_key,
                "role": self._voice_role_for_cue(cue),
                "event": event,
                "due": time.monotonic(),
                "force": True,
                "requestId": request_id,
            })
            self.voice_pending.sort(key=lambda item: float(item.get("due") or 0.0))
            self.voice_condition.notify_all()
        status = self.voice_status_snapshot()
        status["requestId"] = request_id
        return status

    def queue_concourse_voice_test(self, slot_index: int, carrier_key: str = "") -> dict[str, Any]:
        if slot_index < 0 or slot_index > 3:
            raise ValueError("concourse_voice_slot_invalid")
        settings = self.voice_settings_snapshot(carrier_key)
        slots = settings.get("concourseVoices") if isinstance(settings.get("concourseVoices"), list) else []
        slot = slots[slot_index] if slot_index < len(slots) and isinstance(slots[slot_index], dict) else {}
        identity = _normalized_voice_identity(slot, self._voice_identity_for_role(settings, VOICE_ROLE_ANNOUNCEMENT))
        carrier = self._carrier_profile_by_key(carrier_key) if carrier_key else self.carrier_voice_context()
        carrier = carrier or self.carrier_voice_context()
        carrier_key = carrier_key or self._carrier_voice_profile_key(carrier)
        name = " ".join(str(carrier.get("name") or carrier.get("callsign") or "").split()) or "Fleet Carrier"
        request_id = secrets.token_hex(8)
        self._ensure_voice_worker()
        with self.voice_condition:
            self.voice_pending.append({
                "cue": "test.concourse",
                "carrierKey": carrier_key,
                "role": VOICE_ROLE_ANNOUNCEMENT,
                "voiceIdentity": identity,
                "acousticProfile": ACOUSTIC_PA,
                "text": f"{name} concourse announcement voice {slot_index + 1}. Audio channel online.",
                "due": time.monotonic(),
                "force": True,
                "requestId": request_id,
            })
            self.voice_pending.sort(key=lambda item: float(item.get("due") or 0.0))
            self.voice_condition.notify_all()
        status = self.voice_status_snapshot()
        status["requestId"] = request_id
        return status

    def _voice_pack_root(self) -> Path:
        return self.store.path.parent / "voices"

    def _kokoro_install_root(self) -> Path:
        return self._voice_pack_root() / "kokoro"

    @staticmethod
    def _directory_size(root: Path) -> int:
        total = 0
        if not root.exists():
            return 0
        for path in root.rglob("*"):
            try:
                if path.is_file():
                    total += path.stat().st_size
            except OSError:
                continue
        return total

    @staticmethod
    def _find_kokoro_paths(root: Path) -> dict[str, Path] | None:
        if not root.exists():
            return None
        exe = next(root.rglob("sherpa-onnx-offline-tts.exe"), None)
        model_root = None
        for model in root.rglob("model.onnx"):
            parent = model.parent
            if (parent / "voices.bin").is_file() and (parent / "tokens.txt").is_file() and (parent / "espeak-ng-data").is_dir():
                model_root = parent
                break
        if exe is None or model_root is None:
            return None
        lexicon = model_root / "lexicon-us-en.txt"
        if not lexicon.is_file():
            return None
        return {
            "exe": exe,
            "model": model_root / "model.onnx",
            "voices": model_root / "voices.bin",
            "tokens": model_root / "tokens.txt",
            "dataDir": model_root / "espeak-ng-data",
            "lexicon": lexicon,
        }

    def _kokoro_paths(self) -> dict[str, Path] | None:
        return self._find_kokoro_paths(self._kokoro_install_root())

    def _refresh_voice_pack_status(self) -> None:
        with self.voice_pack_lock:
            initial=self.voice_pack_status.copy()
            if initial.get("active"):return
        installed = self._kokoro_paths() is not None
        installed_bytes=self._directory_size(self._kokoro_install_root()) if installed else 0
        with self.voice_pack_lock:
            if self.voice_pack_status!=initial:
                return
            self.voice_pack_status.update({
                "installed": installed,
                "active": False,
                "action": "",
                "phase": "ready" if installed else "not_installed",
                "progress": 100 if installed else 0,
                "message": "Kokoro local neural voices ready." if installed else "Kokoro voice pack is optional and not installed.",
                "error": "",
                "downloadBytes": KOKORO_PACK_DOWNLOAD_BYTES,
                "installedBytes": installed_bytes,
            })

    def voice_pack_status_snapshot(self) -> dict[str, Any]:
        with self.voice_pack_lock:
            return json.loads(json.dumps(self.voice_pack_status))

    def _set_voice_pack_status(self, **changes: Any) -> None:
        with self.voice_pack_lock:
            self.voice_pack_status.update(changes)

    @staticmethod
    def _safe_extract_tar(archive: Path, destination: Path) -> None:
        destination.mkdir(parents=True, exist_ok=True)
        root = destination.resolve()
        with tarfile.open(archive, "r:bz2") as bundle:
            for member in bundle.getmembers():
                target = (destination / member.name).resolve()
                if target != root and root not in target.parents:
                    raise RuntimeError("voice_pack_archive_path_invalid")
            bundle.extractall(destination, filter="data")

    def _download_voice_asset(self, url: str, destination: Path, expected_bytes: int, completed_before: int, total_bytes: int) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.unlink(missing_ok=True)
        script = (
            "$ErrorActionPreference='Stop';"
            "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;"
            "Add-Type -AssemblyName System.Net.Http;"
            "$client=New-Object System.Net.Http.HttpClient;"
            "$client.Timeout=[TimeSpan]::FromMinutes(30);"
            "$response=$client.GetAsync(" + _powershell_quote(url) + ",[System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult();"
            "$response.EnsureSuccessStatusCode();"
            "$stream=$response.Content.ReadAsStreamAsync().GetAwaiter().GetResult();"
            "$file=[IO.File]::Open(" + _powershell_quote(str(destination)) + ",[IO.FileMode]::Create,[IO.FileAccess]::Write,[IO.FileShare]::Read);"
            "$buffer=New-Object byte[] 1048576;"
            "$total=[Int64]0;"
            "try{while(($read=$stream.Read($buffer,0,$buffer.Length)) -gt 0){$file.Write($buffer,0,$read);$total+=$read;Write-Output ('BYTES:'+$total)}}"
            "finally{$file.Dispose();$stream.Dispose();$response.Dispose();$client.Dispose()}"
        )
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        process = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            creationflags=flags,
        )
        assert process.stdout is not None
        for line in process.stdout:
            if not line.startswith("BYTES:"):
                continue
            try:
                downloaded = max(0, min(expected_bytes, int(line.split(":", 1)[1].strip())))
            except (TypeError, ValueError):
                continue
            total_downloaded = completed_before + downloaded
            progress = 5 + int(70 * min(1.0, total_downloaded / max(1, total_bytes)))
            self._set_voice_pack_status(progress=progress)
        stderr = process.stderr.read().strip() if process.stderr is not None else ""
        code = process.wait(timeout=30)
        if code != 0:
            raise RuntimeError("voice_pack_download_failed")
        if not destination.is_file() or destination.stat().st_size != expected_bytes:
            raise RuntimeError("voice_pack_download_size_mismatch")

    def start_voice_pack_install(self, *, repair: bool = False) -> dict[str, Any]:
        if os.name != "nt":
            raise ValueError("windows_voice_pack_required")
        with self.voice_pack_lock:
            if self.voice_pack_status.get("active"):
                raise ValueError("voice_pack_busy")
            installed = self._kokoro_paths() is not None
            if installed and not repair:
                return self.voice_pack_status_snapshot()
            self.voice_pack_status.update({
                "installed": installed,
                "active": True,
                "action": "repair" if repair else "install",
                "phase": "starting",
                "progress": 1,
                "message": "Preparing Kokoro local neural voice pack…",
                "error": "",
                "downloadBytes": KOKORO_PACK_DOWNLOAD_BYTES,
            })
        threading.Thread(
            target=self._install_kokoro_worker,
            args=(repair,),
            name="MongrelHudKokoroInstall",
            daemon=True,
        ).start()
        return self.voice_pack_status_snapshot()

    def _install_kokoro_worker(self, repair: bool) -> None:
        voices_root = self._voice_pack_root()
        stage = voices_root / ".kokoro-install"
        final = self._kokoro_install_root()
        backup = voices_root / ".kokoro-old"
        try:
            voices_root.mkdir(parents=True, exist_ok=True)
            shutil.rmtree(stage, ignore_errors=True)
            shutil.rmtree(backup, ignore_errors=True)
            archives = stage / "archives"
            runtime_dir = stage / "runtime"
            model_dir = stage / "model"
            archives.mkdir(parents=True, exist_ok=True)
            runtime_archive = archives / "sherpa-onnx-runtime.tar.bz2"
            model_archive = archives / "kokoro-model.tar.bz2"

            self._set_voice_pack_status(phase="downloading_runtime", progress=5, message="Downloading local TTS engine…")
            self._download_voice_asset(
                KOKORO_ENGINE_URL,
                runtime_archive,
                KOKORO_ENGINE_BYTES,
                0,
                KOKORO_ENGINE_BYTES + KOKORO_MODEL_BYTES,
            )
            if _file_sha256(runtime_archive).casefold() != KOKORO_ENGINE_SHA256:
                raise RuntimeError("voice_pack_runtime_hash_mismatch")

            self._set_voice_pack_status(phase="downloading_model", progress=9, message="Downloading Kokoro neural voice model…")
            self._download_voice_asset(
                KOKORO_MODEL_URL,
                model_archive,
                KOKORO_MODEL_BYTES,
                KOKORO_ENGINE_BYTES,
                KOKORO_ENGINE_BYTES + KOKORO_MODEL_BYTES,
            )
            if _file_sha256(model_archive).casefold() != KOKORO_MODEL_SHA256:
                raise RuntimeError("voice_pack_model_hash_mismatch")

            self._set_voice_pack_status(phase="extracting_runtime", progress=78, message="Extracting local TTS engine…")
            self._safe_extract_tar(runtime_archive, runtime_dir)
            self._set_voice_pack_status(phase="extracting_model", progress=86, message="Extracting Kokoro neural voices…")
            self._safe_extract_tar(model_archive, model_dir)
            runtime_archive.unlink(missing_ok=True)
            model_archive.unlink(missing_ok=True)
            shutil.rmtree(archives, ignore_errors=True)

            self._set_voice_pack_status(phase="validating", progress=94, message="Validating local neural voice pack…")
            paths = self._find_kokoro_paths(stage)
            if paths is None:
                raise RuntimeError("voice_pack_files_missing")
            manifest = {
                "pack": "Kokoro",
                "packId": KOKORO_PACK_ID,
                "engineVersion": KOKORO_ENGINE_VERSION,
                "installedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "engineSha256": KOKORO_ENGINE_SHA256,
                "modelSha256": KOKORO_MODEL_SHA256,
            }
            (stage / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

            self._set_voice_pack_status(phase="installing", progress=97, message="Installing Kokoro local neural voices…")
            if final.exists():
                final.replace(backup)
            try:
                stage.replace(final)
                if self._kokoro_paths() is None:
                    raise RuntimeError("voice_pack_install_validation_failed")
            except Exception:
                if final.exists():
                    shutil.rmtree(final, ignore_errors=True)
                if backup.exists():
                    backup.replace(final)
                raise
            shutil.rmtree(backup, ignore_errors=True)

            self._voice_catalog_worker()
            self._set_voice_pack_status(
                installed=True,
                active=False,
                action="",
                phase="ready",
                progress=100,
                message="Kokoro local neural voices ready.",
                error="",
                installedBytes=self._directory_size(final),
            )
        except Exception as exc:
            shutil.rmtree(stage, ignore_errors=True)
            if backup.exists() and not final.exists():
                try:
                    backup.replace(final)
                except Exception:
                    pass
            self._voice_catalog_worker()
            self._set_voice_pack_status(
                installed=self._kokoro_paths() is not None,
                active=False,
                action="",
                phase="error",
                progress=0,
                message="Kokoro voice pack install failed.",
                error=str(exc).strip() or type(exc).__name__,
            )

    def remove_voice_pack(self) -> dict[str, Any]:
        with self.voice_pack_lock:
            if self.voice_pack_status.get("active"):
                raise ValueError("voice_pack_busy")
            self.voice_pack_status.update({
                "active": True,
                "action": "remove",
                "phase": "removing",
                "message": "Removing Kokoro local neural voice pack…",
                "error": "",
            })
        try:
            shutil.rmtree(self._kokoro_install_root(), ignore_errors=False)
        except FileNotFoundError:
            pass
        except Exception as exc:
            self._set_voice_pack_status(active=False, action="", phase="error", error=str(exc).strip() or type(exc).__name__, message="Could not remove Kokoro voice pack.")
            return self.voice_pack_status_snapshot()

        with self.store.lock:
            voice = normalized_voice_settings(self.store.data.get("voice"))
            changed = False
            roles = voice.get("roles") if isinstance(voice.get("roles"), dict) else {}
            for role in VOICE_ROLE_IDS:
                identity = roles.get(role) if isinstance(roles.get(role), dict) else {}
                if identity.get("voiceProvider") == VOICE_PROVIDER_KOKORO:
                    roles[role] = {"voiceProvider": VOICE_PROVIDER_SYSTEM, "voiceId": "", "voiceName": ""}
                    changed = True
            slots = voice.get("concourseVoices") if isinstance(voice.get("concourseVoices"), list) else []
            for index, slot in enumerate(slots):
                if isinstance(slot, dict) and slot.get("voiceProvider") == VOICE_PROVIDER_KOKORO:
                    slots[index] = {**slot, "voiceProvider": VOICE_PROVIDER_SYSTEM, "voiceId": "", "voiceName": ""}
                    changed = True
            profiles = self.store.data.get("voiceProfiles")
            profiles = dict(profiles) if isinstance(profiles, dict) else {}
            for key, saved in profiles.items():
                candidate = normalized_voice_settings(saved)
                changed_profile = False
                for role, identity in candidate["roles"].items():
                    if identity.get("voiceProvider") == VOICE_PROVIDER_KOKORO:
                        candidate["roles"][role] = {"voiceProvider":"system","voiceId":"","voiceName":""}
                        changed_profile = True
                for index, slot in enumerate(candidate["concourseVoices"]):
                    if slot.get("voiceProvider") == VOICE_PROVIDER_KOKORO:
                        candidate["concourseVoices"][index] = {**slot,"voiceProvider":"system","voiceId":"","voiceName":""}
                        changed_profile = True
                if changed_profile:
                    profiles[key] = normalized_voice_settings(candidate)
                    changed = True
            if changed:
                voice["roles"] = roles
                voice["concourseVoices"] = slots
                self.store.data["voice"] = normalized_voice_settings(voice)
                self.store.data["voiceProfiles"] = profiles
                self.store.save()
        self._voice_catalog_worker()
        self._set_voice_pack_status(
            installed=False,
            active=False,
            action="",
            phase="not_installed",
            progress=0,
            message="Kokoro voice pack is optional and not installed.",
            error="",
            installedBytes=0,
        )
        return self.voice_pack_status_snapshot()

    def _kokoro_voice_catalog(self) -> list[dict[str, str]]:
        if self._kokoro_paths() is None:
            return []
        return [
            {
                "provider": VOICE_PROVIDER_KOKORO,
                "providerLabel": VOICE_PROVIDER_LABELS[VOICE_PROVIDER_KOKORO],
                "id": key,
                "name": name,
                "culture": culture,
                "gender": gender,
                "age": "",
                "description": f"Kokoro local neural voice · {key}",
            }
            for key, _sid, name, gender, culture in KOKORO_ENGLISH_VOICES
        ]

    @staticmethod
    def _system_speech_voice_catalog() -> list[dict[str, str]]:
        if os.name != "nt":
            return []
        script = (
            "$ErrorActionPreference='Stop';"
            "$OutputEncoding=[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
            "Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            "$rows=@($s.GetInstalledVoices()|ForEach-Object{$v=$_.VoiceInfo;[PSCustomObject]@{id=$v.Name;name=$v.Name;culture=$v.Culture.Name;gender=$v.Gender.ToString();age=$v.Age.ToString()}});"
            "$s.Dispose();$rows|ConvertTo-Json -Compress"
        )
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=flags,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError("system_speech_catalog_failed")
        raw = result.stdout.strip()
        if not raw:
            return []
        try:
            payload = json.loads(raw)
        except Exception as exc:
            raise RuntimeError("system_speech_catalog_invalid_json") from exc
        rows = payload if isinstance(payload, list) else [payload] if isinstance(payload, dict) else []
        out: list[dict[str, str]] = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            name = " ".join(str(row.get("name") or "").split())[:160]
            voice_id = " ".join(str(row.get("id") or name).split())[:512]
            key = (VOICE_PROVIDER_SYSTEM, voice_id.casefold())
            if not name or not voice_id or key in seen:
                continue
            seen.add(key)
            out.append({
                "provider": VOICE_PROVIDER_SYSTEM,
                "providerLabel": VOICE_PROVIDER_LABELS[VOICE_PROVIDER_SYSTEM],
                "id": voice_id,
                "name": name,
                "culture": " ".join(str(row.get("culture") or "").split())[:32],
                "gender": " ".join(str(row.get("gender") or "").split())[:32],
                "age": " ".join(str(row.get("age") or "").split())[:32],
                "description": "",
            })
        return sorted(out, key=lambda row: row["name"].casefold())

    @staticmethod
    def _winrt_voice_catalog() -> list[dict[str, str]]:
        if os.name != "nt":
            return []
        script = (
            "$ErrorActionPreference='Stop';"
            "$OutputEncoding=[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
            "[Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]>$null;"
            "$rows=@([Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices|ForEach-Object{"
            "[PSCustomObject]@{id=$_.Id;name=$_.DisplayName;culture=$_.Language;gender=$_.Gender.ToString();description=$_.Description}"
            "});$rows|ConvertTo-Json -Compress"
        )
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=flags,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError("winrt_voice_catalog_failed")
        raw = result.stdout.strip()
        if not raw:
            return []
        try:
            payload = json.loads(raw)
        except Exception as exc:
            raise RuntimeError("winrt_voice_catalog_invalid_json") from exc
        rows = payload if isinstance(payload, list) else [payload] if isinstance(payload, dict) else []
        out: list[dict[str, str]] = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            voice_id = " ".join(str(row.get("id") or "").split())[:512]
            name = " ".join(str(row.get("name") or "").split())[:160]
            key = (VOICE_PROVIDER_WINRT, voice_id.casefold())
            if not voice_id or not name or key in seen:
                continue
            seen.add(key)
            out.append({
                "provider": VOICE_PROVIDER_WINRT,
                "providerLabel": VOICE_PROVIDER_LABELS[VOICE_PROVIDER_WINRT],
                "id": voice_id,
                "name": name,
                "culture": " ".join(str(row.get("culture") or "").split())[:32],
                "gender": " ".join(str(row.get("gender") or "").split())[:32],
                "age": "",
                "description": " ".join(str(row.get("description") or "").split())[:240],
            })
        return sorted(out, key=lambda row: row["name"].casefold())

    def _voice_catalog_worker(self) -> None:
        catalog: list[dict[str, str]] = []
        errors: dict[str, str] = {}
        for provider, loader in (
            (VOICE_PROVIDER_KOKORO, self._kokoro_voice_catalog),
            (VOICE_PROVIDER_WINRT, self._winrt_voice_catalog),
            (VOICE_PROVIDER_SYSTEM, self._system_speech_voice_catalog),
        ):
            try:
                catalog.extend(loader())
            except Exception as exc:
                errors[provider] = str(exc).strip() or type(exc).__name__
        provider_order = {
            VOICE_PROVIDER_KOKORO: 0,
            VOICE_PROVIDER_WINRT: 1,
            VOICE_PROVIDER_SYSTEM: 2,
        }
        catalog.sort(key=lambda row: (
            provider_order.get(str(row.get("provider") or ""), 99),
            str(row.get("name") or "").casefold(),
        ))
        with self.lock:
            self.voice_catalog = catalog
            self.voice_catalog_errors = errors
            self.voice_catalog_error = " · ".join(f"{provider}:{error}" for provider, error in sorted(errors.items()))

    def _voice_temp_file(self, prefix: str) -> Path:
        temp_dir = self.store.path.parent / "voice-temp"
        temp_dir.mkdir(parents=True, exist_ok=True)
        return temp_dir / f"{prefix}-{secrets.token_hex(8)}.wav"

    @staticmethod
    def _process_pcm16_wav(path: Path, volume: int, acoustic_profile: str, local_comms_character: str = LOCAL_COMMS_BLEND) -> None:
        profile = acoustic_profile if acoustic_profile in ACOUSTIC_PROFILE_IDS else ACOUSTIC_LOCAL
        level = max(0.0, min(1.0, int(volume) / 100.0))
        with wave.open(str(path), "rb") as reader:
            params = reader.getparams()
            if params.sampwidth != 2:
                raise RuntimeError("voice_wav_format_unsupported")
            frames = reader.readframes(params.nframes)

        samples = array("h")
        samples.frombytes(frames)
        if sys.byteorder != "little":
            samples.byteswap()
        source = [float(sample) for sample in samples]
        channels = max(1, int(params.nchannels))
        sample_rate = max(8000, int(params.framerate))
        processed = list(source)

        if profile == ACOUSTIC_REMOTE:
            # Carrier command-link sound: obvious voice-band filtering,
            # compression/saturation, light carrier hiss and short link tones.
            dt = 1.0 / sample_rate
            hp_rc = 1.0 / (2.0 * math.pi * 520.0)
            hp_alpha = hp_rc / (hp_rc + dt)
            lp_rc = 1.0 / (2.0 * math.pi * 2350.0)
            lp_alpha = dt / (lp_rc + dt)
            slap_frames = max(1, int(sample_rate * 0.014))
            filtered = [0.0] * len(source)
            for channel in range(channels):
                prev_x = 0.0
                prev_hp = 0.0
                low = 0.0
                for idx in range(channel, len(source), channels):
                    x = source[idx]
                    high = hp_alpha * (prev_hp + x - prev_x)
                    prev_x = x
                    prev_hp = high
                    low += lp_alpha * (high - low)
                    compressed = math.tanh(low / 4400.0) * 15300.0
                    frame = idx // channels
                    old_frame = frame - slap_frames
                    if old_frame >= 0:
                        compressed += source[(old_frame * channels) + channel] * 0.040

                    # Slightly degrade intelligibility without making the link
                    # sound broken: mild amplitude quantization plus low static.
                    compressed = round(compressed / 170.0) * 170.0
                    noise_state = ((frame * 1103515245 + 12345) & 0x7fffffff)
                    static = ((noise_state / 1073741823.5) - 1.0) * 165.0
                    speech_gate = min(1.0, abs(x) / 2600.0)
                    static *= 0.35 + (0.65 * speech_gate)

                    # Subtle carrier tones stay underneath the voice while the
                    # gated static gives the transmission a live radio texture.
                    carrier = (
                        math.sin(2.0 * math.pi * 1780.0 * (frame / sample_rate)) * 70.0
                        + math.sin(2.0 * math.pi * 2320.0 * (frame / sample_rate)) * 35.0
                    )
                    filtered[idx] = compressed + carrier + static

            # Preserve perceived loudness after cutting the bass/treble.
            source_rms = math.sqrt(sum(sample * sample for sample in source) / max(1, len(source)))
            filtered_rms = math.sqrt(sum(sample * sample for sample in filtered) / max(1, len(filtered)))
            gain = min(2.0, max(0.75, (source_rms * 1.12) / filtered_rms)) if filtered_rms > 1.0 else 1.0
            filtered = [sample * gain for sample in filtered]

            def tone_frames(frequency: float, seconds: float, amplitude: float) -> list[float]:
                count = max(1, int(sample_rate * seconds))
                fade = max(1, int(sample_rate * 0.008))
                out: list[float] = []
                for frame in range(count):
                    envelope = 1.0
                    if frame < fade:
                        envelope = frame / fade
                    elif frame >= count - fade:
                        envelope = max(0.0, (count - frame - 1) / fade)
                    sample = math.sin(2.0 * math.pi * frequency * (frame / sample_rate)) * amplitude * envelope
                    out.extend([sample] * channels)
                return out

            silence = lambda seconds: [0.0] * (max(1, int(sample_rate * seconds)) * channels)
            pre = (
                tone_frames(1040.0, 0.055, 6200.0)
                + silence(0.018)
                + tone_frames(1480.0, 0.040, 5200.0)
                + silence(0.050)
            )
            post = (
                silence(0.045)
                + tone_frames(1480.0, 0.038, 5000.0)
                + silence(0.014)
                + tone_frames(920.0, 0.052, 6000.0)
                + silence(0.025)
            )
            processed = pre + filtered + post

        elif profile == ACOUSTIC_LOCAL:
            # Local carrier traffic should blend with Elite's own comms rather
            # than sounding like pristine studio TTS. Presets let Wolf A/B the
            # amount of degradation live without requiring another HUD build.
            character = local_comms_character if local_comms_character in LOCAL_COMMS_CHARACTER_IDS else LOCAL_COMMS_BLEND
            if character != LOCAL_COMMS_CLEAN:
                params_by_character = {
                    LOCAL_COMMS_LIGHT: (170.0, 5400.0, 7600.0, 13000.0, 70.0, 38.0),
                    LOCAL_COMMS_BLEND: (240.0, 4450.0, 6500.0, 13700.0, 105.0, 72.0),
                    LOCAL_COMMS_GRITTY: (320.0, 3550.0, 5600.0, 14200.0, 135.0, 108.0),
                }
                hp_hz, lp_hz, compression_scale, output_scale, quantum, static_amp = params_by_character[character]
                dt = 1.0 / sample_rate
                hp_rc = 1.0 / (2.0 * math.pi * hp_hz)
                hp_alpha = hp_rc / (hp_rc + dt)
                lp_rc = 1.0 / (2.0 * math.pi * lp_hz)
                lp_alpha = dt / (lp_rc + dt)
                filtered = [0.0] * len(source)
                for channel in range(channels):
                    prev_x = 0.0
                    prev_hp = 0.0
                    low = 0.0
                    for idx in range(channel, len(source), channels):
                        x = source[idx]
                        high = hp_alpha * (prev_hp + x - prev_x)
                        prev_x = x
                        prev_hp = high
                        low += lp_alpha * (high - low)
                        shaped = math.tanh(low / compression_scale) * output_scale
                        shaped = round(shaped / quantum) * quantum
                        frame = idx // channels
                        noise_state = ((frame * 1664525 + 1013904223) & 0xffffffff)
                        static = ((noise_state / 2147483647.5) - 1.0) * static_amp
                        speech_gate = min(1.0, abs(x) / 3000.0)
                        static *= 0.18 + (0.82 * speech_gate)
                        filtered[idx] = shaped + static

                # Keep the chosen character close to the clean reference in
                # perceived level; the difference should be texture/clarity.
                source_rms = math.sqrt(sum(sample * sample for sample in source) / max(1, len(source)))
                filtered_rms = math.sqrt(sum(sample * sample for sample in filtered) / max(1, len(filtered)))
                gain = min(1.55, max(0.80, (source_rms * 1.03) / filtered_rms)) if filtered_rms > 1.0 else 1.0
                processed = [sample * gain for sample in filtered]

        elif profile in {ACOUSTIC_PA, ACOUSTIC_HANGAR}:
            # Mounted PA reflections are intentionally more obvious than 0.14.1:
            # the interior has a firm short-room echo, while the hangar carries
            # a longer metallic tail.
            taps = (
                ((0.055, 0.36), (0.115, 0.27), (0.205, 0.19), (0.335, 0.12), (0.500, 0.065))
                if profile == ACOUSTIC_PA
                else ((0.080, 0.42), (0.180, 0.33), (0.330, 0.25), (0.520, 0.18), (0.760, 0.115), (1.050, 0.065))
            )
            delayed = [(max(1, int(sample_rate * seconds)), gain) for seconds, gain in taps]
            tail_frames = max(delay for delay, _gain in delayed)
            frame_count = len(source) // channels
            processed = list(source) + ([0.0] * (tail_frames * channels))

            lp_cutoff = 6600.0 if profile == ACOUSTIC_PA else 5400.0
            dt = 1.0 / sample_rate
            lp_rc = 1.0 / (2.0 * math.pi * lp_cutoff)
            lp_alpha = dt / (lp_rc + dt)
            dry_filtered = [0.0] * len(source)
            for channel in range(channels):
                low = 0.0
                for idx in range(channel, len(source), channels):
                    low += lp_alpha * (source[idx] - low)
                    dry_filtered[idx] = low

            total_frames = frame_count + tail_frames
            dry_gain = 0.94 if profile == ACOUSTIC_PA else 0.90
            for frame in range(total_frames):
                for channel in range(channels):
                    idx = (frame * channels) + channel
                    dry = (dry_filtered[idx] * dry_gain) if idx < len(dry_filtered) else 0.0
                    wet = 0.0
                    for delay_frames, gain in delayed:
                        old_frame = frame - delay_frames
                        if 0 <= old_frame < frame_count:
                            wet += dry_filtered[(old_frame * channels) + channel] * gain
                    processed[idx] = dry + wet

        # Local comms deliberately stays clean. All profiles share final gain.
        output_samples = array("h")
        for sample in processed:
            value = sample * level
            output_samples.append(max(-32768, min(32767, int(round(value)))))
        if sys.byteorder != "little":
            output_samples.byteswap()

        temp = path.with_suffix(".processed.wav")
        with wave.open(str(temp), "wb") as writer:
            writer.setparams(params)
            writer.writeframes(output_samples.tobytes())
        temp.replace(path)

    def _play_voice_wav(self, path: Path, volume: int, acoustic_profile: str) -> None:
        settings = self.voice_settings_snapshot()
        local_character = str(settings.get("localCommsCharacter") or LOCAL_COMMS_BLEND).strip().lower()
        self._process_pcm16_wav(path, volume, acoustic_profile, local_character)
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME)

    def _speak_system_speech(self, text: str, volume: int, rate: int, voice_id: str = "", acoustic_profile: str = ACOUSTIC_LOCAL) -> None:
        if os.name != "nt":
            raise RuntimeError("windows_speech_required")
        safe_text = " ".join(str(text or "").split())[:600]
        selected = " ".join(str(voice_id or "").split())[:512]
        if not safe_text:
            return
        output = self._voice_temp_file("system")
        select = "$s.SelectVoice(" + _powershell_quote(selected) + ");" if selected else ""
        script = (
            "$ErrorActionPreference='Stop';"
            "Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            + select
            + "$s.Volume=100;"
            + f"$s.Rate={max(-3, min(3, int(rate)))};"
            + "$s.SetOutputToWaveFile(" + _powershell_quote(str(output)) + ");"
            + "try{$s.Speak(" + _powershell_quote(safe_text) + ")}finally{"
            + "try{$s.SetOutputToDefaultAudioDevice()}catch{};$s.Dispose()}"
        )
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                capture_output=True,
                text=True,
                timeout=90,
                creationflags=flags,
                check=False,
            )
            if result.returncode != 0 or not output.is_file() or output.stat().st_size < 44:
                raise RuntimeError("system_speech_failed")
            self._play_voice_wav(output, volume, acoustic_profile)
        finally:
            output.unlink(missing_ok=True)

    def _speak_winrt(self, text: str, volume: int, rate: int, voice_id: str, acoustic_profile: str = ACOUSTIC_LOCAL) -> None:
        if os.name != "nt":
            raise RuntimeError("windows_speech_required")
        safe_text = " ".join(str(text or "").split())[:600]
        selected = " ".join(str(voice_id or "").split())[:512]
        if not safe_text:
            return
        if not selected:
            raise RuntimeError("winrt_voice_required")
        rate_value = max(0.5, min(6.0, 1.18 ** max(-3, min(3, int(rate)))))
        output = self._voice_temp_file("winrt")
        script = (
            "$ErrorActionPreference='Stop';"
            "Add-Type -AssemblyName System.Runtime.WindowsRuntime;"
            "[Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]>$null;"
            "[Windows.Media.SpeechSynthesis.SpeechSynthesisStream,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]>$null;"
            "function Await-WinRt($Operation,[Type]$ResultType){"
            "$method=[System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object{$_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1}|Select-Object -First 1;"
            "if(-not $method){throw 'winrt_astask_unavailable'};"
            "$task=$method.MakeGenericMethod($ResultType).Invoke($null,@($Operation));"
            "$task.GetAwaiter().GetResult()"
            "};"
            "$s=New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer;"
            "$voice=[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices|Where-Object{$_.Id -eq " + _powershell_quote(selected) + "}|Select-Object -First 1;"
            "if(-not $voice){throw 'winrt_voice_not_found'};"
            "$s.Voice=$voice;"
            "$s.Options.AudioVolume=1.0;"
            + f"$s.Options.SpeakingRate={rate_value:.4f};"
            + "$stream=Await-WinRt ($s.SynthesizeTextToStreamAsync(" + _powershell_quote(safe_text) + ")) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]);"
            + "$path=" + _powershell_quote(str(output)) + ";"
            + "try{"
            + "$net=[System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream);"
            + "$file=[IO.File]::Create($path);"
            + "try{$net.CopyTo($file)}finally{$file.Dispose();$net.Dispose()}"
            + "}finally{try{$stream.Dispose()}catch{};try{$s.Dispose()}catch{}}"
        )
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                capture_output=True,
                text=True,
                timeout=90,
                creationflags=flags,
                check=False,
            )
            if result.returncode != 0 or not output.is_file() or output.stat().st_size < 44:
                raise RuntimeError("winrt_speech_failed")
            self._play_voice_wav(output, volume, acoustic_profile)
        finally:
            output.unlink(missing_ok=True)

    def _speak_kokoro(self, text: str, volume: int, rate: int, voice_id: str, acoustic_profile: str = ACOUSTIC_LOCAL) -> None:
        if os.name != "nt":
            raise RuntimeError("windows_speech_required")
        paths = self._kokoro_paths()
        if paths is None:
            raise RuntimeError("kokoro_voice_pack_not_installed")
        key = " ".join(str(voice_id or "").split())[:80]
        sid = KOKORO_VOICE_SIDS.get(key)
        if sid is None:
            raise RuntimeError("kokoro_voice_not_found")
        safe_text = " ".join(str(text or "").split())[:600]
        if not safe_text:
            return
        speed = max(0.65, min(1.55, 1.15 ** max(-3, min(3, int(rate)))))
        output = self._voice_temp_file("kokoro")
        args = [
            str(paths["exe"]),
            f"--kokoro-model={paths['model']}",
            f"--kokoro-voices={paths['voices']}",
            f"--kokoro-tokens={paths['tokens']}",
            f"--kokoro-data-dir={paths['dataDir']}",
            f"--kokoro-lexicon={paths['lexicon']}",
            "--num-threads=4",
            f"--sid={sid}",
            f"--speed={speed:.4f}",
            f"--output-filename={output}",
            safe_text,
        ]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            result = subprocess.run(
                args,
                cwd=str(paths["exe"].parent),
                capture_output=True,
                text=True,
                timeout=120,
                creationflags=flags,
                check=False,
            )
            if result.returncode != 0 or not output.is_file() or output.stat().st_size < 44:
                raise RuntimeError("kokoro_speech_failed")
            self._play_voice_wav(output, volume, acoustic_profile)
        finally:
            output.unlink(missing_ok=True)

    def _speak_voice_provider(
        self,
        provider: str,
        text: str,
        volume: int,
        rate: int,
        voice_id: str = "",
        acoustic_profile: str = ACOUSTIC_LOCAL,
    ) -> None:
        provider = str(provider or VOICE_PROVIDER_SYSTEM).strip().lower()
        profile = acoustic_profile if acoustic_profile in ACOUSTIC_PROFILE_IDS else ACOUSTIC_LOCAL
        if provider == VOICE_PROVIDER_KOKORO:
            self._speak_kokoro(text, volume, rate, voice_id, profile)
            return
        if provider == VOICE_PROVIDER_WINRT:
            self._speak_winrt(text, volume, rate, voice_id, profile)
            return
        if provider == VOICE_PROVIDER_SYSTEM:
            self._speak_system_speech(text, volume, rate, voice_id, profile)
            return
        raise RuntimeError("voice_provider_unsupported")

    def _voice_loop(self) -> None:
        while True:
            item: dict[str, Any] | None = None
            try:
                with self.voice_condition:
                    while not self.voice_pending:
                        self.voice_condition.wait(timeout=5.0)
                    if not self.voice_pending:
                        continue
                    now = time.monotonic()
                    due = float(self.voice_pending[0].get("due") or now)
                    if due > now:
                        self.voice_condition.wait(timeout=min(5.0, due - now))
                        continue
                    item = self.voice_pending.pop(0)
                    self.voice_runtime["speaking"] = True
                    self.voice_runtime["lastError"] = ""

                schedule_id = str(item.get("persistentId") or "")
                if schedule_id:
                    self._remove_persisted_voice(schedule_id=schedule_id)

                event = item.get("event") if isinstance(item.get("event"), dict) else {}
                carrier_key = str(item.get("carrierKey") or self._carrier_voice_profile_key(self._carrier_profile_for_event(event)))
                settings = self.voice_settings_snapshot(carrier_key)
                cue = str(item.get("cue") or "")
                force = bool(item.get("force"))
                request_id = str(item.get("requestId") or "")
                row = (settings.get("cues") or {}).get(cue) or {}
                if not force and (not settings.get("enabled") or not settings.get("carrierPa") or not row.get("enabled", True)):
                    with self.voice_condition:
                        self.voice_runtime["speaking"] = False
                        self.voice_condition.notify_all()
                    continue

                text = str(item.get("text") or "") if item.get("text") is not None else self._voice_text_for_event(cue, event)
                if not text:
                    with self.voice_condition:
                        self.voice_runtime.update({
                            "speaking": False,
                            "lastRequestId": request_id,
                            "lastError": "voice_text_empty",
                            "lastErrorAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                        })
                        self.voice_condition.notify_all()
                    continue

                role = str(item.get("role") or self._voice_role_for_cue(cue))
                if role not in VOICE_ROLE_IDS:
                    role = VOICE_ROLE_ANNOUNCEMENT
                direct_identity = item.get("voiceIdentity") if isinstance(item.get("voiceIdentity"), dict) else None
                identity = _normalized_voice_identity(direct_identity) if direct_identity else self._voice_identity_for_role(settings, role)
                # Published provider identifiers are advisory, not guaranteed to
                # be installed on a visitor's PC. Never fail the cue merely
                # because another commander selected a different voice pack.
                with self.lock:
                    available = list(self.voice_catalog)
                identity_id = str(identity.get("voiceId") or identity.get("voiceName") or "")
                if identity_id and available and not any(
                    row.get("provider") == identity.get("voiceProvider") and
                    (str(row.get("id") or "") == identity_id or str(row.get("name") or "") == identity_id)
                    for row in available
                ):
                    identity = _normalized_voice_identity(None)
                forced_profile = str(item.get("acousticProfile") or "")
                acoustic_profile = forced_profile if forced_profile in ACOUSTIC_PROFILE_IDS else self._voice_acoustic_profile()

                self._speak_voice_provider(
                    str(identity.get("voiceProvider") or VOICE_PROVIDER_SYSTEM),
                    text,
                    int(settings.get("volume") if settings.get("volume") is not None else 75),
                    int(settings.get("rate") or 0),
                    str(identity.get("voiceId") or identity.get("voiceName") or ""),
                    acoustic_profile,
                )
                with self.voice_condition:
                    self.voice_runtime.update({
                        "lastCue": cue,
                        "lastRole": role,
                        "lastAcousticProfile": acoustic_profile,
                        "lastText": text,
                        "lastSpokenAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                        "lastRequestId": request_id,
                        "lastError": "",
                        "lastErrorAt": "",
                    })
            except Exception as exc:
                message = str(exc).strip() or type(exc).__name__
                request_id = str(item.get("requestId") or "") if isinstance(item, dict) else ""
                with self.voice_condition:
                    self.voice_runtime.update({
                        "lastRequestId": request_id,
                        "lastError": message,
                        "lastErrorAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    })
            finally:
                with self.voice_condition:
                    self.voice_runtime["speaking"] = False
                    self.voice_condition.notify_all()


    @staticmethod
    def target_identity(target: dict[str, Any] | None) -> str:
        if not isinstance(target, dict):
            return ""
        pilot = " ".join(str(target.get("pilotName") or "").split()).casefold()
        ship = " ".join(str(target.get("ship") or "").split()).casefold()
        faction = " ".join(str(target.get("faction") or "").split()).casefold()
        if pilot:
            return "|".join((pilot, ship))
        if ship:
            return "|".join((ship, faction))
        return ""

    @staticmethod
    def _same_target_capture(row: dict[str, Any], target_key: str, target: dict[str, Any]) -> bool:
        if str(row.get("key") or "") == target_key:
            return True
        old_pilot = " ".join(str(row.get("pilotName") or "").split()).casefold()
        new_pilot = " ".join(str(target.get("pilotName") or "").split()).casefold()
        old_ship = " ".join(str(row.get("ship") or "").split()).casefold()
        new_ship = " ".join(str(target.get("ship") or "").split()).casefold()
        return bool(old_pilot and new_pilot and old_pilot == new_pilot and old_ship == new_ship)

    def _warm_ocr(self) -> None:
        if not OCR_AVAILABLE:
            return
        # A scan requested during warmup joins the same initialization. Keep
        # the status lock short so Controller polling never waits on ONNX.
        with self.ocr_init_lock:
            with self.ocr_lock:
                if self.ocr_engine is not None:return
            try:
                engine = _load_ocr_runtime()()
                with self.ocr_lock:
                    self.ocr_engine = engine
                    self.ocr_status = {"available": True, "ready": True, "error": ""}
            except Exception as exc:
                with self.ocr_lock:
                    self.ocr_status = {"available": RapidOCR is not None, "ready": False,
                                       "error": f"ocr_init_failed:{type(exc).__name__}"}

    def _ocr_engine_ready(self) -> Any:
        with self.ocr_lock:
            engine = self.ocr_engine
        if engine is not None:
            return engine
        self._warm_ocr()
        with self.ocr_lock:
            return self.ocr_engine

    @staticmethod
    def _foreground_capture() -> Any:
        if os.name != "nt" or ImageGrab is None:
            raise RuntimeError("screen_capture_unavailable")
        hwnd = deck_active_window()
        if not hwnd:
            raise RuntimeError("elite_not_in_foreground")
        rect = wintypes.RECT()
        if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            raise RuntimeError("foreground_window_rect_failed")
        if rect.right <= rect.left or rect.bottom <= rect.top:
            raise RuntimeError("foreground_window_rect_invalid")
        width, height = rect.right-rect.left, rect.bottom-rect.top
        left = max(0, min(width - 1, round(width * TARGET_CAPTURE_REGION[0])))
        top = max(0, min(height - 1, round(height * TARGET_CAPTURE_REGION[1])))
        right = max(left + 1, min(width, round(width * TARGET_CAPTURE_REGION[2])))
        bottom = max(top + 1, min(height, round(height * TARGET_CAPTURE_REGION[3])))
        crop = ImageGrab.grab(bbox=(rect.left+left, rect.top+top, rect.left+right, rect.top+bottom), all_screens=True)
        if deck_active_window() != hwnd:
            raise RuntimeError("elite_focus_changed")
        if crop.width > 1600:
            ratio = 1600.0 / crop.width
            crop = crop.resize((1600, max(1, round(crop.height * ratio))))
        if ImageOps is not None and ImageEnhance is not None:
            crop = ImageOps.autocontrast(ImageOps.grayscale(crop))
            crop = ImageEnhance.Contrast(crop).enhance(1.6).convert("RGB")
        return crop

    def _ocr_modules_from_image(self, image: Any, engine: Any) -> list[str]:
        if np is None:
            return []
        result, _elapsed = engine(np.array(image))
        rows = result or []
        detected: list[tuple[float, float, str]] = []
        for row in rows:
            try:
                box, text, score = row
                if float(score) < 0.32:
                    continue
                name = match_module_name(text)
                if not name:
                    continue
                ys = [float(point[1]) for point in box]
                xs = [float(point[0]) for point in box]
                detected.append((sum(ys) / len(ys), sum(xs) / len(xs), name))
            except Exception:
                continue
        detected.sort(key=lambda item: (item[0], item[1]))
        out: list[str] = []
        last_y = None
        last_name = None
        for y, _x, name in detected:
            if name == last_name and last_y is not None and abs(y - last_y) < 8:
                continue
            out.append(name)
            last_y, last_name = y, name
        return out

    def target_intel(self, target: dict[str, Any] | None = None) -> dict[str, Any] | None:
        current = target if isinstance(target, dict) else (self.scout_state().get("target") or {})
        key = self.target_identity(current)
        if not key:
            return None
        with self.lock:
            scope=self._scan_target_scope()
            for row in self.recent_targets:
                if scope and scope[-1]==key and row.get("scope")==scope:
                    return json.loads(json.dumps(row))
        return None

    def recent_target_snapshot(self) -> list[dict[str, Any]]:
        with self.lock:
            return json.loads(json.dumps(self.recent_targets))

    def scan_status_snapshot(self) -> dict[str, Any]:
        with self.lock, self.ocr_lock:
            status = dict(self.target_scan_status)
            status["ocr"] = dict(self.ocr_status)
            return status

    def _scan_target_scope(self):
        # Called under the HUD lock; refuse ambiguous, stale, or disconnected targets.
        state = self.snapshot.data
        target = state.get("target") or {}
        system = state.get("system") or {}
        if not isinstance(target,dict) or not isinstance(system,dict): return None
        if not self.snapshot.connected or time.monotonic()-getattr(self,"last_scout_success_monotonic",0) > 5:
            return None
        if target.get("locked") is not True or not target.get("pilotName") or not target.get("ship"):
            return None
        if state.get("source") == "standalone-scout-hud-compatibility":
            try:
                stamp = datetime.fromisoformat(str(target.get("timestamp")).replace("Z","+00:00"))
                age = (datetime.now(timezone.utc)-stamp).total_seconds()
            except (ValueError, TypeError):
                return None
            if ("combatTarget" not in (state.get("supportedCapabilities") or [])
                    or "combatTarget" in (state.get("unsupportedCapabilities") or [])
                    or target.get("source") != "standalone_live_ship_targeted"
                    or not 0 <= age <= 120 or not system.get("address")
                    or str(system.get("address")) != str(target.get("systemAddress"))
                    or not system.get("name")
                    or str(system.get("name")).casefold() != str(target.get("systemName")).casefold()):
                return None
        if not state.get("sessionId"):
            return None
        return [str(state["sessionId"]), str(system.get("address") or system.get("name") or ""), self.target_identity(target)]

    def target_loadout_observation(self):
        with self.lock:
            scope = self._scan_target_scope()
            if not scope:
                return None
            t = self.snapshot.data["target"]
            base = {"pilotName":str(t["pilotName"]), "ship":str(t["ship"])}
            scan = self.target_scan_status
            if scan.get("scope")==scope and scan.get("phase") in ("capturing","reading","aborting","error"):
                phase=scan["phase"]
                return {**base,"state":"READING" if phase in ("capturing","reading") else "FAILED",
                        "groups":scan.get("groups",{}) if phase=="reading" else {}}
            for row in self.recent_targets:
                if row.get("scope")==scope:
                    return {**base,"state":"OBSERVED","groups":row["groups"]}
            return {**base,"state":"READY","groups":{}}

    def finish_target_scan(self):
        with self.lock:
            if self.target_scan_status.get("phase") == "capturing":
                self.target_scan_finish.set()
                self.target_scan_status["message"] = "FINISHING CAPTURE"
            return self.scan_status_snapshot()

    def start_target_scan(self) -> dict[str, Any]:
        with self.lock:
            scope = self._scan_target_scope()
            if not scope:
                raise ValueError("locked_identified_target_required")
            target = dict(self.snapshot.data["target"])
            key = scope[-1]
            if self.target_scan_status.get("active"):
                raise ValueError("target_scan_active")
            self.target_scan_finish.clear()
            self.target_scan_status = {
                "scope": scope,
                "active": True,
                "phase": "capturing",
                "progress": 0,
                "message": "SCANNING — SCROLL / PAUSE",
                "error": "",
                "targetKey": key,
                "pilotName": str(target.get("pilotName") or ""),
                "ship": str(target.get("ship") or ""),
                "startedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "groups": {"offense": [], "defense": [], "special": []},
                "framesCaptured": 0,
                "framesRead": 0,
                "analyzedFrames": 0,
            }
        threading.Thread(target=self._run_target_scan, args=(key, dict(target), scope), name="MongrelHudTargetScan", daemon=True).start()
        return self.scan_status_snapshot()

    def _run_target_scan(self, target_key: str, target: dict[str, Any], scope: list[str]) -> None:
        try:
            # Even a cold OCR startup should not delay collecting the scroll.
            # The single worker initializes the engine while capture proceeds.
            engine = None

            recognized_by_index: dict[int, list[str]] = {}
            futures = []
            frames_captured = 0
            previous_digest = None
            previous_modules = []
            def require_same_target():
                with self.lock:
                    if self._scan_target_scope() != scope:
                        raise RuntimeError("target_changed_during_capture")

            def analyze_frame(index: int, frame: Any) -> list[str]:
                nonlocal previous_digest, previous_modules, engine
                if engine is None:
                    engine = self._ocr_engine_ready()
                    if engine is None:
                        raise RuntimeError(self.ocr_status.get("error") or "ocr_unavailable")
                digest = (frame.size, frame.mode, hashlib.sha256(frame.tobytes()).digest())
                if digest == previous_digest:
                    modules = previous_modules
                else:
                    modules = self._ocr_modules_from_image(frame, engine)
                    previous_digest, previous_modules = digest, modules
                if modules:
                    recognized_by_index[index] = modules
                ordered_frames = [recognized_by_index[key] for key in sorted(recognized_by_index)]
                stitched_now = stitch_module_frames(ordered_frames)
                groups_now = tactical_module_groups(stitched_now, ordered_frames)
                tactical_now = sum(item["count"] for values in groups_now.values() for item in values)
                with self.lock:
                    if (
                        self.target_scan_status.get("active")
                        and self.target_scan_status.get("phase") in ("capturing","reading")
                        and self.target_scan_status.get("targetKey") == target_key
                    ):
                        analyzed = int(self.target_scan_status.get("analyzedFrames") or 0) + 1
                        self.target_scan_status["analyzedFrames"] = analyzed
                        self.target_scan_status["framesRead"] = len(ordered_frames)
                        self.target_scan_status["groups"] = groups_now
                        self.target_scan_status["tacticalCount"] = tactical_now
                        if self.target_scan_status.get("phase") != "capturing":
                            self.target_scan_status["message"] = (
                                f"{tactical_now} TACTICAL MODULES · FINALIZING"
                                if tactical_now
                                else "READING LOADOUT"
                            )
                            self.target_scan_status["progress"] = min(
                                98,
                                72 + round((analyzed / max(1, self.target_scan_status["framesCaptured"])) * 26),
                            )
                return modules

            # Keep screenshots on a precise cadence while a single background
            # OCR worker analyzes earlier frames. This turns the old
            # capture-then-read pipeline into capture-and-read, so most of the
            # tactical result is ready when the overlay returns.
            time.sleep(0.45)
            if not deck_active_window():
                with self.lock:
                    self.target_scan_status["message"]="RETURN TO ELITE TO SCAN"
                deadline=time.monotonic()+3
                while not deck_active_window():
                    require_same_target()
                    if time.monotonic()>=deadline:
                        raise RuntimeError("elite_not_in_foreground")
                    time.sleep(.05)
                with self.lock:
                    self.target_scan_status["message"]="SCANNING — SCROLL / PAUSE"
            started = time.monotonic()
            capture_interval = TARGET_SCAN_DURATION / max(1, TARGET_SCAN_FRAMES - 1)
            with ThreadPoolExecutor(max_workers=1, thread_name_prefix="MongrelHudTargetOCR") as executor:
                try:
                    for index in range(TARGET_SCAN_FRAMES):
                        if index:
                            next_at = started + (index * capture_interval)
                            remaining = next_at - time.monotonic()
                            if remaining > 0 and self.target_scan_finish.wait(remaining):
                                break
                            if self.target_scan_finish.is_set():
                                break
                        require_same_target()
                        frame = self._foreground_capture()
                        require_same_target()
                        frames_captured += 1
                        futures.append(executor.submit(analyze_frame, index, frame))
                        with self.lock:
                            self.target_scan_status["framesCaptured"] = frames_captured
                            self.target_scan_status["progress"] = round(
                                (frames_captured / TARGET_SCAN_FRAMES) * 70
                            )
                except Exception:
                    # Restore the HUD immediately on an interrupted scan;
                    # discard queued OCR and wait only for any in-flight call.
                    with self.lock:
                        self.target_scan_status.update(phase="aborting",message="SCAN STOPPED",groups={})
                    for future in futures:
                        future.cancel()
                    raise

                # Capturing is over, so HUD overlays can reappear immediately.
                # Any already-recognized tactical groups become visible while
                # the OCR worker finishes a small trailing backlog.
                with self.lock:
                    current_groups = self.target_scan_status.get("groups")
                    current_count = int(self.target_scan_status.get("tacticalCount") or 0)
                    self.target_scan_status.update({
                        "phase": "reading",
                        "progress": max(72, int(self.target_scan_status.get("progress") or 0)),
                        "message": (
                            f"{current_count} TACTICAL MODULES · FINALIZING"
                            if current_count
                            else "READING LOADOUT"
                        ),
                        "groups": current_groups if isinstance(current_groups, dict) else {
                            "offense": [],
                            "defense": [],
                            "special": [],
                        },
                    })

                for future in futures:
                    future.result()

            recognized_frames = [recognized_by_index[key] for key in sorted(recognized_by_index)]
            stitched = stitch_module_frames(recognized_frames)
            groups = tactical_module_groups(stitched, recognized_frames)
            tactical_count = sum(item["count"] for values in groups.values() for item in values)
            if not stitched:
                raise RuntimeError("no_module_text_found")
            frames_read = len(recognized_frames)
            row = {
                "key": target_key,
                "scope": scope,
                "pilotName": str(target.get("pilotName") or ""),
                "ship": str(target.get("ship") or ""),
                "faction": str(target.get("faction") or ""),
                "capturedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "allModules": stitched,
                "groups": groups,
                "moduleCount": len(stitched),
                "tacticalCount": tactical_count,
                "framesRead": frames_read,
                "framesCaptured": frames_captured,
            }
            with self.lock:
                # A new scan is a replacement for this target, never an additive
                # pass. Soft pilot+ship matching also covers a journal identity
                # becoming more complete between scans.
                self.recent_targets = [
                    item for item in self.recent_targets
                    if not self._same_target_capture(item, target_key, target)
                ]
                self.recent_targets.insert(0, row)
                self.recent_targets = self.recent_targets[:TARGET_SCAN_RECENT_LIMIT]
                self.target_scan_status = {
                    "active": False,
                    "phase": "complete",
                    "scope": scope,
                    "progress": 100,
                    "message": (
                        f"{tactical_count} TACTICAL MODULES · {frames_read}/{frames_captured} FRAMES"
                        if tactical_count
                        else f"LOADOUT CAPTURED · NO TACTICAL MODULES · {frames_read}/{frames_captured} FRAMES"
                    ),
                    "error": "",
                    "targetKey": target_key,
                    "completedAt": row["capturedAt"],
                    "moduleCount": len(stitched),
                    "tacticalCount": tactical_count,
                    "framesRead": frames_read,
                    "framesCaptured": frames_captured,
                    "analyzedFrames": len(futures),
                }
        except Exception as exc:
            with self.lock:
                self.target_scan_status = {
                    "active": False,
                    "phase": "error",
                    "scope": scope,
                    "progress": 0,
                    "message": "LOADOUT SCAN FAILED",
                    "error": str(exc)[:120],
                    "targetKey": target_key,
                }

    def bounty_ledger(self, state=None) -> dict[str, Any]:
        scope = bounty_faction_scope(self.scout_state() if state is None else state)
        with self.store.lock:
            ledger = self.store.data.get("bounty") or {}
            unclaimed = max(0, int(ledger.get("unclaimed") or 0))
            result = {
                "unclaimed": unclaimed,
                "runEarned": max(0, int(self.run_bounty)),
                "runKills": max(0, int(self.run_kills)),
                "last": max(0, int(self.last_bounty)),
            }
            if scope:
                owner, _, name = scope
                faction = ledger.get("factions") or {}
                same = faction.get("commander") == owner
                balance = (faction.get("balances") or {}).get(name.casefold(),0) if same else 0
                run_same = self.run_faction_commander == owner
                result["controllingFaction"] = {
                    "name":name, "unclaimed":balance,
                    "runEarned":self.run_faction_bounties.get(name.casefold(),0) if run_same else 0,
                    "partial":(faction.get("partial") is True or not same and unclaimed>0
                               or self.run_faction_partial or not run_same and self.run_bounty>0),
                }
            return result

    def clear_unclaimed_bounties(self) -> dict[str, Any]:
        """Local HUD correction only. Frontier vouchers and BGS are untouched."""
        with self.store.lock:
            ledger = self.store.data.setdefault("bounty", {"unclaimed": 0})
            ledger["unclaimed"] = 0
            faction = ledger.get("factions") or {}
            ledger["factions"] = {"commander":faction.get("commander",""),"balances":{},"partial":False}
            self.store.save()
        return self.bounty_ledger()

    def trade_route_selection(self) -> dict[str, Any]:
        with self.store.lock:
            raw = self.store.data.get("tradeRouteSelection")
            raw = raw if isinstance(raw, dict) else {}
            mode = "custom" if raw.get("mode") == "custom" else "all"
            ids = raw.get("selectedIds")
            ids = ids if isinstance(ids, list) else []
            selected = [value for value in ids if isinstance(value, str) and 0 < len(value) <= 120][:100]
        return {"mode": mode, "selectedIds": selected}

    def set_trade_route_selection(self, mode: str, selected_ids: Any) -> dict[str, Any]:
        if mode not in {"all", "custom"} or not isinstance(selected_ids, list):
            raise ValueError("invalid_trade_route_selection")
        selected = []
        for item in selected_ids[:100]:
            if not isinstance(item, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", item):
                raise ValueError("invalid_trade_route_id")
            if item not in selected:
                selected.append(item)
        value = {"mode": mode, "selectedIds": selected}
        with self.store.lock:
            self.store.data["tradeRouteSelection"] = value
            self.store.save()
        return value

    def discovery_log_limit(self) -> str:
        """User's iPad setting; local HUD only, never an upstream Scout option."""
        with self.store.lock:
            value = str(self.store.data.get("discoveryLogLimit") or "10")
        return value if value in {"5", "10", "15", "all"} else "10"

    def set_discovery_log_limit(self, value: str) -> str:
        if value not in {"5", "10", "15", "all"}:
            raise ValueError("invalid_discovery_log_limit")
        with self.store.lock:
            self.store.data["discoveryLogLimit"] = value
            self.store.save()
        return value


    def target_director_settings(self) -> dict[str, Any]:
        with self.store.lock:
            return _normalized_target_director_settings(self.store.data.get("targetDirectorSettings"))

    def set_target_director_settings(self, value: Any) -> dict[str, Any]:
        if (not isinstance(value,dict) or value.get("mode") not in ("combined","cartography","biology")
                or value.get("bioSort") not in ("value","signals","distance")
                or any(type(value.get(k)) is not int or not 1<=value[k]<=5 for k in ("mappingCount","bioCount"))
                or type(value.get("showCompleted")) is not bool):
            raise ValueError("invalid_target_director_settings")
        clean = {k:value[k] for k in ("mode","mappingCount","bioCount","bioSort","showCompleted")}
        with self.store.lock:
            self.store.data["targetDirectorSettings"] = clean
            self.store.save()
        return clean

    def mining_compass_mode(self) -> str:
        with self.store.lock:
            mode = self.store.data.get("miningCompassMode")
        return mode if mode in ("automatic","always") else "automatic"

    def set_mining_compass_mode(self, mode: Any) -> str:
        if mode not in ("automatic","always"):
            raise ValueError("invalid_mining_compass_mode")
        with self.store.lock:
            self.store.data["miningCompassMode"] = mode
            self.store.save()
        return mode

    def clear_mining_compass_target(self) -> None:
        with self.store.lock:
            self.store.data.pop("miningBrowserPendingNavigation",None)
            self.store.data.pop("miningBrowserNavigation",None)
            self.store.data["miningCompassLocalIntent"] = False
            self.store.save()

    def layout_snapshot(self) -> dict[str, Any]:
        with self.store.lock:
            return json.loads(json.dumps(normalized_layout(self.store.data.get("layout"))))

    def set_layout_locked(self, locked: bool) -> dict[str, Any]:
        with self.store.lock:
            layout = normalized_layout(self.store.data.get("layout"))
            layout["locked"] = bool(locked)
            self.store.data["layout"] = layout
            self.store.save()
        with self.lock:
            self.layout_revision += 1
        return self.layout_snapshot()

    def set_master_overlay(self, visible: bool) -> dict[str, Any]:
        with self.store.lock:
            layout = normalized_layout(self.store.data.get("layout"))
            layout["masterVisible"] = bool(visible)
            self.store.data["layout"] = layout
            self.store.save()
        with self.lock:
            self.layout_revision += 1
        return self.layout_snapshot()

    def set_panel_settings(self, panel_id: str, *, visible: Any = None, scale: Any = None, profiles: Any = None) -> dict[str, Any]:
        if panel_id not in PANEL_IDS:
            raise ValueError("invalid_panel")
        with self.store.lock:
            layout = normalized_layout(self.store.data.get("layout"))
            panel = layout["panels"][panel_id]
            if visible is not None:
                panel["visible"] = bool(visible)
            if scale is not None:
                try:
                    parsed = float(scale)
                except (TypeError, ValueError):
                    raise ValueError("invalid_scale")
                if not 0.75 <= parsed <= 1.5:
                    raise ValueError("invalid_scale")
                panel["scale"] = round(parsed, 2)
            if profiles is not None:
                if not isinstance(profiles, list):
                    raise ValueError("invalid_profiles")
                selected = [profile for profile in VALID_PROFILES if profile in profiles]
                if not selected:
                    raise ValueError("invalid_profiles")
                panel["profiles"] = selected
            self.store.data["layout"] = layout
            self.store.save()
        with self.lock:
            self.layout_revision += 1
        return self.layout_snapshot()

    def reset_layout(self) -> dict[str, Any]:
        with self.store.lock:
            current = normalized_layout(self.store.data.get("layout"))
            reset = default_layout()
            reset["locked"] = current["locked"]
            reset["masterVisible"] = current["masterVisible"]
            self.store.data["layout"] = reset
            self.store.save()
        with self.lock:
            self.layout_revision += 1
        return self.layout_snapshot()

    def recover_overlay_positions(self, panel_id=None, *, rects=None):
        """Move a selected panel, or inaccessible panels only, without changing settings."""
        if panel_id is not None and panel_id not in PANEL_IDS:
            raise ValueError("invalid_panel")
        if panel_id is None:
            rects = overlay_monitor_rectangles() if rects is None else rects
            if not rects:
                raise ValueError("display_bounds_unavailable")
        widths = {key: info.get("recoveryWidth") for key, info in self.panel_windows.copy().items()}
        with self.store.lock:
            layout = normalized_layout(self.store.data.get("layout"))
            moved = []
            for key in ([panel_id] if panel_id is not None else PANEL_IDS):
                panel = layout["panels"][key]
                width = widths.get(key)
                # Hidden/unrendered cart: estimate its width from the saved anchor
                # and saved left coordinate (both recorded at the last drag).
                if not width and key == "colonization" and type(panel.get("rightEdge")) is int:
                    width = max(60, min(6000, panel["rightEdge"] - panel["x"]))
                if panel_id is None and overlay_position_reachable(key, panel, width, rects):
                    continue
                offset = (len(moved) % 8) * 24
                panel["x"], panel["y"] = 40 + offset, 80 + offset
                panel.pop("rightEdge", None)
                moved.append(key)
            if moved:
                self.store.data["layout"] = layout
                self.store.save()
        if moved:
            with self.lock:
                self.layout_revision += 1
        return {"ok": True, "layout": self.layout_snapshot(), "recovered": moved}

    def save_panel_position(self, panel_id: str, x: int, y: int, *, right_edge: int | None = None) -> None:
        if panel_id not in PANEL_IDS:
            return
        with self.store.lock:
            layout = normalized_layout(self.store.data.get("layout"))
            layout["panels"][panel_id]["x"] = int(x)
            layout["panels"][panel_id]["y"] = int(y)
            if panel_id == "colonization" and right_edge is not None:
                layout["panels"][panel_id]["rightEdge"] = int(right_edge)
            self.store.data["layout"] = layout
            self.store.save()

    def notes_text(self) -> str:
        with self.store.lock:
            return str(self.store.data.get("notes") or "")

    def set_notes(self, value: str) -> str:
        text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")[:4000]
        with self.store.lock:
            self.store.data["notes"] = text
            self.store.save()
        return text

    def mission_system_filter(self) -> str:
        with self.store.lock:
            value = str(self.store.data.get("missionSystem") or "all").strip()
        return value or "all"

    def set_mission_system_filter(self, value: str) -> str:
        selected = " ".join(str(value or "all").split())[:140] or "all"
        with self.store.lock:
            self.store.data["missionSystem"] = selected
            self.store.save()
        return selected

    def set_cargo_priority(self, faction: str) -> dict[str, Any]:
        selected = " ".join(str(faction or "auto").split())[:160] or "auto"
        request = urllib.request.Request(
            SCOUT_CARGO_PRIORITY_URL,
            data=json.dumps({"faction": selected}, separators=(",", ":")).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        result = request_scout_json(request, "cargo_priority_failed")
        cargo = result.get("cargo") if isinstance(result, dict) else None
        if isinstance(cargo, dict):
            with self.lock:
                if not isinstance(self.snapshot.data, dict):
                    self.snapshot.data = {}
                self.snapshot.data["cargo"] = cargo
        return result

    def colonization_control(self, body: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            SCOUT_COLONIZATION_CONTROL_URL,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Mongrel-HUD-Raven-Action": "1"},
            method="POST",
        )
        return request_scout_json(request, "colonization_control_failed")


    def ship_deck(self, body):
        action = body.get("action")
        ident = body.get("id")
        # Never queue input behind another controller or a binding edit.
        # The initiating tablet owns a short, expiring FIFO.
        if not self.deck_lock.acquire(blocking=action not in ("send","photo_setup")):
            raise ValueError("ship_deck_busy")
        try:
            cached = getattr(self, "deck_binding_cache", None)
            if action=="read" or cached is None:
                root = Path(os.environ.get("LOCALAPPDATA", str(Path.home()/"AppData"/"Local"))) / "Frontier Developments" / "Elite Dangerous" / "Options" / "Bindings"
                imported, source = deck_bindings(root)
                self.deck_binding_cache = (imported, source)
            else:
                imported, source = cached
            with self.store.lock:
                overrides = self.store.data.get("shipDeckOverrides", {})
                overrides = dict(overrides) if isinstance(overrides,dict) else {}
                if action in ("map","reset"):
                    if ident not in DECK_IDS:
                        raise ValueError("unknown_deck_action")
                    if action=="reset":
                        overrides.pop(ident,None)
                    else:
                        value=body.get("binding")
                        overrides[ident]=deck_chord(value) if value else ""
                    self.store.data["shipDeckOverrides"]=overrides
                    self.store.save()
            bindings = {}
            for key in DECK_IDS:
                value=overrides.get(key,imported.get(key,""))
                try:
                    bindings[key]=deck_chord(value) if value else ""
                except ValueError:
                    bindings[key]=""
            if action=="photo_setup":
                return deck_photo_setup(bindings, body.get("bindings"), body.get("speedSteps"), body.get("enterFree"))
            if action=="send":
                if ident not in DECK_IDS or not bindings.get(ident):
                    raise ValueError("deck_action_unmapped")
                # Match the displayed chord against the last explicit sync or
                # local edit. Sync again after changing bindings in Elite.
                if body.get("binding")!=bindings[ident]:
                    raise ValueError("binding_changed_refresh_deck")
                deck_send(bindings[ident])
                return {"ok":True,"sent":ident}
            if action not in ("read","map","reset"):
                raise ValueError("invalid_deck_action")
            return {"ok":True,"source":source,"actions":[
                {"id":key,"label":label,"profile":profile,"group":group,"binding":bindings[key],
                 "origin":"manual" if key in overrides else "imported" if bindings[key] else "unmapped"}
                for key,label,profile,group,_ in DECK_ACTIONS]}
        finally:
            self.deck_lock.release()

    def material_traders(self, body):
        """Explicit paired-controller search only. Never block the overlay poll."""
        if set(body) != {"kind", "radius", "pad", "sessionId", "address"}:
            raise ValueError("invalid_trader_request")
        with self.lock:
            if not self.snapshot.connected:
                raise ValueError("trader_origin_unavailable")
            origin = material_trader_origin(self.snapshot.data)
        if body["sessionId"] != origin[0] or body["address"] != origin[2]:
            raise ValueError("trader_origin_changed")
        kind, radius, pad = body["kind"], body["radius"], body["pad"]
        material_trader_payload(origin, kind, radius, pad)
        key = (origin, kind, radius, pad)
        if not self.trader_lock.acquire(blocking=False):
            raise ValueError("trader_search_in_progress")
        try:
            cached = self.trader_cache.get(key)
            if cached and time.monotonic()-cached[0] < TRADER_TTL:
                report = cached[1]
            else:
                try:
                    report = fetch_material_traders(origin, kind, radius, pad)
                except (OSError, ValueError, TypeError, RuntimeError, RecursionError) as exc:
                    note_provider("Spansh", exc)
                    raise ValueError("trader_search_unavailable") from None
                report = {**report, "fetchedAt": time.time()}
                if len(self.trader_cache) >= 24:
                    self.trader_cache.pop(next(iter(self.trader_cache)))
                self.trader_cache[key] = (time.monotonic(), report)
            with self.lock:
                if not self.snapshot.connected or material_trader_origin(self.snapshot.data) != origin:
                    raise ValueError("trader_origin_changed")
            return {"ok": True, "sessionId": origin[0], "address": origin[2], "origin": origin[3],
                    "kind": kind, "radius": radius, "pad": pad, **report}
        finally:
            self.trader_lock.release()

    def commodity_sourcing(self, body):
        """Paired controller only; no queries from background state polling."""
        action = body.get("action")
        if action == "status":
            with self.sourcing_lock:
                if body.get("id") != self.sourcing_job.get("id"):
                    raise ValueError("sourcing_search_replaced")
                return {"ok": True, **self.sourcing_job}
        if action != "search":
            raise ValueError("invalid_sourcing_action")
        with self.lock:
            if not self.snapshot.connected:
                raise ValueError("scout_not_connected")
            request = sourcing_request(self.snapshot.data, body)
            standalone = standalone_source(self.snapshot.data)
        with self.sourcing_lock:
            if self.sourcing_job.get("status") == "running":
                raise ValueError("sourcing_search_in_progress")
            ident = secrets.token_hex(8)
            self.sourcing_job = {"id": ident, "status": "running", "request": request,
                                 "done": 0, "total": len(request["needs"])}
        def worker():
            jobs = list(request["needs"])
            batches, errors, diagnostics = [], [], []
            deadline = time.monotonic() + 100
            consecutive_errors = 0
            try:
                for index, key in enumerate(jobs):
                    if time.monotonic() >= deadline or consecutive_errors >= 2:
                        errors.extend(jobs[index:])
                        break
                    cache_key = ("Spansh", json.dumps(spansh_sourcing_payload(request, key), sort_keys=True),
                                 tuple(sorted((k, v["name"]) for k, v in request["needs"].items())))
                    try:
                        cached = self.sourcing_cache.get(cache_key)
                        if cached and time.monotonic() - cached[0] < SOURCING_TTL:
                            rows = cached[1]
                        else:
                            rows = spansh_sourcing_rows(request, key)
                            if len(self.sourcing_cache) >= 32:
                                self.sourcing_cache.pop(next(iter(self.sourcing_cache)))
                            self.sourcing_cache[cache_key] = (time.monotonic(), rows)
                        batches.append((rows, request["radius"] == 0))
                        consecutive_errors = 0
                    except Exception as exc:
                        errors.append(key)
                        consecutive_errors += 1
                        detail = "Market request failed"
                        if isinstance(exc, urllib.error.HTTPError):
                            detail = f"HTTP {exc.code}"
                            if exc.code in (401, 403, 429, 503):
                                consecutive_errors = 2
                        elif sourcing_certificate_error(exc) is not None:
                            reason = sourcing_certificate_error(exc)
                            detail = "TLS certificate validation failed (" + str(reason.verify_code) + ": " + str(reason.verify_message)[:160] + ")"
                            consecutive_errors = 2
                        elif isinstance(exc, urllib.error.URLError):
                            if isinstance(exc.reason, socket.gaierror):
                                detail = "DNS lookup failed"
                            elif isinstance(exc.reason, TimeoutError):
                                detail = "Connection timed out"
                            elif "CERTIFICATE_VERIFY_FAILED" in str(exc.reason):
                                detail = "TLS certificate validation failed"
                            else:
                                detail = "Network connection failed"
                            consecutive_errors = 2
                        elif isinstance(exc, TimeoutError):
                            detail = "Request timed out"
                        elif isinstance(exc, (ValueError, UnicodeError)):
                            detail = "Invalid or unexpected market response"
                        message = "Spansh: " + detail
                        if message not in diagnostics:
                            diagnostics.append(message)
                    with self.sourcing_lock:
                        self.sourcing_job["done"] += 1
                results = aggregate_sourcing(request, batches)
                historical = []
                if errors:
                    try:
                        with self.lock:
                            same_source=self.snapshot.connected and standalone_source(self.snapshot.data)==standalone
                        if same_source:
                            historical = historical_sourcing(request, errors,standalone=True) if standalone else historical_sourcing(request, errors)
                    except Exception:
                        pass  # Older Scout or local capability unavailable; preserve Spansh results.
                with self.sourcing_lock:
                    self.sourcing_job.update({"status": "complete" if batches else "failed",
                        "results": results, "historicalResults": historical, "failedQueries": errors, "diagnostics": diagnostics,
                        "providers": ["Spansh"] if batches else [],
                        "providerAgeLimited": False,
                        "completedAt": datetime.now(timezone.utc).isoformat()})
            except Exception:
                with self.sourcing_lock:
                    self.sourcing_job.update({"status": "failed", "results": [], "failedQueries": ["market search"],
                                              "diagnostics": ["Unable to process market search results"]})
        threading.Thread(target=worker, name="MongrelCommoditySourcing", daemon=True).start()
        with self.sourcing_lock:
            return {"ok": True, **self.sourcing_job}

    def surveyor_control(self, action: str, value: Any = None, system: str = "") -> dict[str, Any]:
        """On-demand, paired-iPad command to Scout's loopback SQLite ledger."""
        if action not in {"start", "end", "mark_existing", "undo_existing", "include_previous", "intel_on", "intel_off", "intel_refresh", "record_quote", "edd_connect", "edd_off", "edd_refresh"}:
            raise ValueError("invalid_expedition_action")
        request = urllib.request.Request(
            SCOUT_SURVEYOR_CONTROL_URL,
            data=json.dumps({"action": action, "value": value, "system": system[:140]}, separators=(",", ":")).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "X-Mongrel-HUD-Surveyor-Action": "1",
            },
            method="POST",
        )
        result = request_scout_json(request, "surveyor_control_failed")
        observation = result.get("exploration") if isinstance(result, dict) else None
        with self.lock:
            if not isinstance(self.snapshot.data, dict):
                self.snapshot.data = {}
            if isinstance(observation, dict):
                self.snapshot.data["exploration"] = observation
            if "communityEnabled" in result:
                self.snapshot.data["explorationCommunityEnabled"] = bool(result["communityEnabled"])
            if "eddEnabled" in result:
                self.snapshot.data["explorationEDDiscoveryEnabled"] = bool(result["eddEnabled"])
            if "eddPort" in result:
                self.snapshot.data["explorationEDDiscoveryPort"] = int(result["eddPort"])
        return result

    def shared_mining_health(self) -> dict[str, Any]:
        """Admin-requested read-only archive status, never auto-refreshed."""
        request = urllib.request.Request(MINING_HEALTH_URL, headers={"Accept": "application/json"}, method="GET")
        return request_scout_json(request, "mining_health_unavailable", timeout=15.0)


    def saved_carrier_plan(self) -> dict[str, Any]:
        """Local PC archive; GET only on first controller load, not each 1s poll."""
        with self.store.lock:
            plan = self.store.data.get("carrierSavedPlan")
            pending = self.store.data.get("carrierPendingPlan")
            return {
                "ok": True,
                "route": json.loads(json.dumps(plan, ensure_ascii=False)) if isinstance(plan, dict) else None,
                "pending": dict(pending) if isinstance(pending, dict) else None,
            }

    def _remember_carrier_route(self, action: str, mode: str, response: dict[str, Any],
                                *, source: str = "", destination: str = "") -> None:
        if response.get("ok") is not True:
            return
        if action == "plot" and mode == "carrier" and response.get("status") == "pending":
            identifier = str(response.get("id") or "")
            if not re.fullmatch(r"[0-9a-fA-F-]{24,64}", identifier):
                return
            pending = {
                "id": identifier,
                "source": str(response.get("source") or source)[:140],
                "destination": str(response.get("destination") or destination)[:140],
                "savedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            }
            with self.store.lock:
                self.store.data["carrierPendingPlan"] = pending
                self.store.save()
        elif action == "check" and response.get("status") == "ready" and response.get("routeType") == "fleet_carrier":
            plan = _normalize_saved_carrier_plan(response)
            with self.store.lock:
                self.store.data["carrierSavedPlan"] = plan
                old = self.store.data.get("carrierPendingPlan") or {}
                if isinstance(old, dict) and str(old.get("id") or "") == plan["id"]:
                    self.store.data["carrierPendingPlan"] = None
                self.store.save()


    def route_control(self, action: str, route_id: str = "", *, copy_context: Any = None, destination: str = "", efficiency: int = 60, mode: str = "neutron", source: str = "", used_capacity: Any = None, tank_fuel: Any = None, stored_tritium: Any = None, determine_tritium: bool = True) -> dict[str, Any]:
        """Paired-controller-only route command; credentials stay in Scout."""
        if action not in {"read", "start", "stop", "plot", "check", "copy"}:
            raise ValueError("invalid_route_action")
        if route_id and not re.fullmatch(r"[0-9a-fA-F-]{24,64}", route_id):
            raise ValueError("invalid_route_id")
        if action in {"start", "check"} and not route_id:
            raise ValueError("route_id_required")
        if action == "copy":
            state = self.scout_state()
            if not self._route_manual_copy_allowed(state):
                return {"ok": False, "error": "route_observation_unverified"}
            current = _route_copy_context(state)
            if current is None or not isinstance(copy_context,dict) or copy_context != current or type(copy_context.get("waypointIndex")) is not int:
                return {"ok": False, "error": "route_context_changed"}
            if route_id and route_id != current["routeId"]:
                return {"ok": False, "error": "route_context_changed"}
            route_id = current["routeId"]
        if action == "read":
            suffix = ("?routeId=" + route_id) if route_id else ""
            request = urllib.request.Request(
                SCOUT_ROUTE_CONTROL_URL + suffix, headers={"Accept": "application/json"},
                method="GET",
            )
        else:
            request = urllib.request.Request(
                SCOUT_ROUTE_CONTROL_URL,
                data=json.dumps({"action": action, "routeId": route_id, **({"copyContext":copy_context} if action=="copy" else {}), "destination": str(destination or "")[:140], "efficiency": efficiency, "mode": mode,
                                 "source": str(source or "")[:140], "usedCapacity": used_capacity,
                                 "tankFuel": tank_fuel, "storedTritium": stored_tritium,
                                 "determineTritium": determine_tritium}, separators=(",", ":")).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "X-Mongrel-HUD-Route-Action": "1",
                },
                method="POST",
            )
        # Scout first verifies the owner, then waits for the remote planner.
        # Keep the HUD deadline outside the Scout deadline for plot/check.
        result = request_scout_json(request, "route_control_failed", timeout=55.0 if action in {"plot", "check"} else 18.0)
        if (action == "check" and result.get("ok") is True
                and result.get("routeType") == "fleet_carrier"):
            # An old job ID must never replace the saved plan just because
            # CHECK / LOAD RESULT was tapped with different inputs on the iPad.
            def same_system(a: Any, b: Any) -> bool:
                return str(a or "").strip().casefold() == str(b or "").strip().casefold()
            if ((source and not same_system(source, result.get("source")))
                    or (destination and not same_system(destination, result.get("destination")))):
                return {"ok": False, "error": "carrier_route_system_mismatch",
                        "routeSource": str(result.get("source") or "")[:140],
                        "routeDestination": str(result.get("destination") or "")[:140]}
        # A preview must survive a HUD/iPad restart even if the Spansh job
        # expires after 24h; route progress remains in carrierJourney.
        self._remember_carrier_route(action, mode, result, source=source, destination=destination)
        return result

    def acknowledge_alerts(self, alert_ids: list[str]) -> dict[str, Any]:
        ids: list[str] = []
        for value in alert_ids[:40]:
            alert_id = str(value or "").strip()[:500]
            if alert_id and alert_id not in ids:
                ids.append(alert_id)
        if not ids:
            raise ValueError("alert_id_required")
        payload: dict[str, Any] = {"action": "ack" if len(ids) == 1 else "ack-all"}
        if len(ids) == 1:
            payload["alertId"] = ids[0]
        else:
            payload["alertIds"] = ids
        request = urllib.request.Request(
            SCOUT_ALERT_ACK_URL,
            data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        result = request_scout_json(request, "alert_ack_failed")
        return result

    def set_profile(self, profile: str) -> str:
        if profile not in VALID_PROFILES:
            raise ValueError("invalid_profile")
        with self.store.lock:
            self.store.data["profile"] = profile
            self.store.save()
        return profile

    def _load_mining_bridge_payload(self, url: str, invalid_error: str) -> list[dict[str, Any]]:
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "Cache-Control": "no-cache",
                "User-Agent": f"MongrelHUD/{APP_VERSION}",
            },
            method="GET",
        )
        envelope = request_scout_json(request, invalid_error, timeout=8.0)
        payload = envelope.get("data")
        if not isinstance(payload, list):
            raise HudRequestError(scout_diagnostics(envelope, url, 200, invalid_error))
        return payload

    def _remember_mining_reference(self, address, name, rows):
        """One small local reference per observed system, only after a successful read."""
        now = time.time()
        validated = _mining_reference_rows(rows,address,name)
        # An unusable response is not a verified empty archive.
        if not isinstance(rows,list) or (rows and not validated):
            return
        try:
            with self.store.lock:
                entries = _mining_reference_entries(self.store.data.get("sharedMiningReference"),now)
                prior = entries.get(address)
                if validated:
                    if prior and prior["rows"]==validated and now-prior["retrievedAt"]<3600:
                        return
                    entries[address]={"systemName":name,"retrievedAt":now,"rows":validated}
                else:
                    # Only a successful, explicitly empty report supersedes older data.
                    entries.pop(address,None)
                entries = dict(sorted(entries.items(),key=lambda item:item[1]["retrievedAt"],reverse=True)[:MINING_REFERENCE_SYSTEMS])
                while entries and len(json.dumps(entries,ensure_ascii=False).encode())>MINING_REFERENCE_BYTES:
                    entries.pop(next(reversed(entries)))
                if entries!=self.store.data.get("sharedMiningReference",{}):
                    self.store.data["sharedMiningReference"]=entries
                    self.store.save()
        except (OSError,ValueError,TypeError,OverflowError):
            pass  # Never interfere with the live mining read.

    def _refresh_mining_data_once(self, *, deposits_due=True, centers_due=True) -> bool:
        # The periodic 10-16 feed must never be replaced with another
        # system's data. Other systems are fetched on demand into a separate
        # ID64-keyed browser cache, leaving legacy compass data untouched.
        with self.mining_lock:
            previous = dict(self.mining_status)
        deposit_error = ""
        center_error = ""
        deposit_ok = previous.get("depositsOk") is True
        center_ok = previous.get("centersOk") is True
        deposit_diagnostics = previous.get("depositsDiagnostics")
        center_diagnostics = previous.get("centersDiagnostics")
        if deposits_due:
            deposit_ok = False
            deposit_diagnostics = None
            try:
                payload = self._load_mining_bridge_payload(MINING_DATA_URL, "invalid_mining_payload")
                rows: list[dict[str, Any]] = []
                for raw in payload:
                    if not isinstance(raw, dict):
                        continue
                    try:
                        site_id = int(raw.get("id"))
                        signal = int(raw.get("signal"))
                    except (TypeError, ValueError):
                        continue
                    lat = raw.get("latitude")
                    lon = raw.get("longitude")
                    address = str(raw.get("systemAddress") or "").strip()
                    name = str(raw.get("systemName") or TEN16_SYSTEM).strip()
                    if address and address != TEN16_ID64 or not address and name.casefold() != TEN16_SYSTEM.casefold():
                        continue
                    candidate = {
                        "id": site_id,
                        "systemName": TEN16_SYSTEM,
                        "systemAddress": TEN16_ID64,
                        "commodity": str(raw.get("commodity") or "").strip(),
                        "body": str(raw.get("body") or "").strip().lower(),
                        "bodyType": str(raw.get("bodyType") or "").strip().lower(),
                        "signal": signal,
                        "latitude": float(lat) if isinstance(lat, (int, float)) else None,
                        "longitude": float(lon) if isinstance(lon, (int, float)) else None,
                        "rigs": int(raw.get("rigs")) if isinstance(raw.get("rigs"), (int, float)) else None,
                        "preferred": raw.get("preferred") is True,
                        "notes": str(raw.get("notes") or "").strip(),
                    }
                    if _mining_reference_rows([candidate],TEN16_ID64,TEN16_SYSTEM):
                        rows.append(candidate)
                if payload and not rows:
                    raise ValueError("invalid_mining_payload")
                with self.mining_lock:
                    self.mining_sites = rows
                self._remember_mining_reference(TEN16_ID64,TEN16_SYSTEM,rows)
                deposit_ok = True
            except Exception as exc:
                deposit_diagnostics = exc.diagnostics if isinstance(exc, HudRequestError) else scout_diagnostics(None, MINING_DATA_URL, None, "invalid_mining_payload")
                deposit_error = deposit_diagnostics["detail"][:160]
        elif deposit_diagnostics:
            deposit_error = str(deposit_diagnostics.get("detail") or "")[:160]
        if centers_due:
            center_ok = False
            center_diagnostics = None
            try:
                center_payload = self._load_mining_bridge_payload(MINING_CENTERS_URL, "invalid_mining_centers_payload")
                centers: list[dict[str, Any]] = []
                for raw in center_payload:
                    try:
                        center = canonical_mining_center(raw)
                    except ValueError as exc:
                        raise HudRequestError(scout_diagnostics(None, MINING_CENTERS_URL, 200, "invalid_mining_center_response")) from exc
                    centers.append({
                        "id": center["id"],
                        "systemName": center["systemName"],
                        "systemAddress": center["systemAddress"],
                        "body": center["body"],
                        "bodyType": str(raw.get("bodyType") or "").strip().lower(),
                        "signal": center["signal"],
                        "latitude": center["latitude"],
                        "longitude": center["longitude"],
                        "updatedAt": raw.get("updatedAt"),
                    })
                with self.mining_lock:
                    self.mining_centers = centers
                    self.mining_centers_source = "central"
                    cached_centers = [dict(row) for row in centers]
                with self.store.lock:
                    # The one-minute refresh often returns exactly the same
                    # records. Do not rewrite/fsync all HUD state under its
                    # shared lock in that case. Failed writes retain the prior
                    # durable value so the next valid refresh can retry.
                    had_centers = "miningCenters" in self.store.data
                    previous_centers = self.store.data.get("miningCenters")
                    if not had_centers or previous_centers != cached_centers:
                        self.store.data["miningCenters"] = cached_centers
                        try:
                            self.store.save()
                        except Exception:
                            if had_centers:
                                self.store.data["miningCenters"] = previous_centers
                            else:
                                self.store.data.pop("miningCenters",None)
                            raise
                center_ok = True
            except Exception as exc:
                center_diagnostics = exc.diagnostics if isinstance(exc, HudRequestError) else scout_diagnostics(None, MINING_CENTERS_URL, None, "invalid_mining_centers_payload")
                center_error = center_diagnostics["detail"][:160]
                with self.mining_lock:
                    self.mining_centers_source = "cache" if self.mining_centers else "unavailable"
        elif center_diagnostics:
            center_error = str(center_diagnostics.get("detail") or "")[:160]

        errors = []
        if deposit_error:
            errors.append("deposits:" + deposit_error)
        if center_error:
            errors.append("centers:" + center_error)
        stamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        with self.mining_lock:
            self.mining_status = {
                "ok": deposit_ok and center_ok,
                "depositsOk": deposit_ok,
                "centersOk": center_ok,
                "centersSource": self.mining_centers_source,
                "depositsDiagnostics": deposit_diagnostics,
                "centersDiagnostics": center_diagnostics,
                "depositsCheckedAt": stamp if deposits_due else previous.get("depositsCheckedAt"),
                "centersCheckedAt": stamp if centers_due else previous.get("centersCheckedAt"),
                "updatedAt": stamp,
                "error": " · ".join(errors)[:220],
            }
        return deposit_ok or center_ok

    @staticmethod
    def _mining_read_delay(failures, diagnostics):
        delay = min(600.0,MINING_REFRESH_SECONDS * (2 ** min(max(0,failures),4)))
        if failures and (diagnostics.get("upstreamStatus") in (401,403,429)
                         or str(diagnostics.get("errorCode")) in ("1102","cloudflare_1102")):
            delay = max(300.0,delay)
        return delay

    def _mining_sync_loop(self) -> None:
        failures = {"deposits":0,"centers":0}
        next_read = {"deposits":0.0,"centers":0.0}
        while True:
            now = time.monotonic()
            due = {key:now>=next_read[key] for key in failures}
            if any(due.values()):
                self._refresh_mining_data_once(deposits_due=due["deposits"],centers_due=due["centers"])
                with self.mining_lock:
                    report = dict(self.mining_status)
                for key in failures:
                    if due[key]:
                        failures[key] = 0 if report.get(key+"Ok") is True else min(5,failures[key]+1)
                        next_read[key] = time.monotonic()+self._mining_read_delay(failures[key],report.get(key+"Diagnostics") or {})
            time.sleep(MINING_REFRESH_SECONDS)

    def mining_browser_catalog(self) -> dict[str, Any]:
        """System choices include saved local and central data; no scan per keystroke."""
        with self.store.lock:
            saved = list(self.store.data.get("localMiningDeposits") or [])
            saved += list(self.store.data.get("localMiningCenters") or [])
            selected = str(self.store.data.get("miningBrowserSystem") or "")
            historical = _mining_reference_entries(self.store.data.get("sharedMiningReference"))
        with self.mining_lock:
            shared = list(self.mining_sites) + list(self.mining_centers)
            known_remote = list(getattr(self, "mining_browser_directory", []))
        systems: dict[str, dict[str, str]] = {}
        for addr,entry in historical.items():
            systems[addr]={"systemAddress":addr,"systemName":entry["systemName"]}
        for row in saved + shared + known_remote:
            if not isinstance(row, dict):
                continue
            address = str(row.get("systemAddress") or "").strip()
            name = str(row.get("systemName") or "").strip()
            if not re.fullmatch(r"[0-9]{1,20}", address) or not name:
                continue
            systems[address] = {"systemName": name[:160], "systemAddress": address}
        current = self.scout_state().get("system") or {}
        address = str(current.get("address") or "").strip()
        # Retain the original archive as a known directory source even if its
        # cached coordinates expire. It is not the default over actual records.
        known_record_systems = set(systems)
        systems.setdefault(TEN16_ID64, {"systemAddress": TEN16_ID64, "systemName": TEN16_SYSTEM})
        if selected not in systems:
            selected = address if address in systems else next(iter(sorted(known_record_systems,key=lambda key:systems[key]["systemName"].casefold())),TEN16_ID64)
        return {
            "ok": True, "systems": sorted(systems.values(), key=lambda row: row["systemName"].casefold()),
            "selected": selected,
            "remoteDirectoryEnabled": bool(MULTI_MINING_REMOTE_READS_ENABLED),
            "directoryWarning": "Shared directory unavailable; showing saved local systems." if getattr(self,"mining_browser_directory_error","") else "",
            "currentSystemAddress": address,
        }

    def refresh_mining_browser_directory(self, *, force: bool = False) -> dict[str, Any]:
        """One on-demand, cached Scout request; never triggered by typing."""
        if not MULTI_MINING_REMOTE_READS_ENABLED:
            return self.mining_browser_catalog()
        now = time.monotonic()
        with self.mining_lock:
            last_check = float(getattr(self, "mining_browser_directory_checked", 0))
            fresh = last_check > 0 and now - last_check < 3600
            if fresh and not force:
                return self.mining_browser_catalog()
            # Reserve the next hour before I/O so simultaneous iPad calls don't
            # generate a burst of duplicate Cloudflare requests.
            self.mining_browser_directory_checked = now
        try:
            with urllib.request.urlopen(MINING_SYSTEMS_URL, timeout=9) as response:
                data = json.load(response)
            if not isinstance(data, dict) or data.get("ok") is not True or not isinstance(data.get("systems"), list):
                raise ValueError("invalid_mining_directory")
            rows = []
            for item in data["systems"][:1000]:
                if not isinstance(item, dict):
                    continue
                ident, name = str(item.get("systemAddress") or ""), str(item.get("systemName") or "").strip()
                if re.fullmatch(r"[0-9]{1,20}", ident) and name:
                    rows.append({"systemAddress": ident, "systemName": name[:160]})
            with self.mining_lock:
                self.mining_browser_directory = rows
                self.mining_browser_directory_error = ""
        except (OSError, ValueError, TimeoutError) as exc:
            with self.mining_lock:
                self.mining_browser_directory_error = type(exc).__name__
        return self.mining_browser_catalog()

    def select_mining_browser_system(self, address: str) -> dict[str, Any]:
        address = str(address or "").strip()
        if address not in {row["systemAddress"] for row in self.mining_browser_catalog()["systems"]}:
            raise ValueError("mining_system_not_logged")
        with self.store.lock:
            self.store.data["miningBrowserSystem"] = address
            self.store.save()
        return {"ok": True, "selected": address}

    def browse_mining_system(self, address: str) -> dict[str, Any]:
        """Read-only catalogue; cannot change live compass/body/signal."""
        addr = str(address or "").strip()
        catalog = self.mining_browser_catalog()
        record = next((s for s in catalog["systems"] if s["systemAddress"] == addr), None)
        if record is None:
            raise ValueError("mining_system_not_logged")
        with self.store.lock:
            deposits = [
                dict(row) for row in self.store.data.get("localMiningDeposits", [])
                if isinstance(row, dict) and str(row.get("systemAddress") or "") == addr
            ]
            centers = [
                dict(row) for row in self.store.data.get("localMiningCenters", [])
                if isinstance(row, dict) and str(row.get("systemAddress") or "") == addr
            ]
        with self.mining_lock:
            if addr == TEN16_ID64:
                deposits += [
                    {**row, "storage": "shared"}
                    for row in self.mining_sites if str(row.get("systemAddress") or TEN16_ID64) == TEN16_ID64
                ]
                centers += [
                    {**row, "storage": "shared"}
                    for row in self.mining_centers if str(row.get("systemAddress") or TEN16_ID64) == TEN16_ID64
                ]
            else:
                # Already observed central records (e.g. after visiting that
                # system) are browsable without another server read.
                deposits += [{**row, "storage": "shared"} for row in self.mining_sites
                             if str(row.get("systemAddress") or "") == addr]
                centers += [{**row, "storage": "shared"} for row in self.mining_centers
                            if str(row.get("systemAddress") or "") == addr]
                remote = getattr(self, "mining_browser_remote_cache", {}).get(addr)
                if isinstance(remote, dict) and remote.get("expires", 0) > time.monotonic():
                    known_ids = {str(row.get("id")) for row in deposits}
                    deposits += [dict(row) for row in remote.get("deposits", [])
                                 if str(row.get("id")) not in known_ids]
                    known_centers = {str(row.get("id")) for row in centers}
                    centers += [dict(row) for row in remote.get("centers", [])
                                if str(row.get("id")) not in known_centers]
        warning = ""
        with self.mining_lock:
            live_deposits = (addr==TEN16_ID64 and self.mining_status.get("depositsOk") is True)
            remote = getattr(self,"mining_browser_remote_cache",{}).get(addr)
            if addr!=TEN16_ID64 and isinstance(remote,dict) and remote.get("expires",0)>time.monotonic():
                live_deposits = True
        if addr != TEN16_ID64 and MULTI_MINING_REMOTE_READS_ENABLED:
            cached = getattr(self, "mining_browser_remote_cache", {}).get(addr)
            if not isinstance(cached, dict) or cached.get("expires", 0) <= time.monotonic():
                try:
                    if not re.fullmatch(r"[0-9]{1,20}", addr):
                        raise ValueError("invalid_system_address")
                    suffix = "?systemAddress=" + addr
                    raw_sites = self._load_mining_bridge_payload(MINING_DATA_URL + suffix, "mining_browser_unavailable")
                    shared_sites = [
                        {**row, "storage": "shared"}
                        for row in raw_sites
                        if _mining_reference_rows([row],addr,record["systemName"])
                    ]
                    if raw_sites and not shared_sites:
                        raise ValueError("invalid_mining_payload")
                    self._remember_mining_reference(addr,record["systemName"],raw_sites)
                    raw_centers = self._load_mining_bridge_payload(MINING_CENTERS_URL + suffix, "mining_browser_unavailable")
                    shared_centers = [
                        {**row, "storage": "shared"}
                        for row in raw_centers if isinstance(row, dict)
                        and str(row.get("systemAddress") or "") == addr
                    ]
                    with self.mining_lock:
                        if not hasattr(self, "mining_browser_remote_cache"):
                            self.mining_browser_remote_cache = {}
                        self.mining_browser_remote_cache[addr] = {
                            "expires": time.monotonic() + 600,
                            "deposits": shared_sites, "centers": shared_centers,
                        }
                    deposits += shared_sites
                    centers += shared_centers
                    live_deposits = True
                except (OSError, ValueError, HudRequestError):
                    warning = "Shared records temporarily unavailable; displaying local records."
        # Historical rows are a separate response collection, never candidates
        # for navigation, duplicate review, sharing or live signal selection.
        historical_deposits = []
        historical_retrieved_at = None
        if not live_deposits:
            with self.store.lock:
                reference = _mining_reference_entries(self.store.data.get("sharedMiningReference")).get(addr)
            if reference and reference["systemName"].casefold()==record["systemName"].casefold():
                known = {str(row.get("id")) for row in deposits if row.get("storage")=="shared"}
                historical_deposits = [row for row in reference["rows"] if str(row["id"]) not in known]
                if historical_deposits:
                    historical_retrieved_at = datetime.fromtimestamp(reference["retrievedAt"],timezone.utc).isoformat()
        # An acknowledged local backup and its exact central ID represent one
        # deposit. Retain local navigation IDs and avoid duplicate rows.
        shared_backup_ids = {str(row["sharedId"]) for row in deposits
                             if row.get("storage") == "local_only"
                             and row.get("sharedStatus") in ("approved", "existing")
                             and row.get("sharedId") is not None}
        deposits = [row for row in deposits if row.get("storage") != "shared"
                    or str(row.get("id")) not in shared_backup_ids]
        # Historical flags remain for the commander to review explicitly.
        # Supply nearest-match evidence only for flagged local rows. No reads.
        for row in deposits:
            if row.get("storage") == "local_only" and row.get("needsReview") is True:
                row["nearestMatch"] = self._nearest_local_mining_deposit(row, deposits)
        def safe_row(row: dict[str, Any]) -> dict[str, Any]:
            record = {
                key: row.get(key) for key in (
                    "id", "body", "bodyType", "signal", "commodity", "rigs", "latitude",
                    "longitude", "notes", "storage", "preferred", "needsReview",
                    "sharedStatus", "sharedId", "sharedReportId",
                    "reviewStatus", "reviewedAt", "nearestMatch", "archiveSyncState",
                )
            }
            short=str(record.get("body") or "")
            if addr==TEN16_ID64 and record["storage"]=="shared" and re.fullmatch(r"\d+[a-z]*",short,re.I):
                record["body"]=TEN16_SYSTEM+" "+re.sub(r"(\d)([a-z])",r"\1 \2",short.lower(),count=1)
            return record
        # Capped response for iPad memory; filter in the UI without more reads.
        return {
            "ok": True, "system": record,
            "deposits": [safe_row(row) for row in deposits[:2000]],
            "centers": [safe_row(row) for row in centers[:1000]],
            "historicalDeposits": historical_deposits,
            "historicalRetrievedAt": historical_retrieved_at,
            "truncated": len(deposits) > 2000 or len(centers) > 1000,
            "warning": warning,
        }

    def _mining_nav_on_current_body(self, target: dict[str, Any]) -> bool:
        """Only activate a chosen target after verified system AND body match."""
        state = self.scout_state()
        system = state.get("system") or {}
        status = (state.get("surfaceDisplay") if "surfaceDisplay" in state else state.get("status")) or {}
        state={**state,"status":status}
        address = str(system.get("address") or "").strip()
        name = str(system.get("name") or "").strip()
        body = str(status.get("bodyName") or "").strip()
        if not address or address != str(target.get("systemAddress") or ""):
            return False
        if not name or name.casefold() != str(target.get("systemName") or "").casefold():
            return False
        scope=local_mining_scope(state)
        return bool(scope and self._body_matches_mining(state,scope,target))

    def _mining_nav_pin_row(self, kind: str) -> dict[str, Any] | None:
        with self.store.lock:
            target = self.store.data.get("miningBrowserNavigation")
            target = dict(target) if isinstance(target, dict) else {}
        if not target or not self._mining_nav_on_current_body(target):
            return None
        row = target.get(kind)
        return dict(row) if isinstance(row, dict) else None

    def _activate_pending_mining_navigation(self) -> None:
        with self.store.lock:
            target = self.store.data.get("miningBrowserPendingNavigation")
            target = dict(target) if isinstance(target, dict) else {}
        if not target or not self._mining_nav_on_current_body(target):
            return
        # May activate in orbit before surface lat/lon is available; no false
        # bearing is calculated until the actual surface status arrives.
        signal = int(target["signal"])
        selected = target.get("deposit")
        site_id = int(selected["id"]) if isinstance(selected, dict) else 0
        self._select_mining(signal=signal, site_id=site_id)
        with self.store.lock:
            current = self.store.data.get("miningBrowserPendingNavigation")
            if isinstance(current, dict) and current == target:
                self.store.data["miningBrowserNavigation"] = {**target, "status": "active"}
                self.store.data.pop("miningBrowserPendingNavigation", None)
                self.store.save()

    def mining_browser_navigation_status(self) -> dict[str, Any] | None:
        with self.store.lock:
            pending = self.store.data.get("miningBrowserPendingNavigation")
            active = self.store.data.get("miningBrowserNavigation")
            target = dict(pending) if isinstance(pending, dict) else (
                dict(active) if isinstance(active, dict) else {}
            )
        if not target:
            return None
        same_body = self._mining_nav_on_current_body(target)
        return {
            "status": "active" if same_body and target.get("status") == "active" else "queued",
            "systemName": target.get("systemName"),
            "systemAddress": target.get("systemAddress"),
            "body": target.get("body"),
            "signal": target.get("signal"),
            "commodity": (target.get("deposit") or {}).get("commodity"),
            "depositId": (target.get("deposit") or {}).get("id"),
            "centerAvailable": isinstance(target.get("center"), dict),
        }

    def navigate_mining_browser_result(self, address: str, kind: str, identifier: str) -> dict[str, Any]:
        """Activate a verified stored location, or queue it for arrival.

        Client provides only ID64, type and row id. All coordinates/identity
        come from the locally validated browser catalogue, never POST data.
        """
        if kind not in ("deposit", "center"):
            raise ValueError("invalid_mining_navigation_type")
        addr = str(address or "").strip()
        try:
            wanted = int(identifier)
        except (ValueError, TypeError) as exc:
            raise ValueError("mining_location_not_found") from exc
        if wanted <= 0:
            raise ValueError("mining_location_not_found")
        data = self.browse_mining_system(addr)
        key = "deposits" if kind == "deposit" else "centers"
        rows = data[key]
        row = next((item for item in rows if int(item.get("id") or 0) == wanted), None)
        if row is None:
            raise ValueError("mining_location_not_found")
        body = str(row.get("body") or "").strip()
        system_name = str(data["system"].get("systemName") or "").strip()
        if not body or not system_name or not re.fullmatch(r"[0-9]{1,20}", addr):
            raise ValueError("invalid_mining_navigation_identity")
        if addr == TEN16_ID64:
            if body.casefold().startswith((system_name + " ").casefold()):
                pass
            elif not re.fullmatch(r"[a-z]?\s*\d+(?:\s*[a-z]+)?", body, re.I):
                raise ValueError("invalid_mining_navigation_identity")
        elif not body.casefold().startswith((system_name + " ").casefold()):
            raise ValueError("invalid_mining_navigation_identity")
        try:
            sig = int(row["signal"])
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError("invalid_mining_navigation_identity") from exc
        if not 1 <= sig <= 999:
            raise ValueError("invalid_mining_navigation_identity")
        def valid_point(item: dict[str, Any] | None) -> dict[str, Any] | None:
            if not isinstance(item, dict):
                return None
            try:
                lat, lon = float(item["latitude"]), float(item["longitude"])
            except (KeyError, TypeError, ValueError, OverflowError):
                return None
            if not (math.isfinite(lat) and math.isfinite(lon)
                    and abs(lat) <= 90 and abs(lon) <= 180):
                return None
            return {**item, "systemName": system_name, "systemAddress": addr, "latitude": lat, "longitude": lon}
        chosen = valid_point(row)
        if chosen is None:
            raise ValueError("invalid_mining_navigation_coordinates")
        def body_key(value):
            text = str(value or "").casefold()
            if addr==TEN16_ID64:
                if text.startswith(system_name.casefold()+" "):
                    text=text[len(system_name):].strip()
                return text.replace(" ","")
            return text
        candidates = [item for item in data["centers"]
                      if body_key(item.get("body")) == body_key(body)
                      and int(item.get("signal") or 0) == sig]
        # Prefer the approved shared center when a commander also has a
        # different local-only center for the same signal.
        paired = next((item for item in candidates
                       if item.get("storage") != "local_only"), None)
        if paired is None and candidates:
            paired = candidates[0]
        center = valid_point(paired)
        target = {
            "systemAddress": addr, "systemName": system_name, "body": body,
            "signal": sig, "deposit": chosen if kind == "deposit" else None,
            "center": chosen if kind == "center" else center,
            "status": "queued",
        }
        with self.store.lock:
            # Queue independently; preserve the current saved compass target
            # until Elite reports the selected destination body.
            self.store.data["miningBrowserPendingNavigation"] = target
            self.store.data.pop("miningCompassLocalIntent",None)
            self.store.save()
        self._activate_pending_mining_navigation()
        return {"ok": True, "navigation": self.mining_browser_navigation_status(),
                "locationNav": self.location_nav(), "depositNav": self.deposit_nav()}

    def mining_status_snapshot(self) -> dict[str, Any]:
        with self.mining_lock:
            return {
                **self.mining_status,
                "centersSource": self.mining_centers_source,
                "centersCacheUnverified": self.mining_centers_source == "cache" and any(row.get("cacheOnly") for row in self.mining_centers),
            }

    def _legacy_archive_body(self,address,system,body):
        """Translate only the original archive's exact system and numbered body."""
        if address!=TEN16_ID64:return body
        if system.casefold()!=TEN16_SYSTEM.casefold():raise ValueError("invalid_mining_share_identity")
        if not body.casefold().startswith((system+" ").casefold()):raise ValueError("invalid_mining_share_identity")
        suffix=body[len(system):].strip()
        if not re.fullmatch(r"\d+\s*[a-z]*",suffix,re.I):raise ValueError("invalid_mining_share_identity")
        return suffix.replace(" ","").lower()

    def _body_matches_mining(self,state,scope,row):
        address=scope["systemAddress"]
        if str(row.get("systemAddress") or "")!=address:return False
        name=row.get("systemName")
        if name and str(name).casefold()!=scope["systemName"].casefold():return False
        body=str(row.get("body") or "")
        if body.casefold()==scope["bodyName"].casefold():return True
        if address!=TEN16_ID64 or scope["systemName"].casefold()!=TEN16_SYSTEM.casefold():return False
        try:
            return body.casefold()==self._legacy_archive_body(address,scope["systemName"],scope["bodyName"])
        except ValueError:return False

    def _in_ten16(self, state: dict[str, Any] | None = None) -> bool:
        current = state if isinstance(state, dict) else self.scout_state()
        system = current.get("system") or {}
        return (
            str(system.get("name") or "").strip().casefold() == TEN16_SYSTEM.casefold()
            or str(system.get("address") or "").strip() == TEN16_ID64
        )

    def _mining_current_rows(self,state,kind):
        if "surfaceDisplay" in state:state={**state,"status":state["surfaceDisplay"]}
        scope=local_mining_scope(state)
        if scope is None:return []
        address=scope["systemAddress"]
        collection="localMiningDeposits" if kind=="deposit" else "localMiningCenters"
        with self.store.lock:
            local=[dict(r) for r in self.store.data.get(collection,[]) if isinstance(r,dict) and r.get("scopeKey")==scope["key"]]
        with self.mining_lock:
            cache=getattr(self,"mining_browser_remote_cache",{}).get(address,{})
            records=list(cache.get("deposits" if kind=="deposit" else "centers",[])) if cache.get("expires",0)>time.monotonic() else []
            if address==TEN16_ID64:
                records+=self.mining_sites if kind=="deposit" else self.mining_centers
            shared={(str(row.get("id")) if row.get("id") else "center:"+str(row.get("signal"))):{**row,"storage":"shared"} for row in records
                    if isinstance(row,dict) and (row.get("id") is not None or kind=="center") and self._body_matches_mining(state,scope,row)
                    and isinstance(row.get("latitude"),(int,float)) and isinstance(row.get("longitude"),(int,float))}
        local_ids={str(r.get("sharedId")) for r in local if r.get("sharedStatus") in ("approved","existing","saved") and r.get("sharedId") is not None}
        rows=[row for key,row in shared.items() if key not in local_ids]+local
        pinned=self._mining_nav_pin_row(kind)
        if pinned:
            rows=[r for r in rows if str(r.get("id"))!=str(pinned.get("id"))]
            rows.append(pinned)
        if kind=="center":
            # Shared approved centers retain priority; an explicitly selected
            # center is always honored, and a personal center works offline.
            by_signal={int(r["signal"]):r for r in local}
            by_signal.update({int(r["signal"]):r for r in shared.values()})
            if pinned:by_signal[int(pinned["signal"])]=pinned
            return [by_signal[k] for k in sorted(by_signal)]
        return sorted(rows,key=lambda r:(int(r.get("signal") or 0),not bool(r.get("preferred")),
                      -(r["rigs"] if type(r.get("rigs")) is int else -1),int(r.get("id") or 0)))

    def sites_for_current_body(self,state=None):
        return self._mining_current_rows(state if isinstance(state,dict) else self.scout_state(),"deposit")

    def centers_for_current_body(self,state=None):
        return self._mining_current_rows(state if isinstance(state,dict) else self.scout_state(),"center")

    def mining_locations_for_current_body(self, *, display_reader=None) -> list[dict[str, Any]]:
        # The Controller may supply a narrow *fresh* display observation for
        # each row lookup. The normal selection/navigation calls are unchanged.
        deposits = self.sites_for_current_body(display_reader()) if display_reader else self.sites_for_current_body()
        center_rows = self.centers_for_current_body(display_reader()) if display_reader else self.centers_for_current_body()
        centers = {int(row.get("signal") or 0): row for row in center_rows}
        signals = sorted({int(row.get("signal") or 0) for row in deposits if int(row.get("signal") or 0) > 0} | set(centers))
        out = []
        for signal in signals:
            signal_deposits = [row for row in deposits if int(row.get("signal") or 0) == signal]
            commodities = sorted({str(row.get("commodity") or "").strip() for row in signal_deposits if str(row.get("commodity") or "").strip()})
            out.append({
                "signal": signal,
                "center": dict(centers[signal]) if signal in centers else None,
                "depositCount": len(signal_deposits),
                "commodities": commodities,
            })
        return out

    def _mining_selection(self, state=None) -> tuple[int, int]:
        """Use body-scoped selections and retain old stored selections as a fallback."""
        state = state if isinstance(state,dict) else self.scout_state()
        if "surfaceDisplay" in state:
            state={**state,"status":state["surfaceDisplay"]}
        with self.store.lock:
            scope=local_mining_scope(state)
            selections=self.store.data.get("localMiningSelections")
            row=(selections.get(scope["key"]) if scope and isinstance(selections,dict) else None)
            if row is None and scope and scope["systemAddress"]==TEN16_ID64:
                row={"signal":self.store.data.get("activeMiningLocationSignal"),
                     "siteId":self.store.data.get("activeMiningSiteId")}
            row=row or {}
            try:
                signal = int(row.get("signal") or 0)
                site_id = int(row.get("siteId") or 0)
            except (TypeError, ValueError):
                return (0, 0)
            return (signal, site_id)

    def _select_mining(self, *, signal: int | None = None,
                       site_id: int | None = None, explicit: bool = False, state=None) -> None:
        state = state if isinstance(state,dict) else self.scout_state()
        if "surfaceDisplay" in state:
            state={**state,"status":state["surfaceDisplay"]}
        with self.store.lock:
            scope=local_mining_scope(state)
            if scope is None:raise ValueError("surface_body_identity_unavailable")
            selections=self.store.data.setdefault("localMiningSelections",{})
            row=selections.setdefault(scope["key"],{"signal":0,"siteId":0})
            if signal is not None:row["signal"]=signal
            if site_id is not None:row["siteId"]=site_id
            if explicit:
                system=state.get("system") or {}
                status=state.get("status") or {}
                self.store.data["miningCompassLocalIntent"] = {
                    "address":str(system.get("address") or ""),
                    "body":str(status.get("bodyName") or "").casefold()}
            self.store.save()

    def active_location_signal(self) -> int | None:
        self._activate_pending_mining_navigation()
        locations = self.mining_locations_for_current_body()
        if not locations:
            return None
        valid = {int(row["signal"]) for row in locations}
        raw, _ = self._mining_selection()
        try:
            selected = int(raw)
        except (TypeError, ValueError):
            selected = 0
        if selected in valid:
            return selected
        if len(valid) == 1:
            selected = next(iter(valid))
            self._select_mining(signal=selected, site_id=0)
            return selected
        return None

    def select_location(self, signal: int) -> dict[str, Any]:
        # A manual selection cancels a previously queued browser destination.
        with self.store.lock:
            self.store.data.pop("miningBrowserNavigation", None)
            self.store.data.pop("miningBrowserPendingNavigation", None)
            self.store.save()
        wanted = int(signal)
        locations = self.mining_locations_for_current_body()
        location = next((row for row in locations if int(row.get("signal") or 0) == wanted), None)
        if not location:
            # Allow setting a brand-new center before a deposit has ever been recorded.
            if wanted < 1:
                raise ValueError("mining_location_not_found")
            location = {"signal": wanted, "center": None, "depositCount": 0, "commodities": []}
        _, active_id = self._mining_selection()
        current = next((row for row in self.sites_for_current_body()
                        if int(row.get("id") or 0) == active_id), None)
        self._select_mining(signal=wanted, site_id=(
            active_id if current and int(current.get("signal") or 0) == wanted else 0
        ), explicit=True)
        return dict(location)

    def active_center(self) -> dict[str, Any] | None:
        signal = self.active_location_signal()
        if signal is None:
            return None
        center = next((row for row in self.centers_for_current_body() if int(row.get("signal") or 0) == signal), None)
        return dict(center) if center else None

    def deposits_for_active_location(self) -> list[dict[str, Any]]:
        signal = self.active_location_signal()
        if signal is None:
            return []
        return [row for row in self.sites_for_current_body() if int(row.get("signal") or 0) == signal]

    def select_site(self, site_id: str) -> dict[str, Any]:
        with self.store.lock:
            self.store.data.pop("miningBrowserNavigation", None)
            self.store.data.pop("miningBrowserPendingNavigation", None)
            self.store.save()
        try:
            wanted = int(site_id)
        except (TypeError, ValueError):
            raise ValueError("site_not_found")
        site = next((row for row in self.sites_for_current_body() if int(row.get("id") or 0) == wanted), None)
        if not site:
            raise ValueError("site_not_found")
        self._select_mining(signal=int(site.get("signal") or 0), site_id=wanted, explicit=True)
        return dict(site)

    def active_site(self) -> dict[str, Any] | None:
        deposits = self.deposits_for_active_location()
        if not deposits:
            return None
        _, wanted = self._mining_selection()
        site = next((row for row in deposits if int(row.get("id") or 0) == wanted), None)
        if site:
            return dict(site)
        if len(deposits) == 1:
            # Explicit center-only Navigate must not silently select a deposit.
            with self.store.lock:
                target = self.store.data.get("miningBrowserNavigation")
                center_only = (isinstance(target, dict)
                               and target.get("status") == "active"
                               and not isinstance(target.get("deposit"), dict))
            if center_only and self._mining_nav_on_current_body(target):
                return None
            site = dict(deposits[0])
            self._select_mining(site_id=int(site["id"]))
            return site
        return None

    def _nav_to_point(self, latitude: float, longitude: float, target: dict[str, Any], target_type: str) -> dict[str, Any] | None:
        state = self.scout_state()
        status = (state.get("surfaceDisplay") if "surfaceDisplay" in state else state.get("status")) or {}
        lat, lon, radius = status.get("latitude"), status.get("longitude"), status.get("planetRadius")
        if lat is None or lon is None or radius is None:
            return None
        nav = great_circle_nav(
            float(lat), float(lon), float(latitude), float(longitude), float(radius), status.get("heading")
        )
        return {**nav, "target": target, "targetType": target_type}

    def location_nav(self) -> dict[str, Any] | None:
        center = self.active_center()
        if not center:
            return None
        return self._nav_to_point(center["latitude"], center["longitude"], center, "center")

    def deposit_nav(self) -> dict[str, Any] | None:
        site = self.active_site()
        if not site:
            return None
        return self._nav_to_point(site["latitude"], site["longitude"], site, "deposit")

    def surface_nav(self) -> dict[str, Any] | None:
        # Backward-compatible alias for integrations that still expect one target.
        return self.deposit_nav() or self.location_nav()

    def _next_local_mining_id_locked(self) -> int:
        """Assign persistent positive local IDs, never uploading them as central IDs."""
        current = self.store.data.get("nextLocalMiningId")
        try:
            counter = max(1000000000, int(current or 1000000000))
        except (TypeError, ValueError):
            counter = 1000000000
        existing = {
            int(row.get("id") or 0)
            for key in ("localMiningCenters", "localMiningDeposits")
            for row in self.store.data.get(key, [])
            if isinstance(row, dict) and str(row.get("id") or "").isdigit()
        }
        while counter in existing:
            counter += 1
        self.store.data["nextLocalMiningId"] = counter + 1
        return counter

    def _personal_mining_context(self):
        """A live Scout observation, never a cached commander after disconnect."""
        with self.lock:
            state = self.snapshot.data
            commander = state.get("commander") if isinstance(state, dict) else None
            if (not self.snapshot.connected or not isinstance(commander, str) or not commander.strip()
                    or time.monotonic() - self.last_scout_success_monotonic > 5
                    or "personalMiningSyncV2" not in (state.get("supportedCapabilities") or [])):
                return None
            session=state.get("sessionId")
            return (session, commander) if isinstance(session,str) and session else None

    @staticmethod
    def _personal_mining_request(command):
        raw = json.dumps(command, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        if len(raw) > 128 * 1024:
            raise ValueError("mining_sync_request_too_large")
        return request_scout_json(urllib.request.Request(
            "http://127.0.0.1:43857/v1/mining/personal-sync", data=raw,
            headers={"Content-Type":"application/json","Accept":"application/json",
                     "X-Mongrel-HUD-Personal-Mining":"1"}, method="POST"),
            "mining_sync_unavailable", timeout=12)

    def personal_mining_sync_control(self, body):
        """Paired, explicit one-time opt-in for the verified account on this PC."""
        if not isinstance(body, dict) or set(body) != {"action"} or body["action"] not in ("enable", "disable", "sync"):
            raise ValueError("invalid_mining_sync_action")
        action = body["action"]
        if action == "disable":
            with self.store.lock:
                cfg = self.store.personal_mining_config()
                if cfg:
                    self.store.set_personal_mining_config({**cfg, "enabled": False, "epoch": secrets.token_hex(16)})
            return {"ok": True, "personalMiningSync": self.personal_mining_sync_status()}
        if action == "sync":
            self.personal_mining_wake.set()
            return {"ok": True, "personalMiningSync": self.personal_mining_sync_status()}
        with self.store.lock:
            original=self.store.personal_mining_config()
            if self.store.mining_recovery.blocked:
                raise ValueError("mining_sync_backup_unreadable")
            if "personalMiningSync" in self.store.data and not original:
                raise ValueError("mining_sync_invalid_local_config")
            if original and original["enabled"]:
                return {"ok":True,"personalMiningSync":self.store.personal_mining_status()}
            original_epoch=original["epoch"] if original else None
        context = self._personal_mining_context()
        if not context:
            raise ValueError("mining_sync_live_scout_required")
        identity = self._personal_mining_request({"action":"identity","expectedCommander":context[1]})
        owner, commander = identity.get("ownerId"), identity.get("commander")
        if (not isinstance(owner,str) or not 0<len(owner)<=128 or not isinstance(commander,str)
                or commander.casefold()!=context[1].casefold() or self._personal_mining_context()!=context):
            raise ValueError("mining_sync_identity_mismatch")
        with self.store.lock:
            old = self.store.personal_mining_config()
            if (old["epoch"] if old else None)!=original_epoch:
                raise ValueError("mining_sync_context_changed")
            # The local HUD state is not divided into multiple commanders.
            # Never silently rebind an existing vault to a different account.
            if old and (old["ownerId"] != owner or old["commander"].casefold()!=commander.casefold()):
                raise ValueError("mining_sync_different_bound_account")
            if old and old["enabled"]:
                return {"ok":True,"personalMiningSync":self.store.personal_mining_status()}
            pending = dict(old["pending"]) if old else {}
            # Consent covers current, personally saved live records only.
            # Known other-commanders' records and unvalidated rows are excluded.
            for kind in ("deposits","centers"):
                for row in self.store.data.get(_MINING_RECOVERY_COLLECTIONS[kind], []):
                    observed=(row.get("personalMiningCommander") or row.get("archiveCommander")) if isinstance(row,dict) else None
                    if observed and str(observed).casefold()!=commander.casefold():
                        continue
                    try:
                        entry = _personal_mining_entry(kind,row)
                    except (ValueError,TypeError,OverflowError,RecursionError):
                        continue
                    pending.setdefault(entry["key"],entry)
            # Original personal deposit receipts (not the public archive
            # cache) are eligible only after this new, all-system consent.
            for receipt in self.store.mining_recovery.archive.get("receipts",{}).values():
                if receipt.get("personalMiningCommander") and receipt["personalMiningCommander"].casefold()!=commander.casefold():continue
                try:
                    _,legacy=_mining_recovery_record("receipts",receipt)
                    suffix=legacy["body"].strip().lower()
                    if not re.fullmatch(r"\d+[a-z]*",suffix):continue
                    full=TEN16_SYSTEM+" "+re.sub(r"(\d)([a-z])",r"\1 \2",suffix,count=1)
                    private={**legacy,"systemName":TEN16_SYSTEM,"body":full,"storage":"local_only",
                             "scopeKey":TEN16_ID64+":"+full.casefold()}
                    entry=_personal_mining_entry("deposits",private)
                except (ValueError,TypeError,OverflowError,RecursionError):continue
                pending.setdefault(entry["key"],entry)
            cfg = {"schema":1,"enabled":True,"ownerId":owner,"commander":commander,"allSystemsConsent":True,
                   "epoch":secrets.token_hex(16),"pending":pending,"cursor":0,
                   "conflicts":list(old["conflicts"]) if old else [],
                   "lastSuccessAt":None,"capacity":False,"more":True}
            self.store.set_personal_mining_config(cfg)
        self.personal_mining_problem = ""
        self.personal_mining_wake.set()
        return {"ok":True,"personalMiningSync":self.personal_mining_sync_status()}

    def personal_mining_sync_status(self):
        status = self.store.personal_mining_status()
        if status["enabled"]:
            context = self._personal_mining_context()
            problem = getattr(self,"personal_mining_problem","")
            if not context:
                status.update(state="waiting",problem="waiting_for_live_scout")
            elif context[1].casefold()!=status["commander"].casefold():
                status.update(state="paused",problem="commander_mismatch")
            elif problem:
                status.update(state="review",problem=problem)
        return status

    def _personal_mining_step(self):
        context = self._personal_mining_context()
        if not context:
            return False
        with self.store.lock:
            cfg = self.store.personal_mining_config()
            if not cfg or not cfg["enabled"] or cfg["commander"].casefold()!=context[1].casefold():
                return False
            if self.store.mining_recovery.blocked:
                raise ValueError("mining_sync_backup_unreadable")
            # Snapshot precisely the authorized bytes. A later local save can
            # add more pending records without being lost by this exchange.
            owner, commander, epoch, cursor = (cfg[k] for k in ("ownerId","commander","epoch","cursor"))
            batch=[]
            for key,entry in list(cfg["pending"].items())[:12]:
                if not isinstance(entry,dict) or entry.get("kind") not in ("deposits","centers") or _personal_mining_entry(entry["kind"],entry.get("row"))!=entry or key!=entry["key"]:
                    raise ValueError("mining_sync_invalid_local_config")
                batch.append(entry)
        all_systems=cfg.get("allSystemsConsent") is True
        command = {"action":"exchange","expectedCommander":commander,"expectedOwnerId":owner,
                   "cursor":0 if all_systems and cfg.get("allSystems") is not True else cursor,"rows":batch}
        if all_systems:command["allSystems"]=True
        result = self._personal_mining_request(command)
        if self._personal_mining_context()!=context:
            raise ValueError("mining_sync_context_changed")
        # Validate the entire page before touching the local vault or cursor.
        imported, ack, conflicts = _personal_mining_response(result,command)
        with self.store.lock:
            cfg = self.store.personal_mining_config()
            if not cfg or not cfg["enabled"] or cfg["epoch"]!=epoch or cfg["cursor"]!=cursor:
                return False
            plan,missing = self.store._import_mining_plan(imported,"personal-sync")
            pending = dict(cfg["pending"])
            for sent in batch:
                if sent["key"] in ack and pending.get(sent["key"])==sent:
                    pending.pop(sent["key"],None)
            conflict_keys=set(cfg["conflicts"])|set(conflicts)
            # Compare centers page-by-page, too: another device's existing
            # center is retained on this PC, and the difference remains visible.
            for key,row in imported["centers"].items():
                prior=self.store.mining_recovery.live["centers"].get(key) or self.store.mining_recovery.archive["centers"].get(key)
                if prior and any(prior[f]!=row[f] for f in ("latitude","longitude")):
                    conflict_keys.add(_personal_mining_entry("centers",row)["key"])
            updated={**cfg,"pending":pending,"cursor":result["nextCursor"],"allSystems":all_systems,
                     "conflicts":sorted(conflict_keys)[:10000],"capacity":result["capacity"],"more":result["more"],
                     "lastSuccessAt":datetime.now(timezone.utc).isoformat().replace("+00:00","Z")}
            before = self.store.data.get("personalMiningSync")
            self.store.data["personalMiningSync"]=updated
            try:
                if any(missing.values()):
                    self.store._merge_mining_locations(missing)
                else:
                    self.store.save()
            except (OSError,ValueError,TypeError,OverflowError):
                self.store.data["personalMiningSync"]=before
                raise
        self.personal_mining_problem=""
        return bool(result["more"] or (pending and not result["capacity"]))

    def _personal_mining_loop(self):
        delay=1
        while True:
            self.personal_mining_wake.wait(delay)
            self.personal_mining_wake.clear()
            try:
                more=self._personal_mining_step()
                delay=2 if more else 60
            except HudRequestError as exc:
                self.personal_mining_problem=exc.error_code
                delay=60
            except (OSError,ValueError,TypeError,OverflowError,RecursionError):
                self.personal_mining_problem="mining_sync_needs_review"
                delay=60

    def _recover_mining_publish_queue(self):
        # A shutdown during an attempted write leaves an ambiguous outcome.
        # Never automatically resend a possibly accepted deposit.
        with self.store.lock:
            changed = False
            for row in self.store.data.get("localMiningDeposits", []):
                if isinstance(row, dict) and row.get("archiveSyncState") == "sending":
                    row["archiveSyncState"] = "uncertain"
                    changed = True
            if changed:
                self.store.save()

    def _mining_publish_step(self, *, now=None):
        """One durable deposit submission in any system; no historical migration."""
        # Avoid copying the potentially large Scout snapshot during idle polls.
        with self.store.lock:
            if self.store.data.get("miningAutoShare",True) is not True:return False
            if not any(isinstance(r, dict) and r.get("archiveSyncState") == "queued"
                       for r in self.store.data.get("localMiningDeposits", [])):
                return False
        state = self.scout_state()
        commander = state.get("commander")
        if (not isinstance(commander, str) or not commander.strip()
                or "miningAutoPublishV1" not in (state.get("supportedCapabilities") or [])):
            return False
        now = time.time() if now is None else now
        with self.store.lock:
            if self.store.data.get("miningAutoShare",True) is not True:return False
            row = next((r for r in self.store.data.get("localMiningDeposits", [])
                        if isinstance(r, dict) and r.get("archiveSyncState") == "queued"
                        and not r.get("sharedStatus")
                        and str(r.get("archiveCommander") or "").casefold() == commander.casefold()
                        and isinstance(r.get("archiveNextAt", 0), (int, float))
                        and r.get("archiveNextAt", 0) <= now), None)
            if row is None:
                return False
            identifier = int(row["id"])
            row["archiveSyncState"] = "sending"
            # Persist the in-flight marker before crossing the network boundary.
            try:
                self.store.save()
            except OSError:
                row["archiveSyncState"] = "queued"
                row["archiveNextAt"] = now + 60
                raise
        try:
            self.publish_local_mining_record("deposit", str(identifier), automatic=True)
        except Exception as exc:
            # Only bridge-asserted pre-mutation failures may automatically retry.
            # Timeouts, invalid receipts and ambiguous outcomes require review.
            safe_codes = {"mining_request_busy", "mining_reporting_handoff_required",
                          "scout_token_missing", "mining_identity_unavailable",
                          "mining_context_changed", "mining_archive_unavailable",
                          "standalone_capability_unavailable"}
            retry = isinstance(exc, HudRequestError) and exc.error_code in safe_codes
            with self.store.lock:
                row = next((r for r in self.store.data.get("localMiningDeposits", [])
                            if isinstance(r, dict) and r.get("id") == identifier), None)
                if row and row.get("archiveSyncState") == "sending":
                    row["archiveSyncState"] = "queued" if retry else "uncertain"
                    if retry:
                        # An explicit busy response is before any archive write.
                        # Personal sync may be using the shared lock just after
                        # a save; do not strand the squad share for a full minute.
                        row["archiveNextAt"] = now + (6 if exc.error_code=="mining_request_busy" else 60)
                    self.store.save()
        return True

    def _mining_publish_loop(self):
        self._recover_mining_publish_queue()
        while True:
            try:
                self._mining_publish_step()
            except (OSError, ValueError, TypeError, OverflowError):
                # Do not write if the durable sending marker could not be saved.
                pass
            time.sleep(2)

    def mining_publish_status(self):
        with self.store.lock:
            counts = {"queued": 0, "sending": 0, "uncertain": 0, "confirmed": 0, "review": 0, "localOnly": 0, "localDuplicateReview": 0}
            latest = None
            for row in self.store.data.get("localMiningDeposits", []):
                if not isinstance(row, dict):
                    continue
                phase = row.get("archiveSyncState")
                shared = row.get("sharedStatus")
                if shared in ("approved", "existing", "saved"):
                    counts["confirmed"] += 1
                elif shared in ("pending", "duplicate_review"):
                    counts["review"] += 1
                elif phase in ("queued", "sending", "uncertain"):
                    counts[phase] += 1
                else:
                    counts["localOnly"] += 1
                    if row.get("storage")=="local_only" and row.get("needsReview") is True and not shared and not phase:
                        counts["localDuplicateReview"] += 1
                if phase in ("queued", "sending", "uncertain", "acknowledged"):
                    latest = {"id": row.get("id"), "state": phase, "sharedStatus": shared}
            return {**counts, "latest": latest}

    def publish_local_mining_record(self, kind: str, identifier: str, *, automatic=False) -> dict[str, Any]:
        """Publish one saved row. Use only coordinates captured by HUD."""
        if kind not in {"deposit", "center"}:
            raise ValueError("invalid_mining_share_type")
        try:
            wanted = int(identifier)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("mining_location_not_found") from exc
        if wanted <= 0:
            raise ValueError("mining_location_not_found")
        key = "localMiningDeposits" if kind == "deposit" else "localMiningCenters"
        with self.store.lock:
            found = next((dict(row) for row in self.store.data.get(key, [])
                         if isinstance(row, dict) and int(row.get("id") or 0) == wanted), None)
        if not found:
            raise ValueError("mining_location_not_found")
        if found.get("sharedStatus") in {"approved", "saved", "pending", "duplicate_review", "existing"}:
            return {"ok": True, "status": found["sharedStatus"],
                    "message": "This record was already acknowledged by the archive."}
        phase = found.get("archiveSyncState")
        if found.get("recoveredVerifyArchive") is True:
            raise ValueError("mining_recovered_record_verify_archive")
        if automatic:
            if kind != "deposit" or phase != "sending" or not found.get("archiveCommander"):
                raise ValueError("invalid_mining_auto_publish")
        elif phase in ("queued", "sending", "uncertain"):
            raise ValueError("mining_automatic_share_pending_or_uncertain")
        address = str(found.get("systemAddress") or "").strip()
        system = str(found.get("systemName") or "").strip()
        body = str(found.get("body") or "").strip()
        signal = found.get("signal")
        latitude, longitude = found.get("latitude"), found.get("longitude")
        if (not re.fullmatch(r"[0-9]{1,20}", address) 
                or not system or not body.casefold().startswith((system + " ").casefold())
                or type(signal) is not int or not 1 <= signal <= 999
                or any(type(v) not in (float, int) or not math.isfinite(v)
                       for v in (latitude, longitude))
                or abs(latitude) > 90 or abs(longitude) > 180):
            raise ValueError("invalid_mining_share_identity")
        archive_body=self._legacy_archive_body(address,system,body)
        payload = {
            "system": system, "systemAddress": address, "body": archive_body,
            "signal": signal, "latitude": latitude, "longitude": longitude,
        }
        if address==TEN16_ID64:payload["bodyType"]=body_type_for_short_name(archive_body)
        if kind == "deposit":
            payload.update({
                "commodity": str(found.get("commodity") or ""),
                "rigs": int(found.get("rigs") or 0),
                "notes": str(found.get("notes") or "")[:1000],
                "planetRadius": found.get("planetRadius"),
            })
        if automatic:
            payload["expectedCommander"] = found["archiveCommander"]
        endpoint = (SCOUT_MINING_REPORT_URL.rsplit("/", 1)[0] + "/auto-report" if automatic
                    else SCOUT_MINING_REPORT_URL if kind == "deposit" else SCOUT_MINING_CENTER_URL)
        request = urllib.request.Request(
            endpoint, data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        result = request_scout_json(request, "mining_share_failed", timeout=15.0)
        status = str(result.get("status") or "")
        valid_statuses = {"existing", "approved", "pending", "duplicate_review"} if kind == "deposit" else {"saved"}
        if status not in valid_statuses:
            raise ValueError("invalid_mining_share_response")
        record = result.get("site" if kind == "deposit" else "center")
        if status in {"approved", "existing", "saved"}:
            if not isinstance(record, dict) or str(record.get("systemAddress") or "") != address:
                raise ValueError("invalid_mining_share_response")
            if str(record.get("body") or "").casefold() != archive_body.casefold():
                raise ValueError("invalid_mining_share_response")
            if type(record.get("signal")) is not int or record["signal"]!=signal:
                raise ValueError("invalid_mining_share_response")
            if type(record.get("id")) is not int or record["id"]<=0:
                raise ValueError("invalid_mining_share_response")
            if kind=="center" and any(type(record.get(k)) not in (float,int) or not math.isfinite(record[k]) or abs(record[k])>limit
                    for k,limit in (("latitude",90),("longitude",180))):
                raise ValueError("invalid_mining_share_response")
        with self.store.lock:
            row = next((row for row in self.store.data.get(key, [])
                        if isinstance(row, dict) and int(row.get("id") or 0) == wanted), None)
            if not row or str(row.get("systemAddress") or "") != address or str(row.get("body") or "") != body:
                raise ValueError("mining_location_changed_while_sharing")
            row["sharedStatus"] = status
            if automatic:
                row["archiveSyncState"] = "acknowledged"
                row.pop("archiveNextAt", None)
            row["sharedId"] = (record.get("id") if isinstance(record, dict) else None)
            row["sharedReportId"] = result.get("reportId")
            row["sharedAcknowledgedAt"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            self.store.save()
        with self.mining_lock:
            if hasattr(self, "mining_browser_remote_cache"):
                self.mining_browser_remote_cache.pop(address, None)
            self.mining_browser_directory_checked = 0
        return {"ok": True, "status": status, "kind": kind,
                "shared": status in {"approved", "existing", "saved"},
                "message": "Archive acknowledged the saved record; local copy retained."}

    def mining_capture_state(self) -> dict[str, Any]:
        """Capture a fresh, journal-scoped surface fix for an explicit save.

        Older Scout versions use the existing fresh status contract. New Scout
        exposes direct-file mining evidence separately from retained display
        coordinates, so parked SRVs do not lose the ability to save a point.
        """
        previous=self.scout_state()
        if "surfaceMining" not in previous:
            return previous
        try:
            current=self._read_scout_state()
        except (OSError,ValueError,TimeoutError,http.client.HTTPException):
            raise ValueError("surface_location_not_verified") from None
        def identity(v):
            return (v.get("sessionId"),v.get("commander"),str((v.get("system") or {}).get("address") or ""))
        if identity(current)!=identity(previous) or not all(identity(current)):
            raise ValueError("surface_location_changed")
        fix=current.get("surfaceMining")
        if not isinstance(fix,dict) or fix.get("hasLatLong") is not True:
            raise ValueError("surface_location_not_verified")
        scope=local_mining_scope({**current,"status":fix})
        if (not scope or str(fix.get("systemAddress") or "")!=scope["systemAddress"]):
            raise ValueError("surface_body_identity_unavailable")
        prior=previous.get("surfaceDisplay")
        if isinstance(prior,dict) and str(prior.get("bodyName") or "").casefold()!=scope["bodyName"].casefold():
            raise ValueError("surface_location_changed")
        # Reject a concurrent scope change in the background poll.
        with self.lock:
            if not self.snapshot.connected or identity(self.snapshot.data)!=identity(current):
                raise ValueError("surface_location_changed")
            latest=self.snapshot.data.get("surfaceDisplay")
            if isinstance(latest,dict) and str(latest.get("bodyName") or "").casefold()!=scope["bodyName"].casefold():
                raise ValueError("surface_location_changed")
        state={**current,"status":fix,"surfaceDisplay":fix}
        local_mining_point(state) # same coordinate/identity checks in both systems
        return state

    def mining_capture_signal(self,state,signal):
        if signal:
            return int(signal)
        rows=self.sites_for_current_body(state)+self.centers_for_current_body(state)
        valid={int(row.get("signal") or 0) for row in rows if int(row.get("signal") or 0)>0}
        selected,_=self._mining_selection(state)
        return selected if selected in valid else next(iter(valid)) if len(valid)==1 else 0

    def set_site_center(self, site_number: int, commodity: str = "") -> dict[str, Any]:
        signal = int(site_number)
        if signal < 1:
            raise ValueError("invalid_signal")
        state = self.mining_capture_state()
        if signal > 999:
            raise ValueError("invalid_signal")
        point = local_mining_point(state)
        scope = point["scope"]
        sync_commander=state.get("commander")
        sync_context=self._personal_mining_context() if hasattr(self,"personal_mining_wake") else None
        with self.store.lock:
            rows = self.store.data.setdefault("localMiningCenters", [])
            old_rows = [dict(row) if isinstance(row,dict) else row for row in rows]
            old_counter = self.store.data.get("nextLocalMiningId")
            existing = next((row for row in rows if isinstance(row, dict)
                             and row.get("scopeKey") == scope["key"]
                             and int(row.get("signal") or 0) == signal), None)
            if existing is None:
                identifier = self._next_local_mining_id_locked()
                existing = {"id": identifier, "scopeKey": scope["key"],
                            "systemName": scope["systemName"],
                            "systemAddress": scope["systemAddress"],
                            "body": scope["bodyName"], "signal": signal,
                            "storage": "local_only"}
                rows.append(existing)
            if (existing.get("latitude"), existing.get("longitude")) != (point["latitude"], point["longitude"]):
                for field in ("sharedStatus", "sharedId", "sharedReportId", "sharedAcknowledgedAt", "recoveredVerifyArchive"):
                    existing.pop(field, None)
            existing.update({"latitude": point["latitude"],
                             "longitude": point["longitude"],
                             "updatedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")})
            if isinstance(sync_commander,str) and sync_commander:
                existing["personalMiningCommander"]=sync_commander
            saved = dict(existing)
            old_sync=self.store.data.get("personalMiningSync")
            if sync_context and sync_context[0]==state.get("sessionId") and sync_context[1]==sync_commander:
                self.store.stage_personal_mining("centers",saved,sync_commander)
            try:
                self.store.save()
            except (OSError,ValueError,TypeError,OverflowError):
                rows[:] = old_rows
                if old_counter is None: self.store.data.pop("nextLocalMiningId",None)
                else: self.store.data["nextLocalMiningId"]=old_counter
                if old_sync is None: self.store.data.pop("personalMiningSync",None)
                else: self.store.data["personalMiningSync"]=old_sync
                raise
        if hasattr(self,"personal_mining_wake"): self.personal_mining_wake.set()
        self._select_mining(signal=signal, site_id=0,state=state)
        return saved

    def _nearest_local_mining_deposit(
        self, candidate: dict[str, Any], saved: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        """Closest *other* deposit of the same body, signal and commodity.

        This is advisory evidence, not an automatic deletion or an archive
        approval. Uses real surface distance if a planet radius is available.
        """
        closest: dict[str, Any] | None = None
        identity = str(candidate.get("scopeKey") or "")
        signal = int(candidate.get("signal") or 0)
        commodity = str(candidate.get("commodity") or "").casefold()
        if not identity or signal < 1 or not commodity:
            return None
        try:
            lat1, lon1 = float(candidate["latitude"]), float(candidate["longitude"])
        except (KeyError, TypeError, ValueError, OverflowError):
            return None
        for row in saved:
            if not isinstance(row, dict) or row is candidate or str(row.get("id")) == str(candidate.get("id")):
                continue
            if (str(row.get("scopeKey") or "") != identity
                    or int(row.get("signal") or 0) != signal
                    or str(row.get("commodity") or "").casefold() != commodity):
                continue
            try:
                lat2, lon2 = float(row["latitude"]), float(row["longitude"])
                radius = candidate.get("planetRadius") or row.get("planetRadius")
                if radius is not None and math.isfinite(float(radius)) and float(radius) > 0:
                    meters = great_circle_nav(lat1, lon1, lat2, lon2, float(radius))["distance"]
                    approximate = False
                elif abs(lat1 - lat2) < 0.000001 and abs(lon1 - lon2) < 0.000001:
                    meters = 0.0
                    approximate = True
                else:
                    continue  # Cannot measure distance safely without radius.
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if math.isfinite(meters) and (closest is None or meters < closest["distanceM"]):
                closest = {
                    "id": row.get("id"),
                    "distanceM": meters,
                    "approximate": approximate,
                    "coordinates": [round(lat2, 6), round(lon2, 6)],
                }
        return closest

    def local_mining_review_queue(self) -> dict[str, Any]:
        """Demand-only view across all personally saved systems. No archive calls."""
        with self.store.lock:
            saved=[dict(row) for row in self.store.data.get("localMiningDeposits",[])
                   if isinstance(row,dict)]
        def eligible(row):
            return (row.get("storage")=="local_only" and row.get("needsReview") is True
                    and not row.get("sharedStatus") and not row.get("archiveSyncState"))
        def key(row):
            return (str(row.get("scopeKey") or ""),str(row.get("signal") or ""),
                    str(row.get("commodity") or "").casefold())
        def project(row):
            result={}
            for field,limit in (("systemName",160),("systemAddress",24),("body",220),
                                ("commodity",100),("notes",1600),("reportedAt",80),
                                ("personalMiningCommander",128)):
                value=row.get(field)
                if isinstance(value,str):
                    result[field]=value[:limit]
            for field in ("id","signal","rigs","latitude","longitude"):
                value=row.get(field)
                if type(value) in (int,float) and math.isfinite(value):
                    result[field]=value
            return result
        groups={}
        ids={}
        for row in saved:
            groups.setdefault(key(row),[]).append(row)
            ids[str(row.get("id"))]=row
        pending=sorted((row for row in saved if eligible(row)),key=lambda row:str(row.get("reportedAt") or ""),reverse=True)
        rows=[]
        for row in pending[:100]:
            view=project(row)
            nearest=self._nearest_local_mining_deposit(row,groups.get(key(row),[]))
            view["nearestMatch"]=nearest
            if nearest and str(nearest.get("id")) in ids:
                view["existing"]=project(ids[str(nearest["id"])])
            rows.append(view)
        # These are locally retained acknowledgements, NOT an authoritative
        # remote queue count; an administrator may already have decided.
        acknowledged=sum(row.get("sharedStatus") in ("pending","duplicate_review") for row in saved)
        return {"ok":True,"thresholdMeters":DEPOSIT_DUPLICATE_METERS,
                "localCount":len(pending),"localReturned":len(rows),"localReviews":rows,
                "localAcknowledgedReviewCount":acknowledged}

    def review_local_mining_deposit(self, identifier: str, decision: str) -> dict[str, Any]:
        """Explicit local verification; neither shares nor deletes a report."""
        if decision != "confirm_distinct":
            raise ValueError("invalid_deposit_review_decision")
        try:
            wanted = int(identifier)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("mining_location_not_found") from exc
        if wanted <= 0:
            raise ValueError("mining_location_not_found")
        with self.store.lock:
            rows = self.store.data.get("localMiningDeposits") or []
            found = next((row for row in rows if isinstance(row, dict)
                          and int(row.get("id") or 0) == wanted), None)
            if not found or found.get("storage") != "local_only":
                raise ValueError("mining_location_not_found")
            if found.get("sharedStatus"):
                raise ValueError("shared_deposit_review_requires_archive")
            if found.get("archiveSyncState"):
                raise ValueError("deposit_archive_submission_unresolved")
            if found.get("reviewStatus") == "confirmed_distinct":
                return {"ok": True, "status": "confirmed_distinct", "id": wanted}
            if found.get("needsReview") is not True:
                raise ValueError("deposit_not_flagged_for_review")
            previous = dict(found)
            found["needsReview"] = False
            found["reviewStatus"] = "confirmed_distinct"
            found["reviewedAt"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            try:
                self.store.save()
            except Exception:
                found.clear()
                found.update(previous)
                raise
        return {"ok": True, "status": "confirmed_distinct", "id": wanted}


    def report_deposit(self, commodity: str, rigs: int, notes: str, signal: int = 0) -> dict[str, Any]:
        commodity = commodity.strip()
        if not commodity:
            raise ValueError("commodity_required")
        if not 0 <= int(rigs) <= 100:
            raise ValueError("invalid_rig_count")
        state = self.mining_capture_state()
        point = local_mining_point(state)
        scope = point["scope"]
        chosen_signal = self.mining_capture_signal(state,signal)
        if chosen_signal < 1 or chosen_signal > 999:
            raise ValueError("signal_required")
        if not 1 <= int(rigs) <= 7:
            raise ValueError("invalid_rig_count")
        sync_context=self._personal_mining_context() if hasattr(self,"personal_mining_wake") else None
        with self.store.lock:
            rows = self.store.data.setdefault("localMiningDeposits", [])
            old_counter = self.store.data.get("nextLocalMiningId")
            saved = {
                "id": self._next_local_mining_id_locked(),
                "scopeKey": scope["key"],
                "systemName": scope["systemName"],
                "systemAddress": scope["systemAddress"],
                "body": scope["bodyName"],
                "signal": chosen_signal,
                "latitude": point["latitude"],
                "longitude": point["longitude"],
                "planetRadius": point["planetRadius"],
                "commodity": commodity[:90],
                "rigs": int(rigs),
                "notes": notes.strip()[:1600],
                "storage": "local_only",
                "needsReview": False,
                "reportedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            }
            nearest = self._nearest_local_mining_deposit(saved, rows)
            # Apply the same 300 m screening radius as the shared archive.
            # Always retain the new report, and compare the unrounded distance.
            duplicate = bool(nearest and nearest["distanceM"] <= DEPOSIT_DUPLICATE_METERS)
            saved["needsReview"] = duplicate
            # Only newly reported deposits are automatically submitted.
            # Existing local-only rows retain their prior sharing choice.
            commander = state.get("commander")
            if isinstance(commander, str) and commander.strip():
                saved["personalMiningCommander"]=commander
                if self.store.data.get("miningAutoShare",True) is True:
                    saved.update(archiveSyncState="queued", archiveCommander=commander)
            rows.append(saved)
            old_sync=self.store.data.get("personalMiningSync")
            if sync_context and sync_context[0]==state.get("sessionId") and sync_context[1]==commander:
                self.store.stage_personal_mining("deposits",saved,commander)
            try:
                self.store.save()
            except (OSError,ValueError,TypeError,OverflowError):
                rows.remove(saved)
                if old_counter is None: self.store.data.pop("nextLocalMiningId",None)
                else: self.store.data["nextLocalMiningId"]=old_counter
                if old_sync is None: self.store.data.pop("personalMiningSync",None)
                else: self.store.data["personalMiningSync"]=old_sync
                raise
        if hasattr(self,"personal_mining_wake"): self.personal_mining_wake.set()
        self._select_mining(signal=chosen_signal, site_id=int(saved["id"]),state=state)
        return {
            "ok": True, "status": "archive_queued" if saved.get("archiveSyncState") else "duplicate_review_local" if duplicate else "saved_local",
            "site": saved, "duplicate": duplicate, "nearestMatch": nearest,
            "latitude": saved["latitude"],
            "longitude": saved["longitude"], "signal": chosen_signal,
            "storage": "local_only", "message": "Saved on this PC; archive submission queued." if saved.get("archiveSyncState") else "Saved personally; not queued for squad sharing.",
        }

    def mining_commodity_choices(self, *, display_reader=None) -> tuple[list[str], list[str]]:
        state = display_reader() if display_reader else self.scout_state()
        if "surfaceDisplay" in state:
            state={**state,"status":state["surfaceDisplay"]}
        system = state.get("system") or {}
        system_name = str(system.get("name") or "").strip().casefold()
        body = short_body_name(state).casefold()

        with self.mining_lock:
            known_all = {
                str(row.get("commodity") or "").strip()
                for row in self.mining_sites
                if str(row.get("commodity") or "").strip()
            }
            body_known = {
                str(row.get("commodity") or "").strip()
                for row in self.mining_sites
                if str(row.get("commodity") or "").strip()
                and system_name
                and body
                and str(row.get("systemName") or TEN16_SYSTEM).strip().casefold() == system_name
                and str(row.get("body") or "").strip().casefold() == body
            }

        with self.store.lock:
            local_commodities = {
                str(row.get("commodity") or "").strip()
                for row in self.store.data.get("localMiningDeposits", [])
                if isinstance(row, dict) and str(row.get("commodity") or "").strip()
            }
        # Current-body local sites come from the same scoped row selector.
        # Read again rather than hold the earlier body observation.
        current_sites = self.sites_for_current_body(display_reader()) if display_reader else self.sites_for_current_body()
        local_body = {
            str(row.get("commodity") or "").strip()
            for row in current_sites
            if row.get("storage") == "local_only" and row.get("commodity")
        }
        all_choices = sorted(
            set(SURFACE_MINING_COMMODITIES) | known_all | local_commodities,
            key=str.casefold,
        )
        body_known.update(local_body)
        current_body = sorted(body_known, key=str.casefold)
        return current_body, all_choices

    def _arrival_for_controller(self) -> dict[str, Any] | None:
        with self.lock:
            cue = dict(self.navigation_arrival or {})
        if not cue or time.monotonic() - float(cue.get("atMonotonic") or 0) > 9:
            return None
        return {k: v for k, v in cue.items() if k != "atMonotonic"}

    def material_inventory(self):
        # Demand-only private inventory: no additional data in the fast
        # overlay/state transport, no external provider, no write authority.
        def scope():
            with self.lock:
                sc=self.snapshot.data
                if (not self.snapshot.connected or not isinstance(sc,dict)
                        or sc.get("source")!="standalone-scout-hud-compatibility"
                        or "materialInventory" not in (sc.get("supportedCapabilities") or [])
                        or not isinstance(sc.get("sessionId"),str) or not sc.get("commander")):
                    return None
                return sc["sessionId"],sc["commander"]
        expected=scope()
        if expected is None:return {"ok":False,"error":"material_inventory_unavailable"}
        try:
            with urllib.request.urlopen(SCOUT_MATERIALS_URL,timeout=1.0) as response:
                raw=response.read(128*1024+1)
            if len(raw)>128*1024:return {"ok":False,"error":"material_inventory_unavailable"}
            result=json.loads(raw)
            if (not isinstance(result,dict) or result.get("ok") is not True
                    or result.get("sessionId")!=expected[0] or scope()!=expected
                    or not isinstance(result.get("inventory"),dict)):
                return {"ok":False,"error":"material_inventory_unavailable"}
            return {"ok":True,"sessionId":expected[0],"inventory":result["inventory"]}
        except (OSError,ValueError,TypeError,RecursionError):
            return {"ok":False,"error":"material_inventory_unavailable"}

    def odyssey_inventory(self):
        # Demand-only private inventory: no additional data in the fast
        # overlay/state transport, no external provider, no write authority.
        def scope():
            with self.lock:
                sc=self.snapshot.data
                if (not self.snapshot.connected or not isinstance(sc,dict)
                        or sc.get("source")!="standalone-scout-hud-compatibility"
                        or "odysseyInventory" not in (sc.get("supportedCapabilities") or [])
                        or not isinstance(sc.get("sessionId"),str) or not sc.get("commander")):
                    return None
                return sc["sessionId"],sc["commander"]
        expected=scope()
        if expected is None:return {"ok":False,"error":"odyssey_inventory_unavailable"}
        try:
            with urllib.request.urlopen(SCOUT_ODYSSEY_URL,timeout=1.0) as response:
                raw=response.read(256*1024+1)
            if len(raw)>256*1024:return {"ok":False,"error":"odyssey_inventory_unavailable"}
            result=json.loads(raw)
            if (not isinstance(result,dict) or result.get("ok") is not True
                    or result.get("sessionId")!=expected[0] or scope()!=expected
                    or not isinstance(result.get("inventory"),dict)):
                return {"ok":False,"error":"odyssey_inventory_unavailable"}
            return {"ok":True,"sessionId":expected[0],"inventory":result["inventory"]}
        except (OSError,ValueError,TypeError,RecursionError):
            return {"ok":False,"error":"odyssey_inventory_unavailable"}

    def personal_bookmark_control(self, body, *, squad=False):
        """Only an explicit paired Controller request reaches Scout's library."""
        failure={"ok":False,"error":"squad_bookmarks_unavailable" if squad else "bookmarks_unavailable"}
        capability="squadBookmarksV1" if squad else "personalBookmarksV1"
        def scope():
            with self.lock:
                sc=self.snapshot.data
                stamp=getattr(self,"last_scout_success_monotonic",None)
                token=sc.get("personalBookmarkScope") if isinstance(sc,dict) else None
                if (not self.snapshot.connected or type(stamp) not in (int,float)
                        or not 0<=time.monotonic()-stamp<=5 or not isinstance(sc,dict)
                        or sc.get("source")!="standalone-scout-hud-compatibility"
                        or capability not in (sc.get("supportedCapabilities") or [])
                        or not isinstance(token,str) or not re.fullmatch(r"[0-9a-f]{32}",token)
                        or not sc.get("commander") or not sc.get("sessionId")):
                    return None
                return sc["sessionId"],sc["commander"],token
        expected=scope()
        if expected is None or not isinstance(body,dict) or body.get("scope")!=expected[2]:
            return failure
        try:
            raw=json.dumps(body,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
            if len(raw)>16384:return {"ok":False,"error":"bookmark_request_rejected"}
            request=urllib.request.Request(SCOUT_SQUAD_BOOKMARK_URL if squad else SCOUT_BOOKMARK_URL,data=raw,headers={
                "Content-Type":"application/json","Accept":"application/json",
                ("X-Mongrel-HUD-Squad-Bookmarks" if squad else "X-Mongrel-HUD-Bookmarks"):"1"},method="POST")
            with urllib.request.urlopen(request,timeout=24.0 if squad else 2.0) as response:
                limit=(256 if squad else 128)*1024
                raw=response.read(limit+1)
            if len(raw)>limit or scope()!=expected:return failure
            result=json.loads(raw)
            if not isinstance(result,dict):return failure
            if result.get("ok") is True and result.get("scope")==expected[2]:return result
            errors=("bookmark_changed","bookmark_duplicate","squad_bookmarks_busy","squad_bookmarks_refresh_required",
                    "squad_membership_required","squad_token_required","squad_request_rejected","location_exists","capacity",
                    "stale_revision","invalid_request") if squad else ("bookmark_request_rejected","bookmark_changed",
                    "bookmark_library_unavailable","bookmark_duplicate","bookmark_library_full")
            if result.get("error") in errors:
                return {"ok":False,"error":result["error"]}
            return failure
        except (OSError,ValueError,TypeError,RecursionError):
            return failure

    def engineering_trip(self):
        # Local, demand-only read, never included in fast controller state.
        def scope():
            with self.lock:
                sc=self.snapshot.data
                if (not self.snapshot.connected or not isinstance(sc,dict)
                        or sc.get("source")!="standalone-scout-hud-compatibility"
                        or "engineeringTrip" not in (sc.get("supportedCapabilities") or [])
                        or not isinstance(sc.get("sessionId"),str) or not sc.get("commander")):
                    return None
                return sc["sessionId"],sc["commander"]
        expected=scope()
        failure={"ok":False,"error":"engineering_trip_unavailable"}
        if expected is None:return failure
        try:
            with urllib.request.urlopen(SCOUT_ENGINEERING_TRIP_URL,timeout=1.0) as response:
                raw=response.read(32*1024+1)
            if len(raw)>32*1024:return failure
            result=json.loads(raw)
            if (not isinstance(result,dict) or result.get("ok") is not True
                    or result.get("sessionId")!=expected[0] or scope()!=expected
                    or not isinstance(result.get("trip"),dict)):
                return failure
            return {"ok":True,"sessionId":expected[0],"trip":result["trip"]}
        except (OSError,ValueError,TypeError,RecursionError):
            return failure

    def data_display(self, force=False, target=False):
        # Only the paired Data Display tab calls this. Never query Spansh
        # from the regular 1-second controller state polling endpoint.
        scout = self.scout_state()
        system = scout.get("system") or {}
        name = display_text(system.get("name"))
        address = str(system.get("address") or "")
        if target:
            destination = (scout.get("status") or {}).get("destination") or {}
            target_address = str(destination.get("systemAddress") or "")
            name = display_text(destination.get("name"))
            if not address or not target_address or target_address == address:
                return {"ok": True, "status": "waiting", "address": target_address, "data": None}
            address = target_address
        with self.lock:
            connected = self.snapshot.connected
        if not connected or not name or not address.isascii() or not address.isdecimal() or len(address)>20 or int(address)==0:
            return {"ok": True, "status": "waiting", "address": address, "data": None}
        with self.data_display_lock:
            now = time.monotonic()
            key = (address, name.casefold())
            record = self.data_display_cache.get(key)
            if record and now-record["attempt"] < (30 if force else 300):
                return project_display_bgs(record["response"],scout,name,address,target)
            response = {"ok":True, "status":"available", "address":address, "name":name, "source":"Spansh", "data":None}
            compatible = intelligence_compatible(scout,(1,14,18))
            previous = record["response"] if record else {}
            if previous.get("status")=="local":
                previous={}
            spansh_ok = False
            try:
                response["data"] = fetch_display_system(name, address)
                response["fetchedAt"] = time.time()
                spansh_ok = True
            except (OSError, ValueError, RuntimeError) as exc:
                note_provider("Spansh", exc)
                if compatible and not previous.get("data"):
                    previous = stored_directory(address, name, scout)
                response.update(status="stale" if previous.get("data") else "unavailable",
                                data=previous.get("data"), fetchedAt=previous.get("fetchedAt"),
                                error="Community system lookup failed")
                if response.get("data"):
                    response["source"]=response["data"].get("source") or "Spansh"
            # Retain the latest known dated BGS values across provider failures or regressions.
            if spansh_ok and previous.get("data"):
                response["data"]=merge_display_bgs(response["data"],previous["data"])
            vault,vault_status=cached_display_vault(self,name,address)
            if vault:
                if response["data"]:
                    response["data"]=merge_display_bgs(response["data"],vault)
                else:
                    response.update(status="available" if vault_status=="available" else "stale",
                                    source="EliteHub Vault",data=vault,fetchedAt=vault.get("retrievedAt"))
            if vault_status!="waiting":
                response["bgsCrosscheck"]=vault_status
            # Save only a successful, full community directory, never local observations.
            if spansh_ok and compatible:
                intelligence_for(scout,"remember",response)
            self.data_display_cache[key] = {"attempt":time.monotonic(), "response":response}
            while len(self.data_display_cache)>12:
                self.data_display_cache.pop(next(iter(self.data_display_cache)))
            return project_display_bgs(response,scout,name,address,target)

    def _controller_voice_fields(self, observation: dict[str, Any]) -> dict[str, Any]:
        # Controller response only: observation is already detached under the
        # Scout lock. Resolve the carrier and choices once from that observation.
        # Commands and PA events omit these parameters and still resolve live state.
        current = self.carrier_voice_context(observation=observation)
        options = self._voice_profile_options(observation=observation, current=current)
        voice = self.voice_settings_snapshot(observation=observation, current=current)
        profiles = {
            row["key"]: self.voice_settings_snapshot(row["key"], observation=observation, current=current)
            for row in options
        }
        with self.store.lock:
            local_keys = list((self.store.data.get("voiceProfiles") or {}).keys())
        return {
            "voice": voice,
            "voiceProfileOptions": options,
            "voiceProfiles": profiles,
            # Keep returned carrier fields detached from the response's Scout
            # section as well; copy only the narrow carrier records, not Scout.
            "carrierVoiceContext": json.loads(json.dumps({**current, "key": self._carrier_voice_profile_key(current)})),
            "localVoiceProfileKeys": local_keys,
            "carrierProfiles": json.loads(json.dumps(self._carrier_profiles_for_voice(observation=observation))),
        }

    def coordinate_navigation_view_locked(self, *, include_saved=False):
        nav = getattr(self, "coordinate_navigation", None)
        if nav is None:
            return {"context": None, "body": None, "target": None, "guidance": None}
        stamp = getattr(self, "last_scout_success_monotonic", None)
        age = time.monotonic()-stamp if type(stamp) in (int, float) else None
        return nav.view(self.snapshot.data, self.snapshot.connected, age, time.time(), include_saved=include_saved)

    def coordinate_navigation_control(self, body):
        with self.lock:
            stamp = getattr(self, "last_scout_success_monotonic", None)
            age = time.monotonic()-stamp if type(stamp) in (int, float) else None
            return self.coordinate_navigation.control(body, self.snapshot.data, self.snapshot.connected, age, time.time())

    def surface_local_request(self, request):
        """Same-account Scout mailbox; never a second destination authority."""
        with self.lock:
            stamp=getattr(self,"last_scout_success_monotonic",None)
            age=time.monotonic()-stamp if type(stamp) in (int,float) else None
            state,connected,now=self.snapshot.data,self.snapshot.connected,time.time()
            owner=_surface_owner_context(state,connected,age)
            if not isinstance(request,dict) or not owner or request.get("ownerContext")!=owner:
                return {"ok":False,"error":"surface_commander_or_session_changed"}
            action=request.get("action")
            if action=="view" and set(request)=={"action","ownerContext"}:
                return {"ok":True,"view":self.coordinate_navigation.view(state,connected,age,now,include_saved=True)}
            if action not in ("set","clear","save","select","update","delete","refresh"):
                return {"ok":False,"error":"invalid_surface_target_request"}
            if action=="clear" and set(request)!={"action","ownerContext","targetId"}:
                return {"ok":False,"error":"invalid_surface_target_request"}
            body={k:v for k,v in request.items() if k!="ownerContext"} if action=="set" else request
            try:
                result=self.coordinate_navigation.control(body,state,connected,age,now)
            except ValueError as exc:
                return {"ok":False,"error":str(exc)}
            return {**result,"view":self.coordinate_navigation.view(state,connected,age,now,include_saved=True)}

    def controller_state(self) -> dict[str, Any]:
        with self.lock:
            state = self.scout_state()
            connected = self.snapshot.connected
            self.controller_revision += 1
            revision = self.controller_revision
            generation = self.controller_generation
            poll_counts = dict(getattr(self,"_scout_poll_counts",{}))
            budget = self._route_freshness_budget_ms(state)
            route_fresh = budget > 0
            copy_context = _route_copy_context(state) if self._route_manual_copy_allowed(state) else None
            copy_allowed = copy_context is not None
            sampled = time.monotonic()
            # A local accepted pickup has no dependency on siteFeed or a plotted route.
            # Lease from the last actual Scout read, never from a Controller refresh.
            pickup_budget = 0
            pickup = state.get("logisticsPickup")
            last = getattr(self, "last_scout_success_monotonic", None)
            if (connected and state.get("source") == "standalone-scout-hud-compatibility"
                    and isinstance(pickup, dict) and pickup.get("version") == 1
                    and "logisticsPickupV1" in (state.get("supportedCapabilities") or [])
                    and type(last) in (int, float) and 0 <= sampled-last < 5):
                copied = display_service_time(pickup.get("copiedAt"))
                if copied is not None:
                    age = (datetime.now(timezone.utc)-copied).total_seconds()
                    if -300 <= age < 86400:
                        pickup_budget = int(min(5-(sampled-last), 86400-age)*1000)
            if not pickup_budget:
                state.pop("logisticsPickup", None)
            coordinate_navigation = self.coordinate_navigation_view_locked(include_saved=True)
        state = self._controller_navigation_state(state, route_fresh)
        if "journalSystem" in state:
            state["journalSystem"] = hud_journal_system(state)
        with self.store.lock:
            profile = self.store.data.get("profile", "combat")
        current_body_commodities, mining_commodities = self.mining_commodity_choices(
            display_reader=self._controller_mining_display_state)
        capture=state.get("surfaceMining") if "surfaceMining" in state else state.get("status")
        try:
            scope=local_mining_point({**state,"status":capture})["scope"] if connected else None
            if "surfaceMining" in state and (not isinstance(capture,dict) or capture.get("hasLatLong") is not True
                    or str(capture.get("systemAddress") or "")!=str((scope or {}).get("systemAddress") or "")):
                scope=None
        except ValueError:
            scope=None
        return {
            "ok": True,
            "version": APP_VERSION,
            "controllerGeneration": generation,
            "controllerRevision": revision,
            "connected": connected,
            "scoutEventStatus": getattr(self,"scout_event_status","Waiting for event queue"),
            "scoutPollDiagnostics": poll_counts,
            "profile": profile,
            "scout": state,
            "routeObservationFresh": route_fresh,
            "routeCopyAllowed": copy_allowed,
            "routeCopyContext": copy_context,
            "pickupFreshnessMs": max(0, int(pickup_budget - (time.monotonic()-sampled)*1000)),
            "routeFreshnessMs": max(0, int(budget - (time.monotonic()-sampled)*1000)),
            "ownShipDisplay": self.controller_ship_display(state),
            "navigationArrival": self._arrival_for_controller(),
            "coordinateNavigation": coordinate_navigation,
            "carrierJourney": self.carrier_journey_snapshot(),
            "carrierLive": self.carrier_live_snapshot(self._scout_display_fields("ownerCarrier")),
            "sites": self.sites_for_current_body(self._controller_mining_display_state()),
            "miningLocations": self.mining_locations_for_current_body(
                display_reader=self._controller_mining_display_state),
            "activeLocationSignal": self.active_location_signal(),
            "activeCenter": self.active_center(),
            "activeSite": self.active_site(),
            "locationNav": self.location_nav(),
            "depositNav": self.deposit_nav(),
            "surfaceNav": self.surface_nav(),
            "miningStatus": self.mining_status_snapshot(),
            "miningPublish": self.mining_publish_status(),
            "miningAutoShare": self.store.data.get("miningAutoShare",True) is True,
            "miningRecovery": self.store.mining_recovery_status() if hasattr(self.store, "mining_recovery_status") else None,
            "personalMiningSync": self.personal_mining_sync_status() if hasattr(self.store,"personal_mining_status") else None,
            "miningBrowserNavigation": self.mining_browser_navigation_status(),
            "miningStorage": (
                "surface_identity_unavailable" if scope is None
                else "local_only"
            ),
            "miningCommoditiesCurrentBody": current_body_commodities,
            "miningCommodities": mining_commodities,
            "bounty": self.bounty_ledger(self._scout_display_fields("commander", "system", "journalSystem")),
            "layout": self.layout_snapshot(),
            "notes": self.notes_text(),
            "missionSystem": self.mission_system_filter(),
            "tradeRouteSelection": self.trade_route_selection(),
            "discoveryLogLimit": self.discovery_log_limit(),
            "targetDirectorSettings": self.target_director_settings(),
            "miningCompassMode": self.mining_compass_mode(),
            **self._controller_voice_fields(state),
            "voiceStatus": self.voice_status_snapshot(),
            "voiceCatalog": self.voice_catalog_snapshot(),
            "voicePack": self.voice_pack_status_snapshot(),
            "siteFeed": state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else None,
            "siteFeedStatus": state.get("siteFeedStatus") if isinstance(state.get("siteFeedStatus"), dict) else None,
            "renderErrors": [
                {"panel": panel_id, "errorType": str(info.get("renderErrorType"))}
                for panel_id, info in self.panel_windows.copy().items()
                if panel_id in PANEL_IDS and isinstance(info.get("renderErrorType"), str)
                and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", info["renderErrorType"])
                and "mscout_" not in info["renderErrorType"]
            ],
            "targetScan": self.scan_status_snapshot(),
            "targetIntel": self.target_intel(state.get("target") if isinstance(state.get("target"), dict) else None),
            "recentTargets": self.recent_target_snapshot(),
        }

    @staticmethod
    def module_category(name: str) -> str:
        exact = TACTICAL_MODULES.get(str(name or ""))
        if exact:
            return exact
        matched = match_module_name(name)
        return TACTICAL_MODULES.get(matched or "", "core")

    def module_groups(self, target: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
        groups = {"offense": [], "defense": [], "special": []}
        modules = target.get("modules") or {}
        if not isinstance(modules, dict):
            return groups
        counts: dict[str, Counter] = {key: Counter() for key in groups}
        order: dict[str, list[str]] = {key: [] for key in groups}
        for module in modules.values():
            if not isinstance(module, dict):
                continue
            raw_name = str(module.get("name") or "")
            matched = match_module_name(raw_name) or raw_name
            category = self.module_category(matched)
            if category not in groups:
                continue
            canonical = "Heatsink Launcher" if matched == "Heat Sink Launcher" else matched
            if counts[category][canonical] == 0:
                order[category].append(canonical)
            counts[category][canonical] += 1
        for category in groups:
            groups[category] = [{"name": name, "count": counts[category][name]} for name in order[category]]
        return groups

    def tactical_groups_for_target(self, target: dict[str, Any] | None = None) -> dict[str, list[dict[str, Any]]]:
        current = target if isinstance(target, dict) else (self.scout_state().get("target") or {})
        key = self.target_identity(current if isinstance(current, dict) else {})
        scan = self.scan_status_snapshot()
        scan_groups = scan.get("groups") if isinstance(scan.get("groups"), dict) else {}
        if (
            scan.get("active")
            and key
            and str(scan.get("targetKey") or "") == key
            and scan.get("scope")==self._scan_target_scope()
            and any(scan_groups.get(category) for category in ("offense", "defense", "special"))
        ):
            return {
                "offense": list(scan_groups.get("offense") or []),
                "defense": list(scan_groups.get("defense") or []),
                "special": list(scan_groups.get("special") or []),
            }
        intel = self.target_intel(current)
        if isinstance(intel, dict) and isinstance(intel.get("groups"), dict):
            return {
                "offense": list(intel["groups"].get("offense") or []),
                "defense": list(intel["groups"].get("defense") or []),
                "special": list(intel["groups"].get("special") or []),
            }
        return self.module_groups(current if isinstance(current, dict) else {})

    @staticmethod
    def tactical_lines(groups: dict[str, list[dict[str, Any]]]) -> list[str]:
        lines: list[str] = []
        for key, title in (("offense", "OFFENSE"), ("defense", "DEFENSE"), ("special", "SPECIAL")):
            rows = groups.get(key) or []
            if not rows:
                continue
            if lines:
                lines.append("")
            lines.append(title)
            for row in rows:
                name = str(row.get("name") or "Module")
                count = max(1, int(row.get("count") or 1))
                lines.append(name + (f" ×{count}" if count > 1 else ""))
        return lines

    def own_ship_display(self, state):
        """Presentation only; never feed retained telemetry into route controls."""
        own, status = dict(state.get("ship") or {}), dict(state.get("status") or {})
        if state.get("source") != "standalone-scout-hud-compatibility" or "shipDisplay" not in state:
            return own, status, ""
        with self.lock:
            connected = self.snapshot.connected
        display = state.get("shipDisplay")
        def unavailable():
            for key in ("fuelMain", "fuelReserve", "cargo", "pips", "massLocked", "silentRunning", "lowFuel", "overheating"):
                status.pop(key, None)
            for key in ("shieldsUp", "currentMass", "currentJumpRange"):
                own.pop(key, None)
            return own, status, "TELEMETRY UNAVAILABLE"
        if not connected or not isinstance(display, dict):
            return unavailable()
        try:
            when = datetime.fromisoformat(display["timestamp"].replace("Z", "+00:00"))
            age = (datetime.now(timezone.utc) - when).total_seconds()
        except (KeyError, ValueError, TypeError, AttributeError):
            return unavailable()
        if age<0:
            return unavailable()
        retained = display.get("retainedShip")
        if display.get("lastObserved") is True and isinstance(retained,dict) and retained.get("type"):
            # The assumed mothership is only a presentation. In particular
            # do not show the Rhino's name, fuel tank or hull as its ship's.
            for key in ("name","type","cargoCapacity","fuelCapacity","fuelReserveCapacity","maxJumpRange","hullHealth"):
                own.pop(key,None)
                if key in retained:own[key]=retained[key]
        for key in ("fuelMain", "fuelReserve", "cargo", "pips", "cargoPartial"):
            if key in display:
                status[key] = display[key]
        for key in ("shieldsUp", "currentMass", "currentJumpRange"):
            if key in display:
                own[key] = display[key]
        if display.get("mothership") is True:
            # Never borrow the active SRV dashboard for the mothership.
            for key in ("fuelMain","fuelReserve","cargo","pips"):
                if key not in display: status.pop(key,None)
            for key in ("shieldsUp","currentMass","currentJumpRange"):
                if key not in display: own.pop(key,None)
        if age > 30 or display.get("lastObserved") is True:
            for key in ("massLocked", "silentRunning", "lowFuel", "overheating"):
                status.pop(key, None)
            return own, status, "MOTHERSHIP" if display.get("mothership") is True else "LAST OBSERVED"
        return own, status, ""

    def controller_ship_display(self, state):
        """Detached presentation only: never overwrite the raw Scout payload."""
        own,status,note=self.own_ship_display(state)
        return {"observationNote":note,"ship":{key:own.get(key) for key in ("name","type","shieldsUp","hullHealth","currentJumpRange","maxJumpRange","currentMass")},
                "status":{key:status.get(key) for key in ("fuelMain","fuelReserve","cargo","pips","cargoPartial")}}

    def combat_panel_texts(self) -> dict[str, str]:
        state = self.scout_state()
        own, status, observation_note = self.own_ship_display(state)
        target = state.get("target") or {}
        ledger = self.bounty_ledger()

        shields = own.get("shieldsUp")
        own_shield = "UP" if shields is True else "DOWN" if shields is False else "—"
        own_hull = own.get("hullHealth")
        hull_text = f"{own_hull:.0f}%" if isinstance(own_hull, (int, float)) else "—"
        ship_name = str(own.get("name") or display_game_label("ship",own.get("type")) or "YOUR SHIP").strip()
        current_jump = own.get("currentJumpRange")
        current_jump_text = _instrument_value(current_jump, "LY", 2)
        unladen_jump = own.get("maxJumpRange")
        unladen_jump_text = _instrument_value(unladen_jump, "LY", 2)
        fuel_main = status.get("fuelMain")
        fuel_reserve = status.get("fuelReserve")
        fuel_text = _instrument_fuel(fuel_main, fuel_reserve)
        cargo = status.get("cargo")
        cargo_text = _instrument_value(cargo, "t", 0)
        current_mass = own.get("currentMass")
        mass_text = _instrument_value(current_mass, "t", 1)
        pips = status.get("pips")
        pip_text = "—"
        if isinstance(pips, list) and len(pips) >= 3:
            pip_text = f"SYS {pips[0]:.1f}  ENG {pips[1]:.1f}  WEP {pips[2]:.1f}"
        own_lines = [
            ship_name.upper(),
            f"SHIELDS {own_shield:<4}   HULL {hull_text:>4}",
            f"CURRENT JUMP {current_jump_text}",
            f"UNLADEN {unladen_jump_text}   FUEL {fuel_text}",
            f"CARGO {cargo_text}   MASS {mass_text}",
            pip_text,
        ]
        warnings = []
        for key, label in (("massLocked", "MASS LOCK"), ("silentRunning", "SILENT"), ("lowFuel", "LOW FUEL"), ("overheating", "OVERHEAT")):
            if status.get(key):
                warnings.append(label)
        if observation_note:
            own_lines.append(observation_note)
        if warnings:
            own_lines.append(" · ".join(warnings))

        bounty_text = "\n".join([
            "BOUNTIES",
            f"UNCLAIMED  {ledger['unclaimed']:>12,} CR",
            f"THIS RUN   {ledger['runEarned']:>12,} CR",
            f"KILLS      {ledger['runKills']:>12}",
            f"LAST       {ledger['last']:>12,} CR",
        ])

        if target:
            name = str(target.get("pilotName") or display_game_label("ship",target.get("ship")) or "TARGET")
            target_ship = str(display_game_label("ship",target.get("ship")) or "")
            target_lines = ["TARGET", f"{name}  {target_ship}".strip()]
            legal = str(target.get("legalStatus") or "").upper()
            bounty = target.get("bounty")
            legal_line = legal
            if isinstance(bounty, int) and bounty > 0:
                legal_line = (legal_line + "   " if legal_line else "") + f"{bounty:,} CR"
            if legal_line:
                target_lines.append(legal_line)
            target_lines.extend(target_legal_lines(target))
            subsystem = target.get("subsystem") or {}
            if subsystem.get("name"):
                target_lines += ["", f"SELECTED  {str(subsystem['name'])}"]
            target_text = "\n".join(target_lines)
        else:
            target_text = "TARGET\nNO TARGET"

        groups = self.tactical_groups_for_target(target)
        subsystem_lines = ["TARGET LOADOUT"]
        tactical = self.tactical_lines(groups)
        if tactical:
            subsystem_lines.extend(tactical)
        else:
            subsystem_lines.append("No tactical loadout captured.")

        return {
            "own": "\n".join(own_lines),
            "target": target_text,
            "subsystems": "\n".join(subsystem_lines),
            "bounties": bounty_text,
        }

    def combat_lines(self) -> list[str]:
        state = self.scout_state()
        own, status, observation_note = self.own_ship_display(state)
        target = state.get("target") or {}
        ledger = self.bounty_ledger()
        shields = own.get("shieldsUp")
        own_shield = "UP" if shields is True else "DOWN" if shields is False else "—"
        own_hull = own.get("hullHealth")
        hull_text = f"{own_hull:.0f}%" if isinstance(own_hull, (int, float)) else "—"
        ship_name = str(own.get("name") or display_game_label("ship",own.get("type")) or "YOUR SHIP").strip()
        current_jump = own.get("currentJumpRange")
        current_jump_text = _instrument_value(current_jump, "LY", 2)
        unladen_jump = own.get("maxJumpRange")
        unladen_jump_text = _instrument_value(unladen_jump, "LY", 2)
        fuel_main = status.get("fuelMain")
        fuel_reserve = status.get("fuelReserve")
        fuel_text = _instrument_fuel(fuel_main, fuel_reserve)
        cargo = status.get("cargo")
        cargo_text = _instrument_value(cargo, "t", 0)
        current_mass = own.get("currentMass")
        mass_text = _instrument_value(current_mass, "t", 1)
        pips = status.get("pips")
        pip_text = "—"
        if isinstance(pips, list) and len(pips) >= 3:
            pip_text = f"SYS {pips[0]:.1f}  ENG {pips[1]:.1f}  WEP {pips[2]:.1f}"
        lines = ["COMBAT", f"{ship_name.upper()}   CURRENT {current_jump_text}   UNLADEN {unladen_jump_text}", f"FUEL {fuel_text}   CARGO {cargo_text}   MASS {mass_text}", f"SHIELDS {own_shield:<4}   HULL {hull_text:>4}   PIPS {pip_text}"]
        warnings = []
        for key, label in (("massLocked", "MASS LOCK"), ("silentRunning", "SILENT"), ("lowFuel", "LOW FUEL"), ("overheating", "OVERHEAT")):
            if status.get(key):
                warnings.append(label)
        if observation_note:
            lines.append(observation_note)
        if warnings:
            lines.append("STATUS   " + " · ".join(warnings))
        lines += ["", f"BOUNTIES   UNCLAIMED {ledger['unclaimed']:,} CR   THIS RUN {ledger['runEarned']:,} CR   KILLS {ledger['runKills']}   LAST {ledger['last']:,} CR"]
        if not target:
            return lines + ["", "NO TARGET"]
        name = str(target.get("pilotName") or display_game_label("ship",target.get("ship")) or "TARGET")
        target_ship = str(display_game_label("ship",target.get("ship")) or "")
        legal = str(target.get("legalStatus") or "").upper()
        bounty = target.get("bounty")
        target_bits = [f"{name}  {target_ship}".strip()]
        if legal:
            target_bits.append(legal)
        if isinstance(bounty, int) and bounty > 0:
            target_bits.append(f"{bounty:,} CR")
        lines += ["", "TARGET   " + "   ".join(target_bits)]
        lines.extend(target_legal_lines(target))
        subsystem = target.get("subsystem") or {}
        if subsystem.get("name"):
            lines.append(f"SELECTED  {str(subsystem['name'])}")
        groups = self.tactical_groups_for_target(target)
        tactical = self.tactical_lines(groups)
        if tactical:
            lines += ["", "TARGET LOADOUT", *tactical]
        return lines

    def surface_lines(self) -> list[str]:
        state = self.scout_state()
        if "surfaceDisplay" in state:
            state={**state,"status":state["surfaceDisplay"]}
        status = state.get("status") or {}
        system = state.get("system") or {}
        lines = ["SURFACE MINING", str(system.get("name") or "—"), str(status.get("bodyName") or "—")]
        nav = self.surface_nav()
        if nav:
            # Navigation targets were generalized from the legacy "site" field
            # to "target" when location centers were added. Accept both shapes
            # so the shared text renderer cannot blank unrelated panels such as
            # Bounties and Notes while a surface target is active.
            site = nav.get("target") if isinstance(nav.get("target"), dict) else nav.get("site")
            site = site if isinstance(site, dict) else {}
            label = f"SIGNAL #{site.get('signal')}" if site.get("signal") else "ACTIVE SURFACE TARGET"
            if site.get("commodity"):
                label += f" · {site['commodity']}"
            lines += ["", label, f"{format_distance(nav['distance'])}   {nav['bearing']:.0f}°   {relative_text(nav.get('relative'))}"]
        else:
            lines += ["", "NO ACTIVE SITE ON THIS BODY"]
        lat, lon = status.get("latitude"), status.get("longitude")
        if lat is not None and lon is not None:
            lines += ["", f"{float(lat):.6f}, {float(lon):.6f}"]
        return lines

    @staticmethod
    def compact_credits(value: Any) -> str:
        if type(value) not in (int, float) or abs(value) > 9007199254740991 or not math.isfinite(value):
            return ""
        amount = abs(value)
        sign = "-" if value < 0 else ""
        if amount >= 1_000_000_000:
            return f"{sign}{amount / 1_000_000_000:.1f}B"
        if amount >= 1_000_000:
            return f"{sign}{amount / 1_000_000:.1f}M"
        if amount >= 1_000:
            return f"{sign}{amount / 1_000:.0f}K"
        return f"{sign}{amount:.0f}"

    def trade_profit_text(self, route: dict) -> str:
        for key, unit in (("loopProfit", "CR/LOOP"), ("profitPerTon", "CR/T")):
            amount = self.compact_credits(route.get(key))
            if amount:
                return f"{amount} {unit}"
        return ""

    @staticmethod
    def clip_line(value: Any, length: int = 72) -> str:
        text = " ".join(str(value or "").split())
        return text if len(text) <= length else text[: max(1, length - 1)] + "…"

    def site_panel_texts(self,now=None) -> dict[str, str]:
        state = self.scout_state()
        feed = state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else {}
        feed_status = state.get("siteFeedStatus") if isinstance(state.get("siteFeedStatus"), dict) else {}
        if not feed:
            reason = str(feed_status.get("error") or "waiting").replace("_", " ").upper()
            waiting = f"SITE FEED\n{reason}"
            return {
                "mission": waiting,
                "trade": waiting,
                "scoutboard": waiting,
                "alerts": "LEADERSHIP ALERTS\nWAITING FOR SITE FEED",
            }

        mission = feed.get("mission") if isinstance(feed.get("mission"), dict) else {}
        location=state.get("system") if isinstance(state.get("system"),dict) else {}
        orders,total,_=mission_order_view(mission,context=location.get("name"))
        mission_lines = [
            "MISSION CONTROL",
            f"ORDERS {total if total is not None else '—'}   ATTENTION {int(mission.get('attentionCount') or 0)}",
        ]
        if not mission_read_current(feed,feed_status,now=now):mission_lines.append("STALE / UNVERIFIED")
        for row in orders[:5]:
            if not isinstance(row, dict):
                continue
            prefix = str(row.get("priority") or "").upper()
            label = f"{row.get('system') or 'Squad-wide'} · {row.get('task') or 'Operational task'}"
            mission_lines.append(self.clip_line((prefix + "  " if prefix else "") + label, 78))
            progress = row.get("progress") if isinstance(row.get("progress"), dict) else {}
            target_value = progress.get("target")
            current_value = progress.get("current")
            if mission_read_current(feed,feed_status,progress,now=now,cycle_end=row.get("workCycleEndsAt")) and isinstance(target_value, (int, float)) and isinstance(current_value, (int, float)):
                mission_lines.append(f"  {current_value:g} / {target_value:g} {progress.get('unit') or ''} · {float(progress.get('percent') or 0):.0f}%")
            elif target_value is not None:
                mission_lines.append("  PROGRESS UNVERIFIED")
        if hidden:=mission_hidden_label(total,len(orders),min(5,len(orders))):mission_lines.append(hidden)
        attention = mission.get("attention") if isinstance(mission.get("attention"), list) else []
        if attention:
            mission_lines.extend(["", "WATCH"])
            for row in attention[:4]:
                if not isinstance(row, dict):
                    continue
                influence = row.get("influence")
                inf = f" {float(influence):.1f}%" if isinstance(influence, (int, float)) else ""
                alerts = row.get("alerts") if isinstance(row.get("alerts"), list) else []
                detail = alerts[0] if alerts else row.get("objective") or ""
                mission_lines.append(self.clip_line(f"{row.get('system') or 'System'}{inf} · {detail}", 78))

        trade = feed.get("trade") if isinstance(feed.get("trade"), dict) else {}
        trade_lines = ["TRADER'S OUTPOST", f"ACTIVE {int(trade.get('activeCount') or 0)}"]
        routes = trade.get("routes") if isinstance(trade.get("routes"), list) else []
        for row in routes[:6]:
            if not isinstance(row, dict):
                continue
            state_text = str(row.get("state") or "").upper()
            profit_text = self.trade_profit_text(row)
            suffix = f" · {profit_text}" if profit_text else ""
            if state_text and state_text != "HEALTHY":
                suffix += f" · {state_text}"
            trade_lines.append(self.clip_line(f"{row.get('title') or 'Trade Route'}{suffix}", 78))

        scout = feed.get("scout") if isinstance(feed.get("scout"), dict) else {}
        summary = scout.get("summary") if isinstance(scout.get("summary"), dict) else {}
        scout_lines = [
            "SCOUT BOARD",
            f"AVAILABLE {int(summary.get('available') or 0)}   CLAIMED {int(summary.get('claimed') or 0)}   PRIORITY {int(summary.get('priority') or 0)}",
        ]
        jobs = scout.get("jobs") if isinstance(scout.get("jobs"), list) else []
        for row in jobs[:6]:
            if not isinstance(row, dict):
                continue
            reward = float(row.get("rewardMillions") or 0)
            status = str(row.get("status") or "").upper()
            line = f"{row.get('system') or 'System'} · {status}"
            if reward > 0:
                line += f" · {reward:g}M"
            if row.get("claimMine"):
                line += " · YOUR CLAIM"
            elif row.get("claimCommander"):
                line += f" · {row.get('claimCommander')}"
            scout_lines.append(self.clip_line(line, 78))

        alert_rows = [row for row in (feed.get("alerts") if isinstance(feed.get("alerts"), list) else []) if isinstance(row, dict)]
        unacked = [row for row in alert_rows if not bool(row.get("acknowledged"))]
        if alert_rows:
            alert_lines = [f"LEADERSHIP ALERTS · {len(unacked)} UNACKNOWLEDGED · {len(alert_rows)} ACTIVE"]
            for row in alert_rows[:6]:
                state_label = "ACK" if row.get("acknowledged") else "NEW"
                alert_lines.append(self.clip_line(f"{state_label} · {str(row.get('type') or '').upper()} · {row.get('title') or 'Alert'}", 78))
                if row.get("detail"):
                    alert_lines.append("  " + self.clip_line(row.get("detail"), 74))
        else:
            alert_lines = ["LEADERSHIP ALERTS", "CLEAR"]

        return {
            "mission": "\n".join(mission_lines),
            "trade": "\n".join(trade_lines),
            "scoutboard": "\n".join(scout_lines),
            "alerts": "\n".join(alert_lines),
        }

    def surveyor_panel_text(self) -> str:
        """Read-only local journal summary; never consults the website from HUD."""
        snapshot = self.scout_state()
        survey = snapshot.get("exploration")
        status = snapshot.get("explorationStatus")
        if not isinstance(survey, dict):
            if isinstance(status, dict) and status.get("error") == "local_surveyor_unavailable":
                return "MONGREL SURVEYOR\nLocal exploration data unavailable"
            return "MONGREL SURVEYOR\nAwaiting Scout exploration journal data"
        system = survey.get("system") if isinstance(survey.get("system"), dict) else {}
        lines = ["MONGREL SURVEYOR", self.clip_line(system.get("name") or "Unknown system", 42)]
        labels = {
            "potential_first_arrival_star": "POTENTIAL FIRST ARRIVAL STAR",
            "previously_discovered_arrival_star": "ARRIVAL STAR PREVIOUSLY DISCOVERED",
            "new_body_candidates": "POTENTIAL FIRST BODY DISCOVERY",
            "unknown": "DISCOVERY STATUS UNKNOWN",
        }
        lines.append(labels.get(survey.get("discoveryStatus"), "DISCOVERY STATUS UNKNOWN"))
        known, scanned, mapped = (
            int(survey.get("knownBodies") or 0),
            int(survey.get("personallyScannedBodies") or 0),
            int(survey.get("personallyMappedBodies") or 0),
        )
        total = system.get("bodyCount")
        lines.append(f"FSS: {scanned} observed / {total if isinstance(total, int) else '?'} bodies")
        lines.append(f"DSS personally mapped: {mapped}  |  First candidates: {int(survey.get('potentialFirstBodies') or 0)}")
        estimate = survey.get("unsoldEstimate")
        lines.append(
            f"Estimated unsold: {int(estimate):,} CR"
            if isinstance(estimate, (int, float)) else "Estimated unsold: insufficient evidence"
        )
        current = survey.get("currentSystemEstimate")
        lines.append(f"Current system: {int(current):,} CR (observed; may be sold)" if isinstance(current, (int, float)) else "Current system: unvalued")
        expedition = survey.get("expedition") if isinstance(survey.get("expedition"), dict) else {}
        lines.append(f"Expedition since Start: {int(expedition.get('estimate') or 0):,} CR" if expedition.get("active") else "Expedition: not started")
        lines.append("ESTIMATES ONLY · actual cartographic sales may differ")
        history = snapshot.get("explorationImport") if isinstance(snapshot.get("explorationImport"), dict) else {}
        if history:
            history_state = str(history.get("status") or "not_started")
            if history_state in {"completed", "partial"}:
                lines.append(
                    f"Journal recovery: {history_state.upper()} · "
                    f"{int(history.get('processed') or 0)} new / "
                    f"{int(history.get('duplicates') or 0)} known"
                )
            elif history_state == "local_replay_unavailable":
                lines.append("Journal recovery unavailable · current scans still tracked")
        sale_status = str(survey.get("unsoldEstimateStatus") or "")
        if sale_status == "incomplete_sale_reconciliation":
            lines.append("Sales recorded; UNSOLD estimate may include already-sold bodies")
        gain_min = survey.get("additionalMappingPotentialMin")
        gain_max = survey.get("additionalMappingPotentialMax")
        if isinstance(gain_min, (int, float)) and isinstance(gain_max, (int, float)):
            lines.append(f"DSS potential (basic / efficient): +{int(gain_min):,}–{int(gain_max):,} CR")
        intel = survey.get("intelligence") if isinstance(survey.get("intelligence"), dict) else {}
        if intel:
            providers = intel.get("providers") if isinstance(intel.get("providers"), list) else []
            source = ", ".join(str(x) for x in providers[:2]) or "community"
            recorded = intel.get("catalogedBodies")
            lines.append(
                f"Catalog: {recorded} bodies ({source}; NOT Frontier claim evidence)"
                if isinstance(recorded, int) else f"Community intelligence: {source}"
            )
        advisor = survey.get("mappingAdvisor") if isinstance(survey.get("mappingAdvisor"), dict) else {}
        targets = advisor.get("targets") if isinstance(advisor.get("targets"), list) else []
        lines.append("DSS MAPPING ADVISOR · LOCAL CONFIRMED SCANS")
        lines.append("Ranked by provisional gain + arrival distance (NOT ETA)")
        if not targets:
            if int(advisor.get("unvaluedScans") or 0):
                lines.append("Unpriced worlds found · more scan data needed")
            else:
                lines.append("No unmapped valued worlds yet · continue FSS scanning")
        for target in targets[:3]:
            if not isinstance(target, dict):
                continue
            name = self.clip_line(target.get("name") or "Body", 28)
            dist = target.get("distanceLs")
            dist_label = f"{dist:,.0f} LS" if isinstance(dist, (float, int)) else "distance ?"
            tier = str(target.get("tier") or "unknown").upper()
            rank = int(target.get("rank") or 0)
            lines.append(f"#{rank} {name} · {tier} · {dist_label}")
            min_gain, max_gain = target.get("dssGainMin"), target.get("dssGainMax")
            if isinstance(min_gain, (int, float)) and isinstance(max_gain, (int, float)):
                tags = target.get("reasons") if isinstance(target.get("reasons"), list) else []
                reason = str(tags[0]) if tags else "journal estimate"
                lines.append(
                    f"  +{int(min_gain):,}–{int(max_gain):,} CR (DSS est.) · "
                    + self.clip_line(reason, 28)
                )
        remaining = int(advisor.get("eligibleCount") or 0) - min(3, len(targets))
        if remaining > 0:
            lines.append(f"... {remaining} more ranked DSS targets")
        if intel.get("highlights"):
            lines.append("COMMUNITY CANDIDATES (UNVERIFIED)")
            for body in intel["highlights"][:3]:
                if isinstance(body, dict):
                    lines.append(self.clip_line(
                        f"{body.get('name', 'Body')} - {body.get('class') or 'unknown'}", 50
                    ))
        return "\n".join(lines)

    def panel_texts(self) -> dict[str, str]:
        panels = self.combat_panel_texts()
        panels["surface"] = "\n".join(self.surface_lines())
        panels["surveyor"] = self.surveyor_panel_text()
        panels.update(self.site_panel_texts())
        notes = self.notes_text().strip()
        panels["notes"] = "NOTES\n" + (notes if notes else "No notes.")
        return panels

    @staticmethod
    def _panel_font(scale: float, size: int, bold: bool = False) -> tuple[Any, ...]:
        # Canvas text became too thin/small on wide high-resolution displays in 0.6.0.
        # Keep the technical Consolas look, but give small tactical text a readable floor
        # and use bold weight for the compact labels/details that must remain glanceable.
        weight = "bold" if bold or size <= 11 else "normal"
        return ("Consolas", max(10, round(size * scale)), weight)

    @staticmethod
    def _alert_color(row: dict[str, Any]) -> str:
        indicator = str(row.get("indicator") or "").lower()
        if indicator == "red":
            return HUD_RED
        if indicator == "amber":
            return HUD_AMBER
        if indicator == "cyan":
            return HUD_CYAN
        return HUD_WHITE

    def _target_transients(self, target: dict[str, Any]) -> None:
        key = self.target_identity(target)
        if key != self._last_target_identity:
            self._last_target_identity = key
            self._wanted_flash_key = ""
            if key and self.target_intel(target):
                self.restored_target_until = time.monotonic() + 1.8
        if key and str(target.get("legalStatus") or "").casefold() == "wanted" and self._wanted_flash_key != key:
            self._wanted_flash_key = key
            self.wanted_flash_until = time.monotonic() + 3.0

    def _draw_title(self, canvas: tk.Canvas, title: str, scale: float, width: int, color: str = HUD_CYAN) -> float:
        y = 8 * scale
        self._draw_text(canvas, 8 * scale, y, title, scale, 15, color, True)
        line_y = y + 23 * scale
        canvas.create_line(8 * scale, line_y, width - 8 * scale, line_y, fill=HUD_DIM, width=max(1, round(scale)))
        return line_y + 8 * scale

    def _draw_text(self, canvas: tk.Canvas, x: float, y: float, text: Any, scale: float, size: int = 11, color: str = HUD_WHITE, bold: bool = False, anchor: str = "nw", width: float | None = None) -> int:
        kwargs: dict[str, Any] = {"text": str(text), "anchor": anchor, "fill": color, "font": self._panel_font(scale, size, bold)}
        if width is not None:
            kwargs["width"] = width
        # Windows transparent-color mode makes the cockpit/background visible
        # directly behind the HUD. A thin near-black halo keeps small cyan/white
        # text readable over bright stars, planet limbs and orange cockpit art
        # without adding opaque panel boxes.
        halo = max(1, round(scale * 0.85))
        shadow_kwargs = dict(kwargs)
        shadow_kwargs["fill"] = HUD_SHADOW
        for dx, dy in ((-halo, 0), (halo, 0), (0, -halo), (0, halo)):
            canvas.create_text(x + dx, y + dy, **shadow_kwargs)
        return canvas.create_text(x, y, **kwargs)

    def _draw_progress(self, canvas: tk.Canvas, x: float, y: float, width: float, percent: float, scale: float, color: str = HUD_CYAN) -> None:
        height = max(5, round(7 * scale))
        pct = max(0.0, min(100.0, float(percent)))
        canvas.create_rectangle(x, y, x + width, y + height, outline=HUD_DIM, width=max(1, round(scale)))
        if pct > 0:
            canvas.create_rectangle(x + 1, y + 1, x + 1 + max(0, width - 2) * pct / 100.0, y + height - 1, outline="", fill=color)

    def _draw_nav_compass(self, canvas: tk.Canvas, cx: float, cy: float, radius: float, nav: dict[str, Any], scale: float) -> None:
        canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius, outline=HUD_DIM, width=max(1, round(1.5 * scale)))
        inner = radius * 0.72
        canvas.create_oval(cx - inner, cy - inner, cx + inner, cy + inner, outline=HUD_DIM, width=max(1, round(scale)))
        for degrees in range(0, 360, 45):
            angle = math.radians(degrees)
            outer_x = cx + math.sin(angle) * radius
            outer_y = cy - math.cos(angle) * radius
            inner_x = cx + math.sin(angle) * (radius - 7 * scale)
            inner_y = cy - math.cos(angle) * (radius - 7 * scale)
            canvas.create_line(inner_x, inner_y, outer_x, outer_y, fill=HUD_MUTED, width=max(1, round(scale)))
        self._draw_text(canvas, cx, cy - radius - 3 * scale, "AHEAD", scale, 7, HUD_MUTED, True, "s")

        relative = nav.get("relative")
        if isinstance(relative, (int, float)):
            angle = math.radians(float(relative))
            mode = "REL"
        else:
            angle = math.radians(float(nav.get("bearing") or 0.0))
            mode = "N-UP"
        tip_x = cx + math.sin(angle) * (radius - 10 * scale)
        tip_y = cy - math.cos(angle) * (radius - 10 * scale)
        tail_x = cx - math.sin(angle) * (radius * 0.23)
        tail_y = cy + math.cos(angle) * (radius * 0.23)
        wing = 7 * scale
        perp_x = math.cos(angle) * wing
        perp_y = math.sin(angle) * wing
        canvas.create_polygon(
            tip_x, tip_y,
            tail_x + perp_x, tail_y + perp_y,
            tail_x - perp_x, tail_y - perp_y,
            fill=HUD_CYAN,
            outline=HUD_SHADOW,
            width=max(1, round(scale)),
        )
        canvas.create_oval(cx - 3 * scale, cy - 3 * scale, cx + 3 * scale, cy + 3 * scale, fill=HUD_WHITE, outline=HUD_SHADOW)
        self._draw_text(canvas, cx, cy + radius + 5 * scale, mode, scale, 7, HUD_MUTED, True, "n")

    def _notify_surface_preview(self, *args) -> None:
        # Only a developer source launcher installs this observer. Never let
        # a preview failure alter the existing canvas or selection behavior.
        observer = getattr(self, "surface_preview_observer", None)
        if observer is not None:
            try:
                observer(*args)
            except Exception:
                try:
                    observer()
                except Exception:
                    pass

    def _render_surface_canvas(self, canvas: tk.Canvas, scale: float) -> tuple[int, int]:
        source = None
        if getattr(self, "surface_preview_observer", None) is not None:
            with self.lock:
                source = self.snapshot
        state = self.scout_state()
        if "surfaceDisplay" in state:
            state={**state,"status":state["surfaceDisplay"]}
        status = state.get("status") or {}
        system = state.get("system") or {}
        width = round(720 * scale)
        y = self._draw_title(canvas, "SURFACE NAVIGATION", scale, width)

        body = short_body_name(state) or str(status.get("bodyName") or "—")
        self._draw_text(canvas, 8 * scale, y, body.upper(), scale, 13, HUD_WHITE, True)
        self._draw_text(canvas, width - 8 * scale, y, self.clip_line(system.get("name") or "—", 42), scale, 8, HUD_MUTED, True, "ne")
        y += 24 * scale

        if local_mining_scope(state) is None:
            self._draw_text(canvas, 8 * scale, y, "WAITING FOR VERIFIED SURFACE BODY IDENTITY", scale, 10, HUD_MUTED, True)
            self._notify_surface_preview()
            return width, round(y + 30 * scale)

        signal = self.active_location_signal()
        if signal is None:
            locations = self.mining_locations_for_current_body()
            message = f"SELECT A MINING LOCATION · {len(locations)} KNOWN" if locations else "SELECT OR CREATE A MINING LOCATION"
            self._draw_text(canvas, 8 * scale, y, message, scale, 10, HUD_AMBER, True)
            if source is not None:
                self._notify_surface_preview(source, state)
            return width, round(y + 30 * scale)

        location_nav = self.location_nav()
        deposit_nav = self.deposit_nav()
        center = self.active_center()
        deposit = self.active_site()
        column_width = width / 2
        block_top = y

        def draw_target_block(x0: float, title: str, nav: dict[str, Any] | None, target: dict[str, Any] | None, empty: str) -> float:
            local_y = block_top
            self._draw_text(canvas, x0 + 8 * scale, local_y, title, scale, 9, HUD_CYAN, True)
            local_y += 20 * scale
            if not nav or not target:
                self._draw_text(canvas, x0 + 8 * scale, local_y, empty, scale, 10, HUD_AMBER, True)
                return local_y + 28 * scale

            compass_cx = x0 + column_width - 64 * scale
            compass_cy = local_y + 46 * scale
            self._draw_nav_compass(canvas, compass_cx, compass_cy, 42 * scale, nav, scale)

            self._draw_text(canvas, x0 + 8 * scale, local_y, "RANGE", scale, 8, HUD_MUTED, True)
            self._draw_text(canvas, x0 + 75 * scale, local_y, format_distance(nav.get("distance")), scale, 10, HUD_WHITE, True)
            local_y += 19 * scale
            self._draw_text(canvas, x0 + 8 * scale, local_y, "BEARING", scale, 8, HUD_MUTED, True)
            self._draw_text(canvas, x0 + 75 * scale, local_y, f"{float(nav.get('bearing') or 0):.0f}°", scale, 10, HUD_CYAN, True)
            local_y += 19 * scale
            self._draw_text(canvas, x0 + 8 * scale, local_y, "TURN", scale, 8, HUD_MUTED, True)
            self._draw_text(canvas, x0 + 75 * scale, local_y, relative_text(nav.get("relative")) or "—", scale, 10, HUD_CYAN, True)
            local_y += 23 * scale
            self._draw_text(
                canvas,
                x0 + 8 * scale,
                local_y,
                f"{float(target['latitude']):.6f}, {float(target['longitude']):.6f}",
                scale,
                8,
                HUD_MUTED,
                True,
            )
            return max(local_y + 16 * scale, compass_cy + 50 * scale)

        center_title = f"LOCATION CENTER · SIGNAL #{signal}"
        left_bottom = draw_target_block(0, center_title, location_nav, center, "CENTER NOT SET")

        deposit_title = "SELECTED DEPOSIT"
        if deposit:
            deposit_title += f" · {str(deposit.get('commodity') or 'MINERAL').upper()}"
            if isinstance(deposit.get("rigs"), int):
                deposit_title += f" · {int(deposit['rigs'])}R"
        right_bottom = draw_target_block(column_width, deposit_title, deposit_nav, deposit, "NO DEPOSIT SELECTED")

        y = max(left_bottom, right_bottom) + 8 * scale
        canvas.create_line(column_width, block_top, column_width, y - 4 * scale, fill=HUD_DIM, width=max(1, round(scale)))

        heading = status.get("heading")
        lat, lon = status.get("latitude"), status.get("longitude")
        if isinstance(heading, (int, float)):
            self._draw_text(canvas, 8 * scale, y, f"CURRENT HEADING  {float(heading):.0f}°", scale, 8, HUD_MUTED, True)
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
            self._draw_text(canvas, width - 8 * scale, y, f"CURRENT  {float(lat):.6f}, {float(lon):.6f}", scale, 8, HUD_MUTED, True, "ne")
        y += 17 * scale
        if source is not None:
            # Reuse exactly the observations displayed by this pass, not a
            # second selection lookup. Reject selection changes mid-render.
            self._notify_surface_preview(
                source, state, signal,
                location_nav if location_nav and center and location_nav.get("target") == center else None,
                deposit_nav if deposit_nav and deposit and deposit_nav.get("target") == deposit else None,
            )
        return width, round(y + 6 * scale)


    @staticmethod
    def mining_session_lines(state, connected):
        if not connected:
            return ["SCOUT DISCONNECTED", "Live mining session unavailable"]
        s = state.get("miningSession")
        if not isinstance(s, dict):
            return ["SCOUT UPDATE REQUIRED", "Mining session needs Scout 1.14.19+"]
        if s.get("status") not in {"active", "ended"}:
            return ["WAITING FOR MINING", "First refined commodity or SRV pickup"]
        def number(value, suffix=""):
            return f"{value:,g}{suffix}" if type(value) in (int,float) and math.isfinite(value) else "Unknown"
        elapsed = s.get("elapsedSeconds")
        duration = f"{elapsed//3600:02}:{elapsed//60%60:02}:{elapsed%60:02}" if type(elapsed) is int and elapsed >= 0 else "Unknown"
        lines = [("ACTIVE" if s["status"]=="active" else "LAST SESSION") + " · " + duration,
                 f"Refined: {number(s.get('refinedTons'),' t')} · {number(s.get('refinedPerHour'),' t/h')}"]
        ship,surface=s.get("shipRefinedTons"),s.get("surfaceRefinedTons")
        if type(ship) is int and type(surface) is int and ship>=0 and surface>=0 and ship+surface==s.get("refinedTons") and ship+surface>0:
            lines.append(" · ".join(v for v in (f"Ship {ship:,} t" if ship else "",
                                                 f"Surface {surface:,} t" if surface else "") if v))
        for item in (s.get("refined") or [])[:4]:
            if isinstance(item,dict):
                lines.append(f"{str(item.get('name') or 'Commodity')[:38]} · {number(item.get('count'),' t')}")
        surface = s.get("surfacePickups") or []
        if surface:
            lines.append("SRV pickups recorded separately · origin unknown")
        hold = s.get("hold")
        if isinstance(hold,dict):
            lines.append(f"Hold {number(hold.get('used'))}/{number(hold.get('capacity'),' t')} · Limpets {number(hold.get('limpets'))}")
        else:
            lines.append("Current hold: Unknown")
        lines.append(f"Gross hold value: {number(s.get('holdValue'),' Cr')}")
        source = s.get("priceSource")
        if isinstance(source,dict):
            lines.append(str(source.get("station") or "")[:40]+" · "+str(source.get("timestamp") or ""))
        return lines

    def _render_mining_session_canvas(self, canvas, scale):
        with self.lock:
            connected = self.snapshot.connected
        lines = self.mining_session_lines(self.scout_state(), connected)
        width = round(400 * scale)
        y = self._draw_title(canvas, "MINING SESSION", scale, width)
        for i, line in enumerate(lines):
            self._draw_text(canvas,8*scale,y,line,scale,10,HUD_CYAN if i==0 else HUD_WHITE,i==0,"nw",width-16*scale)
            y += 20*scale
        return width, round(y+7*scale)

    def _render_miningintel_canvas(self, canvas: tk.Canvas, scale: float) -> tuple[int, int]:
        state = self.scout_state()
        if "surfaceDisplay" in state:
            state={**state,"status":state["surfaceDisplay"]}
        status = state.get("status") or {}
        width = round(470 * scale)
        y = self._draw_title(canvas, "MINING INTEL", scale, width)

        signal = self.active_location_signal()
        sites = self.deposits_for_active_location() if signal is not None else []
        if not sites:
            message = (f"NO DEPOSITS SAVED FOR SIGNAL #{signal}" if signal is not None else "SELECT A MINING LOCATION")
            self._draw_text(canvas, 8 * scale, y, message, scale, 10, HUD_MUTED, True)
            return width, round(y + 30 * scale)

        lat, lon, radius = status.get("latitude"), status.get("longitude"), status.get("planetRadius")
        active = self.active_site()
        active_id = int(active.get("id") or 0) if isinstance(active, dict) else 0
        ranked: list[tuple[float | None, dict[str, Any]]] = []
        for site in sites:
            distance = None
            if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and isinstance(radius, (int, float)):
                nav = great_circle_nav(float(lat), float(lon), float(site["latitude"]), float(site["longitude"]), float(radius))
                distance = float(nav["distance"])
            ranked.append((distance, site))
        ranked.sort(key=lambda item: (
            item[0] is None,
            item[0] if item[0] is not None else float("inf"),
            not bool(item[1].get("preferred")),
            -int(item[1].get("rigs") or 0),
        ))

        self._draw_text(canvas, 8 * scale, y, f"SIGNAL #{signal} · {len(sites)} DEPOSIT{'S' if len(sites) != 1 else ''}", scale, 9, HUD_WHITE, True)
        self._draw_text(canvas, width - 8 * scale, y, "NEAREST 5", scale, 8, HUD_MUTED, True, "ne")
        y += 22 * scale

        for distance, site in ranked[:5]:
            selected = int(site.get("id") or 0) == active_id
            marker = "TARGET" if selected else ("PRIMARY" if site.get("preferred") else "")
            commodity = str(display_game_label("commodity",site.get("commodity")) or "Mining spot")
            signal = int(site.get("signal") or 0)
            rigs = site.get("rigs")
            left = f"#{signal} · {commodity}"
            if isinstance(rigs, int):
                left += f" · {rigs}R"
            self._draw_text(canvas, 8 * scale, y, self.clip_line(left, 46), scale, 10, HUD_CYAN if selected else HUD_WHITE, True)
            if distance is not None:
                self._draw_text(canvas, width - 8 * scale, y, format_distance(distance), scale, 9, HUD_CYAN if selected else HUD_MUTED, True, "ne")
            y += 17 * scale
            detail_parts = []
            if marker:
                detail_parts.append(marker)
            notes = str(site.get("notes") or "").strip()
            if notes:
                detail_parts.append(self.clip_line(notes, 58))
            if detail_parts:
                self._draw_text(canvas, 18 * scale, y, " · ".join(detail_parts), scale, 8, HUD_AMBER if selected else HUD_MUTED, selected)
                y += 15 * scale
            y += 3 * scale

        return width, round(y + 5 * scale)

    def _route_freshness_budget_ms(self, state):
        with self.lock:
            connected = self.snapshot.connected
            last = getattr(self, "last_scout_success_monotonic", None)
            session = self.snapshot.data.get("sessionId")
        if not connected or last is None or session != state.get("sessionId"):
            return 0
        lag = time.monotonic()-last
        observed = display_service_time(state.get("updatedAt"))
        if observed is None or not 0<=lag<5:
            return 0
        age = (datetime.now(timezone.utc)-observed).total_seconds()
        if not -5<=age<300 or (state.get("siteFeedStatus") or {}).get("ok") is not True:
            return 0
        return max(0,int(min(5-lag,300-age)*1000))

    def _route_observation_fresh(self, state):
        return self._route_freshness_budget_ms(state)>0

    def _route_manual_copy_allowed(self, state):
        nav = state.get("navigation") or {}
        route = (state.get("siteFeed") or {}).get("navigationRoute") or {}
        rows = route.get("waypoints")
        index = nav.get("waypointIndex")
        return bool(self._route_observation_fresh(state)
                    and nav.get("active") is True and not nav.get("refuelPending")
                    and route.get("autoCopy") is True
                    and route.get("id") and route.get("id") == nav.get("routeId")
                    and isinstance(rows, list) and type(index) is int
                    and 0 <= index < len(rows)-1 and isinstance(rows[index+1],dict)
                    and nav.get("nextSystem") and nav.get("nextSystem") == rows[index+1].get("system")
                    and (state.get("source") != "standalone-scout-hud-compatibility"
                         or nav.get("autoCopyEnabled") is True))

    def _controller_navigation_state(self, state, fresh):
        # Return a detached display projection. Never mutate Scout's original
        # observation or invent progress when a live route loses authority.
        nav = state.get("navigation") or {}
        route = (state.get("siteFeed") or {}).get("navigationRoute") or {}
        matched = bool(route.get("id") and route.get("id") == nav.get("routeId"))
        if fresh and (not route or matched and (nav.get("active") or nav.get("completed"))):
            return state
        out = {**state, "navigation":None}
        if not out.get("savedNavigation") and route:
            rows = route.get("waypoints") if isinstance(route.get("waypoints"),list) else []
            index = nav.get("waypointIndex")
            index = index if matched and type(index) is int and 0 <= index < len(rows) else -1
            out["savedNavigation"] = {"id":route.get("id"), "ship":route.get("ship"),
                "destination":route.get("destination"), "waypoints":rows, "waypointIndex":index,
                "nextSystem":nav.get("nextSystem") if index>=0 else "", "savedOnly":True}
        return out

    def _route_copy_enabled(self, state):
        nav = state.get("navigation") or {}
        route = (state.get("siteFeed") or {}).get("navigationRoute") or {}
        return bool(self._route_observation_fresh(state)
                    and nav.get("active") is True and nav.get("autoCopyEnabled") is True
                    and route.get("id") and route.get("id") == nav.get("routeId")
                    and route.get("autoCopy") is True)

    def _render_own_canvas(self, canvas: tk.Canvas, scale: float) -> tuple[int, int]:
        state = self.scout_state()
        own, status, observation_note = self.own_ship_display(state)
        width = round(410 * scale)
        y = self._draw_title(canvas, "OWN SHIP", scale, width)
        ship_name = str(own.get("name") or display_game_label("ship",own.get("type")) or "YOUR SHIP").upper()
        self._draw_text(canvas, 8 * scale, y, ship_name, scale, 17, HUD_WHITE, True); y += 27 * scale
        current = own.get("currentJumpRange")
        current_text = _instrument_value(current, "LY", 2)
        unladen = own.get("maxJumpRange")
        fuel_main, fuel_reserve = status.get("fuelMain"), status.get("fuelReserve")
        rows = [
            ("CURRENT JUMP", current_text),
            ("UNLADEN", _instrument_value(unladen, "LY", 2)),
            ("FUEL", _instrument_fuel(fuel_main, fuel_reserve)),
            ("CARGO", _instrument_value(status.get("cargo"), "t", 0)),
            ("MASS", _instrument_value(own.get("currentMass"), "t", 1)),
        ]
        observed = hud_journal_system(state)
        if observed.get("securityLabel"):
            stamp = display_service_time(observed["timestamp"])
            when = stamp.strftime("%d %b %H:%MZ") if stamp else "time unknown"
            rows.append(("JOURNAL SEC", self.clip_line(observed["securityLabel"], 18) + " · " + when))
        navigation = state.get("navigation") or {}
        if navigation.get("active"):
            route = (state.get("siteFeed") or {}).get("navigationRoute") or {}
            verified = self._route_observation_fresh(state) and route.get("id") and route.get("id") == navigation.get("routeId")
            next_system = str(navigation.get("nextSystem") or "")
            if verified and next_system:
                rows.append(("NAV NEXT", self.clip_line(next_system, 32)))
                copy_label = "AUTO COPY" if self._route_copy_enabled(state) else "MANUAL COPY"
                rows.append(("NAV ROUTE", f"{navigation.get('waypointIndex', 0) + 1}/{navigation.get('waypointCount', '?')}  ·  {copy_label}"))
            elif not verified:
                rows.append(("NAV ROUTE", "SAVED · UNVERIFIED"))
        for label, value in rows:
            self._draw_text(canvas, 8 * scale, y, label, scale, 9, HUD_MUTED, True)
            self._draw_text(canvas, 138 * scale, y, value, scale, 11, HUD_WHITE, True); y += 18 * scale
        shields = own.get("shieldsUp")
        shield_text = "UP" if shields is True else "DOWN" if shields is False else "—"
        shield_color = HUD_CYAN if shields is True else HUD_RED if shields is False else HUD_MUTED
        self._draw_text(canvas, 8 * scale, y, "SHIELDS", scale, 9, HUD_MUTED, True)
        self._draw_text(canvas, 138 * scale, y, shield_text, scale, 11, shield_color, True)
        hull = own.get("hullHealth")
        if isinstance(hull, (int, float)):
            self._draw_text(canvas, 220 * scale, y, "HULL", scale, 9, HUD_MUTED, True)
            self._draw_text(canvas, 280 * scale, y, f"{hull:.0f}%", scale, 11, HUD_WHITE, True)
        y += 20 * scale
        pips = status.get("pips")
        if isinstance(pips, list) and len(pips) >= 3:
            self._draw_text(canvas, 8 * scale, y, f"SYS {pips[0]:.1f}   ENG {pips[1]:.1f}   WEP {pips[2]:.1f}", scale, 11, HUD_WHITE, True); y += 20 * scale
        if observation_note:
            self._draw_text(canvas, 8 * scale, y, observation_note, scale, 9, HUD_MUTED, True); y += 18 * scale
        warnings = [label for key, label in (("massLocked", "MASS LOCK"), ("silentRunning", "SILENT"), ("lowFuel", "LOW FUEL"), ("overheating", "OVERHEAT")) if status.get(key)]
        if warnings:
            self._draw_text(canvas, 8 * scale, y, " · ".join(warnings), scale, 10, HUD_AMBER, True); y += 20 * scale
        return width, round(y + 8 * scale)

    def _render_target_canvas(self, canvas: tk.Canvas, scale: float, flash_on: bool) -> tuple[int, int]:
        state = self.scout_state(); target = state.get("target") or {}
        self._target_transients(target if isinstance(target, dict) else {})
        width = round(420 * scale); y = self._draw_title(canvas, "TARGET", scale, width)
        if not target:
            self._draw_text(canvas, 8 * scale, y, "NO TARGET", scale, 14, HUD_MUTED, True)
            return width, round(y + 32 * scale)
        name = str(target.get("pilotName") or display_game_label("ship",target.get("ship")) or "TARGET")
        ship = str(display_game_label("ship",target.get("ship")) or "")
        self._draw_text(canvas, 8 * scale, y, name, scale, 16, HUD_WHITE, True); y += 24 * scale
        if ship and ship.casefold() not in name.casefold():
            self._draw_text(canvas, 8 * scale, y, ship.upper(), scale, 10, HUD_MUTED, True); y += 18 * scale
        legal = str(target.get("legalStatus") or "").upper()
        bounty = target.get("bounty")
        if legal:
            wanted_flashing = legal == "WANTED" and time.monotonic() < self.wanted_flash_until
            legal_color = HUD_RED if legal == "WANTED" and (not wanted_flashing or flash_on) else HUD_DIM if legal == "WANTED" else HUD_WHITE
            self._draw_text(canvas, 8 * scale, y, legal, scale, 15 if legal == "WANTED" else 11, legal_color, True)
            if isinstance(bounty, int) and bounty > 0:
                self._draw_text(canvas, width - 8 * scale, y + 2 * scale, f"{bounty:,} CR", scale, 11, HUD_WHITE, True, "ne")
            y += 24 * scale
        for line in target_legal_lines(target):
            self._draw_text(canvas, 8 * scale, y, line, scale, 10, HUD_CYAN, True)
            y += 18 * scale
        subsystem = target.get("subsystem") or {}
        if subsystem.get("name"):
            self._draw_text(canvas, 8 * scale, y, "SELECTED", scale, 9, HUD_MUTED, True)
            self._draw_text(canvas, 100 * scale, y, subsystem.get("name"), scale, 11, HUD_CYAN, True); y += 20 * scale
        if self.target_intel(target):
            label = "LOADOUT RESTORED" if time.monotonic() < self.restored_target_until else "LOADOUT CACHED"
            self._draw_text(canvas, 8 * scale, y, label, scale, 9, HUD_GREEN, True); y += 18 * scale
        return width, round(y + 8 * scale)

    def _render_loadout_canvas(self, canvas: tk.Canvas, scale: float) -> tuple[int, int]:
        state = self.scout_state(); target = state.get("target") or {}
        width = round(440 * scale); y = self._draw_title(canvas, "TARGET LOADOUT", scale, width)
        scan = self.scan_status_snapshot()
        groups = self.tactical_groups_for_target(target if isinstance(target, dict) else {})
        if not any(groups.values()):
            self._draw_text(canvas, 8 * scale, y, "NO CAPTURE FOR CURRENT TARGET", scale, 11, HUD_MUTED, True); y += 21 * scale
            self._draw_text(canvas, 8 * scale, y, "Open Target → Sub-Targets, then tap SCAN LOADOUT.", scale, 9, HUD_MUTED, False, "nw", width - 16 * scale)
            return width, round(y + 42 * scale)
        colors = {"offense": HUD_RED, "defense": HUD_CYAN, "special": HUD_AMBER}
        titles = {"offense": "OFFENSE", "defense": "DEFENSE", "special": "SPECIAL"}
        for category in ("offense", "defense", "special"):
            rows = groups.get(category) or []
            if not rows:
                continue
            self._draw_text(canvas, 8 * scale, y, titles[category], scale, 10, colors[category], True); y += 19 * scale
            for row in rows:
                count = max(1, int(row.get("count") or 1))
                label = str(row.get("name") or "Module") + (f" ×{count}" if count > 1 else "")
                self._draw_text(canvas, 20 * scale, y, label, scale, 11, HUD_WHITE, True); y += 18 * scale
            y += 5 * scale
        return width, round(y + 5 * scale)

    def site_feed_status_lines(self, state: dict[str, Any], has_section: bool) -> list[str]:
        feed = state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else {}
        status = state.get("siteFeedStatus") if isinstance(state.get("siteFeedStatus"), dict) else {}
        with self.lock:
            connected = self.snapshot.connected
        if connected and status.get("ok") is True and has_section:
            return []
        failed = not connected or status.get("ok") is False
        label = "STALE SITE FEED" if feed and failed else "SITE FEED UNAVAILABLE" if failed else "SITE FEED WAITING"
        reason = []
        if not connected:
            reason.append("SCOUT BRIDGE OFFLINE")
        upstream = status.get("upstreamStatus")
        if type(upstream) is int and 100 <= upstream <= 599:
            reason.append(f"UPSTREAM HTTP {upstream}")
        code = safe_error_code(status.get("errorCode")) or safe_error_code(status.get("error"))
        if code:
            reason.append(f"CLOUDFLARE {code}" if code in {"1101", "1102"} else code.replace("_", " ").upper())
        elif not has_section and feed:
            reason.append("SECTION MISSING")
        elif not reason:
            reason.append("REFRESH PENDING")
        lines = [label + " · " + " · ".join(reason)]
        if feed and failed:
            lines.append("LAST GOOD FEED " + iso_age(feed.get("generatedAt") or status.get("updatedAt")) + " AGO")
        return lines

    def _draw_site_feed_status(self, canvas: tk.Canvas, scale: float, width: int, y: float, state: dict[str, Any], has_section: bool) -> float:
        for line in self.site_feed_status_lines(state, has_section):
            self._draw_text(canvas, 8 * scale, y, self.clip_line(line, 68), scale, 8, HUD_AMBER, True, "nw", width - 16 * scale)
            y += 20 * scale
        return y

    def _render_mission_canvas(self, canvas: tk.Canvas, scale: float) -> tuple[int, int]:
        state = self.scout_state(); feed = state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else {}
        mission = feed.get("mission") if isinstance(feed.get("mission"), dict) else {}
        width = round(520 * scale); y = self._draw_title(canvas, "MISSION CONTROL", scale, width)
        y = self._draw_site_feed_status(canvas, scale, width, y, state, bool(mission))
        if not mission:
            saved = state.get("savedSquadron")
            if isinstance(saved, dict) and saved.get("readOnly") is True:
                self._draw_text(canvas,8*scale,y,"SAVED ORDERS · CURRENT STATE UNVERIFIED",scale,9,HUD_AMBER,True)
                y += 20*scale
                self._draw_text(canvas,8*scale,y,self.clip_line(saved.get("generatedAt"),64),scale,8,HUD_MUTED)
                y += 18*scale
                for row in (saved.get("orders") or [])[:5]:
                    self._draw_text(canvas,8*scale,y,self.clip_line(row.get("system") or "Squad-wide",56),scale,9,HUD_CYAN,True)
                    y += 18*scale
                    item = self._draw_text(canvas,18*scale,y,self.clip_line(row.get("task"),75),scale,10,HUD_WHITE,False,"nw",width-36*scale)
                    bounds = canvas.bbox(item)
                    y = max(y+20*scale,float(bounds[3])+5*scale) if bounds else y+20*scale
                for row in (saved.get("watch") or [])[:4]:
                    self._draw_text(canvas,8*scale,y,self.clip_line(f"WATCH · {row.get('system') or 'System'} · {row.get('detail') or ''}",68),scale,8,HUD_AMBER)
                    y += 19*scale
            return width, round(y + 8 * scale)

        location=state.get("system") if isinstance(state.get("system"),dict) else {}
        status=state.get("siteFeedStatus") if isinstance(state.get("siteFeedStatus"),dict) else {}
        orders,total,selected=mission_order_view(mission,self.mission_system_filter(),location.get("name"))
        self._draw_text(canvas, 8 * scale, y, f"{total if total is not None else '—'} ORDERS", scale, 10, HUD_WHITE, True)
        filter_label = "TOP 5 · ALL SYSTEMS" if selected == "all" else selected
        self._draw_text(canvas, width - 8 * scale, y, self.clip_line(filter_label, 34), scale, 9, HUD_CYAN, True, "ne"); y += 23 * scale

        visible = orders[:5]
        if not visible:
            label="NO ACTIVE ORDERS IN THIS SCOPE" if total==0 else "NO ORDERS RETURNED FOR THIS SCOPE"
            self._draw_text(canvas,8*scale,y,label,scale,10,HUD_MUTED,True);y+=22*scale
            if hidden:=mission_hidden_label(total,len(orders),0):
                self._draw_text(canvas,8*scale,y,hidden,scale,8,HUD_AMBER,True,"nw",width-16*scale);y+=23*scale
            return width, round(y + 8 * scale)

        groups: list[tuple[str, list[dict[str, Any]]]] = []
        by_system: dict[str, list[dict[str, Any]]] = {}
        for row in visible:
            system_name = str(row.get("system") or "SQUAD-WIDE").strip() or "SQUAD-WIDE"
            if system_name not in by_system:
                by_system[system_name] = []
                groups.append((system_name, by_system[system_name]))
            by_system[system_name].append(row)

        for group_index, (system_name, rows) in enumerate(groups):
            if group_index:
                y += 4 * scale
            self._draw_text(canvas, 8 * scale, y, self.clip_line(system_name, 56), scale, 9, HUD_CYAN, True); y += 19 * scale
            for row in rows:
                priority = str(row.get("priority") or "").upper()
                priority_color = HUD_RED if priority in {"CRITICAL", "URGENT"} else HUD_AMBER if priority in {"HIGH", "PRIORITY"} else HUD_CYAN
                task = str(row.get("task") or "Operational task")
                task_id = self._draw_text(
                    canvas,
                    18 * scale,
                    y,
                    self.clip_line(task, 68),
                    scale,
                    10,
                    HUD_WHITE,
                    True,
                    "nw",
                    width - 125 * scale,
                )
                task_top = y
                if priority:
                    self._draw_text(canvas, width - 8 * scale, task_top, priority, scale, 9, priority_color, True, "ne")
                task_box = canvas.bbox(task_id)
                if task_box:
                    y = max(task_top + 19 * scale, float(task_box[3]) + 5 * scale)
                else:
                    y = task_top + 19 * scale

                progress = row.get("progress") if isinstance(row.get("progress"), dict) else {}
                target = progress.get("target"); current = progress.get("current")
                if mission_read_current(feed,status,progress,cycle_end=row.get("workCycleEndsAt")) and isinstance(target, (int, float)) and target > 0 and isinstance(current, (int, float)):
                    pct = float(progress.get("percent") or 0)
                    color = HUD_GREEN if progress.get("met") else HUD_CYAN
                    self._draw_progress(canvas, 18 * scale, y, width - 175 * scale, pct, scale, color)
                    value = f"{current:g}/{target:g} {progress.get('unit') or ''}  {pct:.0f}%"
                    self._draw_text(canvas, width - 8 * scale, y - 5 * scale, value, scale, 9, color, True, "ne")
                    y += 18 * scale
                elif target is not None:
                    self._draw_text(canvas,18*scale,y,"PROGRESS UNVERIFIED",scale,9,HUD_AMBER);y+=18*scale
                y += 6 * scale
        if hidden:=mission_hidden_label(total,len(orders),len(visible)):
            item=self._draw_text(canvas,8*scale,y,hidden,scale,8,HUD_AMBER,True,"nw",width-16*scale)
            bounds=canvas.bbox(item)
            y=max(y+20*scale,float(bounds[3])+4*scale) if bounds else y+20*scale
        return width, round(y + 3 * scale)

    def _render_alert_group_canvas(self, canvas: tk.Canvas, scale: float, flash_on: bool, *, kind: str, title: str, color: str) -> tuple[int, int]:
        state = self.scout_state(); feed = state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else {}
        alerts = [
            row for row in (feed.get("alerts") if isinstance(feed.get("alerts"), list) else [])
            if isinstance(row, dict) and str(row.get("type") or "").casefold() == kind
        ]
        width = round(540 * scale); y = self._draw_title(canvas, title, scale, width)
        saved = state.get("savedSquadron")
        status = state.get("siteFeedStatus") or {}
        if status.get("ok") is False or not self.snapshot.connected:
            y = self._draw_site_feed_status(canvas,scale,width,y,state,bool(alerts))
            historical = alerts
            if not historical and isinstance(saved,dict) and saved.get("readOnly") is True:
                historical = [row for row in (saved.get("alerts") or []) if row.get("type")==kind]
                self._draw_text(canvas,8*scale,y,self.clip_line("SAVED ALERTS · "+str(saved.get("generatedAt") or ""),68),scale,8,HUD_AMBER,True)
                y += 18*scale
            self._draw_text(canvas,8*scale,y,"HISTORICAL ONLY · CURRENT ALERTS UNVERIFIED",scale,9,HUD_AMBER,True)
            y += 20*scale
            for row in historical[:10]:
                self._draw_text(canvas,8*scale,y,self.clip_line(row.get("title") or "Alert",65),scale,10,HUD_WHITE)
                y += 19*scale
                if row.get("detail"):
                    self._draw_text(canvas,18*scale,y,self.clip_line(row.get("detail"),68),scale,8,HUD_MUTED)
                    y += 17*scale
            return width, round(y+8*scale)
        unacked = [row for row in alerts if not bool(row.get("acknowledged"))]
        # The lamp means "needs attention", not merely "alerts exist".
        # No unacknowledged rows = extinguished lamp.
        lamp_color = color if (unacked and flash_on) else HUD_DIM
        radius = 7 * scale
        canvas.create_oval(8 * scale, y, 8 * scale + radius * 2, y + radius * 2, fill=lamp_color, outline=lamp_color)
        status = "CLEAR" if not alerts else f"{len(unacked)} NEW · {len(alerts)} ACTIVE"
        self._draw_text(canvas, 32 * scale, y - 2 * scale, status, scale, 11, color if alerts else HUD_GREEN, True); y += 24 * scale

        visible_alerts = alerts[:10]
        for row in visible_alerts:
            acknowledged = bool(row.get("acknowledged"))
            dot_color = color if not acknowledged else HUD_DIM
            canvas.create_oval(9 * scale, y + 4 * scale, 15 * scale, y + 10 * scale, fill=dot_color, outline=dot_color)
            title_color = HUD_WHITE if not acknowledged else HUD_MUTED
            self._draw_text(canvas, 23 * scale, y, self.clip_line(row.get("title") or "Alert", 58), scale, 10, title_color, not acknowledged)
            if acknowledged:
                self._draw_text(canvas, width - 8 * scale, y, "ACK", scale, 8, color, True, "ne")
            y += 17 * scale
            if row.get("detail"):
                self._draw_text(canvas, 23 * scale, y, self.clip_line(row.get("detail"), 68), scale, 8, HUD_MUTED, False); y += 15 * scale
            y += 4 * scale

        hidden = max(0, len(alerts) - len(visible_alerts))
        if hidden:
            self._draw_text(canvas, 23 * scale, y, f"+{hidden} MORE", scale, 8, HUD_MUTED, True); y += 16 * scale
        return width, round(y + 4 * scale)

    def _render_alerts_canvas(self, canvas: tk.Canvas, scale: float, flash_on: bool) -> tuple[int, int]:
        return self._render_alert_group_canvas(canvas, scale, flash_on, kind="faction", title="FACTION ALERTS", color=HUD_RED)

    def _render_orderalerts_canvas(self, canvas: tk.Canvas, scale: float, flash_on: bool) -> tuple[int, int]:
        return self._render_alert_group_canvas(canvas, scale, flash_on, kind="orders", title="DAILY ORDER CHANGES", color=HUD_AMBER)

    def _render_trade_canvas(self, canvas: tk.Canvas, scale: float) -> tuple[int, int]:
        state = self.scout_state()
        feed = state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else {}
        trade = feed.get("trade") if isinstance(feed.get("trade"), dict) else {}
        width = round(610 * scale)
        y = self._draw_title(canvas, "TRADER'S OUTPOST", scale, width)
        y = self._draw_site_feed_status(canvas, scale, width, y, state, bool(trade))
        if not trade:
            return width, round(y + 8 * scale)

        routes = [row for row in (trade.get("routes") if isinstance(trade.get("routes"), list) else []) if isinstance(row, dict)]
        selection = self.trade_route_selection()
        if selection["mode"] == "custom":
            chosen = set(selection["selectedIds"])
            routes = [row for row in routes if str(row.get("id") or "") in chosen]
        label = (f"SELECTED {len(routes)}" if selection["mode"] == "custom"
                 else f"ACTIVE {int(trade.get('activeCount') or 0)}")
        self._draw_text(canvas, 8 * scale, y, label, scale, 10, HUD_WHITE, True); y += 22 * scale
        if not routes:
            self._draw_text(canvas, 8 * scale, y, "NO ROUTES SELECTED" if selection["mode"] == "custom" else "NO ACTIVE ROUTES", scale, 10, HUD_MUTED, True)
            return width, round(y + 28 * scale)

        for route in routes[:4]:
            state_text = str(route.get("state") or "").upper()
            title = str(route.get("title") or "Trade Route")
            title_color = HUD_AMBER if state_text in {"DEGRADED", "UNAVAILABLE"} else HUD_WHITE
            profit_text = self.trade_profit_text(route)
            right_reserve = (150 if profit_text else 8) * scale
            self._draw_text(canvas, 8 * scale, y, self.clip_line(title, 58), scale, 10, title_color, True, "nw", max(120 * scale, width - right_reserve - 12 * scale))
            if profit_text:
                self._draw_text(canvas, width - 8 * scale, y, profit_text, scale, 10, HUD_RED if profit_text.startswith("-") else HUD_CYAN, True, "ne")
            y += 21 * scale

            legs = [leg for leg in (route.get("legs") if isinstance(route.get("legs"), list) else []) if isinstance(leg, dict)]
            if not legs:
                legs = [{
                    "commodity": route.get("commodity"),
                    "sourceSystem": route.get("originSystem"),
                    "sourceStation": route.get("originStation"),
                    "destinationSystem": route.get("destinationSystem"),
                    "destinationStation": route.get("destinationStation"),
                }]

            left_x = 28 * scale
            arrow_x = width / 2
            right_x = arrow_x + 28 * scale
            column_width = max(120 * scale, (width / 2) - 52 * scale)
            for leg_index, leg in enumerate(legs[:3], start=1):
                commodity = str(display_game_label("commodity",leg.get("commodity") or route.get("commodity")) or "").strip()
                source_system = str(leg.get("sourceSystem") or "Source unknown").strip()
                source_station = str(leg.get("sourceStation") or "Station unknown").strip()
                destination_system = str(leg.get("destinationSystem") or "Destination unknown").strip()
                destination_station = str(leg.get("destinationStation") or "Station unknown").strip()

                prefix = f"LEG {leg_index}"
                if commodity:
                    prefix += f" · {commodity}"
                leg_profit = self.compact_credits(leg.get("tripProfit"))
                self._draw_text(canvas, 18 * scale, y, self.clip_line(prefix, 52), scale, 9, HUD_CYAN, True)
                if leg_profit:
                    self._draw_text(canvas, width - 8 * scale, y, f"{leg_profit} CR/TRIP", scale, 9, HUD_RED if leg_profit.startswith("-") else HUD_CYAN, True, "ne")
                y += 18 * scale

                self._draw_text(canvas, left_x, y, self.clip_line(source_system, 34), scale, 9, HUD_WHITE, True, "nw", column_width)
                self._draw_text(canvas, arrow_x, y, "→", scale, 11, HUD_CYAN, True, "n")
                self._draw_text(canvas, right_x, y, self.clip_line(destination_system, 34), scale, 9, HUD_WHITE, True, "nw", column_width)
                y += 17 * scale

                self._draw_text(canvas, left_x, y, self.clip_line(source_station, 32), scale, 8, HUD_MUTED, False, "nw", column_width)
                self._draw_text(canvas, right_x, y, self.clip_line(destination_station, 32), scale, 8, HUD_MUTED, False, "nw", column_width)
                y += 19 * scale
            y += 6 * scale

        return width, round(y + 3 * scale)

    @staticmethod
    def _system_distance_ly(a: Any, b: Any) -> float | None:
        if not all(isinstance(coords, list) and len(coords) == 3 and
                   all(type(value) in (int, float) and abs(value) <= 1e6 and math.isfinite(value)
                       for value in coords) for coords in (a, b)):
            return None
        return math.dist(a, b)

    def _render_scoutboard_canvas(self, canvas: tk.Canvas, scale: float) -> tuple[int, int]:
        state = self.scout_state()
        feed = state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else {}
        scout = feed.get("scout") if isinstance(feed.get("scout"), dict) else {}
        width = round(490 * scale)
        y = self._draw_title(canvas, "SCOUT BOARD", scale, width)
        y = self._draw_site_feed_status(canvas, scale, width, y, state, bool(scout))
        if not scout:
            return width, round(y + 8 * scale)

        summary = scout.get("summary") if isinstance(scout.get("summary"), dict) else {}
        self._draw_text(canvas, 8 * scale, y, f"AVAILABLE {int(summary.get('available') or 0)}", scale, 9, HUD_WHITE, True)
        self._draw_text(canvas, 135 * scale, y, f"CLAIMED {int(summary.get('claimed') or 0)}", scale, 9, HUD_WHITE, True)
        self._draw_text(canvas, width - 8 * scale, y, f"PRIORITY {int(summary.get('priority') or 0)}", scale, 9, HUD_AMBER, True, "ne")
        y += 23 * scale

        status_x = 398 * scale
        reward_x = width - 8 * scale
        self._draw_text(canvas, 8 * scale, y, "SYSTEM", scale, 8, HUD_MUTED, True)
        self._draw_text(canvas, status_x, y, "STATUS", scale, 8, HUD_MUTED, True, "ne")
        self._draw_text(canvas, reward_x, y, "REWARD", scale, 8, HUD_MUTED, True, "ne")
        y += 17 * scale

        jobs = [row for row in (scout.get("jobs") if isinstance(scout.get("jobs"), list) else []) if isinstance(row, dict)]
        if not jobs:
            self._draw_text(canvas, 8 * scale, y, "NO OPEN SCOUT JOBS", scale, 10, HUD_MUTED, True)
            return width, round(y + 28 * scale)

        for row in jobs[:8]:
            system = str(row.get("system") or "System")
            status = str(row.get("status") or "").replace("_", " ").upper()
            reward = float(row.get("rewardMillions") or 0)
            reward_text = f"{reward:g}M CR" if reward > 0 else "—"
            status_color = HUD_AMBER if ("PRIORITY" in status or row.get("claimMine")) else HUD_CYAN
            self._draw_text(canvas, 8 * scale, y, self.clip_line(system, 32), scale, 10, HUD_WHITE, True, "nw", 285 * scale)
            self._draw_text(canvas, status_x, y, self.clip_line(status or "OPEN", 16), scale, 9, status_color, True, "ne")
            self._draw_text(canvas, reward_x, y, reward_text, scale, 10, HUD_GREEN if reward > 0 else HUD_MUTED, True, "ne")
            y += 18 * scale

            claim = ""
            if row.get("claimMine"):
                claim = "YOUR CLAIM"
            elif row.get("claimCommander"):
                claim = f"Claimed by {row.get('claimCommander')}"
            bonus = str(row.get("bonusReason") or "").strip()
            detail = " · ".join(part for part in (claim, bonus) if part)
            if detail:
                self._draw_text(canvas, 18 * scale, y, self.clip_line(detail, 45), scale, 8, HUD_AMBER if row.get("claimMine") else HUD_MUTED, bool(row.get("claimMine")), "nw", 310 * scale)
                y += 15 * scale
            y += 4 * scale

        return width, round(y + 4 * scale)

    def _render_scoutnearby_canvas(self, canvas: tk.Canvas, scale: float) -> tuple[int, int]:
        state = self.scout_state()
        feed = state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else {}
        scout = feed.get("scout") if isinstance(feed.get("scout"), dict) else {}
        width = round(520 * scale)
        y = self._draw_title(canvas, "NEAREST SCOUT JOBS", scale, width)
        y = self._draw_site_feed_status(canvas, scale, width, y, state, bool(scout))
        if not scout:
            return width, round(y + 8 * scale)

        origin = scout.get("origin") if isinstance(scout.get("origin"), dict) else {}
        local_system = state.get("system") if isinstance(state.get("system"), dict) else {}
        origin_coords = local_system.get("starPos")
        origin_name = str(local_system.get("name") or "").strip()
        if not origin_name or self._system_distance_ly(origin_coords, origin_coords) is None:
            origin_coords = origin.get("coords")
            origin_name = str(origin.get("system") or "").strip()
        if not origin_name or self._system_distance_ly(origin_coords, origin_coords) is None:
            self._draw_text(canvas, 8 * scale, y, "CURRENT SYSTEM COORDINATES UNAVAILABLE", scale, 9, HUD_AMBER, True)
            return width, round(y + 30 * scale)

        self._draw_text(canvas, 8 * scale, y, f"FROM {self.clip_line(origin_name or 'CURRENT SYSTEM', 44)}", scale, 9, HUD_MUTED, True); y += 20 * scale
        self._draw_text(canvas, 8 * scale, y, "SYSTEM", scale, 8, HUD_MUTED, True)
        self._draw_text(canvas, 390 * scale, y, "DISTANCE", scale, 8, HUD_MUTED, True, "ne")
        self._draw_text(canvas, width - 8 * scale, y, "REWARD", scale, 8, HUD_MUTED, True, "ne"); y += 17 * scale

        ranked: list[tuple[float, dict[str, Any]]] = []
        for row in (scout.get("jobs") if isinstance(scout.get("jobs"), list) else []):
            if not isinstance(row, dict):
                continue
            distance = self._system_distance_ly(origin_coords, row.get("coords"))
            if distance is None:
                continue
            if origin_name and str(row.get("system") or "").strip().casefold() == origin_name.casefold():
                continue
            ranked.append((distance, row))
        ranked.sort(key=lambda item: (item[0], -float(item[1].get("rewardMillions") or 0), str(item[1].get("system") or "")))

        if not ranked:
            self._draw_text(canvas, 8 * scale, y, "NO DISTANCE-RANKED SCOUT JOBS", scale, 10, HUD_MUTED, True)
            return width, round(y + 28 * scale)

        for distance, row in ranked[:8]:
            reward = float(row.get("rewardMillions") or 0)
            self._draw_text(canvas, 8 * scale, y, self.clip_line(row.get("system") or "System", 36), scale, 10, HUD_WHITE, True)
            self._draw_text(canvas, 390 * scale, y, f"{distance:.2f} LY", scale, 9, HUD_CYAN, True, "ne")
            self._draw_text(canvas, width - 8 * scale, y, f"{reward:g}M CR" if reward > 0 else "—", scale, 9, HUD_GREEN if reward > 0 else HUD_MUTED, True, "ne")
            y += 19 * scale

        return width, round(y + 5 * scale)

    def _render_colonization_canvas(self, canvas: tk.Canvas, scale: float) -> tuple[int, int]:
        data = self.snapshot.data.get("colonization") or {}
        ship, carrier = bool(data.get("showShip")), bool(data.get("showCarrier"))
        projects = data.get("projects") or []
        labels = []
        for project in projects:
            name = str(project.get("name") or project.get("id") or "")
            build_type = str(display_game_label("design",project.get("buildType")) or "").strip()
            labels.append(f"{name} ({build_type})" if build_type else name)
        # Measure the complete header and facility labels in the actual HUD
        # font. Keep each cargo column additive and the right edge anchored.
        base_width = int(300 * scale)
        for label, size in [("COLONIZATION LOGISTICS", 15)] + [(label, 10) for label in labels]:
            item = canvas.create_text(0, 0, text=label, anchor="nw", font=self._panel_font(scale, size, True))
            bounds = canvas.bbox(item)
            canvas.delete(item)
            if bounds:
                base_width = max(base_width, bounds[2] - bounds[0] + round(24 * scale))
        width = base_width + round(68 * scale) * (ship + carrier)
        y = self._draw_title(canvas, "COLONIZATION LOGISTICS", scale, width)
        pad, step = 10 * scale, 17 * scale
        def line(label, color=HUD_WHITE, bold=False):
            nonlocal y
            self._draw_text(canvas, pad, y, label, scale, 10, color, bold)
            y += step
        for label in labels:
            line(label, HUD_CYAN, True)
        def warning_footer():
            # Reserve both warning rows even when healthy. Nothing above
            # them moves when either warning appears or clears.
            nonlocal y
            y += 5 * scale
            if data.get("offlineSnapshot"):
                line("SAVED RAVEN · " + self.clip_line(data.get("updatedAt"), 22), HUD_AMBER)
            elif data.get("stale") or not self.snapshot.connected:
                line("STALE DATA · check Raven / Scout", HUD_AMBER)
            elif data.get("error"):
                line(self.clip_line(data.get("error"), 48), HUD_AMBER)
            else:
                y += step
            if data.get("deliveryConfirmationExpired"):
                line("CONFIRM WITH RAVEN", HUD_AMBER)
            elif data.get("reportError"):
                line("RAVEN REPORT UNCERTAIN · CHECK RAVEN", HUD_AMBER)
            elif data.get("offlineSnapshot"):
                line("PROGRESS UNVERIFIED · CHECK RAVEN", HUD_AMBER)
            elif data.get("deliveryPending"):
                line("CONFIRMING", HUD_MUTED)
            else:
                y += step

        rows = data.get("rows") or []
        if not rows:
            if data.get("offlineSnapshot"):
                line("No saved material rows · unverified", HUD_AMBER)
            else:
                line("Confirming final materials" if projects and data.get("deliveryPending") else "All materials delivered" if projects else "No selected Raven projects", HUD_MUTED if projects and data.get("deliveryPending") else HUD_GREEN if projects else HUD_MUTED)
            warning_footer()
            return width, int(y + pad)
        cols = [("need", "NEED")]
        if ship:
            cols.append(("ship", "SHIP"))
        if carrier:
            cols.append(("carrier", "FC"))
        positions = [width - pad - 68 * scale * (len(cols) - 1 - i) for i in range(len(cols))]
        for (_, title), x in zip(cols, positions):
            self._draw_text(canvas, x, y, title, scale, 10, HUD_CYAN, True, anchor="ne")
        y += step
        last_category = None
        for row in rows:
            category = row.get("category")
            if not data.get("construction") and category != last_category:
                line(str(category or "Other").upper(), HUD_CYAN, True)
                last_category = category
            color = HUD_GREEN if row.get("fulfilled") else HUD_COLONIZATION_UNAVAILABLE if row.get("available") is False else HUD_WHITE
            self._draw_text(canvas, pad, y, ("✓ " if row.get("fulfilled") else "") + self.clip_line(display_game_label("commodity",row.get("name")), 29), scale, 10, color)
            for (key, _), x in zip(cols, positions):
                value = row.get(key)
                label = "—" if value is None else f"{value:,}" if isinstance(value, int) else str(value)
                value_color = HUD_AMBER if key == "need" and row.get("key") in (data.get("pendingCommodityKeys") or []) else color
                self._draw_text(canvas, x, y, label, scale, 10, value_color, anchor="ne")
            y += step
        y += 5 * scale
        def amount(key):
            value = data.get(key)
            return "—" if value is None else f"{value:,}" if isinstance(value, int) else str(value)
        line(("Saved remaining: " if data.get("offlineSnapshot") else "Remaining: ") + amount("remaining") + " t", HUD_AMBER if data.get("deliveryPending") or data.get("offlineSnapshot") else HUD_WHITE, True)
        line("Collection trips: " + amount("collectionTrips"), HUD_CYAN)
        line("Delivery trips: " + amount("deliveryTrips"), HUD_CYAN)
        warning_footer()
        return width, int(y + pad)

    def _render_cargo_canvas(self, canvas: tk.Canvas, scale: float) -> tuple[int, int]:
        state = self.scout_state()
        cargo = state.get("cargo") or state.get("cargoDisplay") or {}
        retained = state.get("cargoDisplay") or {}
        if ((state.get("shipDisplay") or {}).get("assumedMothership") is True
                and retained.get("lastObserved") is True and retained.get("used")==cargo.get("used")):
            cargo=retained
        width = round(410 * scale)
        y = self._draw_title(canvas, "CARGO · LAST KNOWN" if cargo.get("lastObserved") is True else "CARGO", scale, width)

        used = cargo.get("used")
        capacity = cargo.get("capacity")
        free = cargo.get("free")
        if isinstance(used, int) and isinstance(capacity, int):
            summary = f"{used:,} / {capacity:,} t"
            if isinstance(free, int):
                summary += f"  ·  {free:,} t FREE"
        elif isinstance(used, int):
            summary = f"{'≥ ' if cargo.get('partial') else ''}{used:,} t"
        else:
            summary = "WAITING FOR CARGO DATA"
        self._draw_text(canvas, 8 * scale, y, summary, scale, 12, HUD_WHITE, True)
        y += 26 * scale

        mission_needs = cargo.get("missionNeeds") if isinstance(cargo.get("missionNeeds"), list) else []
        if mission_needs:
            self._draw_text(canvas, 8 * scale, y, "MISSION NEEDS", scale, 9, HUD_CYAN, True)
            y += 19 * scale
            current_faction = None
            mission_left = 20 * scale
            mission_quantity_right = width - 112 * scale
            mission_status_right = width - 8 * scale
            for row in mission_needs:
                if not isinstance(row, dict):
                    continue
                faction = str(row.get("faction") or "").strip() or "Faction Unknown"
                if faction != current_faction:
                    current_faction = faction
                    faction_color = HUD_MUTED if faction.casefold() == "faction unknown" else HUD_CYAN
                    heading = faction.upper()
                    if bool(row.get("nextRun")):
                        heading += " · NEXT RUN"
                    self._draw_text(canvas, mission_left, y, self.clip_line(heading, 40), scale, 9, faction_color, True)
                    y += 18 * scale
                name = self.clip_line(display_game_label("commodity",row.get("name") or row.get("key") or "Commodity"), 23)
                in_hold = max(0, int(row.get("inHold") or 0))
                remaining = max(0, int(row.get("remaining") or 0))
                needed = max(0, int(row.get("stillNeeded") or 0))
                self._draw_text(canvas, mission_left, y, name, scale, 10, HUD_WHITE, True)
                self._draw_text(canvas, mission_quantity_right, y, f"{in_hold:,} / {remaining:,} t", scale, 10, HUD_WHITE, True, "ne")
                status = "READY" if needed == 0 else f"NEED {needed:,}"
                self._draw_text(canvas, mission_status_right, y, status, scale, 9, HUD_GREEN if needed == 0 else HUD_AMBER, True, "ne")
                y += 19 * scale
            y += 5 * scale

        limpets = max(0, int(cargo.get("limpets") or 0))
        if limpets:
            self._draw_text(canvas, 8 * scale, y, "LIMPETS", scale, 9, HUD_CYAN, True)
            self._draw_text(canvas, width - 8 * scale, y, f"{limpets:,} t", scale, 10, HUD_WHITE, True, "ne")
            y += 24 * scale

        stolen = cargo.get("stolenItems") if isinstance(cargo.get("stolenItems"), list) else []
        if stolen:
            self._draw_text(canvas, 8 * scale, y, "STOLEN CARGO", scale, 9, HUD_RED, True)
            y += 19 * scale
            for row in stolen:
                if not isinstance(row, dict):
                    continue
                self._draw_text(canvas, 12 * scale, y, self.clip_line(display_game_label("commodity",row.get("name") or row.get("key") or "Cargo"), 34), scale, 10, HUD_WHITE, True)
                self._draw_text(canvas, width - 8 * scale, y, f"{max(0, int(row.get('count') or 0)):,} t", scale, 10, HUD_RED, True, "ne")
                y += 19 * scale
            y += 5 * scale

        items = cargo.get("items") if isinstance(cargo.get("items"), list) else []
        if items:
            self._draw_text(canvas, 8 * scale, y, "CARGO HOLD", scale, 9, HUD_CYAN, True)
            y += 19 * scale
            for row in items:
                if not isinstance(row, dict):
                    continue
                self._draw_text(canvas, 12 * scale, y, self.clip_line(display_game_label("commodity",row.get("name") or row.get("key") or "Cargo"), 36), scale, 10, HUD_WHITE, True)
                self._draw_text(canvas, width - 8 * scale, y, f"{max(0, int(row.get('count') or 0)):,} t", scale, 10, HUD_WHITE, True, "ne")
                y += 19 * scale
        elif not mission_needs and not stolen and not limpets and isinstance(used, int) and used == 0:
            self._draw_text(canvas, 8 * scale, y, "HOLD EMPTY", scale, 10, HUD_MUTED, True)
            y += 21 * scale

        return width, round(y + 7 * scale)


    def _render_exobiology_canvas(self, canvas: tk.Canvas, scale: float) -> tuple[int, int]:
        """Local Scout evidence tiers, candidate intelligence and sample range."""
        width = round(530 * scale)
        y = self._draw_title(canvas, "BIOLOGICAL INTELLIGENCE", scale, width)
        state = self.scout_state()
        survey = state.get("exploration") if isinstance(state.get("exploration"), dict) else {}
        status = state.get("status") if isinstance(state.get("status"), dict) else {}
        bio = survey.get("exobiology") if isinstance(survey.get("exobiology"), dict) else {}
        body = bio_focus_body(survey, status)
        if body is None:
            self._draw_text(canvas, 10 * scale, y, "NO FRONTIER BIOLOGICAL SIGNALS YET",
                            scale, 11, HUD_AMBER, True)
            y += 23 * scale
            self._draw_text(canvas, 10 * scale, y, "FSS OR DSS A BIOLOGICAL WORLD", scale, 9, HUD_MUTED)
            return width, round(y + 26 * scale)
        self._draw_text(canvas, 9 * scale, y,
                        self.clip_line(body.get("bodyName") or "UNKNOWN WORLD", 42),
                        scale, 13, HUD_WHITE, True)
        y += 26 * scale
        self._draw_text(canvas, 9 * scale, y,
                        f"{int(body.get('signals') or 0)} BIO SIGNAL(S) · "
                        + ("DSS GENUS VERIFIED" if body.get("confirmedGenuses") else "GENUS UNKNOWN"),
                        scale, 9, HUD_CYAN, True)
        y += 24 * scale
        specimens = body.get("sampledSpecies") if isinstance(body.get("sampledSpecies"), list) else []
        active_id = str(body.get("activeSpeciesId") or "")
        active_samples = [x for x in specimens if isinstance(x, dict)
                          and not x.get("completed") and 0 < int(x.get("samples") or 0) < 3
                          and ("activeSpeciesId" not in body or str(x.get("speciesId") or "") == active_id)]
        active_sample = max(active_samples, key=lambda x: str(x.get("lastScanAt") or ""), default=None)
        if active_sample:
            sample = active_sample
            count = max(0, min(3, int(sample.get("samples") or 0)))
            self._draw_text(canvas, 9 * scale, y,
                            self.clip_line(str(sample.get("species") or "ACTIVE ORGANISM"), 32),
                            scale, 12, HUD_WHITE, True)
            self._draw_text(canvas, width - 9 * scale, y, f"{count}/3 SAMPLES",
                            scale, 11, HUD_AMBER, True, "ne")
            y += 25 * scale
            for i in range(3):
                left = (10 + i * 68) * scale
                filled = i < count
                canvas.create_rectangle(left, y, left + 61 * scale, y + 27 * scale,
                                        outline=HUD_CYAN if filled else HUD_MUTED,
                                        fill=HUD_CYAN if filled else "",
                                        width=max(1, round(scale)))
                self._draw_text(canvas, left + 30 * scale, y + 6 * scale, f"0{i + 1}",
                                scale, 9, HUD_DIM if filled else HUD_MUTED, True, "n")
            self._draw_text(canvas, width - 9 * scale, y + 7 * scale, "ACTIVE SPECIMEN",
                            scale, 9, HUD_MUTED, True, "ne")
            y += 39 * scale
            base = sample.get("estimatedBaseValue")
            if type(base) is int:
                self._draw_text(canvas, 9 * scale, y, f"BASE · ~{base:,} CR",
                                scale, 10, HUD_WHITE, True)
                y += 21 * scale
                if sample.get("footfallStatus") == "first_footfall_indicated":
                    self._draw_text(canvas, 9 * scale, y,
                                    f"POSSIBLE FIRST-LOG TOTAL · ~{base * 5:,} CR",
                                    scale, 10, HUD_GREEN, True)
                    y += 21 * scale
                else:
                    self._draw_text(canvas, 9 * scale, y, "FIRST-LOG BONUS UNVERIFIED",
                                    scale, 9, HUD_AMBER)
                    y += 19 * scale
            else:
                self._draw_text(canvas, 9 * scale, y, "BASE VALUE UNKNOWN",
                                scale, 9, HUD_AMBER)
                y += 19 * scale
        overview = body.get("genusOverview") if isinstance(body.get("genusOverview"), list) else []
        if overview:
            y += 8 * scale
            verified = bool(body.get("confirmedGenuses"))
            self._draw_text(canvas, 9 * scale, y,
                            "DSS BIOLOGY · GENUS VALUE RANGES" if verified else "POSSIBLE GENERA · DSS UNCONFIRMED",
                            scale, 9, HUD_MUTED, True)
            y += 22 * scale
            for item in overview:
                if not isinstance(item, dict):
                    continue
                exact = item.get("exact") is True
                completed = item.get("sampleComplete") is True
                row_color = HUD_GREEN if completed else HUD_CYAN if exact else HUD_WHITE
                label = str(item.get("species") or item.get("genus") or "UNKNOWN GENUS")
                low, high = item.get("minBase"), item.get("maxBase")
                if type(low) is int and type(high) is int:
                    amount = (f"~{low:,} CR" if low == high else f"~{low:,} - ~{high:,}")
                else:
                    amount = "RANGE UNKNOWN"
                self._draw_text(canvas, 9 * scale, y, self.clip_line(label, 31),
                                scale, 10, row_color, True)
                self._draw_text(canvas, width - 9 * scale, y, amount,
                                scale, 9, row_color if exact else HUD_MUTED, True, "ne")
                y += 21 * scale
                if completed:
                    self._draw_text(canvas, width - 9 * scale, y,
                                    "SAMPLE COMPLETE", scale, 9, HUD_GREEN, True, "ne")
                    y += 18 * scale
                elif exact:
                    variant = str(item.get("variant") or "").strip()
                    self._draw_text(canvas, 17 * scale, y,
                                    self.clip_line("SPECIES IDENTIFIED" + (f" · {variant.upper()}" if variant else ""), 56),
                                    scale, 8, HUD_CYAN)
                    y += 17 * scale
                if item.get("rangeCoverage") in {"unmodeled_genus", "unfiltered_published_genus"}:
                    self._draw_text(canvas, 17 * scale, y,
                                    "UNFILTERED GENUS VALUES · NOT HABITAT PREDICTED"
                                    if item.get("rangeCoverage") == "unfiltered_published_genus"
                                    else "HABITAT MODEL INCOMPLETE",
                                    scale, 8, HUD_AMBER)
                    y += 15 * scale
        elif not specimens:
            self._draw_text(canvas, 9 * scale, y, "NO DSS GENUS INTELLIGENCE YET",
                            scale, 10, HUD_MUTED)
            y += 20 * scale
        guide = bio_genetic_guidance(survey, status)
        canvas.create_line(9*scale, y+6*scale, width-9*scale, y+6*scale, fill=HUD_DIM)
        y += 19 * scale
        self._draw_text(canvas, 9 * scale, y, "GENETIC SAMPLE SPACING", scale, 9, HUD_CYAN, True)
        y += 22 * scale
        gstatus = guide.get("status")
        if gstatus in {"move_farther", "genetic_distance_met"}:
            remaining = float(guide.get("remainingMeters") or 0)
            required = float(guide.get("requiredMeters") or 0)
            measured = float(guide.get("distanceMeters") or 0)
            phrase = ("DISTANCE MET · FIND NEXT SPECIMEN" if gstatus == "genetic_distance_met"
                      else f"MOVE {format_distance(remaining)} FARTHER")
            self._draw_text(canvas, 9*scale, y, phrase,
                            scale, 12, HUD_GREEN if remaining <= 0 else HUD_AMBER, True)
            y += 22 * scale
            self._draw_text(canvas, 9*scale, y,
                            f"{format_distance(measured)} FROM LAST SAMPLE · NEED {format_distance(required)}",
                            scale, 9, HUD_MUTED)
            y += 20 * scale
        elif gstatus == "distance_unavailable":
            self._draw_text(canvas, 9*scale, y,
                            f"{self.clip_line(guide.get('species') or 'SPECIES', 28)} · "
                            + str(guide.get("samples") or "?") + "/3",
                            scale, 11, HUD_WHITE, True)
            y += 22 * scale
            self._draw_text(canvas, 9*scale, y, "RANGE UNVERIFIED · LIVE SAME-BODY GPS REQUIRED",
                            scale, 9, HUD_AMBER)
            y += 20 * scale
        else:
            self._draw_text(canvas, 9*scale, y, "NO ACTIVE GENETIC SAMPLE", scale, 9, HUD_MUTED)
            y += 20 * scale
        self._draw_text(canvas, 9 * scale, y,
                        "FIRST FOOTFALL DOES NOT GUARANTEE FIRST-LOG BONUS",
                        scale, 8, HUD_MUTED)
        return width, round(y + 22 * scale)

    def _survey_alert_entries(self) -> tuple[str, list[dict[str, Any]]]:
        """Read the live visit's local Frontier-derived Surveyor alert history."""
        survey = self.scout_state().get("exploration")
        survey = survey if isinstance(survey, dict) else {}
        system = survey.get("system") if isinstance(survey.get("system"), dict) else {}
        rows = survey.get("explorationAlerts") if isinstance(survey.get("explorationAlerts"), list) else []
        valid = {"first_discovery_system", "first_discovery_body", "hmc_bio"}
        return str(system.get("address") or ""), [
            item for item in rows if isinstance(item, dict) and item.get("kind") in valid
        ]

    def _survey_primary_alert(self, system_id: str, entries: list[dict[str, Any]],
                              now: float) -> tuple[dict[str, Any] | None, bool]:
        """Show only major alerts, each for twelve full flashing seconds."""
        previous = getattr(self, "_survey_alert_cycle", None)
        if not isinstance(previous, dict) or previous.get("system") != system_id:
            previous = {"system": system_id, "completed": set(), "active": "", "started": 0.0, "last": ""}
            self._survey_alert_cycle = previous
        ranked = sorted(
            (row for row in entries if row.get("kind") in {"first_discovery_system", "hmc_bio"}),
            key=lambda row: (0 if row["kind"] == "first_discovery_system" else 1,
                             next((i for i, item in enumerate(entries) if item is row), 0)),
        )
        indexed = {str(row.get("id") or ""): row for row in ranked}
        if not indexed:
            return None, False
        completed = previous["completed"]
        completed.intersection_update(indexed)
        active = previous["active"]
        first = next((row for row in ranked if row["kind"] == "first_discovery_system"
                      and str(row.get("id") or "") not in completed), None)
        # System discovery takes priority over an HMC alert when it first arrives.
        if first is not None and active != str(first.get("id") or "") and (
                active not in indexed or indexed[active].get("kind") != "first_discovery_system"):
            active = ""
        if active in indexed and now - previous["started"] >= 12.0:
            completed.add(active)
            previous["last"] = active
            active = ""
        if active not in indexed:
            active = ""
        if not active:
            pending = [row for row in ranked if str(row.get("id") or "") not in completed]
            if pending:
                active = str(pending[0].get("id") or "")
                previous["started"] = now
        previous["active"] = active
        if active:
            return indexed[active], True
        return indexed.get(previous.get("last"), ranked[-1]), False

    def _render_surveyor_alert_canvas(self, canvas: tk.Canvas, scale: float,
                                      flash_on: bool) -> tuple[int, int]:
        width = round(540 * scale)
        system_id, entries = self._survey_alert_entries()
        alert, flashing = self._survey_primary_alert(system_id, entries, time.monotonic())
        title_y = self._draw_title(canvas, "EXPLORATION ALERTS", scale, width, HUD_AMBER)
        if alert is None:
            return width, round(title_y + 12 * scale)
        kind = str(alert.get("kind") or "")
        color = HUD_GREEN if kind == "first_discovery_system" else HUD_AMBER
        if flashing and not flash_on:
            color = HUD_DIM
        y = title_y + 7 * scale
        title = "FIRST DISCOVERY · SYSTEM" if kind == "first_discovery_system" else "HMC + BIOLOGICAL SIGNALS"
        canvas.create_rectangle(7 * scale, y, width - 7 * scale, y + 86 * scale,
                                outline=color, width=max(2, round(3 * scale)))
        self._draw_text(canvas, 17 * scale, y + 8 * scale, title, scale, 18, color, True)
        self._draw_text(canvas, 17 * scale, y + 35 * scale,
                        self.clip_line(alert.get("name") or "UNNAMED BODY", 45), scale, 12, HUD_WHITE, True)
        if kind == "hmc_bio":
            count = max(0, int(alert.get("biologicalSignals") or 0))
            footer = f"{count} BIO SIGNAL(S) · SPECIES UNKNOWN · STRATUM NOT CONFIRMED"
        else:
            footer = "FRONTIER SCAN FLAG · CONFIRM FIRST CLAIM IN GAME"
        self._draw_text(canvas, 17 * scale, y + 59 * scale, footer, scale, 9, HUD_CYAN, True)
        return width, round(y + 94 * scale)

    @staticmethod
    def _survey_log_body_label(value: Any, system_name: str) -> str:
        """Avoid repeating system name in every log row, without guessing suffixes."""
        full = str(value or "").strip()
        system = str(system_name or "").strip()
        if system and full.casefold().startswith((system + " ").casefold()):
            return full[len(system) + 1:]
        return full if full else "UNNAMED BODY"

    def _render_surveyor_log_canvas(self, canvas: tk.Canvas, scale: float,
                                    flash_on: bool) -> tuple[int, int]:
        """Priority cues first, then the 5/10/15/all newest body discoveries."""
        width = round(455 * scale)
        system_id, entries = self._survey_alert_entries()
        survey = self.scout_state().get("exploration")
        survey = survey if isinstance(survey, dict) else {}
        system = survey.get("system") if isinstance(survey.get("system"), dict) else {}
        system_name = str(system.get("name") or "")
        counts = survey.get("explorationAlertCounts")
        counts = counts if isinstance(counts, dict) else {}
        if getattr(self, "_survey_log_system", None) != system_id:
            self._survey_log_system = system_id
            # On HUD startup, old visit entries are steady. Only genuinely new
            # additions pulse briefly; polling/repainting never restarts them.
            self._survey_log_seen = {
                str(row.get("id") or ""): time.monotonic() - 10.0
                for row in entries
            }
        seen = self._survey_log_seen
        now = time.monotonic()
        active_ids = {str(row.get("id") or "") for row in entries}
        for key in list(seen):
            if key not in active_ids:
                seen.pop(key, None)

        priorities = [row for row in entries if row.get("kind") in
                      {"first_discovery_system", "hmc_bio"}]
        priorities.sort(key=lambda row: 0 if row.get("kind") == "first_discovery_system" else 1)
        bodies = [row for row in reversed(entries)
                  if row.get("kind") == "first_discovery_body"]
        setting = self.discovery_log_limit()
        visible = bodies if setting == "all" else bodies[:int(setting)]
        body_count = max(len(bodies), int(counts.get("first_discovery_body") or 0))
        priority_count = max(len(priorities),
                             int(counts.get("first_discovery_system") or 0) +
                             int(counts.get("hmc_bio") or 0))
        total = body_count + priority_count

        y = self._draw_title(canvas, "EXPLORATION DISCOVERY LOG", scale, width, HUD_CYAN) + 5 * scale
        self._draw_text(canvas, width - 9 * scale, y - 23 * scale,
                        f"{total} EVENTS", scale, 8, HUD_MUTED, True, "ne")
        if system_name:
            self._draw_text(canvas, 9 * scale, y, self.clip_line(system_name, 47),
                            scale, 9, HUD_MUTED)
            y += 20 * scale
        if not entries:
            self._draw_text(canvas, 9 * scale, y, "NO LIVE DISCOVERY ALERTS",
                            scale, 9, HUD_MUTED)
            return width, round(y + 24 * scale)

        if priorities:
            self._draw_text(canvas, 9 * scale, y, "PRIORITY DISCOVERIES",
                            scale, 9, HUD_AMBER, True)
            y += 19 * scale
            for row in priorities:
                key = str(row.get("id") or "")
                started = seen.setdefault(key, now)
                kind = row.get("kind")
                color = HUD_GREEN if kind == "first_discovery_system" else HUD_AMBER
                if now - started < 4.0 and not flash_on:
                    color = HUD_DIM
                label = ("FIRST DISCOVERY · SYSTEM CANDIDATE" if kind == "first_discovery_system"
                         else "HMC + BIO SIGNALS")
                suffix = self._survey_log_body_label(row.get("name"), system_name)
                detail = self.clip_line(suffix, 35)
                if kind == "hmc_bio":
                    detail += f" · {max(0, int(row.get('biologicalSignals') or 0))} BIO"
                self._draw_text(canvas, 12 * scale, y, label,
                                scale, 10, color, True)
                y += 18 * scale
                self._draw_text(canvas, 19 * scale, y, detail,
                                scale, 9, HUD_WHITE)
                y += 21 * scale
            canvas.create_line(9 * scale, y, width - 9 * scale, y, fill=HUD_DIM)
            y += 14 * scale

        if body_count:
            self._draw_text(canvas, 9 * scale, y, "FIRST BODY DISCOVERIES",
                            scale, 9, HUD_CYAN, True)
            self._draw_text(canvas, width - 9 * scale, y,
                            f"LATEST {len(visible)} / {body_count}", scale, 8,
                            HUD_MUTED, True, "ne")
            y += 20 * scale
            for index, row in enumerate(visible, start=1):
                key = str(row.get("id") or "")
                started = seen.setdefault(key, now)
                color = HUD_DIM if now - started < 4.0 and not flash_on else HUD_CYAN
                suffix = self._survey_log_body_label(row.get("name"), system_name)
                self._draw_text(canvas, 9 * scale, y, f"{index:02d}", scale,
                                9, HUD_MUTED, True)
                self._draw_text(canvas, 43 * scale, y, "FIRST DISCOVERY",
                                scale, 9, color, True)
                self._draw_text(canvas, width - 9 * scale, y,
                                self.clip_line(suffix, 29), scale, 9, HUD_WHITE, True, "ne")
                y += 19 * scale
            hidden = max(0, body_count - len(visible))
            if hidden:
                label = ("OLDER BODY DISCOVERIES NOT RETAINED" if setting == "all"
                         else "OLDER BODY DISCOVERIES · COLLAPSED")
                y += 5 * scale
                self._draw_text(canvas, 9 * scale, y, f"+{hidden} {label}",
                                scale, 9, HUD_MUTED, True)
                y += 19 * scale
        return width, round(y + 10 * scale)

    def _render_surveyor_canvas(self, canvas: tk.Canvas, scale: float, panel: str = "surveyor") -> tuple[int, int]:
        """Dedicated compact expedition instrument; all data is local to Scout."""
        state = self.scout_state()
        survey = state.get("exploration")
        width = round(548 * scale)
        title = ("DSS TARGET DIRECTOR" if panel == "surveyor_dss"
                 else "BODY INTELLIGENCE" if panel == "surveyor_body"
                 else "MONGREL SURVEYOR")
        if panel == "surveyor_dss":
            width = round(525 * scale)
        elif panel == "surveyor_body":
            width = round(505 * scale)
        y = self._draw_title(canvas, title, scale, width)
        if not isinstance(survey, dict):
            self._draw_text(canvas, 10 * scale, y + 6 * scale,
                            "AWAITING LOCAL EXPLORATION DATA", scale, 11, HUD_AMBER, True)
            return width, round(y + 42 * scale)
        system = survey.get("system") if isinstance(survey.get("system"), dict) else {}
        expedition = survey.get("expedition") if isinstance(survey.get("expedition"), dict) else {}
        if panel == "surveyor_dss":
            self._draw_text(canvas, 9 * scale, y,
                            self.clip_line(system.get("name") or "NO SYSTEM FIX", 43),
                            scale, 11, HUD_WHITE, True)
            y += 26 * scale
            advisor = survey.get("mappingAdvisor") if isinstance(survey.get("mappingAdvisor"), dict) else {}
            targets = advisor.get("targets") if isinstance(advisor.get("targets"), list) else []
            priority = next((b for b in targets if isinstance(b, dict)
                         and b.get("firstMappingCandidate") and int(b.get("dssGainMin") or 0) >= 50000), None)
            if priority:
                self._draw_text(canvas, 9 * scale, y,
                                "VALUABLE UNMAPPED · " + self.clip_line(priority.get("name") or "WORLD", 30),
                                scale, 10, HUD_GREEN, True)
                y += 20 * scale
            self._draw_text(canvas, 9 * scale, y,
                            "SCAN CONFIRMED · GAIN / ARRIVAL DISTANCE",
                            scale, 9, HUD_MUTED, True)
            y += 22 * scale
            if not targets:
                self._draw_text(canvas, 9 * scale, y, "NO VALUED MAPPING TARGETS", scale, 12, HUD_AMBER, True)
                y += 27 * scale
                self._draw_text(canvas, 9 * scale, y, "COMPLETE FSS SURVEY TO ACQUIRE TARGETS",
                                scale, 9, HUD_MUTED)
                y += 24 * scale
            for row in targets[:3]:
                if not isinstance(row, dict):
                    continue
                rank = int(row.get("rank") or 0)
                priority = str(row.get("tier") or "low").upper()
                self._draw_text(canvas, 9 * scale, y, f"0{rank}" if rank < 10 else str(rank),
                                scale, 20, HUD_CYAN, True)
                self._draw_text(canvas, 55 * scale, y,
                                self.clip_line(row.get("name") or "UNRESOLVED WORLD", 40),
                                scale, 11, HUD_WHITE, True)
                y += 24 * scale
                dist = row.get("distanceLs")
                distance = f"{dist:,.0f} LS" if isinstance(dist, (int, float)) else "DIST UNKNOWN"
                low, high = row.get("dssGainMin"), row.get("dssGainMax")
                gain = f"+{int(low):,}—{int(high):,} CR" if isinstance(low, (int, float)) and isinstance(high, (int, float)) else "UNVALUED"
                self._draw_text(canvas, 55 * scale, y, gain, scale, 12, HUD_GREEN, True)
                self._draw_text(canvas, width - 9 * scale, y, distance, scale, 10, HUD_CYAN, True, "ne")
                y += 21 * scale
                self._draw_text(canvas, 55 * scale, y, self.clip_line(display_game_label("body",row.get("planetClass")) or "PLANET", 32),
                                scale, 9, HUD_MUTED)
                self._draw_text(canvas, width - 9 * scale, y, priority + " RETURN",
                                scale, 9, HUD_AMBER if priority == "HIGH" else HUD_MUTED, True, "ne")
                y += 19 * scale
                canvas.create_line(9 * scale, y, width - 9 * scale, y, fill=HUD_DIM)
                y += 13 * scale
            extra = max(0, int(advisor.get("eligibleCount") or 0) - 3)
            if extra:
                self._draw_text(canvas, 55 * scale, y, f"{extra} FURTHER CANDIDATES", scale, 9, HUD_MUTED, True)
                y += 23 * scale
            intelligence = survey.get("intelligence") if isinstance(survey.get("intelligence"), dict) else {}
            highlights = intelligence.get("highlights") if isinstance(intelligence.get("highlights"), list) else []
            if intelligence.get("providers"):
                canvas.create_line(9 * scale, y, width - 9 * scale, y, fill=HUD_DIM)
                y += 15 * scale
                self._draw_text(canvas, 9 * scale, y,
                                f"EXTERNAL CHARTS · {int(intelligence.get('catalogedBodies') or 0)} CATALOGED",
                                scale, 9, HUD_CYAN, True)
                y += 21 * scale
                for hint in highlights[:2]:
                    if not isinstance(hint, dict):
                        continue
                    self._draw_text(canvas, 9 * scale, y,
                                    self.clip_line(str(hint.get("name") or "UNKNOWN"), 42),
                                    scale, 9, HUD_WHITE)
                    y += 18 * scale
                self._draw_text(canvas, 9 * scale, y,
                                "CATALOG ONLY · NOT VERIFIED YOUR SCANS", scale, 8, HUD_MUTED)
                y += 20 * scale
            return width, round(y + 6 * scale)
        if panel == "surveyor_body":
            bodies = survey.get("bodies") if isinstance(survey.get("bodies"), list) else []
            status = state.get("status") if isinstance(state.get("status"), dict) else {}
            destination = status.get("destination") if isinstance(status.get("destination"), dict) else {}
            sysaddr = str(system.get("address") or "")
            destination_valid = not destination.get("systemAddress") or str(destination.get("systemAddress")) == sysaddr
            selected_id = destination.get("bodyId") if destination_valid else None
            selected_name = str(destination.get("name") or "").strip().casefold() if destination_valid else ""
            focused = None
            selection = "DESTINATION TARGET"
            for body in bodies:
                if not isinstance(body, dict):
                    continue
                if selected_id is not None and str(body.get("bodyId") or "") == str(selected_id):
                    focused = body
                    break
                if selected_name and str(body.get("name") or "").strip().casefold() == selected_name:
                    focused = body
                    break
            if focused is None:
                focus_id = system.get("lastSurveyedBodyId")
                focused = next((b for b in bodies if isinstance(b, dict) and focus_id is not None
                                and str(b.get("bodyId")) == str(focus_id)), None)
                if focused is None:
                    # A restart may restore saved scans without a current
                    # destination. Show the latest actual journal record,
                    # never invent a targeted body.
                    recent = [b for b in bodies if isinstance(b, dict) and b.get("lastDataAcquiredAt")]
                    focused = max(recent, key=lambda b: str(b.get("lastDataAcquiredAt")), default=None)
                selection = "LAST RECORDED JOURNAL SCAN" if focused else "NO TARGET ACQUIRED"
            if focused is None:
                history = survey.get("eddiscoveryHistory") if isinstance(survey.get("eddiscoveryHistory"), dict) else {}
                historic = history.get("bodies") if isinstance(history.get("bodies"), list) else []
                archived = None
                for old in historic:
                    if not isinstance(old, dict):
                        continue
                    if selected_id is not None and str(old.get("bodyId") or "") == str(selected_id):
                        archived = old
                        break
                    if selected_name and str(old.get("name") or "").casefold() == selected_name:
                        archived = old
                        break
                if archived is None and historic:
                    # Useful default when the selected body is unknown in
                    # EDD: display its highest-value archived body, labelled
                    # historical rather than pretending it's the live target.
                    archived = max((b for b in historic if isinstance(b, dict)),
                                   key=lambda b: int(b.get("estimatedValue") or 0), default=None)
                if archived is not None:
                    self._draw_text(canvas, 9 * scale, y, "EDDISCOVERY ARCHIVE · SOLD STATUS UNKNOWN",
                                    scale, 9, HUD_AMBER, True)
                    y += 21 * scale
                    self._draw_text(canvas, 9 * scale, y,
                                    self.clip_line(archived.get("name") or "HISTORIC BODY", 43),
                                    scale, 13, HUD_WHITE, True)
                    y += 28 * scale
                    self._draw_text(canvas, 9 * scale, y,
                                    self.clip_line(str(archived.get("bodyClass") or "UNCLASSIFIED").upper(), 43),
                                    scale, 10, HUD_CYAN, True)
                    y += 24 * scale
                    archive_status = ("MAPPED IN EDD HISTORY" if archived.get("personallyMapped")
                                      else "MAPPING NOT CONFIRMED IN EDD")
                    self._draw_text(canvas, 9 * scale, y, archive_status, scale, 10, HUD_GREEN, True)
                    y += 22 * scale
                    value = archived.get("estimatedValue")
                    self._draw_text(canvas, 9 * scale, y,
                                    f"ARCHIVED VALUE · {int(value):,} CR" if isinstance(value, (int,float))
                                    else "ARCHIVED VALUE UNAVAILABLE",
                                    scale, 11, HUD_CYAN, True)
                    y += 22 * scale
                    self._draw_text(canvas, 9 * scale, y,
                                    "HISTORICAL SCAN · NOT NEW EXPEDITION CREDIT",
                                    scale, 8, HUD_MUTED)
                    return width, round(y + 25 * scale)
                intel = survey.get("intelligence") if isinstance(survey.get("intelligence"), dict) else {}
                hints = intel.get("reportedBodies") if isinstance(intel.get("reportedBodies"), list) else []
                external = next(
                    (b for b in hints if isinstance(b, dict)
                     and selected_name and str(b.get("name") or "").strip().casefold() == selected_name),
                    None,
                )
                if external:
                    self._draw_text(canvas, 9 * scale, y, "COMMUNITY CATALOG · UNVERIFIED", scale, 9, HUD_AMBER, True)
                    y += 21 * scale
                    self._draw_text(canvas, 9 * scale, y,
                                    self.clip_line(external.get("name") or "CATALOG BODY", 43),
                                    scale, 12, HUD_WHITE, True)
                    y += 24 * scale
                    self._draw_text(canvas, 9 * scale, y,
                                    self.clip_line(display_game_label("body",external.get("class")) or "UNCLASSIFIED", 43),
                                    scale, 10, HUD_CYAN)
                    y += 22 * scale
                    self._draw_text(canvas, 9 * scale, y,
                                    "NO PERSONAL FSS/DSS CLAIM · NO CARTO CREDIT",
                                    scale, 9, HUD_MUTED)
                    return width, round(y + 25 * scale)
                self._draw_text(canvas, 9 * scale, y, "NO BODY TARGET ACQUIRED", scale, 13, HUD_AMBER, True)
                y += 29 * scale
                self._draw_text(canvas, 9 * scale, y, "TARGET A BODY OR PERFORM A FSS SCAN",
                                scale, 9, HUD_MUTED)
                y += 23 * scale
                self._draw_text(canvas, 9 * scale, y, "EXOBIOLOGY TELEMETRY · AWAITING BODY SIGNALS",
                                scale, 9, HUD_MUTED)
                return width, round(y + 25 * scale)
            self._draw_text(canvas, 9 * scale, y, selection, scale, 9, HUD_CYAN, True)
            y += 21 * scale
            self._draw_text(canvas, 9 * scale, y,
                            self.clip_line(focused.get("name") or "UNNAMED BODY", 43),
                            scale, 13, HUD_WHITE, True)
            y += 28 * scale
            cls = str(focused.get("planetClass") or focused.get("starType") or "UNCLASSIFIED BODY")
            self._draw_text(canvas, 9 * scale, y, self.clip_line(cls.upper(), 43), scale, 10, HUD_CYAN, True)
            y += 23 * scale
            atmosphere = str(focused.get("atmosphere") or "").strip()
            atmosphere_type = str(focused.get("atmosphereType") or "").strip()
            if atmosphere and atmosphere.casefold() not in {"none", "no atmosphere"}:
                atmospheric_label = re.sub(r"\s+atmosphere$", "", atmosphere, flags=re.I).upper()
            elif atmosphere_type and atmosphere_type.casefold() not in {"none", "noatmosphere"}:
                atmospheric_label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", atmosphere_type).upper()
            elif atmosphere.casefold() in {"none", "no atmosphere"} or atmosphere_type.casefold() in {"none", "noatmosphere"}:
                atmospheric_label = "NO ATMOSPHERE"
            else:
                atmospheric_label = "ATMOSPHERE UNKNOWN"
            self._draw_text(canvas, 9 * scale, y, "ATMOSPHERE · " + self.clip_line(atmospheric_label, 37),
                            scale, 9, HUD_CYAN if atmospheric_label != "ATMOSPHERE UNKNOWN" else HUD_MUTED, True)
            y += 21 * scale
            distance = focused.get("distanceLs")
            dist = f"{distance:,.0f} LS" if isinstance(distance, (int, float)) else "DISTANCE UNKNOWN"
            self._draw_text(canvas, 9 * scale, y, "ARRIVAL RANGE", scale, 9, HUD_MUTED, True)
            self._draw_text(canvas, width - 9 * scale, y, dist, scale, 10, HUD_WHITE, True, "ne")
            y += 21 * scale
            mapped = bool(focused.get("personallyMapped"))
            self._draw_text(canvas, 9 * scale, y,
                            "DSS SURVEY COMPLETE" if mapped else "DSS SURVEY PENDING",
                            scale, 10, HUD_GREEN if mapped else HUD_AMBER, True)
            y += 24 * scale
            was_discovered, was_mapped = focused.get("wasDiscovered"), focused.get("wasMapped")
            discovered_label = ("DISCOVERED BEFORE YOUR SCAN" if was_discovered is True
                                else "POTENTIAL FIRST DISCOVERY" if was_discovered is False
                                else "DISCOVERY STATUS UNKNOWN")
            mapped_label = ("PREVIOUSLY MAPPED" if was_mapped is True
                            else "POTENTIAL FIRST MAPPING" if was_mapped is False
                            else "PREVIOUS MAPPING UNKNOWN")
            self._draw_text(canvas, 9 * scale, y, discovered_label, scale, 9,
                            HUD_GREEN if was_discovered is False else HUD_MUTED, True)
            y += 20 * scale
            self._draw_text(canvas, 9 * scale, y, mapped_label, scale, 9,
                            HUD_GREEN if was_mapped is False else HUD_MUTED, True)
            y += 22 * scale
            value = focused.get("currentValue")
            self._draw_text(canvas, 9 * scale, y, "CURRENT RECORDED VALUE", scale, 9, HUD_MUTED, True)
            self._draw_text(canvas, width - 9 * scale, y,
                            f"{int(value):,} CR" if isinstance(value, (float, int)) else "UNVALUED",
                            scale, 12, HUD_CYAN, True, "ne")
            y += 28 * scale
            biological = 0
            for signal in focused.get("signals") or []:
                if not isinstance(signal, dict):
                    continue
                kind = str(signal.get("type") or "").casefold()
                if "biolog" in kind:
                    biological += max(0, int(signal.get("count") or 0))
            self._draw_text(canvas, 9 * scale, y, "EXOBIOLOGY · DETECTED BIO SIGNALS", scale, 9, HUD_WHITE, True)
            self._draw_text(canvas, width - 9 * scale, y,
                            f"{biological} DETECTED" if biological else "NONE CONFIRMED",
                            scale, 11, HUD_GREEN if biological else HUD_MUTED, True, "ne")
            y += 22 * scale
            self._draw_text(canvas, 9 * scale, y, "SIGNALS ARE NOT GENETIC SAMPLES OR PAYOUT CLAIMS",
                            scale, 8, HUD_MUTED)
            return width, round(y + 24 * scale)
        active = bool(expedition.get("active"))
        self._draw_text(canvas, 10 * scale, y, self.clip_line(system.get("name") or "UNKNOWN SYSTEM", 49),
                        scale, 13, HUD_WHITE, True)
        y += 25 * scale
        label = "EXPEDITION UNDERWAY" if active else "EXPEDITION STANDBY · PREP FOR LAUNCH"
        if expedition.get("existingDataExcluded") and active:
            label = "PRIOR DATA EXCLUDED · NEW SCANS COUNT"
        self._draw_text(canvas, 10 * scale, y, label, scale, 9,
                        HUD_GREEN if active else HUD_AMBER, True)
        y += 25 * scale
        discovery = str(survey.get("discoveryStatus") or "")
        catalog = survey.get("intelligence") if isinstance(survey.get("intelligence"), dict) else {}
        catalog_status = str(catalog.get("status") or "")
        if discovery == "potential_first_arrival_star":
            survey_alert = "POTENTIAL FIRST ARRIVAL · VERIFY ON CARTOGRAPHICS"
            survey_color = HUD_GREEN
        elif discovery == "previously_discovered_arrival_star":
            survey_alert = "ARRIVAL STAR PREVIOUSLY DISCOVERED"
            survey_color = HUD_MUTED
        elif catalog.get("catalogedBodies"):
            survey_alert = "COMMUNITY CHART EXISTS · BODY CLAIMS UNVERIFIED"
            survey_color = HUD_CYAN
        elif catalog_status == "not_in_queried_catalogs":
            survey_alert = "NO COMMUNITY BODY RECORD · FIRST DISCOVERY UNCONFIRMED"
            survey_color = HUD_AMBER
        elif catalog_status == "providers_unavailable":
            survey_alert = "COMMUNITY CHARTS OFFLINE · DISCOVERY UNCONFIRMED"
            survey_color = HUD_AMBER
        else:
            survey_alert = "DISCOVERY STATUS UNCONFIRMED"
            survey_color = HUD_MUTED
        self._draw_text(canvas, 10 * scale, y, survey_alert, scale, 9, survey_color, True)
        y += 23 * scale
        canvas.create_line(10 * scale, y, (width / 2) - 10 * scale, y,
                           fill=HUD_DIM, width=max(1, round(scale)))
        canvas.create_line((width / 2) + 8 * scale, y, width - 10 * scale, y,
                           fill=HUD_DIM, width=max(1, round(scale)))
        y += 9 * scale
        half = width / 2
        self._draw_text(canvas, 10 * scale, y, "CURRENT SYSTEM · OBSERVED", scale, 9, HUD_MUTED, True)
        self._draw_text(canvas, half + 8 * scale, y, "EXPEDITION · SINCE START", scale, 9, HUD_MUTED, True)
        y += 18 * scale
        current = survey.get("currentSystemEstimate")
        history = survey.get("eddiscoveryHistory") if isinstance(survey.get("eddiscoveryHistory"), dict) else {}
        using_edd = current is None and bool(history.get("verifiedSystemIdentity")) and bool(history.get("bodyCount"))
        if using_edd:
            current = history.get("estimatedHistoricalValue")
        earnings = expedition.get("estimate") if active else None
        self._draw_text(canvas, 10 * scale, y,
                        f"{int(current):,} CR" if isinstance(current, (int, float)) else "INSUFFICIENT DATA",
                        scale, 18 if isinstance(current, (int, float)) else 11, HUD_CYAN, True)
        self._draw_text(canvas, half + 8 * scale, y,
                        f"{int(earnings):,} CR" if isinstance(earnings, (int, float)) else "NOT STARTED",
                        scale, 18 if active else 11, HUD_GREEN if active else HUD_MUTED, True)
        y += 31 * scale
        self._draw_text(canvas, 10 * scale, y,
                        "HISTORICAL EDD · MAY BE SOLD" if using_edd else
                        "May include previously sold scans", scale, 8, HUD_MUTED)
        self._draw_text(canvas, half + 8 * scale, y,
                        "Newly charted data · provisional" if active else "Awaiting expedition launch",
                        scale, 8, HUD_MUTED)
        y += 24 * scale
        bio = expedition.get("exobiology") if isinstance(expedition.get("exobiology"), dict) else {}
        self._draw_text(canvas, 10 * scale, y, "EXOBIOLOGY · EXPEDITION", scale, 9, HUD_CYAN, True)
        if active:
            self._draw_text(canvas, width - 10 * scale, y,
                            f"{int(bio.get('completedSpecies') or 0)} COMPLETE",
                            scale, 9, HUD_GREEN, True, "ne")
        y += 20 * scale
        if active:
            self._draw_text(canvas, 10 * scale, y,
                            f"COMPLETED BASE  ~{int(bio.get('estimatedBase') or 0):,} CR",
                            scale, 10, HUD_WHITE, True)
            y += 20 * scale
            potential = int(bio.get("potentialTotal") or 0)
            self._draw_text(canvas, 10 * scale, y,
                            f"POSSIBLE FIRST-LOG TOTAL  ~{potential:,} CR",
                            scale, 10, HUD_GREEN, True)
            y += 20 * scale
            self._draw_text(canvas, 10 * scale, y,
                            f"VISTA SALES DURING EXPEDITION  {int(bio.get('confirmedVistaSales') or 0):,} CR",
                            scale, 9, HUD_MUTED)
            y += 18 * scale
        else:
            self._draw_text(canvas, 10 * scale, y, "START EXPEDITION TO TRACK BIO RETURNS",
                            scale, 9, HUD_MUTED)
            y += 20 * scale
        y += 9 * scale
        canvas.create_line(10 * scale, y, width - 10 * scale, y, fill=HUD_DIM)
        y += 12 * scale
        scanned = max(0, int(survey.get("personallyScannedBodies") or 0))
        total = system.get("bodyCount")
        total = total if type(total) is int and total > 0 else 0
        mapped = max(0, int(survey.get("personallyMappedBodies") or 0))
        self._draw_text(canvas, 10 * scale, y, "FSS COVERAGE", scale, 10, HUD_WHITE, True)
        count_mismatch = bool(total and scanned > total)
        coverage = (f"{scanned} JOURNAL SCANS · {total} FSS BODIES"
                    if count_mismatch else f"{scanned} / {total if total else '?'} BODIES")
        self._draw_text(canvas, width - 10 * scale, y,
                        coverage, scale, 10 if not count_mismatch else 9, HUD_AMBER if count_mismatch else HUD_CYAN, True, "ne")
        y += 19 * scale
        self._draw_progress(canvas, 10 * scale, y, width - 20 * scale,
                            min(100, scanned / total * 100) if total else 0, scale)
        y += 19 * scale
        if count_mismatch:
            self._draw_text(canvas, 10 * scale, y,
                            "COUNT DISAGREEMENT · SCAN HISTORY / FSS NEED REVIEW",
                            scale, 8, HUD_AMBER)
            y += 16 * scale
        self._draw_text(canvas, 10 * scale, y, f"DSS MAPPED  {mapped}", scale, 10, HUD_WHITE, True)
        self._draw_text(canvas, width - 10 * scale, y,
                        f"FIRST DISCOVERY CANDIDATES  {int(survey.get('potentialFirstBodies') or 0)}",
                        scale, 9, HUD_MUTED, True, "ne")
        return width, round(y + 15 * scale)

    def _render_generic_canvas(self, canvas: tk.Canvas, panel_id: str, scale: float) -> tuple[int, int]:
        text = self.panel_texts().get(panel_id, "")
        lines = text.splitlines()
        title = lines[0] if lines else PANEL_TITLES.get(panel_id, panel_id.upper())
        widths = {"bounties": 350, "trade": 500, "scoutboard": 500, "notes": 500, "surface": 480, "surveyor": 510}
        width = round(widths.get(panel_id, 440) * scale)
        y = self._draw_title(canvas, title, scale, width)
        for line in lines[1:]:
            if not line:
                y += 7 * scale
                continue
            color = HUD_WHITE
            bold = False
            upper = line.upper()
            if "UNCLAIMED" in upper or "NO ACTIVE SITE" in upper:
                color, bold = HUD_CYAN, True
            if any(word in upper for word in ("DEGRADED", "UNAVAILABLE", "PRIORITY", "YOUR CLAIM")):
                color, bold = HUD_AMBER, True
            self._draw_text(canvas, 8 * scale, y, line, scale, 10, color, bold, "nw", width - 16 * scale)
            y += 17 * scale
        return width, round(y + 7 * scale)

    def _render_navigation_panel(self, canvas: tk.Canvas, scale: float, panel: str, flash_on: bool) -> tuple[int, int]:
        """Independent navigation instruments. Data comes from Scout's existing
        local HUD snapshot; rendering never starts a cloud polling loop."""
        state = self.scout_state()
        nav = state.get("navigation") if isinstance(state.get("navigation"), dict) else {}
        feed = state.get("siteFeed") if isinstance(state.get("siteFeed"), dict) else {}
        route = feed.get("navigationRoute") if isinstance(feed.get("navigationRoute"), dict) else {}
        waypoints = route.get("waypoints") if isinstance(route.get("waypoints"), list) else []
        current = str((state.get("system") or {}).get("name") or "UNKNOWN SYSTEM")
        observation_fresh = self._route_observation_fresh(state)
        matching_route = bool(route.get("id")) and route.get("id") == nav.get("routeId")
        active = observation_fresh and matching_route and bool(nav.get("active")) and bool(waypoints)
        next_system = str(nav.get("nextSystem") or "")
        idx = int(nav.get("waypointIndex") or 0)
        width = round((530 if panel in {"navsteps", "navscout"} else 465) * scale)
        title = PANEL_TITLES.get(panel, "NAVIGATION")
        y = self._draw_title(canvas, title, scale, width)
        saved = state.get("savedNavigation")
        stale_route = (nav.get("active") or nav.get("completed") or bool(waypoints)) and (
            not observation_fresh or (nav.get("active") and not matching_route))
        if stale_route and not isinstance(saved,dict):
            saved = {**nav, "waypoints":waypoints if matching_route else [],
                     "destination":nav.get("destination") or route.get("destination")}
        if panel in {"navcourse","navsteps","navsignal","navfuel"} and not observation_fresh and not isinstance(saved,dict):
            self._draw_text(canvas,8*scale,y,"NAVIGATION UNVERIFIED · SCOUT DATA STALE",scale,10,HUD_AMBER,True)
            return width,int(y+25*scale)
        if isinstance(saved,dict) and panel in {"navcourse","navsteps","navsignal","navfuel"} and (stale_route or not active):
            self._draw_text(canvas,8*scale,y,"SAVED FLIGHT PLAN · ACTIVATION UNVERIFIED",scale,10,HUD_AMBER,True)
            y += 23*scale
            if panel == "navcourse":
                self._draw_text(canvas,8*scale,y,self.clip_line("DEST  "+str(saved.get("destination") or ""),52),scale,11,HUD_CYAN)
                y += 21*scale
                self._draw_text(canvas,8*scale,y,self.clip_line("SAVED NEXT  "+str(saved.get("nextSystem") or "—"),52),scale,10,HUD_WHITE)
                y += 21*scale
            elif panel == "navsteps":
                saved_rows = saved.get("waypoints") or []
                start = int(saved.get("waypointIndex") or 0)+1
                for offset, row in enumerate(saved_rows[start:start+6],start=start):
                    self._draw_text(canvas,8*scale,y,self.clip_line(f"{offset:02d}  "+str(row.get("system") or ""),55),scale,10,HUD_WHITE)
                    y += 20*scale
            self._draw_text(canvas,8*scale,y,"PROGRESS FROZEN · VERIFY ROUTE WHEN ONLINE",scale,9,HUD_AMBER)
            return width,int(y+25*scale)

        if panel == "navcourse":
            self._draw_text(canvas, 8 * scale, y, "DESTINATION REACHED" if nav.get("completed") else "ROUTE ACTIVE" if active else "NAVIGATION STANDBY", scale, 10, HUD_GREEN if active or nav.get("completed") else HUD_MUTED, True)
            y += 21 * scale
            self._draw_text(canvas, 8 * scale, y, self.clip_line(next_system if active else str(nav.get("destination") or "NO ACTIVE ROUTE") if nav.get("completed") else "NO ACTIVE ROUTE", 41), scale, 15, HUD_CYAN if active or nav.get("completed") else HUD_MUTED, True)
            y += 28 * scale
            if active:
                self._draw_text(canvas, 8 * scale, y, self.clip_line("DEST  " + str(route.get("destination") or ""), 52), scale, 10, HUD_WHITE)
                y += 20 * scale
                estimate=nav.get("estimatedRemainingJumps")
                counter=f"REMAINING {max(0,int(nav.get('remainingTargets') or 0))} TARGETS"
                if type(estimate) is int:
                    counter+=f" · ~{estimate} PLANNED JUMPS"
                self._draw_text(canvas, 8 * scale, y, counter, scale, 10, HUD_AMBER, True)
                y += 21 * scale
            self._draw_text(canvas, 8 * scale, y, self.clip_line("CURRENT  " + current, 56), scale, 9, HUD_MUTED)
            y += 18 * scale
            if active:
                self._draw_text(canvas, 8 * scale, y, "GALAXY MAP: PASTE WAYPOINT; GAME PLOTS HOPS", scale, 8, HUD_MUTED)
                y += 17 * scale

        elif panel == "navsteps":
            if not active:
                self._draw_text(canvas, 8 * scale, y, "START A ROUTE FROM THE IPAD CONTROL", scale, 10, HUD_MUTED)
                y += 24 * scale
            else:
                self._draw_text(canvas, 8 * scale, y, f"{'GALAXY JUMPS' if route.get('routeType')=='galaxy_exact_jumps' else 'NEUTRON REPLOT POINTS'} · {len(waypoints) - 1} TARGETS", scale, 9, HUD_MUTED, True)
                y += 22 * scale
                for offset, step in enumerate(waypoints[idx + 1: idx + 7], start=idx + 1):
                    if not isinstance(step, dict):
                        continue
                    star = "N" if step.get("neutron") else "F" if step.get("fuelStop") else "·"
                    name = str(step.get("system") or "")
                    selected = offset == idx + 1
                    self._draw_text(canvas, 8 * scale, y, f"{offset:02d}", scale, 10, HUD_CYAN if selected else HUD_MUTED, True)
                    self._draw_text(canvas, 47 * scale, y, self.clip_line(name, 47), scale, 10, HUD_WHITE if selected else HUD_MUTED, selected, "nw", (width - 90 * scale))
                    self._draw_text(canvas, width - 8 * scale, y, star, scale, 10, HUD_AMBER if star == "N" else HUD_GREEN if star == "F" else HUD_MUTED, True, "ne")
                    y += 25 * scale
                if len(waypoints) > idx + 7:
                    self._draw_text(canvas, 8 * scale, y, f"+ {len(waypoints) - idx - 7} MORE · FULL MANIFEST ON IPAD", scale, 9, HUD_CYAN)
                    y += 21 * scale

        elif panel == "navsignal":
            with self.lock:
                cue = dict(self.navigation_arrival or {})
            fresh = (active or nav.get("completed")) and cue.get("routeId") == nav.get("routeId") and time.monotonic() - float(cue.get("atMonotonic") or 0) < 9
            if fresh:
                kind = str(cue.get("kind") or "waypoint")
                title_line = "DESTINATION REACHED" if nav.get("completed") else "NEUTRON WAYPOINT REACHED" if kind == "neutron" else "FUEL STOP REACHED" if kind == "fuel" else "WAYPOINT REACHED"
                color = HUD_AMBER if kind == "neutron" else HUD_GREEN if kind == "fuel" else HUD_CYAN
                self._draw_text(canvas, 8 * scale, y, title_line if flash_on else "◆ " + title_line + " ◆", scale, 16, color if flash_on else HUD_WHITE, True)
                y += 31 * scale
                self._draw_text(canvas, 8 * scale, y, self.clip_line(str(cue.get("system") or ""), 52), scale, 11, HUD_WHITE, True)
                y += 24 * scale
                copy_text = ("AUTO COPY ENABLED" if self._route_copy_enabled(state) else "COPY NEXT WAYPOINT MANUALLY") if next_system else "ROUTE COMPLETED" if nav.get("completed") else "ROUTE MILESTONE CONFIRMED"
                self._draw_text(canvas, 8 * scale, y, copy_text, scale, 9, HUD_GREEN)
                y += 18 * scale
            else:
                self._draw_text(canvas, 8 * scale, y, "AWAITING NEXT ROUTE WAYPOINT" if active else "NO ACTIVE ROUTE CUES", scale, 11, HUD_MUTED, True)
                y += 25 * scale
                self._draw_text(canvas, 8 * scale, y, "NEUTRON ARRIVAL FLASHES FOR 9 SECONDS", scale, 8, HUD_MUTED)
                y += 20 * scale
            self._draw_text(canvas, 8 * scale, y, "SCHEDULED FUEL STOP SIGNALS ENABLED" if route.get("routeType")=="galaxy_exact_jumps" else "FUEL STOP CUES REQUIRE GALAXY ROUTING", scale, 8, HUD_AMBER)
            y += 18 * scale

        elif panel == "navfuel":
            ship = state.get("ship") or {}
            status = state.get("status") or {}
            main = status.get("fuelMain")
            reserve = status.get("fuelReserve")
            fuel_text = _instrument_fuel(main, reserve)
            self._draw_text(canvas, 8 * scale, y, f"FUEL ON BOARD  {fuel_text}" if fuel_text != "—" else "FUEL QUANTITY UNAVAILABLE", scale, 12, HUD_WHITE, True)
            y += 27 * scale
            rng = ship.get("currentJumpRange")
            self._draw_text(canvas, 8 * scale, y, f"CURRENT RANGE  {rng:.2f} LY" if isinstance(rng, (int, float)) else "CURRENT RANGE UNAVAILABLE", scale, 10, HUD_CYAN, True)
            y += 23 * scale
            next_fuel=str(nav.get("nextFuelStop") or "") if active else ""
            waiting=active and bool(nav.get("refuelPending"))
            self._draw_text(canvas, 8 * scale, y, "REFUEL NOW · HOLD ROUTE" if waiting else self.clip_line("NEXT FUEL STOP  "+next_fuel if next_fuel else "NEXT FUEL STOP  NOT SCHEDULED", 51), scale, 10, HUD_RED if waiting else HUD_AMBER, True)
            y += 23 * scale
            self._draw_text(canvas, 8 * scale, y, "Full tank required before the next jump." if waiting else "Fuel-stop planning requires Galaxy mode.", scale, 9, HUD_MUTED)
            y += 20 * scale

        elif panel == "navscout":
            scout = feed.get("scout") if isinstance(feed.get("scout"), dict) else {}
            summary = scout.get("summary") if isinstance(scout.get("summary"), dict) else {}
            if not scout:
                self._draw_text(canvas, 8 * scale, y, "SCOUT FEED UNAVAILABLE", scale, 10, HUD_MUTED)
                y += 25 * scale
            else:
                self._draw_text(canvas, 8 * scale, y, f"OPEN {int(summary.get('available') or 0)}  ·  CLAIMED {int(summary.get('claimed') or 0)}  ·  PRIORITY {int(summary.get('priority') or 0)}", scale, 10, HUD_CYAN, True)
                y += 24 * scale
                for job in (scout.get("jobs") if isinstance(scout.get("jobs"), list) else [])[:4]:
                    if not isinstance(job, dict):
                        continue
                    self._draw_text(canvas, 8 * scale, y, self.clip_line(str(job.get("system") or "Unknown"), 44), scale, 10, HUD_WHITE)
                    self._draw_text(canvas, width - 8 * scale, y, f"{float(job.get('rewardMillions') or 0):g}M", scale, 10, HUD_GREEN, True, "ne")
                    y += 22 * scale
                self._draw_text(canvas, 8 * scale, y, "FULL BOARD / NEAREST SCOUT JOBS ON IPAD", scale, 8, HUD_MUTED)
                y += 18 * scale

        return width, round(y + 8 * scale)


    def _render_carrier_journey_canvas(self, canvas: tk.Canvas, scale: float, flash_on: bool) -> tuple[int, int]:
        journey = self.carrier_journey_snapshot()
        width = round(510 * scale)
        y = self._draw_title(canvas, "FLEET CARRIER DIRECTOR", scale, width)
        if not journey or journey.get("status") == "ended":
            self._draw_text(canvas, 10 * scale, y, "NO ACTIVE CARRIER ROUTE", scale, 11, HUD_MUTED, True)
            y += 24 * scale
            live = self.carrier_live_snapshot()
            status = live.get("status")
            if status != "unknown":
                self._draw_text(canvas, 10 * scale, y, "STATUS", scale, 9, HUD_MUTED, True)
                y += 18 * scale
                self._draw_text(canvas, 10 * scale, y, self.clip_line(str(live.get("label") or "UNKNOWN"), 61), scale, 11, HUD_AMBER, True)
                y += 23 * scale
                if status == "plotted":
                    seconds = int(live.get("padRemainingSeconds") or 0)
                    m, ss = divmod(seconds, 60)
                    self._draw_text(canvas, 10 * scale, y, f"PAD LOCKDOWN IN {m:02d}:{ss:02d} · EST.", scale, 10, HUD_AMBER, True)
                    y += 20 * scale
                elif live.get("padStatus") == "locked":
                    self._draw_text(canvas, 10 * scale, y, "PADS LOCKED · NO DOCKING (EST.)", scale, 10, HUD_AMBER, True)
                    y += 20 * scale
            return width, round(y + 9 * scale)
        completed, total = journey["completedJumps"], journey["totalJumps"]
        paused = journey.get("paused")
        state = "ROUTE COMPLETED" if journey.get("status") == "completed" else "ROUTE PAUSED" if paused else "ROUTE ACTIVE"
        self._draw_text(canvas, 10 * scale, y, state + f"  ·  {completed}/{total} JUMPS", scale, 11, HUD_GREEN if state == "ROUTE COMPLETED" else HUD_AMBER if paused else HUD_CYAN, True)
        y += 24 * scale
        live_destination = self.carrier_live_snapshot()
        new_target = (live_destination.get("destinationSystem") or "") if live_destination.get("status") in {"plotted", "lockdown", "transit", "estimated_cooldown"} else ""
        next_label = ("CARRIER TARGET  " + new_target if journey.get("status") == "completed" and new_target
                      else "NEXT  " + str(journey.get("nextSystem") or "DESTINATION REACHED"))
        self._draw_text(canvas, 10 * scale, y, self.clip_line(next_label, 52), scale, 13, HUD_WHITE, True)
        y += 29 * scale
        self._draw_text(canvas, 10 * scale, y, f"REMAINING  {journey['remainingJumps']} JUMPS · {journey['remainingDistance']:,.0f} LY", scale, 10, HUD_CYAN, True)
        y += 22 * scale
        self._draw_text(canvas, 10 * scale, y, f"TRITIUM  ~{journey['estimatedTritiumRemaining']:,.0f} t REQUIRED (EST.)", scale, 10, HUD_MUTED)
        y += 29 * scale
        # Separate status heading prevents "STATUS ESTIMATED READY" from
        # reading as one unbroken sentence on the transparent HUD.
        self._draw_text(canvas, 10 * scale, y, "STATUS", scale, 9, HUD_MUTED, True)
        y += 18 * scale
        # Live owner-carrier phases always outrank the journey's last cooldown.
        # A new jump may be plotted AFTER the selected route reached 2/2.
        live = self.carrier_live_snapshot()
        has_live = live.get("status") != "unknown"
        cooldown = live if has_live else (journey.get("cooldown") or {})
        status = cooldown.get("status")
        remaining = max(0, int(cooldown.get("remainingSeconds") or 0))
        hours, rem = divmod(remaining, 3600)
        minutes, secs = divmod(rem, 60)
        clock = f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"
        color = HUD_AMBER
        if has_live:
            label = str(live.get("label") or "UNKNOWN")
            if status in {"plotted", "lockdown", "transit", "estimated_cooldown", "cooldown"}:
                label += " · " + clock
            elif status in {"ready", "estimated_ready"}:
                color = HUD_GREEN if not cooldown.get("flashReady") or flash_on else HUD_WHITE
            elif status == "cancelled":
                color = HUD_MUTED
        elif status in {"scheduled", "jump_expected", "estimated_cooldown"}:
            label = {
                "scheduled": "JUMP PLOTTED",
                "jump_expected": "IN TRANSIT (EST.)",
                "estimated_cooldown": "CARRIER COOLDOWN (EST.)",
            }[status] + " · " + clock
        elif status in {"estimated_ready", "ready"}:
            label = ("ESTIMATED READY · VERIFY CARRIER" if status == "estimated_ready"
                     else "COOLDOWN COMPLETE · READY TO JUMP")
            color = HUD_GREEN if not cooldown.get("flashReady") or flash_on else HUD_WHITE
        elif status == "cooldown":
            label = "CARRIER COOLDOWN · " + clock
        else:
            label = "AWAITING CARRIER ACTIVITY"
            color = HUD_MUTED
        self._draw_text(canvas, 10 * scale, y, self.clip_line(label, 62), scale, 11, color, True)
        y += 23 * scale
        if has_live and live.get("padStatus") == "upcoming":
            seconds = max(0, int(live.get("padRemainingSeconds") or 0))
            h, rem = divmod(seconds, 3600)
            m, ss = divmod(rem, 60)
            countdown = f"{h:02d}:{m:02d}:{ss:02d}" if h else f"{m:02d}:{ss:02d}"
            pad_text = "PAD LOCKDOWN IN " + countdown + " · EST."
            self._draw_text(canvas, 10 * scale, y, pad_text, scale, 10, HUD_AMBER, True)
            y += 20 * scale
        elif has_live and live.get("padStatus") == "locked":
            self._draw_text(canvas, 10 * scale, y, "PADS LOCKED · NO DOCKING (EST.)", scale, 10, HUD_AMBER, True)
            y += 20 * scale
        if cooldown.get("estimated"):
            note, note_color = "TIMES BASED ON JOURNAL SCHEDULE · UNVERIFIED", HUD_MUTED
        elif journey.get("completedVia") == "manual" and completed and not has_live:
            note, note_color = "COOLDOWN ESTIMATED FROM MANUAL CONFIRM TIME", HUD_AMBER
        elif status in {"cooldown", "ready"} and completed:
            note, note_color = "COOLDOWN FROM CONFIRMED CARRIER JUMP", HUD_MUTED
        else:
            note, note_color = "", HUD_MUTED
        if note:
            self._draw_text(canvas, 10 * scale, y, note, scale, 8, note_color)
            y += 15 * scale
        return width, round(y + 9 * scale)

    def _render_panel_canvas(self, panel_id: str, canvas: tk.Canvas, scale: float, flash_on: bool) -> None:
        canvas.delete("all")
        if panel_id == "own":
            width, height = self._render_own_canvas(canvas, scale)
        elif panel_id == "target":
            width, height = self._render_target_canvas(canvas, scale, flash_on)
        elif panel_id == "subsystems":
            width, height = self._render_loadout_canvas(canvas, scale)
        elif panel_id == "cargo":
            width, height = self._render_cargo_canvas(canvas, scale)
        elif panel_id == "colonization":
            width, height = self._render_colonization_canvas(canvas, scale)
        elif panel_id == "surface":
            width, height = self._render_surface_canvas(canvas, scale)
        elif panel_id == "miningintel":
            width, height = self._render_miningintel_canvas(canvas, scale)
        elif panel_id == "miningsession":
            width, height = self._render_mining_session_canvas(canvas, scale)
        elif panel_id in {"surveyor", "surveyor_dss", "surveyor_body"}:
            width, height = self._render_surveyor_canvas(canvas, scale, panel_id)
        elif panel_id == "surveyor_alert":
            width, height = self._render_surveyor_alert_canvas(canvas, scale, flash_on)
        elif panel_id == "surveyor_log":
            width, height = self._render_surveyor_log_canvas(canvas, scale, flash_on)
        elif panel_id == "surveyor_bio":
            width, height = self._render_exobiology_canvas(canvas, scale)
        elif panel_id == "mission":
            width, height = self._render_mission_canvas(canvas, scale)
        elif panel_id == "trade":
            width, height = self._render_trade_canvas(canvas, scale)
        elif panel_id == "scoutboard":
            width, height = self._render_scoutboard_canvas(canvas, scale)
        elif panel_id == "scoutnearby":
            width, height = self._render_scoutnearby_canvas(canvas, scale)
        elif panel_id == "navcarrier":
            width, height = self._render_carrier_journey_canvas(canvas, scale, flash_on)
        elif panel_id in {"navcourse", "navsteps", "navsignal", "navfuel", "navscout"}:
            width, height = self._render_navigation_panel(canvas, scale, panel_id, flash_on)
        elif panel_id == "alerts":
            width, height = self._render_alerts_canvas(canvas, scale, flash_on)
        elif panel_id == "orderalerts":
            width, height = self._render_orderalerts_canvas(canvas, scale, flash_on)
        else:
            width, height = self._render_generic_canvas(canvas, panel_id, scale)
        canvas.configure(width=max(40, width), height=max(24, height))

    def _layout_revision(self) -> int:
        with self.lock:
            return self.layout_revision

    def refresh_ui(self) -> None:
        if not self.root:
            return
        if self.exit_for_update.is_set():
            try:
                self.root.destroy()
            finally:
                self.root = None
            return
        try:
            self._apply_update_status_ui()
            self._refresh_pairing_label()
            with self.lock:
                status = scout_desktop_status(self.snapshot.connected,
                    getattr(self,"_scout_wait_kind","waiting"),
                    getattr(self,"_presentation_pause_until",None), time.monotonic())
            if self.status_label:
                problem = getattr(self.store, "storage_problem", "")
                self.status_label.config(text=status+("\n"+problem if problem else ""))
            with self.store.lock:
                profile = str(self.store.data.get("profile", "combat"))
            if self.profile_label:
                self.profile_label.config(text="Profile: "+("ON FOOT" if profile=="onfoot" else profile.upper()))

            layout = self.layout_snapshot()
            locked = bool(layout.get("locked"))
            master_visible = bool(layout.get("masterVisible"))
            revision = self._layout_revision()
            scan_state = self.scan_status_snapshot()
            hide_for_capture = scan_state.get("phase") == "capturing"
            flash_on = int(time.monotonic() * 4) % 2 == 0
            for panel_id, info in self.panel_windows.items():
                panel_cfg = layout["panels"][panel_id]
                active_for_profile = profile in (panel_cfg.get("profiles") or [])
                should_show = master_visible and active_for_profile and bool(panel_cfg.get("visible", True)) and not hide_for_capture
                if panel_id == "colonization":
                    cart = self.snapshot.data.get("colonization") or {}
                    mode = cart.get("mode", "continuous")
                    should_show = should_show and bool(cart.get("enabled")) and (mode == "continuous" or (mode == "automatic" and bool(cart.get("autoVisible"))))
                # No empty warning window: it appears only for live, local
                # events and disappears when leaving the system.
                if should_show and panel_id in {"surveyor_alert", "surveyor_log"}:
                    with self.lock:
                        observation = self.snapshot.data.get("exploration") if isinstance(self.snapshot.data, dict) else None
                        events = observation.get("explorationAlerts") if isinstance(observation, dict) else None
                    # The prominent window is strictly major-only. Body-discovery
                    # rows stay in the discovery log, never an empty main header.
                    if panel_id == "surveyor_alert":
                        should_show = bool(events and any(
                            isinstance(row, dict) and row.get("kind") in
                            {"first_discovery_system", "hmc_bio"} for row in events))
                    else:
                        should_show = bool(events and any(
                            isinstance(row, dict) and row.get("kind") in
                            {"first_discovery_system", "first_discovery_body", "hmc_bio"}
                            for row in events))
                window = info["window"]
                if not should_show:
                    if panel_id == "surface":
                        self._notify_surface_preview()
                    try:
                        window.withdraw()
                    except Exception:
                        pass
                    continue

                try:
                    window.deiconify()
                except Exception:
                    if panel_id == "surface":
                        self._notify_surface_preview()
                    continue

                scale = float(panel_cfg.get("scale") or 1.0) * HUD_RENDER_SCALE
                try:
                    self._render_panel_canvas(panel_id, info["body"], scale, flash_on)
                    info["renderError"] = ""
                    info["renderErrorType"] = ""
                    # Record rendered width on the GUI thread; recovery endpoints
                    # never call Tk from the controller's HTTP worker.
                    info["recoveryWidth"] = max(int(float(info["body"].cget("width"))),
                                                info["header"].winfo_reqwidth() if not locked else 0)
                except Exception as exc:
                    # A malformed/live-data edge case in one renderer must never
                    # kill the global 200 ms HUD refresh loop or freeze controls.
                    info["renderError"] = str(exc)[:160]
                    info["renderErrorType"] = type(exc).__name__
                    if panel_id == "surface":
                        self._notify_surface_preview()

                if info.get("appliedLocked") != locked:
                    try:
                        self._apply_panel_edit_mode(panel_id, locked)
                        info["appliedLocked"] = locked
                    except Exception:
                        pass
                if panel_id == "colonization" and not info.get("dragOffset") and not info.get("renderError"):
                    try:
                        # Canvas requested width is available immediately after
                        # rendering, unlike winfo_width (which can lag a frame).
                        width = int(float(info["body"].cget("width")))
                        if not locked:
                            width = max(width, info["header"].winfo_reqwidth()) + 2
                        x, right_edge = colonization_panel_geometry(panel_cfg, width)
                        y = int(panel_cfg["y"])
                        if "rightEdge" not in panel_cfg:
                            self.save_panel_position(panel_id, x, y, right_edge=right_edge)
                        target = (x, y, width)
                        if info.get("appliedCartGeometry") != target or info.get("appliedRevision") != revision:
                            window.geometry(f"+{x}+{y}")
                            info["appliedCartGeometry"] = target
                            info["appliedRevision"] = revision
                    except Exception:
                        pass
                elif panel_id != "colonization" and info.get("appliedRevision") != revision:
                    try:
                        window.geometry(f"+{int(panel_cfg['x'])}+{int(panel_cfg['y'])}")
                        info["appliedRevision"] = revision
                    except Exception:
                        pass
        finally:
            # Always keep the desktop HUD responsive even if an unexpected
            # renderer/data error escapes the per-panel guards above.
            if self.root:
                try:
                    self.root.after(200, self.refresh_ui)
                except Exception:
                    pass

    def toggle_overlay(self) -> None:
        layout = self.layout_snapshot()
        self.set_master_overlay(not bool(layout.get("masterVisible")))

    def toggle_layout_lock(self) -> None:
        layout = self.layout_snapshot()
        self.set_layout_locked(not bool(layout.get("locked")))

    def _set_clickthrough(self, window: tk.Toplevel, enabled: bool) -> None:
        if os.name != "nt":
            return
        try:
            window.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
            style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
            transparent = 0x00000020
            layered = 0x00080000
            toolwindow = 0x00000080
            noactivate = 0x08000000
            style |= layered | toolwindow
            if enabled:
                style |= transparent | noactivate
            else:
                style &= ~transparent
                style &= ~noactivate
            ctypes.windll.user32.SetWindowLongW(hwnd, -20, style)
        except Exception:
            pass

    def _apply_panel_edit_mode(self, panel_id: str, locked: bool) -> None:
        info = self.panel_windows.get(panel_id)
        if not info:
            return
        window = info["window"]
        header = info["header"]
        frame = info["frame"]
        body = info["body"]
        if locked:
            header.pack_forget()
            frame.config(bg="black", highlightthickness=0)
        else:
            header.pack(fill="x", before=body)
            frame.config(bg="#16303b", highlightbackground="#56d7ef", highlightthickness=1)
        self._set_clickthrough(window, locked)

    def _begin_panel_drag(self, panel_id: str, event: Any) -> None:
        if self.layout_snapshot().get("locked"):
            return
        info = self.panel_windows.get(panel_id)
        if not info:
            return
        window = info["window"]
        info["dragOffset"] = (event.x_root - window.winfo_x(), event.y_root - window.winfo_y())

    def _drag_panel(self, panel_id: str, event: Any) -> None:
        if self.layout_snapshot().get("locked"):
            return
        info = self.panel_windows.get(panel_id)
        if not info:
            return
        offset = info.get("dragOffset")
        if not offset:
            return
        x = int(event.x_root - offset[0])
        y = int(event.y_root - offset[1])
        info["window"].geometry(f"+{x}+{y}")

    def _end_panel_drag(self, panel_id: str, event: Any) -> None:
        info = self.panel_windows.get(panel_id)
        if not info:
            return
        window = info["window"]
        if panel_id == "colonization":
            # A drag deliberately moves the anchor; ordinary cargo changes do not.
            self.save_panel_position(panel_id, window.winfo_x(), window.winfo_y(),
                                     right_edge=window.winfo_x() + window.winfo_width())
            info["appliedCartGeometry"] = None
        else:
            self.save_panel_position(panel_id, window.winfo_x(), window.winfo_y())
        info["dragOffset"] = None

    def _create_panel_window(self, panel_id: str) -> None:
        if not self.root:
            return
        layout = self.layout_snapshot()
        panel_cfg = layout["panels"][panel_id]
        window = tk.Toplevel(self.root)
        window.title(f"Mongrel HUD - {PANEL_TITLES[panel_id]}")
        window.overrideredirect(True)
        window.geometry(f"+{int(panel_cfg['x'])}+{int(panel_cfg['y'])}")
        window.attributes("-topmost", True)
        window.configure(bg="black")
        try:
            window.attributes("-transparentcolor", "black")
        except tk.TclError:
            window.attributes("-alpha", 0.90)

        frame = tk.Frame(window, bg="black", highlightthickness=0)
        frame.pack(fill="both", expand=True)
        header = tk.Label(frame, text=f"  {PANEL_TITLES[panel_id]}  · DRAG TO MOVE", anchor="w", bg="#16303b", fg="#56d7ef", font=("Segoe UI", 9, "bold"), padx=5, pady=4)
        body = tk.Canvas(frame, width=320, height=100, bg="black", highlightthickness=0, bd=0)
        body.pack(fill="both", expand=True)
        self.panel_windows[panel_id] = {"window": window, "frame": frame, "header": header, "body": body, "dragOffset": None, "appliedLocked": None, "appliedRevision": -1}
        header.bind("<ButtonPress-1>", lambda event, pid=panel_id: self._begin_panel_drag(pid, event))
        header.bind("<B1-Motion>", lambda event, pid=panel_id: self._drag_panel(pid, event))
        header.bind("<ButtonRelease-1>", lambda event, pid=panel_id: self._end_panel_drag(pid, event))
        self._apply_panel_edit_mode(panel_id, bool(layout.get("locked")))

    @staticmethod
    def _token_hash(token: Any) -> str:
        return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()

    def trusted_controller_count(self) -> int:
        with self.store.lock:
            auth = self.store.data.get("controllerAuth")
            hashes = auth.get("tokenHashes") if isinstance(auth, dict) else []
            return len(hashes) if isinstance(hashes, list) else 0

    def authorized_controller_token(self, token: Any) -> bool:
        raw = str(token or "")
        if not raw:
            return False
        candidate = self._token_hash(raw)
        with self.store.lock:
            auth = self.store.data.get("controllerAuth")
            hashes = auth.get("tokenHashes") if isinstance(auth, dict) else []
            values = list(hashes) if isinstance(hashes, list) else []
        return any(secrets.compare_digest(candidate, value) for value in values)

    def register_controller_device(self) -> str:
        token = secrets.token_urlsafe(32)
        digest = self._token_hash(token)
        with self.store.lock:
            auth = self.store.data.setdefault("controllerAuth", {"tokenHashes": []})
            hashes = auth.get("tokenHashes") if isinstance(auth.get("tokenHashes"), list) else []
            hashes = [value for value in hashes if isinstance(value, str) and value != digest]
            hashes.append(digest)
            prior = auth.get("tokenHashes")
            auth["tokenHashes"] = hashes[-MAX_TRUSTED_CONTROLLER_TOKENS:]
            try:
                self.store.save()
            except Exception:
                auth["tokenHashes"] = prior
                raise
        # HTTP workers must not call Tk. refresh_ui updates the label.
        return token

    def forget_paired_devices(self) -> None:
        with self.store.lock:
            self.store.data["controllerAuth"] = {"tokenHashes": []}
            self.store.save()
        self.regenerate_pin()
        self._refresh_pairing_label()

    def _refresh_pairing_label(self) -> None:
        if not self.paired_label:
            return
        count = self.trusted_controller_count()
        label = "No trusted devices" if count == 0 else f"Trusted devices: {count}"
        try:
            self.paired_label.config(text=label)
        except Exception:
            pass

    def _set_update_status(self, **changes: Any) -> None:
        with self.update_lock:
            self.update_status.update(changes)

    @staticmethod
    def _update_snapshot_is_newer(snapshot: dict[str, Any]) -> bool:
        return bool(version_tuple(snapshot.get("version")) > version_tuple(APP_VERSION))

    def _apply_update_status_ui(self) -> None:
        with self.update_lock:
            snapshot = dict(self.update_status)
        if self.update_label:
            if snapshot.get("installing"):
                text = "Downloading update…"
            elif snapshot.get("checking"):
                text = "Checking for updates…"
            elif snapshot.get("error"):
                error = str(snapshot.get("error") or "")
                text = "Update check unavailable" if error == "update_check_failed" else f"Update error: {error.replace('_', ' ')}"
            elif snapshot.get("available") and self._update_snapshot_is_newer(snapshot):
                text = f"Update available: v{snapshot.get('version')}"
            else:
                text = f"Version {APP_VERSION} · up to date"
            self.update_label.config(text=text)
        if self.update_button:
            available = bool(snapshot.get("available")) and self._update_snapshot_is_newer(snapshot)
            installing = bool(snapshot.get("installing"))
            checking = bool(snapshot.get("checking"))
            self.update_button.config(
                text=f"Update to {snapshot.get('version')}" if available else "Check for Update",
                state="disabled" if installing or checking else "normal",
            )

    def check_for_update(self, manual: bool = True) -> None:
        with self.update_lock:
            if self.update_status.get("checking") or self.update_status.get("installing"):
                return
        if os.name != "nt":
            self._set_update_status(error="windows_required", checking=False, available=False)
            return
        self._set_update_status(checking=True, error="")
        threading.Thread(target=self._check_for_update_worker, args=(manual,), name="MongrelHudUpdateCheck", daemon=True).start()

    def _check_for_update_worker(self, manual: bool) -> None:
        try:
            release = None
            last_error: Exception | None = None
            for attempt in range(6):
                try:
                    release = update_from_release_payload(_powershell_release_json())
                    break
                except ValueError as exc:
                    last_error = exc
                    # The rolling release replaces the fixed-name ZIP before its
                    # metadata is fully visible. Retry only known transient
                    # incomplete-release states; security failures still stop.
                    if str(exc) not in {"release_metadata_incomplete", "release_digest_missing"}:
                        raise
                    if attempt < 5:
                        time.sleep(1.5)
            if release is None:
                raise last_error or RuntimeError("update_check_failed")
            available = bool(version_tuple(release["version"]) > version_tuple(APP_VERSION))
            self._set_update_status(
                checking=False,
                available=available,
                version=release["version"],
                url=release["url"],
                digest=release["digest"],
                size=release["size"],
                error="",
            )
        except Exception as exc:
            error = str(exc).strip() or type(exc).__name__
            self._set_update_status(checking=False, available=False, error=error if manual else "update_check_failed")

    def install_available_update(self) -> None:
        with self.update_lock:
            snapshot = dict(self.update_status)
            if snapshot.get("checking") or snapshot.get("installing"):
                return
        if not snapshot.get("available") or not self._update_snapshot_is_newer(snapshot):
            self._set_update_status(available=False)
            self.check_for_update(True)
            return
        if os.name != "nt" or not getattr(sys, "frozen", False):
            self._set_update_status(error="packaged_build_required")
            return
        self._set_update_status(installing=True, error="")
        threading.Thread(target=self._install_update_worker, args=(snapshot,), name="MongrelHudUpdateInstall", daemon=True).start()

    def _install_update_worker(self, release: dict[str, Any]) -> None:
        try:
            target = Path(sys.executable).resolve()
            probe = target.parent / ".mongrel_hud_update_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)

            update_dir = self.store.path.parent / "update"
            update_dir.mkdir(parents=True, exist_ok=True)
            archive = update_dir / UPDATE_ASSET_NAME
            staged = update_dir / "MongrelHUD.new.exe"
            archive.unlink(missing_ok=True)
            staged.unlink(missing_ok=True)
            _powershell_download(str(release.get("url") or ""), archive)

            expected = str(release.get("digest") or "").removeprefix("sha256:")
            if not expected or not secrets.compare_digest(_file_sha256(archive), expected):
                raise RuntimeError("update_digest_mismatch")
            expected_size = int(release.get("size") or 0)
            if expected_size > 0 and archive.stat().st_size != expected_size:
                raise RuntimeError("update_size_mismatch")

            with zipfile.ZipFile(archive) as bundle:
                members = [entry for entry in bundle.infolist()
                           if entry.filename.replace(chr(92), "/").rsplit("/", 1)[-1].casefold() == "mongrelhud.exe"]
                if not members:
                    raise RuntimeError("update_exe_missing")
                if len(members) != 1 or members[0].filename != "MongrelHUD.exe":
                    raise RuntimeError("update_exe_ambiguous")
                member = members[0]
                if member.file_size < 1_000_000:
                    raise RuntimeError("update_exe_invalid")
                with bundle.open(member) as source, staged.open("wb") as destination:
                    while True:
                        chunk = source.read(1024 * 1024)
                        if not chunk:
                            break
                        destination.write(chunk)

            if staged.stat().st_size < 1_000_000:
                raise RuntimeError("update_exe_invalid")
            staged_digest = _file_sha256(staged)

            script = update_dir / "apply-update.ps1"
            log_path = update_dir / "apply-update.log"
            script.write_text(
                """param([int]$ProcessId,[string]$Target,[string]$Staged,[string]$ExpectedHash,[string]$LogPath)
$ErrorActionPreference='Stop'
function Write-UpdateLog([string]$Message) {
  try { Add-Content -LiteralPath $LogPath -Value ((Get-Date).ToString('o') + ' ' + $Message) -Encoding UTF8 } catch {}
}
function Get-UpdateHash([string]$Path) {
  $stream=[System.IO.File]::OpenRead($Path)
  try {
    $sha=[System.Security.Cryptography.SHA256]::Create()
    try {
      return ([System.BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-','').ToLowerInvariant()
    } finally { $sha.Dispose() }
  } finally { $stream.Dispose() }
}
function Copy-WithRetry([string]$Source,[string]$Destination,[int]$Attempts=300) {
  $last=''
  for ($i=0; $i -lt $Attempts; $i++) {
    try {
      Copy-Item -LiteralPath $Source -Destination $Destination -Force -ErrorAction Stop
      return
    } catch {
      $last=$_.Exception.Message
      Start-Sleep -Milliseconds 200
    }
  }
  throw ('copy_retry_exhausted: ' + $last)
}
$backup=$null
$originalHash=$null
$backupVerified=$false
$targetTouched=$false
$parentExited=$false
try {
  if (Test-Path -LiteralPath $LogPath) { Remove-Item -LiteralPath $LogPath -Force -ErrorAction SilentlyContinue }
  Write-UpdateLog ('start pid=' + $ProcessId + ' target=' + $Target)
  for ($i=0; $i -lt 450; $i++) {
    if (-not (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)) { break }
    Start-Sleep -Milliseconds 100
  }
  if (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue) { throw 'parent_exit_timeout' }
  $parentExited=$true
  Write-UpdateLog 'hud child process exited; waiting for executable lock to clear'

  $actualStaged=(Get-UpdateHash $Staged)
  if ($actualStaged -ne $ExpectedHash.ToLowerInvariant()) { throw 'staged_hash_mismatch' }

  $originalHash=(Get-UpdateHash $Target)
  $backup=$Target + '.old.' + [guid]::NewGuid().ToString('N')
  Copy-WithRetry $Target $backup 300
  if ((Get-UpdateHash $backup) -ne $originalHash) { throw 'backup_hash_mismatch' }
  $backupVerified=$true
  Write-UpdateLog 'backup created and verified'

  $targetTouched=$true
  Copy-WithRetry $Staged $Target 300
  $actualTarget=(Get-UpdateHash $Target)
  if ($actualTarget -ne $actualStaged) { throw 'target_hash_mismatch' }
  Write-UpdateLog 'replacement verified'

  # PyInstaller onefile restarts must be forced into a fresh top-level runtime.
  $env:PYINSTALLER_RESET_ENVIRONMENT='1'
  $newProcess=Start-Process -FilePath $Target -PassThru
  Start-Sleep -Seconds 3
  if ($newProcess.HasExited) { throw ('updated_process_exited_' + $newProcess.ExitCode) }
  Write-UpdateLog ('updated HUD launched pid=' + $newProcess.Id)
  try { Remove-Item -LiteralPath $backup -Force -ErrorAction Stop } catch { Write-UpdateLog ('backup cleanup deferred: ' + $_.Exception.Message) }
  Write-UpdateLog 'success'
} catch {
  Write-UpdateLog ('failure: ' + $_.Exception.Message)
  $safeToLaunch=$parentExited -and (-not $targetTouched)
  if ($targetTouched -and $backupVerified) {
    try {
      if ((Get-UpdateHash $backup) -ne $originalHash) { throw 'rollback_backup_hash_mismatch' }
      Copy-WithRetry $backup $Target 100
      if ((Get-UpdateHash $Target) -ne $originalHash) { throw 'rollback_target_hash_mismatch' }
      $safeToLaunch=$true
      Write-UpdateLog 'rollback restored previous executable'
    } catch {
      Write-UpdateLog ('rollback failed: ' + $_.Exception.Message + ' backup=' + $backup)
    }
  }
  if ($safeToLaunch) {
    try {
      $env:PYINSTALLER_RESET_ENVIRONMENT='1'
      Start-Process -FilePath $Target
      Write-UpdateLog 'fallback launch attempted'
    } catch {
      Write-UpdateLog ('fallback launch failed: ' + $_.Exception.Message)
    }
  } else {
    Write-UpdateLog 'fallback launch suppressed'
  }
  exit 1
}
""",
                encoding="utf-8",
            )
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen(
                [
                    "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                    "-File", str(script), str(os.getpid()), str(target), str(staged), staged_digest, str(log_path),
                ],
                creationflags=flags,
            )
            self._set_update_status(installing=True, error="")
            self.exit_for_update.set()
        except Exception as exc:
            self._set_update_status(installing=False, error=str(exc).strip() or type(exc).__name__)

    def regenerate_pin(self) -> None:
        # A new PIN is only for adding another device. Existing trusted devices
        # remain valid until "Forget Paired Devices" is used explicitly.
        self.pin = f"{secrets.randbelow(1000000):06d}"
        if self.pin_label:
            self.pin_label.config(text=f"Pairing PIN: {self.pin}")

    def show_controller_connection(self) -> None:
        """Display a reusable, locally generated setup and recovery panel."""
        root = self.root
        if root is None:
            return
        previous = getattr(self, "_controller_connection_window", None)
        if previous is not None and previous.winfo_exists():
            previous.deiconify()
            previous.lift()
            return
        bg, fg, muted, accent = "#091017", "#d9edf5", "#8ca5b0", "#56d7ef"
        window = tk.Toplevel(root)
        self._controller_connection_window = window
        window.title("Connect / Reconnect HUD Controller")
        window.configure(bg=bg)
        window.transient(root)
        tk.Label(window, text="Connect your HUD Controller", bg=bg, fg=accent,
                 font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=18, pady=(14, 4))
        tk.Label(window, text="Keep HUD running. Connect your iPad and PC to the same trusted network.",
                 bg=bg, fg=fg, wraplength=560, justify="left").pack(anchor="w", padx=18)
        cards = tk.Frame(window, bg=bg)
        cards.pack(fill="both", expand=True, padx=12, pady=12)
        images, addresses = [], []
        for heading, description in (
            ("SET UP ONCE", "Scan with Camera, open in Safari, pair, then Add to Home Screen."),
            ("RECOVER CONNECTION", "If your shortcut won't load, scan this current PC address. Pair if prompted."),
        ):
            card = tk.Frame(cards, bg="#142532", padx=10, pady=10)
            card.pack(side="left", fill="both", expand=True, padx=5)
            tk.Label(card, text=heading, bg="#142532", fg=accent,
                     font=("Segoe UI", 10, "bold")).pack()
            image = tk.Label(card, text="Preparing QR…", bg="#142532", fg=fg)
            image.pack(pady=8)
            address = tk.Label(card, bg="#142532", fg=fg, font=("Segoe UI", 9),
                               wraplength=260)
            address.pack()
            tk.Label(card, text=description, bg="#142532", fg=muted,
                     wraplength=260, justify="center").pack(pady=(6, 0))
            images.append(image)
            addresses.append(address)
        tk.Label(window, text="Keep your original Home Screen shortcut. The recovery address is temporary. "
                 "If neither address works, check the same Wi-Fi and the HUD firewall permission.",
                 bg=bg, fg=muted, wraplength=560, justify="left").pack(anchor="w", padx=18)
        status = tk.Label(window, text="", bg=bg, fg=fg, wraplength=560, justify="left")
        status.pack(anchor="w", padx=18, pady=(5, 0))
        controls = tk.Frame(window, bg=bg)
        controls.pack(fill="x", padx=18, pady=(5, 14))
        refresh = tk.Button(controls, text="Refresh network address")
        refresh.pack(side="left")
        tk.Button(controls, text="Close", command=window.destroy).pack(side="right")

        def load_codes():
            refresh.config(state="disabled")
            status.config(text="Preparing connection codes…")
            for label, address in zip(images, addresses):
                label.config(image="", text="Preparing QR…")
                label.qr_photo = None
                address.config(text="")
            results = queue.SimpleQueue()

            def prepare():
                urls = controller_connection_urls()
                try:
                    matrices = tuple(controller_qr_matrix(url) if url else None for url in urls)
                except Exception:
                    matrices = (None, None)
                results.put((urls, matrices))

            def present():
                if not window.winfo_exists():
                    return
                try:
                    urls, matrices = results.get_nowait()
                except queue.Empty:
                    root.after(80, present)
                    return
                failed = False
                for label, address, url, matrix in zip(images, addresses, urls, matrices):
                    address.config(text=url or "No usable LAN address")
                    if matrix is not None:
                        try:
                            label.qr_photo = controller_qr_photo(window, matrix)
                            label.config(image=label.qr_photo, text="")
                            continue
                        except tk.TclError:
                            pass
                    label.config(image="", text="QR unavailable" if url else "Connect to the local network")
                    failed = failed or bool(url)
                status.config(text="QR unavailable: use the displayed address in Safari." if failed else
                              "Network address refreshed." if urls[1] else
                              "No LAN address detected. Check your network and refresh.")
                refresh.config(state="normal")

            threading.Thread(target=prepare, name="ControllerConnectionQR", daemon=True).start()
            root.after(40, present)

        refresh.config(command=load_codes)
        load_codes()
        window.lift()

    def start_gui(self) -> None:
        root = tk.Tk()
        self.root = root
        root.title(f"Mongrel HUD {APP_VERSION}")
        root.geometry("500x475")
        root.configure(bg="#091017")
        fg, muted, accent = "#d9edf5", "#8ca5b0", "#56d7ef"
        tk.Label(root, text="MONGREL HUD", bg="#091017", fg=accent, font=("Segoe UI", 17, "bold")).pack(anchor="w", padx=18, pady=(16, 1))
        tk.Label(root, text=f"Version {APP_VERSION}", bg="#091017", fg=muted, font=("Segoe UI", 9)).pack(anchor="w", padx=18)
        self.status_label = tk.Label(root, text="Scout: WAITING", bg="#091017", fg=fg, font=("Segoe UI", 10))
        self.status_label.pack(anchor="w", padx=18, pady=(7, 0))
        self.profile_label = tk.Label(root, text="Profile: COMBAT", bg="#091017", fg=fg, font=("Segoe UI", 10))
        self.profile_label.pack(anchor="w", padx=18, pady=(2, 0))

        tk.Label(root, text=f"iPad Controller: {CONTROLLER_STABLE_URL}", bg="#091017", fg=accent, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=18, pady=(12, 0))
        tk.Button(root, text="Connect / Reconnect Controller", command=self.show_controller_connection).pack(anchor="w", padx=18, pady=(4, 0))
        self.pin_label = tk.Label(root, text=f"Pairing PIN: {self.pin}", bg="#091017", fg=accent, font=("Segoe UI", 12, "bold"))
        self.pin_label.pack(anchor="w", padx=18, pady=(4, 0))
        self.paired_label = tk.Label(root, text="", bg="#091017", fg=muted, font=("Segoe UI", 9))
        self.paired_label.pack(anchor="w", padx=18, pady=(1, 7))
        self._refresh_pairing_label()

        buttons = tk.Frame(root, bg="#091017")
        buttons.pack(anchor="w", padx=18)
        tk.Button(buttons, text="Show / Hide Overlay", command=self.toggle_overlay).pack(side="left", padx=(0, 8))
        tk.Button(buttons, text="Pair New Device", command=self.regenerate_pin).pack(side="left", padx=(0, 8))
        tk.Button(buttons, text="Forget Paired Devices", command=self.forget_paired_devices).pack(side="left")
        tk.Button(root, text="Lock / Unlock Layout", command=self.toggle_layout_lock).pack(anchor="w", padx=18, pady=(10, 0))

        recovery = tk.Frame(root, bg="#091017")
        recovery.pack(fill="x", padx=18, pady=(10, 0))
        recovery_names = {title: key for key, title in PANEL_TITLES.items()}
        recovery_choice = tk.StringVar(root, value=PANEL_TITLES["colonization"])
        recovery_status = tk.Label(root, text="", bg="#091017", fg=muted, font=("Segoe UI", 9))
        def recover_from_desktop(single):
            try:
                result = self.recover_overlay_positions(recovery_names[recovery_choice.get()] if single else None)
                count = len(result["recovered"])
                recovery_status.config(text=f"Recovered {count} overlay(s). Unlock to drag." if count else "No inaccessible overlay positions found.")
            except (ValueError, OSError) as exc:
                recovery_status.config(text="Recovery unavailable: " + str(exc))
        tk.OptionMenu(recovery, recovery_choice, *recovery_names).pack(side="left")
        tk.Button(recovery, text="Reset Position", command=lambda: recover_from_desktop(True)).pack(side="left", padx=4)
        tk.Button(root, text="Recover Off-Screen Overlays", command=lambda: recover_from_desktop(False)).pack(anchor="w", padx=18, pady=(5, 0))
        recovery_status.pack(anchor="w", padx=18)

        update_box = tk.Frame(root, bg="#091017")
        update_box.pack(fill="x", padx=18, pady=(16, 0))
        self.update_label = tk.Label(update_box, text=f"Version {APP_VERSION}", bg="#091017", fg=muted, font=("Segoe UI", 9))
        self.update_label.pack(side="left")
        self.update_button = tk.Button(update_box, text="Check for Update", command=self.install_available_update)
        self.update_button.pack(side="right")

        for panel_id in PANEL_IDS:
            self._create_panel_window(panel_id)
        root.after(1200, lambda: self.check_for_update(False))
        root.after(200, self.refresh_ui)
        root.mainloop()


def _validate_clipboard_system_name(value: Any) -> str:
    """Accept only a single plausible Elite system name, never arbitrary clipboard data."""
    if not isinstance(value, str):
        raise ValueError("clipboard_text_required")
    name = value.strip()
    if len(name) < 2 or len(name) > 140 or not re.fullmatch(r"[\w .+()'-]{2,140}", name, re.UNICODE):
        raise ValueError("clipboard_not_system_name")
    return name


def _read_windows_system_clipboard() -> str:
    """Read the local Windows text clipboard only for a paired user's explicit POST."""
    if sys.platform != "win32":
        raise ValueError("clipboard_windows_only")
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalSize.argtypes = [ctypes.c_void_p]
    kernel32.GlobalSize.restype = ctypes.c_size_t
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    if not user32.IsClipboardFormatAvailable(13):  # CF_UNICODETEXT
        raise ValueError("clipboard_text_required")
    if not user32.OpenClipboard(None):
        raise ValueError("clipboard_busy")
    try:
        handle = user32.GetClipboardData(13)
        if not handle:
            raise ValueError("clipboard_text_required")
        char_count = min(kernel32.GlobalSize(handle) // ctypes.sizeof(ctypes.c_wchar), 142)
        if char_count < 2:
            raise ValueError("clipboard_text_required")
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            raise ValueError("clipboard_busy")
        try:
            # Bound the copy: never return arbitrary/multiline text or a full clipboard.
            value = ctypes.wstring_at(pointer, char_count).split("\x00", 1)[0]
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()
    return _validate_clipboard_system_name(value)



def _copy_system_to_windows_clipboard(value: Any) -> str:
    """Explicit paired-iPad action: write one validated system name to THIS PC.

    The shell reads a UTF-8 stream; the copied system never enters a shell
    command line, and no other clipboard contents are read or exposed.
    """
    name = _validate_clipboard_system_name(value)
    if sys.platform != "win32":
        raise ValueError("clipboard_windows_only")
    script = (
        "[Console]::InputEncoding=[System.Text.Encoding]::UTF8;"
        "$system=[Console]::In.ReadToEnd();"
        "if([string]::IsNullOrWhiteSpace($system)){exit 2};"
        "Set-Clipboard -Value $system"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            input=name, encoding="utf-8", timeout=10,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("clipboard_write_failed") from exc
    if result.returncode != 0:
        raise ValueError("clipboard_write_failed")
    return name


def make_handler(app: MongrelHudApp):
    class Handler(BaseHTTPRequestHandler):
        server_version = "MongrelHUD/0.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def json_body(self) -> dict[str, Any]:
            try:
                # A 512-stop Fleet Carrier route can exceed 64 KB; other commands keep
                # their original, tighter body limit.
                cap = 262144 if urlparse(self.path).path == "/api/carrier-journey" else 65536
                length = min(int(self.headers.get("Content-Length", "0")), cap)
                value = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                return value if isinstance(value, dict) else {}
            except Exception:
                return {}

        def authorized(self) -> bool:
            raw = self.headers.get("Cookie", "")
            jar = cookies.SimpleCookie()
            try:
                jar.load(raw)
            except Exception:
                return False
            morsel = jar.get("mongrel_hud")
            return bool(morsel and app.authorized_controller_token(morsel.value))

        def same_origin(self) -> bool:
            origin = self.headers.get("Origin")
            if not origin:
                return True
            try:
                return urlparse(origin).netloc == self.headers.get("Host", "")
            except Exception:
                return False

        def send_json(self, value: Any, status: int = 200, cookie: str | None = None) -> None:
            body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/":
                body = app.controller_html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/facility-image":
                if not self.authorized():
                    self.send_json({"ok": False, "error": "pair_required"}, 401)
                    return
                key = (parse_qs(urlparse(self.path).query).get("type") or [""])[0]
                try:
                    body = raven_facility_image(key)
                except Exception:
                    self.send_json({"ok": False, "error": "facility_image_unavailable"}, 404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "private, max-age=86400")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/material-inventory":
                if not self.authorized():
                    self.send_json({"ok":False,"error":"pair_required"},401)
                    return
                if urlparse(self.path).query:
                    self.send_json({"ok":False,"error":"invalid_material_query"},400)
                    return
                self.send_json(app.material_inventory())
                return
            if path == "/api/odyssey-inventory":
                if not self.authorized():
                    self.send_json({"ok":False,"error":"pair_required"},401)
                    return
                if urlparse(self.path).query:
                    self.send_json({"ok":False,"error":"invalid_odyssey_query"},400)
                    return
                self.send_json(app.odyssey_inventory())
                return
            if path == "/api/engineering-trip":
                if not self.authorized():
                    self.send_json({"ok":False,"error":"pair_required"},401)
                    return
                if urlparse(self.path).query:
                    self.send_json({"ok":False,"error":"invalid_engineering_query"},400)
                    return
                self.send_json(app.engineering_trip())
                return
            if path == "/api/data-display":
                if not self.authorized():
                    self.send_json({"ok": False, "error": "pair_required"}, 401)
                    return
                params = parse_qs(urlparse(self.path).query)
                self.send_json(app.data_display(force=params.get("refresh")==["1"], target=params.get("target")==["1"]))
                return
            if path in {"/api/state", "/api/route", "/api/carrier-saved-route"}:
                if not self.authorized():
                    self.send_json({"ok": False, "error": "pair_required"}, 401)
                    return
                if path == "/api/state":
                    try:
                        # Build and serialize before sending headers, so an
                        # exception produces a usable HTTP error, not EOF.
                        payload = app.controller_state()
                        json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
                    except Exception as exc:
                        self.send_json({"ok": False, "error": "controller_state_failed",
                                        "errorType": type(exc).__name__}, 500)
                        return
                    self.send_json(payload)
                    return
                if path == "/api/carrier-saved-route":
                    self.send_json(app.saved_carrier_plan())
                    return
                try:
                    route_id = str((parse_qs(urlparse(self.path).query).get("routeId") or [""])[0])
                    self.send_json(app.route_control("read", route_id))
                except HudRequestError as exc:
                    self.send_json({"ok": False, "error": exc.error_code, "diagnostics": exc.diagnostics}, exc.status)
                except ValueError as exc:
                    self.send_json({"ok": False, "error": str(exc)}, 400)
                return
            if path == "/api/mining-recovery/download":
                if not self.authorized():
                    self.send_json({"ok": False, "error": "pair_required"}, 401)
                    return
                try:
                    raw = app.store.mining_recovery_export()
                except ValueError as exc:
                    self.send_json({"ok": False, "error": str(exc)}, 400)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="Mongrel-Mining-Recovery.json"')
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if path in {"/api/mining-browser/catalog", "/api/mining-browser/system", "/api/mining-browser/health", "/api/mining-browser/reviews"}:
                if not self.authorized():
                    self.send_json({"ok": False, "error": "pair_required"}, 401)
                    return
                try:
                    if path.endswith("/reviews"):
                        self.send_json(app.local_mining_review_queue())
                    elif path.endswith("/health"):
                        self.send_json(app.shared_mining_health())
                    elif path.endswith("/catalog"):
                        args = parse_qs(urlparse(self.path).query)
                        if args.get("local") == ["1"]:
                            # Saved-system refresh immediately after a report is
                            # local-only and must not create a Cloudflare read.
                            self.send_json(app.mining_browser_catalog())
                        else:
                            self.send_json(app.refresh_mining_browser_directory(force=(args.get("refresh") == ["1"])))
                    else:
                        query = parse_qs(urlparse(self.path).query)
                        addr = str((query.get("systemAddress") or [""])[0])
                        self.send_json(app.browse_mining_system(addr))
                except HudRequestError as exc:
                    self.send_json({"ok": False, "error": exc.error_code, "diagnostics": exc.diagnostics}, exc.status)
                except ValueError as exc:
                    self.send_json({"ok": False, "error": str(exc)}, 400)
                return
            self.send_json({"ok": False, "error": "not_found"}, 404)

        def do_POST(self) -> None:
            if not self.same_origin():
                self.send_json({"ok": False, "error": "origin_rejected"}, 403)
                return
            path = urlparse(self.path).path
            if path in ("/api/mining-recovery/import-preview", "/api/mining-recovery/import"):
                # Authenticate before reading a potentially large upload.
                if not self.authorized():
                    self.send_json({"ok": False, "error": "pair_required"}, 401)
                    return
                try:
                    lengths = self.headers.get_all("Content-Length") or []
                    if (len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0])
                            or self.headers.get("Transfer-Encoding")):
                        raise ValueError("mining_import_size_invalid")
                    length = int(lengths[0])
                    if not 0 < length <= MINING_RECOVERY_LIMIT:
                        raise ValueError("mining_import_size_invalid")
                    if self.headers.get_content_type() != "application/json":
                        raise ValueError("mining_import_json_required")
                    self.connection.settimeout(30)
                    raw = self.rfile.read(length)
                    if len(raw) != length:
                        raise ValueError("mining_import_incomplete")
                    result = app.store.import_mining_recovery(raw,
                        revision=self.headers.get("X-Mining-Recovery-Revision"),
                        apply=path.endswith("/import"))
                except ValueError as exc:
                    self.send_json({"ok": False, "error": str(exc)}, 400)
                    return
                except OSError:
                    self.send_json({"ok": False, "error": "mining_import_storage_or_connection_failed"}, 503)
                    return
                self.send_json(result)
                return
            body = self.json_body()
            if path == "/api/pair":
                pin = body.get("pin")
                if not isinstance(pin, str) or not re.fullmatch(r"[0-9]{6}", pin) or not secrets.compare_digest(pin, app.pin):
                    self.send_json({"ok": False, "error": "bad_pin"}, 403)
                    return
                try:
                    token = app.register_controller_device()
                except Exception:
                    self.send_json({"ok": False, "error": "pairing_save_failed"}, 503)
                    return
                cookie = f"mongrel_hud={token}; Path=/; Max-Age={PAIRING_COOKIE_MAX_AGE}; HttpOnly; SameSite=Strict"
                self.send_json({"ok": True}, cookie=cookie)
                return
            if not self.authorized():
                self.send_json({"ok": False, "error": "pair_required"}, 401)
                return
            try:
                if path == "/api/personal-bookmarks":
                    result = app.personal_bookmark_control(body)
                elif path == "/api/squad-bookmarks":
                    result = app.personal_bookmark_control(body,squad=True)
                elif path == "/api/surface-coordinate-target":
                    result = app.coordinate_navigation_control(body)
                elif path == "/api/intelligence":
                    result = intelligence_snapshot(app, body.get("action"))
                elif path == "/api/activity-log":
                    result = activity_snapshot(app, body)
                elif path == "/api/profile":
                    profile = app.set_profile(str(body.get("profile") or ""))
                    result = {"ok": True, "profile": profile, "layout": app.layout_snapshot()}
                elif path == "/api/layout":
                    if "locked" in body:
                        result = {"ok": True, "layout": app.set_layout_locked(bool(body.get("locked")))}
                    elif "masterVisible" in body:
                        result = {"ok": True, "layout": app.set_master_overlay(bool(body.get("masterVisible")))}
                    else:
                        raise ValueError("layout_setting_required")
                elif path == "/api/advanced-overlays":
                    action = getattr(app, "advanced_overlay_action", None)
                    if not callable(action):
                        self.send_json({"ok": False, "error": "advanced_unavailable"}, 404)
                        return
                    result = action(body)
                elif path == "/api/panel":
                    panel_id = str(body.get("panel") or "")
                    result = {"ok": True, "layout": app.set_panel_settings(panel_id, visible=body.get("visible") if "visible" in body else None, scale=body.get("scale") if "scale" in body else None, profiles=body.get("profiles") if "profiles" in body else None)}
                elif path == "/api/layout-recover":
                    mode = body.get("mode")
                    if mode == "panel":
                        result = app.recover_overlay_positions(str(body.get("panel") or ""))
                    elif mode == "offscreen":
                        result = app.recover_overlay_positions()
                    else:
                        raise ValueError("invalid_recovery_mode")
                elif path == "/api/layout-reset":
                    result = {"ok": True, "layout": app.reset_layout()}
                elif path == "/api/notes":
                    result = {"ok": True, "notes": app.set_notes(str(body.get("notes") or ""))}
                elif path == "/api/voice":
                    result = {"ok": True, "voice": app.set_voice_settings(body)}
                elif path == "/api/voice-test":
                    result = {"ok": True, "voiceStatus": app.queue_voice_test(
                        str(body.get("role") or VOICE_ROLE_ANNOUNCEMENT),
                        str(body.get("acousticProfile") or ""),
                        str(body.get("carrierKey") or ""),
                    )}
                elif path == "/api/voice-test-cue":
                    result = {"ok": True, "voiceStatus": app.queue_voice_cue_test(str(body.get("cue") or ""),str(body.get("carrierKey") or ""))}
                elif path == "/api/voice-test-concourse":
                    result = {"ok": True, "voiceStatus": app.queue_concourse_voice_test(int(body.get("slot") or 0),str(body.get("carrierKey") or ""))}
                elif path == "/api/voice-pack-install":
                    result = {"ok": True, "voicePack": app.start_voice_pack_install(repair=False)}
                elif path == "/api/voice-pack-repair":
                    result = {"ok": True, "voicePack": app.start_voice_pack_install(repair=True)}
                elif path == "/api/voice-pack-remove":
                    result = {"ok": True, "voicePack": app.remove_voice_pack(), "voice": app.voice_settings_snapshot()}
                elif path == "/api/mining-auto-share":
                    if set(body)!={"enabled"} or type(body["enabled"]) is not bool:
                        raise ValueError("invalid_mining_auto_share")
                    with app.store.lock:
                        previous=app.store.data.get("miningAutoShare",True)
                        app.store.data["miningAutoShare"]=body["enabled"]
                        try:app.store.save()
                        except (OSError,ValueError,TypeError):
                            app.store.data["miningAutoShare"]=previous
                            raise
                    result={"ok":True,"enabled":body["enabled"]}
                elif path == "/api/mining-personal-sync":
                    result = app.personal_mining_sync_control(body)
                elif path == "/api/mining-recovery/restore":
                    if set(body) != {"revision"}:
                        raise ValueError("invalid_mining_recovery_request")
                    result = app.store.restore_mining_recovery(body["revision"])
                elif path == "/api/mining-browser/selected":
                    result = app.select_mining_browser_system(str(body.get("systemAddress") or ""))
                elif path == "/api/mining-browser/review":
                    result = app.review_local_mining_deposit(
                        str(body.get("id") or ""), str(body.get("decision") or ""),
                    )
                elif path == "/api/mining-browser/share":
                    result = app.publish_local_mining_record(
                        str(body.get("kind") or ""), str(body.get("id") or ""),
                    )
                elif path == "/api/mining-browser/navigate":
                    result = app.navigate_mining_browser_result(
                        str(body.get("systemAddress") or ""),
                        str(body.get("kind") or ""),
                        str(body.get("id") or ""),
                    )
                elif path == "/api/bounties/clear":
                    result = {"ok": True, "bounty": app.clear_unclaimed_bounties()}
                elif path == "/api/trade-routes":
                    result = {"ok": True, "tradeRouteSelection": app.set_trade_route_selection(
                        str(body.get("mode") or ""), body.get("selectedIds"))}
                elif path == "/api/target-director-settings":
                    result = {"ok": True, "targetDirectorSettings": app.set_target_director_settings(body)}
                elif path == "/api/mining-compass-mode":
                    result = {"ok": True, "miningCompassMode": app.set_mining_compass_mode(body.get("mode"))}
                elif path == "/api/mining-compass-clear":
                    app.clear_mining_compass_target()
                    result = {"ok": True}
                elif path == "/api/discovery-log-limit":
                    result = {"ok": True, "discoveryLogLimit": app.set_discovery_log_limit(
                        str(body.get("limit") or ""))}
                elif path == "/api/mission-filter":
                    result = {"ok": True, "missionSystem": app.set_mission_system_filter(str(body.get("system") or "all"))}
                elif path == "/api/cargo-priority":
                    result = app.set_cargo_priority(str(body.get("faction") or "auto"))
                elif path == "/api/colonization":
                    result = app.colonization_control(body)
                elif path == "/api/ship-deck":
                    result = app.ship_deck(body)
                elif path == "/api/material-traders":
                    result = app.material_traders(body)
                elif path == "/api/commodity-sourcing":
                    result = app.commodity_sourcing(body)
                elif path == "/api/surveyor":
                    result = app.surveyor_control(str(body.get("action") or ""), body.get("value"), str(body.get("system") or ""))
                elif path == "/api/clipboard/system":
                    if body.get("action") == "copy_to_pc":
                        result = {"ok": True, "system": _copy_system_to_windows_clipboard(body.get("system"))}
                    elif not body:
                        result = {"ok": True, "system": _read_windows_system_clipboard()}
                    else:
                        raise ValueError("invalid_clipboard_action")
                elif path == "/api/carrier-journey":
                    result = app.carrier_journey_control(str(body.get("action") or ""), route=body.get("route"), index=body.get("index"))
                elif path == "/api/route":
                    result = app.route_control(str(body.get("action") or ""), str(body.get("routeId") or ""),
                        copy_context=body.get("copyContext"),
                        destination=str(body.get("destination") or ""),
                        efficiency=int(body.get("efficiency") or 60), mode=str(body.get("mode") or "neutron"),
                        source=str(body.get("source") or ""), used_capacity=body.get("usedCapacity"),
                        tank_fuel=body.get("tankFuel"), stored_tritium=body.get("storedTritium"),
                        determine_tritium=body.get("determineTritium") is True)
                elif path == "/api/alert-ack":
                    values = body.get("alertIds")
                    ids = values if isinstance(values, list) else [body.get("alertId")]
                    result = app.acknowledge_alerts(ids)
                elif path == "/api/target-scan":
                    action = body.get("action","start")
                    if action not in ("start","finish"):
                        raise ValueError("invalid_scan_action")
                    result = {"ok": True, "scan": app.finish_target_scan() if action=="finish" else app.start_target_scan()}
                elif path == "/api/site-center":
                    result = {"ok": True, "site": app.set_site_center(int(body.get("siteNumber") or 0), str(body.get("commodity") or ""))}
                elif path == "/api/location-select":
                    result = {"ok": True, "location": app.select_location(int(body.get("signal") or 0))}
                elif path == "/api/site-select":
                    result = {"ok": True, "site": app.select_site(str(body.get("siteId") or ""))}
                elif path == "/api/deposit":
                    result = {"ok": True, "deposit": app.report_deposit(
                        str(body.get("commodity") or ""),
                        int(body.get("rigs") or 0),
                        str(body.get("notes") or ""),
                        int(body.get("signal") or 0),
                    )}
                else:
                    self.send_json({"ok": False, "error": "not_found"}, 404)
                    return
                self.send_json(result)
            except HudRequestError as exc:
                self.send_json({"ok": False, "error": exc.error_code, "detail": str(exc), "diagnostics": exc.diagnostics}, exc.status)
            except (ValueError, TypeError) as exc:
                self.send_json({"ok": False, "error": str(exc)}, 400)
            except Exception as exc:
                self.send_json({"ok": False, "error": "hud_internal_error", "detail": str(exc)[:500]}, 500)

    return Handler


class HudControllerServer(ThreadingHTTPServer):
    # SO_REUSEADDR can allow another Windows process to bind an already used
    # port. Keep Windows ownership exclusive while retaining POSIX restart
    # behavior after a clean shutdown.
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def open_local_store(path):
    try:
        return LocalStore(path)
    except HudStateError as error:
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        try:
            try:
                LocalStore.recovery_preferences(error)
            except (OSError, ValueError, TypeError, RecursionError, OverflowError):
                messagebox.showerror("HUD saved state unavailable",
                    str(error)+"\n\nExisting files were kept. Close HUD and inspect or restore the saved file.",
                    parent=root)
                raise SystemExit(2) from None
            if not messagebox.askyesno("Recover HUD preferences?",
                    str(error)+"\n\nRecover the last saved display, notes and voice preferences? "
                    "The original damaged file will be retained. Paired devices must be paired again; "
                    "pending actions and sharing permissions will not be restored. "
                    "Use Mining Recovery to recover saved locations separately.", parent=root,
                    default=messagebox.NO):
                raise SystemExit(2) from None
            try:
                return LocalStore.recover_preferences(error)
            except (OSError, ValueError, TypeError, RecursionError, OverflowError):
                messagebox.showerror("HUD recovery not completed",
                    "Could not recover preferences safely. Existing saved files were retained.",parent=root)
                raise SystemExit(2) from None
        finally:
            root.destroy()


def main(*, preview_factory=None) -> None:
    # Acquire the actual listening socket before reading saved state or
    # creating any HUD workers. A probe followed by bind would leave a race.
    try:
        server = HudControllerServer((CONTROLLER_HOST, CONTROLLER_PORT), BaseHTTPRequestHandler)
    except OSError as exc:
        raise SystemExit(f"Could not open controller port {CONTROLLER_PORT}: {exc}")
    serving = False
    mdns_handle = None
    preview = None
    try:
        controller = resource_path("controller.html").read_text(encoding="utf-8")
        data_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "MongrelHUD"
        app = MongrelHudApp(open_local_store(data_dir / "state.json"), controller)
        server.RequestHandlerClass = make_handler(app)
        threading.Thread(target=app.poll_scout, name="MongrelHudScoutPoll", daemon=True).start()
        threading.Thread(target=server.serve_forever, name="MongrelHudController", daemon=True).start()
        serving = True
        mdns_handle = _start_mdns_service()
        # Development launcher only; the shipped entrypoint supplies no factory.
        if preview_factory is not None and not getattr(sys, "frozen", False):
            try:
                preview = preview_factory(app)
                preview.start()
            except Exception as exc:
                print("Advanced overlay preview unavailable:", type(exc).__name__, file=sys.stderr)
        app.start_gui()
    finally:
        try:
            if preview is not None:
                try:
                    preview.stop()
                except Exception as exc:
                    print("Advanced overlay preview shutdown:", type(exc).__name__, file=sys.stderr)
            if mdns_handle is not None:
                _stop_mdns_service(mdns_handle)
        finally:
            try:
                if serving:
                    server.shutdown()
            finally:
                server.server_close()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--sourcing-self-test":
        # Build-time diagnostic: no user data, no controller/Scout or GUI.
        report = {}
        try:
            context = sourcing_tls_context()
            report["trust"] = context.cert_store_stats()
            report["hostnameVerification"] = context.check_hostname
            report["certificateVerification"] = context.verify_mode == ssl.CERT_REQUIRED
            import certifi
            import truststore
            report["bundlePresent"] = Path(certifi.where()).is_file()
            report["nativeTrustAvailable"] = callable(truststore.SSLContext)
            if not (report["bundlePresent"] and report["hostnameVerification"] and report["certificateVerification"] and report["nativeTrustAvailable"] and report["trust"]["x509_ca"] > 0):
                raise RuntimeError("TLS packaging self-test failed")
            report["ok"] = True
            try:
                rows = spansh_sourcing_rows({"system":"Sol","radius":10,"pad":3,"days":0,
                    "needs":{"steel":{"name":"Steel","quantity":1}}}, "steel")
                report["liveMarket"] = {"ok": True, "rows": len(rows)}
            except Exception as exc:
                reason = getattr(exc, "reason", exc)
                report["liveMarket"] = {"ok": False, "error": str(reason)[:200]}
        except Exception as exc:
            report["ok"] = False
            report["error"] = str(exc)[:200]
        Path(sys.argv[2]).write_text(json.dumps(report), encoding="utf-8")
        raise SystemExit(0 if report.get("ok") else 1)
    main()
