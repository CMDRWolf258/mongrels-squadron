// Display-only vocabulary. Never use these labels as journal IDs, keys,
// selection values, classifications, reporting permissions or receipt evidence.
const mongrelPresentationCatalog = (() => {
  const key = v => v.toLowerCase().replace(/[^a-z0-9]/g, "");
  const catalog = values => new Map(values.map(v => [key(v), v]));
  const groups = {
    body: catalog(["High Metal Content Body","High Metal Content World","Metal-Rich Body","Metal-Rich World",
      "Earth-like Body","Earth-like World","Water World","Ammonia World","Rocky Body","Rocky World",
      "Rocky Ice Body","Rocky Ice World","Icy Body","Icy World","Class I Gas Giant","Class II Gas Giant",
      "Class III Gas Giant","Class IV Gas Giant","Class V Gas Giant","Gas Giant With Water-Based Life",
      "Gas Giant With Ammonia-Based Life","Water Giant","Helium-Rich Gas Giant","Helium Gas Giant",
      "Neutron Star","Black Hole","Supermassive Black Hole","White Dwarf","Asteroid Cluster"]),
    atmosphere: catalog(["No Atmosphere", ...["","Thin ","Thick "].flatMap(prefix=>[
      "Carbon Dioxide","Carbon Dioxide-Rich","Ammonia","Ammonia-Rich","Water","Water-Rich","Methane",
      "Methane-Rich","Nitrogen","Nitrogen-Rich","Oxygen","Oxygen-Rich","Helium","Hydrogen",
      "Sulphur Dioxide","Silicate Vapour","Metallic Vapour","Argon","Argon-Rich","Neon","Neon-Rich"
    ].map(gas=>prefix+gas+" Atmosphere"))]),
    state: catalog(["None","Boom","Bust","Civil Liberty","Civil Unrest","Civil War","War","Election",
      "Expansion","Investment","Retreat","Lockdown","Famine","Outbreak","Infrastructure Failure",
      "Pirate Attack","Terrorist Attack","Natural Disaster","Public Holiday","Drought",
      "Technological Leap","Historic Event","Blight","Trade War","Cold War"]),
    allegiance: catalog(["Federation","Empire","Alliance","Independent","Pilots Federation","None"]),
    economy: catalog(["Agriculture","Industrial","High Tech","Extraction","Refinery","Tourism",
      "Military","Service","Colony","Terraforming","Prison","Repair","Rescue","None"]),
    station: catalog(["Outpost","Coriolis","Coriolis Starport","Dodecahedral Starport","Dodec Starport","Orbis","Orbis Starport","Ocellus",
      "Ocellus Starport","Asteroid Base","Asteroid Station","Planetary Port","Planetary Outpost",
      "Planetary Station","Odyssey Settlement","Surface Port","Surface Settlement","Settlement","Fleet Carrier","Megaship",
      "Installation","Construction Site"]),
    service: catalog(["Refuel","Repair","Rearm","Restock","Dock","Auto Dock","Commodities",
      "Commodity Market","Outfitting","Shipyard","Mission Board","Missions","Contacts",
      "Universal Cartographics","Vista Genomics","Pioneer Supplies","Material Trader","Technology Broker",
      "Interstellar Factors","Administrative Contact","Authority Contact","Combat Bond Contact","Black Market","Record Cleaner","Underworld Contact","Frontline Solutions",
      "Apex Interstellar","Bartender","Concierge","Crew Lounge","Search and Rescue","Fleet Carrier Administration",
      "Fleet Carrier Vendor","Redemption Office","Social Space","Powerplay Contact","Voucher Redemption"]),
    signal: catalog(["Biological","Geological","Human","Thargoid","Guardian","Other","Mining Locations"]),
    reserve: catalog(["Pristine","Pristine Reserves","Major","Major Reserves","Common","Common Reserves",
      "Low","Low Reserves","Depleted","Depleted Reserves"]),
    ring: catalog(["Icy","Rocky","Metal-Rich","Metallic","Icy Ring","Rocky Ring","Metal-Rich Ring","Metallic Ring"]),
    status: catalog(["Active","Available","Claimed","Open","Priority","Fresh","Fresh Unattributed","Disabled",
      "Complete","Completed","Expired","Pending","Confirmed","Healthy","Degraded","Unavailable","Unknown","Waiting",
      "Stale","Current","Offline","Read Only","Review","Paused","Verified","Unverified","Historical"]),
    priority: catalog(["Critical","Urgent","High","Priority","Normal","Standard","Low"]),
    severity: catalog(["Critical","High","Warning","Medium","Low","Information","Unknown","Historical"]),
    alertType: catalog(["Faction","Orders","Order","Payout","Trade","Scout","System","Mission","Colonization"]),
    relationship: catalog(["Owner","Owned","Visitor","Squadron","Member","Custodian","Official","Associated","Personal","Unknown"]),
    role: catalog(["Flagship","Logistics","Trade","Mining","Exploration","Combat","Support","Transport",
      "Personal","Squadron","Owner","Custodian","Unknown"])
  };
  const prefixes={state:/^(?:faction_state|factionstate)_/i,economy:/^economy_/i,
    allegiance:/^allegiance_/i,signal:/^saa_signaltype_/i};
  return {groups,prefixes,key};
})();
function mongrelDisplayLabel(kind,value){
  if(typeof value!=="string" || !value || !/^[\x20-\x7e]+$/.test(value))return value;
  const {groups,prefixes,key}=mongrelPresentationCatalog;
  if(!Object.hasOwn(groups,kind))return value;
  const token=value.trim().replace(/^\$|;$/g,"");
  const raw=prefixes[kind]?token.replace(prefixes[kind],""):token;
  if(kind==="signal"&&/^planetarymininglocation_name$/i.test(raw))return "Mining Locations";
  // Unknown/localized names stay byte-for-byte as supplied.
  return groups[kind].get(key(raw))??value;
}
function mongrelDisplayTime(value){
  // Only convert explicit timezone-aware ISO observations. Retain unknown
  // strings rather than interpreting them as local time or inventing freshness.
  if(typeof value!=="string")return value;
  const match=value.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,9})?(Z|[+-]\d{2}:\d{2})$/);
  if(!match)return value;
  const [,ys,ms,ds,hs,mins,ss,zone]=match;
  const y=Number(ys),m=Number(ms),d=Number(ds);
  if(y<1000||m<1||m>12||d<1||d>new Date(Date.UTC(y,m,0)).getUTCDate()||
      Number(hs)>23||Number(mins)>59||Number(ss)>59||
      (zone!=="Z"&&(Number(zone.slice(1,3))>23||Number(zone.slice(4))>59)))return value;
  const time=new Date(value);
  if(!Number.isFinite(time.getTime()))return value;
  const iso=time.toISOString();
  return /^\d{4}-/.test(iso)?iso.slice(0,19).replace("T"," ")+" UTC":value;
}
