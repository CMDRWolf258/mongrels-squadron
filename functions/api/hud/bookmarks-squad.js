// Shared current-state library only. Never read personal bookmark tables.
import { json } from '../../../lib/auth.js';
import { bookmarkCasefold as fold } from '../../../lib/bookmark-casefold.js';
import { authenticate, boundedJson, rowOK, textOK, bookmarkWireKey } from './bookmarks-personal-sync.js';
const PAGE=12,CAP=2000,initializations=new WeakMap();
const exact=(o,k)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===k.length&&k.every(x=>Object.hasOwn(o,x));
const snow=s=>typeof s==='string'&&/^\d{15,22}$/.test(s);
const keyOK=s=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
const revOK=s=>typeof s==='string'&&/^[a-f0-9]{32}$/.test(s);
const revision=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
const response=(v,status=200)=>json(v,{status,headers:{'X-Content-Type-Options':'nosniff'}});
const fail=(error,status=400)=>response({ok:false,error},status);
const sharedOK=r=>exact(r,['system','body','name','category','notes','address','bodyId','coordinates'])&&rowOK({...r,favorite:false});
const payload=r=>JSON.stringify(r,Object.keys(r).sort());
const searchText=r=>fold([r.system,r.body,r.name,r.category,r.notes].join('\n'));
async function role(env,owner){
  if(!snow(env.GUILD_ID))throw Error('guild');
  if(owner===env.ADMIN_USER_ID)return 'site_admin';
  if(!env.DISCORD_BOT_TOKEN)throw Error('membership');
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),5000);
  let member;
  try{
    const res=await fetch('https://discord.com/api/v10/guilds/'+env.GUILD_ID+'/members/'+owner,{
      headers:{Authorization:'Bot '+env.DISCORD_BOT_TOKEN},signal:controller.signal,redirect:'error'});
    if(res.status===404)return null;
    if(!res.ok)throw Error('membership');
    member=await res.json();
  }finally{clearTimeout(timer)}
  if(member?.user?.id!==owner||!Array.isArray(member.roles))throw Error('membership');
  const officers=String(env.OFFICER_ROLE_IDS||'').split(',').map(s=>s.trim()).filter(snow);
  if(officers.some(r=>member.roles.includes(r)))return 'officer';
  return snow(env.MEMBER_ROLE_ID)&&member.roles.includes(env.MEMBER_ROLE_ID)?'member':null;
}
async function database(db){
  let pending=initializations.get(db);
  if(!pending){
    pending=db.batch([db.prepare('CREATE TABLE IF NOT EXISTS squad_bookmarks_v1 (guild TEXT NOT NULL, record_key TEXT NOT NULL, revision TEXT NOT NULL, owner_id TEXT NOT NULL, commander TEXT NOT NULL, payload TEXT NOT NULL, category_key TEXT NOT NULL, kind TEXT NOT NULL, search_text TEXT NOT NULL, PRIMARY KEY(guild,record_key)) WITHOUT ROWID')])
      .catch(e=>{initializations.delete(db);throw e});
    initializations.set(db,pending);
  }
  await pending;return db;
}
export async function onRequestPost({request,env}){
  if(!env?.DAILY_ORDERS?.get||!env?.SCOUT_AUTH_DB?.prepare||!env.SCOUT_AUTH_DB.batch)return fail('storage_unavailable',503);
  let auth;
  try{auth=await authenticate(request,env)}catch{return fail('storage_unavailable',503)}
  if(!auth||!snow(auth.ownerId))return fail('identity_required',401);
  let body;
  try{body=await boundedJson(request,16*1024)}catch{return fail('invalid_request')}
  if(!textOK(body?.expectedCommander,160,true)||fold(body.expectedCommander)!==fold(auth.commander))return fail('identity_mismatch',403);
  if(body.action!=='list'&&body.expectedOwnerId!==auth.ownerId)return fail('identity_mismatch',403);
  let access;
  try{access=await role(env,auth.ownerId)}catch{return fail('membership_unavailable',503)}
  if(!access)return fail('member_required',403);
  const actor={ok:true,protocol:1,ownerId:auth.ownerId,commander:auth.commander,role:access};
  const admin=access!=='member';
  const project=r=>({key:r.record_key,revision:r.revision,contributor:r.commander,canEdit:admin||r.owner_id===auth.ownerId,row:JSON.parse(r.payload)});
  const guild=env.GUILD_ID;
  try{
    const db=await database(env.SCOUT_AUTH_DB);
    const find=k=>db.prepare('SELECT * FROM squad_bookmarks_v1 WHERE guild=? AND record_key=?').bind(guild,k);
    if(body.action==='list'){
      if(!exact(body,['action','expectedCommander','cursor','query','category','kind'])||
        !(body.cursor===''||keyOK(body.cursor))||!textOK(body.query,160)||!textOK(body.category,40)||
        !['','system','body'].includes(body.kind))return fail('invalid_request');
      const q=fold(body.query),c=fold(body.category);
      const result=(await db.batch([db.prepare("SELECT * FROM squad_bookmarks_v1 WHERE guild=? AND record_key>? AND (?='' OR instr(search_text,?)>0) AND (?='' OR category_key=?) AND (?='' OR kind=?) ORDER BY record_key LIMIT ?")
        .bind(guild,body.cursor,q,q,c,c,body.kind,body.kind,PAGE+1)]))[0].results;
      const rows=result.slice(0,PAGE).map(project);
      return response({...actor,rows,nextCursor:rows.at(-1)?.key??body.cursor,more:result.length>PAGE});
    }
    if(body.action==='share'){
      if(!exact(body,['action','expectedCommander','expectedOwnerId','row'])||!sharedOK(body.row))return fail('invalid_request');
      const r=body.row,k=await bookmarkWireKey(r.system,r.body),p=payload(r);
      const result=await db.batch([db.prepare('INSERT INTO squad_bookmarks_v1(guild,record_key,revision,owner_id,commander,payload,category_key,kind,search_text) SELECT ?,?,?,?,?,?,?,?,? WHERE (SELECT count(*) FROM squad_bookmarks_v1 WHERE guild=?)<? ON CONFLICT(guild,record_key) DO NOTHING')
        .bind(guild,k,revision(),auth.ownerId,auth.commander,p,fold(r.category),r.body?'body':'system',searchText(r),guild,CAP),find(k)]);
      const actual=result[1].results[0];
      if(!actual)return fail('capacity',409);
      if(actual.owner_id!==auth.ownerId||actual.payload!==p)return fail('location_exists',409);
      return response({...actor,status:result[0].meta.changes?'shared':'already_shared',record:project(actual)});
    }
    if(!['edit','delete','resolve'].includes(body.action)||!keyOK(body.key)||!revOK(body.revision))return fail('invalid_request');
    const keys=['action','expectedCommander','expectedOwnerId','key','revision'];
    if(body.action==='edit'){
      if(!exact(body,[...keys,'metadata'])||!exact(body.metadata,['name','category','notes']))return fail('invalid_request');
    }else if(!exact(body,keys))return fail('invalid_request');
    const old=(await db.batch([find(body.key)]))[0].results[0];
    if(!old||old.revision!==body.revision)return fail('stale_revision',409);
    if(body.action==='resolve')return response({...actor,status:'resolved',record:project(old)});
    if(!admin&&old.owner_id!==auth.ownerId)return fail('not_contributor',403);
    // A fresh random revision also fences an old delete after removal/recreation.
    if(body.action==='delete'){
      const gone=(await db.batch([db.prepare('DELETE FROM squad_bookmarks_v1 WHERE guild=? AND record_key=? AND revision=? AND (?=1 OR owner_id=?)')
        .bind(guild,body.key,body.revision,admin?1:0,auth.ownerId)]))[0].meta.changes;
      return gone?response({...actor,status:'deleted'}):fail('stale_revision',409);
    }
    const r={...JSON.parse(old.payload),...body.metadata};
    if(!sharedOK(r))return fail('invalid_request');
    const result=await db.batch([db.prepare('UPDATE squad_bookmarks_v1 SET revision=?,payload=?,category_key=?,search_text=? WHERE guild=? AND record_key=? AND revision=? AND (?=1 OR owner_id=?)')
      .bind(revision(),payload(r),fold(r.category),searchText(r),guild,body.key,body.revision,admin?1:0,auth.ownerId),find(body.key)]);
    return result[0].meta.changes?response({...actor,status:'updated',record:project(result[1].results[0])}):fail('stale_revision',409);
  }catch{return fail('storage_unavailable',503)}
}
