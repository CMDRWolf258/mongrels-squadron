"""Deterministic real-browser checks of ordinary polling and stable instruments.

No Elite, live Scout, credentials, remote services or wall-clock timing required.
Optional --baseline measures the previous Controller without asserting new gates.
"""
import json
from pathlib import Path
import shutil
import sys
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "--baseline" in sys.argv
HTML = Path(sys.argv[sys.argv.index("--baseline") + 1]).read_text() if BASELINE else (
    ROOT / "downloads/mongrel-hud/controller.html").read_text(encoding="utf-8")

INIT = r"""
(() => {
  const pending=[], timers={}, writes={};
  let revision=0, starts=0, hidden=false, acks=0;
  let now=Date.parse("2026-12-27T12:00:00Z");Date.now=()=>now;
  const tracked=new Set(["recentTargetIntel","factionAlerts","orderAlerts","cargoMissionNeeds",
      "cargoStolen","cargoItems","modules","voiceSelectAnnouncement","voiceSelectAtc",
      "voiceSelectConcourse1","voiceSelectConcourse2","voiceSelectConcourse3","voiceSelectConcourse4"]);
  const voiceCatalog=[{provider:"system",id:"voice-x",name:"Fixture Voice",culture:"en-US"}];
  const fixture={connected:true,profile:"combat",controllerGeneration:"a".repeat(32),
      routeObservationFresh:false,routeCopyAllowed:false,voiceCatalog,
      carrierVoiceContext:{key:"fixture",name:"Fixture Carrier",relationship:"owner"},
      voiceProfileOptions:[{key:"fixture",name:"Fixture Carrier"}],
      targetIntel:{groups:{offense:[{name:"Pulse Laser",count:2}]}},
      recentTargets:[{pilotName:"Recorded target",capturedAt:"2026-12-01T00:00:00Z",groups:{}}],
      scout:{cargo:{used:12,capacity:20,free:8,items:[{name:"Platinum",count:12}]},
             siteFeed:{alerts:[{id:"fixture-alert",type:"faction",title:"Faction fixture",detail:"Changed"}]},
             siteFeedStatus:{ok:true}}};
  const desc=Object.getOwnPropertyDescriptor(Element.prototype,"innerHTML");
  Object.defineProperty(Element.prototype,"innerHTML",{...desc,set(v){
    if(tracked.has(this.id))writes[this.id]=(writes[this.id]||0)+1;
    return desc.set.call(this,v);
  }});
  Object.defineProperty(document,"hidden",{configurable:true,get:()=>hidden});
  window.setInterval=(fn,ms)=>{timers[ms]=fn;return ms};
  window.fetch=(path,options)=> {
    if(path==="/api/state"){
      starts++;
      return new Promise((resolve,reject)=>{
        const req={resolve,reject};pending.push(req);
        if(options.signal)options.signal.addEventListener("abort",()=>reject(new DOMException("Aborted","AbortError")),{once:true});
      });
    }
    if(path==="/api/alert-ack"){acks++;fixture.scout.siteFeed.alerts[0].acknowledged=true}
    return Promise.resolve({ok:true,json:async()=>({ok:true})});
  };
  const flush=()=>new Promise(resolve=>setTimeout(resolve,0));
  window.perfFixture={
    count:()=>starts, pending:()=>pending.length, writes, acks:()=>acks,
    tick:(n=1)=>{for(let i=0;i<n;i++)timers[1000]()},
    settle:async()=>{
      for(const req of pending.splice(0)){
        const next=structuredClone(fixture); next.controllerRevision=++revision;
        req.resolve({ok:true,json:async()=>next});
      }
      await flush();
    },
    edit:()=>{fixture.scout.cargo.items[0].count=13;fixture.scout.cargo.used=13;
      fixture.voiceCatalog=[{provider:"system",id:"voice-y",name:"New Fixture Voice"}]},
    hidden:v=>{hidden=v;document.dispatchEvent(new Event("visibilitychange"))},
    reset:()=>{for(const key of Object.keys(writes))delete writes[key]},
    advance:ms=>{now+=ms},
    tickAndSettle:async()=>{timers[1000]();await window.perfFixture.settle()},
  };
})();
"""

