"""Real Chromium member portal qualification using synthetic, local-only API data."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlparse, parse_qs
import argparse
import json
import subprocess

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
SIZES = [(1366, 900), (1024, 768), (820, 1180), (390, 844)]
FEEDS = {
    "orders":"/api/operations/orders", "projects":"/api/projects", "carriers":"/api/carriers",
    "trades":"/api/trades", "bounties":"/api/bounties", "rewards":"/api/rewards/status",
    "onboarding":"/api/member/onboarding", "frontier":"/api/frontier/status",
    "colonization":"/api/colonization-jobs", "wing":"/api/member/wing-mining-missions",
}

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args): pass

@contextmanager
def server():
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler,directory=str(ROOT))) as http:
        thread=Thread(target=http.serve_forever,daemon=True)
        thread.start()
        try: yield f"http://127.0.0.1:{http.server_port}"
        finally: http.shutdown();thread.join()

def fixtures(access="member", onboarding=False):
    viewer={"access":access,"displayName":"Synthetic CMDR"}
    return {
        FEEDS["orders"]:{"ok":True,"configured":True,"viewer":viewer,"briefing":"Support the current operations.",
            "orders":[{"priority":"High","system":"Synthetic System","task":"Synthetic Daily Order","status":"active"}]},
        FEEDS["projects"]:{"ok":True,"viewer":viewer,"items":[{"official":True,"kind":"project","category":"Expedition",
            "title":"Synthetic expedition","system":"Synthetic System","status":"active","progress":30}]},
        FEEDS["carriers"]:{"ok":True,"viewer":viewer,"posts":[
            {"status":"loading","priority":"urgent","carrierName":"Synthetic carrier","carrierCallsign":"SYN-001",
             "destination":"Synthetic Destination","activityType":"loading","commodity":"Steel","remainingQuantity":3000,"targetQuantity":4000,
             "updatedAt":"2026-12-27T14:00:00Z"},
            {"status":"planned","carrierName":"Unknown carrier","activityType":"refuel_tritium","remainingQuantity":0,"commodity":"Tritium"},
            {"status":"planned","carrierName":"Movement only","activityType":"relocation"},
            {"status":"complete","carrierName":"Archived carrier","activityType":"loading","remainingQuantity":400}]},
        FEEDS["trades"]:{"ok":True,"configured":True,"viewer":viewer,"routes":[
            {"status":"active","category":"squad","official":True,"title":"Strategic Steel","commodity":"Steel",
             "originSystem":"Synthetic Source","destinationSystem":"Synthetic Destination","padSize":"large","updatedAt":"2026-12-27T14:00:00Z"},
            *[{"status":"active","category":"squad","title":f"Supply route {i}","commodity":"Steel","padSize":"medium"} for i in range(5)],
            {"status":"active","category":"credits","profitPerTon":10000,"destinationSystem":"Synthetic Destination","title":"Synthetic trade"},
            {"status":"expired","category":"squad","title":"Expired trade"}]},
        FEEDS["colonization"]:{"ok":True,"viewer":viewer,"jobs":[
            {"status":"active","title":"Construction Steel","system":"Synthetic Destination","commodity":"Steel",
             "scope":"system","targetTons":5000,"squadTons":2000,"fundingMode":"none","updatedAt":"2026-12-27T14:00:00Z"},
            {"status":"active","title":"Open construction","targetTons":0,"squadTons":400,"fundingMode":"squad","fundingApprovalStatus":"pending"},
            {"status":"active","title":"Met construction","targetTons":500,"squadTons":500},
            {"status":"paused","title":"Paused construction","targetTons":4000,"squadTons":500},
            {"status":"completed","title":"Archived construction","targetTons":4000,"squadTons":4000}]},
        FEEDS["wing"]:{"ok":True,"state":"loaded","snapshotUpdatedAt":"2026-12-28T00:00:00Z","missions":[
            {"missionId":801,"name":"Scout wing gold","commodity":"gold","commodityName":"Gold","count":2000,"delivered":500,
             "destinationSystem":"Diaba","destinationStation":"Synthetic Depot","updatedAt":"2026-12-28T00:00:00Z"},
            {"missionId":802,"name":"Scout wing silver","commodity":"silver","commodityName":"Silver","count":800,"delivered":0,
             "destinationSystem":"Diaba","updatedAt":"2026-12-28T00:00:00Z"}]},
        FEEDS["bounties"]:{"ok":True,"viewer":viewer,"bounties":[{"status":"active","target":"Synthetic target",
            "reward":"2,000,000 Cr","system":"Synthetic System"}]},
        FEEDS["rewards"]:{"ok":True,"viewer":viewer,"summary":{"unsettledCredits":2500000,"paidCredits":1000000},
            "entries":[{"status":"owed","amountCredits":2500000,"reason":"Synthetic order reward","createdAt":"2026-12-27T14:00:00Z"}]},
        FEEDS["onboarding"]:{"ok":True,"eligible":onboarding,"tasks":{"inGameConfirmed":False,"profileCreated":True,
            "reviewedTasking":False},"complete":False},
        FEEDS["frontier"]:{"ok":True,"configured":True,"connected":True,
            "account":{"commander":"Synthetic CMDR","lastSyncAt":"2026-12-27T14:00:00Z"},
            "targetSystems":["Synthetic System"],"claimTrackingEnabled":True,"summary":{"missionInf":3,"bounties":100000},
            "recentEvents":[],"verifiedOrders":[],"cooldown":{"ready":True,"remainingSeconds":0,"nextSyncAt":None}},
    }

def base_files(ref):
    if not ref: return {}
    files={url:subprocess.check_output(["git","show",f"{ref}:{path}"],cwd=ROOT)
            for url,path in [("/member/","member/index.html"),("/js/auth-ui.js","js/auth-ui.js"),
                             ("/js/member-dashboard.js","js/member-dashboard.js"),("/css/member-portal.css","css/member-portal.css")]}
    for path in ("js/logistics-command-center.js","js/wing-mining-planner.js"):
        if subprocess.run(["git","cat-file","-e",f"{ref}:{path}"],cwd=ROOT,capture_output=True).returncode==0:
            files["/"+path]=subprocess.check_output(["git","show",f"{ref}:{path}"],cwd=ROOT)
    return files

class Scenario:
    def __init__(self,browser,url,size,*,access="member",baseline=None,modes=None,callback=False,onboarding=False,clock=False,timezone_id=None):
        self.context=browser.new_context(viewport={"width":size[0],"height":size[1]},reduced_motion="reduce",timezone_id=timezone_id)
        self.page=self.context.new_page()
        self.calls=Counter();self.methods=[];self.held={};self.errors=[];self.access=access
        self.modes=dict(modes or {});self.data=fixtures(access,onboarding);self.callback=callback
        self.page.on("pageerror",lambda error:self.errors.append(str(error)))
        self.context.on("page",lambda page:page.on("pageerror",lambda error:self.errors.append(str(error))))
        if clock:self.page.clock.install()
        origin=urlparse(url).netloc
        def handle(route):
            parsed=urlparse(route.request.url);path=parsed.path
            if parsed.netloc!=origin:route.abort();return
            if baseline and path in baseline:
                route.fulfill(body=baseline[path],content_type="text/html; charset=utf-8" if path in ("/member/","/trading/","/trading/index.html","/operations/","/operations/index.html","/carriers/","/carriers/index.html") else "text/css; charset=utf-8" if path.endswith(".css") else "text/javascript; charset=utf-8");return
            if not path.startswith("/api/"):route.continue_();return
            self.calls[path]+=1;self.methods.append((route.request.method,path))
            if route.request.method!="GET":
                route.fulfill(status=405,json={"ok":False,"error":"fixture_read_only"});return
            if path=="/api/auth/session":
                authenticated=self.access!="public" and not (callback and self.calls[path]<=2)
                session={"authenticated":authenticated,"access":self.access if authenticated else "public",
                         "accessLabel":self.access.replace("_"," ").title(),"displayName":"Synthetic CMDR",
                         "userId":"synthetic-id","membershipVerified":authenticated}
                route.fulfill(json=session);return
            if path in self.data:
                mode=self.modes.get(path)
                if mode=="hold":self.held[path]=route;return
                if mode=="abort":route.abort("failed");return
                if mode=="http":route.fulfill(status=503,json={"ok":False,"error":"fixture_unavailable"});return
                if mode=="denied":route.fulfill(status=403,json={"ok":False,"error":"member_access_required"});return
                if mode=="invalid":route.fulfill(body="not json",content_type="application/json");return
                if mode=="unconfigured":
                    route.fulfill(json={"ok":True,"configured":False,"viewer":None,"routes":[]});return
                data=self.data[path]
                route.fulfill(json=data(route.request) if callable(data) else data);return
            if path=="/api/assistant":route.fulfill(json={"ok":True});return
            route.fulfill(status=404,json={"ok":False,"error":"not_in_fixture"})
        # Context routing also catches the very first request in new-tab handoffs.
        self.context.route("**/*",handle)
        suffix="?login=success#member-connections" if callback else ""
        self.page.goto(url+"/member/"+suffix,wait_until="domcontentloaded")
    def release(self,path):
        self.modes.pop(path,None)
        self.held.pop(path).fulfill(json=self.data[path])
    def valid(self):
        assert not self.errors,self.errors
        assert all(method=="GET" for method,_ in self.methods),self.methods
    def close(self):self.context.close()

def visible(page,selector):return page.locator(selector).is_visible()

def state(page,key,value):
    expect(page.locator(f'[data-dashboard-feed="{key}"]')).to_have_attribute("data-feed-state",value,timeout=5000)

def settled(s):
    expect(s.page.locator('[data-auth-profile]')).to_be_visible()
    for key in ("orders","projects","carriers","trades","bounties","rewards","frontier"):state(s.page,key,"ready")
    expect(s.page.locator('[data-dashboard-orders-preview]')).to_contain_text("Synthetic Daily Order")
    expect(s.page.locator('[data-dashboard-rewards-badge]')).to_contain_text("2,500,000")
    expect(s.page.locator('[data-frontier-card-badge]')).to_have_text("Connected")


def show_workspace(p,view):
    nav=p.locator(f'.member-workspace-nav [data-portal-nav="{view}"]')
    if p.locator('[data-auth-profile]').get_attribute("data-portal-active")!=view:
        nav.click()
    expect(p.locator('[data-auth-profile]')).to_have_attribute("data-portal-active",view)
    expect(p.locator(f'[data-portal-view="{view}"]')).to_be_visible()

def show_logistics(p,pane="boards"):
    show_workspace(p,"logistics")
    dashboard=p.locator('[data-auth-profile]')
    if dashboard.get_attribute("data-logistics-active")!=pane:
        p.locator(f'[data-logistics-workflow] [data-logistics-nav="{pane}"]').click()
    expect(dashboard).to_have_attribute("data-logistics-active",pane)
    expect(p.locator(f'[data-logistics-pane="{pane}"]')).to_be_visible()

def geometry(page):
    page.evaluate("window.scrollTo(0,0)")
    return page.evaluate("""() => {
        const box=id=>{const e=document.getElementById(id);if(!e||!e.getClientRects().length)return null;
          const r=e.getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height,bottom:r.bottom};};
        return {width:document.documentElement.clientWidth,scrollWidth:document.documentElement.scrollWidth,
          viewportHeight:innerHeight,bodyHeight:document.documentElement.scrollHeight,dailyOrders:box('daily-orders'),
          rewards:box('member-rewards'),pathway:box('my-pathway'),connections:box('mongrel-scout'),
          logistics:box('logistics-command-center'),officer:box('member-officer-tools'),nav:document.querySelector('.member-workspace-nav')?.getBoundingClientRect().bottom??null};
    }""")

def capture(s,out,label):
    g=geometry(s.page)
    s.page.screenshot(path=str(out/f"{label}.png"),full_page=True,animations="disabled")
    s.page.screenshot(path=str(out/f"{label}-viewport.png"),animations="disabled")
    return g

def verify_baseline(browser,url,baseline):
    s=Scenario(browser,url,SIZES[0],baseline=baseline,modes={FEEDS["carriers"]:"hold"})
    p=s.page
    expect(p.locator("[data-auth-profile]")).to_be_visible()
    expect(p.locator("[data-dashboard-orders-count]")).to_have_text("Checking…")
    # Wait for the actual held request and other successful responses before
    # taking the result. Baseline only renders after the carrier finishes.
    for _ in range(100):
        if FEEDS["carriers"] in s.held and all(s.calls[FEEDS[k]] for k in ("orders","projects","rewards")):break
        p.wait_for_timeout(25)
    assert FEEDS["carriers"] in s.held,s.calls
    expect(p.locator("[data-dashboard-orders-count]")).to_have_text("Checking…")
    stalled=p.locator("[data-dashboard-orders-preview]").inner_text()==""
    s.release(FEEDS["carriers"])
    expect(p.locator("[data-dashboard-orders-preview]")).to_contain_text("Synthetic Daily Order")
    s.valid();s.close()
    s=Scenario(browser,url,SIZES[0],baseline=baseline,modes={FEEDS["projects"]:"abort"})
    expect(s.page.locator("[data-dashboard-orders-count]")).to_have_text("Unavailable")
    s.valid();s.close()
    return {"blockedByCarrier":stalled,"ordersUnavailableAfterProjectFailure":True}

def verify_independence(browser,url):
    s=Scenario(browser,url,SIZES[0],modes={FEEDS["projects"]:"abort",FEEDS["carriers"]:"hold",
        FEEDS["rewards"]:"http",FEEDS["bounties"]:"invalid",FEEDS["trades"]:"unconfigured"})
    p=s.page
    for key in ("orders","frontier"):state(p,key,"ready")
    for key in ("projects","rewards","bounties","trades"):state(p,key,"error")
    state(p,"carriers","loading")
    expect(p.locator("[data-dashboard-orders-preview]")).to_contain_text("Synthetic Daily Order")
    expect(p.locator("[data-dashboard-rewards-badge]")).to_have_text("Unavailable")
    assert p.locator("[data-dashboard-rewards-preview]").inner_text()==""
    for key in ("projects","rewards","bounties","trades"):
        if key=="trades":show_logistics(p)
        before=s.calls.copy();s.modes.pop(FEEDS[key],None)
        p.locator(f'[data-feed-retry="{key}"]').click()
        state(p,key,"ready")
        assert s.calls[FEEDS[key]]==before[FEEDS[key]]+1
        assert all(s.calls[path]==before[path] for path in FEEDS.values() if path!=FEEDS[key])
    s.release(FEEDS["carriers"]);settled(s)
    assert s.calls[FEEDS["orders"]]==1
    s.valid();s.close()

def verify_logistics(browser,url,size,out):
    s=Scenario(browser,url,size,modes={FEEDS["colonization"]:"hold"})
    p=s.page;settled(s);state(p,"colonization","idle");show_logistics(p)
    assert s.calls[FEEDS["colonization"]]==0,s.calls
    section=p.locator("#logistics-command-center")
    carrier=p.locator("#carrier-coordination");trade=p.locator("#traders-outpost");colony=p.locator("#logistics-colonization")
    workflow=section.locator("[data-logistics-workflow]")
    expect(workflow).to_be_visible()
    expect(p.locator(".member-workspace-nav").get_by_text("Overview",exact=True)).to_have_count(1)
    for target in ("#logistics-colonization","#carrier-coordination","#traders-outpost","#wing-mining-planner","#multi-commodity-operation","#carrier-staging","#crew-workload-planner"):
        expect(workflow.locator(f'a[href="{target}"]')).to_have_count(1)
    expect(workflow.locator('a[href="../trading/#commodity-search"]')).to_have_attribute("target","_blank")
    for board in (carrier,trade,colony):
        expect(board.locator(".logistics-lane-actions a")).to_have_attribute("target","_blank")
        expect(board.locator(".logistics-lane-actions a")).to_have_attribute("rel","noopener")
    before_nav=s.calls.copy()
    workflow.locator('a[href="#multi-commodity-operation"]').click()
    op=p.locator("#multi-commodity-operation")
    expect(op).to_have_attribute("open","")
    op.locator(".logistics-panel-links a[href='#logistics-command-center']").click()
    assert p.evaluate("location.hash")=="#logistics-command-center"
    assert s.calls==before_nav
    expect(op).not_to_be_visible()
    expect(op).to_have_attribute("open","")
    assert workflow.evaluate("(e)=>e.scrollWidth<=e.clientWidth+2")
    workflow.screenshot(path=str(out/f"logistics-workflow-{size[0]}.png"),animations="disabled")
    expect(carrier).to_contain_text("Synthetic carrier")
    expect(carrier).to_contain_text("Urgent")
    expect(carrier).not_to_contain_text("Archived carrier")
    expect(carrier).to_contain_text("Remaining cargo not confirmed")
    expect(trade).to_contain_text("Strategic Steel")
    expect(trade).not_to_contain_text("Synthetic trade")
    expect(trade).not_to_contain_text("Expired trade")
    expect(trade.locator("[data-logistics-list] > div")).to_have_count(4)
    trade.locator("[data-logistics-more]").click()
    expect(trade.locator("[data-logistics-list] > div")).to_have_count(6)
    expect(trade.locator("[data-logistics-more]")).to_be_hidden()
    before=s.calls.copy()
    section.locator("[data-hauling-capacity]").fill("1234")
    expect(carrier.locator("[data-hauling-result]").first).to_contain_text("532 t")
    section.locator("[data-logistics-credit]").check()
    section.locator("[data-logistics-search]").fill("Synthetic Destination")
    expect(carrier).to_contain_text("Synthetic carrier")
    expect(trade).to_contain_text("Strategic Steel")
    expect(trade).to_contain_text("Synthetic trade")
    expect(carrier).not_to_contain_text("Unknown carrier")
    assert all(s.calls[path]==before[path] for path in FEEDS.values()),s.calls
    section.locator("[data-logistics-search]").fill("")
    colony.locator('[data-feed-retry="colonization"]').click()
    state(p,"colonization","loading")
    state(p,"carriers","ready");state(p,"trades","ready")
    for _ in range(100):
        if FEEDS["colonization"] in s.held:break
        p.wait_for_timeout(25)
    assert s.calls[FEEDS["colonization"]]==1 and FEEDS["colonization"] in s.held,s.calls
    s.release(FEEDS["colonization"]);state(p,"colonization","ready")
    expect(colony).to_contain_text("Construction Steel")
    expect(colony).to_contain_text("532 t")
    expect(colony).to_contain_text("Open-ended job")
    expect(colony).to_contain_text("Squad funding pending")
    expect(colony).to_contain_text("Posted target met")
    expect(colony).not_to_contain_text("Paused construction")
    expect(colony).not_to_contain_text("Archived construction")
    expect(colony.locator("[data-logistics-checked]")).to_contain_text("Board checked")
    assert colony.locator("[data-logistics-checked]").get_attribute("title")
    # Refresh replaces old data, never leaves a failed job looking actionable.
    before=s.calls.copy();s.modes[FEEDS["colonization"]]="http"
    colony.locator('[data-feed-retry="colonization"]').click()
    state(p,"colonization","error")
    expect(colony.locator("[data-logistics-list]")).to_be_empty()
    expect(colony.locator("[data-logistics-badge]")).to_have_text("Unavailable")
    state(p,"carriers","ready");state(p,"trades","ready")
    assert s.calls[FEEDS["colonization"]]==before[FEEDS["colonization"]]+1
    assert all(s.calls[path]==before[path] for path in FEEDS.values() if path!=FEEDS["colonization"])
    s.modes.pop(FEEDS["colonization"],None)
    colony.locator('[data-feed-retry="colonization"]').click();state(p,"colonization","ready")
    before=s.calls.copy()
    section.locator("[data-logistics-search]").fill("Construction Steel")
    expect(colony.locator("[data-logistics-list] > div")).to_have_count(1)
    expect(carrier.locator("[data-logistics-list] > div")).to_have_count(0)
    expect(trade.locator("[data-logistics-list] > div")).to_have_count(0)
    assert all(s.calls[path]==before[path] for path in FEEDS.values())
    section.locator("[data-logistics-search]").fill("")
    expect(colony.locator("[data-logistics-list] > div")).to_have_count(3)
    assert section.evaluate("(e)=>e.scrollWidth<=e.clientWidth+2")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
    section.screenshot(path=str(out/f"logistics-loaded-{size[0]}.png"),animations="disabled")
    # The preference is shared browser-local data; a reload still does not fetch construction.
    p.reload(wait_until="domcontentloaded");settled(s);state(p,"colonization","idle")
    expect(section.locator("[data-hauling-capacity]")).to_have_value("1234")
    assert s.calls[FEEDS["colonization"]]==before[FEEDS["colonization"]]
    s.valid();s.close()
    print(f"Logistics Command Center passed at {size[0]}px: lazy reads, independent failures, filters, capacity and navigation.")

def verify_wing_mining(browser,url,size,out):
    s=Scenario(browser,url,size)
    p=s.page;settled(s)
    portal=p.locator("#logistics-command-center")
    show_logistics(p)
    portal.locator("[data-hauling-capacity]").fill("1234")
    p.locator('[data-logistics-workflow] a[href="#wing-mining-planner"]').click()
    wing=p.locator("#wing-mining-planner")
    expect(wing).to_have_attribute("open","")
    assert s.calls[FEEDS["wing"]]==0,s.calls
    mode=wing.locator("[data-wmm-mode]");mode.select_option("manual")
    form=wing.locator("[data-wmm-manual-form]")
    def add(reference,count,delivered,station):
        for name,value in {"reference":reference,"commodity":"Gold","count":str(count),"delivered":str(delivered),
                           "destinationSystem":"Diaba","destinationStation":station}.items():
            form.locator(f'[name="{name}"]').fill(value)
        form.locator('button[type="submit"]').click()
    before=s.calls.copy()
    add("Wing owner A",2000,500,"Depot A")
    add("Wing owner B",1800,300,"Depot B")
    expect(wing.locator("[data-wmm-manual-list] .wmm-mission")).to_have_count(2)
    add("Wing owner A",2000,500,"Depot A")
    expect(wing.locator("[data-wmm-manual-error]")).to_contain_text("already in this plan")
    group=wing.locator(".wmm-group")
    expect(group).to_have_count(1);expect(group).to_contain_text("3,000 t")
    expect(group.locator("[data-operation-import=wing]")).to_have_count(0)
    expect(group).to_contain_text("Unknown")
    expect(group.locator("a")).to_be_hidden()
    group.locator('input[type="number"]').fill("500")
    expect(group).to_contain_text("2,500 t")
    expect(group).to_contain_text("32 t")
    expect(group.locator("a")).to_be_hidden()
    group.locator('input[type="checkbox"]').check()
    expect(group.locator("a")).to_be_visible()
    group.locator("select").select_option("3")
    expect(group.locator("a")).to_have_attribute("href",__import__("re").compile(r"minVolume=1.*minPad=3.*targetTons=2500.*cargoCapacity=1234"))
    assert all(s.calls[path]==before[path] for path in FEEDS.values()),s.calls
    # Adding a distinct mission invalidates previous market-source confirmation.
    add("Wing owner C",200,0,"Depot C")
    expect(group.locator("a")).to_be_hidden()
    wing.locator('[aria-label="Remove Wing owner C"]').click()
    expect(group).to_contain_text("2,500 t")
    assert wing.evaluate("(e)=>e.scrollWidth<=e.clientWidth+2")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
    wing.screenshot(path=str(out/f"wing-mining-{size[0]}.png"),animations="disabled")
    # Scout and manual plans are never combined. Scout remains opt-in.
    mode.select_option("scout")
    expect(wing.locator("[data-wmm-groups]")).to_be_empty()
    assert s.calls[FEEDS["wing"]]==0
    wing.locator("[data-wmm-load]").click()
    expect(wing.locator("[data-wmm-status]")).to_contain_text("Last stored snapshot")
    expect(wing.locator("[data-wmm-scout-list] .wmm-mission")).to_have_count(2)
    expect(wing.locator("[data-wmm-groups]")).to_be_empty()
    wing.locator("[data-wmm-scout-list] input").first.check()
    expect(group).to_contain_text("1,500 t")
    expect(group).not_to_contain_text("3,000 t")
    expect(group.locator("a")).to_be_hidden()
    assert s.calls[FEEDS["wing"]]==1
    s.modes[FEEDS["wing"]]="http";wing.locator("[data-wmm-load]").click()
    expect(wing.locator("[data-wmm-status]")).to_contain_text("unavailable")
    expect(wing.locator("[data-wmm-groups]")).to_be_empty()
    state(p,"carriers","ready");state(p,"trades","ready")
    s.modes.pop(FEEDS["wing"],None)
    mode.select_option("manual");expect(group).to_contain_text("2,500 t")
    group.locator('input[type="checkbox"]').check()
    expect(group.locator("a")).to_have_attribute("target","_blank")
    expect(group.locator("a")).to_have_attribute("rel","noopener")
    with p.expect_popup() as new_tab:
        group.locator("a").click()
    lookup=new_tab.value
    expect(lookup.locator("[data-market-commodity]")).to_have_value("Gold")
    expect(lookup.locator("[data-market-direction]")).to_have_value("buy")
    expect(lookup.locator("[data-market-system]")).to_have_value("Diaba")
    expect(lookup.locator("[data-market-volume]")).to_have_value("1")
    expect(lookup.locator("[data-market-pad]")).to_have_value("3")
    expect(lookup.locator("[data-market-status]")).to_contain_text("Wing mining buy search prepared")
    assert s.calls["/api/trade-market/search"]==0
    assert p.evaluate("location.pathname")=="/member/"
    expect(wing.locator("[data-wmm-manual-list] .wmm-mission")).to_have_count(2)
    expect(group).to_contain_text("2,500 t")
    s.page=lookup
    verify_sourcing(s,size,out)
    expect(wing.locator("[data-wmm-manual-list] .wmm-mission")).to_have_count(2)
    expect(group).to_contain_text("2,500 t")
    s.valid();s.close()
    print(f"Wing mining planner passed at {size[0]}px: distinct manual plans, shared stock, Scout opt-in, failure isolation and buy-search handoff.")

def verify_sourcing(s,size,out):
    p=s.page;path="/api/trade-market/search";now=datetime.now(timezone.utc)
    query={"commodity":"Gold","direction":"buy","referenceSystem":"Diaba","radiusLy":100,"radiusLimited":True,
           "rareCommodity":False,"rareSourceSearch":False,"minPad":3,"minVolume":1,"price":0,"maxAgeMinutes":60,
           "priority":"standard","sort":"price","limit":100,"carrierMode":"exclude"}
    def row(i,name,supply,price,distance,minutes=5,**overrides):
        return dict({"commodity":"Gold","marketId":str(i),"stationName":name,"systemName":"Synthetic "+str(i),
                     "systemCoordsSource":"spansh","systemAddress":str(10000+i),"systemX":float(i*10),"systemY":0,"systemZ":0,
                     "stationType":"Orbis Starport","carrier":False,"qualifies":True,"maxLandingPadSize":3,
                     "supply":supply,"buyPrice":price,"distanceLy":distance,"distanceFromSystem":"Diaba","distanceToArrivalLs":500,
                     "observedAt":(now-timedelta(minutes=minutes)).isoformat(),"source":"Synthetic observation",
                     "freshness":"fresh","ageMinutes":minutes},**overrides)
    rows=[row(1,"Budget source",800,100,10),row(2,"Bulk source",3000,120,20),row(3,"Nearby source",1000,110,3),
          row(1,"Budget source",5000,1,10,20),row(4,"Too old",99999,1,2,120),
          row(5,"Small pad",99999,1,2,maxLandingPadSize=2),row(6,"Carrier",1000,1,2,carrier=True,stationType="Fleet Carrier"),
          row(7,"Unknown distance",99999,1,None)]
    s.data[path]={"ok":True,"query":query,"fetchedAt":now.isoformat(),"partial":True,"cached":True,
                  "source":"Synthetic cache fallback","results":rows,"qualifyingMatchCount":len(rows),"sourceResultCount":len(rows)}
    p.locator('[data-trade-market-form] button[type="submit"]').click()
    planner=p.locator("[data-sourcing-planner]")
    expect(planner).to_be_visible();expect(planner).to_have_attribute("open","")
    expect(planner.locator("[data-sourcing-target]")).to_have_value("2500")
    expect(planner.locator("[data-sourcing-hold]")).to_have_value("1234")
    expect(planner.locator("[data-sourcing-pad]")).to_have_value("3")
    expect(planner.locator("[data-sourcing-info]")).to_contain_text("Cache fallback")
    def metric(label,value):
        expect(planner.locator(".sourcing-metric").filter(has_text=label).locator("strong")).to_have_text(value)
    metric("Proposed","2,500 t");metric("Purchase cost","274,000 Cr");metric("Source markets","3");metric("Unallocated","0 t")
    expect(planner.locator("[data-sourcing-purchases] .sourcing-purchase").first).to_contain_text("Budget source")
    expect(planner.locator("[data-sourcing-comparison]")).to_contain_text("300,000 Cr")
    assert s.calls[path]==1,s.calls
    route=planner.locator("[data-route-planner]")
    expect(route).to_be_visible()
    route.locator("summary").click()
    expect(route.locator("[data-route-candidates] button")).to_have_count(3)
    expect(route.locator("[data-route-status]")).to_contain_text("Recommended for selected priority")
    expect(route.locator("[data-route-selected]")).to_contain_text("Combined:")
    integrated=route.locator("[data-integrated-planner]")
    budget=integrated.locator("[data-integrated-budget]")
    compare_button=integrated.locator("[data-integrated-compare]")
    expect(budget).to_have_value("0")
    compare_button.click()
    expect(integrated.locator("[data-integrated-baseline]")).to_contain_text("274,000 Cr")
    recommended=integrated.locator(".integrated-option").filter(has_text="Recommended within budget")
    expect(recommended).to_contain_text("274,000 Cr")
    best=integrated.locator(".integrated-option").filter(has_text="Best geometry in tested options")
    expect(best).to_contain_text("300,000 Cr")
    expect(best).to_contain_text("Above premium limit by 26,000 Cr")
    expect(best.locator("[data-integrated-apply]")).to_have_count(0)
    budget.fill("26000")
    expect(integrated.locator(".integrated-option")).to_have_count(0)
    compare_button.click()
    expect(recommended).to_contain_text("300,000 Cr")
    expect(recommended).to_contain_text("0 ly hauler geometry")
    recommended.locator("[data-integrated-apply]").click()
    metric("Purchase cost","300,000 Cr");metric("Source markets","1")
    expect(planner.locator("[data-sourcing-status]")).to_contain_text("Integrated budget/route proposal applied")
    expect(route.locator("[data-route-selected]")).to_contain_text("Selected staging: Synthetic 2")
    assert integrated.evaluate("(e)=>e.scrollWidth<=e.clientWidth+2")
    integrated.screenshot(path=str(out/f"integrated-logistics-{size[0]}.png"),animations="disabled")
    # Explicit market-selection and budget edits invalidate the applied allocation.
    budget.fill("0")
    metric("Purchase cost","274,000 Cr");metric("Source markets","3")
    expect(integrated.locator(".integrated-option")).to_have_count(0)
    assert s.calls[path]==1,s.calls
    route.locator("[data-route-priority]").select_option("loads")
    route.locator("[data-route-destination-name]").fill("Test destination")
    expect(route.locator("[data-route-status]")).to_contain_text("enter all three known coordinates")
    for axis,value in {"x":"40","y":"0","z":"0"}.items():
        route.locator(f"[data-route-destination-{axis}]").fill(value)
    route.locator("[data-route-priority]").select_option("carrier")
    expect(route.locator("[data-route-status]")).to_contain_text("Recommended for selected priority: Test destination")
    expect(route.locator("[aria-pressed=true]")).to_contain_text("0 ly carrier direct distance")
    route.locator("[data-route-select='synthetic 2']").click()
    expect(route.locator("[data-route-selected]")).to_contain_text("Selected staging: Synthetic 2")
    assert route.evaluate("(e)=>e.scrollWidth<=e.clientWidth+2")
    route.screenshot(path=str(out/f"logistics-route-{size[0]}.png"),animations="disabled")
    assert s.calls[path]==1,s.calls
    route.locator("summary").click()
    planner.locator("[data-sourcing-strategy]").select_option("markets")
    metric("Source markets","1");metric("Purchase cost","300,000 Cr")
    expect(planner.locator("[data-sourcing-purchases] .sourcing-purchase")).to_contain_text("Bulk source")
    planner.locator(".sourcing-selection summary").click()
    expect(planner.locator("[data-sourcing-markets]")).to_contain_text("3 eligible market(s)")
    expect(planner.locator("[data-sourcing-markets]")).to_contain_text("outside observation age limit")
    planner.get_by_role("checkbox",name="Include Bulk source in Synthetic 2").uncheck()
    metric("Unallocated","700 t");metric("Proposed","1,800 t")
    planner.locator("[data-sourcing-recalculate]").click()
    metric("Unallocated","700 t")
    planner.get_by_role("checkbox",name="Include Bulk source in Synthetic 2").check()
    planner.locator(".sourcing-selection summary").click()
    assert planner.evaluate("(e)=>e.scrollWidth<=e.clientWidth+2")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
    planner.screenshot(path=str(out/f"commodity-sourcing-{size[0]}.png"),animations="disabled")
    assert s.calls[path]==1,s.calls
    # Filter edits clear the proposal. A failed explicit refresh cannot revive it.
    p.locator("[data-market-volume]").fill("2")
    expect(planner).to_be_hidden()
    s.modes[path]="http"
    p.locator('[data-trade-market-form] button[type="submit"]').click()
    expect(p.locator("[data-market-status]")).to_contain_text("fixture_unavailable")
    expect(planner).to_be_hidden()
    assert s.calls[path]==2,s.calls
    s.modes.pop(path);p.locator("[data-market-volume]").fill("1")
    p.locator('[data-trade-market-form] button[type="submit"]').click()
    expect(planner.locator("[data-sourcing-stage]")).to_be_visible()
    planner.locator("[data-sourcing-strategy]").select_option("price")
    if route.get_attribute("open") is None:
        route.locator("summary").click()
    expect(budget).to_have_value("0")
    budget.fill("26000")
    compare_button.click()
    recommended.locator("[data-integrated-apply]").click()
    metric("Purchase cost","300,000 Cr");metric("Source markets","1")
    # An aged snapshot must never hand off an unreviewed fallback allocation.
    p.evaluate("window.__fixtureDateNow=Date.now; Date.now=()=>window.__fixtureDateNow()+61*60000")
    planner.locator("[data-sourcing-stage]").click()
    expect(planner.locator("[data-sourcing-status]")).to_contain_text("Prior integrated allocation expired")
    assert p.evaluate("location.pathname").startswith("/trading/")
    p.evaluate("Date.now=window.__fixtureDateNow; delete window.__fixtureDateNow")
    planner.locator("[data-sourcing-recalculate]").click()
    expect(route).to_be_visible()
    if route.get_attribute("open") is None:
        route.locator("summary").click()
    compare_button.click()
    recommended.locator("[data-integrated-apply]").click()
    metric("Purchase cost","300,000 Cr");metric("Source markets","1")
    planner.locator("[data-sourcing-stage]").click()
    stage=p.locator("#carrier-staging")
    expect(stage).to_have_attribute("open","")
    expect(stage.locator("[data-stage-market-status]")).to_contain_text("Proposed purchases are NOT counted as acquired cargo")
    expect(stage.locator('[name="commodity"]')).to_have_value("Gold")
    expect(stage.locator('[name="target"]')).to_have_value("")
    expect(stage.locator('[name="originStock"]')).to_have_value("")
    expect(stage.locator("[data-stage-route-info]")).to_contain_text("Geometry suggestion: Synthetic 2")
    expect(stage.locator("[data-stage-markets] li")).to_have_count(1)
    expect(stage.locator("[data-stage-markets] li")).to_contain_text("Bulk source")
    expect(stage.locator("[data-stage-markets] li")).to_contain_text("2,500 t")
    stage.locator("[data-stage-use-hub]").click()
    expect(stage.locator('[name="originSystem"]')).to_have_value("Synthetic 2")
    stage.locator("[data-stage-use-target]").click()
    expect(stage.locator('[name="target"]')).to_have_value("2500")
    for name,value in {"carrier":"Test carrier","originSystem":"Diaba","destinationSystem":"Test destination","originStock":"0","aboard":"0","destinationStock":"0","delivered":"0"}.items():
        stage.locator(f'[name="{name}"]').fill(value)
    expect(stage.locator(".crew-metric").filter(has_text="Awaiting acquisition").locator("strong")).to_have_text("2,500 t")
    assert s.calls[path]==3,s.calls
    assert p.evaluate("location.hash")== "#carrier-staging"
    print(f"Commodity sourcing passed at {size[0]}px: partial stock, priority comparison, explicit station selection, cache warning, filter/failure clearing and no extra market search.")

def verify_crew(browser,url,size,out):
    s=Scenario(browser,url,size)
    p=s.page;settled(s)
    portal=p.locator("#logistics-command-center")
    carrier=p.locator("#carrier-coordination")
    colony=p.locator("#logistics-colonization")
    crew=p.locator("#crew-workload-planner")
    show_logistics(p)
    p.locator('[data-logistics-workflow] a[href="#crew-workload-planner"]').click()
    expect(crew).to_have_attribute("open","")
    before=s.calls.copy()
    target=crew.locator("[data-crew-target]")
    target.fill("3000")
    form=crew.locator("[data-crew-form]")
    def add(name,ship,capacity,max_loads):
        for key,value in {"name":name,"ship":ship,"capacity":str(capacity),"maxLoads":str(max_loads)}.items():
            form.locator(f'[name="{key}"]').fill(value)
        form.locator('[data-crew-save]').click()
    portal.locator("[data-hauling-capacity]").fill("1234")
    form.locator("[data-crew-use-capacity]").click()
    expect(form.locator('[name="capacity"]')).to_have_value("1234")
    add("Wolf","Albatross",1234,3);add("Wingmate","Type-8",395,3)
    metrics=crew.locator("[data-crew-metrics]")
    def metric(name,value):
        expect(metrics.locator(".crew-metric").filter(has_text=name).locator("strong")).to_have_text(value)
    metric("Target","3,000 t");metric("Total loads","4");metric("Planning rounds","2")
    expect(crew.locator(".crew-allocation").filter(has_text="Wolf")).to_contain_text("2,468 t")
    expect(crew.locator(".crew-allocation").filter(has_text="Wingmate")).to_contain_text("532 t")
    expect(crew.locator(".crew-allocation").filter(has_text="Wingmate")).to_contain_text("Final load 137 t")
    add(" WOLF ","Duplicate",1000,1)
    expect(form.locator("[data-crew-form-status]")).to_contain_text("already included")
    expect(crew.locator(".crew-roster-item")).to_have_count(2)
    crew.locator("[data-crew-strategy]").select_option("loads")
    metric("Total loads","3");metric("Planning rounds","3")
    expect(crew.locator(".crew-allocation").filter(has_text="Wingmate")).to_contain_text("Not needed")
    crew.locator('[aria-label="Edit Wolf"]').click()
    form.locator('[name="maxLoads"]').fill("1");form.locator('[data-crew-save]').click()
    metric("Unallocated","581 t")
    crew.locator('[aria-label="Remove Wingmate"]').click();metric("Unallocated","1,766 t")
    add("Wingmate","Type-8",395,3)
    crew.locator('[aria-label="Edit Wolf"]').click()
    form.locator('[name="maxLoads"]').fill("3");form.locator('[data-crew-save]').click()
    crew.locator("[data-crew-strategy]").select_option("rounds")
    assert all(s.calls[path]==before[path] for path in FEEDS.values()),s.calls
    assert crew.evaluate("(e)=>e.scrollWidth<=e.clientWidth+2")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
    crew.screenshot(path=str(out/f"crew-workload-{size[0]}.png"),animations="disabled")
    # Only confirmed positive posted cargo has the advisory entry point.
    show_logistics(p)
    expect(carrier.locator("[data-crew-use-source]")).to_have_count(1)
    carrier.locator("[data-crew-use-source]").click()
    expect(target).to_have_value("3000");expect(target).not_to_be_editable()
    expect(crew.locator("[data-crew-stage]")).to_have_value("carrier_loading")
    expect(crew.locator("[data-crew-source-status]")).to_contain_text("Remaining cargo reported")
    expect(crew.locator("[data-crew-copy]")).to_be_visible()
    show_logistics(p)
    s.modes[FEEDS["carriers"]]="http"
    carrier.locator('[data-feed-retry="carriers"]').click();state(p,"carriers","error")
    show_logistics(p,"crew")
    expect(crew.locator("[data-crew-source-status]")).to_contain_text("Source changed")
    expect(metrics).to_be_empty();expect(crew.locator("[data-crew-copy]")).to_be_hidden()
    state(p,"trades","ready")
    show_logistics(p)
    s.modes.pop(FEEDS["carriers"])
    carrier.locator('[data-feed-retry="carriers"]').click();state(p,"carriers","ready")
    carrier.locator("[data-crew-use-source]").click();metric("Target","3,000 t")
    state(p,"colonization","idle")
    show_logistics(p)
    colony.locator('[data-feed-retry="colonization"]').click();state(p,"colonization","ready")
    expect(colony.locator("[data-crew-use-source]")).to_have_count(1)
    colony.locator("[data-crew-use-source]").click()
    expect(crew.locator("[data-crew-stage]")).to_have_value("construction_delivery");metric("Target","3,000 t")
    wing=p.locator("#wing-mining-planner")
    p.locator('[data-logistics-workflow] a[href="#wing-mining-planner"]').click()
    wing.locator("[data-wmm-mode]").select_option("manual")
    mission=wing.locator("[data-wmm-manual-form]")
    before=s.calls.copy()
    for key,value in {"reference":"Wing mission A","commodity":"Gold","count":"2000","delivered":"500","destinationSystem":"Diaba"}.items():
        mission.locator(f'[name="{key}"]').fill(value)
    mission.locator('button[type="submit"]').click()
    group=wing.locator(".wmm-group")
    expect(group.locator("[data-crew-use-source]")).to_be_hidden()
    group.locator('input[type="number"]').fill("500")
    group.locator("[data-crew-use-source]").click()
    expect(crew.locator("[data-crew-stage]")).to_have_value("acquisition");metric("Target","1,000 t")
    expect(crew.locator("[data-crew-source-status]")).to_contain_text("500 t entered uncommitted cargo")
    show_logistics(p,"wing")
    group.locator('input[type="number"]').fill("600")
    show_logistics(p,"crew")
    expect(metrics).to_be_empty();expect(crew.locator("[data-crew-copy]")).to_be_hidden()
    show_logistics(p,"wing")
    group.locator("[data-crew-use-source]").click();metric("Target","900 t")
    crew.locator("[data-crew-source-reset]").click()
    expect(target).to_be_editable();expect(target).to_have_value("");expect(metrics).to_be_empty()
    assert all(s.calls[path]==before[path] for path in FEEDS.values()),s.calls
    s.valid();s.close()
    print(f"Crew workload planner passed at {size[0]}px: bounded crew, strategy, shared capacity, source stage and invalidation, no new reads or writes.")

def verify_carrier_staging(browser,url,size,out):
    s=Scenario(browser,url,size);p=s.page;settled(s)
    board=p.locator("#carrier-coordination");stage=p.locator("#carrier-staging");crew=p.locator("#crew-workload-planner")
    show_logistics(p)
    expect(board.locator("[data-carrier-staging]")).to_have_count(1)
    before=s.calls.copy();board.locator("[data-carrier-staging]").click()
    expect(stage).to_have_attribute("open","")
    expect(stage.locator("[data-stage-board]")).to_contain_text("3,000 t posted remaining for this activity")
    expect(stage.locator('[name="target"]')).to_have_value("")
    expect(stage.locator('[name="aboard"]')).to_have_value("")
    expect(stage.locator('[name="phase"]')).to_have_value("unknown")
    def setfield(name,value):
        stage.locator(f'[name="{name}"]').fill(str(value))
    def metric(name,value):
        expect(stage.locator(".crew-metric").filter(has_text=name).locator("strong")).to_have_text(value)
    def card(title):
        return stage.locator(".stage-card").filter(has_text=title)
    for key,value in {"originSystem":"Synthetic Source","target":10000,"originStock":4000,"aboard":1000,"destinationStock":500,"delivered":1500,"free":3000}.items():
        setfield(key,value)
    stage.locator('[name="phase"]').select_option("origin")
    metric("Awaiting acquisition","3,000 t");metric("Current lift","4,000 t");metric("Needs later lift(s)","4,000 t")
    expect(card("Load current lift")).to_contain_text("3,000 t still to load")
    expect(stage.locator('[data-stage-crew="carrier_loading"]')).to_have_count(0)
    stage.locator('[name="access"]').check()
    stage.locator('[data-stage-crew="carrier_loading"]').click()
    expect(crew.locator("[data-crew-stage]")).to_have_value("carrier_loading")
    expect(crew).to_be_visible()
    expect(crew.locator("[data-crew-target]")).to_have_value("3000")
    show_logistics(p,"staging")
    setfield("originStock",1000);setfield("aboard",4000);setfield("free",0)
    expect(crew.locator("[data-crew-source-status]")).to_contain_text("Source changed")
    expect(crew.locator("[data-crew-metrics]")).to_be_empty()
    expect(card("Carrier transfer")).not_to_contain_text("Ready for owner review")
    stage.locator('[name="departure"]').check()
    expect(card("Carrier transfer")).to_contain_text("Ready for owner review")
    stage.locator('[name="phase"]').select_option("transit")
    expect(stage.locator('[name="access"]')).not_to_be_checked()
    expect(stage.locator('[data-stage-crew="carrier_unloading"]')).to_have_count(0)
    stage.locator('[name="phase"]').select_option("destination")
    expect(stage.locator('[data-stage-crew="carrier_unloading"]')).to_have_count(0)
    stage.locator('[name="access"]').check()
    stage.locator('[data-stage-crew="carrier_unloading"]').click()
    expect(crew.locator("[data-crew-stage]")).to_have_value("carrier_unloading")
    expect(crew.locator("[data-crew-target]")).to_have_value("4000")
    show_logistics(p,"staging")
    setfield("aboard",0);setfield("destinationStock",4500)
    stage.locator('[name="finalAccess"]').check()
    stage.locator('[data-stage-crew="destination_delivery"]').click()
    expect(crew.locator("[data-crew-stage]")).to_have_value("destination_delivery")
    expect(crew.locator("[data-crew-target]")).to_have_value("4500")
    show_logistics(p,"staging")
    metric("Awaiting acquisition","3,000 t")
    setfield("delivered",9999)
    expect(stage.locator("[data-stage-status]")).to_contain_text("exceed the operation target")
    expect(stage.locator("[data-stage-copy]")).to_be_hidden()
    setfield("delivered",1500)
    assert all(s.calls[path]==before[path] for path in FEEDS.values()),s.calls
    assert stage.evaluate("(e)=>e.scrollWidth<=e.clientWidth+2")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
    stage.screenshot(path=str(out/f"carrier-staging-{size[0]}.png"),animations="disabled")
    show_logistics(p)
    s.modes[FEEDS["carriers"]]="http"
    board.locator('[data-feed-retry="carriers"]').click();state(p,"carriers","error")
    expect(stage.locator("[data-stage-board]")).to_contain_text("Board changed")
    expect(stage.locator("[data-stage-metrics]")).to_be_empty()
    s.modes.pop(FEEDS["carriers"]);board.locator('[data-feed-retry="carriers"]').click();state(p,"carriers","ready")
    board.locator("[data-carrier-staging]").click();metric("Delivered","1,500 t")
    expect(stage.locator('[name="finalAccess"]')).not_to_be_checked()
    stage.locator("[data-stage-board-clear]").click()
    expect(stage.locator("[data-stage-board]")).to_contain_text("Manual carrier context")
    stage.locator("[data-stage-reset]").click()
    expect(stage.locator('[name="target"]')).to_have_value("")
    expect(stage.locator("[data-stage-metrics]")).to_be_empty()
    s.valid();s.close()
    print(f"Carrier staging passed at {size[0]}px: board context, custody accounting, bounded lift, readiness, crew handoff/invalidation, no extra board reads.")

def verify_multi_operation(browser,url,size,out):
    s=Scenario(browser,url,size);p=s.page;settled(s)
    portal=p.locator("#logistics-command-center")
    op=p.locator("#multi-commodity-operation")
    ctx=op.locator("[data-operation-context]")
    form=op.locator("[data-operation-row-form]")
    crew=p.locator("#crew-workload-planner")
    show_logistics(p)
    portal.locator("[data-hauling-capacity]").fill("1000")
    before=s.calls.copy()
    colony=p.locator("#logistics-colonization")
    s.data[FEEDS["colonization"]]["jobs"].insert(0,{"status":"active","title":"Linked steel depot","system":"Synthetic Destination","buildName":"Synthetic Build","commodity":"Steel","scope":"market","marketId":"12345","targetTons":2500,"squadTons":500,"updatedAt":"2026-12-28T11:00:00Z"})
    colony.locator('[data-feed-retry="colonization"]').click();state(p,"colonization","ready")
    expect(colony.locator("[data-operation-import=construction]")).to_have_count(1)
    colony.locator("[data-operation-import=construction]").click()
    expect(op).to_have_attribute("open","")
    expect(op).to_be_visible()
    expect(form.locator('[name="commodity"]')).to_have_value("Steel")
    expect(form.locator('[name="target"]')).to_have_value("2000")
    expect(ctx.locator('[name="destination"]')).to_have_value("Synthetic Destination / Synthetic Build")
    for k in ("origin","aboard","staged","delivered"):expect(form.locator(f'[name="{k}"]')).to_have_value("")
    def fill_context(key,value):
        ctx.locator(f'[name="{key}"]').fill(str(value))
    def select(key,value):
        scope=op.locator(".logistics-stage-controls") if key=="stage" else ctx
        scope.locator(f'[name="{key}"]').select_option(value)
    def check(key):
        op.locator(f'.operation-checks [name="{key}"]').check()
    def custody(origin,aboard,staged,delivered,priority="normal",allowed=True):
        for k,v in {"origin":origin,"aboard":aboard,"staged":staged,"delivered":delivered}.items():form.locator(f'[name="{k}"]').fill(str(v))
        form.locator('[name="priority"]').select_option(priority)
        if allowed:form.locator('[name="marketAllowed"]').check()
        form.locator("[data-operation-save]").click()
    select("mode","carrier")
    for key,value in {"title":"Synthetic operation","origin":"Synthetic Source / Depot","carrier":"Test carrier","free":"1000","near":"Diaba"}.items():fill_context(key,value)
    select("phase","origin");select("pad","3")
    custody(600,200,100,100,"high")
    expect(op.locator("[data-operation-rows] .operation-card")).to_have_count(1)
    wing=p.locator("#wing-mining-planner")
    p.locator('[data-logistics-workflow] a[href="#wing-mining-planner"]').click()
    wing.locator("[data-wmm-mode]").select_option("manual")
    wf=wing.locator("[data-wmm-manual-form]")
    for key,value in {"reference":"Wing Titanium","commodity":"Titanium","count":"1500","delivered":"0","destinationSystem":"Synthetic Destination","destinationStation":"Synthetic Build"}.items():
        wf.locator(f'[name="{key}"]').fill(value)
    wf.locator('button[type="submit"]').click()
    wing.locator("[data-operation-import=wing]").click()
    expect(form.locator('[name="commodity"]')).to_have_value("Titanium")
    expect(form.locator('[name="target"]')).to_have_value("1500")
    expect(form.locator('[name="origin"]')).to_have_value("")
    custody(900,100,0,0)
    form.locator('[name="commodity"]').fill("Aluminium");form.locator('[name="target"]').fill("500")
    custody(300,0,0,0,"low",False)
    def metric(name,value):
        expect(op.locator("[data-operation-metrics] .crew-metric").filter(has_text=name).locator("strong")).to_have_text(value)
    metric("Target","4,000 t");metric("Awaiting acquisition","1,700 t");metric("Current lift","Unknown")
    expect(op.locator("[data-operation-crew]")).to_be_hidden()
    check("confirmed");check("transferAccess");select("stage","loading")
    metric("Current lift","1,300 t");metric("Later lifts","2,500 t")
    expect(op.locator("[data-operation-stage-status]")).to_contain_text("1 shared-hold load(s) vs. 2 separate-commodity load(s)")
    expect(op.locator("[data-operation-batches]")).to_contain_text("Steel 600 t")
    expect(op.locator("[data-operation-batches]")).to_contain_text("Titanium 400 t")
    op.locator("[data-operation-crew]").click()
    expect(crew.locator("[data-crew-stage]")).to_have_value("carrier_loading")
    expect(crew.locator("[data-crew-target]")).to_have_value("1000")
    # Another tab's shared hold change refreshes the mounted manifest and
    # invalidates the previous crew handoff without touching custody.
    other=s.context.new_page()
    other.goto(url+"/css/member-portal.css",wait_until="domcontentloaded")
    other.evaluate("localStorage.setItem('mongrel-hauling-capacity-v1','600')")
    expect(portal.locator("[data-hauling-capacity]")).to_have_value("600")
    expect(op.locator("[data-operation-stage-status]")).to_contain_text("2 shared-hold load(s)")
    expect(crew.locator("[data-crew-source-status]")).to_contain_text("Source changed")
    metric("Current lift","1,300 t")
    other.evaluate("localStorage.setItem('mongrel-hauling-capacity-v1','1000')")
    expect(op.locator("[data-operation-stage-status]")).to_contain_text("1 shared-hold load(s) vs. 2 separate-commodity load(s)")
    other.close()
    show_logistics(p,"mixed")
    op.locator("[data-operation-crew]").click()
    expect(crew.locator("[data-crew-target]")).to_have_value("1000")
    show_logistics(p,"mixed")
    fill_context("free",500)
    expect(crew.locator("[data-crew-source-status]")).to_contain_text("Source changed")
    fill_context("free",1000)
    select("strategy","priority")
    expect(op.locator("[data-operation-stage-status]")).to_contain_text("600 t")
    select("strategy","ready")
    select("mode","direct")
    expect(op.locator("[data-operation-status]")).to_contain_text("Direct delivery cannot include cargo aboard")
    select("mode","carrier")
    fill_context("destination","Different location")
    expect(op.locator("[data-operation-status]")).to_contain_text("different destination")
    fill_context("destination","Synthetic Destination / Synthetic Build")
    check("confirmed");check("transferAccess");select("stage","loading")
    expect(op.locator("[data-operation-stage-status]")).to_contain_text("1 shared-hold load(s) vs. 2 separate-commodity load(s)")
    assert op.evaluate("(e)=>e.scrollWidth<=e.clientWidth+2")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
    op.screenshot(path=str(out/f"multi-operation-{size[0]}.png"),animations="disabled")
    steel=op.locator("[data-operation-cargo] .operation-card").filter(has_text="Steel")
    link=steel.locator("[data-operation-search]")
    expect(link).to_have_attribute("target","_blank")
    expect(link).to_have_attribute("href",__import__("re").compile(r"operation=1.*commodity=Steel.*minVolume=1.*minPad=3.*targetTons=1000.*cargoCapacity=1000"))
    href=link.get_attribute("href")
    assert s.calls[FEEDS["colonization"]]==before[FEEDS["colonization"]]+1
    assert all(s.calls[path]==before[path] for path in FEEDS.values() if path!=FEEDS["colonization"]),s.calls
    assert s.calls["/api/trade-market/search"]==0
    # Portable file save and open are explicitly local. Preview/cancel cannot
    # alter the live draft, and restoration never inherits current confirmations.
    before_file=s.calls.copy()
    check("finalAccess")
    ctx.locator('[name="departure"]').check()
    with p.expect_download() as local_download:
        op.locator("[data-operation-file-save]").click()
    downloaded=local_download.value
    assert downloaded.suggested_filename=="Mongrel-operation-draft.json"
    saved_bytes=downloaded.path().read_bytes()
    saved=json.loads(saved_bytes)
    assert saved["kind"]=="mongrel-logistics-operation-draft"
    assert len(saved["rows"])==3
    assert "confirmed" not in saved["context"] and "free" not in saved["context"]
    file_input=op.locator("[data-operation-file-input]")
    def open_file(content):
        file_input.set_input_files({"name":"draft.json","mimeType":"application/json","buffer":content})
    open_file(b'{"broken":true}')
    expect(op.locator("[data-operation-file-status]")).to_contain_text("Current plan unchanged")
    expect(op.locator("[name=confirmed]")).to_be_checked()
    fill_context("title","Different current plan")
    open_file(saved_bytes)
    expect(op.locator("[data-operation-file-preview]")).to_be_visible()
    expect(op.locator("[data-operation-file-summary]")).to_contain_text("Synthetic operation")
    expect(ctx.locator('[name="title"]')).to_have_value("Different current plan")
    op.locator("[data-operation-file-cancel]").click()
    expect(op.locator("[data-operation-file-preview]")).to_be_hidden()
    expect(ctx.locator('[name="title"]')).to_have_value("Different current plan")
    open_file(saved_bytes)
    expect(op.locator("[data-operation-file-preview]")).to_be_visible()
    form.locator('[name="commodity"]').fill("Unsaved")
    op.locator("[data-operation-file-apply]").click()
    expect(op.locator("[data-operation-file-status]")).to_contain_text("Finish or cancel")
    form.locator("[data-operation-cancel]").click()
    op.locator("[data-operation-file-apply]").click()
    expect(ctx.locator('[name="title"]')).to_have_value("Synthetic operation")
    expect(ctx.locator('[name="phase"]')).to_have_value("unknown")
    expect(ctx.locator('[name="free"]')).to_have_value("")
    for k in ("confirmed","transferAccess","finalAccess","departure"):
        expect(op.locator(f'[name="{k}"]')).not_to_be_checked()
    expect(op.locator("[data-operation-rows] .operation-card")).to_have_count(3)
    expect(op.locator("[data-operation-rows]")).to_contain_text("Construction board")
    metric("Target","4,000 t");metric("Current lift","Unknown")
    for k in ("copy","copy-brief","crew"):
        expect(op.locator(f"[data-operation-{k}]")).to_be_hidden()
    expect(op.locator("[data-operation-search]")).to_have_count(0)
    expect(op.locator("[data-operation-file-status]")).to_contain_text("Draft restored")
    assert s.calls==before_file,(before_file,s.calls)
    # Re-enter live conditions and confirm before using the existing buy-search path.
    select("phase","origin");fill_context("free",1000)
    check("confirmed");check("transferAccess");select("stage","loading")
    expect(op.locator("[data-operation-stage-status]")).to_contain_text("1 shared-hold load(s) vs. 2 separate-commodity load(s)")
    with p.expect_popup() as new_tab:
        link.click()
    original=p
    p=new_tab.value
    expect(original.locator("[data-operation-rows] .operation-card")).to_have_count(3)
    expect(original.locator("[data-operation-stage-status]")).to_contain_text("1 shared-hold load(s)")
    expect(p.locator("[data-market-status]")).to_contain_text("Operation buy search prepared")
    expect(p.locator("[data-market-commodity]")).to_have_value("Steel")
    expect(p.locator("[data-market-pad]")).to_have_value("3")
    assert s.calls["/api/trade-market/search"]==0
    now=datetime.now(timezone.utc)
    query={"commodity":"Steel","direction":"buy","referenceSystem":"Diaba","radiusLy":100,"radiusLimited":True,"rareCommodity":False,"rareSourceSearch":False,
           "minPad":3,"minVolume":1,"price":0,"maxAgeMinutes":60,"priority":"standard","sort":"price","limit":100,"carrierMode":"exclude"}
    row={"commodity":"Steel","marketId":"op-market","stationName":"Operation supplier","systemName":"Supply System","stationType":"Orbis Starport",
         "carrier":False,"qualifies":True,"maxLandingPadSize":3,"supply":2000,"buyPrice":100,"distanceLy":10,"distanceFromSystem":"Diaba",
         "observedAt":(now-timedelta(minutes=5)).isoformat(),"source":"Synthetic","freshness":"fresh","ageMinutes":5}
    s.data["/api/trade-market/search"]={"ok":True,"query":query,"fetchedAt":now.isoformat(),"source":"Synthetic","results":[row],"qualifyingMatchCount":1,"sourceResultCount":1}
    p.locator('[data-trade-market-form] button[type="submit"]').click()
    sourcing=p.locator("[data-sourcing-planner]")
    expect(sourcing.locator("[data-sourcing-target]")).to_have_value("1000")
    expect(sourcing.locator("[data-sourcing-hold]")).to_have_value("1000")
    expect(sourcing.locator("[data-sourcing-scope]")).to_contain_text("Operation acquisition target")
    assert s.calls["/api/trade-market/search"]==1,s.calls
    expect(original.locator("[data-operation-rows] .operation-card")).to_have_count(3)
    assert original.evaluate("location.pathname")=="/member/"
    s.valid();s.close()
    print(f"Multi-commodity operation passed at {size[0]}px: explicit imports, custody, shared lift/hold, stages, crew invalidation, prepared buy search and portable draft review.")

def verify_mixed_suppliers(browser,url,size,out):
    s=Scenario(browser,url,size);p=s.page;settled(s);show_logistics(p,"mixed")
    op=p.locator("#multi-commodity-operation")
    ctx=op.locator("[data-operation-context]");form=op.locator("[data-operation-row-form]")
    search=op.locator("[data-mixed-search]");status=op.locator("[data-mixed-status]")
    comparison=op.locator("[data-mixed-comparison]");suppliers=op.locator("[data-mixed-suppliers]")
    expect(search).to_be_disabled()
    p.locator("#logistics-command-center [data-hauling-capacity]").fill("1000")
    for k,v in {"title":"Combined synthetic operation","origin":"Depot","destination":"Receiver","near":"Diaba"}.items():
        ctx.locator(f'[name="{k}"]').fill(v)
    ctx.locator('[name="pad"]').select_option("3")
    for commodity,target,allowed,priority in [
        ("Steel",600,True,"high"),("Titanium",400,True,"high"),("Copper",10,True,"normal"),
        ("Gold",20,True,"normal"),("Silver",30,True,"normal"),("Aluminium",30,False,"low")]:
        for k,v in {"commodity":commodity,"target":target,"origin":0,"aboard":0,"staged":0,"delivered":0}.items():
            form.locator(f'[name="{k}"]').fill(str(v))
        form.locator('[name="priority"]').select_option(priority)
        if allowed:form.locator('[name="marketAllowed"]').check()
        form.locator("[data-operation-save]").click()
    expect(search).to_be_disabled()
    assert s.calls["/api/trade-market/search"]==0
    requests=[];fail_gold=[True]
    now=datetime.now(timezone.utc)
    def observation(commodity,id,station,stock,price):
        system,x={"a":("Steel System",10),"b":("Titanium System",11),"c":("Both System",12)}.get(id,("Silver System",15))
        return {"commodity":commodity,"marketId":id,"stationName":station,"systemName":system,"stationType":"Orbis Starport",
                "carrier":False,"qualifies":True,"maxLandingPadSize":3,"supply":stock,"buyPrice":price,"distanceLy":x,
                "systemX":x,"systemY":0,"systemZ":0,"systemCoordsSource":"spansh","systemAddress":str(x),
                "distanceFromSystem":"Diaba","observedAt":(now-timedelta(minutes=5)).isoformat(),"source":"Synthetic"}
    def response(request):
        args={k:v[0] for k,v in parse_qs(urlparse(request.url).query).items()}
        requests.append(args)
        commodity=args["commodity"]
        assert args["direction"]=="buy" and args["carrierMode"]=="exclude" and args["minPad"]=="3"
        assert args["radiusLy"]=="100" and args["maxAgeMinutes"]=="1440" and args["limit"]=="100"
        assert commodity!="Aluminium"
        if commodity=="Gold" and fail_gold[0]:return {"ok":False,"error":"fixture unavailable"}
        results={"Steel":[observation("Steel","a","Steel Depot",1000,90),observation("Steel","c","Both Depot",1000,100)],
                 "Titanium":[observation("Titanium","b","Titanium Depot",1000,80),observation("Titanium","c","Both Depot",1000,100)],
                 "Silver":[observation("Silver",f"silver-{i:02}",f"Silver Depot {i:02}",1,1) for i in range(30)]}.get(commodity,[])
        q={**args,**{k:int(args[k]) for k in ("radiusLy","maxAgeMinutes","minPad","minVolume","price","limit")},
           "radiusLimited":True,"rareCommodity":False,"rareSourceSearch":False}
        return {"ok":True,"query":q,"fetchedAt":now.isoformat(),"results":results,"partial":commodity=="Copper"}
    s.data["/api/trade-market/search"]=response
    op.locator('[name="confirmed"]').check()
    search.click()
    expect(search).to_have_text("Search next 1")
    expect(status).to_contain_text("4/5 commodity searches attempted")
    assert len(requests)==4
    expect(comparison).to_contain_text("86,000 Cr")
    expect(comparison).to_contain_text("100,000 Cr")
    expect(comparison).to_contain_text("14,000 Cr")
    expect(suppliers).to_contain_text("Both Depot")
    expect(suppliers).to_contain_text("1 station-only load(s)")
    expect(op.locator("[data-mixed-summary]")).to_contain_text("60 t not allocated")
    expect(op.locator("[data-mixed-coverage]")).to_contain_text("Limited/partial result")
    expect(op.locator("[data-mixed-retry]")).to_be_visible()
    # Build against the selected proposal without any further market requests.
    op.locator("[data-mixed-choice]").select_option("price")
    itinerary=op.locator("[data-mixed-itinerary]")
    build=itinerary.locator("[data-itinerary-build]")
    route_status=itinerary.locator("[data-itinerary-status]")
    route_groups=itinerary.locator("[data-itinerary-groups]")
    route_comparison=itinerary.locator("[data-itinerary-comparison]")
    itinerary.locator("[data-itinerary-name]").fill("Return Hub")
    for coord in ("x","y","z"):
        itinerary.locator(f"[data-itinerary-{coord}]").fill("0")
    build.click()
    expect(route_status).to_contain_text("22 ly total")
    expect(route_status).to_contain_text("60 t remains unallocated")
    expect(route_comparison).to_contain_text("42 ly total geometric distance")
    expect(route_groups).to_contain_text("Steel 600 t")
    expect(route_groups).to_contain_text("Titanium 400 t")
    expect(route_groups.locator(".operation-card")).to_have_count(1)
    assert len(requests)==4
    p.evaluate("""() => Object.defineProperty(navigator, 'clipboard', {configurable:true,value:{writeText:async text=>{window.copiedItinerary=text;}}})""")
    itinerary.locator("[data-itinerary-copy]").click()
    expect(itinerary.locator("[data-itinerary-copy-status]")).to_contain_text("copied")
    copied=p.evaluate("window.copiedItinerary")
    assert "Steel Depot / Steel System: Steel 600 t" in copied and "Titanium Depot / Titanium System: Titanium 400 t" in copied,copied
    route_groups.locator("[data-itinerary-scout]").click()
    expect(itinerary.locator("[data-itinerary-copy-status]")).to_contain_text("Load copied")
    selected=p.evaluate("JSON.parse(window.copiedItinerary)")
    assert selected["version"]==2 and selected["loads"]==1 and selected["stageTotal"]==1000,selected
    assert selected["destination"]=="Return Hub" and len(selected["pickup"]["stops"])==2,selected
    assert {r["commodity"]:r["tons"] for r in selected["firstLoad"]}=={"Steel":600,"Titanium":400}
    assert len(requests)==4
    # Without complete coordinates use quantity-only grouping, never fake ly.
    itinerary.locator("[data-itinerary-x]").fill("")
    expect(route_groups).to_be_empty()
    build.click()
    expect(route_status).to_contain_text("Quantity-only grouping")
    expect(route_comparison).to_contain_text("Geometric distance unavailable")
    itinerary.locator("[data-itinerary-name]").fill("Steel System")
    for coord in ("x","y","z"):
        itinerary.locator(f"[data-itinerary-{coord}]").fill("")
    build.click()
    expect(route_status).to_contain_text("2 ly total")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
    itinerary.screenshot(path=str(out/f"mixed-itinerary-{size[0]}.png"),animations="disabled")
    # Changing purchase proposal or starting another search batch invalidates
    # the calculated itinerary without silently recomputing it.
    op.locator("[data-mixed-choice]").select_option("consolidated")
    expect(route_groups).to_be_empty()
    build.click()
    expect(route_groups).to_contain_text("Both Depot")
    search.click()
    expect(search).to_have_text("Refresh supplier search")
    assert len(requests)==5
    expect(route_groups).to_be_empty()
    fail_gold[0]=False
    op.locator("[data-mixed-retry]").click()
    expect(op.locator("[data-mixed-retry]")).to_be_hidden()
    expect(search).to_be_enabled()
    assert len(requests)==6
    op.locator("[data-mixed-choice]").select_option("price")
    expect(suppliers).to_contain_text("Steel Depot")
    expect(suppliers).to_contain_text("Titanium Depot")
    expect(suppliers).not_to_contain_text("Both Depot")
    expect(op.locator("[data-mixed-page-status]")).to_have_text("1–20 of 32 suppliers")
    expect(suppliers.locator(".operation-card")).to_have_count(20)
    op.locator("[data-mixed-next]").click()
    expect(op.locator("[data-mixed-page-status]")).to_have_text("21–32 of 32 suppliers")
    expect(suppliers.locator(".operation-card")).to_have_count(12)
    op.locator("[data-mixed-prev]").click()
    expect(suppliers).to_contain_text("Steel Depot")
    assert len(requests)==6
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
    op.locator("[data-mixed-sourcing]").screenshot(path=str(out/f"mixed-suppliers-{size[0]}.png"),animations="disabled")
    # Deliberately ignore abort in the fake response to verify generation checks.
    p.evaluate("""() => {
      const fetcher=window.fetch;
      window.fetch=(url,options)=>String(url).startsWith('/api/trade-market/search?')
        ?new Promise(resolve=>{window.finishMixed=()=>resolve({ok:true,json:async()=>({ok:false})})})
        :fetcher(url,options);
    }""")
    search.click()
    expect(op.locator("[data-mixed-stop]")).to_be_visible()
    p.wait_for_function("typeof window.finishMixed==='function'")
    ctx.locator('[name="near"]').fill("New reference")
    expect(search).to_have_text("Find combined suppliers")
    p.evaluate("window.finishMixed()")
    expect(comparison).to_be_empty()
    expect(op.locator("[data-mixed-coverage]")).to_be_empty()
    expect(status).to_contain_text("0/5 commodity searches attempted")
    op.locator('[name="confirmed"]').uncheck()
    expect(search).to_be_disabled()
    assert len(requests)==6
    s.valid();s.close()
    print(f"Combined suppliers passed at {size[0]}px: bounded batches, partial/failure/retry, cost/current stock, choice, no passive search and late-response reset.")

def verify_timeout(browser,url):
    s=Scenario(browser,url,SIZES[0],modes={FEEDS["carriers"]:"hold",FEEDS["frontier"]:"denied"},clock=True)
    p=s.page;state(p,"orders","ready");state(p,"frontier","error")
    expect(p.locator("[data-frontier-card-status]")).to_contain_text("member access unavailable")
    assert not visible(p,"[data-frontier-sync]") and not visible(p,"[data-frontier-connect]")
    state(p,"carriers","loading");p.clock.run_for(16000);state(p,"carriers","error")
    show_logistics(p)
    s.modes.pop(FEEDS["carriers"],None);p.locator('[data-feed-retry="carriers"]').click()
    state(p,"carriers","ready")
    show_workspace(p,"connections")
    s.modes.pop(FEEDS["frontier"],None);p.locator('[data-feed-retry="frontier"]').first.click()
    state(p,"frontier","ready");expect(p.locator("[data-frontier-card-badge]")).to_have_text("Connected")
    assert s.calls[FEEDS["orders"]]==1 and s.calls[FEEDS["carriers"]]==2 and s.calls[FEEDS["frontier"]]==2
    s.valid();s.close()

def verify_dock_market_controls(browser,url):
    for size in (SIZES[0],SIZES[-1]):
        s=Scenario(browser,url,size,modes={FEEDS["frontier"]:"hold"})
        p=s.page
        state(p,"frontier","loading")
        prefs={"available":True,"enabled":False,"authorizedAt":"fixture"}
        s.data[FEEDS["frontier"]]["dockMarkets"]=prefs
        s.release(FEEDS["frontier"])
        settled(s)
        show_workspace(p,"connections")
        requests=[]
        def change(route):
            req=route.request
            assert req.method=="POST" and req.headers["x-mongrels-request"]=="mongrel-frontier"
            assert req.post_data_json=={"enabled":not prefs["enabled"],"authorizedAt":"fixture"}
            requests.append(req.post_data_json["enabled"])
            if len(requests)==3:
                return route.fulfill(status=503,json={"ok":False})
            prefs.update(enabled=requests[-1],last=None)
            route.fulfill(json={"ok":True,"dockMarkets":prefs})
        p.route("**/api/frontier/dock-markets",change)
        toggle=p.locator("[data-dock-toggle]")
        status=p.locator("[data-dock-result]")
        expect(toggle).to_have_text("Enable automatic prices")
        toggle.click()
        expect(toggle).to_have_text("Disable automatic prices")
        expect(status).to_contain_text("Waiting for the next eligible")
        prefs["last"]={"station":"<b>Fixture Terminal</b>","attempt":"2026-01-01T11:00:00Z","result":"stored","commodityCount":42}
        p.locator("[data-dock-refresh]").click()
        expect(status).to_contain_text("<b>Fixture Terminal</b>")
        assert status.locator("b").count()==0
        expect(status).to_contain_text("42 commodities updated")
        toggle.click()
        expect(status).to_contain_text("Off.")
        toggle.click()
        expect(status).to_contain_text("Change unconfirmed")
        expect(toggle).to_be_hidden()
        p.locator("[data-dock-refresh]").click()
        expect(toggle).to_be_visible()
        assert requests==[True,False,True]
        s.valid()
        s.close()
    print("Dock price opt-in, receipt refresh, disable and failure recovery passed")

def verify_public_dock_controls(browser,url):
    for size in (SIZES[0],SIZES[-1]):
        s=Scenario(browser,url,size,modes={FEEDS["frontier"]:"hold"})
        p=s.page
        prefs={"available":True,"enabled":False,"authorizedAt":"fixture"}
        state(p,"frontier","loading")
        s.data[FEEDS["frontier"]].update(dockPublic=prefs,
            dockMarkets={"available":True,"enabled":False,"authorizedAt":"fixture"},
            dockEquipment={"available":True,"enabled":False,"authorizedAt":"fixture"})
        s.release(FEEDS["frontier"])
        settled(s)
        show_workspace(p,"connections")
        changes=[]
        def change(route):
            req=route.request
            assert req.method=="POST" and req.post_data_json=={
                "service":"public","enabled":not prefs["enabled"],"authorizedAt":"fixture"}
            changes.append(req.post_data_json["enabled"])
            prefs.update(enabled=changes[-1],last=None)
            route.fulfill(json={"ok":True,"dockPublic":prefs})
        p.route("**/api/frontier/dock-markets",change)
        toggle=p.locator("[data-public-toggle]")
        status=p.locator("[data-public-result]")
        expect(toggle).to_have_text("Enable public EDDN on docking")
        expect(p.locator("[data-dock-public]")).to_contain_text("Community data (EDDN) enabled")
        assert changes==[]
        toggle.click()
        expect(toggle).to_have_text("Disable public EDDN on docking")
        expect(status).to_contain_text("with Scout EDDN enabled")
        expect(p.locator("[data-dock-toggle]")).to_have_text("Enable automatic prices")
        expect(p.locator("[data-equipment-toggle]")).to_have_text("Enable inventory reports")
        prefs["last"]={"station":"<b>Fixture</b>","attempt":"2026-12-30T11:00:00Z","result":"accepted","commodityCount":42}
        p.locator("[data-public-refresh]").click()
        expect(status).to_contain_text("EDDN accepted 42 commodities")
        expect(status).to_contain_text("<b>Fixture</b>")
        assert status.locator("b").count()==0
        prefs["last"]["result"]="direct_market"
        p.locator("[data-public-refresh]").click()
        expect(status).to_contain_text("Check the Scout EDDN receipt")
        toggle.click()
        expect(status).to_contain_text("Off.")
        assert changes==[True,False]
        s.valid();s.close()
    print("Public EDDN dock opt-in, independent controls, external gateway receipt and disable passed")


def verify_station_stock(browser,url):
    for size in (SIZES[0],SIZES[2],SIZES[-1]):
        s=Scenario(browser,url,size,modes={FEEDS["frontier"]:"hold"})
        p=s.page
        prefs={"available":True,"enabled":False,"authorizedAt":"fixture"}
        state(p,"frontier","loading")
        s.data[FEEDS["frontier"]].update(dockEquipment=prefs,
            dockMarkets={"available":True,"enabled":True,"authorizedAt":"fixture"})
        s.release(FEEDS["frontier"])
        settled(s)
        show_workspace(p,"connections")
        changes=[]
        def change(route):
            req=route.request
            assert req.method=="POST" and req.post_data_json=={"service":"equipment","enabled":not prefs["enabled"],"authorizedAt":"fixture"}
            changes.append(req.post_data_json["enabled"])
            prefs.update(enabled=changes[-1],last=None)
            route.fulfill(json={"ok":True,"dockEquipment":prefs})
        p.route("**/api/frontier/dock-markets",change)
        toggle=p.locator("[data-equipment-toggle]")
        toggle.click()
        expect(toggle).to_have_text("Disable inventory reports")
        expect(p.locator("[data-dock-toggle]")).to_have_text("Disable automatic prices")
        prefs["last"]={"station":"Fixture Terminal","attempt":"2026-01-01T11:00:00Z","result":"stored","ships":2,"modules":45}
        p.locator("[data-equipment-refresh]").click()
        expect(p.locator("[data-equipment-result]")).to_contain_text("2 ships · 45 modules reported")
        toggle.click()
        expect(toggle).to_have_text("Enable inventory reports")
        assert changes==[True,False]
        trade_fixture(s)
        searches=[]
        def lookup(route):
            from urllib.parse import parse_qs
            assert route.request.method=="GET"
            params=parse_qs(urlparse(route.request.url).query)
            searches.append(params)
            ship=params["kind"]==["ships"]
            route.fulfill(json={"ok":True,"label":"Panther Clipper Mk II" if ship else "5A Frame Shift Drive (SCO)",
              "stations":[{"station":"<b>Fixture Terminal</b>","system":"Diaba","pad":3,
                           "observedAt":"2026-12-30T12:01:02Z"}] if ship else [],"more":False})
        p.route("**/api/frontier/station-stock?*",lookup)
        p.locator("[data-dock-equipment] a").click()
        expect(p.locator('[data-trade-workspaces]')).to_have_attribute('data-trade-active','equipment')
        form=p.locator("[data-stock-form]")
        status=p.locator("[data-stock-status]")
        expect(status).to_contain_text("Choose an item")
        assert not searches
        form.locator('[name=filter]').fill("Panther")
        form.locator('[name=pad]').select_option("3")
        form.locator('[name=system]').fill("Diaba")
        form.locator("button").click()
        expect(status).to_contain_text("Panther Clipper Mk II")
        results=p.locator("[data-stock-results]")
        expect(results).to_contain_text("<b>Fixture Terminal</b>")
        expect(results).to_contain_text("Large pad")
        assert results.locator("b").count()==0
        assert searches==[{"kind":["ships"],"item":["panthermkii"],"system":["Diaba"],"pad":["3"]}]
        form.locator('[name=kind]').select_option("modules")
        expect(results).to_be_empty()
        form.locator('[name=filter]').fill("5a fsd")
        expect(form.locator('[name=item] option')).to_have_count(3)
        form.locator('[name=item]').select_option("int_hyperdrive_overcharge_size5_class5")
        form.locator("button").click()
        expect(status).to_contain_text("No recent matching reports")
        assert len(searches)==2 and searches[1]["item"]==["int_hyperdrive_overcharge_size5_class5"]
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+2")
        trade_nav(p,"overview")
        p.locator('.trade-tool-card[data-trade-link="equipment"]').click()
        expect(form).to_be_visible()
        assert len(searches)==2
        s.valid()
        s.close()
    print("Shipyard and outfitting consent, mobile and desktop finder, variant selection and safe results passed")

def verify_frontier_reconnect(browser,url):
    # A stale "connected" record must lead to the same OAuth flow as the
    # explicit Connect action, without redirecting on unrelated failures.
    s=Scenario(browser,url,SIZES[0])
    p=s.page;settled(s);show_workspace(p,"connections")
    login=[]
    def auth_login(route):
        login.append(route.request.url)
        route.fulfill(body="Synthetic Frontier login",content_type="text/plain")
    p.route("**/api/frontier/login",auth_login)
    p.route("**/api/frontier/sync",lambda route:route.fulfill(status=401,json={"ok":False,"error":"frontier_reauthorization_required"}))
    p.locator("[data-frontier-sync]").click()
    p.wait_for_url("**/api/frontier/login")
    assert len(login)==1,login
    s.valid();s.close()
    s=Scenario(browser,url,SIZES[0],modes={FEEDS["frontier"]:"hold"})
    p=s.page;state(p,"frontier","loading")
    s.data[FEEDS["frontier"]]["requiresReauthorization"]=True
    s.release(FEEDS["frontier"])
    state(p,"frontier","ready");show_workspace(p,"connections")
    expect(p.locator("[data-frontier-card-badge]")).to_have_text("Reconnect required")
    expect(p.locator("[data-frontier-card-connect]")).to_have_text("Reconnect Elite")
    assert not visible(p,"[data-frontier-sync]")
    s.valid();s.close()
    print("Frontier manual reconnect and stale-connected badge passed")

def verify_roles(browser,url):
    for access in ("public","no_access","member","officer","site_admin"):
        s=Scenario(browser,url,SIZES[1],access=access,onboarding=access=="member")
        p=s.page
        if access in ("public","no_access"):
            expect(p.locator("[data-auth-status]")).to_have_text("Ready for Discord authentication")
            assert not visible(p,"[data-auth-profile]")
            assert visible(p,".member-hero")
            assert sum(s.calls[path] for path in FEEDS.values())==0,s.calls
        else:
            settled(s)
            assert not visible(p,".member-hero")
            assert not visible(p,"#member-officer-tools")
            assert visible(p,"[data-dashboard-officer-link]")== (access in ("officer","site_admin"))
            assert visible(p,'.member-admin-shortcut a[href="../wolf-bgs/"]')==(access=="site_admin")
            if access=="member":
                expect(p.locator("[data-new-member-onboarding]")).to_be_visible()
                assert p.locator("[data-onboarding-profile]").is_checked()
            if access in ("officer","site_admin"):
                show_workspace(p,"officer")
                assert visible(p,"#member-officer-tools")
            assert s.calls["/api/auth/session"]==3,s.calls
        s.valid();s.close()
    s=Scenario(browser,url,SIZES[0],callback=True)
    settled(s)
    assert s.calls[FEEDS["orders"]]==1 and s.calls["/api/auth/session"]>=3,s.calls
    s.valid();s.close()


def verify_current_operations(browser,url,size):
    """Current work excludes closed posts and each shortcut leads to the relevant workspace."""
    s=Scenario(browser,url,size,modes={FEEDS["orders"]:"hold",FEEDS["projects"]:"hold"})
    p=s.page
    for _ in range(100):
        if all(FEEDS[key] in s.held for key in ("orders","projects")):break
        p.wait_for_timeout(25)
    order_payload=s.data[FEEDS["orders"]]
    order_payload["orders"]=[
        *[{"task":f"Archived task {status}","status":status} for status in
          ("Complete"," completed ","closed","cancelled","canceled","inactive")],
        *[{"task":f"Outstanding task {i}","status":"Active","system":"Diaba"} for i in range(4)],
    ]
    project_payload=s.data[FEEDS["projects"]]
    project_payload["items"]=[
        {"id":"live-project","kind":"project","title":"Live project","status":"active","official":True},
        {"id":"planned-event","kind":"event","title":"Planned event","status":"planning","official":True},
        {"id":"cancelled-event","kind":"event","title":"Cancelled event","status":"cancelled"},
        {"id":"paused-project","kind":"project","title":"Paused project","status":"paused"},
        {"id":"complete-project","kind":"project","title":"Completed project","status":"complete"},
    ]
    s.release(FEEDS["orders"]);s.release(FEEDS["projects"])
    state(p,"orders","ready");state(p,"projects","ready")
    expect(p.locator("[data-dashboard-orders-count]")).to_have_text("4 Outstanding")
    orders=p.locator("[data-dashboard-orders-preview]")
    expect(orders.locator(".member-order-preview-row")).to_have_count(3)
    expect(orders).to_contain_text("+1 more outstanding task")
    expect(orders).not_to_contain_text("Archived task")
    expect(p.locator("[data-dashboard-projects-count]")).to_have_text("2 Open")
    projects=p.locator("[data-dashboard-projects-preview]")
    expect(projects.locator(".member-order-preview-row")).to_have_count(2)
    expect(projects).to_contain_text("Planned")
    expect(projects).not_to_contain_text("Cancelled event")
    expect(projects).not_to_contain_text("Paused project")
    expect(projects.locator('a[href="../projects/#project-live-project"]')).to_be_visible()
    expect(projects.locator('a[href="../projects/?view=events#event-planned-event"]')).to_be_visible()
    expect(p.locator('#projects-events a[href="../projects/?view=events#project-list"]')).to_be_visible()
    assert p.evaluate("""()=> {
        const projects=document.getElementById('projects-events'),
              tools=document.querySelector('.member-tool-dock'),
              rewards=document.getElementById('member-rewards');
        return Boolean(projects.compareDocumentPosition(tools)&Node.DOCUMENT_POSITION_FOLLOWING)
            &&Boolean(tools.compareDocumentPosition(rewards)&Node.DOCUMENT_POSITION_FOLLOWING);
    }""")
    expect(p.locator('.member-tool-dock a[href="../pathway/"]')).to_contain_text("My Pathway")
    p.locator('.member-tool-dock a[href="#logistics-boards"]').click()
    expect(p.locator('[data-auth-profile]')).to_have_attribute("data-logistics-active","boards")
    expect(p.locator("#logistics-boards")).to_be_visible()
    show_workspace(p,"overview")
    # Follow a real event deep link rather than relying on the default project filter.
    projects.locator('a[href="../projects/?view=events#event-planned-event"]').click()
    expect(p).to_have_url(__import__("re").compile(r"/projects/\?view=events#event-planned-event$"))
    expect(p.locator("#event-planned-event")).to_be_visible()
    s.valid();s.close()

    # Closed-only and empty are not a connection failure or a current task count.
    s=Scenario(browser,url,size,modes={FEEDS["orders"]:"hold",FEEDS["projects"]:"hold"})
    p=s.page
    for _ in range(100):
        if all(FEEDS[key] in s.held for key in ("orders","projects")):break
        p.wait_for_timeout(25)
    s.data[FEEDS["orders"]]["orders"]=[{"task":"Completed task","status":"Completed"}]
    s.data[FEEDS["projects"]]["items"]=[{"title":"Cancelled event","kind":"event","status":"cancelled"}]
    s.release(FEEDS["orders"]);s.release(FEEDS["projects"])
    state(p,"orders","ready");state(p,"projects","ready")
    expect(p.locator("[data-dashboard-orders-count]")).to_have_text("No Outstanding Tasks")
    expect(p.locator("[data-dashboard-orders-preview]")).to_be_empty()
    expect(p.locator("[data-dashboard-projects-count]")).to_have_text("No Open Posts")
    expect(p.locator("[data-dashboard-projects-preview]")).to_be_empty()
    s.valid();s.close()
    print(f"Current operations passed at {size[0]}px: action counts, closed-only state, direct event and job-board links.")


def verify_event_schedule_access(browser,url,size):
    """UTC remains authoritative; the local day/time reflects the event's own DST."""
    s=Scenario(browser,url,size,timezone_id="America/Chicago");p=s.page
    p.clock.set_fixed_time(datetime(2027,1,2,12,0,tzinfo=timezone.utc))
    def event(id,day="",clock="",status="active"):
        return {"id":id,"kind":"event","status":status,"title":"Synthetic "+id,
                "deadline":day,"eventTime":clock,"rsvp":{"open":True,"counts":{},"roster":{}}}
    s.data[FEEDS["projects"]]["items"]=[
        event("past","2027-01-01","18:00"),event("late","2027-01-03","18:00"),
        event("date-only","2027-01-03"),event("undated"),event("early","2027-01-03","01:30"),
        event("spring","2027-03-14","08:15"),event("closed","2027-01-03","00:00","cancelled"),
        event("invalid","2027-02-30","16:00"),
        {"id":"regular","kind":"project","status":"active","title":"Synthetic project","deadline":"2027-01-03"},
    ]
    p.goto(url+"/projects/?view=events#event-early",wait_until="domcontentloaded")
    expect(p.locator('[data-projects-board]')).to_be_visible()
    expect(p.locator('[data-project-filter="events"]')).to_have_class(__import__("re").compile(r"active"))
    expect(p.locator('[data-project-count-events]')).to_have_text("4")
    cards=p.locator('[data-project-grid] .project-card')
    expect(cards).to_have_count(7)
    ids=cards.evaluate_all("(cards)=>cards.map(card=>card.id)")
    assert ids[:4]==["event-early","event-late","event-date-only","event-spring"],ids
    assert set(ids[4:6])=={"event-undated","event-invalid"} and ids[-1]=="event-past",ids
    early=p.locator("#event-early")
    expect(early).to_be_in_viewport()
    expect(early.locator('[data-event-utc]')).to_have_attribute("datetime","2027-01-03T01:30:00.000Z")
    expect(early.locator('[data-event-utc]')).to_contain_text("01:30 UTC")
    expect(early.locator('[data-event-utc]')).to_contain_text("3 Jan 2027")
    expect(early.locator('[data-event-local]')).to_contain_text("Jan 2")
    expect(early.locator('[data-event-local]')).to_contain_text("19:30")
    expect(early.locator('[data-event-local]')).to_contain_text("CST")
    spring=p.locator("#event-spring")
    expect(spring.locator('[data-event-local]')).to_contain_text("03:15")
    expect(spring.locator('[data-event-local]')).to_contain_text("CDT")
    expect(p.locator('#event-date-only .event-date')).to_contain_text("Time not set")
    expect(p.locator('#event-date-only [data-event-local]')).to_have_count(0)
    expect(p.locator('#event-undated .event-date')).to_contain_text("Date not set")
    expect(p.locator('#event-invalid .event-date')).to_contain_text("Date unavailable")
    expect(p.locator('#event-past .event-date')).to_contain_text("Start time passed")
    expect(p.locator('#event-past [data-event-rsvp-choice="going"]')).to_be_enabled()
    expect(p.locator('#event-closed')).to_have_count(0)
    # Existing refresh notices a start-time boundary without changing the event or RSVP.
    p.clock.set_fixed_time(datetime(2027,1,3,2,0,tzinfo=timezone.utc))
    expect(p.locator('[data-project-count-events]')).to_have_text("3",timeout=8000)
    expect(p.locator('#event-early .event-date')).to_contain_text("Start time passed")
    expect(cards.first).to_have_attribute("id","event-late")
    p.locator('[data-project-filter="archive"]').click()
    expect(p.locator('#event-closed')).to_be_visible()
    p.locator('[data-project-filter="active"]').click()
    expect(p.locator('#project-regular .project-date-callout')).to_contain_text("Target Date")
    expect(p.locator('#project-regular [data-event-local]')).to_have_count(0)
    assert p.evaluate("document.documentElement.scrollWidth")<=size[0]+2
    s.valid();s.close()
    print(f"Event schedule passed at {size[0]}px: UTC/local rollover, DST, chronological open events, unchanged RSVP and archive.")


