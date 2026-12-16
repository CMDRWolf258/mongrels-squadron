"""Optional offline Chromium check. Install Playwright and its Chromium for this test only."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "downloads/mongrel-hud/controller.html").read_text(encoding="utf-8")
SIZES = [(1024, 768), (820, 1180), (1180, 820), (768, 1024)]
# Synthetic fixture, never included in the packaged controller.
SUMMARY = {
    "ok": True,
    "store": {"ready": True, "enabled": True, "count": 120, "counts": {"crime": 2},
              "systems": 15, "bodies": 24, "stations": 40, "sources": {}, "reports": 3,
              "bytes": 524288, "limit": 67108864, "days": 90, "research": ["Contact mapping"],
              "lastEvent": "CrimeBountyPayoff", "lastStamp": "2026-12-11T00:01:09Z",
              "scan": {"state": "scanning", "files": 17, "total": 30, "lines": 23400}},
    "health": [{"name": label, "state": state} for label, state in [
        ("EDMC journal", "stale"), ("Scout", "connected"), ("HUD", "connected"),
        ("iPad controller", "connected"), ("Local storage", "connected"), ("Evidence", "connected"),
        ("Journal scan", "scanning"), ("Raven adapter", "disabled"), ("Spansh", "connected"),
        ("EDData", "TLS validation failed"), ("Raven", "unknown"), ("Ardent Insight", "not configured")]]
}


def check():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(has_touch=True)
        page.set_default_timeout(4000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        # Supply just the document and the paired local command response. No network access.
        page.route("**/*", lambda route: route.fulfill(content_type="text/html",
                   body=HTML.replace("load();setInterval(load,1000);", "")) if
                   route.request.resource_type == "document" else route.abort())
        page.goto("http://localhost:43858/")
        page.evaluate("""summary=>{
            document.querySelector("#pair").style.display="none";
            window.calls=[];
            window.fetch=async (path,options)=>{
                calls.push([path,JSON.parse(options.body).action]);
                return {ok:true,json:async()=>summary};
            }
        }""", SUMMARY)
        page.tap("#intelTabButton")
        page.wait_for_selector("#intelCheck11")
        for width, height in SIZES:
            page.set_viewport_size({"width": width, "height": height})
            metrics = page.evaluate("""() => ({
                viewport:[innerWidth,innerHeight],
                document:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],
                outside:[...document.querySelectorAll('#intelTab button, #intelTab summary')].filter(e=>{
                    if (!e.getClientRects().length) return false;
                    const r=e.getBoundingClientRect();
                    return r.height<44 || r.left<0 || r.right>innerWidth+.5;
                }).map(e=>e.id||e.textContent)
            })""")
            assert metrics["document"][0]<=width and metrics["document"][1]<=height and not metrics["outside"], metrics
        page.tap("#intelCheck9 summary")
        page.tap("#intelResearch summary")
        page.tap("#intelRefresh")
        assert page.locator("#intelCheck9").evaluate("e=>e.open")
        assert page.locator("#intelResearch").evaluate("e=>e.open")
        page.tap("#intelExport")
        page.tap("#intelCancel")
        page.tap("#hudTabButton")
        assert page.locator("#intelTab").is_hidden() and page.locator("#hudTab").is_visible()
        assert page.evaluate("calls") == [["/api/intelligence", action] for action in
                                          ("status", "status", "export", "cancel")]
        assert not errors, errors
        browser.close()
        print("Synthetic tablet orientations, touch targets, local actions and disclosure state passed")


if __name__ == "__main__":
    check()
