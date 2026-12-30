const endpoint='/api/operations/scout-market-migration';
const el=id=>document.getElementById('market-'+id);
let snapshot=null,busy=false;
function setBusy(value){
  busy=value;el('refresh').disabled=value;
  // The frozen deployment and a reachable Worker are both required.
  el('migrate').disabled=value||snapshot?.mode!=='freeze'||!snapshot?.store||snapshot.store.ready;
  el('reset').disabled=value||snapshot?.mode!=='freeze'||!snapshot?.store||snapshot.store.activated||snapshot.store.count===0&&!snapshot.store.ready;
}
async function refresh({retainStatus=false}={}){
  setBusy(true);
  try{
    const response=await fetch(endpoint,{cache:'no-store',credentials:'same-origin'});
    const data=await response.json();
    if(!response.ok)throw Object.assign(Error(data.error||'Status unavailable'),{status:response.status});
    snapshot=data;el('details').hidden=false;el('login').hidden=true;
    el('mode').textContent=data.mode;
    el('legacy').textContent=String(data.legacyCount);
    el('durable').textContent=data.store?
      (data.store.ready?'Verified / ':'Staging / ')+data.store.count+' records (capacity '+data.store.capacity+')':
      'Worker unavailable or not yet upgraded';
    el('fingerprint').textContent=data.legacySha256;
    el('instructions').textContent=data.mode==='freeze'?
      data.store?.ready?(data.store.seedSha256===data.legacySha256?'Migration verified. Switch to durable-readonly for read checks, then durable for reporting.':'Original records changed after verification. Leave reporting frozen; do not cut over.'):
      'Wait at least two minutes after deploying freeze and confirm the legacy fingerprint is unchanged before migrating. Scout retries market reports during the freeze.':
      data.mode==='durable'?'Transactional writes enabled. Original KV records remain as a backup.':
      data.mode==='durable-readonly'?'Transactional reads enabled; writes are paused. Check the live trade results before enabling durable mode.':
      'Legacy mode is unchanged. Deploy the private Worker, then configure SCOUT_MARKET_STORE_MODE=freeze and redeploy Pages.';
    if(!retainStatus)el('status').textContent='Storage status loaded.';
  }catch(error){
    snapshot=null;el('details').hidden=true;el('instructions').textContent='';
    el('status').textContent=error.status===403?'Site administrator access required.':error.status===401?'Sign in to continue.':'Unable to check market storage: '+error.message;
    el('login').hidden=error.status!==401;
  }finally{setBusy(false);}
}
el('refresh').addEventListener('click',()=>{if(!busy)refresh();});
el('migrate').addEventListener('click',async()=>{
  if(busy||snapshot?.mode!=='freeze'||!snapshot?.store||snapshot.store.ready)return;
  setBusy(true);el('status').textContent='Copying and verifying existing observations…';
  try{
    const response=await fetch(endpoint,{method:'POST',credentials:'same-origin',
      headers:{'Content-Type':'application/json','X-Mongrels-Request':'mongrel-market-migration'},
      body:JSON.stringify({action:'migrate',sha256:snapshot.legacySha256})});
    const data=await response.json();
    if(!response.ok||!data.ready)throw Error(data.error||'Migration verification failed');
    el('status').textContent='Verified '+data.count+' original market records. Original records retained.';
  }catch(error){el('status').textContent='Migration not completed: '+error.message+'. Legacy data retained; do not enable durable mode.';}
  await refresh({retainStatus:true});
});
el('reset').addEventListener('click',async()=>{
  if(busy||snapshot?.mode!=='freeze'||!snapshot?.store||snapshot.store.activated)return;
  if(!window.confirm('Discard only the unactivated staging copy? The original market records will remain intact.'))return;
  setBusy(true);
  try{
    const response=await fetch(endpoint,{method:'POST',credentials:'same-origin',
      headers:{'Content-Type':'application/json','X-Mongrels-Request':'mongrel-market-migration'},
      body:JSON.stringify({action:'reset-staging',sha256:snapshot.legacySha256})});
    const data=await response.json();
    if(!response.ok||!data.ok)throw Error(data.error||'Reset refused');
    el('status').textContent='Unactivated staging reset. Original records retained.';
  }catch(error){el('status').textContent='Reset refused: '+error.message;}
  await refresh({retainStatus:true});
});
refresh();