def verify_combat_assignment_access(browser,url,size):
    """Local filtering preserves existing contract rights and escort responses."""
    s=Scenario(browser,url,size);p=s.page
    bounty=FEEDS["bounties"]
    def contract(id,target,system,status="active",mine=False):
        return {"id":id,"target":target,"system":system,"status":status,"reward":"1M Cr",
                "reason":"Synthetic in-game contract","proof":"Synthetic proof","ownerName":"Synthetic poster",
                "isMine":mine,"canEdit":mine,"discord":{"linked":True}}
    s.data[bounty]={"ok":True,"viewer":{"access":"member"},"bounties":[
        contract("one","CMDR Alpha","Diaba"),contract("two","CMDR Beta","Sui Ren",mine=True),
        contract("three","CMDR Gamma","Diaba","claimed"),contract("four","CMDR Delta","Diaba","complete"),
    ]}
    p.goto(url+"/pvp/#bounty-board",wait_until="domcontentloaded")
    expect(p.locator('[data-bounty-board]')).to_be_visible()
    cards=p.locator('[data-bounty-grid] .bounty-card')
    search=p.locator('[data-bounty-search]')
    view=p.locator('[data-bounty-filter]')
    count=p.locator('[data-bounty-view-count]')
    expect(cards).to_have_count(2)
    expect(count).to_have_text("Showing 2 of 2")
    initial=s.calls[bounty]
    search.fill(" dIaBa ")
    expect(cards).to_have_count(1)
    expect(cards.first.locator("h3")).to_have_text("CMDR Alpha")
    expect(cards.first.locator(".bounty-edit-btn")).to_have_count(0)
    expect(cards.first.locator("[data-copy-system]")).to_be_enabled()
    expect(count).to_have_text("Showing 1 of 2")
    view.select_option("claimed")
    expect(cards.first.locator("h3")).to_have_text("CMDR Gamma")
    expect(count).to_have_text("Showing 1 of 1")
    search.fill("not a contract")
    expect(p.locator('[data-bounty-empty-title]')).to_have_text("No matching contracts.")
    expect(count).to_have_text("Showing 0 of 1")
    p.locator('[data-bounty-search-clear]').click()
    expect(search).to_have_value("")
    expect(cards).to_have_count(1)
    view.select_option("mine")
    search.fill("beta")
    expect(cards.first.locator("h3")).to_have_text("CMDR Beta")
    expect(cards.first.locator(".bounty-edit-btn")).to_be_enabled()
    assert s.calls[bounty]==initial
    assert p.evaluate("document.documentElement.scrollWidth")<=size[0]+2
    s.valid();s.close()

    s=Scenario(browser,url,size);p=s.page
    escort="/api/combat-escort"
    def request(id,urgency="routine",status="open",mine=False,response=""):
        return {"id":id,"title":"Synthetic "+id,"status":status,"urgency":urgency,"ownerName":"Synthetic CMDR",
                "system":"Diaba","objective":"Synthetic escort objective","timing":"Now","isMine":mine,"canManage":mine,
                "updatedAt":"2027-01-02T11:00:00Z","responses":{"available":["Synthetic volunteer"] if response=="available" else [],
                    "onMyWay":["Synthetic volunteer"] if response=="on_my_way" else [],"total":1 if response else 0,"current":response}}
    s.data[escort]={"ok":True,"viewer":{"access":"member","id":"synthetic-id"},"discord":{"configured":True},"items":[
        request("routine"),request("responding","priority",response="on_my_way"),
        request("mine",mine=True),request("urgent","immediate"),request("closed","immediate","complete"),
    ]}
    p.goto(url+"/escort/",wait_until="domcontentloaded")
    expect(p.locator('[data-escort-app]')).to_be_visible()
    rows=p.locator('[data-escort-board] .escort-card')
    expect(rows).to_have_count(4)
    expect(rows.first).to_have_attribute("id","request-urgent")
    expect(rows.first.locator('[data-escort-action="available"]')).to_be_enabled()
    assert p.evaluate("""()=>document.querySelector('[data-escort-board]').compareDocumentPosition(document.querySelector('[data-escort-form]'))&Node.DOCUMENT_POSITION_FOLLOWING""")
    expect(p.locator('[data-escort-view-count]')).to_have_text("4 requests")
    reads=s.calls[escort]
    p.locator('[data-escort-filter="responding"]').click()
    expect(rows).to_have_count(1)
    expect(rows.first).to_have_attribute("id","request-responding")
    expect(rows.first.locator('[data-escort-action="on_my_way"]')).to_have_class(__import__("re").compile("btn-primary"))
    expect(rows.first.locator('[data-escort-action="withdraw"]')).to_be_enabled()
    p.locator('[data-escort-filter="mine"]').click()
    expect(rows).to_have_count(1)
    expect(rows.first).to_have_attribute("id","request-mine")
    expect(rows.first.locator('[data-escort-action="available"]')).to_have_count(0)
    expect(rows.first.locator('[data-escort-action="complete"]')).to_be_enabled()
    p.locator('[data-escort-filter="all"]').click()
    expect(rows).to_have_count(5)
    expect(rows.last).to_have_attribute("id","request-closed")
    expect(rows.last.locator('[data-escort-action]')).to_have_count(0)
    assert s.calls[escort]==reads
    p.locator('[data-escort-app] a[href="#request-form"]').click()
    expect(p).to_have_url(__import__("re").compile(r"#request-form$"))
    expect(p.locator('#request-form')).to_be_in_viewport()
    draft=p.locator('[data-escort-form] input[name="system"]')
    draft.fill("Synthetic unsaved system")
    p.locator('[data-escort-filter="responding"]').click()
    refresh=p.locator('[data-escort-refresh]')
    s.modes[escort]="http"
    refresh.click()
    expect(p.locator('[data-escort-refresh-status]')).to_contain_text("Showing last loaded requests")
    expect(rows).to_have_count(1)
    expect(draft).to_have_value("Synthetic unsaved system")
    s.modes.pop(escort)
    s.data[escort]["items"]=[request("urgent","immediate"),request("routine"),request("mine",mine=True)]
    refresh.click()
    expect(p.locator('[data-escort-refresh-status]')).to_have_text("Requests refreshed.")
    expect(p.locator('[data-escort-filter="responding"]')).to_have_attribute("aria-pressed","true")
    expect(p.locator('[data-escort-empty-title]')).to_have_text("No open escort responses.")
    expect(draft).to_have_value("Synthetic unsaved system")
    p.locator('[data-escort-filter="open"]').click()
    expect(rows).to_have_count(3)
    expect(rows.first).to_have_attribute("id","request-urgent")
    assert s.calls[escort]==reads+2
    assert p.evaluate("document.documentElement.scrollWidth")<=size[0]+2
    s.modes[escort]="denied";refresh.click()
    expect(p.locator('[data-escort-gate]')).to_be_visible()
    expect(p.locator('[data-escort-app]')).to_be_hidden()
    expect(rows).to_have_count(0)
    s.valid();s.close()
    print(f"Combat assignment access passed at {size[0]}px: Commander/system search, status/ownership, urgent requests, response filters, refresh recovery and authorization.")


