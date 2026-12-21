(async()=>{
  const products=['scout','hud'];
  const status=(product,message)=>{const node=document.querySelector('[data-tool-status="'+product+'"]');if(node)node.textContent=message;};
  for(const product of products)status(product,'Checking published build…');
  try{
    const response=await fetch('/api/downloads/mongrel-tools',{headers:{Accept:'application/json'},signal:AbortSignal.timeout(10000)});
    if(!response.ok)throw new Error('Release lookup failed');
    const data=await response.json();
    for(const product of products){
      const release=data[product];
      if(!release){status(product,'Verified build temporarily unavailable. Try again later.');continue;}
      status(product,'Build '+release.sequence+' · Published '+new Date(release.publishedAt).toLocaleDateString(undefined,{year:'numeric',month:'short',day:'numeric'}));
      // Only fixed same-origin resolver data can replace the progressive links.
      // Keep the download, notes and checksum paired to one exact published build.
      for(const [attribute,field] of [['download','download'],['release','release'],['supporting','supporting']]){
        const node=document.querySelector('[data-tool-'+attribute+'="'+product+'"]');
        const url=release[field];
        if(node&&typeof url==='string'&&/^https:\/\/github\.com\/CMDRWolf258\/mongrels-squadron\/releases\/(?:download|tag)\//.test(url))node.href=url;
      }
    }
  }catch{
    for(const product of products)status(product,'Build status unavailable. Download link will retry the official release index.');
  }
})();
