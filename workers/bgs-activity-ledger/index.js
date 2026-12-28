// Local qualification only. No wrangler config or production binding, no
// web-accessible endpoints, no automatic delivery or source integration.
import {BgsActivityLedger,BgsActivityOutbox,MAX_LEDGER_BATCH_BYTES} from '../../lib/bgs-evidence-activity-ledger.js';
import {activityArchiveCheckpoint,activityArchivePage} from '../../lib/bgs-evidence-activity-archive.js';
const response=(x,status=200)=>Response.json(x,{status,headers:{'Cache-Control':'no-store'}});
async function body(request){
  const reader=request.body?.getReader();if(!reader)throw new TypeError('ledger-body-required');
  const chunks=[];let size=0;
  for(;;){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>MAX_LEDGER_BATCH_BYTES){await reader.cancel();throw new TypeError('ledger-body-limit');}chunks.push(value);}
  const data=new Uint8Array(size);let offset=0;for(const chunk of chunks){data.set(chunk,offset);offset+=chunk.byteLength;}
  return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(data));
}
async function handle(request,routes){
  if(request.method!=='POST')return response({error:'method-not-allowed'},405);
  const route=routes[new URL(request.url).pathname];if(!route)return response({error:'not-found'},404);
  try{return response({ok:true,result:await route(await body(request))});}
  catch(e){return response({ok:false,error:e instanceof TypeError&&/^ledger-[a-z-]+$/.test(e.message)?e.message:'ledger-operation-failed'},422);}
}
export class BgsActivityLedgerNamespace {
  constructor(ctx){this.ledger=new BgsActivityLedger(ctx.storage);}
  fetch(request){return handle(request,{'/record':v=>this.ledger.record(v),'/history':v=>this.ledger.history(v),'/inventory':()=>this.ledger.inventory(),'/archive-checkpoint':()=>activityArchiveCheckpoint(this.ledger.sql),'/archive-page':v=>activityArchivePage(this.ledger.sql,v)});}
}
export class BgsActivityOutboxNamespace {
  constructor(ctx){this.outbox=new BgsActivityOutbox(ctx.storage);}
  fetch(request){return handle(request,{'/stage':v=>this.outbox.stage(v),'/pending':v=>this.outbox.pending(v.ownerKey),'/ack':v=>this.outbox.acknowledge(v)});}
}
export default {fetch(){return new Response('Not found',{status:404});}};
