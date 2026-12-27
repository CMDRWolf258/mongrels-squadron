"""Opt-in synthetic serial pipeline exercise, no real journals, account or delivery.
Run against exact source trees; measures one journal read, reporting summary, real
loopback bridge round-trip, HUD assembly and serialization per virtual 1s poll.
Not a production scheduler, native renderer benchmark or gameplay test.
"""
import argparse,ast,hashlib,json,math,sqlite3,statistics,sys,threading,time
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import build_opener,ProxyHandler

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('source_tree',type=Path)
parser.add_argument('--polls',type=int,default=40)
args=parser.parse_args()
if not 1<=args.polls<=1000:parser.error('Use 1–1000 polls per case.')
root=args.source_tree.resolve()
sys.path[:0]=[str(root/'standalone/scout'),str(root/'downloads/mongrel-hud'),str(root/'downloads/mongrel-scout')]
from journal_reader import JournalReader
from hud_bridge import HudBridge
from desktop import Desktop
import live_reporting as report
import mongrel_hud as hud

def make_schema(db):
    def strings(p):return [n.value for n in ast.walk(ast.parse(p.read_text(encoding='utf-8'))) if isinstance(n,ast.Constant) and isinstance(n.value,str)]
    cut,live=[strings(root/'standalone/scout'/p) for p in ('report_cutover.py','live_reporting.py')]
    db.executescript(next(s for s in cut if 'CREATE TABLE runs' in s))
    for name in ('receipts','archived_report_payloads','report_owners','resolutions'):
        db.execute(next(s for s in live if f'CREATE TABLE IF NOT EXISTS {name} (' in s))
class Shadow:
    def reset(self,*a):pass
    def observe(self,*a):pass
    def snapshot(self):return {}
def event(name,**fields):
    return json.dumps({'event':name,'timestamp':'2026-12-13T08:00:00Z',**fields})+'\n'
def stats(s):
    return [round(statistics.mean(s),3),round(statistics.median(s),3),round(sorted(s)[math.ceil(.95*len(s))-1],3)]
