"""Bounded HUD event and dashboard projections; no EDMC, cloud or control dependencies."""
from collections import deque
from datetime import datetime,timezone
import secrets
import math

from inventory import stamp,count,amount
from navigation_observation import address,label
from fuel_estimate import main_ship
from ship_model import _update_current_jump_range_locked
from combat_observation import target_event, CLEAR_EVENTS
from system_intelligence import arrival_system, ARRIVALS

EVENT_TYPES={
    "DockingRequested":"docking.requested","DockingGranted":"docking.granted",
    "DockingDenied":"docking.denied","DockingCancelled":"docking.cancelled",
    "DockingTimeout":"docking.timeout","Docked":"docking.docked","Undocked":"docking.undocked",
    "Location":"location.current","CarrierJump":"carrier.jump",
    "CarrierJumpRequest":"carrier.jump_request","CarrierJumpCancelled":"carrier.jump_cancelled",
    "CarrierStats":"carrier.stats","FSDJump":"travel.fsd_jump",
    "SupercruiseEntry":"travel.supercruise_entry","SupercruiseExit":"travel.supercruise_exit",
    "SupercruiseDestinationDrop":"travel.destination_drop","Disembark":"player.disembark",
    "Embark":"player.embark","ApproachSettlement":"facility.approach","Loadout":"ship.loadout",
    "Bounty":"bounty.awarded","RedeemVoucher":"bounty.redeemed","Died":"ship.died",
}
MAX_EVENTS=256
EVENT_AGE=120
# Only explicit, standard non-carrier types. Unknown/new types remain eligible
# for the shared Raven adapter's market-ID validation.
NON_CARRIER_MARKETS={"coriolis","orbis","ocellus","outpost","craterport","crateroutpost",
                     "asteroidbase","onfootsettlement","settlement","megaship"}
DASHBOARD_AGE=30
SRV_HULLS=frozenset(("mev_rhino","testbuggy","combat_srv","srv"))

def mapping(value):
    return value if isinstance(value,dict) else {}

# Frontier Player Journal Manual v34, section 14 (Status File).
# This is a display-only observation, not a suit or inventory estimate.
# Never read values from a previous vehicle / on-foot session.
FOOT_VALUES=(("Oxygen","oxygen",0,1),("Health","health",0,1),
             ("Temperature","temperatureKelvin",0,100000),("Gravity","gravityG",0,10000))
FOOT_FLAGS={"aimDownSight":5,"lowOxygen":6,"lowHealth":7,"cold":8,"hot":9,
            "veryCold":10,"veryHot":11,"breathableAtmosphere":16}

def off_ship_status_context(source,hud,now,*,strictly_after=False):
    """Only mode evidence; never grants current ship or reporting authority."""
    source=mapping(source);hud=mapping(hud)
    when,loaded,invalidated=(stamp(v) for v in (source.get("timestamp"),hud.get("loadAt"),hud.get("dashboardInvalidatedAt")))
    if (source.get("status")!="observed" or None in (when,loaded,invalidated)
            or not max(loaded,invalidated)<=when<=now
            or strictly_after and when==max(loaded,invalidated)):
        return None
    flags,flags2=source.get("Flags"),source.get("Flags2",0)
    if type(flags2) is int and 0<=flags2<2**64:
        if flags2&1:return "on_foot"
        if flags2&6:return "other_vehicle"
    if type(flags) is int and 0<=flags<2**64:
        if flags&(1<<26):return "srv"
        if flags&(1<<25):return "other_vehicle"
    return None

def on_foot_status(values,flags,flags2,*,normalized=False):
    """Allowlisted optional readings; missing values are never defaulted to zero.

    Both the reader and the fresh current-session HUD projection apply this
    gate. No ship/suit inference, raw JSON, or fabricated shield/energy value.
    """
    if (type(flags) is not int or not 0<=flags<2**64
            or type(flags2) is not int or not 0<=flags2<2**64
            or not flags2&1 or flags2&((1<<1)|(1<<2)|(1<<12)|(1<<17)|(1<<18))
            or flags&((1<<4)|(1<<24)|(1<<25)|(1<<26)|(1<<30))):
        return None
    values=mapping(values)
    result={key:bool(flags2&(1<<bit)) for key,bit in FOOT_FLAGS.items()}
    for raw,key,low,high in FOOT_VALUES:
        value=values.get(key if normalized else raw)
        if type(value) in (int,float) and low<=value<=high and math.isfinite(value):
            result[key]=value
    weapon=values.get("selectedWeapon" if normalized else "SelectedWeapon")
    if isinstance(weapon,str) and 0<len(weapon)<=180 and all(ord(c)>=32 and ord(c)!=127 for c in weapon):
        weapon=weapon.strip()
        if weapon:result["selectedWeapon"]=weapon
    return result

