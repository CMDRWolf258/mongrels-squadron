// Internal opt-in adapter. No snapshot writes, no provider requests, no
// public reads, no archive import, and no automatic namespace provisioning.
import { MAX_BYTES, readPair, validatePair } from './bgs-snapshot-store.js';
import { evidenceClock, validDigest, MAX_CAPTURE_AGE_MS } from './bgs-evidence.js';

const DOMAIN='mongrel-bgs-evidence-capture-v1\n';
const enc=new TextEncoder();
const reply=(value,status=200)=>Response.json(value,{status,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});
async function bodyBytes(request){
  if(Number(request.headers.get('Content-Length'))>MAX_BYTES)throw new RangeError('size');
  const reader=request.body?.getReader();
  if(!reader)throw Error('empty');
  const chunks=[];let n=0;
  for(;;){
    const {done,value}=await reader.read();if(done)break;
    n+=value.byteLength;if(n>MAX_BYTES){await reader.cancel();throw new RangeError('size')}chunks.push(value);
  }
  const bytes=new Uint8Array(n);let offset=0;
  for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length}
  return bytes;
}
async function authentic(request,env,body){
  const secret=String(env?.BGS_PUBLISH_TOKEN||env?.SCOUT_DISCORD_CRON_TOKEN||'').trim();
  const signature=request.headers.get('X-BGS-Signature')||'';
  if(secret.length<24||!/^v1=[a-f0-9]{64}$/.test(signature))return false;
  const key=await crypto.subtle.importKey('raw',enc.encode(secret),{name:'HMAC',hash:'SHA-256'},false,['verify']);
  const prefix=enc.encode(DOMAIN),message=new Uint8Array(prefix.length+body.length);
  message.set(prefix);message.set(body,prefix.length);
  return crypto.subtle.verify('HMAC',key,Uint8Array.from(signature.slice(3).match(/../g),h=>parseInt(h,16)),message);
}
function validReceipt(receipt,pair){
  const t=receipt?.totals;
  const counts=['systems','admitted','held','rejected','newReports','repeatedReports'];
  const repeatedQualified=t?.systems-t?.admitted-t?.held-t?.rejected;
  return receipt?.ok===true&&receipt.version===1&&receipt.mode==='live'&&validDigest(receipt.captureId)&&
    Number.isSafeInteger(receipt.sequence)&&receipt.sequence>0&&typeof receipt.unchanged==='boolean'&&
    typeof receipt.generationConflict==='boolean'&&typeof receipt.lateCapture==='boolean'&&
    receipt.tickConfirmed===false&&receipt.calibrationEligible===false&&
    evidenceClock(receipt.presenceGeneratedAt)?.key===evidenceClock(pair.presence.generatedAt)?.key&&
    evidenceClock(receipt.boardsGeneratedAt)?.key===evidenceClock(pair.boards.generatedAt)?.key&&
    counts.every(k=>Number.isSafeInteger(t?.[k])&&t[k]>=0)&&t.systems===pair.presence.requestedSystems&&
    Number.isSafeInteger(repeatedQualified)&&repeatedQualified>=0&&repeatedQualified<=t.repeatedReports&&
    t.newReports+t.repeatedReports===t.systems-t.rejected;
}
export async function capturePublishedEvidence({request,env}){
  if(request.method!=='POST')return reply({ok:false,error:'method-not-allowed'},405);
  if(!/^v1=[a-f0-9]{64}$/.test(request.headers.get('X-BGS-Signature')||''))return reply({ok:false,error:'invalid-signature'},401);
  let raw;
  try{
    raw=await bodyBytes(request);
    if(!await authentic(request,env,raw))return reply({ok:false,error:'invalid-signature'},401);
  }catch(e){return reply({ok:false,error:'invalid-request'},e instanceof RangeError?413:400)}
  // Independent second opt-in. The scheduler's opt-in alone cannot write.
  if(env?.BGS_EVIDENCE_MODE!=='capture')return reply({ok:false,error:'evidence-capture-disabled'},503);
  const binding=env?.BGS_EVIDENCE;
  if(!binding?.idFromName||!binding?.get||!env?.DAILY_ORDERS?.get)return reply({ok:false,error:'evidence-storage-unconfigured'},503);
  let pair;
  try{
    pair=validatePair(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw)));
    const p=evidenceClock(pair.presence.generatedAt),b=evidenceClock(pair.boards.generatedAt),now=Date.now();
    if(!p?.utc||!b?.utc||p.ms<now-MAX_CAPTURE_AGE_MS||b.ms>now||p.key!==evidenceClock(pair.boards.sourcePresenceGeneratedAt)?.key)
      return reply({ok:false,error:'capture-outside-live-window'},422);
  }catch{return reply({ok:false,error:'invalid-published-pair'},422)}
  try{
    const current=await readPair(env,request);
    if(current.source!=='cloudflare-kv'||JSON.stringify(current.pair)!==JSON.stringify(pair))
      return reply({ok:false,error:'not-current-published-pair'},409);
    const id=binding.idFromName('mongrel-bgs-evidence-v1');
    const result=await binding.get(id).fetch('https://bgs-evidence.internal/capture',{method:'POST',
      headers:{'Content-Type':'application/json'},body:JSON.stringify({pair,mode:'live'})});
    if(!result.ok)return reply({ok:false,error:'evidence-storage-unconfirmed'},result.status===422?422:503);
    const receipt=await result.json();
    if(!validReceipt(receipt,pair))return reply({ok:false,error:'evidence-receipt-invalid'},503);
    return reply({ok:true,captureId:receipt.captureId,sequence:receipt.sequence,unchanged:receipt.unchanged,
      presenceGeneratedAt:receipt.presenceGeneratedAt,boardsGeneratedAt:receipt.boardsGeneratedAt,totals:receipt.totals,
      generationConflict:receipt.generationConflict,lateCapture:receipt.lateCapture,tickConfirmed:false,calibrationEligible:false});
  }catch{return reply({ok:false,error:'evidence-storage-unconfirmed'},503)}
}
