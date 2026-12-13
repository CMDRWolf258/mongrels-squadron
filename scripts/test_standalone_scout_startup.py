"""Startup registry contract using isolated fake registry (never writes actual HKCU)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from startup import Startup, startup_command, RUN_KEY, VALUE_NAME

class Registry:
    HKEY_CURRENT_USER = 1
    KEY_QUERY_VALUE = 1
    KEY_SET_VALUE = 2
    REG_SZ = 1
    def __init__(self):
        self.values = {}
    def OpenKey(self, hive, key, *args):
        assert hive == self.HKEY_CURRENT_USER and key == RUN_KEY
        return self
    CreateKeyEx = OpenKey
    def __enter__(self):
        return self
    def __exit__(self, *args):
        pass
    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise FileNotFoundError()
        return self.values[name]
    def SetValueEx(self, key, name, reserved, kind, value):
        assert name == VALUE_NAME
        self.values[name] = (value, kind)
    def DeleteValue(self, key, name):
        assert name == VALUE_NAME
        del self.values[name]

assert startup_command() is None, "Source checkout must not register autostart"
r = Registry()
r.values["OtherApp"] = ("keep", 1)
command = r'"C:\Program Files\Mongrel\MongrelScout.exe"'
s = Startup(r, command)
assert s.status() == "disabled"
assert s.set_enabled(True) == "enabled"
assert s.set_enabled(False) == "disabled"
assert r.values == {"OtherApp": ("keep", 1)}
r.values[VALUE_NAME] = ("other path", 1)
assert s.set_enabled(True) == "conflict"
assert s.set_enabled(False) == "conflict"
assert r.values[VALUE_NAME] == ("other path", 1)
print("Standalone Scout opt-in startup contract fixtures passed")
