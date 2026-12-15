"""Isolated WebView2 renderer. No exposed Python methods or network listener."""
import argparse
import json
from pathlib import Path
import sys
from threading import Event
from command_deck_model import decode,MAX_FRAME

def script_for(model):
    # JSON string literal passed to JSON.parse, never interpolated executable
    # user data, HTML, selectors or arbitrary method names.
    literal=json.dumps(json.dumps(model,ensure_ascii=True,allow_nan=False),ensure_ascii=True)
    return "window.renderScout(JSON.parse("+literal+"))"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",type=Path)
    args=parser.parse_args()
    import webview
    html=Path(__file__).with_name("command_deck.html").read_text(encoding="utf-8")
    # Only the isolated synthetic qualification exposes a result callback.
    # The actual preview exposes no Python APIs.
    verified=Event()
    class TestAck:
        def ack(self,value):
            if value=="Synthetic <test>":
                verified.set()
    window=webview.create_window("Mongrel Scout | Command Deck preview",html=html,width=1250,height=800,
                                 min_size=(880,560),background_color="#070c14",text_select=True,
                                 js_api=TestAck() if args.self_test else None)
    def worker():
        try:
            if not window.events.loaded.wait(25):
                raise RuntimeError("Deck did not load")
            if args.self_test:
                from command_deck_model import frame
                data=frame(None,None,age=None)
                data["commander"]="Synthetic <test>"
                window.run_js(script_for(data))
                window.run_js("window.pywebview.api.ack(document.getElementById('commander').textContent)")
                renderer=getattr(window.gui,"renderer","unknown")
                args.self_test.write_text(json.dumps({"ok":verified.wait(10) and renderer=="edgechromium","renderer":renderer}),encoding="utf-8")
                return
            while True:
                raw=sys.stdin.buffer.readline(MAX_FRAME+2)
                if not raw:
                    break
                try:
                    model=decode(raw)
                except (ValueError,UnicodeError):
                    break
                window.run_js(script_for(model))
        finally:
            window.destroy()
    # Force WebView2. Do not silently substitute the legacy IE renderer.
    webview.start(worker,gui="edgechromium",debug=False,private_mode=True,http_server=False)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
