"""Browser layout smoke with an isolated fixture; no live account or release access."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = Path(sys.argv[1] if len(sys.argv) > 1 else "mongrel-tools-ui-artifacts").resolve()
ARTIFACTS.mkdir(parents=True, exist_ok=True)
GITHUB = "https://github.com/CMDRWolf258/mongrels-squadron/releases/"
def offer(product, seq, tag):
    asset = "MongrelScout-Candidate-Windows.zip" if product == "scout" else "MongrelHUDAdvancedSetup.exe"
    return {"sequence": seq, "publishedAt": "2026-12-20T17:00:00Z",
            "download": GITHUB+"download/"+tag+"/"+asset, "release": GITHUB+"tag/"+tag,
            "supporting": GITHUB+"download/"+tag+"/"+(asset+".sha256" if product=="scout" else "MongrelHUDAdvanced-ThirdPartyNotices.zip")}
MANIFEST = {"scout": offer("scout", 214, "mongrel-scout-rc-"+"a"*12),
            "hud": offer("hud", 331, "mongrel-hud-advanced-cb8f91a55179")}
CHECK = """<script>
window.addEventListener('load',()=>{
  const check=()=>{
    const root=document.documentElement;
    const legacy=location.pathname.includes('/legacy/');
    const fit=root.scrollWidth<=innerWidth+1;
    const links=legacy?!!document.querySelector('a[href="/api/downloads/mongrel-scout"]')&&!!document.querySelector('a[href="/api/downloads/mongrel-hud"]'):
      document.querySelector('[data-tool-download="scout"]')?.href.startsWith('https://github.com/CMDRWolf258/mongrels-squadron/releases/download/')&&
      document.querySelector('[data-tool-download="hud"]')?.href.includes('/mongrel-hud-advanced-cb8f91a55179/MongrelHUDAdvancedSetup.exe')&&
      !!document.querySelector('[data-tool-release="hud"]')?.href.includes('/mongrel-hud-advanced-cb8f91a55179')&&
      document.querySelector('[data-tool-status="hud"]')?.textContent.includes('Build 331');
    const cards=[...document.querySelectorAll('.tool-card')];
    const inside=cards.length===2&&cards.every(card=>{const r=card.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth+1&&r.width>100;});
    const nav=!!document.querySelector('[data-nav] a[href$="mongrel-tools/"]');
    const guide=document.getElementById('community-data');
    const setup=legacy||guide?.open===true&&!!guide.querySelector('a[href="/member/#mongrel-scout-setup"]')&&
      guide.getBoundingClientRect().right<=innerWidth+1&&guide.textContent.includes('Enable public EDDN on docking');
    root.dataset.toolsQa=[fit,links,inside,nav,setup].every(Boolean)?'passed':'failed';
    root.dataset.toolsQaWidth=String(innerWidth);
  };
  setTimeout(check,1200);
});
</script>"""
class Handler(SimpleHTTPRequestHandler):
    def log_message(self,*_): pass
    def reply(self,data,kind):
        raw=data.encode()
        self.send_response(200);self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=="/api/downloads/mongrel-tools":
            return self.reply(json.dumps(MANIFEST),"application/json")
        if path=="/api/auth/session":
            return self.reply('{"authenticated":false}',"application/json")
        if path in ("/mongrel-tools/","/mongrel-tools/legacy/"):
            content=(ROOT/path.strip("/")/"index.html").read_text(encoding="utf-8")
            return self.reply(content.replace("</body>",CHECK+"</body>"),"text/html; charset=utf-8")
        super().do_GET()

chrome=which("google-chrome") or which("chromium") or which("chromium-browser")
if not chrome: raise SystemExit("Chrome is required for the Mongrel Tools browser smoke")
server=ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=str(ROOT)))
Thread(target=server.serve_forever,daemon=True).start()
try:
    for width,height in ((1440,900),(1024,768),(640,900)):
        for name,route in (("tools","/mongrel-tools/#community-data"),("legacy","/mongrel-tools/legacy/")):
            url=f"http://127.0.0.1:{server.server_port}{route}"
            with TemporaryDirectory() as profile:
                args=[chrome,"--headless","--no-sandbox","--disable-dev-shm-usage","--disable-background-networking","--disable-gpu","--hide-scrollbars",
                      f"--user-data-dir={profile}",f"--window-size={width},{height}","--virtual-time-budget=5000"]
                result=run(args+["--dump-dom",url],capture_output=True,text=True,timeout=30,check=True)
                if 'data-tools-qa="passed"' not in result.stdout:
                    (ARTIFACTS/f"{name}-{width}-error.html").write_text(result.stdout,encoding="utf-8")
                    raise AssertionError(f"{name} at {width}px did not pass the browser checks")
                run(args+[f"--screenshot={ARTIFACTS/name}-{width}.png",url],capture_output=True,timeout=30,check=True)
                print(f"{name}: {width}x{height} release links, responsive bounds, setup links and navigation passed",flush=True)
finally:
    server.shutdown()