def verify_focused_workspaces(browser,url,size,out):
    """Workspace switching must not reload the document, discard plans or issue reads."""
    s=Scenario(browser,url,size)
    p=s.page;settled(s)
    dashboard=p.locator("[data-auth-profile]")
    expect(dashboard).to_have_attribute("data-portal-active","overview")
    expect(dashboard.locator("[data-portal-view]:not([data-portal-inactive])")).to_have_count(1)
    expect(p.locator("[data-overview-connection-status]")).to_have_text("Connected")
    expect(p.locator("[data-overview-connection]")).to_have_attribute("data-connection-state","connected")
    before=s.calls.copy()
    p.locator('.member-tool-dock a[href="#wing-mining-planner"]').click()
    expect(dashboard).to_have_attribute("data-logistics-active","wing")
    wing=p.locator("#wing-mining-planner")
    expect(wing).to_be_visible()
    expect(wing).to_have_attribute("open","")
    wing.locator("[data-wmm-mode]").select_option("manual")
    form=wing.locator("[data-wmm-manual-form]")
    form.locator('[name="reference"]').fill("Unsubmitted workspace draft")
    form.locator('[name="commodity"]').fill("Gold")
    p.locator("[data-hauling-capacity]").fill("1234")
    wing.evaluate("e=>{e.dataset.workspaceRetained='yes'}")
    show_logistics(p,"mixed")
    expect(wing).not_to_be_visible()
    expect(dashboard.locator("[data-logistics-pane]:not([data-portal-inactive])")).to_have_count(1)
    p.locator("a.command-portal-link").click()
    expect(dashboard).to_have_attribute("data-portal-active","overview")
    expect(p.locator("[data-portal-resume]")).to_have_text("Return to Mixed cargo")
    show_workspace(p,"personal")
    expect(p.locator("#my-pathway")).to_be_visible()
    show_workspace(p,"connections")
    expect(p.locator("#mongrel-scout-setup")).to_be_visible()
    p.evaluate("location.hash='member-officer-tools'")
    expect(dashboard).to_have_attribute("data-portal-active","overview")
    expect(p.locator("[data-workspace-notice]")).to_contain_text("not available")
    expect(p.locator("#member-officer-tools")).not_to_be_visible()
    show_logistics(p,"wing")
    expect(p.locator("[data-workspace-notice]")).not_to_be_visible()
    expect(form.locator('[name="reference"]')).to_have_value("Unsubmitted workspace draft")
    expect(form.locator('[name="commodity"]')).to_have_value("Gold")
    expect(wing).to_have_attribute("data-workspace-retained","yes")
    expect(p.locator("[data-hauling-capacity]")).to_have_value("1234")
    p.evaluate("location.hash='logistics-cargo-capacity'")
    expect(dashboard).to_have_attribute("data-logistics-active","wing")
    p.evaluate("history.back()")
    expect(p).to_have_url(__import__("re").compile(r"#wing-mining-planner$"))
    expect(wing).to_be_visible()
    p.evaluate("history.forward()")
    expect(p).to_have_url(__import__("re").compile(r"#logistics-cargo-capacity$"))
    expect(wing).to_be_visible()
    assert s.calls==before,(s.calls,before)
    # Real login/setup return compatibility parameter is consumed just once.
    p.goto(url+"/member/?section=live-scout-setup",wait_until="domcontentloaded")
    settled(s);expect(dashboard).to_have_attribute("data-portal-active","connections")
    expect(p).to_have_url(__import__("re").compile(r"/member/#live-scout-setup$"))
    show_workspace(p,"overview")
    expect(dashboard).to_have_attribute("data-portal-active","overview")
    expect(p.locator("[data-portal-resume]")).not_to_be_visible()
    s.valid();s.close()
    print(f"Focused Member Portal passed at {size[0]}px: role gate, direct tools, draft retention, same-page portal link, history and one-shot Scout return.")

