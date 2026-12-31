import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {selectToolRelease,resolveToolReleases,RELEASE_INDEX} from '../lib/mongrel-tool-releases.js';
import {onRequestGet} from '../functions/api/downloads/mongrel-tools.js';
import {LAST_VERIFIED_RELEASES} from '../lib/mongrel-tool-known-releases.js';
const repo='CMDRWolf258/mongrels-squadron';
const scoutNames=['MongrelScout-Candidate-Windows.zip','MongrelScout-Candidate-Windows.zip.sha256'];
const hudNames=['MongrelHUDAdvancedSetup.exe','MongrelHUDAdvanced-Windows.zip','advanced-public-receipt.json','MongrelHUDAdvanced-ThirdPartyNotices.zip'];
function release(kind,seq,hex,opts={}){
  const hud=kind==='hud',commit=hex.repeat(40),tag=(hud?'mongrel-hud-advanced-':'mongrel-scout-rc-')+commit.slice(0,12);
  const name=hud?'Advanced HUD':'Scout';
  return {tag_name:tag,prerelease:true,draft:false,published_at:'2026-12-20T17:00:00Z',body:name+' build sequence: '+seq+'\n'+name+' commit: '+commit+'\n'+(hud?'Advanced HUD distribution: approved\nWindows publisher review: unsigned-and-reviewed\n':''),
    assets:(hud?hudNames:scoutNames).map(name=>({name,state:'uploaded',browser_download_url:'https://github.com/'+repo+'/releases/download/'+tag+'/'+name,size:100,digest:'sha256:'+'d'.repeat(64)})),...opts};
}
const older=release('scout',41,'a'),newer=release('scout',42,'b'),hud=release('hud',110,'c');
const dev=release('scout',900,'d',{tag_name:'mongrel-scout-dev-'+ 'd'.repeat(12)});
const legacy=release('hud',999,'e',{tag_name:'mongrel-hud-latest',prerelease:false});
const draft=release('scout',1000,'f',{draft:true});
const index=[hud,older,dev,legacy,draft,newer];
assert.equal(selectToolRelease(index,'scout').sequence,42);
assert.equal(selectToolRelease(index,'hud').sequence,110);
assert.equal(selectToolRelease(index,'scout').supporting,newer.assets[1].browser_download_url);
assert.equal(selectToolRelease(index,'hud').download,hud.assets[0].browser_download_url);
assert.equal(selectToolRelease([older,{...newer,assets:[]}],'scout'),null,'Never downgrade silently when the highest candidate is incomplete');
assert.equal(selectToolRelease([older,newer,{...newer}],'scout'),null,'Duplicate highest sequence must fail closed');
assert.equal(selectToolRelease([{...hud,body:hud.body.replace('distribution: approved','distribution: pending')}],'hud'),null);
assert.equal(selectToolRelease([{...hud,assets:hud.assets.slice(0,3)}],'hud'),null);
assert.equal(selectToolRelease([{...newer,assets:[{...newer.assets[0],digest:'invalid'},newer.assets[1]]}],'scout'),null);
assert.equal(selectToolRelease([{...newer,assets:[{...newer.assets[0],browser_download_url:'https://malicious.invalid/file'},newer.assets[1]]}],'scout'),null);
assert.equal(selectToolRelease([{...newer,body:newer.body.replace('b'.repeat(40),'f'.repeat(40))}],'scout'),null);
assert.deepEqual(resolveToolReleases([dev,legacy,draft]),{scout:null,hud:null});
let lookups=0;
const savedFetch=globalThis.fetch;
globalThis.fetch=async url=>{lookups++;assert.equal(url,RELEASE_INDEX);return Response.json(index);};
const request=(query='')=>onRequestGet({request:new Request('https://example.test/api/downloads/mongrel-tools'+query)});
try{
  const manifest=await request();assert.equal(manifest.status,200);
  const data=await manifest.json();assert.equal(data.scout.sequence,42);assert.equal(data.hud,null);assert.equal(data.hudHold,'security-review');
  const sc=await request('?product=scout');assert.equal(sc.status,302);assert.equal(sc.headers.get('Location'),newer.assets[0].browser_download_url);
  const heldBefore=lookups;
  for(const product of ['hud','hud-notes','hud-notices']){const hu=await request('?product='+product);assert.equal(hu.status,503);assert.equal(hu.headers.get('Location'),null);assert.match(await hu.text(),/antivirus/i);}
  assert.equal(lookups,heldBefore,'A held HUD link must not look up or redirect to a release');
  const checksum=await request('?product=scout-checksum');assert.equal(checksum.headers.get('Location'),data.scout.supporting);
  const before=lookups;assert.equal((await request('?product=evil')).status,400);assert.equal(lookups,before);
  globalThis.fetch=async()=>new Response('rate limited',{status:429});
  const fallback=await request();assert.equal(fallback.status,200);const safeFallback=await fallback.json();assert.equal(safeFallback.source,'last-verified');assert.equal(safeFallback.hud,null);assert.equal(safeFallback.hudHold,'security-review');
  const fallbackDownload=await request('?product=scout');assert.equal(fallbackDownload.status,302);assert.equal(fallbackDownload.headers.get('Location'),LAST_VERIFIED_RELEASES.scout.download);
  globalThis.fetch=async()=>Response.json([dev,legacy]);
  assert.equal((await request('?product=hud')).status,503);
  assert.equal((await request('?product=scout')).status,503);
}finally{globalThis.fetch=savedFetch;}
const read=path=>readFileSync(path,'utf8');
const tools=read('mongrel-tools/index.html'),legacyPage=read('mongrel-tools/legacy/index.html');
assert.doesNotMatch(tools,/href="[^"]*product=hud/);
assert.match(tools,/data-tool-download="hud" disabled/);
assert.match(read('js/mongrel-tools.js'),/const products=\['scout'\]/);
for(const value of ['Mongrel Scout','Mongrel Advanced HUD','Reporting candidate','Reporting starts disabled','LAPTOP-TEST.md','owner-bound','Never share the token','Do not use both reporters','/mongrel-tools/legacy/','product=scout','HUD setup paused','product=scout-checksum','antivirus detection','/member/#mongrel-scout-setup','mongrel-hud.local:43858/'])assert.ok(tools.includes(value),value);
for(const value of ['/api/downloads/mongrel-scout','/api/downloads/mongrel-hud','/downloads/mongrel-scout/README.md','/downloads/mongrel-hud/README.md','Never enable both reporting systems together','Get EDMC'])assert.ok(legacyPage.includes(value),value);
for(const path of ['member/index.html','js/member-dashboard.js','wolf-bgs/index.html','operations/index.html','scout-jobs/index.html']){
  const content=read(path);assert.match(content,/\/mongrel-tools\//);
  assert.doesNotMatch(content,/\/api\/downloads\/mongrel-(scout|hud)|\/downloads\/mongrel-scout\/README|Install EDMC/);
}
assert.match(read('js/member-dashboard.js'),/data-frontier-card-connect/);
assert.match(read('js/member-dashboard.js'),/data-frontier-sync/);
assert.match(read('wolf-bgs/index.html'),/data-scout-token-form/);
assert.match(read('scout-jobs/index.html'),/data-scout-jobs-board/);
assert.match(read('js/site.js'),/add\('tools','Mongrel Tools','mongrel-tools\/'/);
assert.match(read('js/site.js'),/\['Build & Tools',\[[^\]]*'tools'/);
assert.doesNotMatch(read('js/site.js'),/'mongrel-tools\/legacy/);
console.log('✓ Mongrel Tools channels, fail-closed metadata, centralized downloads, legacy fallback and existing account controls');
