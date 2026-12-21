// Public metadata only. Never choose the repository-wide latest release: it
// contains incompatible development, legacy, source-offer and candidate builds.
const REPO = 'CMDRWolf258/mongrels-squadron';
const ROOT = 'https://github.com/' + REPO + '/releases/';
export const RELEASE_INDEX = 'https://api.github.com/repos/' + REPO + '/releases?per_page=100';
const CHANNELS = {
  scout: {
    tag: /^mongrel-scout-rc-([a-f0-9]{12})$/,
    prefix: 'Scout',
    assets: {'MongrelScout-Candidate-Windows.zip': 512*1024*1024, 'MongrelScout-Candidate-Windows.zip.sha256': 4096},
    download: 'MongrelScout-Candidate-Windows.zip',
    supporting: 'MongrelScout-Candidate-Windows.zip.sha256'
  },
  hud: {
    tag: /^mongrel-hud-advanced-([a-f0-9]{12})$/,
    prefix: 'Advanced HUD',
    assets: {'MongrelHUDAdvancedSetup.exe': 128*1024*1024, 'MongrelHUDAdvanced-Windows.zip': 1024*1024*1024,
      'advanced-public-receipt.json': 65536, 'MongrelHUDAdvanced-ThirdPartyNotices.zip': 128*1024*1024},
    download: 'MongrelHUDAdvancedSetup.exe',
    supporting: 'MongrelHUDAdvanced-ThirdPartyNotices.zip'
  }
};
function exactLine(body, prefix, pattern) {
  const rows=body.split(/\r?\n/).filter(line=>line.startsWith(prefix));
  if(rows.length!==1)return null;
  const value=rows[0].slice(prefix.length).trim();
  return pattern.test(value)?value:null;
}
export function selectToolRelease(releases, product) {
  if(!Array.isArray(releases)||!Object.hasOwn(CHANNELS,product))return null;
  const config=CHANNELS[product], found=[];
  for(const release of releases){
    const match=typeof release?.tag_name==='string'&&config.tag.exec(release.tag_name);
    if(!match||release.draft!==false||release.prerelease!==true||!release.published_at||!Number.isFinite(Date.parse(release.published_at)))continue;
    const body=typeof release.body==='string'?release.body:'';
    const sequence=exactLine(body,config.prefix+' build sequence: ',/^[1-9][0-9]{0,9}$/);
    if(!sequence)continue;
    const commit=exactLine(body,config.prefix+' commit: ',/^[a-f0-9]{40}$/);
    const base=ROOT+'download/'+release.tag_name+'/';
    const assets=Object.entries(config.assets).map(([name,max])=>{
      const rows=Array.isArray(release.assets)?release.assets.filter(a=>a?.name===name):[];
      const asset=rows[0];
      return rows.length===1&&asset.state==='uploaded'&&asset.browser_download_url===base+name&&
        /^sha256:[a-f0-9]{64}$/.test(asset.digest||'')&&Number.isSafeInteger(asset.size)&&asset.size>0&&asset.size<=max?asset:null;
    });
    const approved=product!=='hud'||(exactLine(body,'Advanced HUD distribution: ',/^approved$/)=== 'approved'&&
      exactLine(body,'Windows publisher review: ',/^unsigned-and-reviewed$/)==='unsigned-and-reviewed');
    const valid=commit?.startsWith(match[1])&&approved&&assets.every(Boolean);
    found.push({sequence:Number(sequence),valid,commit,release,base,assets});
  }
  // An ambiguous or damaged highest published build must not silently downgrade.
  if(!found.length)return null;
  const highest=Math.max(...found.map(r=>r.sequence));
  const rows=found.filter(r=>r.sequence===highest);
  if(rows.length!==1||!rows[0].valid)return null;
  const row=rows[0], download=row.assets.find(a=>a.name===config.download);
  return {sequence:highest,commit:row.commit,tag:row.release.tag_name,
    publishedAt:row.release.published_at,download:row.base+config.download,
    supporting:row.base+config.supporting,release:ROOT+'tag/'+row.release.tag_name,
    sha256:download.digest.slice(7),size:download.size};
}
export function resolveToolReleases(index){
  return {scout:selectToolRelease(index,'scout'),hud:selectToolRelease(index,'hud')};
}
