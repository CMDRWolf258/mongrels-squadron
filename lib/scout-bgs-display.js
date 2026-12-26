// Read-only summary of BGS observations already accepted into the squadron's
// shared ledger. Never include reporter identifiers, tokens, coordinates,
// ship telemetry, or unapproved journal events. No additional KV operations.
export const DISPLAY_BGS_MAX_ROWS=128;
export const DISPLAY_BGS_MAX_BYTES=96*1024;
const FACTION='regiment of imperial mongrels';
const text=(v,n=140)=>typeof v==='string'?v.trim().slice(0,n):'';
const knownEvents=new Set(['Location','FSDJump','CarrierJump']);
const date=(v,now)=>{
  if(typeof v!=='string'||v.length>64)return null;
  const t=Date.parse(v);
  return Number.isFinite(t)&&t<=now?new Date(t).toISOString():null;
};
const states=v=>Array.isArray(v)&&v.length<=12&&v.every(x=>typeof x==='string'&&text(x,80))?v.map(x=>text(x,80)):null;
function normalize(row,key,now){
  if(!row||typeof row!=='object'||!knownEvents.has(row.event))return null;
  const name=text(row.system),timestamp=date(row.updatedAt,now);
  if(!name||name.toLowerCase()!==text(key).toLowerCase()||!timestamp||!Number.isSafeInteger(row.systemAddress)||row.systemAddress<=0)return null;
  if(!Array.isArray(row.factions)||!row.factions.some(f=>text(f?.name,120).toLowerCase()===FACTION))return null;
  const population=Number.isSafeInteger(row.population)&&row.population>=0?row.population:null;
  const result={name,address:String(row.systemAddress),updatedAt:timestamp,population,
    government:text(row.governmentLocalized||row.government,120),
    security:text(row.securityLocalized||row.security,120),
    controllingFaction:text(row.systemFaction?.name,120),factions:[],bgsFactionsKnown:false};
  const seen=new Set();
  if(row.factions.length<=20){
    const factions=[];
    for(const f of row.factions){
      const n=text(f?.name,120),v=f?.influence,a=states(f?.activeStates),p=states(f?.pendingStates),r=states(f?.recoveringStates);
      if(!n||seen.has(n.toLowerCase())||typeof v!=='number'||!Number.isFinite(v)||v<0||v>100||!a||!p||!r)break;
      seen.add(n.toLowerCase());
      factions.push({name:n,influence:v,state:text(f.state,80),states:a,pending:p,recovering:r,government:text(f.government,80)});
    }
    if(factions.length===row.factions.length&&Math.abs(factions.reduce((sum,f)=>sum+f.influence,0)-100)<=1){
      result.factions=factions;result.bgsFactionsKnown=true;
    }
  }
  return result;
}
export function summarizeScoutBgs(state,now=Date.now()){
  const candidates=Object.entries(state?.systems||{}).map(([key,row])=>normalize(row,key,now)).filter(Boolean)
    .sort((a,b)=>Date.parse(b.updatedAt)-Date.parse(a.updatedAt)||a.name.localeCompare(b.name));
  const result=[],keys=new Set(),encoder=new TextEncoder();let size=2;
  for(const r of candidates){
    const key=r.address+'|'+r.name.toLowerCase();
    if(keys.has(key))continue;
    const length=encoder.encode(JSON.stringify(r)).length+1;
    if(result.length>=DISPLAY_BGS_MAX_ROWS||size+length>DISPLAY_BGS_MAX_BYTES)break;
    result.push(r);keys.add(key);size+=length;
  }
  return result;
}
