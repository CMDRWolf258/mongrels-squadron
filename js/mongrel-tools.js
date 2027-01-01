(async()=>{
  // A linked setup section must expose its instructions immediately, even
  // when the release lookup is slow or unavailable.
  const openLinkedSection=()=>{
    const section=document.getElementById(location.hash.slice(1));
    if(section instanceof HTMLDetailsElement&&section.classList.contains('tools-details'))section.open=true;
  };
  openLinkedSection();
  window.addEventListener('hashchange',openLinkedSection);
  const products=['scout','hud'];
  const status=(product,message)=>{const node=document.querySelector('[data-tool-status="'+product+'"]');if(node)node.textContent=message;};
  const timeoutFetch=async(url,ms)=>{
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),ms);
    try{const response=await fetch(url,{headers:{Accept:'application/json'},signal:controller.signal});if(!response.ok)throw new Error('Release lookup failed');return await response.json();}
    finally{clearTimeout(timer);}
  };
  const show=data=>{
    for(const product of products){
      const candidate=data[product];
      const release=product==='hud'&&(!Number.isSafeInteger(candidate?.sequence)||candidate.sequence<331)?null:candidate;
      if(!release){status(product,'Verified build temporarily unavailable. Try again later.');for(const attribute of ['download','release','supporting']){const node=document.querySelector('[data-tool-'+attribute+'="'+product+'"]');if(node){node.removeAttribute('href');node.setAttribute('aria-disabled','true');}}continue;}
      const date=new Date(release.publishedAt||release.verifiedAt).toLocaleDateString(undefined,{year:'numeric',month:'short',day:'numeric'});
      status(product,(data.source==='last-verified'?'Last verified build ':'Build ')+release.sequence+(release.publishedAt?' · Published ':' · Verified ')+date+
        (data.source==='last-verified'?' · Live index unavailable':''));
      // Keep the download, notes and checksum paired to one exact published build.
      for(const [attribute,field] of [['download','download'],['release','release'],['supporting','supporting']]){
        const node=document.querySelector('[data-tool-'+attribute+'="'+product+'"]');
        const url=release[field];
        if(node&&typeof url==='string'&&!url.includes('mongrel-hud-advanced-80fe6d61caac')&&/^https:\/\/github\.com\/CMDRWolf258\/mongrels-squadron\/releases\/(?:download|tag)\//.test(url)){node.href=url;node.removeAttribute('aria-disabled');}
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
