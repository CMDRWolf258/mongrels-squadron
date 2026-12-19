"""Exercise local settings and real cross-process instance ownership."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

module_dir = Path(__file__).resolve().parents[1] / "standalone" / "scout"
sys.path.insert(0, str(module_dir))
from lifecycle import InstanceLock, load_preferences, save_preferences, settings_root

with TemporaryDirectory() as directory:
    root = Path(directory)
    with patch.dict(os.environ, {"LOCALAPPDATA": str(root)}):
        prefs = settings_root()
        assert prefs == root / "MongrelScoutStandaloneDev"
        production = root / "MongrelScout" / "settings.json"
        production.parent.mkdir()
        production.write_bytes(b"production sentinel")
        assert load_preferences(prefs) == (None, "missing")
        folder = root / "Custom Journals"
        save_preferences(prefs, folder)
        assert load_preferences(prefs) == (folder, "loaded")
        save_preferences(prefs, None)
        assert load_preferences(prefs) == (None, "loaded")
        path = prefs / "settings.json"
        original = b'{"schema":99,"journalDirectory":"unknown"}'
        path.write_bytes(original)
        assert load_preferences(prefs) == (None, "unsupported")
        try:
            save_preferences(prefs, folder)
            raise AssertionError("Overwrote future settings")
        except OSError:
            pass
        assert path.read_bytes() == original
        path.write_bytes(b"broken")
        assert load_preferences(prefs) == (None, "invalid")
        path.unlink()
        save_preferences(prefs, folder)
        with patch("lifecycle.os.replace", side_effect=OSError("synthetic")):
            try:
                save_preferences(prefs, None)
                raise AssertionError("Expected atomic replacement failure")
            except OSError:
                pass
        assert load_preferences(prefs) == (folder, "loaded")
        assert not list(prefs.glob("settings-*.tmp"))
        lock = InstanceLock(prefs)
        code = ("import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
                "from lifecycle import InstanceLock; lock=InstanceLock(Path(sys.argv[2])); "
                "sys.exit(0 if lock.acquire() else 7)")
        args = [sys.executable, "-c", code, str(module_dir), str(prefs)]
        try:
            assert lock.acquire()
            assert subprocess.run(args, timeout=15).returncode == 7
        finally:
            lock.close()
        assert subprocess.run(args, timeout=15).returncode == 0
        # Child exit releases lock without deleting the lock file.
        assert lock.acquire()
        lock.close()
        assert production.read_bytes() == b"production sentinel"
print("Standalone Scout local preferences and cross-process ownership fixtures passed")


from lifecycle import load_background_preferences, save_background_preferences
with TemporaryDirectory() as directory:
    root = Path(directory)
    folder = root / "Journals"
    assert load_background_preferences(root) == (False, False)
    save_preferences(root, folder)
    save_background_preferences(root, True, True)
    assert load_preferences(root) == (folder, "loaded")
    assert load_background_preferences(root) == (True, True)
    save_preferences(root, None)
    assert load_background_preferences(root) == (True, True)
    save_background_preferences(root, False, False)
    assert load_preferences(root) == (None, "loaded")
print("Background preferences persist without losing journal configuration")

from lifecycle import load_hud_startup,save_hud_startup,save_deck_preferences
with TemporaryDirectory() as directory:
    root=Path(directory)
    assert not load_hud_startup(root)
    save_preferences(root,root/"Journals")
    save_hud_startup(root,True)
    save_background_preferences(root,True,False)
    save_deck_preferences(root,"arctic",True,False)
    assert load_hud_startup(root)
    assert load_preferences(root)==(root/"Journals","loaded")
    save_hud_startup(root,False)
    assert not load_hud_startup(root)
    (root/"settings.json").write_text('{"schema":1,"launchAdvancedHud":"true"}')
    assert not load_hud_startup(root)
print("Advanced HUD startup is opt-in and preserves existing preferences")