def verify_command_navigation(browser,url,output):
    """Shared menu/finder renders actual destinations with role-aware discovery only."""
    from html.parser import HTMLParser
    import re
    class Ids(HTMLParser):
        def __init__(self):super().__init__();self.ids=set()
        def handle_starttag(self,tag,attrs):
            self.ids.update(v for k,v in attrs if k=="id")
    registry=(ROOT/"js/site.js").read_text(encoding="utf-8")
    entries=re.findall(r"\badd\('([^']+)','[^']+','([^']+)'",registry)
    assert len(entries)>=45 and len({key for key,_ in entries})==len(entries),entries
    for key,path in entries:
        if path.startswith("https://"):continue
        name,_,anchor=path.partition("#")
        file=ROOT/name/"index.html"
        assert file.is_file(),(key,path)
        if anchor:
            html=Ids();html.feed(file.read_text(encoding="utf-8"))
            assert anchor in html.ids,(key,path)
    def finder(p,query):
        p.get_by_role("button",name="Find a page or tool").click()
        box=p.locator(".command-finder")
        expect(box).to_be_visible()
        box.get_by_role("searchbox").fill(query)
        return box
    cases=[
        ("public",(390,844)),("no_access",(390,844)),("member",(320,740)),
        ("member",(390,844)),("member",(820,1180)),("officer",(1061,768)),
        ("site_admin",(1366,900)),("site_admin",(2560,1440))
    ]
    for access,size in cases:
        s=Scenario(browser,url,size,access=access)
        p=s.page;p.goto(url+"/",wait_until="domcontentloaded")
        expect(p.locator(".site-header-command")).to_be_visible()
        p.locator('link[data-navigation-v2]').evaluate("e=>e.sheet || new Promise(r=>e.addEventListener('load',r,{once:true}))")
        approved=access in ("member","officer","site_admin")
        expect(p.locator(".command-portal-link")).to_have_attribute("aria-label","Member Portal" if approved else "Member Login")
        if access!="public":expect(p.locator(".member-access-menu")).to_be_visible()
        # Header and actual homepage directory must fit, even at phone and ultrawide sizes.
        dims=p.evaluate("""() => {let h=document.querySelector('.nav-wrap-v2');return {w:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,header:h.scrollWidth,available:h.clientWidth};}""")
        assert dims["scroll"]<=dims["w"]+2 and dims["header"]<=dims["available"]+2,(access,size,dims)
        if size[0]>=1061:
            # Scroll width alone misses a brand label drawing underneath the next item.
            assert p.evaluate("""() => {
              const b=document.querySelector('.brand').getBoundingClientRect(),
                    t=document.querySelector('.brand-text strong').getBoundingClientRect(),
                    first=document.querySelector('.nav-links-v2>a').getBoundingClientRect();
              return b.right<=first.left+1&&t.right<=first.left+1;
            }"""),size
        if size[0]<=1060:
            p.locator("[data-menu-toggle]").click()
            p.locator('[data-nav-key="activities"] > summary').click()
            expect(p.locator('[data-nav-key="activities"]')).to_have_attribute("open","")
            expect(p.locator('[data-nav-destination="activities"]')).to_be_visible()
            p.locator('[data-nav-key="activities"] [data-nav-back]').click()
            expect(p.locator('[data-nav-key="command"] > summary')).to_be_visible()
            p.locator("[data-menu-toggle]").click()
        else:
            p.locator('[data-nav-key="activities"] > summary').hover()
            expect(p.locator('[data-nav-destination="activities"]')).to_be_visible()
            p.keyboard.press("Escape")
        before=s.calls.copy()
        box=finder(p,"wing mining")
        assert box.locator('[data-nav-destination="wing"]').count()==int(approved)
        box.get_by_role("searchbox").fill("Wolf BGS")
        assert box.locator('[data-nav-destination="wolf"]').count()==int(access=="site_admin")
        box.get_by_role("searchbox").fill("saved watches")
        assert box.locator('[data-nav-destination="watches"]').count()==int(access in ("officer","site_admin"))
        box.get_by_role("searchbox").fill("Rhino")
        expect(box.locator('[data-nav-destination="rhino"]')).to_be_visible()
        box.get_by_role("searchbox").fill("not_a_real_destination_739")
        expect(box.locator("[role=status]")).to_contain_text("No matching destinations")
        box.get_by_role("searchbox").fill("Platinum")
        expect(box.locator('[data-nav-destination="mining"]')).to_be_visible()
        assert box.locator('[data-nav-destination="commodity"]').count()==int(approved)
        assert s.calls==before,(before,s.calls)
        p.keyboard.press("Escape")
        expect(box).not_to_be_visible()
        expect(p.get_by_role("button",name="Find a page or tool")).to_be_focused()
        if approved and size[0] in (390,1366):
            p.screenshot(path=str(output/f"command-home-{size[0]}.png"))
            p.locator(".command-entry-section").scroll_into_view_if_needed()
            p.evaluate("document.querySelector('.command-entry-section').scrollIntoView({block:'start'})")
            p.screenshot(path=str(output/f"command-directory-{size[0]}.png"))
            p.evaluate("window.scrollTo(0,0)")
            p.keyboard.press("Control+k")
            expect(box).to_be_visible()
            box.get_by_role("searchbox").fill("wing mining")
            p.screenshot(path=str(output/f"command-finder-{size[0]}.png"))
            p.keyboard.press("ArrowDown")
            expect(box.locator('[data-nav-destination="wing"]')).to_be_focused()
            p.keyboard.press("Enter")
            expect(p).to_have_url(re.compile(r"/member/#wing-mining-planner$"))
            expect(p.locator("#wing-mining-planner")).to_have_attribute("open","")
            expect(p.locator("[data-auth-profile]")).to_be_visible()
            expect(p.locator(".command-portal-link")).to_have_attribute("aria-current","page")
            # Navigate within the current document without remounting planners.
            p.locator("#wing-mining-planner").evaluate("(e)=>{e.dataset.navTestRetain='yes'}")
            box=finder(p,"carrier staging")
            box.locator('[data-nav-destination="staging"]').click()
            expect(p.locator("#carrier-staging")).to_have_attribute("open","")
            expect(p.locator("#carrier-staging")).to_be_visible()
            expect(p.locator("#wing-mining-planner")).not_to_be_visible()
            expect(p.locator("#wing-mining-planner")).to_have_attribute("data-nav-test-retain","yes")
        s.valid();s.close()
    s=Scenario(browser,url,SIZES[0],access="member")
    p=s.page
    p.goto(url+"/trading/#trade-loops",wait_until="domcontentloaded")
    expect(p.locator("#trade-loops")).to_be_visible()
    p.wait_for_function("() => {const r=document.getElementById('trade-loops').getBoundingClientRect();return r.top>=0&&r.top<innerHeight/2}")
    assert s.calls["/api/trade-market/search"]==0,s.calls
    s.valid();s.close()
    print(f"Command navigation: {len(entries)} registered destinations; eight role/viewport combinations, mobile back, finder keyboard, direct and same-document planner links passed.")


