# AX Equipment — Advanced HUD

In the AX profile, the existing Target Loadout instrument adapts to an
own-ship AX Equipment view. This retains the same profile-local window ID,
selected state, geometry, appearance, opacity, limits and legacy takeover
rules. No extra window is added and no layout is rewritten. Other profiles
keep the existing target OCR loadout window and scan behavior. The paired
HUD Controller calls the instrument AX Equipment in AX; Studio previews
the correct synthetic equipment view.

Scout projects a bounded fitted-module summary from the existing qualified
CurrentShipEngineering tracker and exact ship/hull/session identity. Only
recognized exact journal identifiers in the existing EDSY and Coriolis
module maps can enter the displayed families. AX weapons, flak, Caustic
and Heat Sink Launchers, field neutralisers, reinforcements, scanners,
repair and limpet support equipment are organized into three groups with
fitted quantities. Conventional weapons and unrecognized IDs are not
misclassified as AX weapons. A complete loadout with zero recognized
equipment is distinct from waiting for a new loadout.

The projection is only passed to the local HUD bridge. Raw engineering
rows, saved/imported plans, target OCR, last-known mothership fallback,
routing, reporting and mining authority are not reused or modified.
Journal gaps, invalidated modules, ship/commander changes, death and
direct Rhino login cannot publish a stale loadout. Current SRV/on-foot
evidence suppresses the ship equipment. On reconnect, require verified
current-session ship evidence rather than restoring a prior build.

The view explicitly labels FITTED observations with their observation time;
individual live ammunition, power and module condition are unavailable.
When Status has a fresh matching current-session/main-ship observation,
the ship-wide hardpoint deployed/retracted flag is visible separately;
old or contradictory Status observations remove just that reading.
The equipment is independent of target lock and is not dimmed merely
because no target is locked.

Local evidence/bridge, HUD transfer, profile selection, unknown/empty/invalidated
states and non-AX OCR regression tests cover the new path. Native Qt checks
exercise fitted, deployed/retracted, missing telemetry, missing loadout and
disconnect, including Studio compact widths. Exact identifiers not present
in the local build maps and actual live AX journal coverage remain unverified.
