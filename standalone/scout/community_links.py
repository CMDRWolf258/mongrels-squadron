"""On-demand public reference pages, independent of account synchronization."""
from urllib.parse import quote, urlencode

from navigation_observation import address, label, project_navigation

ACTIONS = ("community_inara_system", "community_inara_station", "community_edsm_system")


def observed_location(observation, navigation, collector):
    """Only the qualified journal-owned system and an exact current dock."""
    system = project_navigation(navigation).get("system") or {}
    name = label(system.get("name"))
    if (not collector.live or not collector.system or not name
            or name != observation.system or name != collector.system[0]
            or address(collector.system[1]) != system.get("address")):
        return None
    station = label(collector.dock[0]) if collector.dock and collector.docked_at else ""
    return {"system": name, "station": station}


def project(snapshot, age):
    """Publish names only. No URLs, credentials, raw history or actions' arguments."""
    from expedition_journal import scoped_commander
    if (scoped_commander(snapshot, 0, age) is None
            or snapshot.get("replayingPriorPart") or snapshot.get("journalClock")
            or snapshot["observation"].get("shutdown_observed")):
        return {"system": "", "station": ""}
    location = snapshot.get("communityLocation")
    if not isinstance(location, dict):
        return {"system": "", "station": ""}
    system = label(location.get("system"))
    if not system or system != snapshot["observation"].get("system"):
        return {"system": "", "station": ""}
    return {"system": system, "station": label(location.get("station"))}


def destination(action, snapshot, age):
    """The native owner constructs a fixed HTTPS destination at click time."""
    loc = project(snapshot, age)
    system, station = loc["system"], loc["station"]
    if not system:
        return None
    if action == "community_inara_system":
        base, query = "https://inara.cz/elite/starsystem/", {"search": system}
    elif action == "community_inara_station" and station:
        base, query = "https://inara.cz/elite/station/", {"search": f"{station} [{system}]"}
    elif action == "community_edsm_system":
        base, query = "https://www.edsm.net/en/system", {"systemName": system}
    else:
        return None
    return base + "?" + urlencode(query, quote_via=quote)
