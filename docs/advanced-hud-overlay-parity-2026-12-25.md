# Advanced HUD overlay parity and target-loadout scan

Compared the 28 legacy panel IDs in `downloads/mongrel-hud/mongrel_hud.py` with the Studio inventory, renderer and live frame projections. This is a source-level capability audit, not a claim that every feature has been exercised in-game.

| Legacy instrument | Advanced equivalent | Status |
|---|---|---|
| own | Own Ship | Present |
| target | Target Intelligence | Present |
| subsystems | Target Loadout | Added as an independent Studio instrument in this change |
| bounties | Bounties | Present |
| cargo | Cargo Hold | Present |
| colonization | Colonization Logistics | Present |
| surface | Mining Compasses | Present |
| miningintel | — | Missing: nearest-five saved deposits, preferred/selected indicators, commodity and rig details. Mining Compasses only direct to the chosen targets; the iPad mining browser remains available. |
| miningsession | Mining Productivity | Present |
| surveyor | Exploration Summary | Present |
| surveyor_dss | Exploration Target Director | Present, separate cartography and biological views |
| surveyor_body | Body Intelligence | Present, independent Studio instrument |
| surveyor_alert | Discovery Alerts | Present, independent Studio instrument |
| surveyor_log | Exploration Discovery Log | Present |
| surveyor_bio | Exobiology | Present |
| mission | Mission Control | Present |
| trade | Trader's Outpost | Present |
| scoutboard | Scout Board | Present |
| scoutnearby | Nearby Scout Jobs | Present |
| alerts | Faction Alerts | Present |
| orderalerts | Daily Order Changes | Present |
| notes | — | Missing standalone overlay; Notes are still editable via the controller. |
| navcourse | Route Director | Present |
| navsteps | Route Director / iPad route manifest | Partial: next destination and progress are present; independent upcoming-waypoint list is missing. |
| navsignal | Route Director | Partial: visual waypoint/arrival cue is present; separate dedicated cue window and legacy per-kind messages are missing. |
| navfuel | Own Ship / Route Director | Partial: fuel gauge/range and refuel hold are present; independent scheduled fuel-stop guidance is missing. |
| navscout | Scout Board / Nearby Scout Jobs | Consolidated; no duplicate navigation-only overlay needed. |
| navcarrier | Fleet Carrier Director | Present |

System Intelligence is an additional Advanced instrument without a direct legacy panel. The new total is 23 selectable instruments across all four profiles with the existing ten-visible-per-profile limit.

Recommended follow-up: ranked mining deposits, compact Notes, and an optional dedicated route itinerary/fuel-stop instrument (rather than duplicating every legacy navigation window). Preserve the independent arrival cue only if its separate placement is useful. Audit exact field-level details of these partial equivalents before shipping them.

## Loadout workflow
- Lock a target, allow the target identity to resolve, open Elite's Target / Sub-Targets tab, tap **Scan Loadout** on the paired controller, and scroll/pause through the list.
- Automatic three-second capture window (ten planned samples); tap **Finish Scan** if finished earlier. A desktop controller user has a short return-to-Elite grace period before the first capture. No game input injection or auto-scroll.
- All Advanced overlays are suppressed during capture; only the verified Elite foreground window's existing OCR region is read. A foreground change or target/session/system change during the sample interval aborts the scan rather than attaching uncertain evidence.
- OCR initializes on the background analysis worker, reuses consecutive pixel-identical images and continues while new screenshots are collected. The overlay comes back after the capture portion and presents recognized rows while OCR finishes.
- The separate Target Loadout instrument has offense, defense and special categories, observed counts, clear reading/failed/ready states, and an explicit omitted-type count if the panel is too small. It does not claim a complete loadout or reveal hidden modules.
- Saved layout, opacity and activity settings are isolated in rollback-compatible companion files. A scan is session/system/identified-target scoped. Rapid changes between Scout polls and OCR accuracy under different UI themes, resolutions and scrolling rates need real-game verification.
