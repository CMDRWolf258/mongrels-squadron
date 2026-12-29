"""Real Chromium preview of Wolf's command deck, entirely synthetic/read-only.
All writes are intercepted. Explicit test submissions and reconcile never reach a real API.
"""
from collections import Counter
from copy import deepcopy
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlparse
import argparse
import json
import subprocess

from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
MONGREL="Regiment of Imperial Mongrels"
SIZES=[(1440,900),(1180,820),(820,1180),(390,844)]
PANE_IDS={
    "command":["daily-bgs-briefing","faction-alerts","strategic-assessment"],
    "systems":["bgs-control-deck","bgs-sampled-archive"],
    "orders":["publish-queue","cycle-reports","daily-order-history"],
    "logistics":["scout-jobs-admin","colonization-jobs","colony-architects","colonization-history"],
    "rewards":["verification-review","reward-engine","reward-settings"],
    "network":["scout-network-admin","discord-integration","control-room-health"],
    "strategy":["system-defaults","global-automation-defaults","automation-rules","mandalore-lab"],
}
BASE_FILES={"/wolf-bgs/":"wolf-bgs/index.html","/js/wolf-bgs.js":"js/wolf-bgs.js","/css/wolf-command-deck.css":"css/wolf-command-deck.css","/js/wolf-bgs-briefing.js":"js/wolf-bgs-briefing.js","/js/wolf-command-deck.js":"js/wolf-command-deck.js"}

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self,*_args):pass

@contextmanager
def server():
    with ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=str(ROOT))) as http:
        thread=Thread(target=http.serve_forever,daemon=True);thread.start()
        try:yield f"http://127.0.0.1:{http.server_port}"
        finally:http.shutdown();thread.join()

def fixture():
    now="2026-12-27T20:00:00Z"
    def system(name,influence,state,stale=False):
        return {"name":name,"influence":influence,"state":state,"activeStates":[state],
            "pendingStates":[],"recoveringStates":[],"control":MONGREL,"controlled":True,
            "boardComplete":True,"boardMixedAge":False,"activeSnapshotSource":"external",
            "activeSnapshotTime":now,"dataCondition":"stale" if stale else "current",
            "freshnessCycle":{"cycleStartedAt":now},"population":8000000,
            "security":"Medium","securitySource":"Synthetic external","securitySourceUpdated":now,
            "settings":{"priority":"high" if stale else "normal","favorite":False,"queueSelected":False,
                "allowDailyOrders":False,"autoGenerateOrders":False,"targetMin":20,"targetMax":60,
                "desiredStates":[],"avoidStates":[],"controlPolicy":"maintain-existing"},
            "factions":[{"name":MONGREL,"influence":influence,"state":state,"pending":"","recovering":"","source":"Synthetic external"},
                        {"name":"Synthetic partner faction with a long name","influence":80-influence,"state":"None","pending":"Civil Liberty","recovering":"","source":"Synthetic external"}]+[
                        {"name":f"Synthetic Faction {i}","influence":v,"state":"None","pending":"","recovering":"","source":"Synthetic external"}
                        for i,v in enumerate([6,5,4,3,2],start=3)]}
    systems=[system("Synthetic Diaba",52,"Boom"),system("Synthetic Watch",14,"Bust",True),system("Synthetic Port",34,"None")]
    viewer={"access":"site_admin","displayName":"Synthetic Admiral","accessLabel":"Site Admin"}
    return {"ok":True,"viewer":viewer,"systems":systems,
        "meta":{"presenceCount":3,"controlledCount":3,"attentionCount":1,"staleCount":1,
            "queueSelectorCount":0,"source":"Synthetic external","generatedAt":now,"sourceBoardNote":"Synthetic testing only."},
        "defaults":{"maxDailySystems":6,"defaultTick":"19:00"},
        "systemDefaults":{"targetMin":20,"targetMax":60,"priority":"normal"},
        "alerts":[{"system":"Synthetic Watch","family":"bust","phase":"active","detail":"Bust","firstSeenAt":now}],
        "alertMeta":{"listedCount":1,"unreviewedCount":1}}

def assessment_fixture(view="summary"):
    as_of="2026-12-27T21:00:00Z" if view=="summary" else "2026-12-27T21:05:00Z"
    observation={"source":"external","reportedAt":"2026-12-27T20:00:00Z",
        "latestAt":"2026-12-27T20:00:00Z","controller":MONGREL,"controllerObservedAt":"2026-12-27T20:00:00Z",
        "cycleId":"synthetic-cycle","estimatedTickAt":"2026-12-28T01:00:00Z","cyclePhase":"pre_tick"}
    def row(name,status,priority="normal",findings=None,blocked=None,review=None):
        tasks=[{"referenceId":"synthetic-only"+name,"kind":"mission-inf","faction":MONGREL,
                "amount":33,"unit":"mission-inf-pips","optional":False,
                "reason":["Synthetic workload"],"stop":["Review after next observation"],"preferences":[]}] if status=="reference" else []
        estimate=None
        obs=deepcopy(observation)
        if status=="estimated":
            obs.update(reportedAt=None,latestAt=None,clockBasis="legacy-materialized-revision",controllerObservedAt=None,revisionAt="2026-12-27T17:00:00")
            estimate={"basis":"legacy-materialized-board","confidence":"limited","decision":"limited-support","publishable":False,"calibrationEligible":False,"tickConfirmed":False,
                "retrievedAt":"2026-12-27T20:00:00Z","completeness":"likely-complete-sum-and-roster","newestRevisionRangeHours":{"min":1,"max":18},"reasons":[],
                "action":{"kind":"mission-inf","faction":MONGREL,"amount":5,"unit":"mission-inf-pips","scope":"system-total-once","requiresCurrentBoardCheck":True,
                    "rationale":"Synthetic estimate","stop":"Check current board; do not repeat without new information."}}
        return {"system":name,"identity":name.lower(),"status":status,"publishable":False,"estimate":estimate,
            "priority":priority,"queueSelected":status in ("reference","estimated"),"observation":obs,
            "findings":findings or [],"blockedReasons":[{"code":x} for x in blocked or []],
            "reviewReasons":[{"code":x} for x in review or []],"referenceTaskCount":len(tasks),
            **({"policy":{"priority":priority,"queueSelected":status=="reference","targetMin":40,"targetMax":50,
                "controlPolicy":"none","allowDailyOrders":True,"autoGenerateOrders":True},
                "board":[{"name":MONGREL,"influence":30,"state":"None","pending":"","recovering":"",
                    "intent":"support","targetMin":40,"targetMax":50,"controlObjective":"none","economy":"ignore","security":"locked"}],
                "referenceTasks":tasks,"warnings":[],"checks":[],"math":[]} if view=="full" else {})}
    records=[
        row("Synthetic Diaba","reference","high",[{"code":"below-target","faction":MONGREL,"points":10}]),
        row("Synthetic Watch","blocked","critical",[{"code":"conflict-phase","faction":MONGREL,"active":["war"],"pending":[]}],["conflict-specific-planner-required","stale-or-outside-work-cycle"]),
        row("Synthetic Port","no-work" if view=="summary" else "reference"),
        row("Synthetic <img src=x onerror=alert(1)>","review","high",review=["asset-ownership-or-service-unverified"]),
    ]+[row("Remote system %02d"%i,"estimated" if i==0 else "review" if i%2 else "blocked",review=["not-selected-for-routine-queue"] if i%2 else [],blocked=["provider-observation-unqualified"] if i==0 else ["incomplete-board"] if not i%2 else []) for i in range(25)]
    totals=Counter(r["status"] for r in records)
    return {"ok":True,"version":2,"mode":"read-only-reference","publishable":False,"view":view,"asOf":as_of,
        "savedPolicyEvidence":{"atomicRevision":False},"sourceStatus":{"presenceSyncOk":True,"boardSyncOk":False,
            "presenceGeneratedAt":"2026-12-27T20:00:00Z","boardGeneratedAt":"2026-12-27T20:00:00Z"},
        "summary":{"evaluated":len(records),**{k:totals[k] for k in ("blocked","review","estimated","reference","no-work")},
            "referenceTasks":sum(r["referenceTaskCount"] for r in records),"estimatedTasks":sum(bool((r.get("estimate") or {}).get("action")) for r in records)},"systems":records}

