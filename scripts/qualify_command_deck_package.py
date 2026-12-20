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
    assert data.get("ok") is True and data.get("renderer")=="edgechromium"
    assert result.stdout.splitlines().count(b"renderer_ready")==1, "Missing or duplicate readiness handshake"
    assert [line for line in result.stdout.splitlines() if line!=b"renderer_ready"]==[b"website_dialog",b"hud_application",b"hud_desktop_studio",b"theme_arctic",b"verify_saved_website",b"refresh_squadron",b"reporting_start_share",b"surveyor_enable",b"updates",b"update_install"], "Expected exactly ten allowlisted UI requests"
