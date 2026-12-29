"""Paired controller view and bounded edits of the actual Studio settings."""
import studio_layout as layout
import studio_library as library
from activity_focus import STUDIO_DIMMABLE
from datetime import datetime, timezone
from combat_frame import project_ax_equipment, project_foot, project_foot_equipment
from backpack_frame import project_foot_backpack
from foot_mission_frame import project_foot_missions
from frame_contract import mapping, label
from mining_frame import number


def attach_ax_equipment(state, *, now=None):
    """Derive the AX card from the same detached snapshot as /api/state.

    No extra Scout calls, targets, cached motherships or planned builds.
    """
    if state.get("profile") != "ax":
        return state
    scout = state.get("scout")
    if state.get("connected") is not True:
        model = {"state":"OFFLINE"}
    elif not isinstance(scout, dict) or "axEquipment" not in (scout.get("supportedCapabilities") if isinstance(scout.get("supportedCapabilities"), list) else []):
        model = {"state":"UNSUPPORTED"}
    else:
        model = project_ax_equipment(scout, now=now) or {"state":"WAITING"}
    state["axEquipmentView"] = model
    return state


def attach_foot_dashboard(state, *, now=None):
    """One read-only dashboard from the same detached controller snapshot.

    Do not make a second Scout request, cache old observations, or infer
    missing suit or inventory data. No additional saved layout authority.
    """
    if state.get("profile") != "onfoot":
        return state
    now = now or datetime.now(timezone.utc)
    scout = mapping(state.get("scout"))
    live = state.get("connected") is True
    foot = project_foot(scout, now) if live else None
    dashboard = {"state": "OBSERVED" if foot is not None else "WAITING" if live else "OFFLINE"}
    if foot is not None:
        status = mapping(scout.get("status"))
        dashboard.update(vitals=foot, observedAt=status["timestamp"],
                         system=label(mapping(scout.get("system")).get("name")),
                         body=label(status.get("bodyName")),
                         danger=bool(status["flags"] & (1 << 22)))
        # Same current-session Status observation; do not borrow ship/Rhino GPS.
        lat = number(status.get("latitude"), -90, 90)
        lon = number(status.get("longitude"), -180, 180)
        if status["flags"] & (1 << 21) and lat is not None and lon is not None:
            dashboard["position"] = {"latitude": lat, "longitude": lon}
    caps = scout.get("supportedCapabilities")
    excluded = scout.get("unsupportedCapabilities")
    for name, capability, projection in (
            ("equipment", "footEquipment", project_foot_equipment),
            ("backpack", "footBackpack", project_foot_backpack)):
        if not live:
            model = {"state": "OFFLINE"}
        elif not isinstance(caps, list) or capability not in caps or (
                isinstance(excluded, list) and capability in excluded):
            model = {"state": "UNSUPPORTED"}
        else:
            model = (projection(scout, now=now) if foot is not None else None) or {"state": "WAITING"}
        dashboard[name] = model
    dashboard["missions"]=project_foot_missions(scout,now=now) if live else {"state":"OFFLINE"}
    state["onFootDashboard"] = dashboard
    return state

def attach_profile_dashboard(state, *, now=None):
    return attach_foot_dashboard(attach_ax_equipment(state, now=now), now=now)


# Stable explicit categorization; every Studio key is represented once.
GROUPS={
    "Ship & combat":("own","target","targetLoadout","bounties","cargo"),
    "Navigation":("navigation","surfaceNavigation","routeItinerary","carrier"),
    "Surface mining":("miningCompass","miningIntel","miningSession"),
    "Exploration":("explorationSummary","dss","bodyIntelligence","exobiology","discoveryAlerts","discoveryLog"),
    "Squadron & logistics":("logistics","trade","mission","scoutBoard","scoutNearby","localIntel","factionAlerts","orderAlerts"),
    "Personal":("notes",),
}
assert len([k for keys in GROUPS.values() for k in keys])==len(layout.PANELS)
assert {k for keys in GROUPS.values() for k in keys}==set(layout.PANELS)

def editor_busy(controls,pending):
    return (pending.is_set() or bool(controls.editor_worker and controls.editor_worker.is_alive())
            or bool(controls.studio is not None and controls.studio.poll() is None))