def trade_fixture(s):
    """Only synthetic reads; the explicit loop optimization POST is intercepted below."""
    s.data[FEEDS["trades"]]["canPost"]=True
    s.data[FEEDS["trades"]]["routes"][0]["id"]="synthetic-squad"
    s.data[FEEDS["trades"]]["routes"][-2]["id"]="synthetic-credit"
    s.data[FEEDS["colonization"]]["canPost"]=True
    s.data["/api/trade-market/commodities"]={"ok":True,"items":[{"name":"Gold","label":"Gold"},{"name":"Silver","label":"Silver"}],"includesRares":True}
    s.data["/api/trade-cg"]={"ok":True,"campaigns":[],"canManage":False}
    s.data["/api/trade-control"]={"ok":True,"control":{"defaultPriority":"standard","priorities":{},"discord":{}}}
    s.data["/api/trade-watches"]={"ok":True,"watches":[{"id":"synthetic-watch","name":"Silver supply watch",
        "query":{"commodity":"Silver","direction":"buy","referenceSystem":"Diaba","radiusLy":100,
                 "price":1200,"minVolume":500,"minPad":3,"carrierMode":"exclude","priority":"high","maxAgeMinutes":90,"sort":"price"}}]}


def trade_layout(p):
    return p.evaluate("""() => ({width:innerWidth,scrollWidth:document.documentElement.scrollWidth,
        height:document.body.scrollHeight,active:document.querySelector('[data-trade-workspaces]').dataset.tradeActive||'legacy',
        visible:[...document.querySelectorAll('[data-trade-view]')].filter(e=>e.getClientRects().length).map(e=>e.id)})""")


def trade_nav(p,view):
    p.locator('[data-trade-navigation] [data-trade-link="'+view+'"]').click()
    expect(p.locator('[data-trade-workspaces]')).to_have_attribute("data-trade-active",view)
    expect(p.locator('[data-trade-navigation] [data-trade-link="'+view+'"]')).to_have_attribute("aria-current","location")
    assert p.evaluate("""() => [...document.querySelectorAll('[data-trade-view]')].every(e=>!e.getClientRects().length||e.dataset.tradeView===document.querySelector('[data-trade-workspaces]').dataset.tradeActive)""")
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth+2")