class Scenario:
    def __init__(self,browser,url,size,*,baseline=None,access="site_admin",suffix="",touch=False,allow_wolf_writes=False,archive_failures=0):
        self.context=browser.new_context(viewport={"width":size[0],"height":size[1]},reduced_motion="reduce",
            has_touch=touch,is_mobile=touch,locale="en-US")
        self.page=self.context.new_page();self.assessment_views=[];self.assessment_responses=[];self.calls=Counter();self.writes=[];self.wolf_writes=[];self.errors=[];self.touch=touch
        self.page.on("pageerror",lambda e:self.errors.append(str(e)))
        origin=urlparse(url).netloc
        data=fixture();self.data=data
        def route_handler(route):
            req=route.request;parsed=urlparse(req.url);path=parsed.path
            if parsed.netloc!=origin:route.abort();return
            if baseline and path in baseline:
                route.fulfill(body=baseline[path],content_type="text/html; charset=utf-8" if path=="/wolf-bgs/" else "text/css; charset=utf-8" if path.endswith(".css") else "text/javascript; charset=utf-8");return
            if path=="/data/bgs-archived-history.json":
                self.calls[path]+=1
                if self.calls[path]<=archive_failures:
                    route.fulfill(status=503,json={"ok":False});return
                archive_points=[{"archivedAt":f"2026-11-{day:02}T00:00:00Z","reportedAt":f"2026-11-{day:02}T00:00:00.000000","influence":inf,"state":"Boom","commit":letter*12} for day,inf,letter in [(1,40,"a"),(5,45,"b"),(27,50,"c")]]
                route.fulfill(json={"schemaVersion":1,"metadata":{"archiveOnly":True,"systemCount":1,"snapshotCount":3,"startAt":"2026-11-01T00:00:00Z","endAt":"2026-11-27T00:00:00Z"},"systems":[{"name":"Synthetic Diaba","points":archive_points}]});return
            if not path.startswith("/api/"):route.continue_();return
            self.calls[path]+=1
            if req.method!="GET":
                self.writes.append((req.method,path))
                if path=="/api/operations/wolf-bgs-write" and access=="site_admin" and allow_wolf_writes and req.method=="PUT":
                    body=req.post_data_json
                    assert body["action"] in ("submit-status","save-system","ack-alerts","remove-alert"),body
                    if body["action"]=="ack-alerts":
                        for alert in data["alerts"]:alert["reviewedAt"]="2026-12-27T21:00:00Z"
                        data["alertMeta"]={"listedCount":len(data["alerts"]),"unreviewedCount":0}
                    if body["action"]=="remove-alert":
                        data["alerts"]=[a for a in data["alerts"] if (a["system"],a["family"])!=(body["system"],body["family"])]
                        data["alertMeta"]={"listedCount":len(data["alerts"]),"unreviewedCount":sum(not a.get("reviewedAt") for a in data["alerts"])}
                    self.wolf_writes.append(body)
                    route.fulfill(json={"ok":True});return
                if path=="/api/rewards/reconcile" and access=="site_admin" and req.method=="POST":
                    route.fulfill(json={"ok":True,"created":0});return
                route.fulfill(status=405,json={"ok":False,"error":"fixture_read_only"});return
            if path=="/api/auth/session":
                route.fulfill(json={"authenticated":access!="public","access":access,"displayName":"Synthetic Admiral","accessLabel":access});return
            if path=="/api/assistant":route.fulfill(json={"ok":True});return
            if access!="site_admin":
                route.fulfill(status=401 if access=="public" else 403,json={"ok":False,"error":"fixture_access_denied"});return
            if path=="/api/operations/wolf-bgs-strategic-plan":
                view="full" if parsed.query=="view=full" else "summary"
                self.assessment_views.append(view)
                if self.assessment_responses:
                    code,body=self.assessment_responses.pop(0)
                    route.fulfill(status=code,json=body);return
                route.fulfill(json=assessment_fixture(view));return
            if path=="/api/operations/wolf-bgs":
                route.fulfill(json=data);return
            if path=="/api/operations/order-reports":
                route.fulfill(json={"ok":True,"canManageReports":True,"reports":[],"cycleId":"synthetic-cycle","progressCoverage":{"manual":{"state":"no_sources"}}});return
            if path=="/api/operations/orders":
                route.fulfill(json={"ok":True,"configured":True,"cycleId":"synthetic-cycle","orders":[],"viewer":data["viewer"]});return
            if path=="/api/operations/order-change-review":
                route.fulfill(json={"ok":True,"reviews":{}});return
            if path=="/api/operations/scout-jobs":
                route.fulfill(json={"ok":True,"jobs":[],"settings":{"systems":{}},"summary":{"systems":3},"defaultRewardMillions":2});return
            if path=="/api/operations/scout-tokens":
                route.fulfill(json={"ok":True,"tokens":[],"owners":[]});return
            if path=="/api/operations/discord-test":
                route.fulfill(json={"ok":True,"configured":False});return
            if path=="/api/rewards/admin":
                route.fulfill(json={"ok":True,"summary":{"totalOwedCredits":1234000,"totalPaidCredits":0,"memberCount":0},"members":[],"entries":[],"owedEntries":[]});return
            if path=="/api/rewards/dry-run":
                route.fulfill(json={"ok":True,"summary":{},"sources":[],"obligations":[],"ready":[],"blocked":[],"cycleId":"synthetic-cycle"});return
            if path=="/api/rewards/verification":
                route.fulfill(json={"ok":True,"summary":{},"members":[],"matches":[],"cycleId":"synthetic-cycle"});return
            # Remaining original modules have empty/synthetic defaults. None
            # of these responses contain live member data or real credentials.
            route.fulfill(json={"ok":True,"items":[],"records":[],"jobs":[],"members":[],"claims":[],
                "architects":[],"events":[],"diagnostics":[],"summary":{}})
        self.page.route("**/*",route_handler)
        self.page.goto(url+"/wolf-bgs/"+suffix,wait_until="domcontentloaded")
        self.baseline=bool(baseline)
    def ready(self):
        p=self.page
        expect(p.locator("[data-wolf-private]")).to_be_visible(timeout=10000)
        expect(p.locator("[data-summary-presence]")).to_have_text("3")
        expect(p.locator(".wolf-briefing-row").first).to_be_attached()
        expect(p.locator("[data-system-list] > [data-system]")).to_have_count(3)
        if not self.baseline:expect(p.locator("[data-wolf-deck-pane]")).to_have_count(22,timeout=10000)
    def act(self,selector):
        locator=self.page.locator(selector)
        if self.touch:locator.tap()
        else:locator.click()
    def pane(self,pane):
        expect(self.page.locator(f'[data-wolf-deck-pane="{pane}"]')).to_be_visible()
        group=next(k for k,panes in PANE_IDS.items() if pane in panes)
        want={"daily-bgs-briefing","faction-alerts"} if group=="command" and pane!="strategic-assessment" else {pane}
        found=set(self.page.locator("[data-wolf-deck-pane]:visible").evaluate_all("(nodes)=>nodes.map(node=>node.dataset.wolfDeckPane)"))
        assert found==want,(pane,want,found)
        for key in found:
            section=self.page.locator(f'[data-wolf-deck-pane="{key}"]')
            assert section.evaluate("(node)=>Boolean(document.querySelector('[data-wolf-deck-stations]').compareDocumentPosition(node)&Node.DOCUMENT_POSITION_FOLLOWING)"),key
        expect(self.page.locator(f'[data-deck-group="{group}"]')).to_have_attribute("aria-current","page")
    def go(self,group,pane):
        self.act(f'[data-deck-group="{group}"]')
        self.act(f'[data-deck-subnav="{group}"] a[href="#{pane}"]')
        self.pane(pane)
    def verify(self,writes=()):
        assert self.errors==[],self.errors
        assert self.writes==list(writes),self.writes
    def close(self):self.context.close()

