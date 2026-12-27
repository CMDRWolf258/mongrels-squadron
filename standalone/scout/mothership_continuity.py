"""Bounded, private last-known ship/hold presentation. No route/reporting authority.

The current journal still owns ship identity and cargo. A direct Rhino login
can only assume the last ship in the same commander, folder and system.
Durable baselines plus replayed signed transfer totals avoid double-counting
after Scout or Elite restarts.
"""
from copy import deepcopy
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import tempfile

from inventory_comparison import amount,commodity_key,quantity,standalone_totals,MAX_COMMODITIES,MAX_COUNT
from inventory import stamp
from navigation_observation import address,label

MAX_BYTES=65536
SHIP_FIELDS=("name","type","cargoCapacity","fuelCapacity","fuelReserveCapacity","maxJumpRange","hullHealth")
DISPLAY_FIELDS=("fuelMain","fuelReserve","shieldsUp","pips")

def mapping(v):return v if isinstance(v,dict) else {}

def observed(v,now):
    when=stamp(v)
    return when if when is not None and when<=now else None

def clean_ship(raw,now):
    raw=mapping(raw)
    ident=quantity(raw.get("shipId"));typ=label(raw.get("type"))
    if not ident or not typ or typ.casefold() in ("mev_rhino","testbuggy","combat_srv","srv") or observed(raw.get("timestamp"),now) is None:return None
    out={"shipId":ident,"type":typ,"timestamp":raw["timestamp"]}
    if name:=label(raw.get("name")):out["name"]=name
    for k in SHIP_FIELDS[2:]:
        v=quantity(raw.get(k)) if k=="cargoCapacity" else amount(raw.get(k))
        if v is not None:out[k]=v
    return out

def clean_display(raw,ship,now):
    raw=mapping(raw)
    if observed(raw.get("timestamp"),now) is None:return None
    out={"timestamp":raw["timestamp"]}
    for k,cap in (("fuelMain","fuelCapacity"),("fuelReserve","fuelReserveCapacity")):
        v=amount(raw.get(k));c=amount(ship.get(cap))
        if v is not None and c is not None and v<=c+.001:out[k]=v
    if type(raw.get("shieldsUp")) is bool:out["shieldsUp"]=raw["shieldsUp"]
    pips=raw.get("pips")
    if isinstance(pips,list) and len(pips)==3 and all(type(v) in (int,float) and 0<=v<=4 and v*2==int(v*2) for v in pips):
        out["pips"]=pips[:]
    return out if any(k in out for k in DISPLAY_FIELDS) else None

def clean_hold(raw,ship,now):
    raw=mapping(raw);total=quantity(raw.get("used"));items=raw.get("items")
    cap=quantity(ship.get("cargoCapacity"))
    if (total is None or observed(raw.get("timestamp"),now) is None or (cap is not None and total>cap)
            or type(raw.get("partial")) is not bool):return None
    if items is not None:
        if (not isinstance(items,dict) or len(items)>MAX_COMMODITIES
                or any(commodity_key(k)!=k or quantity(v) is None for k,v in items.items())
                or sum(items.values())!=total):return None
        items={k:v for k,v in items.items() if v}
    return {"timestamp":raw["timestamp"],"used":total,"items":items,"partial":raw["partial"]}

def inventory_hold(raw,ship,now):
    if not isinstance(raw,dict):return None
    total=quantity(raw.get("count"));items=standalone_totals(raw)
    if total is None or items is None:return None
    return clean_hold({"timestamp":raw.get("timestamp"),"used":total,"items":items,"partial":False},ship,now)

def tracked_hold(raw,ship,now):
    raw=mapping(raw);items=raw.get("items")
    if not isinstance(items,dict) or any(quantity(v) is None for v in items.values()):return None
    return clean_hold({"timestamp":raw.get("timestamp"),"used":sum(items.values()),"items":items,
                       "partial":raw.get("partial")},ship,now)

def delta_hold(base,view,ship,now):
    base=clean_hold(base,ship,now)
    when=observed(view.get("lastAt"),now)
    delta=view.get("delta")
    if (base is None or view.get("valid") is not True or when is None
            or not isinstance(delta,dict) or len(delta)>MAX_COMMODITIES
            or any(commodity_key(k)!=k or type(v) is not int or not -MAX_COUNT<=v<=MAX_COUNT for k,v in delta.items())):
        return None
    if not delta:return base
    if when<stamp(base["timestamp"]):return None
    items=base["items"];used=base["used"]+sum(delta.values())
    if items is not None:
        items=dict(items)
        for k,v in delta.items():
            n=items.get(k,0)+v
            # A contradiction must not turn a last-known hold into a fabricated count.
            if n<0:return None
            if n:items[k]=n
            else:items.pop(k,None)
    return clean_hold({"timestamp":view["lastAt"],"used":used,"items":items,"partial":base["partial"]},ship,now)

