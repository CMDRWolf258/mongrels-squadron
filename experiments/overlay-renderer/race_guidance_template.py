"""Original instrument-native racing attitude-independent guidance face."""
CSS="""
#raceFace{padding:0 2px 2px;min-width:0}
.race-top{display:flex;justify-content:space-between;gap:5px;align-items:baseline;margin:7px 0 3px}
#raceGate{font-size:16px;font-weight:700;letter-spacing:.04em;color:var(--cyan)}
#raceLap,#raceTime{font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums;white-space:nowrap}
.race-dial{position:relative;width:100%;height:105px;border:1px solid var(--chrome-divider);border-radius:5px;overflow:hidden;background:radial-gradient(ellipse at center,rgba(33,120,147,.13),transparent 72%)}
.race-dial svg{display:block;width:100%;height:100%}
#raceRing{transform-origin:130px 63px;transform-box:view-box;transition:transform 145ms linear,stroke 100ms ease;will-change:transform;stroke:var(--cyan)}
#raceRing.terrain{stroke:var(--amber);stroke-dasharray:5 4}
#raceRing.srv{stroke-dasharray:2 3}
#raceRing.snap{transition:none}
#raceRing[hidden]{display:none!important}
#raceTurn{position:absolute;top:44%;left:0;right:0;text-align:center;color:var(--amber);font-weight:700;font-size:13px}
.race-values{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,.9fr) minmax(0,1.2fr);gap:3px;margin-top:6px}
.race-values>div{min-width:0;padding:4px 3px;border-top:1px solid var(--chrome-divider)}
.race-values strong{font-size:15px;display:block;white-space:nowrap;font-variant-numeric:tabular-nums;color:var(--ink)}
.race-values span{font-size:9px;color:var(--muted);letter-spacing:.06em;display:block}
#raceNotice{font-size:10px;color:var(--muted);line-height:1.3;margin:3px 0 0}
#raceCue{position:absolute;top:3px;left:0;right:0;text-align:center;color:var(--green);font-weight:800;font-size:11px;letter-spacing:.08em;text-shadow:0 0 12px var(--green)}
#raceCue[hidden]{display:none!important}
#raceFace [hidden]{display:none!important}
@media(max-width:360px){.race-values strong{font-size:12px}.race-values span{font-size:8px}}
@media(max-width:275px){.race-dial{height:86px}.race-values strong{font-size:11px}.race-values span{font-size:8px}#raceGate{font-size:14px}}
@media(prefers-reduced-motion:reduce){#raceRing{transition:none!important}}
"""
MARKUP="""
<div id="raceFace" hidden>
 <div class="race-top"><strong id="raceGate">—</strong><span id="raceLap">—</span><span id="raceTime">—</span></div>
 <div class="race-dial" aria-label="Relative heading and height flight guidance">
  <svg viewBox="0 0 260 126" role="img" aria-label="Instrument guidance; not a world-locked ring">
   <g stroke="var(--line)" fill="none" opacity=".7"><path d="M18 63H242M130 12V114" stroke-dasharray="2 5"/><circle cx="130" cy="63" r="20"/><path d="M110 63h8m24 0h8M130 43v8m0 24v8"/></g>
   <g stroke="var(--muted)" fill="none" opacity=".72"><path d="M10 9h16M10 9v10M250 9h-16M250 9v10M10 117h16M10 117v-10M250 117h-16M250 117v-10"/></g>
   <g id="raceRing" hidden fill="none" stroke-width="2.5"><circle cx="130" cy="63" r="22" vector-effect="non-scaling-stroke"/><path d="M130 37v8M130 81v8M104 63h8M148 63h8" vector-effect="non-scaling-stroke"/></g>
  </svg>
  <div id="raceTurn" hidden>—</div><div id="raceCue" hidden>GATE CLEARED</div>
 </div>
 <div class="race-values"><div><span>GATE DISTANCE</span><strong id="raceDistance">—</strong></div><div><span>HEADING ERROR</span><strong id="raceHeading">—</strong></div><div><span>HEIGHT ERROR</span><strong id="raceHeight">—</strong></div></div>
 <p id="raceNotice">Guidance only · not world-locked.</p>
</div>
"""
SCRIPT=r"""
let raceIdentity=null,raceLastPhase=null,raceLive=false,raceClock=null,raceCueTimer=null;
function raceSetText(id,text){document.getElementById(id).textContent=text}
function raceReset(){
  clearTimeout(raceClock);clearTimeout(raceCueTimer);raceIdentity=null;raceLastPhase=null;raceLive=false;
  document.getElementById("raceFace").hidden=true;document.getElementById("raceCue").hidden=true;
  document.getElementById("raceRing").setAttribute("hidden","");document.getElementById("raceTurn").hidden=true;
}
function raceDistance(value){return Number.isFinite(value)?(value>=1e6?(value/1e6).toFixed(1)+" Mm":value>=1000?(value/1000).toFixed(1)+" km":Math.round(value)+" m"):"—"}
function signedCue(value,minus,plus,unit){
  if(!Number.isFinite(value))return "—";
  const n=Math.round(Math.abs(value));return n===0?"0"+unit:(value<0?minus:plus)+" "+(unit===" m"?raceDistance(Math.abs(value)):n+unit);
}
function raceTime(value){
  if(!Number.isFinite(value))return "—";
  const t=Math.round(value*10);return Math.floor(t/600)+":"+((t%600)/10).toFixed(1).padStart(4,"0");
}
function raceStale(){
  raceLive=false;document.getElementById("raceRing").setAttribute("hidden","");
  const turn=document.getElementById("raceTurn");turn.hidden=false;turn.textContent="WAITING FOR POSITION";
  raceSetText("state","POSITION STALE");raceSetText("raceDistance","—");raceSetText("raceHeading","—");raceSetText("raceHeight","—");
  raceSetText("raceNotice","Fresh telemetry required · guidance paused.");
}
function renderRace(row){
  const ring=document.getElementById("raceRing"),turn=document.getElementById("raceTurn"),cue=document.getElementById("raceCue");
  clearTimeout(raceClock);
  document.getElementById("raceFace").hidden=false;document.getElementById("surfaceFace").hidden=true;document.getElementById("routeFace").hidden=true;
  document.getElementById("panel").dataset.state="surface-active";
  raceSetText("navigationTitle","RACE GUIDANCE");
  const identity=row.runId+":"+row.lap+":"+row.index,continuous=raceIdentity===identity;
  const sameRun=raceIdentity&&raceIdentity.split(":")[0]===row.runId;
  const advanced=sameRun&&!continuous&&row.phase==="running";
  if(advanced || (sameRun&&raceLastPhase!=="finished"&&row.phase==="finished")){
    cue.textContent=row.phase==="finished"?"FINISH":"GATE CLEARED";
    cue.hidden=false;clearTimeout(raceCueTimer);raceCueTimer=setTimeout(()=>cue.hidden=true,450);
  }else if(!sameRun){clearTimeout(raceCueTimer);cue.hidden=true}
  raceIdentity=identity;raceLastPhase=row.phase;
  raceSetText("raceGate",row.phase==="finished"?"COURSE COMPLETE":"GATE "+row.index+" / "+row.count);
  raceSetText("raceLap","LAP "+row.lap+"/"+row.laps);raceSetText("raceTime",raceTime(row.elapsed));
  const live=row.state==="live",finished=row.phase==="finished",horizontal=row.datum==="horizontal",terrain=row.datum==="terrain";
  const state=finished?"COMPLETE":row.state==="waiting"?"POSITION WAIT":row.state==="height"?"HEIGHT REF WAIT":row.state==="heading"?"HEADING WAIT":row.state==="approach"?"REAPPROACH":row.phase==="armed"?"ARMED":"RACING";
  raceSetText("state",state);
  document.getElementById("state").dataset.tone=finished?"positive":live?"live":"attention";
  raceSetText("raceDistance",raceDistance(row.distance));
  raceSetText("raceHeading",signedCue(row.relative,"L","R","°"));
  raceSetText("raceHeight",horizontal?"GROUND":signedCue(row.heightError,"DOWN","UP"," m"));
  raceSetText("raceNotice",finished?"Estimated practice time · complete.":terrain?"AGL estimate · not world-locked.":horizontal?"Ground guidance · not world-locked.":"Radius-referenced · not world-locked.");
  const BEHIND=Number.isFinite(row.relative)&&Math.abs(row.relative)>=90;
  const show=live&&!finished&&!BEHIND;
  if(!show){
    ring.setAttribute("hidden","");turn.hidden=finished;
    turn.textContent=finished?"":row.state==="height"?"MATCH ALTITUDE REFERENCE":row.state==="heading"?"HEADING UNAVAILABLE":row.state==="approach"?"RETURN TO APPROACH SIDE":BEHIND?"TURN "+(row.relative<0?"LEFT":"RIGHT"):"WAITING FOR POSITION";
  }else{
    turn.hidden=true;ring.removeAttribute("hidden");
    // A flight-director symbol, not a camera projection. Clamp to the
    // dial, scale with apparent gate range, and never extrapolate position.
    const x=Math.max(-92,Math.min(92,row.relative*1.45));
    const h=horizontal?0:Math.atan2(row.heightError,Math.max(row.distance,row.gateRadius))*180/Math.PI;
    const y=Math.max(-35,Math.min(35,-h*1.3));
    const s=Math.max(.43,Math.min(1.24,Math.atan2(row.gateRadius,Math.max(1,row.distance))*6));
    const snap=!continuous||!raceLive;
    ring.setAttribute("class",(terrain?"terrain ":horizontal?"srv ":"")+(snap?"snap":""));
    ring.style.transform="translate("+x.toFixed(2)+"px,"+y.toFixed(2)+"px) scale("+s.toFixed(3)+")";
    if(snap)ring.getBoundingClientRect(); // commit snap before enabling interpolation next sample
  }
  raceLive=show;
  if(!finished&&Number.isFinite(row.observedAt)){
    const remaining=2000-(Date.now()-row.observedAt*1000);
    if(remaining<=0)raceStale();else raceClock=setTimeout(raceStale,remaining);
  }
}
function renderSurfaceOrRace(frame){
  if(frame.connected===true&&frame.raceGuidance){
    renderRace(frame.raceGuidance);
  }else{
    raceReset();renderSurface(frame);
  }
}
"""