def geometry(page):
    # Smooth scrolling and touch scroll anchoring must not change baseline
    # position measurements. Measure document coordinates, not viewport offsets.
    page.evaluate("""async () => {window.scrollTo({top:0,left:0,behavior:"instant"});await new Promise(requestAnimationFrame);window.scrollTo({top:0,left:0,behavior:"instant"})}""")
    return page.evaluate("""() => {
      const box=selector=>{const e=document.querySelector(selector);if(!e||!e.getClientRects().length)return null;
        const r=e.getBoundingClientRect();return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,bottom:r.bottom+scrollY}};
      return {scrollY,width:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
        bodyHeight:document.documentElement.scrollHeight,viewportHeight:innerHeight,
        board:box('#bgs-control-deck'),firstSystem:box('[data-system-list] > [data-system]'),
        briefing:box('#daily-bgs-briefing'),alerts:box('#faction-alerts'),stations:box('[data-wolf-deck-stations]'),
        navMinimum:Math.min(...Array.from(document.querySelectorAll('.wolf-deck-primary>a')).map(e=>e.getBoundingClientRect().height)),
        favorite:box('[data-system-list] [data-favorite-toggle]')};
    }""")

def capture(s,out,label,full=False):
    g=geometry(s.page)
    s.page.screenshot(path=str(out/f"{label}.png"),animations="disabled",full_page=full)
    assert g["scrollWidth"]<=g["width"]+2,(label,g)
    return g

def verify_routes(browser,url,out):
    s=Scenario(browser,url,SIZES[2],touch=True);p=s.page;s.ready();s.pane("daily-bgs-briefing")
    assert not s.calls["/api/rewards/reconcile"],s.calls
    # Use the existing alert view and filter, not a replacement query.
    s.act('[data-view-faction-alert]');s.pane("bgs-control-deck")
    expect(p.locator('[data-active-board-view-label]')).to_contain_text("BUST")
    s.act('[data-clear-active-board-view]')
    s.act('[data-deck-filter="stale"]');s.pane("bgs-control-deck")
    expect(p.locator('[data-system-filter]')).to_have_value("stale")
    expect(p.locator('[data-system-list] > [data-system]')).to_have_count(1)
    s.act('[data-deck-filter="all"]')
    expect(p.locator('[data-system-list] > [data-system]')).to_have_count(3)
    s.act('[data-deck-group="command"]');s.pane("daily-bgs-briefing")
    row=p.locator(".wolf-briefing-row").filter(has_text="Synthetic Watch").first
    row.locator("summary").tap()
    row.locator('[data-deck-open-system]').tap();s.pane("bgs-control-deck")
    card=p.locator('[data-system-list] > [data-system="Synthetic Watch"]')
    expect(card).to_have_attribute("open","")
    expect(card.locator('[data-tactical-section="intelligence"].wolf-tactical-intelligence')).to_be_visible(timeout=10000)
    expect(card.locator('[data-submit-status]')).not_to_be_visible()
    p.screenshot(path=str(out/"ipad-expanded-system.png"),animations="disabled")
    card.locator('.wolf-tactical-nav [data-tactical-tab="status"]').tap()
    expect(card.locator('[data-submit-status]')).to_be_visible()
    # Opening Strategy does not save configuration or unload the system.
    s.go("strategy","system-defaults")
    field=p.locator('[data-system-default="targetMin"]');field.fill("27")
    s.go("network","control-room-health")
    s.go("strategy","system-defaults");expect(field).to_have_value("27")
    s.go("systems","bgs-control-deck");expect(card).to_have_attribute("open","")
    # All workspaces, including dynamically inserted modules, must be reachable.
    for group,panes in PANE_IDS.items():
        for pane in panes:
            s.go(group,pane)
            if pane=="reward-engine":
                expect(p.locator('[data-reward-ledger-admin]')).not_to_have_attribute("open","")
                expect(p.locator('[data-reward-ledger-admin] > summary')).to_be_visible()
                assert not s.calls["/api/rewards/reconcile"]
            else:
                section=p.locator(f'[data-wolf-deck-pane="{pane}"]')
                auto=section.locator(':scope > .container > details.wolf-deck-auto-panel')
                if auto.count():
                    expect(auto).to_have_attribute("open","")
                    expect(auto.locator(':scope > summary')).not_to_be_visible()
            if pane=="cycle-reports":
                expect(p.locator('[data-report-count]')).to_have_text("0 REPORTS")
            if pane=="bgs-sampled-archive":
                expect(p.locator('[data-bgs-archive]')).to_have_attribute("open","")
    # The safe default and a direct reward link must never open/execute ledger.
    s.go("rewards","reward-engine")
    p.screenshot(path=str(out/"ipad-reward-action.png"),animations="disabled")
    s.verify()
    s.act('[data-reward-ledger-admin] > summary')
    expect(p.locator('[data-reward-ledger-admin]')).to_have_attribute("open","")
    expect(p.locator('[data-reward-total-owed]')).to_contain_text("1,234,000")
    assert s.writes==[("POST","/api/rewards/reconcile")],s.writes
    s.go("orders","publish-queue")
    expect(p.locator('[data-reward-ledger-admin]')).not_to_have_attribute("open","")
    p.go_back();s.pane("reward-engine")
    expect(p.locator('[data-reward-ledger-admin]')).not_to_have_attribute("open","")
    p.go_forward();s.pane("publish-queue")
    s.verify([("POST","/api/rewards/reconcile")]);s.close()
    for suffix,key in [("#reward-engine","reward-engine"),("#colonization-jobs","colonization-jobs"),("#automation-rules","automation-rules")]:
        s=Scenario(browser,url,SIZES[1],suffix=suffix,touch=True);s.ready();s.pane(key);s.verify();s.close()
    for access in ["public","member","officer"]:
        s=Scenario(browser,url,SIZES[2],access=access,suffix="#reward-engine",touch=True)
        expect(s.page.locator("[data-wolf-gate]")).to_be_visible()
        expect(s.page.locator("[data-wolf-login]")).to_be_visible(timeout=10000)
        expect(s.page.locator("[data-wolf-private]")).not_to_be_visible()
        expect(s.page.locator("[data-wolf-deck-stations]")).not_to_be_visible()
        assert not s.calls["/api/rewards/reconcile"]
        s.verify();s.close()

