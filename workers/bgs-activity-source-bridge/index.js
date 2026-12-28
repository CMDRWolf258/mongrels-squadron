// Separate namespace-only rehearsal worker. The production MemberActivityStore
// is exported for local parity tests but its deployed entry point is unchanged.
import {BgsActivitySourceBridge} from '../../lib/bgs-evidence-source-bridge.js';
export {MemberActivityStore} from '../activity-store/index.js';
export {BgsActivityLedgerNamespace} from '../bgs-activity-ledger/index.js';
const MAX_BODY=8*1024*1024;
const response=(value,status=200)=>Response.json(value,{status,headers:{'Cache-Control':'no-store'}});
async function body(request){
  const reader=request.body?.getReader();if(!reader)throw new TypeError('bridge-body-required');
  const chunks=[];let size=0;
  for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>MAX_BODY){await reader.cancel();throw new TypeError('bridge-body-limit');}chunks.push(value);}
  const data=new Uint8Array(size);let offset=0;for(const chunk of chunks){data.set(chunk,offset);offset+=chunk.byteLength;}
  return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(data));
}
export class BgsActivitySourceBridgeNamespace {
  constructor(ctx,env){this.ctx=ctx;this.env=env;}
  async fetch(request){
    if(request.method!=='POST')return response({error:'method-not-allowed'},405);
    const path=new URL(request.url).pathname;if(!['/initialize','/merge','/read','/status','/drain'].includes(path))return response({error:'not-found'},404);
    try{
      // Use the actual named object, not a body-supplied member or source key.
      const owner=this.ctx.id.name,secret=this.env.BGS_ACTIVITY_PROJECTION_SECRET;
      if(typeof owner!=='string'||!owner||owner.length>120||typeof secret!=='string'||secret.length<32)throw new TypeError('bridge-scope-unavailable');
      const candidate=new BgsActivitySourceBridge(this.ctx.storage,{owner,secret});
      const data=await body(request);
      if(path==='/initialize')return response(await candidate.initialize(data.state));
      if(path==='/merge')return response(await candidate.merge(data));
      if(path==='/read')return response(await candidate.read());
      if(path==='/status')return response(await candidate.status());
      // Only private candidate binding accepts this delivery. Never take an
      // acknowledgement or destination URL from the requester.
      const ns=this.env.BGS_ACTIVITY_LEDGER;
      if(!ns)throw new TypeError('bridge-destination-unavailable');
      return response(await candidate.drainOne(async batch=>{
        const stub=ns.get(ns.idFromName('mongrel-activity-intelligence-rehearsal-v1'));
        const r=await stub.fetch('https://activity-ledger.internal/record',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(batch)});
        if(!r.ok)throw new TypeError('bridge-destination-unconfirmed');
        const value=await r.json();if(value.ok!==true)throw new TypeError('bridge-destination-unconfirmed');return value.result;
      }));
    }catch(e){
      const message=e instanceof TypeError&&/^bridge-[a-z-]+$/.test(e.message)?e.message:'bridge-operation-failed';
      const status=message==='bridge-queue-capacity-held'||message.startsWith('bridge-destination-')?503:message==='bridge-already-initialized'||message==='bridge-migration-required'?409:422;
      return response({error:message},status);
    }
  }
}
export default {fetch(){return new Response('Not found',{status:404});}};
