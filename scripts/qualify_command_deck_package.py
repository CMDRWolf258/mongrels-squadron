"""Exercise packaged WebView2 against an inherited synthetic pipe outside checkout."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import shutil
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"standalone"/"scout"))
from command_deck_model import frame,encode

with TemporaryDirectory(prefix="scout-deck-package-") as folder:
    work=Path(folder)
    exe=work/"MongrelScout.exe"
    shutil.copyfile(Path(sys.argv[1]).resolve(),exe)
    report=work/"deck-report.json"
    model=frame(None,None,age=None)
    model["commander"]="Synthetic <test>"
    env=os.environ.copy()
    env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
    result=subprocess.run([str(exe),"--command-deck-renderer-test",str(report)],
                          input=encode(model),stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          cwd=work,env=env,timeout=100,check=False)
    # Only a synthetic isolated run: expose fixed stage/readiness evidence on
    # failure, not a screenshot, arbitrary stdout or personal data.
    expected={b"renderer_ready",b"website_dialog",b"hud_application",b"hud_desktop_studio",b"theme_arctic",
              b"verify_saved_website",b"refresh_squadron",b"reporting_start_share",b"surveyor_enable",b"updates",b"update_install"}
    print("Renderer exit:",result.returncode,"actions:",
          [line.decode("ascii") for line in result.stdout.splitlines() if line in expected],
          "stderr bytes:",len(result.stderr),flush=True)
    if not report.is_file():
        raise RuntimeError("Packaged Command Deck renderer report missing")
    data=json.loads(report.read_text(encoding="utf-8"))
    print(data,flush=True)
    if result.returncode!=0:
        raise RuntimeError("Packaged Command Deck renderer exited unsuccessfully at "+str(data.get("stage","unknown")))
    assert data.get("ok") is True and data.get("renderer")=="edgechromium" and data.get("miningHistory") is True and data.get("flightBriefing") is True
    assert result.stdout.splitlines().count(b"renderer_ready")==1, "Missing or duplicate readiness handshake"
    assert [line for line in result.stdout.splitlines() if line!=b"renderer_ready"]==[b"website_dialog",b"hud_application",b"hud_desktop_studio",b"theme_arctic",b"verify_saved_website",b"refresh_squadron",b"reporting_start_share",b"surveyor_enable",b"updates",b"update_install"], "Expected exactly ten allowlisted UI requests"

# The renderer-only fixture above cannot detect the native dashboard flashing
# before the modern window. Exercise the real, packaged default startup too.
if sys.platform=="win32":
    import ctypes
    from ctypes import wintypes
    import time
    user=ctypes.WinDLL("user32",use_last_error=True)
    callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    user.EnumWindows.argtypes=[callback_type,wintypes.LPARAM]
    user.IsWindowVisible.argtypes=[wintypes.HWND]
    user.IsWindowVisible.restype=wintypes.BOOL
    user.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    user.GetLayeredWindowAttributes.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.COLORREF),
        ctypes.POINTER(wintypes.BYTE),ctypes.POINTER(wintypes.DWORD)]
    user.GetLayeredWindowAttributes.restype=wintypes.BOOL
    user.PostMessageW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
    def scout_windows():
        found=[]
        @callback_type
        def inspect(hwnd,_):
            if user.IsWindowVisible(hwnd):
                title=ctypes.create_unicode_buffer(256)
                user.GetWindowTextW(hwnd,title,len(title))
                if title.value.startswith("Mongrel Scout — ") or title.value=="Mongrel Scout | Command Deck":
                    alpha=wintypes.BYTE()
                    flags=wintypes.DWORD()
                    layered=user.GetLayeredWindowAttributes(hwnd,None,ctypes.byref(alpha),ctypes.byref(flags))
                    visible=not (layered and flags.value&2 and alpha.value==0)
                    if visible:found.append((hwnd,title.value))
            return True
        user.EnumWindows(inspect,0)
        return found
    assert not scout_windows(),"Unexpected Scout window before isolated startup"
    with TemporaryDirectory(prefix="scout-primary-startup-") as folder:
        work=Path(folder)
        exe=work/"MongrelScout.exe"
        shutil.copyfile(Path(sys.argv[1]).resolve(),exe)
        journals=work/"journals";journals.mkdir()
        appdata=work/"local";appdata.mkdir()
        env={**os.environ,"LOCALAPPDATA":str(appdata),"PYINSTALLER_RESET_ENVIRONMENT":"1"}
        started=time.monotonic()
        proc=subprocess.Popen([str(exe),"--journal-dir",str(journals),"--show-window"],
            cwd=work,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        visible_deck=None
        first_seen=None
        try:
            while time.monotonic()-started<95:
                assert proc.poll() is None,"Packaged Scout closed before primary window"
                for hwnd,title in scout_windows():
                    assert title=="Mongrel Scout | Command Deck","Legacy dashboard exposed during primary startup"
                    visible_deck=hwnd
                    if first_seen is None:
                        first_seen=time.monotonic()
                        print("Primary Command Deck visible after",round((first_seen-started)*1000),"ms",flush=True)
                if first_seen is not None and time.monotonic()-first_seen>=2:
                    break
                time.sleep(.02)
            assert visible_deck is not None,"Packaged primary dashboard did not appear"
            user.PostMessageW(visible_deck,0x0010,0,0)  # WM_CLOSE
            assert proc.wait(timeout=25)==0,"Packaged Scout did not close cleanly"
            print("Packaged primary startup: no visible legacy dashboard sampled",flush=True)
        finally:
            if proc.poll() is None:
                subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True,timeout=15)
                proc.wait(timeout=15)