def view(app,*,pending):
    supervisor=app.candidate_supervisor
    controls=app.candidate_controls
    with controls.lock,app.store.lock,supervisor.config_lock:
        profile=app.store.data.get("profile","combat")
        result={"available":True,"profile":profile,"rendererEnabled":supervisor.enabled.is_set(),
                "rendererStatus":supervisor.status,"studioBusy":editor_busy(controls,pending),
                "studioMessage":controls.editor_status[:180],
                "legacyDisabled":supervisor.legacy_hidden(),"limit":layout.UNIFIED_LIMIT}
        try:
            saved,recovery_pending=library.current_with_status(supervisor.path)
            if recovery_pending:
                result.update(available=False,error="layout_recovery_required",groups=[])
                return result
            rows=saved["layout"]["profiles"][profile]
            result.update(configured=saved["layout"]["enabled"],revision=library.revision(saved),
                count=sum(p["visible"] for p in rows.values()),groups=[
                    {"name":name,"panels":[{"key":key,"label":("AX Equipment" if profile=="ax" else "On-foot Equipment" if profile=="onfoot" else "Target Loadout") if key=="targetLoadout" else "On-foot Backpack" if key=="cargo" and profile=="onfoot" else "On-foot Mission Intelligence" if key=="mission" and profile=="onfoot" else layout.TITLES[key],
                        "visible":rows[key]["visible"],"scale":rows[key]["scale"],
                        "mode":saved["activity"][profile][key],"activitySupported":key in STUDIO_DIMMABLE} for key in keys]}
                    for name,keys in GROUPS.items()])
        except (OSError,ValueError,TypeError,KeyError,RecursionError):
            result.update(available=False,error="layout_unavailable",groups=[])
        return result

def apply(app,body,*,pending):
    supervisor=app.candidate_supervisor;controls=app.candidate_controls
    if not isinstance(body,dict):raise ValueError("invalid_advanced_action")
    action=body.get("action")
    # Studio is requested through a thread-safe event consumed by the Tk
    # owner, never opened from the paired HTTP worker.
    if action in ("studio","retry"):
        if set(body)!={"action"}:raise ValueError("invalid_advanced_action")
        with controls.lock:
            if action=="studio":
                if not editor_busy(controls,pending):pending.set()
            elif supervisor.enabled.is_set():supervisor.retry_requested.set()
            else:raise ValueError("renderer_disabled")
        return {"ok":True,"advancedLayout":view(app,pending=pending)}
    if action not in ("panel","renderer"):raise ValueError("invalid_advanced_action")
    required={"action","profile","revision","panel","changes"} if action=="panel" else {"action","profile","revision","enabled"}
    if set(body)!=required:raise ValueError("invalid_advanced_action")
    with controls.lock,app.store.lock,supervisor.config_lock:
        profile=app.store.data.get("profile","combat")
        if body["profile"]!=profile:raise ValueError("advanced_profile_changed")
        if editor_busy(controls,pending):raise ValueError("studio_open_save_or_close_first")
        previous=library.current(supervisor.path)
        if body["revision"]!=library.revision(previous):raise ValueError("advanced_layout_changed_refresh")
        current=previous["layout"]
        updated_activity=None
        if action=="panel":
            changes=body["changes"]
            if not isinstance(changes,dict) or not changes:
                raise ValueError("invalid_advanced_panel_changes")
            if set(changes)=={"mode"}:
                key=body["panel"]; mode=changes["mode"]
                if not isinstance(key,str) or key not in layout.PANELS or mode not in ("always","intelligent") or (mode=="intelligent" and key not in STUDIO_DIMMABLE):
                    raise ValueError("invalid_advanced_activity_mode")
                updated=current
                updated_activity={**previous["activity"],profile:{**previous["activity"][profile],key:mode}}
            elif set(changes)<={"visible","scale"}:
                updated=layout.replace_panel(current,profile,body["panel"],changes)
            else:
                raise ValueError("invalid_advanced_panel_changes")
        else:
            if type(body["enabled"]) is not bool:raise ValueError("invalid_renderer_setting")
            # Explicit Enable also enables the saved layout, but Disable only
            # switches off the process: selections remain intact.
            updated={**current,"enabled":True} if body["enabled"] else current
        layout.validate_runtime_profiles(updated)
        library.commit(supervisor.path,previous,library.bundle(updated,previous["opacity"],
                        updated_activity if updated_activity is not None else previous["activity"]))
        if action=="renderer":
            if body["enabled"]:
                if not supervisor.enabled.is_set():supervisor.retry_requested.set()
                supervisor.enabled.set()
            else:supervisor.enabled.clear()
    return {"ok":True,"advancedLayout":view(app,pending=pending)}
