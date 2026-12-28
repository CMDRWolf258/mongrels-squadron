"""Exercise the actual member board pages with local, synthetic read-only feeds."""
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright, expect
import os

ROOT=Path(__file__).resolve().parents[1]
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
@contextmanager
def server():
    with ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=str(ROOT))) as http:
        thread=Thread(target=http.serve_forever,daemon=True);thread.start()
        try: yield f"http://127.0.0.1:{http.server_port}"
        finally: http.shutdown();thread.join()

VIEWER={"access":"member","displayName":"Synthetic CMDR","commander":"Synthetic CMDR","userId":"synthetic"}
BASE={"status":"active","scope":"system","system":"Synthetic System","fundingMode":"none",
      "targetTons":5000,"squadTons":2000,"contributorCount":1,"updatedAt":"2026-12-28T00:00:00Z"}
JOBS=[dict(BASE,id="target",title="Finite target",canEdit=True),
      dict(BASE,id="open",title="Open target",targetTons=0),
      dict(BASE,id="met",title="Met target",squadTons=5000),
      dict(BASE,id="paused",title="Paused job",status="paused")]
CARRIER={"status":"planned","activityType":"loading","carrierName":"Synthetic Carrier","carrierCallsign":"SYN-001",
         "commodity":"Steel","targetQuantity":4000,"remainingQuantity":3000,"updatedAt":"2026-12-28T00:00:00Z"}
POSTS=[dict(CARRIER,id="cargo",purpose="Finite carrier cargo"),
       dict(CARRIER,id="unknown",purpose="Unknown carrier cargo",remainingQuantity=0),
       dict(CARRIER,id="done",purpose="Completed carrier cargo",status="complete"),
       dict(CARRIER,id="move",purpose="Relocation only",activityType="relocation",commodity="",targetQuantity=0,remainingQuantity=0)]