def open_card(s,name="Synthetic Diaba"):
    card=s.page.locator(f'[data-system-list] > [data-system="{name}"]')
    if not card.get_attribute("open")=="":
        card.locator(":scope > summary .wolf-expand").tap() if s.touch else card.locator(":scope > summary .wolf-expand").click()
    expect(card).to_have_attribute("open","")
    expect(card.locator(".wolf-system-body")).to_be_attached()
    # Native modules mount lazily; use real readiness instead of a timing guess.
    expect(card.locator("[data-order-preview-section]")).to_be_attached(timeout=10000)
    expect(card.locator("[data-conflict-section]")).to_be_attached(timeout=10000)
    expect(card.locator("[data-faction-strategy-section]")).to_be_attached(timeout=10000)
    expect(card.locator("[data-slider-objectives-section]")).to_be_attached(timeout=10000)
    return card

def select_pane(s,card,key):
    tab=card.locator(f'.wolf-tactical-nav [data-tactical-tab="{key}"]')
    tab.tap() if s.touch else tab.click()
    expect(card).to_have_attribute("data-tactical-pane",key)
    expect(tab).to_have_attribute("aria-pressed","true")
    expect(card.locator('.wolf-tactical-nav [aria-pressed="true"]')).to_have_count(1)

def assert_system_pane(card,key):
    selectors={
        "intelligence":["[data-tactical-section=intelligence].wolf-tactical-intelligence","[data-goal-watch]"],
        "status":["[data-tactical-section=status]","[data-screenshot-import-section]"],
        "strategy":["[data-tactical-section=strategy]","[data-faction-strategy-section]","[data-slider-objectives-section]"],
        "automation":["[data-tactical-section=automation]"],
        "conflicts":["[data-conflict-section]"],
        "orders":["[data-order-preview-section]"],
        "history":["[data-tactical-section=history]"],
    }
    for pane,items in selectors.items():
        for selector in items:
            for node in card.locator(selector).all():
                if pane==key:expect(node).to_be_visible()
                else:expect(node).not_to_be_visible()
    for selector in ["[data-save-system]","[data-reset-system-defaults]"]:
        if key in ("strategy","automation"):expect(card.locator(selector)).to_be_visible()
        else:expect(card.locator(selector)).not_to_be_visible()
    if key=="status":expect(card.locator("[data-submit-status]")).to_be_visible()
    else:expect(card.locator("[data-submit-status]")).not_to_be_visible()

def system_geometry(card):
    return card.evaluate("""card=>{
      const box=e=>{const r=e.getBoundingClientRect();return {y:r.y,height:r.height,width:r.width,bottom:r.bottom}};
      const body=card.querySelector('.wolf-system-body');
      const nav=card.querySelector('.wolf-tactical-nav');
      const tables=[...card.querySelectorAll('.wolf-faction-table,.wolf-faction-strategy-table,.wolf-slider-table')]
        .filter(e=>e.getClientRects().length&&e.getBoundingClientRect().height>0)
        .map(e=>{const parent=e.closest('.wolf-table-scroll');return {table:e.className,width:parent.clientWidth,scrollWidth:parent.scrollWidth}});
      return {card:box(card),body:box(body),nav:nav?box(nav):null,navMinimum:nav?Math.min(...[...nav.querySelectorAll('button')].map(e=>e.getBoundingClientRect().height)):null,
        pageWidth:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,tables};
    }""")

def system_capture(p,card,out,label):
    card.evaluate("(el)=>el.scrollIntoView({block:'start',behavior:'instant'})")
    result=system_geometry(card)
    assert result["scrollWidth"]<=result["pageWidth"]+2,(label,result)
    p.screenshot(path=str(out/f"{label}.png"),animations="disabled")
    return result

def verify_tactical(browser,url,out,baseline):
    # Verify actual native form collection against exact prior renderer and
    # original write endpoint wrapper, using only approved intercepted fixtures.
    payloads=[]
    for mode in (["before","after"] if baseline else ["after"]):
        s=Scenario(browser,url,SIZES[2],touch=True,baseline=baseline if mode=="before" else None,allow_wolf_writes=True)
        p=s.page;s.ready();s.go("systems","bgs-control-deck");card=open_card(s)
        if mode=="before":
            system_capture(p,card,out,"before-expanded-system-820")
            if card.locator(".wolf-tactical-nav").count():select_pane(s,card,"status")
        else:
            assert_system_pane(card,"intelligence")
            expect(card.locator(".wolf-tactical-faction")).to_have_count(7)
            expect(card.locator(".wolf-tactical-faction.is-mongrel")).to_contain_text("52.00%")
            expect(card.locator(".wolf-tactical-faction.is-mongrel")).to_contain_text("Controller")
            expect(card.locator(".wolf-tactical-faction").filter(has_text="Synthetic partner faction")).to_contain_text("Pending: Civil Liberty")
            expect(card.locator("[data-screenshot-import-section]")).to_be_attached()
            # Every pane must be independently reachable; no tab navigation
            # may save, queue, or publish anything.
            for key in ["status","strategy","automation","conflicts","orders","intelligence"]:
                select_pane(s,card,key)
                system_capture(p,card,out,f"early-tactical-{key}-820")
                assert_system_pane(card,key)
            s.verify()
            card.locator('.wolf-tactical-shortcuts [data-tactical-tab="status"]').tap()
            expect(card).to_have_attribute("data-tactical-pane","status")
        card.locator('[data-status="notes"]').fill("Synthetic manual draft")
        card.locator('[data-faction-row]').first.locator('[data-faction="influence"]').fill("51.5")
        modern=bool(card.locator(".wolf-tactical-nav").count())
        if mode=="after":
            card.locator("[data-add-faction]").tap()
            expect(card.locator("[data-faction-row]")).to_have_count(8)
            card.locator("[data-faction-row]").last.locator("[data-remove-faction]").tap()
            expect(card.locator("[data-faction-row]")).to_have_count(7)
        if modern:select_pane(s,card,"strategy")
        card.locator('[data-setting="targetMin"]').fill("22.5")
        if modern:
            select_pane(s,card,"automation")
            card.locator('[data-setting="allowDailyOrders"]').check()
            select_pane(s,card,"strategy")
            expect(card.locator('[data-setting="targetMin"]')).to_have_value("22.5")
            select_pane(s,card,"intelligence")
            expect(card.locator(".wolf-tactical-faction.is-mongrel")).to_contain_text("52.00%")
            select_pane(s,card,"status")
            expect(card.locator('[data-status="notes"]')).to_have_value("Synthetic manual draft")
            expect(card.locator('[data-faction-row]').first.locator('[data-faction="influence"]')).to_have_value("51.5")
        else:
            card.locator('[data-setting="allowDailyOrders"]').check()
        card.locator("[data-submit-status]").tap()
        expect(card.locator("[data-status-message]")).to_contain_text("Status accepted")
        assert s.wolf_writes[0]["action"]=="submit-status" and "settings" not in s.wolf_writes[0]
        if modern:
            expect(card).to_have_attribute("data-tactical-pane","status")
            select_pane(s,card,"strategy")
        card.locator('[data-setting="targetMin"]').fill("23.5")
        if modern:select_pane(s,card,"automation")
        card.locator('[data-setting="allowDailyOrders"]').check()
        card.locator("[data-save-system]").tap()
        expect(card.locator("[data-settings-message]")).to_contain_text("System settings saved")
        assert s.wolf_writes[1]["action"]=="save-system" and "snapshot" not in s.wolf_writes[1]
        if modern:expect(card).to_have_attribute("data-tactical-pane","automation")
        s.verify([("PUT","/api/operations/wolf-bgs-write")]*2)
        payloads.append(s.wolf_writes);s.close()
    if len(payloads)==2:assert payloads[0]==payloads[1],payloads
    # Exercise the existing two-card warm/cache eviction contract. The same
    # detached body must return with its unsaved values and selected workspace.
    s=Scenario(browser,url,SIZES[2],touch=True);s.ready();s.go("systems","bgs-control-deck")
    card=open_card(s,"Synthetic Diaba");select_pane(s,card,"status")
    card.locator('[data-status="notes"]').fill("Parked draft")
    second=open_card(s,"Synthetic Port");third=open_card(s,"Synthetic Watch")
    expect(card).not_to_have_attribute("open","")
    expect(card).to_have_attribute("data-health-parked","true")
    expect(s.page.locator('[data-system-list] > [data-health-hydrated=true] > .wolf-system-body')).to_have_count(2)
    card=open_card(s,"Synthetic Diaba")
    expect(card).to_have_attribute("data-tactical-pane","status")
    expect(card.locator('[data-status="notes"]')).to_have_value("Parked draft")
    s.verify();s.close()


