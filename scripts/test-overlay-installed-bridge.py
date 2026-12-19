"""Inert unit tests for explicit installed sidecar command and HUD lifecycle."""
from pathlib import Path
import os,sys,tempfile
from unittest.mock import patch
from types import SimpleNamespace
from threading import RLock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"experiments/overlay-renderer"))
from installed_preview import sidecar_command,InstalledPreview,installed_supervisor,open_studio
from studio_layout import defaults,replace_panel,save

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    exe=root/"MongrelOverlayCandidate.exe"
    exe.write_bytes(b"inert")
    layout=root/"layout.json"
    config=defaults()
    config["enabled"]=True
    config=replace_panel(config,"combat","navigation",{"visible":True})
    save(layout,config)
    app=SimpleNamespace(store=SimpleNamespace(lock=RLock(),data={"profile":"combat"}),
        layout_snapshot=lambda:{"masterVisible":True})
    with patch("installed_preview.sys.platform","win32"),patch("installed_preview.active_executable",return_value=exe) as verify:
        with patch.dict(os.environ,{"PYTHONPATH":"untrusted","PYTHONHOME":"untrusted"}):
            command,options=sidecar_command(root,"--renderer")
        assert command==[str(exe.resolve()),"--renderer"]
        assert options["env"]["PYINSTALLER_RESET_ENVIRONMENT"]=="1"
        assert "PYTHONPATH" not in options["env"] and "PYTHONHOME" not in options["env"]
        assert Path(options["cwd"])==root.resolve()
        preview=InstalledPreview(app,sidecar_root=root,studio_path=layout,studio_profile="combat",unified=True)
        assert preview.launch_spec()[0]==command
        supervisor=installed_supervisor(app,layout,root)
        assert supervisor.desired()[0][0]=="combat"
        assert supervisor.mode=="unified"
        with patch("installed_preview.subprocess.Popen") as popen:
            open_studio(root,layout)
            args=popen.call_args.args[0]
            assert args[:4]==[str(exe.resolve()),"--studio","--layout",str(layout.resolve())]
            assert args[4]=="--save-close-request"
            assert Path(args[5]).parent==layout.resolve().parent
            assert popen.return_value.studio_save_request==Path(args[5])
        assert verify.call_count==3
    with patch("installed_preview.sys.platform","win32"),patch("installed_preview.active_executable",return_value=None):
        try: sidecar_command(root,"--renderer")
        except ValueError: pass
        else: raise AssertionError("unverified executable accepted")
print("Installed bridge: verified command, isolated environment, unified supervisor and explicit Studio launch passed")

# User-managed launch is separate and does not pass through official verification.
from installed_preview import user_runtime_executable
with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    official=base/"official";official.mkdir()
    custom=base/"custom";custom.mkdir()
    exe=custom/"MongrelOverlayCandidate.exe";exe.write_bytes(b"explicit user-selected runtime")
    nested=official/"modified";nested.mkdir()
    (nested/exe.name).write_bytes(b"inert")
    for path in (official,nested,base):
        try: user_runtime_executable(official,path)
        except ValueError: pass
        else: raise AssertionError("overlapping official and custom storage accepted")
    with patch("installed_preview.sys.platform","win32"),patch("installed_preview.active_executable") as verified:
        command,options=sidecar_command(official,"--renderer",user_runtime=custom)
        assert command==[str(exe.resolve()),"--renderer"]
        assert Path(options["cwd"])==custom.resolve()
        with patch("installed_preview.subprocess.Popen") as launch:
            open_studio(official,base/"layout.json",user_runtime=custom)
            assert launch.call_args.args[0][:2]==[str(exe.resolve()),"--studio"]
        verified.assert_not_called()
print("Explicit user-managed renderer and Studio paths are separate from official integrity and update selection")