def run(n,rows,write_every,large):
    with TemporaryDirectory() as temp:
        p=Path(temp); logs=p/'logs';logs.mkdir()
        for i in range(n):
            (logs/f"Journal.{(datetime(2025,1,1)+timedelta(seconds=i)):%Y-%m-%dT%H%M%S}.01.log").touch()
        (logs/'Journal.2026-12-13T080000.01.log').write_text(event('Fileheader',gameversion='4.0',part=1)+event('LoadGame',Commander='Fixture',Ship='Type8',ShipID=8,GameMode='Solo')+event('Location',StarSystem='Sol',SystemAddress=42)+event('Cargo',Vessel='Ship',Count=0),encoding='utf-8')
        reader=JournalReader(logs,shadow_surveyor=Shadow())
        assert not reader.poll()['unread']
        with (logs/'Journal.2026-12-13T080000.01.log').open('a') as f:f.write(event('Cargo',Vessel='Ship',Count=0,timestamp=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()))
        _,initial=Desktop.read(reader,logs)
        assert initial['hudCompatibilityReady'],initial.get('status')
        db=sqlite3.connect(p/'synthetic.sqlite3',isolation_level=None)
        make_schema(db)
        db.executemany('INSERT INTO runs VALUES(?,?,?,?,?,?,?,?)',[('past','scope','','',0,'',0,'closed'),('current','scope','','',0,'',0,'capturing')])
        db.executemany('INSERT INTO report_owners VALUES(?,?)',[('past','owner'),('current','owner')])
        db.execute('BEGIN')
        db.executemany('INSERT INTO reports VALUES(?,?,?,?,?,?,?,?)',[(str(i),'past','activity','fixture',i,'source','hash','') for i in range(rows)])
        db.executemany('INSERT INTO receipts VALUES(?,?,?,?,?,?)',[(str(i),'past',1,'acknowledged',0,'fixture') for i in range(rows)])
        db.executemany('INSERT INTO archived_report_payloads VALUES(?,?,?)',[(str(i),'hash','{"synthetic":1}') for i in range(rows)])
        db.execute('COMMIT')
        cap=object.__new__(report.LiveDeliveryCapture)
        cap.connection=db;cap.run='current';cap.scope='scope';cap.transport=SimpleNamespace(owner_key='owner');cap.resume_pending=True;cap.send_blocked=False;cap.reason='capturing';cap._delivery_allowed=lambda:True
        tick=[0.]
        # Replace only the reporting module's clock binding (not global time)
        # so its real 10s forced-refresh behavior is included.
        if hasattr(report,'SUMMARY_RECHECK_SECONDS'):report.time=SimpleNamespace(monotonic=lambda:tick[0])
        store=hud.LocalStore(p/'state.json')
        with patch.object(threading.Thread,'start'),patch.multiple(hud.MongrelHudApp,_restore_scheduled_voice=lambda self:None,_refresh_voice_pack_status=lambda self:None,_ensure_voice_worker=lambda self:None):
            app=hud.MongrelHudApp(store,'<html></html>')
        bridge=HudBridge(port=0);bridge.session='fixture-session'
        url=bridge.start();opener=build_opener(ProxyHandler({}))
        stages={k:[] for k in ('journal','reporting','bridge','http','controller','serialize','total')}
        digest=hashlib.sha256();sizes=[];queries=[];cursor=0
        def do_poll(i,measure):
            nonlocal cursor
            tick[0]=float(i)
            if write_every and i%write_every==0:
                db.execute("UPDATE runs SET cursor_offset=cursor_offset+1 WHERE id='current'");cursor+=1
            start=time.perf_counter_ns()
            _,snap=Desktop.read(reader,logs);t1=time.perf_counter_ns()
            summary=cap.summary();t2=time.perf_counter_ns()
            bridge.publish(snap);t3=time.perf_counter_ns()
            with opener.open(url+'/v1/state',timeout=3) as res:
                assert res.status==200
                payload=json.load(res)
            t4=time.perf_counter_ns()
            assert summary['outboxStates']=={'acknowledged':rows}
            assert payload['commander']=='Fixture' and str(payload['system']['address'])=='42',(payload.get('system'),payload.keys())
            # Synthetic large display feed injected after the real local HTTP
            # decode; no site or website access. Fresh heading changes each poll.
            if large:
                payload['siteFeed']={'carriers':[{'id':str(j),'marketId':str(3700001000+j),'name':f'Fixture {j}'} for j in range(100)]}
                payload['exploration']={'bodies':[{'bodyName':f'Fixture {j}','bioSignals':3,'materials':{'iron':20,'nickel':10}} for j in range(100)]}
            if not isinstance(payload.get('status'),dict):payload['status']={}
            payload['status']['heading']=i%360
            with app.lock:app.snapshot=hud.ScoutSnapshot(payload,True,'')
            c=app.controller_state();t5=time.perf_counter_ns()
            raw=json.dumps(c,sort_keys=True,allow_nan=False);t6=time.perf_counter_ns()
            assert c['connected'] and c['scout']['commander']=='Fixture'
            if measure:
                for key,value in zip(stages,(t1-start,t2-t1,t3-t2,t4-t3,t5-t4,t6-t5,t6-start)):stages[key].append(value/1e6)
                sizes.append(len(raw))
                # Verify stable selected downstream semantic fields, not
                # generated ids, clocks or timestamps.
                digest.update(json.dumps([summary,c['connected'],c['scout']['commander'],c['scout']['system'],c['scout']['status'].get('heading'),c['routeCopyAllowed'],c['sites'],c['miningLocations']],sort_keys=True).encode())
        try:
            for i in range(-5,0):do_poll(i,False)
            cap._summary_cache=None
            db.set_trace_callback(queries.append)
            for i in range(args.polls):do_poll(i,True)
            db.set_trace_callback(None)
            aggregates=sum('COUNT(*)' in q.upper() for q in queries)
            if args.polls==40:
                expected=160 if not hasattr(report,'SUMMARY_RECHECK_SECONDS') else (12 if write_every is None else 120//write_every)
                assert aggregates==expected,(aggregates,expected)
            print(json.dumps({'files':n,'reports':rows,'write_every':write_every,'polls':args.polls,'stages_mean_median_p95_ms':{k:stats(v) for k,v in stages.items()},'aggregate_sql':aggregates,'output_bytes':min(sizes),'semantic_digest':digest.hexdigest()}),flush=True)
        finally:
            db.close();bridge.close()
for case in [(100,100,None,False),(5000,50000,None,True),(5000,50000,5,True),(5000,50000,1,True)]:
    run(*case)