def verify_history(browser,url,out):
    s=Scenario(browser,url,SIZES[2],touch=True,archive_failures=1)
    p=s.page;s.ready();s.go("systems","bgs-control-deck")
    card=open_card(s);archive_path="/data/bgs-archived-history.json"
    expect(card.locator("[data-intel-verified-marker]")).to_be_visible()
    expect(card.locator(".wolf-intel-target-axis")).to_contain_text("Inside configured bounds")
    assert s.calls[archive_path]==0
    select_pane(s,card,"history");assert_system_pane(card,"history")
    expect(card.locator("[data-history-current]")).to_contain_text("52.00%")
    expect(card.locator("[data-history-session]")).to_contain_text("One qualifying observation")
    assert s.calls[archive_path]==0
    expect(card.locator("[data-history-session] [data-intel-single-sample]")).to_be_visible()
    expect(card.locator('[data-intel-plot="session"]')).to_have_count(0)
    card.locator("[data-load-system-archive]").tap()
    expect(card.locator("[data-history-archive-status]")).to_contain_text("unavailable")
    assert s.calls[archive_path]==1
    card.locator("[data-load-system-archive]").tap()
    expect(card.locator('[data-intel-plot="archive"] svg circle')).to_have_count(3)
    expect(card.locator("[data-history-archive] [data-intel-delta]")).to_have_text("+10.00 pp")
    assert s.calls[archive_path]==2
    card.locator(".wolf-intel-evidence summary").tap()
    expect(card.locator(".wolf-intel-evidence tbody")).to_contain_text("2026-11-01T00:00:00.000000")
    system_capture(p,card,out,"history-with-evidence-820")
    # Simulate real native GET data only; a newer report, then identical
    # retrieval, then same-time conflict. No simulated save is involved.
    row=s.data["systems"][0]
    row["influence"]=54;row["factions"][0]["influence"]=54;row["factions"][1]["influence"]=26
    row["activeSnapshotTime"]="2026-12-27T20:05:00Z"
    p.evaluate("()=>window.WolfBgsRefresh()")
    expect(card).to_have_attribute("data-tactical-pane","history")
    expect(card.locator('[data-intel-plot="session"] svg circle')).to_have_count(2)
    expect(card.locator("[data-history-session] [data-intel-delta]")).to_have_text("+2.00 pp")
    expect(card.locator("[data-history-archive] [data-intel-delta]")).to_have_text("+10.00 pp")
    p.evaluate("()=>window.WolfBgsRefresh()")
    expect(card.locator('[data-intel-plot="session"] svg circle')).to_have_count(2)
    row["influence"]=55;row["factions"][0]["influence"]=55;row["factions"][1]["influence"]=25
    p.evaluate("()=>window.WolfBgsRefresh()")
    expect(card.locator("[data-history-session]")).to_contain_text("Conflicting or older")
    expect(card.locator('[data-intel-plot="session"]')).to_have_count(0)
    row["activeSnapshotTime"]="2026-12-27T20:10:00Z"
    p.evaluate("()=>window.WolfBgsRefresh()")
    expect(card.locator("[data-history-session] [data-intel-single-sample]")).to_be_visible()
    expect(card.locator('[data-intel-plot="session"]')).to_have_count(0)
    row["activeSnapshotSource"]="manual"
    p.evaluate("()=>window.WolfBgsRefresh()")
    expect(card.locator("[data-history-session]")).to_contain_text("Manual or unverified source")
    expect(card.locator('[data-intel-plot="session"]')).to_have_count(0)
    stale=open_card(s,"Synthetic Watch")
    expect(stale.locator(".wolf-intel-target-axis")).to_contain_text("No verified position")
    expect(stale.locator("[data-intel-verified-marker]")).to_have_count(0)
    select_pane(s,stale,"history")
    expect(stale.locator("[data-history-archive-result]")).to_contain_text("No valid archived observations")
    assert s.calls[archive_path]==2
    s.go("systems","bgs-sampled-archive")
    expect(p.locator("[data-bgs-archive-chart] svg circle")).to_have_count(3)
    assert s.calls[archive_path]==2
    expect(p.locator("[data-bgs-archive-summary]")).to_contain_text("+10.00 pp")
    p.locator("[data-wi-end]").select_option(index=0)
    expect(p.locator("[data-bgs-archive-chart] svg circle")).to_have_count(1)
    expect(p.locator("[data-bgs-archive-summary]")).to_contain_text("no pair")
    s.act("[data-wi-all-dates]")
    expect(p.locator("[data-bgs-archive-chart] svg circle")).to_have_count(3)
    capture(s,out,"historical-intelligence-820",full=True)
    s.verify();s.close()


