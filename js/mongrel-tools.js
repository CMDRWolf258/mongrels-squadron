(async()=>{
  // The static hold and the API independently prevent the client-side
  // GitHub fallback from re-enabling the Advanced HUD installer.
  const products=['scout'];
  const status=(product,message)=>{const node=document.querySelector('[data-tool-status="'+product+'"]');if(node)node.textContent=message;};
  const timeoutFetch=async(url,ms)=>{
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),ms);
    try{const response=await fetch(url,{headers:{Accept:'application/json'},signal:controller.signal});if(!response.ok)throw new Error('Release lookup failed');return await response.json();}
    finally{clearTimeout(timer);}
  };
  const show=data=>{
    for(const product of products){
      const release=data[product];
      if(!release){status(product,'Verified build temporarily unavailable. Try again later.');for(const attribute of ['download','release','supporting']){const node=document.querySelector('[data-tool-'+attribute+'="'+product+'"]');if(node){node.removeAttribute('href');node.setAttribute('aria-disabled','true');}}continue;}
      const date=new Date(release.publishedAt).toLocaleDateString(undefined,{year:'numeric',month:'short',day:'numeric'});
      status(product,(data.source==='last-verified'?'Last verified build ':'Build ')+release.sequence+' · Published '+date+
        (data.source==='last-verified'?' · Live index unavailable':''));
      // Keep the download, notes and checksum paired to one exact published build.
      for(const [attribute,field] of [['download','download'],['release','release'],['supporting','supporting']]){
        const node=document.querySelector('[data-tool-'+attribute+'="'+product+'"]');
        const url=release[field];
        if(node&&typeof url==='string'&&/^https:\/\/github\.com\/CMDRWolf258\/mongrels-squadron\/releases\/(?:download|tag)\//.test(url)){node.href=url;node.removeAttribute('aria-disabled');}
      }
    }
  };
  for(const product of products)status(product,'Checking published build…');
  let data;
  try{data=await timeoutFetch('/api/downloads/mongrel-tools',6000);show(data);}
  catch{
    for(const product of products)status(product,'Build status unavailable. Download link will retry the official release index.');
  }
  if(!data||data.source==='last-verified'){
    // The public GitHub API may be reachable from the member's network even
    // when shared Cloudflare egress is unavailable. Reuse the same validated
    // channel selector, not a generic latest-release URL.
    try{
      const {RELEASE_INDEX,resolveToolReleases}=await import('/lib/mongrel-tool-releases.js');
      const live=resolveToolReleases(await timeoutFetch(RELEASE_INDEX,5000));
      show({...live,source:'live'});
    }catch{/* The explicitly labeled last verified links remain usable. */}
  }
})();