def cargo_view(hold,ship):
    cap=quantity(ship.get("cargoCapacity"));used=hold["used"];partial=hold["partial"]
    items=hold["items"]
    view={"vessel":"Ship","used":used,"capacity":None if partial else cap,
          "free":None if partial or cap is None else cap-used,
          "limpets":None if partial or items is None else items.get("drones",0),
          "updatedAt":hold["timestamp"],"partial":partial,"lastObserved":True}
    if items is not None:
        view["items"]=[{"key":k,"name":k,"count":v} for k,v in sorted(items.items()) if k!="drones"]
    return view

class MothershipContinuity:
    def __init__(self,root,clock):
        self.path=Path(root)/"last-ship-hold-display.json" if root is not None else None
        self.clock=clock;self.record=None;self.saved=None;self.written=None

    def _load(self):
        if self.record is not None:return
        try:
            with self.path.open("rb") as f:raw=f.read(MAX_BYTES+1)
            row=json.loads(raw) if len(raw)<=MAX_BYTES else {}
            self.record=row if isinstance(row,dict) and row.get("schema")==1 else {}
        except (OSError,ValueError,RecursionError):self.record={}
        self.saved=deepcopy(self.record)

    def _save(self,row):
        self.record=deepcopy(row)
        if row==self.saved:return
        # Cargo/identity/scope changes take priority; throttle dashboard-only writes.
        a,b=row,self.saved or {}
        if ({k:v for k,v in a.items() if k!="display"}=={k:v for k,v in b.items() if k!="display"}
                and self.written is not None and 0<=self.clock()-self.written<15):return
        temp=None
        try:
            raw=json.dumps(row,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
            if len(raw)>MAX_BYTES:return
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.path.parent,delete=False) as f:
                temp=Path(f.name);f.write(raw)
            os.replace(temp,self.path)
            self.saved=deepcopy(row);self.written=self.clock()
        except (OSError,ValueError,RecursionError):pass
        finally:
            if temp is not None:
                try:temp.unlink(missing_ok=True)
                except OSError:pass

    def apply(self,snapshot,state,directory,now=None):
        if self.path is None:return
        # Only a caught-up successful reader can change this cache. Shutdown
        # preserves it; a missing/partial file isn't evidence of a different ship.
        snapshot=mapping(snapshot)
        if snapshot.get("status")!="observed" or snapshot.get("unread") is not False:return
        obs=mapping(snapshot.get("observation"))
        commander=label((state or {}).get("commander") or obs.get("commander"))
        if not commander:return
        now=now or datetime.now(timezone.utc)
        self._load()
        scope=[str(Path(directory).absolute()),commander.casefold()]
        prior=self.record if self.record.get("scope")==scope else {}
        ship=clean_ship(prior.get("ship"),now)
        inventory=mapping(snapshot.get("inventory"))
        invalid=observed(inventory.get("displayInvalidatedAt"),now)
        if invalid is not None and ship is not None and invalid>=stamp(ship["timestamp"]):
            self._save({"schema":1,"scope":scope});prior={};ship=None
        if state is None:return
        hud=mapping(snapshot.get("hudObservation"))
        loaded=observed(hud.get("loadAt"),now)
        system=address(mapping(state.get("system")).get("address"))
        current=mapping(state.get("ship"));ident=quantity(current.get("shipId"))
        if loaded is None or system is None or not ident:return
        current_type=label(current.get("type"))
        direct=current_type.casefold()=="mev_rhino"
        if direct:
            view=mapping(inventory.get("rhinoDisplay"))
            if (ship is None or prior.get("system")!=system or view.get("vehicleId")!=ident
                    or stamp(view.get("loadedAt"))!=loaded or stamp(ship["timestamp"])>loaded):
                return
            previous=mapping(prior.get("direct"))
            session=[hud["loadAt"],ident]
            if previous and previous.get("session")!=session and (
                    not isinstance(previous.get("session"),list) or len(previous["session"])!=2
                    or previous["session"][1]!=ident):return
            last=clean_hold(prior.get("hold"),ship,now)
            if previous.get("session")==session:
                base=clean_hold(previous.get("base"),ship,now)
            else:
                base=last if last is not None and stamp(last["timestamp"])<=loaded else None
                # A replay of an older session must never consume newer state.
                if last is not None and base is None:return
            observed_base=clean_hold(view.get("base"),ship,now)
            if observed_base is not None and stamp(observed_base["timestamp"])<loaded:
                observed_base=None
            # The replay tracker may supply a new absolute observation even
            # when the previous session's cache wasn't a complete manifest.
            result=delta_hold(observed_base or base,view,ship,now)
            hold=result or (observed_base if observed_base is not None and
                (last is None or stamp(observed_base["timestamp"])>=stamp(last["timestamp"])) else last)
            if hold is not None:
                state["cargoDisplay"]=cargo_view(hold,ship)
            display=clean_display(prior.get("display"),ship,now)
            # Override the presentation only. Current ship, cargo and Status
            # still identify the Rhino/current journal and never inherit cache.
            state["shipDisplay"]={**(display or {}),"timestamp":(display or {}).get("timestamp") or ship["timestamp"],
                "lastObserved":True,"mothership":True,"assumedMothership":True,
                "retainedShip":{k:ship[k] for k in SHIP_FIELDS if k in ship}}
            if hold is not None:
                state["shipDisplay"].update(cargo=hold["used"],cargoPartial=hold["partial"])
            self._save({"schema":1,"scope":scope,"system":system,"ship":ship,"display":display,
                        "hold":hold,"direct":{"session":session,"base":base}})
            return
        observed_ship=clean_ship(current,now)
        if observed_ship is None or invalid is not None and invalid>=stamp(observed_ship["timestamp"]):return
        same=ship is not None and ship["shipId"]==ident and ship["type"].casefold()==current_type.casefold()
        if same and stamp(ship["timestamp"])>stamp(observed_ship["timestamp"]):return
        # A new explicit ship/loadout always wins. Only a bare same-ID login
        # can borrow metadata; a fresh Loadout with omitted data does not.
        is_loadout=mapping(inventory.get("ship")).get("source")=="Loadout"
        if not same and not is_loadout:
            # A bare new-ship login invalidates the last known other ship,
            # but is not evidence of its capacity or fitted loadout.
            self._save({"schema":1,"scope":scope})
            return
        if same and not is_loadout:
            ship={**ship,**observed_ship}
        else:ship=observed_ship
        last=clean_hold(prior.get("hold"),ship,now) if same else None
        display=clean_display(state.get("shipDisplay"),ship,now)
        old_display=clean_display(prior.get("display"),ship,now) if same else None
        raw_display=mapping(state.get("shipDisplay"))
        actual=inventory_hold(inventory.get("cargo"),ship,now) if state.get("cargo") is not None else None
        tracked=tracked_hold(inventory.get("mothershipCargo"),ship,now) if state.get("cargoDisplay") is not None else None
        hold=actual or tracked
        if hold is None:
            # A qualified current cockpit count can invalidate an old manifest;
            # preserve the total without inventing its commodity breakdown.
            n=quantity(raw_display.get("cargo"));at=observed(raw_display.get("timestamp"),now)
            if n is not None and at is not None and raw_display.get("mothership") is not True and (last is None or at>=stamp(last["timestamp"])):
                if last is not None and last["used"]==n and not last["partial"]:
                    hold=last
                else:
                    hold=clean_hold({"timestamp":raw_display["timestamp"],"used":n,
                                     "items":{} if n==0 else None,"partial":False},ship,now)
            else:hold=last
            if hold is not None and state.get("cargo") is None and state.get("cargoDisplay") is None:
                state["cargoDisplay"]=cargo_view(hold,ship)
        # Preserve last known cockpit readings only until new qualified
        # readings arrive; never copy stale mass/range/flight warnings.
        if not raw_display and old_display is not None:
            raw_display={**old_display,"lastObserved":True}
            state["shipDisplay"]=raw_display
        elif raw_display and old_display:
            missing={k:old_display[k] for k in DISPLAY_FIELDS if k not in raw_display and k in old_display}
            if missing:
                raw_display.update(missing,lastObserved=True)
                raw_display.pop("currentMass",None)
                raw_display.pop("currentJumpRange",None)
        retained={k:ship[k] for k in SHIP_FIELDS if k in ship and current.get(k) in (None,"")}
        if retained or hold is not None and ("cargo" not in raw_display):
            if not raw_display:
                raw_display={"timestamp":ship["timestamp"],"lastObserved":True}
                state["shipDisplay"]=raw_display
            if retained:
                raw_display["retainedShip"]={k:ship[k] for k in SHIP_FIELDS if k in ship}
                raw_display["lastObserved"]=True
            if hold is not None and "cargo" not in raw_display:
                raw_display.update(cargo=hold["used"],cargoPartial=hold["partial"],lastObserved=True)
        self._save({"schema":1,"scope":scope,"system":system,"ship":ship,
                    "display":clean_display(raw_display,ship,now) or display or old_display,"hold":hold})
