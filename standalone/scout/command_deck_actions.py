"""Fixed local UI requests and explicit non-reporting preference changes.

No action accepts credentials, arbitrary arguments, shell commands or file paths.
The existing desktop owns all confirmations, preferences and service changes.
"""
import time

ACTIONS={
    "connections":"Connections",
    "reporting":"Reporting",
    "exploration":"Exploration",
    "activity":"Activity",
    "settings":"Settings",
    "website_dialog":None,
    "verify_saved_website":None,
    "refresh_squadron":None,
    "surveyor_enable":None,
    "surveyor_pause":None,
    "raven_dialog":None,
    "report_review":None,
    "statistics":None,
    "updates":None,
    "update_install":None,
    "diagnostics":None,
    "journal_dialog":None,
    "hud_control":None,
    "hud_application":None,
    "legacy_window":None,
    "return_to_deck":None,
    "exit_scout":None,
}
PREFERENCES={
    "tray_on":("closeToTray",True),"tray_off":("closeToTray",False),
    "minimized_on":("launchMinimized",True),"minimized_off":("launchMinimized",False),
    "startup_on":("startWithWindows",True),"startup_off":("startWithWindows",False),
    "theme_imperial":("theme","imperial"),"theme_arctic":("theme","arctic"),
    "animations_on":("animations",True),"animations_off":("animations",False),
    "primary_on":("primaryDeck",True),"primary_off":("primaryDeck",False),
    "compact_on":("compact",True),"compact_off":("compact",False),
}
MAX_ACTION=64

def encode_action(action):
    if type(action) is not str or action not in ACTIONS and action not in PREFERENCES:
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
    """Engine-thread dispatcher. Opening native UI is not reporting approval."""
    from release_policy import command_deck_available
    if not command_deck_available() or app.closed:
        return False
    encode_action(action)
    if action in ("surveyor_enable","surveyor_pause"):
        return app.request_deck_surveyor(action=="surveyor_enable")
    if action=="updates":
        return app.show_updates()
    if action=="update_install":
        return app.install_update()
    if action=="refresh_squadron":
        return app.refresh_deck_squadron()
    if action=="verify_saved_website":
        return app.check_deck_website()
    if action=="hud_application":
        from hud_application import request_launch
        return request_launch(app)
    if action=="legacy_window":
        app.show_window()
        return True
    if action=="return_to_deck":
        return app.request_deck_focus()
    if action=="exit_scout":
        from tkinter import messagebox
        app.show_window()
        if messagebox.askyesno("Exit Mongrel Scout","Exit Scout and stop its local services?",parent=app.root):
            app.close()
        return True
    if action in PREFERENCES:
        key,value=PREFERENCES[action]
        return app.apply_deck_preference(key,value)
    if action in ("statistics","report_review","website_dialog","raven_dialog","diagnostics","journal_dialog","hud_control"):
        # Existing dialogs need their actual parent on screen.
        app.show_window()
        if action=="journal_dialog":
            app.command_shell.show("Settings")
            app.choose()
        elif action=="hud_control":
            app.command_shell.show("Connections")
            # Keep the existing connect confirmation; require one also for
            # a disconnect/cancel requested from the preview renderer.
            from tkinter import messagebox
            if app.hud_bridge is None and not app.restore_pending or messagebox.askyesno(
                    "HUD connection","Disconnect HUD or cancel its pending restore?",parent=app.root):
                app.toggle_hud_bridge()
        elif action=="statistics":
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
        elif action=="diagnostics":
            app.command_shell.show("Settings")
            app.show_diagnostics()
    else:
        app.show_window()
        app.command_shell.show(ACTIONS[action])
    return True