def verify_intelligence_file(browser,url,out):
    # Synthetic browser-only evidence. The independent native smoke builds
    # its packet from real closed SQLite schemas and the outcome builder.
    for size in [SIZES[0],SIZES[-1]]:
        s=Scenario(browser,url,size,touch=size[0]<1300,suffix="#bgs-sampled-archive")
        p=s.page;s.ready();s.pane("bgs-sampled-archive")
        expect(p.locator("[data-bgs-archive-chart] svg circle")).to_have_count(3)
        expect(p.locator("[data-wi-reporting]")).to_contain_text("unknown")
        capture(s,out,f"intelligence-archive-{size[0]}",full=True)
        packet=p.evaluate("""async () => {
          const D=window.WolfBgsIntelligenceData, from='2026-12-27T11:00:00.000000Z', to='2026-12-27T19:00:00.000000Z';
          const endpoint=(i,clock)=>({captureId:String(i).repeat(64),reportId:String(i+2).repeat(64),generatedAt:clock,receivedAt:clock,reportedClock:clock,clockBasis:'vault-faction-observation',status:'admitted',reasons:[]});
          const payload={version:1,systemId:'00000000-0000-4000-8000-000000000000',system:'Synthetic Diaba',systemAddress:'10000000000000000',grade:'qualified-observation-window',mode:'live',from,to,boundary:'event time (start, end]',
            endpoints:[endpoint(1,from),endpoint(2,to)],differences:[{faction:'Regiment of Imperial Mongrels',startInfluence:40,endInfluence:41.4,percentagePoints:1.4,startStates:['Boom'],endStates:['Boom']},{faction:'Synthetic Partner',startInfluence:60,endInfluence:58.6,percentagePoints:-1.4,startStates:[],endStates:[]}],
            activity:{groups:[{faction:'Regiment of Imperial Mongrels',kind:'mission-inf',unit:'pips',sourceGrade:'reconciled-source',status:'reported',components:2,amount:'8'},{faction:null,kind:'mission-inf',unit:'pips',sourceGrade:'scout-provisional',status:'historical-roster-review',components:1,amount:null}],withdrawnInWindowAllSystems:0,undatedRowsAllSystems:0,unlocatedComponentsAllSystems:1,coverage:'unverified',historicalRoster:'matching-endpoint-names-only-not-continuous-proof',noReportedWorkIsNotZeroActivity:true},
            uncertainty:['activity-coverage-unverified','no-causal-attribution'],tickConfirmed:false,calibrationEligible:false,automaticOrdersAuthorized:false};
          const outcome={...payload,previewHash:await D.hash(payload)};
          const base={phase:'active',gap:false,inFlight:false,lastContactAt:null,lastConfirmedAt:null,lastEventAt:null,lastDeliveryAt:null,lastFailureAt:null,lastFailureReason:null};
          const file={kind:'mongrel-bgs-intelligence-file',schemaVersion:1,scope:'operator-local-files-not-live',createdAt:'2026-12-27T20:00:00.000Z',measurements:{historyBytes:32768,activityBytes:65536},reporting:{capturedAt:'2026-12-27T20:00:00.000Z',directoryBytes:16384,slots:[{...base,slot:1,pendingBatches:0,pendingBytes:0,acknowledged:2,stagedThrough:2,drained:true,databaseBytes:32768},{...base,slot:2,pendingBatches:null,pendingBytes:null,acknowledged:null,stagedThrough:null,drained:null,databaseBytes:null}]},holds:[],outcomes:[outcome]};
          return {...file,packetHash:await D.hash(file)};
        }""")
        p.locator("[data-wi-file]").set_input_files({"name":"synthetic-evidence.json","mimeType":"application/json","buffer":json.dumps(packet,separators=(",",":")).encode()})
        expect(p.locator("[data-wi-outcome-result]")).to_be_visible()
        expect(p.locator("[data-wi-grade]")).to_have_text("Qualified observation window")
        expect(p.locator("[data-wi-outcome-metrics]")).to_contain_text("+1.40 pp")
        expect(p.locator("[data-wi-work]")).to_contain_text("8 pips")
        expect(p.locator("[data-wi-reporting]")).to_contain_text("Pending: 0 batches")
        expect(p.locator("[data-wi-reporting]")).to_contain_text("Pending: Not measured")
        p.locator("[data-wi-work-filter]").select_option("held")
        expect(p.locator("[data-wi-work]")).not_to_contain_text("8 pips")
        expect(p.locator("[data-wi-work]")).to_contain_text("historical roster review")
        p.locator("[data-wi-work-filter]").select_option("all")
        capture(s,out,f"intelligence-outcomes-{size[0]}",full=True)
        # Malformed file clears prior private results. No API write/upload.
        packet["measurements"]["historyBytes"]+=1
        p.locator("[data-wi-file]").set_input_files({"name":"damaged.json","mimeType":"application/json","buffer":json.dumps(packet).encode()})
        expect(p.locator("[data-wi-message]")).to_contain_text("File held")
        expect(p.locator("[data-wi-outcome-result]")).not_to_be_visible()
        expect(p.locator("[data-wi-reporting]")).not_to_contain_text("Slot 1")
        packet["measurements"]["historyBytes"]-=1
        p.locator("[data-wi-file]").set_input_files({"name":"synthetic-evidence.json","mimeType":"application/json","buffer":json.dumps(packet).encode()})
        expect(p.locator("[data-wi-outcome-result]")).to_be_visible()
        # Simulate existing page gate revocation, not a privileged login bypass.
        p.evaluate("document.querySelector('[data-wolf-private]').hidden=true")
        expect(p.locator("[data-wi-import]")).to_be_disabled()
        expect(p.locator("[data-wi-outcome-select] option")).to_have_count(0)
        expect(p.locator("[data-wi-reporting]")).not_to_contain_text("Slot 1")
        s.verify();s.close()
    print("Historical intelligence: archive dates, synthetic typed file, zero vs unknown, rejection, session clearing, desktop and phone width.")


