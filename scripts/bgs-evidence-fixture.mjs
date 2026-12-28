export const SOURCE='EliteHub Vault / EDDN', MONGREL='Regiment of Imperial Mongrels';
export const iso=ms=>new Date(ms).toISOString();
export const ID=i=>'00000000-0000-4000-8000-'+i.toString(16).padStart(12,'0');
export function syntheticPair({captureAt,reportAt,systems=1,offset=0,shift=0}){
  const presence={generatedAt:iso(captureAt-1000),source:SOURCE,faction:MONGREL,syncOk:true,requestedSystems:systems,successfulSystems:systems,systems:[]};
  const boards={generatedAt:iso(captureAt),source:SOURCE,faction:MONGREL,syncOk:true,requestedSystems:systems,successfulSystems:systems,sourcePresenceGeneratedAt:presence.generatedAt,systems:{}};
  for(let i=0;i<systems;i++){
    const n=i+offset,name='Synthetic '+n;
    const time=typeof reportAt==='number'?iso(reportAt):reportAt;
    presence.systems.push({name,source:SOURCE,present:true,formerPresence:false,ok:true,stale:false,control:MONGREL,systemReportedAt:time,influence:30+shift});
    const factions=[{name:MONGREL,influence:30+shift},{name:'Faction B',influence:70-shift}].map(x=>({...x,source:SOURCE,updatedAt:time,state:'None',activeStates:[],pendingStates:[],recoveringStates:[]}));
    boards.systems[name]={name,systemId:ID(n),systemAddress:String(10000000000000000n+BigInt(n)),factionsObservedAt:time,ok:true,stale:false,updatedAt:time,factionCount:factions.length,factions,observationEvidence:{contract:"vault-board-v1",status:"qualified",connectionComplete:true,nodeCount:factions.length,totalCount:factions.length,reason:null}};
  }
  return {presence,boards};
}
