"""Only opening existing local UI controls is permitted by this migration stage.

No action accepts credentials, arbitrary arguments, shell commands or file paths.
The existing desktop owns all confirmations and service changes.
"""
import time

ACTIONS={
    "connections":"Connections",
    "reporting":"Reporting",
    "exploration":"Exploration",
    "activity":"Activity",
    "settings":"Settings",
    "website_dialog":None,
    "raven_dialog":None,
    "report_review":None,
    "statistics":None,
    "updates":None,
    "diagnostics":None,
}
MAX_ACTION=64

def encode_action(action):
    if type(action) is not str or action not in ACTIONS:
        raise ValueError("Unsupported Command Deck action")
    return action.encode("ascii")+b"\n"

def decode_action(raw):
    if len(raw)>MAX_ACTION or not raw.endswith(b"\n"):
        raise ValueError("Malformed Command Deck action")
    action=raw[:-1].decode("ascii")
    encode_action(action)
    return action

class ActionGate:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.last=None

    def accept(self,action):
        encode_action(action)
        now=self.clock()
        if self.last is not None and now-self.last<1.0:
            return False
        self.last=now
        return True

def dispatch(app,action):
    """Engine-thread dispatcher, development only. Opening UI is not approval."""
    from release_policy import REPORTING_CAPABLE
    if REPORTING_CAPABLE or app.closed:
        return False
    encode_action(action)
    if action in ("statistics","report_review","website_dialog","raven_dialog","updates","diagnostics"):
        # Existing dialogs need their actual parent on screen.
        app.show_window()
        if action=="statistics":
            app.command_shell.show("Activity")
            app.command_shell.show_statistics()
        elif action=="report_review":
            app.command_shell.show("Reporting")
            app.show_report_review()
        elif action=="website_dialog":
            app.command_shell.show("Connections")
            app.show_website()
        elif action=="raven_dialog":
            app.command_shell.show("Connections")
            app.show_raven_connection()
        elif action=="updates":
            app.command_shell.show("Settings")
            app.show_updates()
        elif action=="diagnostics":
            app.command_shell.show("Settings")
            app.show_diagnostics()
    else:
        app.show_window()
        app.command_shell.show(ACTIONS[action])
    return True
