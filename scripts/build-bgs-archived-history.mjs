// Recover publicly reported BGS observations from historical Git commits.
// No Frontier/third-party queries, Worker calls, KV writes or scheduling.
import { execFileSync } from 'node:child_process';
import { writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const TIME=/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$/;
const clean=value=>String(value??'').trim();
const finiteInfluence=value=>{
  if(value===null||value===undefined||value==='')return null;
  const n=Number(value);
  return Number.isFinite(n)&&n>=0&&n<=100?n:null;
};
const validTimestamp=value=>typeof value==='string'&&TIME.test(value)&&Number.isFinite(Date.parse(value));

export function buildArchivedBgsHistory(captures=[]) {
  const observations=new Map(),previous=new Map();
  const used=[],skipped=[];
  const ordered=[...captures].sort((a,b)=>String(a?.presence?.generatedAt||'').localeCompare(String(b?.presence?.generatedAt||'')));
  for(const item of ordered){
    const data=item?.presence||{};
    const at=data.generatedAt;
    const commit=clean(item?.commit);
    if(!/^[0-9a-f]{40}$/.test(commit)||!validTimestamp(at)
      ||data.syncOk!==true||!Array.isArray(data.systems)
      ||!Number.isSafeInteger(data.requestedSystems)
      ||data.requestedSystems<=0
      ||data.successfulSystems!==data.requestedSystems){
      skipped.push({commit:commit.slice(0,12),reason:'Incomplete or unverified refresh'});
      continue;
    }
    const seen=new Set(),pending=[];
    let complete=true;
    for(const row of data.systems){
      if(!row||row.present===false||row.formerPresence===true)continue;
      const name=clean(row.name),key=name.toLowerCase();
      if(!name||seen.has(key)){complete=false;break}
      seen.add(key);
      const influence=finiteInfluence(row.influence);
      const reportAt=clean(row.sourceUpdated);
      // Treat a timezone-less provider timestamp as text, NOT a fabricated UTC instant.
      if(influence===null||!reportAt)continue;
      const signature=JSON.stringify([reportAt,influence,clean(row.state),clean(row.control),clean(row.security)]);
      if(previous.get(key)===signature)continue;
      pending.push({key,name,signature,point:{
        archivedAt:at,reportedAt:reportAt,influence,
        state:clean(row.state),control:clean(row.control),security:clean(row.security),
        commit:commit.slice(0,12),
      }});
    }
    if(!complete||seen.size!==data.requestedSystems){
      skipped.push({commit:commit.slice(0,12),reason:'System coverage inconsistent'});
      continue;
    }
    for(const item of pending){
      const entry=observations.get(item.key)||{name:item.name,points:[]};
      entry.points.push(item.point);
      observations.set(item.key,entry);
      previous.set(item.key,item.signature);
    }
    used.push({commit:commit.slice(0,12),archivedAt:at});
  }
  const systems=[...observations.values()]
    .filter(row=>row.points.length)
    .sort((a,b)=>a.name.localeCompare(b.name));
  return {
    schemaVersion:1,
    metadata:{
      kind:'sampled-github-bgs-refresh-archive',
      source:'Public BGS presence snapshots retained in GitHub commits',
      archiveOnly:true,
      snapshotCount:used.length,
      startAt:used[0]?.archivedAt||null,
      endAt:used.at(-1)?.archivedAt||null,
      systemCount:systems.length,
      sampling:'Selected committed refreshes; repeated identical reports collapsed',
      caveat:'Archive capture times are not BGS tick times; source report timestamps are preserved without timezone assumptions.',
      commits:used,
      skipped,
    },
    systems,
  };
}

export function selectedDailyCommits(log='',step=3,maxDays=90) {
  const daily=new Map();
  for(const row of String(log).split('\n')){
    const [sha,date]=row.trim().split('|');
    if(!/^[0-9a-f]{40}$/.test(sha)||!validTimestamp(date))continue;
    const day=date.slice(0,10);
    if(!daily.has(day))daily.set(day,{commit:sha,committedAt:date});
  }
  const newestFirst=[...daily.values()].slice(0,Math.max(1,Math.min(365,maxDays)));
  const oldestFirst=newestFirst.reverse();
  return oldestFirst.filter((_,i)=>i%Math.max(1,step)===0||i===oldestFirst.length-1);
}

if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url){
  const step=Number(process.env.BGS_ARCHIVE_DAY_STEP||3);
  const maxDays=Number(process.env.BGS_ARCHIVE_MAX_DAYS||90);
  const log=execFileSync('git',['log','--format=%H|%cI','--','data/live-bgs.json'],{encoding:'utf8',maxBuffer:8*1024*1024});
  const selected=selectedDailyCommits(log,step,maxDays);
  const captures=selected.map(row=>{
    const raw=execFileSync('git',['show',row.commit+':data/live-bgs.json'],{encoding:'utf8',maxBuffer:5*1024*1024});
    return {commit:row.commit,presence:JSON.parse(raw)};
  });
  const result=buildArchivedBgsHistory(captures);
  if(!result.metadata.snapshotCount)throw Error('No verified BGS archive snapshots recovered');
  const out=resolve(process.env.BGS_ARCHIVE_OUTPUT||'data/bgs-archived-history.json');
  writeFileSync(out,JSON.stringify(result,null,0)+'\n','utf8');
  process.stdout.write('Archived '+result.metadata.snapshotCount+' verified refreshes, '+result.metadata.systemCount+' systems; '+result.metadata.skipped.length+' skipped.\n');
}
