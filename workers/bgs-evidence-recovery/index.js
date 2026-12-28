// Candidate only: no deployment config, public routes, scheduler, or production
// binding. Only an empty isolated recovery object may accept validated batches.
import {BgsEvidenceRecovery,MAX_BATCH_BYTES} from '../../lib/bgs-evidence-recovery.js';
async function read(request){
  const reader=request.body?.getReader();if(!reader)throw new TypeError('recovery-body-required');
  const chunks=[];let length=0;
  for(;;){const {done,value}=await reader.read();if(done)break;length+=value.byteLength;if(length>MAX_BATCH_BYTES){await reader.cancel();throw new TypeError('recovery-body-too-large')}chunks.push(value);}
  const bytes=new Uint8Array(length);let p=0;for(const c of chunks){bytes.set(c,p);p+=c.length;}
  return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
}
const response=(value,status=200)=>Response.json(value,{status,headers:{'Cache-Control':'no-store'}});
export class BgsEvidenceRecoveryNamespace {
  constructor(ctx){this.recovery=new BgsEvidenceRecovery(ctx.storage);}
  async fetch(request){
    if(request.method!=='POST')return response({error:'method-not-allowed'},405);
    const path=new URL(request.url).pathname;
    if(!['/begin','/append','/seal','/inventory','/history','/receipt'].includes(path))return response({error:'not-found'},404);
    try{
      const data=await read(request),r=this.recovery;
      const result=path==='/begin'?await r.begin(data):path==='/append'?await r.append(data):path==='/seal'?r.seal():
        path==='/inventory'?r.inventory():path==='/history'?r.history(data):r.receipt(data);
      return response({ok:true,result});
    }catch(error){return response({ok:false,error:error instanceof TypeError&&/^recovery-[a-z-]+$/.test(error.message)?error.message:'recovery-operation-failed'},422);}
  }
}
export default {fetch(){return new Response('Not found',{status:404});}};