def verify_assessment(browser,url,out):
    # Explicit request, detail freshness, filter/pagination, third workspace and zero new writes.
    for size in SIZES:
        s=Scenario(browser,url,size,touch=size[0]<1300,suffix="#strategic-assessment");p=s.page;s.ready();s.pane("strategic-assessment")
        expect(p.locator("[data-wa-run]")).to_be_enabled()
        assert s.assessment_views==[],s.assessment_views
        expect(p.locator("[data-wa-result]")).not_to_be_visible()
        s.act("[data-wa-run]")
        expect(p.locator("[data-wa-count]")).to_have_text("29 of 29 systems")
        expect(p.locator("[data-wa-rows] [data-wa-index]")).to_have_count(12)
        assert s.assessment_views==["summary"]
        s.act("[data-wa-next]");expect(p.locator("[data-wa-page]")).to_have_text("Page 2 / 3")
        s.act("[data-wa-filter=reference]");expect(p.locator("[data-wa-count]")).to_have_text("1 of 29 systems")
        s.act("[data-wa-filter=estimated]")
        expect(p.locator("[data-wa-count]")).to_have_text("1 of 29 systems")
        s.act("[data-wa-rows] [data-wa-index]")
        expect(p.locator("[data-wa-inspector]")).to_contain_text("5 mission INF pips · total for system, once")
        expect(p.locator("[data-wa-inspector]")).to_contain_text("Limited confidence")
        expect(p.locator("[data-wa-inspector]")).to_contain_text("not a faction observation")
        assert s.assessment_views==["summary"]
        s.act("[data-wa-filter=all]")
        p.locator("[data-wa-search]").fill("Synthetic Watch")
        expect(p.locator("[data-wa-rows] [data-wa-index]")).to_have_count(1)
        s.act("[data-wa-rows] [data-wa-index]")
        expect(p.locator("[data-wa-inspector]")).to_contain_text("Conflict-specific planner required")
        expect(p.locator("[data-wa-inspector]")).to_contain_text("Stale or outside configured work cycle")
        expect(p.locator("[data-wa-inspector]")).to_contain_text("not confirmed")
        assert s.assessment_views==["summary"]
        p.locator("[data-wa-search]").fill("Synthetic Diaba")
        s.act("[data-wa-rows] [data-wa-index]")
        s.act("[data-wa-detail]")
        expect(p.locator("[data-wa-full]")).to_contain_text("33 mission-inf-pips")
        expect(p.locator("[data-wa-filter=reference] b")).to_have_text("2")
        assert s.assessment_views==["summary","full"]
        p.locator("[data-wa-search]").fill("Synthetic Port")
        s.act("[data-wa-rows] [data-wa-index]")
        expect(p.locator("[data-wa-full]")).to_contain_text("33 mission-inf-pips")
        assert s.assessment_views==["summary","full"]
        p.locator("[data-wa-search]").fill("")
        p.locator("[data-wa-priority]").select_option("critical")
        expect(p.locator("[data-wa-count]")).to_have_text("1 of 29 systems")
        p.locator("[data-wa-priority]").select_option("all")
        p.locator("[data-wa-search]").fill("Synthetic <img")
        s.act("[data-wa-rows] [data-wa-index]")
        expect(p.locator("[data-wa-detail-heading]")).to_have_text("Synthetic <img src=x onerror=alert(1)>")
        assert not p.locator("[data-wa-result] img").count()
        p.locator("[data-wa-search]").fill("")
        s.act("[data-wa-filter=all]")
        p.locator("[data-wa-search]").fill("Synthetic Diaba")
        s.act("[data-wa-rows] [data-wa-index]")
        p.locator("[data-wa-search]").fill("")
        # Capture the active assessment (including watchlist and reference)
        # at all four viewports. No programmatic scroll hides overlap at the actual inspector.
        p.locator("[data-wa-detail-heading]").scroll_into_view_if_needed()
        p.screenshot(path=str(out/f"assessment-{size[0]}.png"),animations="disabled",full_page=True)
        g=geometry(p);assert g["scrollWidth"]<=g["width"]+2,g
        minimum=p.locator("#strategic-assessment button:visible, #strategic-assessment select:visible, #strategic-assessment input:visible").evaluate_all("(els)=>Math.min(...els.map(e=>e.getBoundingClientRect().height))")
        assert minimum>=44,(size,minimum)
        # Navigation does not fetch again, including native refresh and back/forward.
        if size==SIZES[2]:
            s.act("[data-wa-compare]")
            expect(p.locator("[data-wa-comparison]")).to_contain_text("No completed manual preview")
            s.act("[data-wa-open]");s.pane("bgs-control-deck")
            card=p.locator('[data-system-list] > [data-system="Synthetic Diaba"]')
            expect(card).to_have_attribute("open","")
            card.locator('.wolf-tactical-nav [data-tactical-tab="orders"]').tap()
            expect(card.locator(".wolf-order-preview-head")).to_be_visible(timeout=10000)
            s.go("command","strategic-assessment")
            s.act("[data-wa-compare]")
            expect(p.locator("[data-wa-comparison]")).to_contain_text("Displayed manual preview")
            expect(p.locator("[data-wa-comparison]")).to_contain_text("not copied" if card.locator(".wolf-order-task").count() else "Manual preview")
            assert s.assessment_views==["summary","full"]
            p.evaluate("window.WolfBgsRefresh()")
            expect(p.locator("[data-wa-status]")).to_contain_text("changed after this assessment")
            s.assessment_responses.append((503,{"ok":False}))
            s.act("[data-wa-run]");expect(p.locator("[data-wa-status]")).to_contain_text("Previous assessment retained")
            expect(p.locator("[data-wa-result]")).to_be_visible()
            s.assessment_responses.append((200,{"ok":True,"publishable":True}))
            s.act("[data-wa-run]");expect(p.locator("[data-wa-status]")).to_contain_text("Previous assessment retained")
            s.assessment_responses.append((403,{"ok":False}))
            s.act("[data-wa-run]");expect(p.locator("[data-wa-result]")).not_to_be_visible()
            expect(p.locator("[data-wa-status]")).to_contain_text("Site-admin authorization")
            expect(p.locator("[data-wa-run]")).to_be_disabled()
            assert not p.locator("[data-wa-result]").inner_text().strip().startswith("Synthetic")
        else:
            s.go("command","daily-bgs-briefing");s.go("command","strategic-assessment")
            assert s.assessment_views==["summary","full"]
        s.verify();s.close()
    for access in ["public","member","officer"]:
        s=Scenario(browser,url,SIZES[2],access=access,suffix="#strategic-assessment",touch=True)
        expect(s.page.locator("[data-wolf-login]")).to_be_visible(timeout=10000)
        expect(s.page.locator("#strategic-assessment")).not_to_be_visible()
        assert not s.assessment_views
        s.verify();s.close()
    print("Strategic Assessment: explicit summary/full requests, 29 systems and pagination, search/status/priority, coherent replacement snapshot, escaped text, touch sizes, no writes, access loss and failure handling.")

