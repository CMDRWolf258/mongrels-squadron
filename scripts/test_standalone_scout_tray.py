"""Offline tray worker and window lifecycle fixtures."""
import sys
import threading
import types
from pathlib import Path
from unittest.mock import Mock

tk = types.ModuleType("tkinter")
tk.filedialog = tk.ttk = tk.messagebox = types.SimpleNamespace()
sys.modules.setdefault("tkinter", tk)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "standalone" / "scout"))
from tray import Tray
from desktop import Desktop


class FakeIcon:
    def __init__(self):
        self.visible = False
        self.stopped = threading.Event()
        self.started = threading.Event()

    def run(self, setup):
        setup(self)
        self.started.set()
        self.stopped.wait(5)

    def stop(self):
        self.stopped.set()


icon = FakeIcon()
actions = []
def factory(open_window, exit_app):
    actions.extend((open_window, exit_app))
    return icon

tray = Tray(factory)
tray.start()
assert icon.started.wait(2) and tray.available()
actions[0]()
actions[0]()
assert tray.actions() == "open" and tray.actions() is None
actions[0]()
actions[1]()
assert tray.actions() == "exit"
tray.close()
tray.join()
assert tray.finished.is_set() and not tray.available()

def broken(*args):
    raise RuntimeError("tray unavailable")
tray = Tray(broken)
tray.start()
tray.join()
assert tray.finished.is_set() and not tray.available()
tray.close()

# Closing before backend initialization must stop it once setup runs.
gate = threading.Event()
late = FakeIcon()
def delayed(*args):
    gate.wait(2)
    return late
tray = Tray(delayed)
tray.start()
tray.close()
gate.set()
tray.join()
assert tray.finished.is_set() and not tray.available() and late.stopped.is_set()

app = Desktop.__new__(Desktop)
app.closed = False
app.update_controller = Mock()
app.update_controller.poll.return_value = False
app.deck_primary = False
app.deck_legacy_override = False
app.deck_hidden = False
app.deck_focus_deadline = None
app.command_deck_preview = None
app.refresh_command_shell = Mock()
app.hidden = False
app.pending_launch_hide = False
app.launch_deadline = 0
app.root = Mock()
app.tray = Mock()
app.tray.available.return_value = False
app.tray.actions.return_value = None
app.close_to_tray = Mock()
app.close_to_tray.get.return_value = True
app.close = Mock()
app.hide_button = Mock()
app.tray_checkbox = Mock()
app.tray_text = Mock()
app.hide_to_tray()
app.root.withdraw.assert_not_called()
app.tray.available.return_value = True
app.window_close()
assert app.hidden
app.close.assert_not_called()
app.tray.available.return_value = False
app.tray_tick()
app.update_controller.poll.assert_called_once_with()
assert not app.hidden
app.root.deiconify.assert_called_once()
app.window_close()
app.close.assert_called_once()
app.tray.actions.return_value = "exit"
app.tray_tick()
assert app.close.call_count == 2
print("Standalone Scout tray lifecycle and fail-visible fixtures passed")

# The startup preference only hides after a working tray is available.
import time
app.tray.actions.return_value = None
app.pending_launch_hide = True
app.launch_deadline = time.monotonic() + 5
app.tray.available.return_value = False
app.tray_tick()
assert not app.hidden and app.pending_launch_hide
app.tray.available.return_value = True
app.tray_tick()
assert app.hidden and not app.pending_launch_hide
app.show_window()
app.pending_launch_hide = True
app.launch_deadline = 0
app.tray_tick()
assert not app.hidden and not app.pending_launch_hide
print("Standalone Scout safe launch-minimized fixtures passed")

# An opt-in primary deck must reopen from the tray, unless recovery mode
# was explicitly requested. It must not replace an already running renderer.
app.open_command_deck = Mock()
app.deck_primary = True
app.tray.actions.return_value = "open"
app.tray_tick()
app.open_command_deck.assert_called_once_with(primary=True)
app.deck_legacy_override = True
app.tray_tick()
assert app.open_command_deck.call_count == 1
app.deck_legacy_override = False
app.tray.actions.return_value = None
app.pending_launch_hide = True
app.launch_deadline = 0
app.tray.available.return_value = False
app.tray_tick()
assert app.open_command_deck.call_count == 2
assert not app.hidden and not app.pending_launch_hide
print("Primary deck tray reopen, timeout and legacy recovery fixtures passed")
