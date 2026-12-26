"""Local, owner-scoped EngineerProgress evidence. No network or game writes."""
from datetime import datetime,timezone
from engineer_catalogue import DATA

ENGINEERS={int(k):v for k,v in DATA["engineers"].items()}
STATE={"unlocked":"unlocked","invited":"invited","known":"known","acquainted":"known",
       "barred":"barred","unknown":"unknown","locked":"locked"}

def normalized(value):
    return (value.casefold().replace('"',"'").replace("’","'").strip()
            if isinstance(value,str) and len(value)<=100 else "")

BY_NAME={normalized(n["name"]):key for key,n in ENGINEERS.items()}

def instant(value):
    if not isinstance(value,str) or len(value)>40:return None
    try:
        value=datetime.fromisoformat(value.replace("Z","+00:00"))
        if value.tzinfo is not None and value<=datetime.now(timezone.utc):return value
    except (ValueError,OverflowError):pass
    return None

def account(value):
    return value.strip().casefold() if isinstance(value,str) and 0<len(value.strip())<=256 else ""

def fid(value):
    return value if isinstance(value,str) and 0<len(value)<=128 else None

def parse(row):
    if not isinstance(row,dict):raise ValueError("engineer row")
    name=normalized(row.get("Engineer"));by_name=BY_NAME.get(name)
    supplied=row.get("EngineerID")
    if supplied is not None and (type(supplied) is not int or not 0<supplied<2**53):raise ValueError("engineer id")
    if supplied is not None:
        if supplied not in ENGINEERS:
            if by_name is not None:raise ValueError("engineer identity conflict")
            return None
        if name and by_name!=supplied:raise ValueError("engineer identity conflict")
        key=supplied
    else:
        if not name:raise ValueError("engineer name")
        if by_name is None:return None
        key=by_name
    rank=row.get("Rank");percent=row.get("RankProgress");raw=row.get("Progress")
    if rank is not None and (type(rank) is not int or not 0<=rank<=5):raise ValueError("rank")
    if percent is not None and (type(percent) is not int or not 0<=percent<=100):raise ValueError("progress")
    if raw is None:
        # The game omits Progress on some ship reputation increments.
        state="unlocked" if ENGINEERS[key]["kind"]=="ship" and rank is not None and rank>=1 else "unknown"
    elif isinstance(raw,str) and raw.casefold() in STATE:state=STATE[raw.casefold()]
    else:state="unknown"
    if state!="unlocked" or ENGINEERS[key]["kind"]!="ship":
        rank=percent=None
    elif rank is not None and rank<1:
        rank=None
    return str(key),[state,rank,percent]

class EngineerProgress:
    def __init__(self):
        self.reset()

    def reset(self):
        self.owner="";self.fid=None;self.startup=None;self.active=False
        self.rows={};self.seen=None;self.updated=None;self.status="waiting"

    def invalidate_continuity(self):
        self.rows={};self.seen=None;self.updated=None
        self.status="review";self.startup=None

    def observe(self,event,commander):
        kind=event.get("event");owner=account(commander)
        if not owner:
            self.reset();return
        if owner!=self.owner:
            self.reset();self.owner=owner
        if kind=="Commander":
            self.reset();self.owner=owner
            if account(event.get("Name"))!=owner:return
            self.startup=instant(event.get("timestamp"));self.fid=fid(event.get("FID"))
            return
        if kind=="LoadGame":
            now=instant(event.get("timestamp"));load_fid=fid(event.get("FID"))
            retain=(self.startup is not None and self.seen is not None and now is not None
                    and self.startup<=self.seen<=now and (now-self.startup).total_seconds()<=180
                    and account(event.get("Commander"))==owner
                    and (self.fid is None or self.fid==load_fid))
            if not retain:self.reset();self.owner=owner
            self.startup=None
            self.fid=load_fid
            self.active=now is not None and account(event.get("Commander"))==owner
            return
        if kind=="Shutdown":
            self.reset();return
        if kind!="EngineerProgress":return
        when=instant(event.get("timestamp"))
        if not self.active and not(self.startup is not None and when is not None
            and 0<=(when-self.startup).total_seconds()<=180):return
        if when is None or self.seen is not None and when<self.seen:
            self.invalidate_continuity();return
        try:
            if "Engineers" in event:
                raw=event["Engineers"]
                if not isinstance(raw,list) or len(raw)>128:raise ValueError("engineer summary")
                rows={}
                for row in raw:
                    parsed=parse(row)
                    if parsed is None:continue
                    key,value=parsed
                    if key in rows:raise ValueError("duplicate engineer")
                    rows[key]=value
                self.rows=rows;self.status="observed"
            else:
                parsed=parse(event)
                if parsed is None:return
                key,value=parsed
                self.rows={**self.rows,key:value}
                if self.status!="observed":self.status="partial"
            self.seen=when;self.updated=event["timestamp"]
        except (ValueError,TypeError):
            self.invalidate_continuity()

    def snapshot(self):
        return {"status":self.status,"updatedAt":self.updated,"rows":dict(self.rows)}
