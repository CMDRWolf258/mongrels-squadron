"""Opt-in current-user startup for the eventual packaged Scout desktop."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "MongrelScoutStandaloneDev"


def startup_command():
    # Never register a temporary source checkout, Python interpreter, or test runner.
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return None
    executable = Path(sys.executable)
    if executable.name.casefold() != "mongrelscout.exe" or not executable.is_file():
        return None
    return subprocess.list2cmdline([str(executable)])


class Startup:
    def __init__(self, registry=None, command=None):
        self.command = startup_command() if command is None else command
        self.registry = registry
        if self.command and registry is None:
            import winreg
            self.registry = winreg

    def status(self):
        if self.command is None:
            return "unavailable"
        r = self.registry
        try:
            with r.OpenKey(r.HKEY_CURRENT_USER, RUN_KEY, 0, r.KEY_QUERY_VALUE) as key:
                value, kind = r.QueryValueEx(key, VALUE_NAME)
            return "enabled" if kind == r.REG_SZ and value == self.command else "conflict"
        except FileNotFoundError:
            return "disabled"
        except OSError:
            return "error"

    def set_enabled(self, enabled):
        if type(enabled) is not bool:
            raise ValueError("Expected boolean")
        state = self.status()
        if state not in {"enabled", "disabled"}:
            return state
        if (state == "enabled") == enabled:
            return state
        r = self.registry
        try:
            with r.CreateKeyEx(r.HKEY_CURRENT_USER, RUN_KEY, 0,
                               r.KEY_QUERY_VALUE | r.KEY_SET_VALUE) as key:
                try:
                    value, kind = r.QueryValueEx(key, VALUE_NAME)
                    present = True
                except FileNotFoundError:
                    present = False
                if present and (kind != r.REG_SZ or value != self.command):
                    return "conflict"
                if enabled:
                    r.SetValueEx(key, VALUE_NAME, 0, r.REG_SZ, self.command)
                elif present:
                    r.DeleteValue(key, VALUE_NAME)
            return self.status()
        except OSError:
            return "error"
