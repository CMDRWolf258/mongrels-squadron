// Execute the actual renderer's motion code with a controlled animation clock.
// Windows package qualification separately exercises the real Qt/Chromium API.
import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

const html=readFileSync(new URL('../experiments/overlay-renderer/flagship-showcase.html',import.meta.url),'utf8');
const code=html.slice(html.indexOf('const compassHistory=new Map();'),html.indexOf('function renderShowcase(frame)'));
function harness(){
  const state={now:0,motion:'on',reduced:false},nodes=new Map(),animations=[];
  function element(id,selector){
    const key=id+selector;
    if(!nodes.has(key))nodes.set(key,{style:{},dataset:{},textContent:'',
      animate(frames,options){
        const a={frames,options,currentTime:0,canceled:false,cancel(){this.canceled=true;}};
        animations.push({key,a});return a;
      }});
    return nodes.get(key);
  }
  const ctx={
    $:id=>({querySelector:s=>element(id,s)}),
    document:{documentElement:{dataset:{get motion(){return state.motion;}}}},
    matchMedia:()=>({matches:state.reduced}),performance:{now:()=>state.now},
    num:(n,min,max)=>typeof n==='number'&&Number.isFinite(n)&&n>=min&&n<=max,
    distance:v=>typeof v==='number'?v+' m':'—',writeOverlayText:(e,v)=>{e.textContent=v;}
  };
  vm.runInNewContext(code+'this.render=renderTarget;this.history=compassHistory;this.progress=compassProgress;',ctx);
  const push=(angle,when,opts={})=>{
    state.now=when;
    ctx.render(opts.id||'center','Test',opts.nav??{bearing:angle,distance:opts.distance??800},opts.scope??'body/current signal',opts.token??'0123456789abcdef');
  };
  const arrow=id=>element(id||'center','.arrow');
  const history=id=>ctx.history.get(id||'center');
  return {state,push,arrow,history,animations,ctx,element};
}
const degrees=value=>Number(value.slice(7,-4));
test('new confirmed bearings use bounded front-weighted animation and the shortest wrap',()=>{
  const h=harness();
  h.push(359,0);assert.equal(h.arrow().style.transform,'rotate(359deg)');assert.equal(h.animations.length,0);
  h.push(1,250);const move=h.history().move;
  assert.equal(move.animation.frames[0].transform,'rotate(359deg)');
  assert.equal(move.animation.frames[1].transform,'rotate(361deg)');
  assert.ok(move.duration>=110&&move.duration<=240);
  assert.ok(h.ctx.progress(.25)>.25);
  assert.equal(h.element('center','.bearing').textContent,'001°');
  assert.equal(h.element('center','.range').textContent,'800 m');
  for(let i=0;i<1000;i++)h.push(1,251+i,{distance:799-i});
  assert.equal(h.animations.length,1);assert.equal(h.history().move.animation,move.animation);
});
test('mid-animation reversals begin at displayed angle with no jump or full rotation',()=>{
  const h=harness();h.push(359,0);h.push(1,250);
  const first=h.history().move;
  first.animation.currentTime=first.duration*.5;
  h.push(355,350);
  const next=h.history().move;
  assert.equal(first.animation.canceled,true);
  assert.ok(Math.abs(degrees(next.animation.frames[0].transform)-360.375)<1e-8);
  assert.equal(next.animation.frames[1].transform,'rotate(355deg)');
  assert.ok(next.duration<=130);
});
test('scope, mode, loss and motion preferences immediately invalidate pending animation',()=>{
  const h=harness();h.push(40,0);h.push(80,250);const a=h.history().move.animation;
  h.push(130,300,{token:'fedcba9876543210'});
  assert.equal(a.canceled,true);assert.equal(h.arrow().style.transform,'rotate(130deg)');assert.equal(h.history().move,null);
  h.push(150,550,{token:'fedcba9876543210'});
  const b=h.history().move.animation;
  h.push(null,560,{token:'fedcba9876543210',nav:{}});
  assert.equal(b.canceled,true);assert.equal(h.arrow().style.display,'none');
  h.push(100,800);h.push(110,1050);const c=h.history().move.animation;
  h.push(110,1060,{nav:{bearing:110,relative:-30}});
  assert.equal(c.canceled,true);assert.equal(h.arrow().style.transform,'rotate(-30deg)');
  h.push(110,1300,{nav:{bearing:110,relative:-20}});
  const d=h.history().move.animation;h.state.motion='off';
  h.push(110,1350,{nav:{bearing:110,relative:-10}});assert.equal(d.canceled,true);assert.equal(h.history().move,null);
  h.state.motion='system';h.state.reduced=true;h.push(120,1600);
  assert.equal(h.history().move,null);
});
test('center and deposit have independent animations, no idle activity or network path',()=>{
  const h=harness();h.push(15,0);h.push(60,0,{id:'deposit'});
  h.push(25,250);h.push(50,250,{id:'deposit'});
  assert.notEqual(h.history().move.animation,h.history('deposit').move.animation);
  const count=h.animations.length;
  for(let i=1;i<1000;i++){h.push(25,250+i*250);h.push(50,250+i*250,{id:'deposit'});}
  assert.equal(h.animations.length,count);
  assert.doesNotMatch(code,/\b(fetch|XMLHttpRequest|setInterval|setTimeout|requestAnimationFrame|WebSocket)\s*\(/);
  assert.match(html,/connect-src 'none'/);
});