def voucher_issuers(event,rows_key,amount_key,total):
    """Attribute only fully reconciled issuer lists, never VictimFaction."""
    rows=event.get(rows_key)
    if rows_key=="Factions" and (rows is None or rows==[]):
        rows=[{"Faction":event.get("Faction"),amount_key:total}]
    if not isinstance(rows,list) or not 0<len(rows)<=64:
        return None
    result=[]
    for row in rows:
        row=mapping(row)
        faction=label(row.get("Faction"))
        value=count(row.get(amount_key))
        if not faction or len(faction)>180 or not value or value>9007199254740991:
            return None
        result.append({"faction":faction,"amount":value})
    return result if sum(r["amount"] for r in result)==total<=9007199254740991 else None

class HudObservation:
    """Reader-owned state and occurrence cursor; historical events seed state only."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.epoch=secrets.token_hex(16)
        self.events=deque(maxlen=MAX_EVENTS)
        self.raven_events=deque(maxlen=64)
        self.raven_seq=0
        self.seq=0
        self.owner=None
        self.station=None
        self.docking=None
        self.supercruise=None
        self.target=None
        self.journal_system=None
        self.journal_facilities={}
        self.facility_scope=None
        self.load_at=None
        self.last_dashboard_invalidation=None
        self.last_surface_invalidation=None
        self.race_vehicle_revision=0
        self.race_vehicle_transition=None
        self.ship_link_context=None
        self.ship_link_srv_id=None
        self.ship_link_commander=None
        self.ship_link_status_fallback=True

    def observe_ship_link_context(self,event,commander):
        """Journal fences for owner ship sharing only, not surface/hold state.

        A map, Status refresh, Location or incidental Loadout cannot clear an
        observed SRV launch or disembark. Only a corresponding vehicle return
        or a new qualified game session may do so.
        """
        if commander!=self.ship_link_commander:
            self.ship_link_context=self.ship_link_srv_id=None
            self.ship_link_commander=commander
            self.ship_link_status_fallback=True
        if not commander:return
        kind=event.get("event")
        if kind=="LoadGame":
            self.ship_link_context=self.ship_link_srv_id=None
            self.ship_link_status_fallback=True
            hull=str(event.get("Ship") or "").casefold()
            if event.get("OnFoot") is True:
                self.ship_link_context="on_foot"
            elif event.get("Taxi") is True or event.get("Multicrew") is True:
                self.ship_link_context="other_vehicle"
            elif hull in SRV_HULLS:
                self.ship_link_context="srv"
                self.ship_link_srv_id=count(event.get("ShipID"))
        elif kind=="LaunchSRV" and event.get("PlayerControlled") is not False:
            self.ship_link_status_fallback=False
            self.ship_link_context="srv"
            self.ship_link_srv_id=count(event.get("ID"))
        elif kind=="Disembark":
            self.ship_link_status_fallback=False
            self.ship_link_context="on_foot"
            self.ship_link_srv_id=None
        elif kind=="Embark":
            self.ship_link_status_fallback=False
            if event.get("Taxi") is True or event.get("Multicrew") is True:
                self.ship_link_context="other_vehicle"
                self.ship_link_srv_id=None
            elif event.get("SRV") is True:
                self.ship_link_context="srv"
                self.ship_link_srv_id=count(event.get("ID"))
            elif event.get("SRV") is False:
                self.ship_link_context=self.ship_link_srv_id=None
        elif (kind=="DockSRV" and self.ship_link_context=="srv"
                and event.get("PlayerControlled") is not False
                and (self.ship_link_srv_id is None or count(event.get("ID"))==self.ship_link_srv_id)):
            self.ship_link_context=self.ship_link_srv_id=None
            self.ship_link_status_fallback=False
        elif kind=="Died":
            self.ship_link_context=self.ship_link_srv_id=None
            self.ship_link_status_fallback=False

    def observe_ship_link_status(self,dashboard,now=None):
        # On a direct off-ship login where LoadGame does not name the mode,
        # remember a strictly post-load Status. Never re-latch a stale vehicle
        # from Status after a journal-confirmed return.
        if self.ship_link_status_fallback and self.ship_link_context is None:
            fence={"loadAt":self.load_at.isoformat() if self.load_at else None,
                "dashboardInvalidatedAt":self.last_dashboard_invalidation.isoformat() if self.last_dashboard_invalidation else None}
            context=off_ship_status_context(dashboard,fence,now or datetime.now(timezone.utc),strictly_after=True)
            if context in ("srv","on_foot"):self.ship_link_context=context

    def observe(self,event,obs,nav,*,live_append=False,now=None):
        kind=event.get("event")
        when=stamp(event.get("timestamp"))
        now=now or datetime.now(timezone.utc)
        if when is None or when>now:
            return
        self.observe_ship_link_context(event,obs.commander)
        if kind in ("LoadGame","Died") or not obs.commander:
            self.journal_system=None
            self.journal_facilities.clear()
            self.facility_scope=None
        if kind=="LoadGame":
            self.load_at=when
            self.last_dashboard_invalidation=when
            self.station=self.docking=self.supercruise=None
        if kind in ("ShipyardSwap","ShipyardBuy","ShipyardNew","Loadout","Died","Embark",
                    "Disembark","LaunchSRV","DockSRV","FSDJump","CarrierJump","Shutdown"):
            self.last_dashboard_invalidation=when
        if kind in ("LoadGame","ShipyardSwap","ShipyardBuy","ShipyardNew","Died","StartJump",
                    "FSDJump","CarrierJump","SupercruiseEntry","LeaveBody","ApproachBody","Shutdown"):
            self.last_surface_invalidation=when
        # Race-only fence: do not reset ship/mining/display authority for NPC
        # fighter launches or changes of the player-controlled vehicle.
        expected=None
        if kind=="LaunchFighter" and event.get("PlayerControlled") is True:
            expected="fighter"
        elif kind=="VehicleSwitch":
            expected={"fighter":"fighter","mothership":"ship"}.get(str(event.get("To","")).casefold())
        elif kind in ("DockFighter","FighterDestroyed") and self.race_vehicle_transition and self.race_vehicle_transition[1]=="fighter":
            expected="not_fighter"
        elif kind in ("LoadGame","ShipyardSwap","ShipyardBuy","ShipyardNew","Died","Embark",
                      "Disembark","LaunchSRV","DockSRV","FSDJump","CarrierJump","Shutdown"):
            self.race_vehicle_transition=None
        if expected is not None:
            self.race_vehicle_revision+=1
            self.race_vehicle_transition=(when.isoformat(),expected,self.race_vehicle_revision)
        if kind=="Shutdown":
            self.reset()
            return
        if kind in CLEAR_EVENTS or not obs.commander:
            self.target=None
        if not obs.commander:
            return
        scope_system=mapping(nav.system)
        scope=(obs.commander, address(scope_system.get("address")), label(scope_system.get("name")).casefold())
        if scope!=self.facility_scope:
            self.journal_facilities.clear()
            self.facility_scope=scope
        if kind in ARRIVALS:
            self.journal_system=arrival_system(event,nav.system,now)
        if kind=="ShipTargeted":
            self.target=target_event(event,mapping(nav.system),live_append=live_append,now=now)
            return
        # Capture the dock at the actual event, not the station at the end
        # of a later poll. Private reader projection; never expose raw entries
        # in the unauthenticated HUD HTTP state.
        if (live_append and 0<=(now-when).total_seconds()<=EVENT_AGE
                and kind in ("ColonisationConstructionDepot","ColonisationContribution","CargoTransfer","MarketBuy","MarketSell")
                and self.station and obs.system):
            market=self.station.get("marketId")
            supplied=event.get("MarketID")
            known_non_carrier=str(self.station.get("type") or "").casefold() in NON_CARRIER_MARKETS
            carrier_event=kind in ("CargoTransfer","MarketBuy","MarketSell")
            if (market and (supplied is None or address(supplied)==market)
                    and not (carrier_event and known_non_carrier)):
                self.raven_seq+=1
                self.raven_events.append({"seq":self.raven_seq,"commander":obs.commander,
                    "system":obs.system,"market":market,"entry":event})
        typ=EVENT_TYPES.get(kind)
        if typ is None:
            return
        if kind=="RedeemVoucher" and label(event.get("Type")).casefold()!="bounty":
            return
        system=mapping(nav.system)
        station_name=label(event.get("StationName"))
        station_type=label(event.get("StationType"))
        market=address(event.get("MarketID"))
        if kind=="CarrierStats":
            carrier=address(event.get("CarrierID"))
            if carrier:
                self.owner={"carrierId":carrier,"callsign":label(event.get("Callsign")),
                            "name":label(event.get("Name")),"dockingAccess":label(event.get("DockingAccess")),
                            "updatedAt":event["timestamp"]}
        if kind=="CarrierJumpRequest":
            carrier=address(event.get("CarrierID"))
            if carrier and (self.owner is None or self.owner["carrierId"]!=carrier):
                self.owner={"carrierId":carrier,"callsign":"","name":"","updatedAt":event["timestamp"]}
        owner_id=mapping(self.owner).get("carrierId")
        if kind=="CarrierStats" and self.owner:
            market=owner_id
            station_name=self.owner.get("name") or self.owner.get("callsign") or ""
            station_type="Fleet Carrier"
        if kind in ("Docked","Location","CarrierJump","Undocked") and station_name and market:
            observed_station={"name":station_name,"type":station_type,"marketId":market,
                "relationship":"owner" if market==owner_id else "visitor",
                "timestamp":event["timestamp"]}
        else:
            observed_station=None
        if kind in ("FSDJump","Undocked","Died") or kind in ("Location","CarrierJump") and event.get("Docked") is not True:
            self.station=None
        if kind=="Docked" or kind in ("Location","CarrierJump") and event.get("Docked") is True:
            self.station=observed_station
            services=event.get("StationServices")
            if (observed_station and station_type and scope[1] and scope[2]
                    and ("SystemAddress" not in event or address(event["SystemAddress"])==scope[1])
                    and ("StarSystem" not in event or label(event["StarSystem"]).casefold()==scope[2])
                    and isinstance(services,list) and len(services)<=120
                    and all(label(value) for value in services)):
                self.journal_facilities.pop(market,None)
                self.journal_facilities[market]={**observed_station,"system":scope_system["name"],
                    "address":scope[1],"services":list(dict.fromkeys(label(v) for v in services))}
                if len(self.journal_facilities)>24:
                    del self.journal_facilities[next(iter(self.journal_facilities))]
        if kind.startswith("Docking") or kind in ("Docked","Undocked"):
            self.docking={"status":typ.split(".",1)[1],
                          "station":observed_station or ({"name":station_name,"type":station_type,"marketId":market,
                          "relationship":"owner" if market and market==owner_id else "visitor"} if station_name else None),
                          "landingPad":count(event.get("LandingPad")),"reason":label(event.get("Reason")),
                          "timestamp":event["timestamp"]}
        elif kind in ("FSDJump","Location","CarrierJump","Died"):
            self.docking=None
        if kind=="SupercruiseEntry":
            self.supercruise={"active":True,"timestamp":event["timestamp"]}
        elif kind in ("SupercruiseExit","SupercruiseDestinationDrop","Docked","Died") or (kind=="Location" and event.get("Docked") is True):
            self.supercruise={"active":False,"timestamp":event["timestamp"]}
        if not live_append or not 0<=(now-when).total_seconds()<=EVENT_AGE:
            return
        fallback=mapping(self.station)
        payload={"type":typ,"journalEvent":kind,"timestamp":event["timestamp"],
            "commander":obs.commander,"system":label(event.get("StarSystem")) or system.get("name",""),
            "systemAddress":address(event.get("SystemAddress")) or system.get("address"),
            "stationName":station_name or fallback.get("name",""),
            "stationType":station_type or fallback.get("type",""),
            "marketId":market or fallback.get("marketId")}
        if payload["marketId"] and payload["marketId"]==owner_id:
            payload["relationship"]="owner"
        if kind in ("CarrierJumpRequest","CarrierJumpCancelled"):
            carrier=address(event.get("CarrierID"))
            if not carrier or carrier!=owner_id:
                return
            payload.update(carrierId=carrier,relationship="owner")
            if kind=="CarrierJumpRequest":
                departure=stamp(event.get("DepartureTime"))
                if departure is None or not 0<=(departure-when).total_seconds()<=21600:
                    return
                payload.update(destinationSystem=label(event.get("SystemName")),departureTime=event["DepartureTime"])
        if kind=="DockingGranted":
            payload["landingPad"]=count(event.get("LandingPad"))
        if kind=="DockingDenied":
            payload["reason"]=label(event.get("Reason"))
        if kind=="Bounty":
            payload["totalReward"]=count(event.get("TotalReward"))
            if not payload["totalReward"]:
                return
            issuers=voucher_issuers(event,"Rewards","Reward",payload["totalReward"])
            if issuers is not None:
                payload["factionRewards"]=issuers
        if kind=="RedeemVoucher":
            payload["amount"]=count(event.get("Amount"))
            if not payload["amount"]:
                return
            issuers=voucher_issuers(event,"Factions","Amount",payload["amount"])
            if issuers is not None:
                payload["factionRedemptions"]=issuers
        self.seq+=1
        self.events.append({**payload,"readerSeq":self.seq})

    def view(self):
        return {"epoch":self.epoch,"latest":self.seq,"events":list(self.events),
                "ravenLatest":self.raven_seq,"ravenEvents":list(self.raven_events),
                "ownerCarrier":self.owner,"station":self.station,"docking":self.docking,
                "supercruise":self.supercruise,"target":self.target,"journalSystem":self.journal_system,
                "journalFacilities":list(self.journal_facilities.values()),
                "loadAt":self.load_at.isoformat() if self.load_at else None,
                "dashboardInvalidatedAt":self.last_dashboard_invalidation.isoformat() if self.last_dashboard_invalidation else None,
                "shipLinkContext":self.ship_link_context,
                "raceVehicleTransition":self.race_vehicle_transition,
                "surfaceInvalidatedAt":self.last_surface_invalidation.isoformat() if self.last_surface_invalidation else None}

def dashboard_projection(snapshot,ship,cargo,now=None):
    """Current-session association, not native commander identity proof.

    Require a recent Status from after the observed LoadGame and any ship/context
    transition. Fuel/range require a confirmed ship hold and matching fuel bounds.
    """
    now=now or datetime.now(timezone.utc)
    source=mapping(snapshot.get("dashboard"))
    hud=mapping(snapshot.get("hudObservation"))
    when=stamp(source.get("timestamp"))
    loaded=stamp(hud.get("loadAt"))
    invalidated=stamp(hud.get("dashboardInvalidatedAt"))
    flags=source.get("Flags")
    flags2=source.get("Flags2")
    if (source.get("status")!="observed" or when is None or loaded is None or invalidated is None
            or when<max(loaded,invalidated) or not 0<=(now-when).total_seconds()<=DASHBOARD_AGE
            or type(flags) is not int or not 0<=flags<2**64):
        return None
    if type(flags2) is not int or not 0<=flags2<2**64:
        flags2=None
    result={"timestamp":source["timestamp"],"flags":flags,"flags2":flags2,
            "commanderVerified":False,"association":"current_journal_session",
            "cargo":count(source.get("cargo"))}
    for key,bit in {"docked":0,"landed":1,"shieldsUp":3,"supercruise":4,
                    "hardpointsDeployed":6,"silentRunning":10,"massLocked":16,"lowFuel":19,
                    "overheating":20,"hasLatLong":21,"inDanger":22,"inSrv":26}.items():
        result[key]=bool(flags&(1<<bit))
    for key,bit in {"onFoot":0,"onFootInStation":3,"onFootOnPlanet":4,
                    "onFootInHangar":13,"onFootSocialSpace":14,"onFootExterior":15}.items():
        result[key]=bool(flags2&(1<<bit)) if flags2 is not None else None
    foot=on_foot_status(source.get("onFootStatus"),flags,flags2,normalized=True)
    if foot is not None:
        result["onFootStatus"]=foot
    for key in ("bodyName","latitude","longitude","altitude","heading","planetRadius","legalState","pips","fireGroup","guiFocus","destination"):
        if key in source:
            result[key]=source[key]
    if main_ship(flags,flags2 if flags2 is not None else 0) and ship.get("shipId") is not None:
        fuel=mapping(source.get("fuel"))
        a,b=amount(fuel.get("FuelMain")),amount(fuel.get("FuelReservoir"))
        cap,res=amount(ship.get("fuelCapacity")),amount(ship.get("fuelReserveCapacity"))
        if None not in (a,b,cap,res) and a<=cap+.001 and b<=res+.001:
            result.update(fuelMain=a,fuelReserve=b)
            if isinstance(cargo,dict) and cargo.get("used")==result["cargo"]:
                inv=mapping(mapping(snapshot.get("inventory")).get("ship"))
                ship_time=stamp(inv.get("timestamp"))
                cargo_time=stamp(cargo.get("updatedAt"))
                model=mapping(inv.get("jumpModel"))
                if (inv.get("source")=="Loadout" and ship_time is not None and cargo_time is not None
                        and loaded<=ship_time<=cargo_time<=when and model
                        and amount(ship.get("unladenMass")) and amount(model.get("maxFuelPerJump"))
                        and a>=min(a+b,model["maxFuelPerJump"])):
                    candidate={"jumpModel":model,"unladenMass":ship["unladenMass"]}
                    try:
                        _update_current_jump_range_locked(candidate,result)
                        for key in ("currentMass","jumpFuelUsed","currentJumpRange"):
                            if amount(candidate.get(key)) is not None:
                                ship[key]=candidate[key]
                    except (ValueError,TypeError,ArithmeticError):
                        pass
    return result


def ship_display(snapshot,ship,cargo,now=None):
    """Display-only last observation while the same journal/ship context qualifies.

    Idle Status.json can be unchanged for hours. Age labels the observation,
    not its availability; actual context invalidation still clears it.
    """
    now=now or datetime.now(timezone.utc)
    source=mapping(snapshot.get("dashboard"))
    hud=mapping(snapshot.get("hudObservation"))
    retained=False
    if source.get("status") in ("changing","invalid","unavailable","missing"):
        # A temporary Status.json rewrite/read error is not an actual new
        # ship observation. Only use the reader's same-ship retained dashboard;
        # the time and journal invalidation checks below still apply.
        source=mapping(mapping(snapshot.get("inventory")).get("mainShipDashboard"))
        retained=True
    when,loaded,invalidated=(stamp(v) for v in (source.get("timestamp"),hud.get("loadAt"),hud.get("dashboardInvalidatedAt")))
    if (source.get("status")!="observed" or None in (when,loaded,invalidated)
            or when<max(loaded,invalidated) or when>now
            or not main_ship(source.get("Flags"),source.get("Flags2",0)) or ship.get("shipId") is None):
        return None
    age=(now-when).total_seconds()
    result={"timestamp":source["timestamp"],"ageSeconds":int(age),"lastObserved":retained or age>DASHBOARD_AGE}
    flags=source["Flags"]
    result["shieldsUp"]=bool(flags&(1<<3))
    if "pips" in source:
        result["pips"]=source["pips"]
    inv=mapping(mapping(snapshot.get("inventory")).get("ship"))
    ship_time=stamp(inv.get("timestamp"))
    used,capacity=count(source.get("cargo")),count(ship.get("cargoCapacity"))
    if used is None and isinstance(cargo,dict):
        cargo_time=stamp(cargo.get("updatedAt"))
        # A complete, still-valid current-ship journal manifest can supply
        # the display total if Status omits Cargo. Never guess zero.
        if ship_time is not None and cargo_time is not None and loaded<=ship_time<=cargo_time<=when:
            used=count(cargo.get("used"))
    if used is not None and (capacity is None or used<=capacity):
        result["cargo"]=used
    fuel=mapping(source.get("fuel"))
    a,b=amount(fuel.get("FuelMain")),amount(fuel.get("FuelReservoir"))
    cap,res=amount(ship.get("fuelCapacity")),amount(ship.get("fuelReserveCapacity"))
    if None not in (a,b,cap,res) and a<=cap+.001 and b<=res+.001:
        result.update(fuelMain=a,fuelReserve=b)
        # Mass does not depend on a supported jump model, but requires a known
        # current loadout and an observed total. It is not route authority.
        mass=amount(ship.get("unladenMass"))
        if (inv.get("source")=="Loadout" and ship_time is not None and loaded<=ship_time<=when
                and mass and "cargo" in result):
            result["currentMass"]=round(mass+a+b+result["cargo"],6)
            model=mapping(inv.get("jumpModel"))
            max_fuel=amount(model.get("maxFuelPerJump"))
            if max_fuel and a>=min(a+b,max_fuel):
                candidate={"jumpModel":model,"unladenMass":mass}
                try:
                    _update_current_jump_range_locked(candidate,result)
                    rng=amount(candidate.get("currentJumpRange"))
                    if rng is not None:
                        result["currentJumpRange"]=rng
                except (ValueError,TypeError,ArithmeticError):
                    pass
    return result