def run(browser,origin,width,access="member"):
    context=browser.new_context(viewport={"width":width,"height":900},reduced_motion="reduce")
    page=context.new_page();calls=[];errors=[];failed=False
    page.on("pageerror",lambda error:errors.append(str(error)))
    member=access=="member";paused=False;updated=False
    def handle(route):
        nonlocal paused,updated
        parsed=urlparse(route.request.url);path=parsed.path;method=route.request.method
        if parsed.netloc!=urlparse(origin).netloc:route.abort();return
        if not path.startswith("/api/"):route.continue_();return
        calls.append((method,path))
        if method!="GET":
            if member and method=="PUT" and path=="/api/colonization-jobs":
                # Simulate legitimate pause/resume mutation: metadata response defaults progress to zero.
                body=route.request.post_data_json
                if body["action"]=="status":
                    paused=body["status"]=="paused";updated=True
                    route.fulfill(json={"ok":True,"job":dict(JOBS[0],status=body["status"],squadTons=0,contributorCount=0)})
                    return
            route.fulfill(status=405,json={"ok":False,"error":"fixture_read_only"});return
        if path=="/api/auth/session":
            route.fulfill(json={"authenticated":member,"access":access,"displayName":"Synthetic CMDR","membershipVerified":member,"userId":"synthetic"});return
        if path=="/api/colonization-jobs":
            if not member:route.fulfill(status=401,json={"error":"member_required"});return
            if failed:route.fulfill(status=503,json={"error":"unavailable"});return
            job=dict(JOBS[0],status="paused" if paused else "active",squadTons=2100 if updated else 2000)
            route.fulfill(json={"ok":True,"viewer":VIEWER,"canPost":True,"jobs":[job,*JOBS[1:]],"observedMarkets":[]});return
        if path=="/api/carriers":
            resource=parse_qs(parsed.query).get("resource",[""])[0]
            if resource=="coordination":
                route.fulfill(status=200 if member else 403,json={"posts":POSTS} if member else {"error":"member_required"});return
            route.fulfill(json={"carriers":[],"viewer":VIEWER if member else None});return
        if path=="/api/trades":
            route.fulfill(json={"routes":[],"viewer":VIEWER if member else None,"configured":True,"canPost":member});return
        if path=="/api/frontier/status":
            route.fulfill(json={"configured":True,"connected":False});return
        route.fulfill(status=404,json={"error":"not_in_fixture"})
    page.route("**/*",handle)
    page.goto(origin+"/trading/#colonization-jobs",wait_until="domcontentloaded")
    colony=page.locator("[data-colony-private]")
    if not member:
        expect(page.locator("[data-colony-sign-in]")).to_be_visible()
        expect(colony).to_be_hidden()
        expect(page.locator("[data-hauling-result]")).to_have_count(0)
        page.goto(origin+"/carriers/#carrier-coordination",wait_until="domcontentloaded")
        expect(page.locator("[data-coord-signed-out]")).to_be_visible()
        expect(page.locator("[data-coord-board]")).to_be_hidden()
        expect(page.locator("[data-hauling-result]")).to_have_count(0)
        assert not any(p=="/api/carriers" and m!="GET" for m,p in calls)
        context.close();return
    expect(colony).to_be_visible()
    target=page.locator(".colonization-job-card").filter(has_text="Finite target")
    result=target.locator("[data-hauling-result]")
    expect(result).to_contain_text("3,000 t")
    expect(result).to_contain_text("Shiploads")
    expect(page.locator(".colonization-job-card").filter(has_text="Open target")).to_contain_text("Open-ended job")
    expect(page.locator(".colonization-job-card").filter(has_text="Met target")).to_contain_text("Posted target met")
    field=page.locator("[data-hauling-capacity]")
    # Changing capacity never makes a logistics API request.
    count=len([x for x in calls if x[1] in ("/api/colonization-jobs","/api/carriers")])
    field.fill("1234");expect(result).to_contain_text("532 t")
    expect(result.locator(".hauling-metrics strong").nth(1)).to_have_text("3")
    field.fill("400");expect(result.locator(".hauling-metrics strong").nth(1)).to_have_text("8")
    expect(result).to_contain_text("200 t")
    field.fill("0");expect(field).to_have_attribute("aria-invalid","true")
    expect(result.locator(".hauling-metrics strong").nth(1)).to_have_text("—")
    field.fill("1234");expect(result).to_contain_text("532 t")
    assert count==len([x for x in calls if x[1] in ("/api/colonization-jobs","/api/carriers")])
    assert result.evaluate("(e)=>e.scrollWidth<=e.clientWidth+1")
    assert field.evaluate("(e)=>e.getBoundingClientRect().right<=innerWidth+1")
    # Refresh failure must not continue advertising a stale load estimate.
    failed=True;page.locator("[data-colony-refresh]").click()
    expect(result).to_contain_text("Job data not confirmed")
    expect(page.locator("[data-colony-status]")).to_have_text("unavailable")
    failed=False;page.locator("[data-colony-refresh]").click()
    expect(result).to_contain_text("532 t")
    # Status mutation must not allow the default zero progress to overwrite verified GET data.
    page.locator("[data-colony-filter]").select_option("all")
    target.locator('[data-colony-action="pause"]').click()
    expect(target.locator("[data-hauling-result]")).to_have_count(0)
    expect(target).to_contain_text("2,100 / 5,000 t",timeout=10000)
    target.locator('[data-colony-action="resume"]').click()
    expect(result).to_contain_text("2,900 t",timeout=10000)
    expect(result).to_contain_text("432 t")
    # Shared browser-local capacity survives actual navigation between boards.
    colony.locator(".hauling-planner a").click()
    board=page.locator("[data-coord-board]");expect(board).to_be_visible()
    expect(field).to_have_value("1234")
    cargo=page.locator(".carrier-coord-card").filter(has_text="Finite carrier cargo").locator("[data-hauling-result]")
    expect(cargo).to_contain_text("532 t")
    expect(page.locator(".carrier-coord-card").filter(has_text="Unknown carrier cargo")).to_contain_text("Remaining cargo not confirmed")
    expect(page.locator(".carrier-coord-card").filter(has_text="Relocation only").locator("[data-hauling-result]")).to_have_count(0)
    field.fill("1000");expect(cargo.locator(".hauling-metrics strong").nth(1)).to_have_text("3")
    expect(cargo).to_contain_text("1,000 t")
    page.locator('[data-coord-filter="complete"]').click()
    expect(page.locator("[data-hauling-result]")).to_have_count(0)
    expect(board.locator('.hauling-planner a[href="../member/#carrier-staging"]')).to_be_visible()
    board.locator('.hauling-planner a[href="/trading/#colonization-jobs"]').click()
    expect(field).to_have_value("1000")
    expect(result).to_contain_text("900 t")
    assert not errors,errors
    assert all(m=="GET" or (m=="PUT" and p=="/api/colonization-jobs") for m,p in calls),calls
    context.close()
    print(f"Actual logistics pages passed at {width}px")

if __name__=="__main__":
    with server() as origin,sync_playwright() as p:
        options={"executable_path":os.environ["CHROMIUM_EXECUTABLE"]} if os.environ.get("CHROMIUM_EXECUTABLE") else {}
        browser=p.chromium.launch(**options)
        for width in (1366,390):run(browser,origin,width)
        run(browser,origin,390,access="public")
        browser.close()
        print("Signed-out member-only isolation passed")
