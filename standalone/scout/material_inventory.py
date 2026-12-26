"""Read-only ship engineering materials, reconstructed from journal evidence.

Separate from cargo, rewards, surveyor and any write authority. The complete
Materials baseline determines absent known types. Unsupported or inconsistent
mutations freeze the last confirmed view instead of manufacturing stock.
"""
from datetime import datetime
import re
from material_catalogue import CATALOGUE

CATEGORIES=("raw","manufactured","encoded")
LIMITS={1:300,2:250,3:200,4:150,5:100}
MAX_ROWS=384
MAX_STARTUP_SECONDS=300
MAX_COUNT=2**31-1
KEY=re.compile(r"[a-z0-9_]{1,100}\Z")
MUTATIONS={"MaterialCollected","MaterialDiscarded","MaterialTrade","MissionCompleted","Synthesis",
           "EngineerCraft","EngineerContribution","TechnologyBroker","ScientificResearch"}

def instant(value):
    if not isinstance(value,str) or len(value)>64:return None
    try:
        dt=datetime.fromisoformat(value.replace("Z","+00:00"))
        return dt if dt.tzinfo is not None else None
    except ValueError:return None

def symbol(value):
    if not isinstance(value,str):return None
    key=value.strip().casefold()
    if key.startswith("$") and key.endswith("_name;"):key=key[1:-6]
    return key if KEY.fullmatch(key) else None

def category(value):
    if not isinstance(value,str):return None
    key=value.strip().casefold()
    if key.startswith("$microresource_category_") and key.endswith(";"):
        key=key[len("$microresource_category_"):-1]
    return key if key in CATEGORIES else None

def count(value,positive=False):
    return value if type(value) is int and int(positive)<=value<=MAX_COUNT else None

def label(value):
    return value.strip() if isinstance(value,str) and 0<len(value.strip())<=120 and all(ord(c)>=32 and ord(c)!=127 for c in value) else None

def names(key,local=None):
    info=CATALOGUE.get(key)
    observed=label(local)
    if observed and not observed.startswith("$"):return observed
    return info[2] if info else key.replace("_"," ").title()

