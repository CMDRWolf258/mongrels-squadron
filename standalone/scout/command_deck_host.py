"""Isolated WebView2 renderer. No exposed Python methods or network listener."""
import argparse
import json
from pathlib import Path
import sys
import os
from threading import Event,Thread
from command_deck_model import decode,MAX_FRAME

def script_for(model):
    # JSON string literal passed to JSON.parse, never interpolated executable
    # user data, HTML, selectors or arbitrary method names.
    literal=json.dumps(json.dumps(model,ensure_ascii=True,allow_nan=False),ensure_ascii=True)
    return "window.renderScout(JSON.parse("+literal+"))"

def input_stream():
    """PyInstaller windowed mode omits sys.stdin even with a redirected pipe."""
    if sys.stdin is not None:
        return sys.stdin.buffer
    if os.name!="nt":
        raise RuntimeError("No inherited input stream")
    import ctypes
    import msvcrt
    from ctypes import wintypes
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.GetStdHandle.argtypes=[wintypes.DWORD]
    kernel.GetStdHandle.restype=wintypes.HANDLE
    kernel.GetFileType.argtypes=[wintypes.HANDLE]
    kernel.GetFileType.restype=wintypes.DWORD
    handle=kernel.GetStdHandle(wintypes.DWORD(-10))
    if not handle or kernel.GetFileType(handle)!=3:
        raise RuntimeError("No inherited input pipe")
    return os.fdopen(msvcrt.open_osfhandle(handle,os.O_RDONLY|os.O_BINARY),"rb")

def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",type=Path)
    parser.add_argument("--pipe-test",type=Path)
    args=parser.parse_args(argv)
    test=args.self_test or args.pipe_test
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
                                 js_api=TestAck() if test else None)
    def worker():
        try:
            if not window.events.loaded.wait(25):
                raise RuntimeError("Deck did not load")
            if test:
                if args.pipe_test:
                    with input_stream() as stream:
                        data=decode(stream.readline(MAX_FRAME+2))
                else:
                    from command_deck_model import frame
                    data=frame(None,None,age=None)
                    data["commander"]="Synthetic <test>"
                window.run_js(script_for(data))
                window.run_js("window.pywebview.api.ack(document.getElementById('commander').textContent)")
                renderer=getattr(window.gui,"renderer","unknown")
                test.write_text(json.dumps({"ok":verified.wait(10) and renderer=="edgechromium","renderer":renderer}),encoding="utf-8")
                return
            with input_stream() as stream:
                while True:
                    raw=stream.readline(MAX_FRAME+2)
                    if not raw:
                        break
                    try:
                        model=decode(raw)
                    except (ValueError,UnicodeError):
                        break
                    window.run_js(script_for(model))
        finally:
            try:
                window.destroy()
            except Exception:
                pass
    # Force WebView2. Do not silently substitute the legacy IE renderer.
    # A user may close the preview while input is blocked. Only the renderer
    # thread is disposable; never keep the engine or its lock alive for it.
    webview.start(lambda:Thread(target=worker,daemon=True,name="DeckInput").start(),
                  gui="edgechromium",debug=False,private_mode=True,http_server=False)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