def verify_trade_workspaces(browser,url,size,out):
    s=Scenario(browser,url,size,access="member");trade_fixture(s);p=s.page
    p.goto(url+"/trading/",wait_until="domcontentloaded")
    nav=p.locator("[data-trade-navigation]")
    expect(nav.locator('[data-trade-link="market"]')).to_be_visible()
    expect(nav.locator('[data-trade-link="loops"]')).to_be_visible()
    expect(nav.locator('[data-trade-link="officer"]')).to_be_hidden()
    expect(p.locator('#squadTradeGrid')).to_contain_text("Strategic Steel")
    expect(p.locator('#trade-overview')).to_be_visible()
    expect(p.locator('#commodity-search')).not_to_be_visible()
    expect(p.locator('[data-market-commodity-help]')).to_contain_text("2 available")
    expect(p.locator('[data-cg-status]')).to_have_text("No active Community Goal.")
    expect(p.locator('[data-colony-status]')).to_contain_text("Frontier verification linked")
    p.screenshot(path=str(out/f"trade-overview-{size[0]}.png"),full_page=True,animations="disabled")
    p.screenshot(path=str(out/f"trade-overview-viewport-{size[0]}.png"),animations="disabled")
    assert s.calls["/api/trade-market/search"]==0 and s.calls["/api/trade-loops/search"]==0
    stable={k:s.calls[k] for k in ("/api/trades","/api/trade-cg","/api/colonization-jobs","/api/trade-market/commodities")}
    # Use the real tool card, not just an injected hash or a direct controller call.
    p.locator('.trade-tool-card[data-trade-link="market"]').click()
    expect(p.locator('#commodity-search')).to_be_visible()
    expect(p.locator('.trade-market-disclosure')).to_have_attribute('open','')
    expect(p.locator('[data-market-commodity]')).to_be_visible()
    market=p.locator('#commodity-search')
    market.locator('[data-market-commodity]').fill("Gold")
    market.locator('[data-market-direction]').select_option("buy")
    market.locator('[data-market-system]').fill("Diaba")
    market.locator('[data-market-pad]').select_option("3")
    advanced=market.locator('[data-trade-advanced="market"]')
    expect(advanced.locator('summary')).to_contain_text("Any price")
    expect(market.locator('[data-market-price]')).not_to_be_visible()
    advanced.locator('summary').click()
    market.locator('[data-market-price]').fill("1500")
    market.locator('[data-market-age]').select_option("90")
    advanced.locator('summary').click()
    expect(advanced.locator('summary')).to_contain_text("Max 1,500 Cr")
    expect(advanced.locator('summary')).to_contain_text("90 minutes")
    p.screenshot(path=str(out/f"trade-search-form-{size[0]}.png"),animations="disabled")
    trade_nav(p,"loops")
    expect(p.locator('.trade-loop-disclosure')).to_have_attribute('open','')
    p.locator('[data-loop-start]').fill("Diaba")
    p.locator('[data-loop-legs]').select_option("3")
    p.locator('[data-loop-radius]').fill("75")
    p.locator('label[for="mongrelFactionRoutes"]').click()
    loopadv=p.locator('[data-trade-advanced="loops"]')
    loopadv.locator('summary').click()
    p.locator('[data-loop-priority]').select_option("high")
    p.locator('[data-loop-age]').select_option("90")
    p.locator('[data-loop-threshold]').fill("95")
    loopadv.locator('summary').click()
    p.locator('[data-trade-loop-form] button[type="submit"]').click()
    expect(loopadv).to_have_attribute("open","")
    assert s.calls["/api/trade-loops/search"]==0
    p.locator('[data-loop-threshold]').fill("25")
    loopadv.locator('summary').click()
    expect(loopadv.locator('summary')).to_contain_text("90 minutes")
    trade_nav(p,"market")
    expect(market.locator('[data-market-commodity]')).to_have_value("Gold")
    expect(market.locator('[data-market-price]')).to_have_value("1,500")
    expect(advanced.locator('summary')).to_contain_text("90 minutes")
    # A real search with an explicit request; sorting/pagination/section navigation
    # must reuse that snapshot. BGS and stale-data warnings remain on each card.
    now=datetime.now(timezone.utc)
    query={"commodity":"Gold","direction":"buy","referenceSystem":"Diaba","radiusLy":100,"radiusLimited":True,
           "rareCommodity":False,"rareSourceSearch":False,"minPad":3,"minVolume":1,"price":1500,
           "maxAgeMinutes":90,"priority":"standard","sort":"price","limit":100,"carrierMode":"exclude"}
    rows=[{"commodity":"Gold","marketId":str(i+101),"stationName":"Synthetic Market "+str(i+1),"systemName":"Supply System "+str(i+1),
           "stationType":"Orbis Starport","carrier":False,"qualifies":True,"maxLandingPadSize":3,
           "systemCoordsSource":"spansh","systemAddress":str(500+i),"systemX":i+1.0,"systemY":0,"systemZ":0,
           "distanceLy":i+1,"distanceFromSystem":"Diaba","distanceToArrivalLs":100+i,
           "buyPrice":100+i,"supply":1000,"observedAt":(now-timedelta(minutes=10)).isoformat(),
           "freshness":"fresh","ageMinutes":10,"source":"Synthetic observation",
           **({"bgs":{"controllingFaction":"Synthetic controlling faction","factionState":"Boom","metadataAgeMinutes":120,
                       "metadataFreshness":"aging","ownershipNeedsConfirmation":True}} if i==0 else {})} for i in range(12)]
    s.data["/api/trade-market/search"]={"ok":True,"query":query,"fetchedAt":now.isoformat(),"source":"Synthetic",
        "results":rows,"qualifyingMatchCount":12,"sourceResultCount":12}
    with p.expect_request(lambda req: "/api/trade-market/search?" in req.url) as req:
        market.locator('[data-trade-market-form] button[type="submit"]').click()
    assert "price=1500" in req.value.url and "maxAgeMinutes=90" in req.value.url,req.value.url
    expect(market.locator('[data-market-result-range]')).to_have_text("Showing 1–10 of 12 results")
    expect(market.locator('.trade-market-result').first).to_contain_text("Ownership needs confirmation")
    expect(market.locator('[data-trade-result-jumps]')).to_be_visible()
    expect(market.locator('[data-trade-plan-link]')).to_be_visible()
    market.locator('[data-market-page-next]').click()
    expect(market.locator('[data-market-result-range]')).to_have_text("Showing 11–12 of 12 results")
    market.locator('[data-market-result-sort]').select_option("freshness")
    expect(market.locator('[data-market-result-range]')).to_have_text("Showing 1–10 of 12 results")
    market.locator('[data-trade-plan-link]').click()
    plan=market.locator('[data-sourcing-planner]')
    expect(plan).to_have_attribute("open","")
    plan.locator('[data-sourcing-target]').fill("2200")
    expect(plan.locator('[data-sourcing-metrics]')).to_contain_text("2,200 t")
    trade_nav(p,"loops")
    expect(p.locator('[data-loop-start]')).to_have_value("Diaba")
    expect(p.locator('[data-loop-legs]')).to_have_value("3")
    expect(p.locator('#mongrelFactionRoutes')).to_be_checked()
    # This search is a read-only calculation POST. Fulfill it entirely locally.
    # It must not be repeated by workspace navigation or trigger a trade post.
    loop_requests=[]
    def loop_response(route):
        assert route.request.method=="POST"
        loop_requests.append(route.request.post_data_json)
        leg={"sourceStation":"Synthetic departure","sourceSystem":"Diaba","destinationStation":"Synthetic arrival","destinationSystem":"Nearby",
             "sourceFaction":"Regiment of Imperial Mongrels","destinationFaction":"Regiment of Imperial Mongrels",
             "commodity":"Gold","buyPrice":100,"sellPrice":200,"profitPerTon":100,"quantity":100,"tripProfit":10000}
        route.fulfill(json={"ok":True,"stationCount":6,"results":[{"legCount":3,"loopProfit":30000,"equivalentProfitPerTon":300,
            "totalDistanceLy":20,"cargoCapacity":100,"observedAt":now.isoformat(),"needsScouting":True,
            "legs":[leg,leg,leg]}]})
    p.route("**/api/trade-loops/search",loop_response)
    p.locator('[data-trade-loop-form] button[type="submit"]').click()
    expect(p.locator('.trade-loop-card')).to_contain_text("30,000 Cr")
    expect(p.locator('.trade-loop-card')).to_contain_text("NEEDS SCOUTING")
    assert len(loop_requests)==1 and loop_requests[0]["legCount"]==3 and loop_requests[0]["mongrelOnly"] and loop_requests[0]["maxAgeMinutes"]==90,loop_requests
    p.locator('.trade-loop-card').screenshot(path=str(out/f"trade-loop-result-{size[0]}.png"),animations="disabled")
    trade_nav(p,"market")
    expect(plan.locator('[data-sourcing-target]')).to_have_value("2200")
    expect(plan.locator('[data-sourcing-metrics]')).to_contain_text("2,200 t")
    market.locator('a[href="#market-matches"]').click()
    expect(market.locator('.trade-market-result')).to_have_count(10)
    market.locator('.trade-market-result').first.screenshot(path=str(out/f"trade-market-result-{size[0]}.png"),animations="disabled")
    trade_nav(p,"routes")
    expect(p.locator('#squadTradeGrid')).to_contain_text("Strategic Steel")
    p.locator('a[href="#member-trade-board"]').click()
    p.locator('#tradeSearch').fill("Synthetic trade")
    expect(p.locator('#creditTradeGrid')).to_contain_text("Synthetic trade")
    trade_nav(p,"colonization")
    expect(p.locator('#colonization-jobs')).to_be_visible()
    expect(p.locator('[data-colony-list]')).to_contain_text("Construction Steel")
    p.go_back()
    expect(p.locator('[data-trade-workspaces]')).to_have_attribute("data-trade-active","routes")
    expect(p.locator('#tradeSearch')).to_have_value("Synthetic trade")
    p.go_forward()
    expect(p.locator('[data-trade-workspaces]')).to_have_attribute("data-trade-active","colonization")
    trade_nav(p,"cg")
    expect(p.locator('[data-cg-status]')).to_contain_text("No active Community Goal")
    trade_nav(p,"loops")
    expect(p.locator('.trade-loop-card')).to_contain_text("30,000 Cr")
    assert len(loop_requests)==1 and s.calls["/api/trade-market/search"]==1,s.calls
    assert all(s.calls[k]==v for k,v in stable.items()),(stable,s.calls)
    trade_nav(p,"overview")
    assert trade_layout(p)["visible"]==["trade-overview"]
    s.valid();s.close()
    print(f"Trader's Outpost at {size[0]}px: explicit searches, retained results/drafts, advanced filters, no navigation reads, history, boards and warnings.")


def verify_trade_roles(browser,url,out):
    for access in ("public","no_access","member","officer","site_admin"):
        s=Scenario(browser,url,SIZES[0],access=access);trade_fixture(s);p=s.page
        approved=access in ("member","officer","site_admin")
        manager=access in ("officer","site_admin")
        if not approved:
            s.data[FEEDS["trades"]].update(viewer=None,canPost=False,routes=[])
            s.modes[FEEDS["colonization"]]="denied"
        p.goto(url+"/trading/#trade-control",wait_until="domcontentloaded")
        expect(p.locator('[data-trade-navigation]')).to_be_visible()
        if approved:expect(p.locator('[data-trade-navigation] [data-trade-link="market"]')).to_be_visible()
        else:expect(p.locator('[data-trade-sign-in]')).to_have_count(1)
        if manager:
            expect(p.locator('#trade-control')).to_be_visible()
            expect(p.locator('#watch-synthetic-watch')).to_be_visible()
            p.locator('#watch-synthetic-watch [data-watch-load]').click()
            expect(p.locator('#commodity-search')).to_be_visible()
            expect(p.locator('[data-market-commodity]')).to_have_value("Silver")
            expect(p.locator('[data-trade-filter-summary="market"]')).to_contain_text("Max 1,200 Cr")
            assert s.calls["/api/trade-market/search"]==0,s.calls
            p.go_back()
            expect(p.locator('#watch-synthetic-watch')).to_be_visible()
        else:
            expect(p.locator('#trade-control')).not_to_be_visible()
            expect(p.locator('[data-trade-notice]')).to_be_visible()
            expect(p.locator('[data-trade-navigation] [data-trade-link="officer"]')).not_to_be_visible()
            assert s.calls["/api/trade-control"]==0,s.calls
        if not approved:
            p.goto(url+"/trading/#commodity-search",wait_until="domcontentloaded")
            expect(p.locator('[data-trade-notice]')).to_be_visible()
            expect(p.locator('#commodity-search')).not_to_be_visible()
            expect(p.locator('[data-trade-navigation] [data-trade-link="market"]')).not_to_be_visible()
            expect(p.locator('[data-trade-navigation] [data-trade-link="equipment"]')).not_to_be_visible()
            assert s.calls["/api/trade-market/commodities"]==0,s.calls
            p.goto(url+"/trading/#colonization-jobs",wait_until="domcontentloaded")
            expect(p.locator('#construction-workspace')).to_be_visible()
            expect(p.locator('[data-colony-sign-in]')).to_be_visible()
            expect(p.locator('#colonization-jobs')).not_to_be_visible()
        if approved:
            p.goto(url+"/trading/#trade-synthetic-credit",wait_until="domcontentloaded")
            expect(p.locator('#trade-synthetic-credit')).to_be_visible()
            expect(p.locator('[data-trade-workspaces]')).to_have_attribute("data-trade-active","routes")
            p.goto(url+"/trading/?member=synthetic-id",wait_until="domcontentloaded")
            expect(p.locator('#member-trade-board')).to_be_visible()
        s.valid();s.close()
    print("Trader's Outpost: role gating, denied links, saved-watch handoff, dynamic route anchor and member-filter entry verified.")


