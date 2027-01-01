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
const older=release('scout',41,'a'),newer=release('scout',42,'b');
const sealedCommit="cb8f91a5517959d04647269b02ce5280ec2db0fb";
const sealedTag='mongrel-hud-advanced-'+sealedCommit.slice(0,12);
const sealedAssets={"MongrelHUDAdvanced-ThirdPartyNotices.zip": {"digest": "sha256:35fa071665b55f4bde591b751ee0a8f2e26b2950549d3bb17d6d5ae09bf4d6be", "size": 3621939}, "MongrelHUDAdvanced-Windows.zip": {"digest": "sha256:466a4c17905d8635bd3369cc7bb5147a806f4489330bba84bbf84223a39a6425", "size": 315914695}, "MongrelHUDAdvancedSetup.exe": {"digest": "sha256:b9f32f504d40018447e8e846ee94b1ba706382dee0b6fe9a12f4fe9f8236562d", "size": 12820280}, "advanced-public-receipt.json": {"digest": "sha256:940e1f488e2bd873a5c82442e1bdcc862470b7c4c86113dc41f4dbda75899043", "size": 832}};
const hud=release('hud',331,'c',{tag_name:sealedTag,
  body:'Advanced HUD build sequence: 331\nAdvanced HUD commit: '+sealedCommit+'\nAdvanced HUD distribution: approved\nWindows publisher review: unsigned-and-reviewed\n',
  assets:hudNames.map(name=>({name,state:'uploaded',browser_download_url:'https://github.com/'+repo+'/releases/download/'+sealedTag+'/'+name,...sealedAssets[name]}))});
