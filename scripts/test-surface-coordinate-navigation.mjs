import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const read=p=>readFileSync(new URL('../'+p,import.meta.url),'utf8');
function harness(){
  const nodes=new Map();
  const el=id=>{
    if(!nodes.has(id))nodes.set(id,{value:'',style:{},textContent:'',dataset:{},hidden:false,disabled:false});
    return nodes.get(id);
  };
  return {nodes,el};
}
test('surface display mode, shortest turn, arrival, and safe standalone standby using actual render function',()=>{
  const {el}=harness(),src=read('experiments/overlay-renderer/navigation.html');
  const ctx=vm.createContext({$:el,put:(id,v)=>el(id).textContent=v,label:v=>v||'—'});
  vm.runInContext(src.slice(src.indexOf('let surfaceIdentity=null'),src.indexOf('function renderOverlay(frame)'))+';this.renderSurface=renderSurface;',ctx);
  const coord={id:'target',name:'Canyon',system:'Test',body:'Test 1',state:'active',distance:3490,bearing:90,relative:179};
  const frame={connected:true,currentSystem:'Test',coordinateNavigation:coord};
  ctx.renderSurface(frame);
  assert.equal(el('surfaceFace').hidden,false);
  assert.equal(el('routeFace').hidden,true);
  assert.equal(el('surfaceDistance').textContent,'3.49 km');
  assert.equal(el('surfaceBearing').textContent,'090°');
  ctx.renderSurface({...frame,coordinateNavigation:{...coord,relative:-179}});
  assert.equal(el('surfacePointer').style.transform,'rotate(181deg)');
  ctx.renderSurface({...frame,coordinateNavigation:{...coord,id:'new',relative:-179}});
  assert.equal(el('surfacePointer').style.transform,'rotate(-179deg)');
  assert.equal(el('surfacePointer').style.transition,'none');
  ctx.renderSurface({...frame,coordinateNavigation:{...coord,state:'held'}});
  assert.equal(el('state').textContent,'POSITION HELD');
  ctx.renderSurface({...frame,coordinateNavigation:{...coord,state:'arrived',distance:0,relative:null,bearing:null}});
  assert.equal(el('surfaceCheck').hidden,false);
  assert.equal(el('surfacePointer').style.visibility,'hidden');
  ctx.renderSurface({...frame,currentSystem:'Other'});
  assert.equal(el('surfaceFace').hidden,false);
  assert.equal(el('routeFace').hidden,true);
  assert.equal(el('state').textContent,'STANDBY');
  assert.equal(el('surfaceDistance').textContent,'—');
  assert.equal(el('surfacePointer').style.visibility,'hidden');
});
test('controller draft cannot silently switch body; valid set and clear use local endpoint',async()=>{
  const {el}=harness(),src=read('downloads/mongrel-hud/controller.html'),sent=[];
  const ctx=vm.createContext({el,state:{coordinateNavigation:{context:'bodyA',body:'A'}},
    api:async(path,body)=>{sent.push({path,body});return {ok:true}},load:async()=>{}});
  vm.runInContext(src.slice(src.indexOf('var coordinateContext=null'),src.indexOf('el("routePlot").onclick=')),ctx);
  ctx.renderCoordinateNavigation();
  assert.equal(el('coordinateSet').disabled,false);
  el('coordinateLat').value='12.3';el('coordinateLat').oninput();
  el('coordinateLon').value='-45.6';el('coordinateLon').oninput();
  ctx.state.coordinateNavigation={context:'bodyB',body:'B'};
  ctx.renderCoordinateNavigation();
  assert.equal(el('coordinateSet').disabled,true);
  await el('coordinateSet').onclick();assert.equal(sent.length,0);
  el('coordinateReset').onclick();assert.equal(el('coordinateLat').value,'');
  el('coordinateLat').value='12.3';el('coordinateLat').oninput();
  el('coordinateLon').value='-45.6';el('coordinateLon').oninput();
  await el('coordinateSet').onclick();
  assert.equal(sent.length,1);
  assert.equal(sent[0].path,'/api/surface-coordinate-target');
  assert.equal(sent[0].body.context,'bodyB');
  assert.equal(sent[0].body.latitude,12.3);
  assert.equal(sent[0].body.arrivalRadius,25);
  ctx.state.coordinateNavigation.target={name:'Canyon',body:'B',latitude:12.3,longitude:-45.6,arrivalRadius:25};
  ctx.renderCoordinateNavigation();
  assert.equal(el('coordinateClear').disabled,false);
  await el('coordinateClear').onclick();assert.equal(sent[1].body.action,'clear');
});
