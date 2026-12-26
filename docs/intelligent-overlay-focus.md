# Intelligent overlay visibility

In Advanced HUD, open Overlay Studio, select a profile and instrument, set
Visibility to **Always visible**, **Intelligent**, or **Disabled**, then save.
Each profile has independent choices. Existing visible instruments default to
Always visible, and existing placements, opacity, scale and appearance are
unchanged. Intelligent instruments count toward the same ten-window budget.
On the paired controller, open **Overlay Options → Advanced Overlays** and
set Emphasis to **Always** or **Intelligent** for supported instruments.
This setting is independent of ON/OFF and content scale. Only the active
profile changes; protected instruments do not offer automatic emphasis.

Intelligent mode adjusts the opacity of passive, verified information to 42%
of its configured opacity. Existing no-data standby behavior remains 20%.
Dimming requires two seconds of continuous qualifying evidence; relevance or
loss of evidence restores normal opacity immediately. A 200 ms fade applies
when motion is enabled (including system preference when verified); no-data
standby and restoration remain immediate. Interruption, capture suppression,
disconnect, session/commander/system/ship change and stale observations reset
the debounce. Data and layouts do not change, and profiles never switch
automatically.

- Exploration: historical or unrelated, unfocused information can recede.
  Current body focus, active collection and active expedition summary are
  protected; surface location alone never dims active exploration.
  Discovery alerts retain their separate queue and timing.
- Combat: verified contacts and danger retain prominence. A passive bounty
  ledger and idle contact instruments may recede with confirmed mining,
  surface activity, station approach, docking, station on-foot activity, or
  supercruise if danger is false and no target is reported by Scout.
  Unknown or contradictory observations do not establish passive context.
  Supercruise without an active route does not imply unrelated exploration.
- Mining: ended sessions may recede; active mining stays prominent. The
  existing controller-selected compass behavior (including pre-deployment
  navigation, standby and explicit clear) remains authoritative.
- Cargo: only confirmed empty, complete and recent holds without mission
  needs or enabled construction logistics may recede during danger/on-foot
  surface activity.
- Logistics: only a confirmed completed project with no active construction
  or remaining delivery can recede. Uncertain reports and active delivery
  information are never dimmed by this policy.
- Travel and other instruments: active route/refuel/carrier guidance, own ship,
  alerts, orders and other independently managed instruments keep normal
  prominence unless their existing standby behavior applies. Intelligent mode
  makes no unsupported activity inference for those instruments yet.

Master visibility, Disabled, legacy panel gates and existing feature-specific
visibility settings remain authoritative. No raw telemetry or personal data is
added to renderer frames. A bounded, validated presentation hint is independent
of permission and cannot authorize a window. Rollback leaves the original
layout format intact; the new optional activity companion is ignored by older
builds.