const held=release('hud',330,'e');
const future=release('hud',332,'f');
const dev=release('scout',900,'d',{tag_name:'mongrel-scout-dev-'+ 'd'.repeat(12)});
const legacy=release('hud',999,'e',{tag_name:'mongrel-hud-latest',prerelease:false});
const draft=release('scout',1000,'f',{draft:true});
const index=[hud,older,dev,legacy,draft,newer];
assert.equal(selectToolRelease(index,'scout').sequence,42);
assert.equal(selectToolRelease(index,'hud').sequence,331);
assert.equal(selectToolRelease([held],'hud'),null,'Never serve held or older Builds even with an approval marker');
assert.equal(selectToolRelease([hud,held],'hud').sequence,331);
assert.equal(selectToolRelease([hud,future],'hud').sequence,332);
assert.equal(selectToolRelease([hud,{...future,assets:[]}],'hud'),null,'Never fall back after a newer invalid build');
assert.equal(selectToolRelease([{...hud,assets:[{...hud.assets[0],digest:'sha256:'+'0'.repeat(64)},...hud.assets.slice(1)]}],'hud'),null,'Build 331 seal is mandatory');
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
  const data=await manifest.json();assert.equal(data.scout.sequence,42);assert.equal(data.hud.sequence,331);
  const sc=await request('?product=scout');assert.equal(sc.status,302);assert.equal(sc.headers.get('Location'),newer.assets[0].browser_download_url);
  for(const [product,destination] of [['hud',data.hud.download],['hud-notes',data.hud.release],['hud-notices',data.hud.supporting]]){const hu=await request('?product='+product);assert.equal(hu.status,302);assert.equal(hu.headers.get('Location'),destination);}
  globalThis.fetch=async()=>Response.json([held,newer]);
  const paused=await request('?product=hud');assert.equal(paused.status,503);assert.equal(paused.headers.get('Location'),null);
  globalThis.fetch=async()=>Response.json(index);
  const checksum=await request('?product=scout-checksum');assert.equal(checksum.headers.get('Location'),data.scout.supporting);
  const before=lookups;assert.equal((await request('?product=evil')).status,400);assert.equal(lookups,before);
  globalThis.fetch=async()=>new Response('rate limited',{status:429});
  const fallback=await request();assert.equal(fallback.status,200);const safeFallback=await fallback.json();assert.equal(safeFallback.source,'last-verified');assert.deepEqual(safeFallback.hud,LAST_VERIFIED_RELEASES.hud);assert.equal(safeFallback.scout.sequence,519);assert.equal(safeFallback.scout.sha256,'8422ad14d585f8103dd574ad1bc48be29db59c7805c922b5f5d06f0c425744bc');assert.equal(safeFallback.hud.sequence,341);assert.equal(safeFallback.hud.sha256,'9411422303bb9a08cf8321584da20ca76e9fafd24ebc34f3cc224d3081135eaa');
  const fallbackHud=await request('?product=hud');assert.equal(fallbackHud.status,302);assert.equal(fallbackHud.headers.get('Location'),LAST_VERIFIED_RELEASES.hud.download);
  const fallbackDownload=await request('?product=scout');assert.equal(fallbackDownload.status,302);assert.equal(fallbackDownload.headers.get('Location'),LAST_VERIFIED_RELEASES.scout.download);
  globalThis.fetch=async()=>Response.json([dev,legacy]);
  assert.equal((await request('?product=hud')).status,503);
  assert.equal((await request('?product=scout')).status,503);
}finally{globalThis.fetch=savedFetch;}
const read=path=>readFileSync(path,'utf8');
const tools=read('mongrel-tools/index.html'),legacyPage=read('mongrel-tools/legacy/index.html');
assert.match(tools,/data-tool-download="hud" href="\/api\/downloads\/mongrel-tools\?product=hud"/);
assert.match(read('js/mongrel-tools.js'),/const products=\['scout','hud'\]/);
for(const value of ['Mongrel Scout','Mongrel Advanced HUD','Reporting candidate','Reporting starts disabled','LAPTOP-TEST.md','owner-bound','Never share the token','Do not use both reporters','/mongrel-tools/legacy/','product=scout','product=hud','product=scout-checksum','Build 330 remains withdrawn','/member/#mongrel-scout-setup','mongrel-hud.local:43858/'])assert.ok(tools.includes(value),value);
for(const value of ['/api/downloads/mongrel-scout','/api/downloads/mongrel-hud','/downloads/mongrel-scout/README.md','/downloads/mongrel-hud/README.md','Never enable both reporting systems together','Get EDMC'])assert.ok(legacyPage.includes(value),value);
for(const path of ['member/index.html','js/member-dashboard.js','wolf-bgs/index.html','operations/index.html','scout-jobs/index.html']){
  const content=read(path);assert.match(content,/\/mongrel-tools\//);
  assert.doesNotMatch(content,/\/api\/downloads\/mongrel-(scout|hud)|\/downloads\/mongrel-scout\/README|Install EDMC/);
}
const migration=tools.match(/<details class="tools-details" id="migration">([\s\S]*?)<\/details>/)?.[1];
assert.match(migration,/Switching from the EDMC plugin<\/summary>/);
assert.match(migration,/ordinary same-channel update does not require a new reporting token/);
const community=tools.match(/<details class="tools-details" id="community-data">([\s\S]*?)<\/details>/)?.[1];
for(const value of ['Community data (EDDN)','Enable sharing','Enable public EDDN on docking','Enable automatic prices','Enable inventory reports','Accepted by EDDN','separate','Frontier','own opt-ins'])assert.ok(community?.includes(value),value);
assert.match(community,/\/member\/#mongrel-scout-setup/);
assert.match(tools,/Updating a current standalone Scout does not require Elite to be running, a new token/);
assert.match(read('js/member-dashboard.js'),/href="\/mongrel-tools\/#community-data"/);
assert.match(read('js/mongrel-tools.js'),/openLinkedSection/);
assert.match(read('js/member-dashboard.js'),/data-frontier-card-connect/);
assert.match(read('js/member-dashboard.js'),/data-frontier-sync/);
assert.match(read('wolf-bgs/index.html'),/data-scout-token-form/);
assert.match(read('scout-jobs/index.html'),/data-scout-jobs-board/);
assert.match(read('js/site.js'),/add\('tools','Mongrel Tools','mongrel-tools\/'/);
assert.match(read('js/site.js'),/\['Build & Tools',\[[^\]]*'tools'/);
assert.doesNotMatch(read('js/site.js'),/'mongrel-tools\/legacy/);
console.log('✓ Mongrel Tools channels, fail-closed metadata, centralized downloads, legacy fallback and existing account controls');
