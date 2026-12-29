import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const code=fs.readFileSync('js/daily-orders-v2.js','utf8');
function node(){return {innerHTML:'',dataset:{},classList:{add(){},toggle(){}},children:[{}],
  querySelector(){return node()},querySelectorAll(){return []},append(){},addEventListener(){}}}
const ctx=vm.createContext({document:{querySelector(){return node()},createElement(){return node()}},
  window:{addEventListener(){}},Date,Intl,console,setTimeout(){},clearTimeout(){}});
const marker="  frontierSync?.addEventListener('click',syncFrontierActivity);";
assert.ok(code.includes(marker));
vm.runInContext(code.replace(marker,"  window.progressFixture=reportBlock;\n"+marker),ctx);
const block=ctx.window.progressFixture;
const order={id:'test',task:'Influence',reporting:{type:'inf',target:8}};
const current=new Date().toISOString();
function html(state,contribution,at=current,manual='no_sources'){
  return block(order,{squad:{score:0},viewer:{}},[],null,{contribution},{observedAt:at,manual:{state:manual},verified:{state}}).innerHTML;
}
assert.match(html('complete',7),/TRACKED 7 \/ 8 INF/);
assert.match(html('complete',7),/mc-progress-track/);
assert.match(html('complete',0),/TRACKED 0 \/ 8 INF/);
assert.match(html('complete',8),/TARGET MET/);
const degraded=html('partial',9);
assert.match(degraded,/RECORDED SUBTOTAL 9 \/ 8 INF/);
assert.match(degraded,/Incomplete source coverage/);
assert.doesNotMatch(degraded,/TARGET MET|mc-progress-track/);
assert.match(degraded,/MANUAL REPORTING/);
assert.match(html('unavailable',0),/PROGRESS UNAVAILABLE/);
assert.match(html('no_sources',0),/No linked Scout sources/);
assert.doesNotMatch(html('complete',8,new Date(Date.now()-601000).toISOString()),/TARGET MET|mc-progress-track/);
assert.doesNotMatch(html('complete',8,current,'unavailable'),/TARGET MET|mc-progress-track/);
assert.match(block(order,{},[],null,null,null).innerHTML,/PROGRESS UNAVAILABLE/);
console.log('Website progress card markup: complete, genuine zero, incomplete above target, no sources, unavailable, expired, manual reporting retained');
