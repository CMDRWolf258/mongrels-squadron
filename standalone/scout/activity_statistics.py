"""Explicit local closed-journal statistics; never a reporting or payout source."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from collections import defaultdict
from activity_preview import ActivityPreview
from activity_history import NAME,session_view,read_session,CATEGORIES,MAX_ENTRIES

MAX_FILES=128
MAX_BYTES=64*1024*1024
MAX_PARTS=8
DAYS=90

def blank():
    return {k:{"count":0,"qualifiedValue":None} for k in dict.fromkeys(CATEGORIES.values())}

def combine(target,source):
    for category,row in source.items():
        total=target[category]
        total["count"]+=row["count"]
        if row["qualifiedValue"] is not None:
            total["qualifiedValue"]=(total["qualifiedValue"] or 0)+row["qualifiedValue"]

class StatisticsPreview(ActivityPreview):
    def reset(self):
        super().reset()
        self.days={}

    def add(self,raw,personal=False):
        view=session_view({"personalRows":[raw]} if personal else {"rows":[raw]},"stats")
        if not view["rows"]:
            return
        day=view["rows"][0]["time"][:10]
        combine(self.days.setdefault(day,blank()),view["totals"])

    def record(self,*args,**kwargs):
        super().record(*args,**kwargs)
        self.add(self.rows[-1])

    def observe_personal(self,kind,event):
        previous=self.personal_rows[-1] if self.personal_rows else None
        super().observe_personal(kind,event)
        if self.personal_rows and self.personal_rows[-1] is not previous:
            self.add(self.personal_rows[-1],personal=True)

def scan(directory,current_session,commander,version,*,now=None,cancelled=lambda:False):
    """Read up to 90 days of older closed sessions; never count the current session."""
    now=now or datetime.now(timezone.utc)
    if not isinstance(current_session,str) or not NAME.fullmatch(current_session+".01.log") or not commander or not version:
        raise ValueError("A qualified journal identity is required")
    cutoff=now-timedelta(days=DAYS)
    groups=defaultdict(dict)
    limited=False
    for i,path in enumerate(Path(directory).iterdir()):
        if cancelled():
            raise InterruptedError("Historical scan cancelled")
        if i>=MAX_ENTRIES:
            # An incomplete directory listing cannot safely establish which are newest.
            raise ValueError("Journal directory limit")
        match=NAME.fullmatch(path.name)
        if not match or match[1]>=current_session or not path.is_file():
            continue
        try:
            date=datetime.strptime(match[1][8:],"%Y-%m-%dT%H%M%S").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if date<cutoff-timedelta(days=1):
            continue
        part=int(match[2])
        group=groups[match[1]]
        group[part]=path if part not in group else None
    chosen=[]
    files=used=skipped=0
    for name,group in sorted(groups.items(),reverse=True):
        if not group or max(group)>MAX_PARTS or set(group)!=set(range(1,max(group)+1)) or any(p is None for p in group.values()):
            skipped+=1
            continue
        paths=[group[i] for i in range(1,max(group)+1)]
        try:
            size=sum(p.stat().st_size for p in paths)
        except OSError:
            skipped+=1
            continue
        if files+len(paths)>MAX_FILES or used+size>MAX_BYTES:
            limited=True
            break
        chosen.append((paths,size))
        files+=len(paths)
        used+=size
    daily={}
    sessions=0
    for paths,size in reversed(chosen):
        if cancelled():
            raise InterruptedError("Historical scan cancelled")
        verified=[]
        try:
            # Independent sessions intentionally do not inherit trade or mission provenance.
            read_session(paths,commander,version,None,now,preview_factory=StatisticsPreview,
                         max_age=timedelta(days=DAYS),on_verified=verified.append,max_bytes=size,cancelled=cancelled)
        except (OSError,ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
            verified.clear()
        if cancelled():
            raise InterruptedError("Historical scan cancelled")
        if not verified:
            skipped+=1
            continue
        sessions+=1
        for day,totals in verified[0].days.items():
            combine(daily.setdefault(day,blank()),totals)
    return {"days":dict(sorted(daily.items())),"sessions":sessions,"skipped":skipped,"limited":limited,
            "files":files,"bytes":used,"asOf":now.isoformat(),"coverageDays":DAYS}

def summarize(result,days):
    if days not in (7,30,90):
        raise ValueError("Unsupported period")
    today=datetime.fromisoformat(result["asOf"]).date()
    start=(today-timedelta(days=days-1)).isoformat()
    total=blank()
    for day,rows in result["days"].items():
        if start<=day<=today.isoformat():
            combine(total,rows)
    return total
