"""Real Chromium test of the existing Daily Orders report card and advisory.
No auth, external requests, or actual member/Elite data.
"""
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site-ux-audit"
OUT.mkdir(exist_ok=True)
css = (ROOT / "css/mission-control-orders-v2.css").read_text(encoding="utf-8")
source = (ROOT / "js/daily-orders-v2.js").read_text(encoding="utf-8")
marker = "  frontierSync?.addEventListener('click',syncFrontierActivity);"
assert source.count(marker) == 1
source = source.replace(marker, "  window.progressFixture=reportBlock; window.personalFixture=personalOrderEvidence;\n"+marker)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    try:
        for width in (1300, 780, 390):
            page = browser.new_page(viewport={"width": width, "height": 950}, locale="en-US")
            errors, requests = [], []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.on("request", lambda request: requests.append(request.url))
            page.set_content(
                '<html><head><style>:root{--muted:#9db3ba;--accent:#24d3eb;--line:#34515b}'
                'body{margin:12px;background:#0b141a;color:#e8faff;font:16px Arial}*{box-sizing:border-box}'
                + css + '</style></head><body><section data-daily-orders><div data-orders-list>'
                '<span>Fixture</span></div></section></body></html>'
            )
            page.add_script_tag(content=source)
            page.evaluate("""() => {
              const now=Date.now(),iso=new Date(now).toISOString();
              const order={id:'one',revision:1,task:'Influence',reporting:{type:'inf',target:8},workCycle:{cycleId:'work-1'}};
              const total={orderId:'one',type:'inf',unit:'INF',sourceCycleId:'work-1',revision:1,contribution:5,eventCount:1};
              const evidence=personalFixture(order,'published-1',{connected:true,orderCycleId:'published-1',verifiedOrders:[total],recentEvents:[{timestamp:iso,orderMatches:[total]}]},now);
              const report={id:'r1',orderId:'one',reportType:'inf',workCycleId:'work-1',score:2,createdAt:iso,updatedAt:iso,canEdit:true,canDelete:true,counts:{inf2:1}};
              const summary={workCycleId:'work-1',revision:1,squad:{score:2,reportCount:1},viewer:{score:2}};
              const block=progressFixture(order,summary,[report],total,{contribution:5},{observedAt:iso,manual:{state:'complete'},verified:{state:'complete'}},evidence);
              document.querySelector('[data-orders-list]').replaceChildren(block);
            }""")
            assert page.get_by_text("Possible overlap · compare your records", exact=True).is_visible()
            assert not page.locator(".mc-manual-comparison").is_visible()
            page.locator(".mc-manual-report > summary").click()
            assert page.get_by_text("Possible overlap · review your reports", exact=True).is_visible()
            assert page.locator(".mc-compare-values b").all_text_contents() == ["2 INF", "5 INF"]
            assert "TRACKED 7 / 8 INF" in page.locator(".mc-report-head strong").inner_text()
            page.locator(".mc-comparison-events summary").click()
            assert page.locator(".mc-comparison-events li").count() == 1
            assert page.locator(".mc-comparison-events li").is_visible()
            overflow = page.locator(".mc-manual-comparison").evaluate(
                "(node) => node.scrollWidth > node.clientWidth + 1 || node.getBoundingClientRect().right > innerWidth + 1"
            )
            assert not overflow, width
            page.locator(".mc-my-reports > summary").click()
            assert page.locator("[data-edit-report]").is_visible()
            assert page.locator("[data-delete-report]").is_visible()
            assert not requests, requests
            assert not errors, errors
            page.screenshot(path=str(OUT / f"manual-fallback-review-{width}.png"), full_page=True)
            print(f"{width}px: visible advisory, matching evidence, original report controls/score, no new requests or overflow")
            page.close()
    finally:
        browser.close()