def capture_trade_geometry(browser,url,base_revision,out):
    results=[]
    before_html=None
    if base_revision:
        before_html=subprocess.check_output(["git","show",f"{base_revision}:trading/index.html"],cwd=ROOT)
    for size in SIZES:
        result={"size":size}
        if before_html and b'data-trade-workspaces' not in before_html:
            s=Scenario(browser,url,size,baseline={"/trading/":before_html,"/trading/index.html":before_html})
            trade_fixture(s);p=s.page
            p.goto(url+"/trading/",wait_until="domcontentloaded")
            expect(p.locator('#squadTradeGrid')).to_contain_text("Strategic Steel")
            expect(p.locator('[data-cg-status]')).to_have_text("No active Community Goal.")
            expect(p.locator('[data-colony-status]')).to_contain_text("Frontier verification linked")
            result["before"]={"height":p.evaluate("document.body.scrollHeight"),"width":size[0]}
            s.valid();s.close()
        s=Scenario(browser,url,size);trade_fixture(s);p=s.page
        p.goto(url+"/trading/",wait_until="domcontentloaded")
        expect(p.locator('.trade-tool-card[data-trade-link="market"]')).to_be_visible()
        expect(p.locator('.trade-tool-card[data-trade-link="loops"]')).to_be_visible()
        expect(p.locator('#squadTradeGrid')).to_contain_text("Strategic Steel")
        result["after"]=trade_layout(p)
        assert result["after"]["visible"]==["trade-overview"] and result["after"]["scrollWidth"]<=size[0]+2,result
        if "before" in result:assert result["after"]["height"]<result["before"]["height"]*.8,result
        s.valid();s.close();results.append(result)
    (out/"trade-geometry.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print("Trade layout geometry:",json.dumps(results,indent=2))


MC_SYSTEMS="/api/operations/systems"
MC_REPORTS="/api/operations/order-reports"
MC_SCOUT="/api/operations/scout-jobs"

def mc_fixture(s,*,many_watch=False):
    now=datetime.now(timezone.utc)
    stamp=(now-timedelta(minutes=25)).isoformat()
    viewer={"access":s.access,"displayName":"Synthetic CMDR","scoutBound":True}
    manager=s.access in ("officer","site_admin")
    systems=[]
    for i in range(35 if many_watch else 19):
        watch=many_watch or i in (0,1,4)
        systems.append({"name":"Synthetic Target" if i==0 else f"Synthetic System {i:02d}","present":True,
            "controlled":i%2==0,"control":"Regiment of Imperial Mongrels" if i%2==0 else "Synthetic Faction",
            "influence":24.7 if i==0 else 44.3,"state":"Boom" if i%2==0 else "None","security":"Medium",
            "priority":i in (0,1),"attention":watch,"watch":watch,"targetMin":40,"targetMax":65,"targetSource":"manual" if i==0 else "default",
            "freshestUpdatedAt":stamp,"dataCondition":"stale" if i==0 else "current","freshestSource":"Mongrel Scout / EDMC",
            "alerts":["Below leadership target","Stale faction snapshot"] if i==0 else ["Leadership watch"] if watch else [],
            "objective":"Restore influence toward the target band." if i==0 else "",
            "freshnessCycle":{"cycleStartedAt":stamp},"desiredStates":["Boom","Civil Liberty"] if i==0 else []})
    systems.append({"name":"Synthetic Former","present":False,"formerPresence":True,"retiredAt":stamp,"influence":1.0,"control":"Synthetic Faction"})
    s.data[MC_SYSTEMS]={"ok":True,"viewer":viewer,"canManage":manager,"systems":systems,
        "meta":{"generatedAt":stamp,"newestScoutAt":stamp,"source":"EliteHub Vault / EDDN","scoutSnapshotCount":2,"syncErrors":["Synthetic sync warning"]},
        "strategy":{"systems":[{"name":"Synthetic Target","priority":True,"targetMin":40,"targetMax":65,"objective":"Existing objective"}]},
        "playbook":{"note":"Synthetic benchmarks","benchmarks":[{"activity":"Mission INF","small":"5","medium":"10","large":"20","measure":"INF"}],
            "recipes":[{"title":"Influence Recovery","steps":["Check freshness","Support the current task"]}]}}
    s.data[FEEDS["orders"]].update(viewer=viewer,canManage=manager,title="Synthetic secure orders",briefing="Support the target systems first.",
        officerNote="Synthetic leadership note",orders=[
            {"id":"syn-inf","system":"Synthetic Target","task":"Target INF","detail":"Complete INF missions.","priority":"High","status":"active","reporting":{"type":"inf","target":20}},
            {"id":"syn-trade","system":"Synthetic System 01","task":"Profitable trade","priority":"Normal","status":"active","reporting":{"type":"trade","target":10}},
            {"id":"syn-closed","system":"Synthetic Former","task":"Closed task","status":"complete"}])
    s.data[MC_REPORTS]={"ok":True,"summaries":{},"reports":[],"verifiedSummaries":{}}
    s.data[MC_SCOUT]={"ok":True,"viewer":viewer,"defaultRewardMillions":1,"summary":{"available":7,"priority":2,"claimed":1,"fresh":9},"jobs":[]}


def verify_scout_personal_reservations(browser,url,size):
    s=Scenario(browser,url,size)
    mc_fixture(s)  # The dedicated Scout board reuses the Mission Control access gate.
    p=s.page
    now=datetime.now(timezone.utc)
    expires=(now+timedelta(minutes=42)).isoformat()
    # A matching display name is deliberately not proof of ownership.
    def job(system, status, mine=None):
        row={"system":system,"status":status,"reward":{"totalMillions":1,"baseMillions":1},
            "cycle":{"cycleEndsAt":expires},"canClaim":status=="available","canRelease":mine is True}
        if mine is not None:
            row["claim"]={"commander":"Synthetic CMDR","mine":mine,"expiresAt":expires}
        return row
    own=job("My Reserved System","claimed",True)
    fresh_own=job("My Fresh Reserved System","fresh_unattributed",True)
    other=job("Other Reserved System","claimed",False)
    available=job("Available System","available")
    s.data[MC_SCOUT]={"ok":True,"viewer":{"scoutBound":True},"defaultRewardMillions":1,
        "summary":{"available":1,"claimed":2,"fresh":1,"priority":0},
        "jobs":[other,available,own,fresh_own]}
    p.goto(url+"/scout-jobs/",wait_until="domcontentloaded")
    expect(p.locator('[data-mission-control-private]')).to_be_visible()
    strip=p.locator('[data-scout-personal-reservations]')
    count=p.locator('[data-scout-personal-count]')
    button=p.locator('[data-scout-personal-view]')
    search=p.locator('[data-scout-jobs-search]')
    filt=p.locator('[data-scout-jobs-filter]')
    rows=p.locator('.scout-job-card')
    expect(count).to_have_text("Your reservations: 2")
    expect(rows).to_have_count(3)
    search.fill("Available System")
    expect(rows).to_have_count(1)
    before=s.calls[MC_SCOUT]
    button.click()
    expect(filt).to_have_value("mine")
    expect(search).to_have_value("")
    expect(rows).to_have_count(2)
    expect(rows.first).to_contain_text("My")
    expect(p.locator('[data-scout-release]')).to_have_count(2)
    expect(p.locator('[data-scout-claim]')).to_have_count(0)
    expect(p.locator('[data-scout-jobs-list]')).not_to_contain_text("Other Reserved System")
    expect(button).to_have_text("Show open work")
    assert s.calls[MC_SCOUT]==before
    # A failed refresh retains the last confirmed board but labels it as delayed.
    s.modes[MC_SCOUT]="http"
    p.locator('[data-scout-jobs-refresh]').click()
    expect(count).to_have_text("Last known reservations: 2")
    expect(p.locator('[data-scout-personal-note]')).to_contain_text("may have changed")
    expect(rows).to_have_count(2)
    # Next successful board reflects expired/released claims, not stale ownership.
    s.modes.pop(MC_SCOUT)
    s.data[MC_SCOUT]["jobs"]=[other,available]
    p.locator('[data-scout-jobs-refresh]').click()
    expect(count).to_have_text("Your reservations: 0")
    expect(rows).to_have_count(0)
    expect(p.locator('[data-scout-jobs-list]')).to_contain_text("No reservations")
    button.click()
    expect(filt).to_have_value("open")
    expect(strip).not_to_be_visible()
    expect(rows).to_have_count(2)
    filt.select_option("mine")
    expect(strip).to_be_visible()
    expect(count).to_have_text("Your reservations: 0")
    assert p.evaluate("document.documentElement.scrollWidth")<=size[0]+2
    s.valid();s.close()
    print(f"Scout personal reservations passed at {size[0]}px: ownership, read-only filtering, delayed status, and refresh recovery.")



def verify_reward_action_access(browser,url,size):
    s=Scenario(browser,url,size);p=s.page
    account=FEEDS["rewards"]
    payments="/api/rewards/member-payments"
    received={"id":"receipt-1","status":"payment_sent","fundingMode":"member","amountCredits":1250000,
        "reason":"Synthetic transfer received","payerDisplayName":"Synthetic payer","kind":"colonization_job"}
    awaiting={"id":"awaiting","status":"owed","fundingMode":"member","amountCredits":3000000,
        "reason":"Synthetic not yet sent","kind":"colonization_job"}
    ordinary={"id":"squad","status":"owed","amountCredits":2000000,"reason":"Synthetic squad order"}
    sent={"id":"outgoing-sent","status":"payment_sent","amountCredits":800000,
        "displayName":"Synthetic waiting recipient","reason":"Synthetic previously sent"}
    owed={"id":"outgoing-owed","status":"owed","amountCredits":4000000,
        "displayName":"Synthetic recipient","reason":"Synthetic send required"}
    s.data[account]={"ok":True,"viewer":{"commander":"Synthetic CMDR"},
        "entries":[ordinary,awaiting,received],"summary":{"unsettledCredits":6250000,"squadOwedCredits":2000000},
        "payoutRequest":{"active":False},"paidHistory":{"batches":[]}}
    s.data[payments]={"ok":True,"entries":[sent,owed],
        "summary":{"owedCredits":4000000,"paymentSentCredits":800000,"unsettledCredits":4800000}}
    p.goto(url+"/rewards/",wait_until="domcontentloaded")
    expect(p.locator('[data-reward-account-private]')).to_be_visible()
    receive=p.locator('[data-reward-receipt-count]');send=p.locator('[data-reward-send-count]')
    waiting=p.locator('[data-reward-send-waiting]')
    expect(receive).to_have_text("1 · 1,250,000 Cr")
    expect(send).to_have_text("1 · 4,000,000 Cr")
    expect(waiting).to_have_text("1 awaiting confirmation · 800,000 Cr")
    expect(p.locator('.reward-entry').first).to_have_attribute("id","reward-receipt-first")
    expect(p.locator('.member-payment-row').first).to_have_attribute("id","reward-send-first")
    expect(p.locator('#reward-receipt-first button')).to_have_text("Confirm Received")
    expect(p.locator('#reward-send-first button')).to_have_text("Mark Payment Sent")
    before=(s.calls[account],s.calls[payments])
    p.locator('[data-reward-receipt-link]').click()
    expect(p).to_have_url(__import__("re").compile(r"#reward-receipt-first$"))
    expect(p.locator('#reward-receipt-first')).to_be_in_viewport()
    p.locator('[data-reward-send-link]').click()
    expect(p).to_have_url(__import__("re").compile(r"#reward-send-first$"))
    expect(p.locator('#reward-send-first')).to_be_in_viewport()
    assert (s.calls[account],s.calls[payments])==before
    expect(p.locator('[data-request-reward-payout]')).to_be_enabled()
    s.modes[payments]="http"
    p.locator('[data-refresh-reward-account]').click()
    expect(send).to_have_text("Payment status unavailable")
    expect(p.locator('[data-member-payment-owed]')).to_have_text("—")
    expect(receive).to_have_text("1 · 1,250,000 Cr")
    expect(p.locator('[data-reward-send-link]')).to_have_attribute("href","#payments-i-owe")
    s.modes.pop(payments)
    s.data[account]["entries"]=[ordinary,awaiting]
    s.data[payments]={"ok":True,"entries":[sent],"summary":{"owedCredits":0,"paymentSentCredits":800000,"unsettledCredits":800000}}
    p.locator('[data-refresh-reward-account]').click()
    expect(receive).to_have_text("No receipts to confirm")
    expect(send).to_have_text("No payments to send")
    expect(waiting).to_contain_text("1 awaiting confirmation")
    expect(p.locator('[data-reward-receipt-link]')).to_have_attribute("href","#outstanding-rewards")
    expect(p.locator('#reward-send-first')).to_have_count(0)
    assert p.evaluate("document.documentElement.scrollWidth")<=size[0]+2
    s.valid();s.close()
    print(f"Reward action access passed at {size[0]}px: actionable rows, waiting state, local links, independent payment refresh and recovery.")


def mc_nav(p,anchor,view):
    p.locator(f'[data-mc-navigation] a[href="#{anchor}"]').click()
    expect(p.locator('[data-mc-workspaces]')).to_have_attribute("data-mc-active",view)
    expect(p.locator(f'[data-mc-navigation] a[href="#{anchor}"]')).to_have_attribute("aria-current","location")
    expect(p.locator(f'#{anchor}')).to_be_visible()

def mc_settled(p):
    expect(p.locator('[data-mission-control-private]')).to_be_visible()
    expect(p.locator('#summaryActiveOrders')).to_have_text("2")
    expect(p.locator('#summaryAttention')).not_to_have_text("—")
    expect(p.locator('[data-scout-summary="available"]')).to_have_text("7")
    expect(p.locator('[data-scout-jobs-status]')).to_contain_text("reward identity linked")
    expect(p.locator('[data-orders-list] .mc-system-order-card')).to_have_count(2)
    expect(p.locator('[data-mc-snapshot-status]')).to_contain_text("Snapshot with 1 warning")

def mc_geometry(p):
    return p.evaluate("""() => ({height:document.body.scrollHeight,scrollWidth:document.documentElement.scrollWidth,
      visible:[...document.querySelectorAll('[data-mc-view]')].filter(e=>e.getBoundingClientRect().height>0).map(e=>e.id),
      ordersTop:document.querySelector('.mc-action-orders').getBoundingClientRect().top+scrollY})""")

def verify_order_execution_handoff(browser,url,size,out):
    """Follow a member's exact current order, preserve authored conditions and copy only on request."""
    s=Scenario(browser,url,size,modes={FEEDS["orders"]:"hold"})
    p=s.page
    for _ in range(100):
        if FEEDS["orders"] in s.held:break
        p.wait_for_timeout(25)
    mc_fixture(s)
    payload=s.data[FEEDS["orders"]]
    payload["cycleId"]="synthetic-cycle"
    trade=payload["orders"][1]
    trade.update(revision=3,task="Trade for Synthetic Faction",
                 detail="Sell only at the instructed station. Stop after 10M Cr profit. Avoid <unapproved> markets.")
    s.release(FEEDS["orders"])
    state(p,"orders","ready")
    link=p.locator('[data-dashboard-orders-preview] a').filter(has_text="Trade for Synthetic Faction")
    href="../operations/?order=syn-trade&cycle=synthetic-cycle&rev=3#daily-orders"
    expect(link).to_have_attribute("href",href)
    p.add_init_script("""Object.defineProperty(navigator,'clipboard',{configurable:true,value:{
        writeText:async value=>{window.__copiedOrderSystem=value}
    }});""")
    # Hold the first authorized Mission Control orders response. A second
    # speculative read before authorization used to race the fallback render.
    before=s.calls[FEEDS["orders"]]
    s.modes[FEEDS["orders"]]="hold"
    link.click()
    expect(p).to_have_url(__import__("re").compile(r"/operations/\?order=syn-trade&cycle=synthetic-cycle&rev=3#daily-orders$"))
    for _ in range(100):
        if FEEDS["orders"] in s.held:break
        p.wait_for_timeout(25)
    assert FEEDS["orders"] in s.held, "Mission Control orders request not captured"
    p.wait_for_timeout(250)
    assert s.calls[FEEDS["orders"]]==before+1, "Structured orders must await the authorized initial response"
    s.release(FEEDS["orders"])
    expect(p.locator('[data-mc-workspaces]')).to_have_attribute("data-mc-active","orders")
    selected=p.locator('.mc-system-order-card[data-system="Synthetic System 01"]')
    expect(selected).to_have_attribute("open","")
    pair=selected.locator('.mc-order-pair')
    expect(pair).to_be_focused()
    expect(pair.locator(".mc-published-instructions")).to_contain_text(trade["task"])
    expect(pair.locator(".mc-published-instructions")).to_contain_text(trade["detail"])
    expect(pair.locator("unapproved")).to_have_count(0)
    expect(pair.locator(".mc-order-destination")).to_contain_text("Synthetic System 01")
    assert p.evaluate("window.__copiedOrderSystem===undefined")
    pair.locator(".mc-order-copy-system").click()
    expect(pair.locator(".mc-order-destination span")).to_have_text("Copied")
    assert p.evaluate("window.__copiedOrderSystem")=="Synthetic System 01"
    expect(pair.locator(".mc-manual-report")).to_be_visible()
    expect(p.locator('.mc-system-order-card[data-system="Synthetic Target"]')).not_to_have_attribute("open","")
    assert p.evaluate("document.documentElement.scrollWidth")<=size[0]+2
    p.screenshot(path=str(out/f"mission-order-handoff-{size[0]}.png"),animations="disabled")
    # A stale revision, new cycle, completed task, and malformed request cannot
    # select a different order. The member still has the ordinary current list.
    stale_paths=[
        href.replace("rev=3","rev=2"),
        href.replace("cycle=synthetic-cycle","cycle=old-cycle"),
        href.replace("order=syn-trade","order=syn-closed").replace("rev=3","rev=1"),
        href.replace("order=syn-trade","order=%3Cinvalid%3E"),
    ]
    for stale in stale_paths:
        p.goto(url+stale.removeprefix(".."),wait_until="domcontentloaded")
        expect(p.locator("[data-orders-link-status]")).to_contain_text("no longer current or available")
        expect(p.locator('.mc-system-order-card')).to_have_count(2)
        expect(p.locator('.mc-system-order-card[open]')).to_have_count(0)
        assert p.evaluate("window.__copiedOrderSystem===undefined")
    s.valid();s.close()
    print(f"Order execution handoff passed at {size[0]}px: exact cycle/revision, original instructions, explicit copy, current reporting, stale and malformed links.")


def verify_mc_workspaces(browser,url,size,out):
    s=Scenario(browser,url,size,access="officer");mc_fixture(s);p=s.page
    p.goto(url+"/operations/",wait_until="domcontentloaded");mc_settled(p)
    expect(p.locator('[data-mc-orders-preview]')).to_have_text("Support the target systems first.")
    expect(p.locator('#summaryAttention')).to_have_text("3")
    expect(p.locator('#summaryPriority')).to_have_text("2")
    expect(p.locator('[data-mc-officer-link="orders"]')).to_be_visible()
    expect(p.locator('[data-mc-officer-link="priority"]')).to_be_visible()
    assert mc_geometry(p)["visible"]==["overview","scout-jobs"]
    p.screenshot(path=str(out/f"mission-overview-{size[0]}.png"),animations="disabled",full_page=True)
    stable={k:s.calls[k] for k in (MC_SYSTEMS,MC_SCOUT,MC_REPORTS,FEEDS["orders"])}
    p.locator('.mc-action-orders').click()
    expect(p.locator('[data-mc-workspaces]')).to_have_attribute("data-mc-active","orders")
    expect(p.locator('[data-orders-title]')).to_have_text("Synthetic secure orders")
    card=p.locator('.mc-system-order-card[data-system="Synthetic Target"]')
    card.locator(':scope > summary').click()
    card.locator('.mc-manual-report > summary').click()
    card.locator('[data-counter="inf3"] [data-delta="1"]').click()
    expect(card.locator('[data-draft]')).to_have_text("3 INF")
    p.screenshot(path=str(out/f"mission-orders-{size[0]}.png"),animations="disabled")
    p.locator('[data-orders-editor-toggle]').click()
    p.locator('[data-orders-edit-title]').fill("Unpublished briefing draft")
    mc_nav(p,"priority","priority")
    expect(p.locator('#prioritySystems .priority-system-card')).to_have_count(2)
    expect(p.locator('#prioritySystems .target-low')).to_contain_text("Below manual target")
    p.screenshot(path=str(out/f"mission-priority-{size[0]}.png"),animations="disabled")
    p.locator('[data-strategy-toggle]').click()
    p.locator('[data-strategy-field="objective"]').first.fill("Unpublished strategy draft")
    mc_nav(p,"watch","watch")
    expect(p.locator('#watchList .bgs-watch-card')).to_have_count(3)
    expect(p.locator('#watchList')).to_contain_text("Stale faction snapshot")
    p.screenshot(path=str(out/f"mission-watch-{size[0]}.png"),animations="disabled")
    mc_nav(p,"all-systems","systems")
    expect(p.locator('#systemsTableBody tr')).to_have_count(15)
    p.locator('#systemsNext').click()
    expect(p.locator('#systemsTableBody tr')).to_have_count(4)
    p.locator('#systemSearch').fill("Synthetic Target")
    expect(p.locator('#systemsTableBody tr')).to_have_count(1)
    expect(p.locator('#systemsTableBody')).to_contain_text("24.7%")
    expect(p.locator('#systemsTableBody')).to_contain_text("Stale")
    expect(p.locator('#systemsTableBody')).to_contain_text("Below manual target")
    expect(p.locator('#systemsTableBody [data-copy-system]')).to_be_visible()
    expect(p.locator('#systemsTableBody [role="cell"]')).to_have_count(6)
    if size[0]<650:
        assert p.evaluate("document.documentElement.scrollWidth")<=size[0]+2
        assert p.locator('#systemsTableBody td:nth-child(6)').evaluate("e=>e.getBoundingClientRect().right")<=size[0]+2
        # The first system must begin on the initial phone screen, not below a wall of filters.
        assert p.locator('#systemsTableBody tr').first.evaluate("e=>e.getBoundingClientRect().top")<size[1]-60
    p.screenshot(path=str(out/f"mission-systems-{size[0]}.png"),animations="disabled")
    if size[0]<650:p.locator('#systemsTableBody tr').first.screenshot(path=str(out/f"mission-system-record-{size[0]}.png"),animations="disabled")
    p.locator('#systemSearch').fill("")
    p.locator('#systemFilter').select_option("former")
    expect(p.locator('#systemsTableBody')).to_contain_text("Former presence")
    p.locator('#systemFilter').select_option("all")
    p.locator('#systemSearch').fill("Synthetic Target")
    mc_nav(p,"playbook","playbook")
    expect(p.locator('.member-playbook-master')).to_have_attribute("open","")
    p.locator('.member-recipe-disclosure > summary').click()
    expect(p.locator('#memberRecipes')).to_contain_text("Check freshness")
    p.go_back();expect(p.locator('#all-systems')).to_be_visible()
    expect(p.locator('#systemSearch')).to_have_value("Synthetic Target")
    p.go_forward();expect(p.locator('#playbook')).to_be_visible()
    mc_nav(p,"priority","priority")
    expect(p.locator('[data-strategy-field="objective"]').first).to_have_value("Unpublished strategy draft")
    mc_nav(p,"daily-orders","orders")
    expect(p.locator('[data-orders-edit-title]')).to_have_value("Unpublished briefing draft")
    expect(card.locator('[data-draft]')).to_have_text("3 INF")
    mc_nav(p,"resources","resources")
    expect(p.locator('#resources a[href="/mongrel-tools/"]')).to_be_visible()
    mc_nav(p,"scout-jobs","overview")
    expect(p.locator('#scout-jobs a[href="../scout-jobs/"]')).to_be_visible()
    mc_nav(p,"overview","overview")
    assert all(s.calls[k]==v for k,v in stable.items()),(stable,s.calls)
    s.valid();s.close()
    print(f"Mission Control at {size[0]}px: status, task reports, drafts, system filter/pagination, freshness, history, scout summary, no navigation reads.")

def verify_mc_roles(browser,url):
    for access in ("public","no_access","member","officer","site_admin"):
        s=Scenario(browser,url,SIZES[0],access=access);mc_fixture(s);p=s.page
        approved=access in ("member","officer","site_admin")
        manager=access in ("officer","site_admin")
        if not approved:
            for path in (MC_SYSTEMS,MC_SCOUT,MC_REPORTS,FEEDS["orders"],FEEDS["rewards"]):
                s.modes[path]="denied"
        p.goto(url+"/operations/?system=Synthetic%20Target#strategy-manager",wait_until="domcontentloaded")
        if not approved:
            expect(p.locator('[data-mc-login]')).to_be_visible()
            expect(p.locator('[data-mc-login]')).to_have_attribute("href","/api/auth/login?return=%2Foperations%2F%3Fsystem%3DSynthetic%2520Target%23strategy-manager")
            expect(p.locator('[data-mc-navigation]')).not_to_be_visible()
            expect(p.locator('[data-mission-control-private]')).not_to_be_visible()
        else:
            mc_settled(p)
            expect(p.locator('#priority')).to_be_visible()
            if manager:expect(p.locator('[data-strategy-manager]')).to_be_visible()
            else:expect(p.locator('[data-strategy-manager]')).not_to_be_visible()
            mc_nav(p,"overview","overview")
            assert p.locator('[data-mc-officer-link="orders"]').is_visible()==manager
            assert p.locator('[data-mc-officer-link="priority"]').is_visible()==manager
            p.goto(url+"/operations/#daily-orders",wait_until="domcontentloaded")
            expect(p.locator('[data-orders-title]')).to_have_text("Synthetic secure orders")
            assert p.locator('[data-orders-manager]').is_visible()==manager
            p.goto(url+"/operations/?system=Synthetic%20Target",wait_until="domcontentloaded")
            expect(p.locator('#all-systems')).to_be_visible()
            expect(p.locator('#systemSearch')).to_have_value("Synthetic Target")
            expect(p.locator('#systemsTableBody tr')).to_have_count(1)
        s.valid();s.close()
    s=Scenario(browser,url,SIZES[0],access="member");mc_fixture(s,many_watch=True);p=s.page
    s.modes[MC_SYSTEMS]="http"
    p.goto(url+"/operations/#watch",wait_until="domcontentloaded")
    expect(p.locator('[data-mc-retry]')).to_be_visible(timeout=10000)
    expect(p.locator('[data-mc-navigation]')).not_to_be_visible()
    assert s.calls[MC_SYSTEMS]==3,s.calls
    del s.modes[MC_SYSTEMS];p.locator('[data-mc-retry]').click()
    expect(p.locator('#watch')).to_be_visible()
    expect(p.locator('#watchList .bgs-watch-card')).to_have_count(30)
    expect(p.locator('[data-mc-watch-limit]')).to_be_visible()
    mc_nav(p,"overview","overview")
    expect(p.locator('#summaryAttention')).to_have_text("35")
    s.valid();s.close()
    print("Mission Control: guest/no-access gates, approved member/officer/admin access, exact login return, system query, retry and watch cap verified.")

def capture_mc_geometry(browser,url,base_revision,out):
    results=[]
    before_html=subprocess.check_output(["git","show",f"{base_revision}:operations/index.html"],cwd=ROOT) if base_revision else None
    for size in SIZES:
        result={"size":size}
        if before_html and b'data-mc-workspaces' not in before_html:
            s=Scenario(browser,url,size,baseline={"/operations/":before_html,"/operations/index.html":before_html})
            mc_fixture(s);p=s.page;p.goto(url+"/operations/",wait_until="domcontentloaded")
            expect(p.locator('#summaryActiveOrders')).to_have_text("2")
            expect(p.locator('#systemsTableBody tr')).to_have_count(15)
            expect(p.locator('[data-scout-summary="available"]')).to_have_text("7")
            result["before"]={"height":p.evaluate("document.body.scrollHeight")}
            s.valid();s.close()
        s=Scenario(browser,url,size);mc_fixture(s);p=s.page
        p.goto(url+"/operations/",wait_until="domcontentloaded");mc_settled(p)
        result["after"]=mc_geometry(p)
        assert result["after"]["visible"]==["overview","scout-jobs"] and result["after"]["scrollWidth"]<=size[0]+2,result
        assert result["after"]["ordersTop"]<size[1],result
        if "before" in result: assert result["after"]["height"]<result["before"]["height"]*.8,result
        s.valid();s.close();results.append(result)
    (out/"mission-geometry.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print("Mission Control geometry:",json.dumps(results,indent=2))


def carrier_fixture(s,*,owns=True,registry_failure=False,coord_failure=False):
    """Exercise the actual page with query-aware, read-only local responses."""
    from urllib.parse import parse_qs
    import re
    p=s.page
    approved=s.access in ("member","officer","site_admin")
    manager=s.access in ("officer","site_admin")
    viewer={"id":"synthetic-id","displayName":"Synthetic CMDR","access":s.access} if approved else None
    stamp=(datetime.now(timezone.utc)-timedelta(minutes=40)).isoformat()
    def carrier(i,*,squad=False,owned=False):
        mine=approved and owned and not squad
        can_edit=approved and (manager or mine)
        return {"id":"synthetic-squad" if squad else f"carrier-{i}","callsign":"R1MM" if squad else f"SYN-{i:03d}",
            "name":"Synthetic Squadron Carrier" if squad else "Synthetic Personal Carrier" if i==1 else f"Carrier {i:02d}",
            "commanderName":"Synthetic CMDR" if owned else "Another CMDR","ownershipType":"squad" if squad else "personal",
            "ownershipName":"Regiment of Imperial Mongrels" if squad else "Synthetic CMDR" if owned else "Another CMDR",
            "custodianName":"Synthetic custodian" if squad else "",
            "role":"Squadron Flagship" if squad else "Trade / Hauling, Mining Support" if i==1 else "General Logistics",
            "status":"maintenance" if i==3 else "active","currentSystem":"Synthetic Port" if i!=4 else "",
            "locationSource":"member" if squad else "eddata","locationFreshness":"unknown" if i==2 else "fresh",
            "locationUpdatedAt":"" if i==2 else stamp,"updatedAt":stamp,
            "official":squad,"services":["Repair","Refuel"],"notes":"Check docking access.",
            "isMine":mine,"canEdit":can_edit,"canDelete":can_edit and not squad}
    registry=[carrier(0,squad=True),carrier(1,owned=owns),*[carrier(i) for i in range(2,9)]]
    posts=[
        {"id":"cargo-post","carrierName":"Synthetic Personal Carrier","carrierCallsign":"SYN-001","activityType":"loading",
         "status":"loading","priority":"urgent","commodity":"Steel","targetQuantity":4000,"remainingQuantity":3000,
         "purpose":"Load construction cargo","currentSystem":"Synthetic Port","locationSource":"eddata","locationUpdatedAt":stamp,
         "destination":"Synthetic Destination","departure":"2027-01-01T02:00:00Z","eta":"2027-01-01T03:00:00Z",
         "ownerName":"Synthetic CMDR","updatedAt":stamp,"canEdit":approved and (manager or owns),"isMine":approved and owns},
        {"id":"move-post","carrierName":"Synthetic Squadron Carrier","carrierCallsign":"R1MM","activityType":"relocation",
         "status":"planned","priority":"normal","purpose":"Relocate the squad carrier","destination":"Synthetic Junction",
         "ownerName":"Squad leadership","updatedAt":stamp,"official":True,"canEdit":manager,"isMine":False},
        {"id":"refuel-post","carrierName":"Carrier 02","carrierCallsign":"SYN-002","activityType":"refuel_tritium","status":"planned",
         "priority":"normal","commodity":"Tritium","targetQuantity":1000,"remainingQuantity":0,"purpose":"Fuel request",
         "ownerName":"Another CMDR","updatedAt":stamp,"canEdit":manager,"isMine":False},
        {"id":"closed-post","carrierName":"Archived carrier","carrierCallsign":"SYN-003","activityType":"loading","status":"complete",
         "priority":"normal","commodity":"Steel","remainingQuantity":400,"purpose":"Archived cargo","ownerName":"Another CMDR","updatedAt":stamp,
         "canEdit":manager,"isMine":False}]
    counts=Counter();writes=[]
    def handle(route):
        parsed=urlparse(route.request.url);q=parse_qs(parsed.query)
        resource=q.get("resource",["registry"])[0]
        if "_permissions" in q:resource="permissions"
        counts[resource]+=1
        if route.request.method!="GET":
            writes.append((route.request.method,resource));route.fulfill(status=405,json={"ok":False,"error":"fixture_read_only"});return
        if resource in ("registry","permissions"):
            if registry_failure and resource=="registry":route.fulfill(status=503,json={"ok":False});return
            subset=bool(approved and q.get("member"))
            rows=[c for c in registry if c["id"]=="carrier-2"] if subset else registry
            route.fulfill(json={"ok":True,"authenticated":approved,"viewer":viewer,"carriers":rows,
                "memberFilter":{"name":"Another CMDR"} if subset else None,"telemetry":{"checked":5,"updated":2}})
        elif resource=="coordination":
            if not approved:route.fulfill(status=403,json={"ok":False});return
            if coord_failure:route.fulfill(status=503,json={"ok":False});return
            route.fulfill(json={"ok":True,"viewer":viewer,"posts":posts})
        else:route.fulfill(status=404,json={"ok":False})
    p.route(re.compile(r"/api/carriers(?:\?.*)?$"),handle)
    lines=[{"id":"line-1","category":"docking.docked","audience":"owner","text":"Synthetic welcome line.","rarity":"common","enabled":True}]
    profile={"carrierId":"carrier-1","settings":{"sharedEnabled":True,"ambientEnabled":True,"hangarMinSeconds":120,"hangarMaxSeconds":240,"concourseMinSeconds":90,"concourseMaxSeconds":210},"lines":lines,
             "voicePreferences":{"roles":{"atc":{"voiceProvider":"system","voiceId":"Synthetic voice"}}}}
    s.data["/api/carriers/dialogue"]={"ok":True,"canManageShared":s.access=="site_admin",
        "carriers":[{"id":"carrier-1","name":"Synthetic Personal Carrier","callsign":"SYN-001","canEditDialogue":approved and (owns or s.access=="site_admin")}],
        "profiles":{"carrier-1":profile},"sharedProfile":{"carrierId":"shared:squad","settings":{},"lines":lines},"updatedAt":stamp}
    return counts,writes

def carrier_nav(p,anchor,view):
    p.locator(f'[data-carrier-nav] a[href="#{anchor}"]').click()
    expect(p.locator('[data-carrier-workspaces]')).to_have_attribute("data-carrier-active",view)
    expect(p.locator(f'[data-carrier-nav] a[href="#{anchor}"]')).to_have_attribute("aria-current","location")
    expect(p.locator(f'#{anchor}')).to_be_visible()

def carrier_settled(p,coord="ready"):
    expect(p.locator('[data-carrier-workspaces]')).to_have_attribute("data-carrier-registry-state","ready")
    expect(p.locator('[data-carrier-workspaces]')).to_have_attribute("data-carrier-coord-state",coord)

def carrier_geometry(p):
    return p.evaluate("""() => ({height:document.body.scrollHeight,width:document.documentElement.scrollWidth,
      visible:[...document.querySelectorAll('[data-carrier-view]')].filter(e=>e.getBoundingClientRect().height>0).map(e=>e.id),
      actionsTop:document.querySelector('.carrier-action-grid').getBoundingClientRect().top+scrollY})""")

def verify_carrier_page(browser,url,size,out):
    s=Scenario(browser,url,size,access="member",timezone_id="America/Chicago");counts,writes=carrier_fixture(s);p=s.page
    p.goto(url+"/carriers/",wait_until="domcontentloaded");carrier_settled(p)
    expect(p.locator('[data-carrier-count]')).to_have_text("9")
    expect(p.locator('[data-carrier-located]')).to_have_text("8")
    expect(p.locator('[data-carrier-mine]')).to_have_text("1")
    expect(p.locator('[data-carrier-coordination]')).to_have_text("3")
    expect(p.locator('[data-carrier-coord-preview]')).to_have_text("1 urgent · 2 cargo-related")
    expect(p.locator('[data-carrier-flagship-preview]')).to_contain_text("Synthetic Port · Fresh · Member reported")
    assert carrier_geometry(p)["visible"]==["carrier-overview"]
    p.screenshot(path=str(out/f"carrier-overview-{size[0]}.png"),full_page=True,animations="disabled")
    stable=counts.copy()
    p.locator('[data-carrier-flagship-preview] a').click()
    expect(p.locator('#squad-carrier')).to_be_visible()
    expect(p.locator('[data-squad-carrier-grid]')).to_contain_text("Official Squad Carrier",ignore_case=True)
    expect(p.locator('[data-squad-carrier-grid] .carrier-edit-btn')).to_have_count(0)
    carrier_nav(p,"carrier-directory","directory")
    expect(p.locator('[data-carrier-grid] .carrier-card')).to_have_count(8)
    expect(p.locator('[data-carrier-grid]')).to_contain_text("Unknown age")
    p.locator('[data-carrier-role]').select_option("Mining Support")
    expect(p.locator('[data-carrier-grid] .carrier-card')).to_have_count(1)
    expect(p.locator('[data-carrier-grid]')).to_contain_text("Synthetic Personal Carrier")
    p.locator('[data-carrier-role]').select_option("all")
    p.locator('[data-carrier-status]').select_option("maintenance")
    expect(p.locator('[data-carrier-grid] .carrier-card')).to_have_count(1)
    p.locator('[data-carrier-status]').select_option("all")
    p.locator('[data-carrier-search]').fill("SYN-001")
    expect(p.locator('[data-carrier-grid] .carrier-card')).to_have_count(1)
    expect(p.locator('[data-carrier-grid] [data-copy-system]')).to_be_visible()
    assert p.evaluate("document.documentElement.scrollWidth")<=size[0]+2
    p.screenshot(path=str(out/f"carrier-directory-{size[0]}.png"),animations="disabled")
    p.locator('[data-carrier-grid] .carrier-edit-btn').click()
    expect(p.locator('[data-carrier-callsign]')).to_be_disabled()
    expect(p.locator('[data-carrier-role-summary]')).to_contain_text("Mining Support")
    expect(p.locator('[data-carrier-delete]')).to_be_visible()
    p.locator('[data-carrier-name]').fill("Unpublished carrier draft")
    p.once("dialog",lambda d:d.dismiss())
    p.locator('[data-carrier-form] [data-carrier-cancel]:visible').click()
    expect(p.locator('[data-carrier-editor-shell]')).to_be_visible()
    expect(p.locator('[data-carrier-name]')).to_have_value("Unpublished carrier draft")
    p.once("dialog",lambda d:d.accept())
    p.locator('[data-carrier-form] [data-carrier-cancel]:visible').click()
    expect(p.locator('[data-carrier-editor-shell]')).not_to_be_visible()
    carrier_nav(p,"carrier-coordination","coordination")
    expect(p.locator('[data-coord-grid] .carrier-coord-card')).to_have_count(3)
    expect(p.locator('[data-coord-grid] .carrier-coord-card').first).to_contain_text("Urgent")
    expect(p.locator('[data-coord-grid] .carrier-coord-card').first).to_contain_text("3,000 t remaining")
    expect(p.locator('[data-coord-grid]')).to_contain_text("Remaining cargo not confirmed")
    p.locator('[data-hauling-capacity]').fill("1234")
    expect(p.locator('[data-coord-grid] [data-hauling-result]').first).to_contain_text("532 t")
    assert p.evaluate("document.documentElement.scrollWidth")<=size[0]+2
    p.locator('[data-coord-grid] .carrier-coord-card').first.screenshot(path=str(out/f"carrier-job-{size[0]}.png"),animations="disabled")
    p.locator('[data-coord-filter="moves"]').click()
    expect(p.locator('[data-coord-filter="moves"]')).to_have_attribute("aria-pressed","true")
    expect(p.locator('[data-coord-grid] .carrier-coord-card')).to_have_count(1)
    p.locator('[data-coord-filter="complete"]').click()
    expect(p.locator('[data-coord-grid]')).to_contain_text("Archived carrier")
    expect(p.locator('[data-coord-grid] [data-hauling-result]')).to_have_count(0)
    p.locator('[data-coord-filter="cargo"]').click()
    expect(p.locator('[data-coord-grid] .carrier-coord-card')).to_have_count(2)
    p.locator('[data-coord-grid] .carrier-coord-card').first.locator('.coord-edit-btn').click()
    expect(p.locator('[data-coord-status]')).to_have_value("loading")
    expect(p.locator('[data-coord-departure]')).to_have_value("2027-01-01T02:00")
    expect(p.locator('[data-coord-eta]')).to_have_value("2027-01-01T03:00")
    p.locator('[data-coord-form] .project-editor-head [data-coord-cancel]').click()
    p.locator('[data-coord-create]').click()
    expect(p.locator('[data-coord-carrier] option')).to_have_count(1)
    expect(p.locator('[data-coord-carrier]')).to_have_value("SYN-001")
    p.locator('[data-coord-purpose]').fill("Unpublished coordination draft")
    p.once("dialog",lambda d:d.dismiss())
    p.locator('[data-coord-form] .project-editor-head [data-coord-cancel]').click()
    expect(p.locator('[data-coord-purpose]')).to_have_value("Unpublished coordination draft")
    p.once("dialog",lambda d:d.accept())
    p.locator('[data-coord-form] .project-editor-head [data-coord-cancel]').click()
    expect(p.locator('[data-coord-editor-shell]')).not_to_be_visible()
    carrier_nav(p,"carrier-management","management")
    expect(p.locator('[data-carrier-register]')).to_be_visible()
    expect(p.locator('[data-dialogue-manage]')).to_be_visible()
    p.screenshot(path=str(out/f"carrier-management-{size[0]}.png"),animations="disabled")
    p.locator('[data-carrier-register]').click()
    expect(p.locator('[data-carrier-callsign]')).to_be_enabled()
    expect(p.locator('[data-carrier-delete]')).not_to_be_visible()
    p.locator('[data-carrier-form] [data-carrier-cancel]:visible').click()
    p.locator('[data-dialogue-manage]').click()
    expect(p.locator('[data-dialogue-list]')).to_contain_text("Synthetic welcome line.")
    expect(p.locator('[data-carrier-dialogue-link="published"]')).to_be_visible()
    p.locator('[data-dialogue-text]').fill("Unsaved dialogue draft")
    p.locator('[data-carrier-dialogue-link="settings"]').click()
    p.locator('[data-dialogue-hangar-min]').fill("150")
    p.locator('[data-carrier-dialogue-link="published"]').click()
    expect(p.locator('[data-publish-atc-id]')).to_have_value("Synthetic voice")
    p.locator('[data-publish-atc-id]').fill("Unpublished voice")
    p.screenshot(path=str(out/f"carrier-voice-{size[0]}.png"),animations="disabled")
    p.locator('[data-carrier-dialogue-link="library"]').click()
    expect(p.locator('[data-dialogue-text]')).to_have_value("Unsaved dialogue draft")
    p.locator('[data-carrier-dialogue-link="settings"]').click()
    expect(p.locator('[data-dialogue-hangar-min]')).to_have_value("150")
    p.locator('[data-carrier-dialogue-link="published"]').click()
    expect(p.locator('[data-publish-atc-id]')).to_have_value("Unpublished voice")
    assert s.calls["/api/carriers/dialogue"]==1,s.calls
    p.locator('[data-dialogue-carrier]').select_option("shared:squad")
    expect(p.locator('[data-carrier-dialogue-link="published"]')).not_to_be_visible()
    expect(p.locator('[data-dialogue-text]')).to_be_disabled()
    expect(p.locator('[data-dialogue-save]')).to_be_disabled()
    p.locator('[data-dialogue-editor-shell] .project-editor-head [data-dialogue-cancel]').click()
    p.locator('[data-carrier-owner-shortcut="mine"]').click()
    expect(p.locator('[data-carrier-owner-filter]')).to_have_value("mine")
    expect(p.locator('[data-carrier-search]')).to_have_value("SYN-001")
    expect(p.locator('[data-carrier-grid] .carrier-card')).to_have_count(1)
    p.go_back();expect(p.locator('#carrier-management')).to_be_visible()
    p.go_forward();expect(p.locator('#carrier-directory')).to_be_visible()
    carrier_nav(p,"carrier-coordination","coordination")
    expect(p.locator('[data-hauling-capacity]')).to_have_value("1234")
    expect(p.locator('[data-coord-filter="cargo"]')).to_have_attribute("aria-pressed","true")
    carrier_nav(p,"carrier-help","help")
    expect(p.locator('.carrier-info-panel')).to_contain_text("Manual intent")
    expect(p.locator('#carrier-overview')).not_to_be_visible()
    carrier_nav(p,"carrier-overview","overview")
    assert counts==stable,(counts,stable)
    assert not writes,writes
    s.valid();s.close()
    print(f"Carrier Operations at {size[0]}px: registry filters, retained plans and drafts, owner editors, voice views, shared-pool restrictions, history and no navigation reads.")

def verify_carrier_roles(browser,url):
    for access,owns in (("public",False),("no_access",False),("member",False),("member",True),("officer",False),("site_admin",False)):
        s=Scenario(browser,url,SIZES[0],access=access);counts,writes=carrier_fixture(s,owns=owns);p=s.page
        approved=access in ("member","officer","site_admin")
        manager=access in ("officer","site_admin")
        p.goto(url+"/carriers/#carrier-coordination",wait_until="domcontentloaded")
        carrier_settled(p,"ready" if approved else "restricted")
        expect(p.locator('#carrier-coordination')).to_be_visible()
        if approved:
            expect(p.locator('[data-coord-board]')).to_be_visible()
            assert p.locator('[data-coord-create]').is_visible()==(owns or manager)
            assert p.locator('[data-coord-create-note]').is_visible()==(not owns and not manager)
        else:
            expect(p.locator('[data-coord-signed-out]')).to_be_visible()
            expect(p.locator('[data-coord-board]')).not_to_be_visible()
            expect(p.locator('[data-carrier-coordination]')).to_have_text("—")
            assert counts["coordination"]==0,counts
            expect(p.locator('[data-carrier-login="coordination"]')).to_have_attribute("href","/api/auth/login?return=%2Fcarriers%2F%23carrier-coordination")
        carrier_nav(p,"carrier-management","management")
        assert p.locator('[data-carrier-register]').is_visible()==approved
        assert p.locator('[data-dialogue-manage]').is_visible()==(approved and (owns or access=="site_admin"))
        if not approved:expect(p.locator('[data-carrier-management-gate]')).to_be_visible()
        carrier_nav(p,"carrier-directory","directory")
        assert p.locator('[data-carrier-owner-wrap]').is_visible()==approved
        assert p.locator('[data-squad-carrier-grid] .carrier-edit-btn').count()==(1 if manager else 0)
        if manager:
            p.locator('[data-squad-carrier-grid] .carrier-edit-btn').click()
            expect(p.locator('[data-carrier-delete]')).not_to_be_visible()
            p.locator('[data-carrier-form] [data-carrier-cancel]:visible').click()
        if access=="site_admin":
            carrier_nav(p,"carrier-management","management")
            p.locator('[data-dialogue-manage]').click()
            expect(p.locator('[data-dialogue-list]')).to_contain_text("Synthetic welcome line.")
            p.locator('[data-dialogue-carrier]').select_option("shared:squad")
            expect(p.locator('[data-dialogue-save]')).to_be_enabled()
            expect(p.locator('[data-carrier-dialogue-link="published"]')).not_to_be_visible()
            p.locator('[data-dialogue-editor-shell] .project-editor-head [data-dialogue-cancel]').click()
        if approved:
            p.goto(url+"/carriers/?member=other-id",wait_until="domcontentloaded")
            carrier_settled(p)
            expect(p.locator('#carrier-directory')).to_be_visible()
            expect(p.locator('[data-carrier-member-filter]')).to_contain_text("Another CMDR")
            expect(p.locator('[data-carrier-grid] .carrier-card')).to_have_count(1)
            expect(p.locator('[data-carrier-scope]')).to_have_text("Carriers in filtered registry")
            carrier_nav(p,"carrier-management","management")
            expect(p.locator('[data-carrier-owner-shortcut="mine"]')).to_have_attribute("href","../carriers/?ownership=mine#carrier-directory")
        assert not writes,writes
        s.valid();s.close()
    for registry_failure,coord_failure in ((False,True),(True,False)):
        s=Scenario(browser,url,SIZES[0],access="member");counts,writes=carrier_fixture(s,registry_failure=registry_failure,coord_failure=coord_failure);p=s.page
        p.goto(url+"/carriers/",wait_until="domcontentloaded")
        expect(p.locator('[data-carrier-workspaces]')).to_have_attribute("data-carrier-registry-state","error" if registry_failure else "ready")
        expect(p.locator('[data-carrier-workspaces]')).to_have_attribute("data-carrier-coord-state","error" if coord_failure else "ready")
        if registry_failure:
            expect(p.locator('[data-carrier-count]')).to_have_text("—")
            expect(p.locator('[data-carrier-coordination]')).to_have_text("3")
            carrier_nav(p,"carrier-management","management")
            expect(p.locator('[data-carrier-management-status]')).to_contain_text("Registry unavailable")
            expect(p.locator('[data-carrier-register]')).not_to_be_visible()
        else:
            expect(p.locator('[data-carrier-count]')).to_have_text("9")
            expect(p.locator('[data-carrier-coordination]')).to_have_text("—")
            carrier_nav(p,"carrier-coordination","coordination")
            expect(p.locator('[data-coord-feed-status]')).to_contain_text("Coordination service unavailable")
            expect(p.locator('[data-coord-signed-out]')).not_to_be_visible()
            expect(p.locator('[data-coord-board]')).not_to_be_visible()
        assert not writes,writes
        s.valid();s.close()
    print("Carrier Operations: public and denied gates, members with/without carriers, officer/admin privileges, owner-filter routes and independent feed failures.")

def capture_carrier_geometry(browser,url,base_revision,out):
    results=[]
    baseline={}
    if base_revision:
        baseline={"/carriers/":subprocess.check_output(["git","show",f"{base_revision}:carriers/index.html"],cwd=ROOT),
                  "/js/carriers.js":subprocess.check_output(["git","show",f"{base_revision}:js/carriers.js"],cwd=ROOT)}
    for size in SIZES:
        result={"size":size}
        if baseline and b'data-carrier-workspaces' not in baseline["/carriers/"]:
            s=Scenario(browser,url,size,baseline=baseline);counts,writes=carrier_fixture(s);p=s.page
            p.goto(url+"/carriers/",wait_until="domcontentloaded")
            expect(p.locator('[data-carrier-count]')).to_have_text("9")
            expect(p.locator('[data-carrier-coordination]')).to_have_text("3")
            result["before"]={"height":p.evaluate("document.body.scrollHeight")}
            s.valid();s.close()
        s=Scenario(browser,url,size);counts,writes=carrier_fixture(s);p=s.page
        p.goto(url+"/carriers/",wait_until="domcontentloaded");carrier_settled(p)
        result["after"]=carrier_geometry(p)
        assert result["after"]["visible"]==["carrier-overview"] and result["after"]["width"]<=size[0]+2,result
        assert result["after"]["actionsTop"]<size[1],result
        if "before" in result:assert result["after"]["height"]<result["before"]["height"]*.8,result
        s.valid();s.close();results.append(result)
    (out/"carrier-geometry.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print("Carrier Operations geometry:",json.dumps(results,indent=2))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--base-revision",default="")
    parser.add_argument("--chromium-executable",default=None,help="Optional preinstalled Chromium for local qualification")
    parser.add_argument("--output",type=Path,default=ROOT/"member-portal-screenshots")
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    baseline=base_files(args.base_revision);results=[]
    with server() as url,sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium_executable)
        legacy=bool(baseline and b"loadDashboardFeed" not in baseline["/js/member-dashboard.js"])
        focused_baseline=bool(baseline and b"data-portal-view" in baseline["/member/"])
        if legacy:print("Baseline failure reproduction:",verify_baseline(browser,url,baseline))
        verify_independence(browser,url);verify_timeout(browser,url);verify_roles(browser,url);verify_frontier_reconnect(browser,url);verify_dock_market_controls(browser,url)
        verify_public_dock_controls(browser,url)
        verify_station_stock(browser,url)
        verify_command_navigation(browser,url,args.output)
        verify_trade_roles(browser,url,args.output)
        capture_trade_geometry(browser,url,args.base_revision,args.output)
        verify_mc_roles(browser,url)
        capture_mc_geometry(browser,url,args.base_revision,args.output)
        verify_carrier_roles(browser,url)
        capture_carrier_geometry(browser,url,args.base_revision,args.output)
        for size in (SIZES[0],SIZES[-1]):
            verify_current_operations(browser,url,size)
            verify_event_schedule_access(browser,url,size)
            verify_combat_assignment_access(browser,url,size)
            verify_focused_workspaces(browser,url,size,args.output)
            verify_trade_workspaces(browser,url,size,args.output)
            verify_order_execution_handoff(browser,url,size,args.output)
            verify_scout_personal_reservations(browser,url,size)
            verify_reward_action_access(browser,url,size)
            verify_mc_workspaces(browser,url,size,args.output)
            verify_carrier_page(browser,url,size,args.output)
            verify_logistics(browser,url,size,args.output)
            verify_wing_mining(browser,url,size,args.output)
            verify_crew(browser,url,size,args.output)
            verify_carrier_staging(browser,url,size,args.output)
            verify_multi_operation(browser,url,size,args.output)
            verify_mixed_suppliers(browser,url,size,args.output)
        for size in SIZES:
            item={"size":size}
            if baseline:
                s=Scenario(browser,url,size,access="site_admin",baseline=baseline)
                expect(s.page.locator('[data-dashboard-orders-preview]')).to_contain_text("Synthetic Daily Order")
                expect(s.page.locator('[data-dashboard-rewards-badge]')).to_contain_text("2,500,000")
                item["before"]=capture(s,args.output,f"before-{size[0]}")
                s.valid();s.close()
            s=Scenario(browser,url,size,access="site_admin")
            settled(s);item["after"]=capture(s,args.output,f"after-{size[0]}")
            after=item["after"]
            assert after["scrollWidth"]<=after["width"]+2,after
            assert after["dailyOrders"]["y"]<size[1],after
            assert all(after[key] is None for key in ("pathway","connections","logistics","officer")),after
            assert after["rewards"]["y"]>0,after
            if legacy:assert after["dailyOrders"]["y"]<item["before"]["dailyOrders"]["y"],item
            elif baseline:
                assert after["dailyOrders"]["y"]<=item["before"]["dailyOrders"]["y"]+96,item
                if focused_baseline:
                    # Already-modernized baseline: preserve Stage 2A's height; a
                    # subsequent unrelated UX checkpoint need not reduce it again.
                    assert after["bodyHeight"]<=item["before"]["bodyHeight"]+32,item
                else:
                    assert after["bodyHeight"]<=item["before"]["bodyHeight"]*.65,item
            s.valid();s.close();results.append(item)
        browser.close()
    (args.output/"geometry.json").write_text(json.dumps(results,indent=2),encoding="utf-8")
    print(json.dumps(results,indent=2))
    print("Member Portal browser qualification passed on independent data, timeout/retry, roles, sign-in and four layouts.")

if __name__=="__main__":main()