class MaterialInventory:
    def __init__(self):
        self.reset()
    def reset(self):
        self.owner=None
        self.startup_at=None
        self.startup_fid=None
        self.rows={}
        self.baseline=None
        self.seen=None
        self.last=None
        self.status="waiting"
        self.reason=None
        self._view=None
    def review(self,reason):
        self.status="review" if self.baseline else "waiting"
        self.reason=reason if self.baseline else None
        self._view=None
    def invalidate_continuity(self):
        # A missing journal record might have changed the inventory or
        # started another session. A fresh complete snapshot can reconcile.
        self.startup_at=self.startup_fid=None
        self.review("Material journal continuity unverified")
    def _complete(self,event):
        result={}
        for cat in CATEGORIES:
            items=event.get(cat.title())
            if not isinstance(items,list) or len(items)>MAX_ROWS:return None
            for row in items:
                if not isinstance(row,dict):return None
                key=symbol(row.get("Name"));qty=count(row.get("Count"))
                # A repeated identity in a complete snapshot is ambiguous.
                if not key or qty is None or key in result:return None
                result[key]=(cat,qty,names(key,row.get("Name_Localised")))
                if len(result)>MAX_ROWS-len(CATALOGUE):return None
        return result
    def _delta(self,row,sign,name_key="Name",count_key="Count",infer=False):
        if not isinstance(row,dict):raise ValueError("item")
        key=symbol(row.get(name_key));qty=count(row.get(count_key),positive=True)
        cat=category(row.get("Category"))
        known=CATALOGUE.get(key)
        old=self.rows.get(key)
        expected=old[0] if old else known[0] if known else None
        if "Category" in row and cat is None:raise ValueError("category")
        if infer and cat is None:cat=expected
        if not key or qty is None or not cat or (old and old[0]!=cat):raise ValueError("item identity")
        return key,cat,sign*qty,old[2] if old else names(key,row.get(name_key+"_Localised"))
    def _list(self,values,sign,infer=False):
        if not isinstance(values,list) or len(values)>MAX_ROWS:raise ValueError("item array")
        return [self._delta(row,sign,infer=infer) for row in values]
    def _movements(self,event):
        kind=event.get("event")
        if kind=="MaterialCollected":return [self._delta(event,1)]
        if kind in ("MaterialDiscarded","ScientificResearch"):return [self._delta(event,-1)]
        if kind=="MaterialTrade":
            paid=self._delta(event.get("Paid"),-1,"Material","Quantity")
            received=self._delta(event.get("Received"),1,"Material","Quantity")
            if paid[0]==received[0] or paid[1]!=received[1]:raise ValueError("trade identity")
            return [paid,received]
        if kind=="MissionCompleted":
            if "MaterialsReward" not in event:return []
            values=event["MaterialsReward"]
            if not isinstance(values,list) or len(values)>MAX_ROWS:raise ValueError("reward array")
            def on_foot(row):
                if not isinstance(row,dict) or not isinstance(row.get("Category"),str):return False
                cat=row["Category"].strip().casefold()
                if cat.startswith("$microresource_category_") and cat.endswith(";"):
                    cat=cat[len("$microresource_category_"):-1]
                return cat in ("item","items","component","components","data","consumable","consumables")
            return self._list([row for row in values if not on_foot(row)],1)
        if kind=="Synthesis":return self._list(event.get("Materials"),-1,True)
        if kind=="EngineerCraft":return self._list(event.get("Ingredients"),-1,True)
        if kind=="EngineerContribution":
            typ=event.get("Type")
            if isinstance(typ,str) and typ.casefold() in ("commodity","credits","bond","bounty","microresource","microresources"):return []
            if not isinstance(typ,str) or typ.casefold() not in ("material","materials"):raise ValueError("contribution type")
            return [self._delta(event,-1,"Material","Quantity",True)]
        if kind=="TechnologyBroker":
            if "Materials" in event:return self._list(event["Materials"],-1,True)
            if isinstance(event.get("Commodities"),list):return []
            raise ValueError("broker ingredients")
        return []
    def observe(self,event,commander):
        kind=event.get("event")
        owner=commander.strip().casefold() if isinstance(commander,str) and commander.strip() else None
        if owner!=self.owner:
            self.reset();self.owner=owner
        if not owner:return
        if kind=="Shutdown":
            self.reset();return
        if kind=="Commander":
            # Live Elite writes Commander -> Materials -> LoadGame at
            # login. Treat Commander as a new, owner-bound startup window,
            # rather than discarding the new baseline at LoadGame.
            self.reset();self.owner=owner
            name=event.get("Name")
            if isinstance(name,str) and name.strip().casefold()==owner:
                self.startup_at=instant(event.get("timestamp"))
                self.startup_fid=label(event.get("FID"))
            return
        if kind=="LoadGame":
            when=instant(event.get("timestamp"))
            baseline=instant(self.baseline)
            name=event.get("Commander")
            fid=label(event.get("FID"))
            qualified=(self.status=="ready" and self.startup_at is not None
                and baseline is not None and self.seen is not None and when is not None
                and self.startup_at<=baseline<=self.seen<=when
                and (when-self.startup_at).total_seconds()<=MAX_STARTUP_SECONDS
                and isinstance(name,str) and name.strip().casefold()==owner
                and (self.startup_fid is None or fid==self.startup_fid))
            if not qualified:
                self.reset();self.owner=owner
            # Consume startup evidence exactly once. A later bare LoadGame
            # must not inherit an old inventory, even for the same owner.
            self.startup_at=self.startup_fid=None
            return
        if kind!="Materials" and kind not in MUTATIONS:
            # Additional reward formats are not assumed to be understood.
            # Restrict this guard to explicit ship material payloads.
            if (kind in ("PowerplayClaimRewards","PowerplayReward","CommunityGoalReward") and
                    ("Materials" in event or "MaterialsReward" in event)):
                self.review("Unverified material reward")
            return
        when=instant(event.get("timestamp"))
        if when is None or self.seen is not None and when<self.seen:
            self.review("Material event ordering unverified");return
        if kind=="Materials":
            result=self._complete(event)
            if result is None:
                self.review("Incomplete material snapshot");return
            self.rows=result
            self.baseline=self.last=event["timestamp"]
            self.seen=when
            self.status="ready";self.reason=None;self._view=None
            return
        if self.status!="ready":return
        try:
            movements=self._movements(event)
            if not movements:return
            staged=dict(self.rows)
            for key,cat,change,name in movements:
                existing=staged.get(key)
                if existing and existing[0]!=cat:raise ValueError("category conflict")
                prior=existing[1] if existing else 0
                qty=prior+change
                if count(qty) is None:raise ValueError("stock underflow")
                # Current catalogue limits are advisory. Do not clamp an
                # exact baseline that exceeds them or silently guess a
                # truncated reward. A subsequent full snapshot reconciles.
                info=CATALOGUE.get(key);cap=LIMITS.get(info[1]) if info and info[0]==cat else None
                if cap is not None and prior<=cap<qty:raise ValueError("stock cap conflict")
                staged[key]=(cat,qty,name)
            if len(staged)>MAX_ROWS-len(CATALOGUE):raise ValueError("inventory limit")
        except (ValueError,TypeError,OverflowError):
            self.review("Material change could not be confirmed");return
        self.rows=staged;self.seen=when;self.last=event["timestamp"];self._view=None
    def snapshot(self):
        if self._view is not None:return self._view
        if self.baseline is None:
            self._view={"status":"waiting","updatedAt":None,"rows":[]}
            return self._view
        rows=[]
        for key in sorted(set(CATALOGUE)|set(self.rows)):
            known=CATALOGUE.get(key)
            cat,qty,name=self.rows[key] if key in self.rows else (known[0],0,known[2])
            grade=known[1] if known and known[0]==cat else None
            cap=LIMITS.get(grade)
            rows.append({"key":key,"name":name,"category":cat,"grade":grade,
                         "count":qty,"capacity":cap if cap is not None and qty<=cap else None})
        self._view={"status":self.status,"updatedAt":self.last,"rows":rows}
        if self.reason:self._view["reason"]=self.reason
        return self._view
