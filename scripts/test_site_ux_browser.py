"""Shared site UX audit: real Chromium, local checkout, intercepted synthetic API.
The generic page sweep is deliberately a guest/unauthorized layout check; the
existing authenticated workspace suites test real controller states in depth.
"""
from collections import Counter
from contextlib import contextmanager
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlparse, urljoin
import json
import re
import subprocess

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site-ux-audit"
OUT.mkdir(exist_ok=True)

class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass

@contextmanager
def server():
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(ROOT))) as http:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{http.server_port}"
        finally:
            http.shutdown()
            thread.join()

class Ids(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
    def handle_starttag(self, tag, attrs):
        self.ids.update(v for k,v in attrs if k=="id")

def verify_registry():
    src = (ROOT/"js/site.js").read_text(encoding="utf-8")
    items = re.findall(r"\badd\('([^']+)','[^']+','([^']+)'",src)
    assert len(items)==len({k for k,_ in items}) and len(items)>=65
    for key,path in items:
        if path.startswith("https://"): continue
        name,_,anchor=path.partition("#")
        file=ROOT/name/"index.html"
        assert file.is_file(),(key,path)
        if anchor:
            parsed=Ids()
            parsed.feed(file.read_text(encoding="utf-8"))
            assert anchor in parsed.ids,(key,path)
    return len(items)

def pages():
    names = subprocess.check_output(["git","ls-files","*.html"],cwd=ROOT,text=True).splitlines()
    paths=[]
    for name in names:
        if name!="index.html" and not name.endswith("/index.html"): continue
        src=(ROOT/name).read_text(encoding="utf-8",errors="replace")
        # The repository also contains an independent, historical starter shell
        # under mongrels-squadron-site/ with its own js/site.js (not the shared UI).
        scripts=re.findall(r"""<script\b[^>]*\bsrc=["']([^"']+)["']""",src,re.I)
        shared=any(urlparse(urljoin("/"+name,script)).path=="/js/site.js" for script in scripts)
        if shared and re.search(r"<main(?:\s|>)",src,re.I) and re.search(r"\bdata-nav(?:\s|>|=)",src):
            paths.append("/"+name.removesuffix("index.html"))
    assert len(paths)>=30,paths
    return sorted(paths)

class Scenario:
    def __init__(self,browser,url,size,access="public"):
        self.url=url
        self.access=access
        self.calls=Counter()
        self.writes=[]
        self.errors=[]
        self.context=browser.new_context(viewport={"width":size[0],"height":size[1]},reduced_motion="reduce",has_touch=size[0]<=900)
        self.context.route("**/*",self.route)
        self.page=self.context.new_page()
        self.page.set_default_timeout(8000)
        self.page.on("pageerror",lambda error: self.errors.append(str(error)))
    def route(self,route):
        req=route.request
        parsed=urlparse(req.url)
        if req.url.startswith("data:"): return route.continue_()
        if not req.url.startswith(self.url+"/"): return route.abort()
        if not parsed.path.startswith("/api/"): return route.continue_()
        self.calls[parsed.path]+=1
        if req.method not in ("GET","HEAD"):
            self.writes.append((req.method,parsed.path))
            return route.fulfill(status=403,json={"error":"synthetic_test_blocked"})
        if parsed.path=="/api/auth/session":
            approved=self.access!="public"
            return route.fulfill(json={"authenticated":approved,"access":self.access,"accessLabel":self.access,"displayName":"Synthetic Commander","sub":"synthetic-ux"})
        if parsed.path=="/api/assistant" and self.access!="public":
            return route.fulfill(json={"ok":True})
        return route.fulfill(status=401,json={"ok":False,"error":"synthetic_unauthorized"})
    def go(self,path):
        p=self.page
        p.goto(self.url+path,wait_until="domcontentloaded")
        expect(p.locator(".site-header-command")).to_be_visible()
        for sheet in ["navigation-v2","command-ui"]:
            p.locator(f"link[data-{sheet}]").evaluate("e=>e.sheet || new Promise((r,j)=>{e.addEventListener('load',r,{once:true});e.addEventListener('error',j,{once:true});setTimeout(()=>j(new Error('stylesheet timeout')),8000)})")
        if self.access!="public":
            expect(p.locator(".member-access-menu")).to_be_visible()
        p.evaluate("document.fonts.ready")
        return p
    def finish(self):
        assert not self.writes,self.writes
        self.context.close()

GEOMETRY="""() => {
 const h=document.querySelector('.nav-wrap-v2'), b=h.querySelector('.brand'),
 a=h.querySelector('.command-header-actions'), first=h.querySelector('.nav-links-v2>a'),
 last=h.querySelector('.nav-links-v2>a[data-nav-destination=join]'),
 r=e=>e.getBoundingClientRect(), t=b.querySelector('.brand-text strong');
 return {w:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth,
  header:h.scrollWidth,available:h.clientWidth,
  brandClear:innerWidth<=1060||(Math.max(r(b).right,r(t).right)<=r(first).left+2),
  actionsClear:innerWidth<=1060||r(last).right<=r(a).left+2,
  assistantFloat:!![...document.querySelectorAll('.mongrel-assistant-launcher')].find(e=>e.getClientRects().length),
  assistantOpen:!!document.querySelector('.mongrel-assistant-panel:not([hidden])')};
}"""

def sweep(browser,url,paths):
    rows=[]
    # Sweep all shared-header pages at two representative widths, then boundary-
    # test the manual and home at compact touch and ultrawide resolutions.
    selected={"/","/guides/","/guides/bgs/","/member/","/trading/","/operations/","/carriers/","/wolf-bgs/"}
    sizes=[(390,844,paths),(1366,900,paths)]
    sizes.extend((w,h,sorted(selected.intersection(paths))) for w,h in [(320,740),(820,1180),(5120,1440)])
    for w,h,subset in sizes:
        s=Scenario(browser,url,(w,h))
        for path in subset:
            s.errors.clear()
            print(f"Audit {w}px {path}",flush=True)
            p=s.go(path)
            dims=p.evaluate(GEOMETRY)
            rows.append({"path":path,"width":w,**dims,"pageErrors":list(s.errors)})
            # Write the complete partial audit before assertions to aid diagnostics.
            (OUT/"geometry.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")
            assert dims["header"]<=dims["available"]+2 and dims["brandClear"] and dims["actionsClear"],(path,w,dims)
            assert not dims["assistantFloat"] and not dims["assistantOpen"],(path,w,dims)
            if path in ("/","/guides/") and w in (390,1366,5120):
                p.screenshot(path=str(OUT/f"{path.strip('/') or 'home'}-{w}.png"),animations="disabled")
                if path=="/guides/" and w!=5120:
                    p.locator(".guide-hub-grid").first.evaluate("e=>window.scrollTo(0,e.getBoundingClientRect().top+window.scrollY-160)")
                    p.screenshot(path=str(OUT/f"guide-cards-{w}.png"),animations="disabled")
        s.finish()
    return rows

def test_finder(browser,url):
    searches=[("combat pvp field manual","pvp-guide","public"),("ax combat field manual","ax-guide","public"),
      ("carrier management","carrier-management","member"),("strategic assessment","bgs-assessment","site_admin"),
      ("bgs system control deck","bgs-system-deck","site_admin"),("bgs faction alerts","bgs-alerts","site_admin"),
      ("historical intelligence","bgs-history","site_admin"),("assistant knowledge gaps","assistant-gaps","site_admin"),
      ("knowledge workshop","knowledge-workshop","site_admin"),("discord onboarding","discord-onboarding","site_admin")]
    for access,w in [("public",390),("no_access",390),("member",320),("officer",1061),("site_admin",1366),("site_admin",1440),("site_admin",5120)]:
        s=Scenario(browser,url,(w,900),access)
        p=s.go("/")
        dims=p.evaluate(GEOMETRY)
        assert dims["header"]<=dims["available"]+2 and dims["brandClear"] and dims["actionsClear"],(access,w,dims)
        # Keyboard skip is the first actionable element.
        p.keyboard.press("Tab")
        expect(p.locator(".command-skip-link")).to_be_focused()
        p.keyboard.press("Enter")
        expect(p.locator("main")).to_be_focused()
        p.locator(".command-finder-trigger").click()
        d=p.locator(".command-finder")
        expect(d.locator('[data-nav-destination="assistant"]')).to_be_visible()
        before=s.calls.copy()
        for query,key,role in searches:
            d.get_by_role("searchbox").fill(query)
            allowed=role=="public" or (role=="member" and access in ("member","officer","site_admin")) or access=="site_admin"
            assert d.locator(f'[data-nav-destination="{key}"]').count()==int(allowed),(access,query)
        p.keyboard.press("Escape")
        assert s.calls==before,(access,before,s.calls)
        s.finish()

def test_guide(browser,url):
    for w,h in [(320,740),(390,844),(820,1180),(1366,900)]:
        s=Scenario(browser,url,(w,h))
        p=s.go("/guides/bgs/")
        nav=p.locator("nav.guide-shortcuts")
        toggle=nav.locator(".command-guide-toggle")
        target=nav.locator('a[href="#operations"]')
        if w<=900:
            expect(toggle).to_be_visible()
            expect(target).not_to_be_visible()
            toggle.click()
            expect(target).to_be_visible()
            expect(toggle).to_have_attribute("aria-expanded","true")
            p.wait_for_function("() => document.querySelector('.guide-shortcuts').getBoundingClientRect().top <= document.querySelector('.site-header').getBoundingClientRect().bottom+3")
            if w in (390,820):
                p.screenshot(path=str(OUT/f"guide-picker-{w}.png"),animations="disabled")
            p.keyboard.press("Escape")
            expect(toggle).to_be_focused()
            toggle.click()
        else:
            expect(toggle).not_to_be_visible()
        target.click()
        expect(p).to_have_url(re.compile("#operations$"))
        expect(target).to_have_attribute("aria-current","location")
        if w<=900: expect(toggle).to_have_attribute("aria-expanded","false")
        p.wait_for_function("""() => {
          const t=document.querySelector('#operations').getBoundingClientRect();
          const n=document.querySelector('.guide-shortcuts').getBoundingClientRect();
          return t.top>=n.bottom-2 && t.top<innerHeight;
        }""")
        assert not s.errors,s.errors
        s.finish()

def test_assistant(browser,url):
    for w,h in [(390,844),(820,1180),(1366,900),(1440,900),(5120,1440)]:
        s=Scenario(browser,url,(w,h),"member")
        p=s.go("/")
        panel=p.locator(".mongrel-assistant-panel")
        expect(panel).not_to_be_visible()
        expect(p.locator(".mongrel-assistant-launcher")).not_to_be_visible()
        if w<=1060:
            p.locator("[data-menu-toggle]").click()
            entry=p.locator(".command-compact-assistant-link")
        elif w>=1440:
            entry=p.locator(".command-assistant-link")
        else:
            p.locator('[data-nav-key="resources"] > summary').click()
            entry=p.locator('[data-nav-key="resources"] [data-nav-destination="assistant"]')
        expect(entry).to_be_visible()
        entry.click()
        expect(panel).to_be_visible()
        if w<=620:
            expect(p).to_have_url(re.compile("/assistant/$"))
        else:
            expect(p).to_have_url(url+"/")
            expect(panel.get_by_role("button",name="Close assistant")).to_be_focused()
            assert p.evaluate("document.body.classList.contains('assistant-open')")== (w<=900)
        expect(panel.locator("[data-assistant-status]")).to_contain_text("Read-only")
        if w in (390,820,1440):
            p.screenshot(path=str(OUT/f"assistant-{w}.png"),animations="disabled")
        if w>620:
            p.wait_for_load_state("networkidle")
            before=s.calls.copy()
            p.keyboard.press("Escape")
            expect(panel).not_to_be_visible()
            assert not p.evaluate("document.body.classList.contains('assistant-open')")
            assert s.calls==before,(w,before,s.calls)
            if w==820:
                p.locator("[data-menu-toggle]").click()
                p.locator(".command-compact-assistant-link").click()
                expect(panel).to_be_visible()
                p.set_viewport_size({"width":390,"height":844})
                expect(panel).to_have_attribute("hidden","")
                assert not p.evaluate("document.body.classList.contains('assistant-open')")
                expect(p).to_have_url(url+"/")
        assert not s.errors,s.errors
        s.finish()

def main():
    count=verify_registry()
    paths=pages()
    with server() as url, sync_playwright() as pw:
        browser=pw.chromium.launch()
        test_finder(browser,url)
        test_guide(browser,url)
        test_assistant(browser,url)
        rows=sweep(browser,url,paths)
        browser.close()
    overflow=[r for r in rows if r["scroll"]>r["w"]+2]
    errors=[r for r in rows if r["pageErrors"]]
    print(f"{count} registered destinations; {len(paths)} pages; {len(rows)} guest viewport checks; 7 finder/access cases; 4 manual and 5 assistant widths.")
    print("Guest page-overflow observations:",json.dumps(overflow))
    print("Guest script-error observations:",json.dumps(errors))
    print("No shared header overlap, idle floating assistant, or non-GET API request in these scenarios.")

if __name__=="__main__":
    main()
