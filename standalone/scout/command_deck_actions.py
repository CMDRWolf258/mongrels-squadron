"""Fixed local UI requests and explicit non-reporting preference changes.

No action accepts credentials, arbitrary arguments, shell commands or file paths.
The existing desktop owns all confirmations, preferences and service changes.
"""
import time
from hud_desktop import ACTIONS as HUD_DESKTOP_ACTIONS
from expedition_journal import ACTIONS as JOURNAL_ACTIONS
from mining_history import ACTIONS as MINING_HISTORY_ACTIONS
from logistics_brief import ACTIONS as LOGISTICS_ACTIONS
from community_links import ACTIONS as COMMUNITY_ACTIONS

ACTIONS={
    "connections":"Connections",
    "reporting":"Reporting",
    "exploration":"Exploration",
    "activity":"Activity",
    "settings":"Settings",
    "website_dialog":None,
    "eddn_toggle":None,
    "eddn_extra":None,
    "eddn_codex":None,
    "station_market":None,
    "station_inventory":None,
    "inara_dialog":None,
    "reporting_start":None,
    "reporting_start_share":None,
    "reporting_stop":None,
    "scout_link_on":None,
    "scout_link_off":None,
    "raven_start":None,
    "raven_stop":None,
    "verify_saved_website":None,
    "refresh_squadron":None,
    "open_mission_control":None,
    "open_mining_review":None,
    "surveyor_enable":None,
    "surveyor_pause":None,
    "raven_dialog":None,
    "report_review":None,
    "statistics":None,
    "updates":None,
    "update_install":None,
    "diagnostics":None,
    "journal_dialog":None,
    "carto_confirm_empty":None,
    "hud_control":None,
    "surface_destinations":None,
    "personal_bookmarks":None,
    "race_courses":None,
    "hud_application":None,
    "legacy_window":None,
    "return_to_deck":None,
    "exit_scout":None,
    **{"hud_desktop_"+action:None for action in HUD_DESKTOP_ACTIONS},
    **{action:None for action in JOURNAL_ACTIONS+MINING_HISTORY_ACTIONS+LOGISTICS_ACTIONS+COMMUNITY_ACTIONS},
}
PREFERENCES={
    "tray_on":("closeToTray",True),"tray_off":("closeToTray",False),
    "minimized_on":("launchMinimized",True),"minimized_off":("launchMinimized",False),
    "startup_on":("startWithWindows",True),"startup_off":("startWithWindows",False),
    "hud_start_on":("launchAdvancedHud",True),"hud_start_off":("launchAdvancedHud",False),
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
    if action in COMMUNITY_ACTIONS:
        return app.open_community_link(action)
    if action in LOGISTICS_ACTIONS:
        return app.request_logistics_brief(action)
    if action in MINING_HISTORY_ACTIONS:
        return app.request_mining_history(action)
    if action in JOURNAL_ACTIONS:
        return app.request_expedition_journal(action)
    if action=="carto_confirm_empty":
        return app.request_carto_checkpoint()
    if action in ("surveyor_enable","surveyor_pause"):
        return app.request_deck_surveyor(action=="surveyor_enable")
    if action in ("reporting_start","reporting_start_share","reporting_stop","scout_link_on","scout_link_off","raven_start","raven_stop"):
        return app.request_deck_reporting(action)
    if action=="updates":
        return app.show_updates()
    if action=="update_install":
        return app.install_update()
    if action=="open_mining_review":
        # The archive owns its first-party Discord Site Admin session. Do not
        # expose Scout bearer credentials or delegate archive mutations.
        import webbrowser
        return webbrowser.open_new_tab("https://ten16-archive.pages.dev/mining-review.html")
    if action=="open_mission_control":
        # Fixed, authenticated website destination; no arbitrary renderer URL.
        from website_identity import HOST
        import webbrowser
        return webbrowser.open_new_tab("https://"+HOST+"/operations/#daily-orders")
    if action=="refresh_squadron":
        return app.refresh_deck_squadron()
    if action=="verify_saved_website":
        return app.check_deck_website()
    if action.startswith("hud_desktop_"):
        return app.desktop_hud_request(action.removeprefix("hud_desktop_"))
    if action=="hud_application":
        from hud_application import request_launch
        return request_launch(app)
    if action=="legacy_window":
        app.show_window()
        return True
    if action=="return_to_deck":
        return app.request_deck_focus()
    if action in PREFERENCES:
        key,value=PREFERENCES[action]
        return app.apply_deck_preference(key,value)
    if action in ("station_market","station_inventory","inara_dialog","eddn_toggle","eddn_extra","eddn_codex","statistics","report_review","website_dialog","raven_dialog","diagnostics","journal_dialog","hud_control","surface_destinations","personal_bookmarks","exit_scout","race_courses"):
        # Routine dialogs remain desktop-owned, but do not expose the recovery
        # dashboard or accept arbitrary renderer arguments.
        return app.open_deck_dialog(action)
    else:
        app.show_window()
        app.command_shell.show(ACTIONS[action])
    return True