with sync_playwright() as pw:
    executable = None if Path(pw.chromium.executable_path).exists() else shutil.which("chromium")
    browser = pw.chromium.launch(executable_path=executable)
    page = browser.new_page(viewport={"width": 768, "height": 1024}, has_touch=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(INIT)
    page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=HTML)
               if r.request.resource_type == "document" else r.abort())
    page.goto("http://127.0.0.1:43858/")
    page.evaluate("perfFixture.settle()")
    page.wait_for_function("document.getElementById('connection').textContent==='Scout connected'")
    reads = page.evaluate("""async()=>{
      const before=perfFixture.count();perfFixture.tick(3);
      const outstanding=perfFixture.pending();await perfFixture.settle();
      return {outstanding,started:perfFixture.count()-before}
    }""")
    assert " ".join(page.locator("#cargoItems").inner_text().split()) == "Platinum 12 t"
    page.evaluate("perfFixture.reset()")
    page.evaluate("""async()=>{for(let i=0;i<5;i++)await perfFixture.tickAndSettle()}""")
    writes = page.evaluate("({...perfFixture.writes})")
    idle_list_writes = sum(writes.get(x,0) for x in [
        "recentTargetIntel","factionAlerts","orderAlerts","cargoMissionNeeds","cargoStolen","cargoItems","modules"])
    hidden_voice = page.locator("#voiceSelectAnnouncement option").all_text_contents()
    metrics = {"three_unanswered_ticks":reads,"five_identical_polls_list_writes":idle_list_writes,
               "voice_catalog_rendered_while_tab_hidden":"Fixture Voice" in " ".join(hidden_voice)}
    print(json.dumps(metrics, sort_keys=True))
    if not BASELINE:
        assert reads == {"outstanding":1,"started":1}, reads
        assert idle_list_writes == 0, writes
        assert not metrics["voice_catalog_rendered_while_tab_hidden"], hidden_voice
        # Changed cargo is painted, unchanged ACK node remains bound.
        page.evaluate("window.originalAck=document.querySelector('[data-alert-ack]')")
        page.evaluate("perfFixture.edit()")
        page.evaluate("perfFixture.tickAndSettle()")
        assert " ".join(page.locator("#cargoItems").inner_text().split()) == "Platinum 13 t"
        assert page.evaluate("originalAck===document.querySelector('[data-alert-ack]')")
        page.locator("[data-alert-ack]").click()
        # Actual pointer/touch events briefly hold ordinary reads. Advance the
        # synthetic clock past that intentional protection, then poll.
        page.evaluate("perfFixture.advance(1300)")
        page.evaluate("perfFixture.tickAndSettle()")
        assert page.evaluate("perfFixture.acks()") == 1
        assert page.locator("#factionAlerts .ack-state").inner_text() == "ACKNOWLEDGED"
        # Open PA without a new state poll: latest catalog must render immediately.
        before=page.evaluate("perfFixture.count()")
        page.locator("#carrierTabButton").click()
        assert page.evaluate("perfFixture.count()") == before
        assert "New Fixture Voice" in " ".join(page.locator("#voiceSelectAnnouncement option").all_text_contents())
        assert "FIXTURE CARRIER" in page.locator("#carrierVoiceTitle").inner_text()
        # Background tab skip and immediately request fresh state on visibility.
        page.evaluate("perfFixture.hidden(true)")
        before=page.evaluate("perfFixture.count()")
        page.evaluate("perfFixture.tick(3)")
        assert page.evaluate("perfFixture.count()") == before
        page.evaluate("perfFixture.hidden(false)")
        assert page.evaluate("perfFixture.count()") == before + 1
        page.evaluate("perfFixture.settle()")
        print("Controller browser: unchanged DOM, changed cargo, ACK, immediate PA reveal, hidden/resume PASSED")
    assert not errors, errors
    browser.close()
