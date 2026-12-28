// Namespace-only candidate. No publicly routed endpoint, deployment workflow
// or Pages binding. A later authenticated publisher adapter owns admission
// into this namespace; never send untrusted browser data to /capture.
import { prepareEvidenceCapture, EvidenceInputError, MAX_BODY_BYTES } from '../../lib/bgs-evidence.js';
import { BgsEvidenceStore, EvidenceCapacityError } from '../../lib/bgs-evidence-store.js';
const json=(data,status=200)=>Response.json(data,{status,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});
async function readBody(request,limit){
  if(Number(request.headers.get('Content-Length'))>limit)throw new EvidenceInputError('body-too-large');
  const reader=request.body?.getReader();if(!reader)throw new EvidenceInputError('body-required');
  const chunks=[];let n=0;
  for(;;){const {done,value}=await reader.read();if(done)break;n+=value.byteLength;if(n>limit){await reader.cancel();throw new EvidenceInputError('body-too-large')}chunks.push(value);}
  const bytes=new Uint8Array(n);let off=0;for(const chunk of chunks){bytes.set(chunk,off);off+=chunk.byteLength;}
  try{
    const data=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
    if(!data||typeof data!=='object'||Array.isArray(data))throw Error('invalid');
    return data;
  }catch{throw new EvidenceInputError('invalid-json-body')}
}
export class BgsEvidenceNamespace{
  constructor(ctx){this.store=new BgsEvidenceStore(ctx.storage);}
  async fetch(request){
    if(request.method!=='POST')return json({ok:false,error:'method-not-allowed'},405);
    const path=new URL(request.url).pathname;
    if(!['/capture','/history','/captures','/receipt'].includes(path))return json({ok:false,error:'not-found'},404);
    try{
      const receivedAt=new Date().toISOString();
      const body=await readBody(request,path==='/capture'?MAX_BODY_BYTES:4096);
      if(path==='/capture')return json({ok:true,...this.store.record(await prepareEvidenceCapture(body,receivedAt))});
      const result=path==='/history'?this.store.history(body):path==='/captures'?this.store.captures(body):this.store.receipt(body);
      return result?json({ok:true,...result}):json({ok:false,error:'not-found'},404);
    }catch(error){
      if(error instanceof EvidenceInputError)return json({ok:false,error:error.message},error.message==='body-too-large'?413:422);
      if(error instanceof TypeError&&/^invalid-/.test(error.message))return json({ok:false,error:error.message},422);
      if(error instanceof EvidenceCapacityError)return json({ok:false,error:error.message},503);
      console.error('BGS evidence namespace operation failed',error?.name||'Error');
      return json({ok:false,error:'evidence-store-unavailable'},503);
    }
  }
}
export default {fetch(){return new Response('Not found',{status:404});}};