def verify_command_visibility(browser,url,out):
    # New badges reflect the same loaded alert count, not health, predictions,
    # or polling. Briefing actions and keyboard focus work without running an
    # assessment or carrying out any operation.
    for size in [(1440,900),(390,844),(320,740)]:
        s=Scenario(browser,url,size,touch=size[0]<1300,allow_wolf_writes=True,suffix="#publish-queue")
        p=s.page;s.ready();s.pane("publish-queue")
        badge=p.locator('[data-deck-group="command"] [data-wolf-nav-alert-count]')
        secondary=p.locator('[data-deck-subnav="command"] [data-wolf-nav-alert-count]')
        expect(badge).to_be_visible()
        expect(badge).to_have_text("1 new alert")
        expect(secondary).not_to_be_visible()
        s.act('[data-deck-group="command"]')
        s.pane("daily-bgs-briefing")
        expect(secondary).to_have_text("1 new alert")
        expect(secondary).to_be_visible()
        briefing=p.locator("#daily-bgs-briefing")
        assert briefing.locator(".wolf-briefing-actions").evaluate("(e)=>e.offsetTop") < briefing.locator("[data-bgs-briefing-lead]").evaluate("(e)=>e.offsetTop")
        shortcut=briefing.locator(".wolf-briefing-assessment-link")
        shortcut.focus()
        shortcut.press("Enter")
        s.pane("strategic-assessment")
        expect(p.locator("#wolf-assessment-title")).to_be_focused()
        expect(p.locator("[data-wa-run]")).to_be_enabled()
        expect(p.locator("[data-wa-result]")).not_to_be_visible()
        assert s.assessment_views==[],s.assessment_views
        expect(badge).to_have_text("1 new alert")
        p.go_back();s.pane("daily-bgs-briefing")
        p.go_forward();s.pane("strategic-assessment")
        s.go("systems","bgs-control-deck")
        assert len(s.writes)==0
        expect(badge).to_have_text("1 new alert")
        # Explicit existing refresh only: prove metadata count and actual
        # conflict score are mirrored on an already-authorized board.
        s.data["systems"][1]["conflict"]=True
        s.data["systems"][1]["conflictScore"]={"faction":MONGREL,"opponentFaction":"Synthetic opposition","factionWonDays":2,"opponentWonDays":1,"updatedAt":"2026-12-27T20:00:00Z"}
        s.data["alerts"].append({"system":"Synthetic Port","family":"conflict","phase":"active","detail":"War","firstSeenAt":"2026-12-27T20:00:00Z"})
        s.data.pop("alertMeta")
        p.evaluate("window.WolfBgsRefresh()")
        expect(badge).to_have_text("2 new alerts")
        card=p.locator('[data-system-list] > [data-system="Synthetic Watch"]')
        summary=card.locator(":scope > summary")
        expect(summary.locator(".wolf-summary-state")).to_contain_text("Bust")
        expect(summary.locator(".wolf-summary-priority")).to_contain_text("High")
        expect(summary.locator(".wolf-conflict-score-stat b")).to_have_text("2–1")
        for field in [".wolf-summary-state",".wolf-summary-priority",".wolf-conflict-score-stat",".wolf-freshness-stat",".wolf-status-pill"]:
            expect(summary.locator(field)).to_be_visible()
        expect(card).not_to_have_attribute("open","")
        if size[0]<=720:
            card.scroll_into_view_if_needed()
            assert summary.evaluate("""e=>{
              const r=e.getBoundingClientRect();
              return [...e.querySelectorAll('.wolf-system-stat,.wolf-status-pill')].filter(n=>n.getClientRects().length).every(n=>{
                const b=n.getBoundingClientRect();return b.left>=r.left-1&&b.right<=r.right+1&&b.bottom<=r.bottom+1;
              });
            }""")
        capture(s,out,f"glance-board-{size[0]}",full=True)
        s.go("command","faction-alerts")
        expect(secondary).to_have_text("2 new alerts")
        expect(p.locator("[data-alert-ack-state]")).to_have_text("ACKNOWLEDGE")
        s.verify()
        if size[0]==1440:
            s.act("[data-alert-ack-button]")
            expect(badge).not_to_be_visible()
            expect(secondary).not_to_be_visible()
            expect(p.locator("[data-faction-alert-count]")).to_have_text("2")
            expect(p.locator("[data-alert-ack-substate]")).to_have_text("ALERTS RETAINED FOR REVIEW")
            expect(p.locator(".wolf-faction-alert.is-reviewed")).to_have_count(2)
            s.act('[data-remove-faction-alert][data-alert-system="Synthetic Port"]')
            expect(p.locator("[data-faction-alert-count]")).to_have_text("1")
            expect(badge).not_to_be_visible()
            assert [body["action"] for body in s.wolf_writes]==["ack-alerts","remove-alert"]
            s.verify([("PUT","/api/operations/wolf-bgs-write")]*2)
        else:
            s.verify()
        s.close()
    for access in ["public","member","officer"]:
        s=Scenario(browser,url,(390,844),access=access,suffix="#faction-alerts",touch=True)
        expect(s.page.locator("[data-wolf-login]")).to_be_visible(timeout=10000)
        expect(s.page.locator('[data-deck-group="command"] [data-wolf-nav-alert-count]')).not_to_be_visible()
        assert s.assessment_views==[]
        s.verify();s.close()
    print("Command glance: alert navigation and explicit acknowledgment/removal, briefing keyboard handoff, narrow-screen state and priority, actual score, access and history.")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--base-revision",default="")
    parser.add_argument("--output",type=Path,default=ROOT/"wolf-command-deck-preview")
    parser.add_argument("--chromium-executable",default="")
    parser.add_argument("--assessment-only",action="store_true")
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    baseline={url:subprocess.check_output(["git","show",f"{args.base_revision}:{path}"],cwd=ROOT)
              for url,path in BASE_FILES.items()} if args.base_revision else {}
    results=[]
    with server() as url,sync_playwright() as pw:
        browser=pw.chromium.launch(**({"executable_path":args.chromium_executable} if args.chromium_executable else {}))
        verify_assessment(browser,url,args.output)
        if args.assessment_only:
            browser.close();return
        verify_command_visibility(browser,url,args.output)
        verify_routes(browser,url,args.output)
        verify_tactical(browser,url,args.output,baseline)
        verify_history(browser,url,args.output)
        verify_intelligence_file(browser,url,args.output)
        for size in SIZES:
            item={"size":size}
            touch=size[0]<1300
            if baseline:
                s=Scenario(browser,url,size,baseline=baseline,touch=touch);s.ready()
                s.pane("daily-bgs-briefing")
                s.page.screenshot(path=str(args.output/f"before-command-{size[0]}.png"),animations="disabled")
                s.go("systems","bgs-control-deck")
                item["before"]=capture(s,args.output,f"before-{size[0]}")
                old_card=open_card(s)
                item["beforeExpanded"]=system_capture(s.page,old_card,args.output,f"before-expanded-{size[0]}")
                s.verify();s.close()
            s=Scenario(browser,url,size,touch=touch);s.ready();s.pane("daily-bgs-briefing")
            item["command"]=capture(s,args.output,f"command-{size[0]}")
            assert item["command"]["navMinimum"]>=44,item
            s.go("systems","bgs-control-deck")
            item["systems"]=capture(s,args.output,f"systems-{size[0]}")
            assert item["systems"]["favorite"]["width"]>=44 and item["systems"]["favorite"]["height"]>=44,item
            if baseline:assert item["systems"]["board"]["y"]<=item["before"]["board"]["y"]+3,item
            if size[0]>=820:assert item["systems"]["firstSystem"]["y"]<size[1],item
            card=open_card(s)
            item["intelligence"]=system_capture(s.page,card,args.output,f"intelligence-{size[0]}")
            assert item["intelligence"]["navMinimum"]>=44,item
            if baseline:assert item["intelligence"]["card"]["height"]<=item["beforeExpanded"]["card"]["height"]+220,item
            for key in ["status","strategy","automation","conflicts","orders","history"]:
                select_pane(s,card,key)
                if key=="history":
                    card.locator("[data-load-system-archive]").tap() if touch else card.locator("[data-load-system-archive]").click()
                    expect(card.locator('[data-intel-plot="archive"] svg circle')).to_have_count(3)
                item[key]=system_capture(s.page,card,args.output,f"tactical-{key}-{size[0]}")
                assert_system_pane(card,key)
                if key in ("status","strategy"):
                    assert item[key]["tables"],(key,item)
                    assert all(t["scrollWidth"]<=t["width"]+2 for t in item[key]["tables"]),(key,item)
            s.verify();s.close();results.append(item)
        browser.close()
    (args.output/"geometry.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print(json.dumps(results,indent=2))
    print("Wolf command deck qualification passed: all 22 panes, dynamic panels, staff gate, touch navigation, existing filters/open-system events, unsaved strategy fields, history, explicit reconcile only, four viewport layouts; seven tactical workspaces; independent current/session/archived evidence, retry/cache and verified target bounds, native write-payload equivalence, two-card cache, no wide editable table overflow.")
if __name__=="__main__":main()
