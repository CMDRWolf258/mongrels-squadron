"""Volatile journal-only purchase provenance. No EDMC state or network access.

FIFO is provisional, not proof of physical commodity identity. Unknown
carrier stock is never promoted to purchased stock. Earlier journal context
requires a matching current carrier observation before use.
"""
from copy import deepcopy
from inventory_comparison import commodity_key

MAX_QTY=25000
MAX_KEYS=128
MAX_LOTS=512


def quantity(value):
    return value if type(value) is int and 0<=value<=MAX_QTY else None


def total(lots):
    return sum(qty for _,qty in lots)


def add(lots,source,qty):
    if qty<=0:
        return
    if lots and lots[-1][0]==source:
        lots[-1]=(source,lots[-1][1]+qty)
    else:
        lots.append((source,qty))
    if len(lots)>MAX_LOTS:
        lots[:]=[("unknown",total(lots))]


def consume(lots,qty):
    out=[]
    while qty and lots:
        source,available=lots[0]
        n=min(qty,available)
        add(out,source,n)
        qty-=n
        if n==available:
            lots.pop(0)
        else:
            lots[0]=(source,available-n)
    add(out,"unknown",qty)
    return out


class TradeProvenance:
    def __init__(self):
        self.reset()

    def reset(self):
        self.ship=None
        self.carrier_id=None
        self.stored={}
        self.carrier_known=False
        self.pending_storage=None

    def invalidate_ship(self):
        self.ship=None

    def owner(self,carrier_id,empty,observed_count=None):
        pending,self.pending_storage=self.pending_storage,None
        if carrier_id is None or carrier_id!=self.carrier_id:
            self.stored={}
            self.carrier_known=False
        self.carrier_id=carrier_id
        if carrier_id is not None and empty:
            self.stored={}
            self.carrier_known=True
        elif (pending is not None and carrier_id==pending["carrier"]
                and observed_count is not None and observed_count==sum(total(v) for v in pending["stored"].values())):
            self.stored=deepcopy(pending["stored"])
            self.carrier_known=True
        elif self.carrier_known and observed_count!=sum(total(v) for v in self.stored.values()):
            self.invalidate_storage()

    def context(self):
        if self.carrier_id is None or not self.carrier_known:
            return None
        return {"carrier":self.carrier_id,"stored":deepcopy(self.stored)}

    def restore_context(self,value):
        self.pending_storage=deepcopy(value)

    def invalidate_storage(self):
        self.stored={}
        self.carrier_known=False
        self.pending_storage=None

    def inventory(self,event):
        vessel=event.get("Vessel","Ship")
        if not isinstance(vessel,str) or vessel.casefold()!="ship":
            self.invalidate_ship()
            return
        n=quantity(event.get("Count"))
        rows=event.get("Inventory")
        if n is None:
            self.invalidate_ship()
            return
        if rows is None:
            if n==0:
                self.ship={}
            elif self.ship is not None and n!=sum(total(v) for v in self.ship.values()):
                self.invalidate_ship()
            return
        if not isinstance(rows,list) or len(rows)>MAX_KEYS:
            self.invalidate_ship()
            return
        actual={}
        unknown=set()
        for row in rows:
            if not isinstance(row,dict):
                self.invalidate_ship()
                return
            key=commodity_key(row.get("Name") or row.get("Type"))
            qty=quantity(row.get("Count"))
            if key is None or qty is None:
                self.invalidate_ship()
                return
            if qty:
                actual[key]=actual.get(key,0)+qty
            if row.get("Stolen",0)!=0 or row.get("MissionID") is not None:
                unknown.add(key)
        if sum(actual.values())!=n:
            self.invalidate_ship()
            return
        before=self.ship or {}
        self.ship={key:before[key] if key in before and total(before[key])==qty and key not in unknown
                   else [("unknown",qty)] for key,qty in actual.items()}

    def buy(self,event,station_ok,carrier):
        key=commodity_key(event.get("Type"))
        qty=quantity(event.get("Count"))
        if self.ship is None:
            return
        if (not key or not qty or not station_ok or event.get("BlackMarket") or event.get("StolenGoods")
                or sum(total(v) for v in self.ship.values())+qty>MAX_QTY
                or key not in self.ship and len(self.ship)>=MAX_KEYS):
            self.invalidate_ship()
            return
        add(self.ship.setdefault(key,[]),"carrier_market" if carrier else "station_market",qty)

    def mutate(self,event,source):
        key=commodity_key(event.get("Type"))
        qty=quantity(event.get("Count",1))
        if self.ship is None:
            return
        if not key or not qty or sum(total(v) for v in self.ship.values())+qty>MAX_QTY or key not in self.ship and len(self.ship)>=MAX_KEYS:
            self.invalidate_ship()
            return
        add(self.ship.setdefault(key,[]),source,qty)

    def sale(self,key,qty):
        if self.ship is None or not key or not qty:
            self.invalidate_ship()
            return "unknown"
        lots=self.ship.get(key,[])
        if total(lots)<qty:
            self.invalidate_ship()
            return "unknown"
        consumed=consume(lots,qty)
        if not lots:
            self.ship.pop(key,None)
        sources={source for source,_ in consumed}
        return next(iter(sources)) if len(sources)==1 else "mixed"

    def transfer(self,event,market,carrier):
        if (not carrier or self.carrier_id is None or market!=self.carrier_id
                or not self.carrier_known or self.ship is None):
            self.invalidate_ship()
            self.invalidate_storage()
            return
        rows=event.get("Transfers")
        if not isinstance(rows,list) or not 1<=len(rows)<=MAX_KEYS:
            self.invalidate_ship()
            self.invalidate_storage()
            return
        ship,stored=deepcopy(self.ship),deepcopy(self.stored)
        for row in rows:
            if not isinstance(row,dict):
                self.invalidate_ship()
                self.invalidate_storage()
                return
            key=commodity_key(row.get("Type"))
            qty=quantity(row.get("Count"))
            direction=row.get("Direction")
            if not key or not qty or direction not in ("tocarrier","toship"):
                self.invalidate_ship()
                self.invalidate_storage()
                return
            src,dst=(ship,stored) if direction=="tocarrier" else (stored,ship)
            lots=src.get(key,[])
            if total(lots)<qty or key not in dst and len(dst)>=MAX_KEYS:
                self.invalidate_ship()
                self.invalidate_storage()
                return
            for source,n in consume(lots,qty):
                add(dst.setdefault(key,[]),source,n)
            if not lots:
                src.pop(key,None)
            if sum(total(v) for v in dst.values())>MAX_QTY:
                self.invalidate_ship()
                self.invalidate_storage()
                return
        self.ship,self.stored=ship,stored

    def summary(self):
        return {"shipInventoryKnown":self.ship is not None,
                "personalCarrierObserved":self.carrier_id is not None,
                "carrierStorageBaselineKnown":self.carrier_known,
                "carrierRecoveryPending":self.pending_storage is not None,
                "trackedStationPurchasedShip":sum(q for lots in (self.ship or {}).values() for src,q in lots if src=="station_market"),
                "trackedStationPurchasedCarrier":sum(q for lots in self.stored.values() for src,q in lots if src=="station_market")}
