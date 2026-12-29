import {execFileSync} from "node:child_process";
import assert from "node:assert/strict";
import {test} from "node:test";
import vm from "node:vm";
import {fileURLToPath} from "node:url";
import path from "node:path";
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),"..");
const script=execFileSync("python",["-c","import sys;sys.path.insert(0,'experiments/overlay-renderer');from race_guidance_template import SCRIPT;sys.stdout.buffer.write(SCRIPT.encode('utf-8'))"],{cwd:root,encoding:"utf8"});
test("render motion is bounded and stale or changed targets do not retain an old ring",()=>{
  const elements=new Map();let timerId=0;const timers=new Map();
  function el(id){
    if(!elements.has(id))elements.set(id,{hidden:true,textContent:"",dataset:{},style:{},className:"",
      setAttribute(k,v){if(k==="class")this.className=v;if(k==="hidden")this.hidden=true},removeAttribute(k){if(k==="hidden")this.hidden=false},getBoundingClientRect(){return {width:1}}});
    return elements.get(id);
  }
  const ctx=vm.createContext({document:{getElementById:el},renderSurface:()=>{el("surfaceFace").hidden=false},
    Date,Math,Number,setTimeout(fn,delay){const id=++timerId;timers.set(id,{fn,delay});return id},
    clearTimeout(id){timers.delete(id)}});
  vm.runInContext(script,ctx);
  const r={runId:"a".repeat(32),lap:1,laps:2,index:1,count:5,phase:"armed",state:"live",
    datum:"radius",vehicle:"Ship",gateRadius:40,distance:500,relative:18,heightError:30,elapsed:null,observedAt:Date.now()/1000};
  const render=(row)=>ctx.renderSurfaceOrRace({connected:true,raceGuidance:row});
  render(r);assert.equal(el("raceRing").hidden,false);assert.match(el("raceRing").className,/snap/);
  const before=el("raceRing").style.transform;
  render({...r,relative:-20,heightError:-50});
  assert.notEqual(el("raceRing").style.transform,before);assert.doesNotMatch(el("raceRing").className,/snap/);
  render({...r,index:2,phase:"running",datum:"terrain"});
  assert.match(el("raceRing").className,/terrain snap/);assert.equal(el("raceCue").hidden,false);
  render({...r,index:2,phase:"running",state:"height",heightError:null});
  assert.equal(el("raceRing").hidden,true);assert.match(el("raceTurn").textContent,/ALTITUDE/);
  render({...r,state:"approach"});assert.equal(el("raceRing").hidden,true);assert.equal(el("state").textContent,"REAPPROACH");
  render({...r,relative:170});assert.equal(el("raceRing").hidden,true);assert.match(el("raceTurn").textContent,/TURN RIGHT/);
  render({...r,observedAt:Date.now()/1000-3});assert.equal(el("raceRing").hidden,true);assert.equal(el("state").textContent,"POSITION STALE");
  render({...r,observedAt:Date.now()/1000});
  const expiry=[...timers.values()].find(x=>x.delay>1000);assert.ok(expiry);expiry.fn();
  assert.equal(el("raceRing").hidden,true);assert.equal(el("raceDistance").textContent,"—");
  render({...r,phase:"finished",state:"finished",elapsed:59.96});
  assert.equal(el("raceTime").textContent,"1:00.0");assert.equal(el("raceRing").hidden,true);
  ctx.renderSurfaceOrRace({connected:true});
  assert.equal(el("raceFace").hidden,true);assert.equal(el("surfaceFace").hidden,false);
});
