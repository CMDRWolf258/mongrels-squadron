# Race courses — Phase 3: altitude-aware practice and HUD guidance

**Scout → Navigation → Race courses**. Private original courses and timed
practice for ships, ship-launched fighters and SRVs. No automatic flight control, route/clipboard
activation, surface-destination writes, telemetry upload, shared archive
writes. Keep the race window open during practice (it can be minimized);
closing it explicitly aborts.

## Authoring

Create a course on a qualified current surface body. The editor selects Ship,
Fighter or SRV based on the reported vehicle; change it if needed. Choose Point-to-point
(one lap) or Circuit (1–50 laps). **Capture current** adds a new gate at the
reported position, names it Start/Checkpoint N unless you enter a new name,
and retains the previous gate range. Default range is 500 m for Ship/Fighter (a
forgiving first test), 50 m for SRV. You can also enter coordinates and range
(1–10,000 m) manually. A consecutive duplicate is rejected immediately.
Select and apply changes, reorder, or remove; save explicitly. Unapplied
selected-checkpoint changes require confirmation before saving. The editor
shows practice readiness and keeps Arm disabled for incomplete courses. The complete
system address, full body and observed mean radius are immutable body
identity; a later matching capture may fill a previously unavailable radius.

Ship and Fighter gates require a signed altitude in meters and an explicit reference:

* **Planet radius**: Status Flags bit 29 (AltitudeFromAverageRadius) is
  set. The altitude is above the mean planetary radius; the modeled gate
  center is at the corresponding radial distance from the planet center.
* **Terrain (AGL)**: bit 29 is clear. The game reports altitude relative to
  the terrain raycast. This is an approximate clearance-band checkpoint,
  not an absolutely positioned world-space ring.

Course creation and checkpoint capture use the latest directly read
Status.json report (not display-retained fields) on the exact current
verified journal body, after the current session/mode boundary. Elite may
leave coordinates and the timestamp unchanged while a vehicle is stationary;
no movement is required to author a course. The editor shows the report age
if over five seconds, and asks the pilot to confirm the displayed coordinates
if a checkpoint report is over 30 seconds old. It rechecks the scope and
position after confirmation. Fighter mode requires the player-controlled fighter flag and a complete direct
body/coordinate fix; it never substitutes mothership coordinates. Player-controlled
fighter launch/switch journal events fence authoring and practice independently
of the shared display. If Elite does not provide these fields for a fighter,
Scout cannot qualify that position. The original five-second limit still applies to
race timing and guidance; course capture cannot renew a runtime lease.
Capture records available signed altitude and reference from the same frame. If unavailable, enter a height
manually using a known reference; existing 2D flight courses remain editable
but cannot arm until every checkpoint has height. SRV gates only require
horizontal coordinates and ignore altitude. Latitude and longitude alone
cannot determine terrain elevation or convert AGL to radial altitude.

Draft courses can have zero checkpoints. Point-to-point needs two, circuit
three; closure is implicit, so don't repeat the start as the final point.
Adjacent identical positions and ambiguous antipodal legs cannot race.
Overlapping checkpoint ranges are flagged for review. Distance preview is
great-circle surface distance, not canyon following or 3D flight distance.

## Practice

1. Save/open a defined course with an observed radius; get into the matching
   live ship/fighter (not landed, supercruise, glide or docked) or SRV on its body.
2. Choose **Arm practice**. The frozen course revision cannot be edited
   during the session. A parked pilot can arm with the same-body authoring
   report; the runtime then waits for a fresh, matching approach before giving
   guidance or crediting any gates. A scope/vehicle change aborts, even an out-and-back switch between reads. Enable
   **Surface Navigation** in the active Advanced HUD profile. Approach the
   start from behind, then cross the first checkpoint plane in the forward
   direction; being inside a gate or reversing does not count. If the first
   fresh sample arrives beyond the start, reapproach rather than credit an
   unobserved crossing.
3. Each gate points in the incoming leg direction (point-to-point start
   faces the next point; circuit start/finish faces the incoming final leg).
   Fly/drive in order; a miss does not automatically skip a checkpoint.
4. Scout shows lap, next checkpoint, estimated time, last lap and local PB.
   A fast segment can cross multiple consecutive gates in order. Finish the
   specified laps or press Abort practice. A run with lost continuity or
   an implausible position jump aborts instead of extrapolating progress.

Horizontal positions are interpolated along the shortest sampled spherical
arc; altitude is interpolated only between observations with the same
reference. SRV checkpoints use across-track surface distance. Radius-relative
ship gates use the distance from the interpolated 3D position to the center
of a radial vertical plane. Terrain-relative ship gates combine lateral
offset and AGL difference, so cannot claim physical rigid-ring intersection.
The game chooses the reference; a mismatching or absent altitude waits for
matching samples, and a pilot may need to reapproach the gate.

All crossings and times are **estimates**. Frontier's Journal Manual
(Status.json section) describes coordinate change thresholds of approximately
0.02 degrees in a ship and 0.0005 degrees in an SRV, and the radius-relative
altitude flag. On a 1,000 km radius, 0.02 degrees is about 349 m; actual status
updates also occur for other changes. No interpolation can recover an
unobserved curved flight path, wall clearance, or terrain profile. Narrow
canyon gates need physical acceptance testing before competitive use.
Timing uses local monotonic sample receipt and interpolation, not a precision
game clock. The private race consumer reuses the recent fast HUD Status read
when available; it reads directly only when practicing/capturing and the cache
is not current. No new idle background poller. While explicitly armed, the local HUD snapshot
can carry the bounded guidance projection described below.

## Persistence and qualification

Private per-commander SQLite under preferences/race-courses, version 2
(migrates v1 in place without losing courses; older Scout releases reject
the newer schema rather than overwrite it). 100 courses, 64 checkpoints per
course. One bounded best full-course time per saved revision. Real course
edits invalidate that revision's PB; saving an unchanged course preserves it.
No session history or cross-PC sync. If journal verification temporarily
drops out, the editor hides its private data, disables editing and retains
one detached unsaved draft in memory. Only the same verified commander and
unchanged journal generation may restore it, including captured checkpoints
and un-applied field text. A different commander or explicit journal
generation change discards the paused edit. Any active practice stops and
must be re-armed after recovery. Save explicitly to retain changes on disk
before closing; a paused unsaved draft is not a saved course.
Revision checks prevent recording a
time for a replaced course. Raw race samples never enter the normal HUD snapshot.

Synthetic geometry, altitude, timestamp, mode, storage and native Windows
UI tests qualify the implementation. A simulated complete two-gate ship trial
also exercises real Status.json file reads, stationary authoring, saved
course reopen, queued arm, fresh approach, gate crossing, HUD receiver and
persisted personal best. Real gameplay remains outstanding.
The race practice engine and its personal best remain independent of the
Advanced HUD display; physical ship/fighter/SRV testing is still required.

## Advanced HUD flight director

Enable and position **Surface Navigation** in the desired Advanced HUD Overlay
Studio profile. Arm a course in Scout. The same window switches to the race
face during the active practice, and restores its ordinary surface target
after cancellation, completion or session loss. No destination is replaced;
the galaxy route and mining compass are unaffected. A short finish cue then
returns to normal. The face shows distance to the active gate, signed heading
and altitude error, lap, checkpoint sequence and estimated elapsed time.

The chevron/circular marker is an instrument-space flight director, **not** an
accurate world-locked camera projection. Its horizontal movement represents
heading error; vertical movement represents altitude correction normalized by
distance. Its apparent size cues relative gate radius/range. It snaps on a
new gate and interpolates visual motion over 145 ms within the same gate.
Terrain-relative guidance is amber/dashed and explicitly estimated; SRV
guidance has no climb correction. Behind the gate, or on the wrong side of
its forward plane, the ring is hidden and a turn/reapproach instruction appears.
Missing heading or altitude reference similarly removes the ring rather than
guessing a pose. This cannot reconstruct the view pitch, roll, FOV, or a
canyon terrain model from Status.json.

The Native Scout session publishes a short-lived immutable gate descriptor,
bound to its exact journal/vehicle scope. The existing direct bridge read
solves the display-only bearing and height error; only a bounded result
crosses the local compatibility snapshot. No private course coordinates,
notes, checkpoint names or owner keys enter the renderer frame. The
HUD's established approximately 200 ms polling remains unchanged; active
race frame production may run at 180 ms (otherwise the existing interval)
and the renderer uses its established 100 ms dispatch plus native CSS
interpolation. The active course dialog checks the existing read cache at
100 ms rather than introducing a second high-frequency reader. The marker
expires at two seconds of original Status age, including a page-local
watchdog if the pipe stalls; the existing practice engine independently
enforces continuity and alone credits a crossing. Display animation never
changes or predicts race timing or position.

The next milestone is actual in-game canyon/fighter/SRV acceptance. The Scout course
window includes an in-memory **Telemetry quality** readout during and after
practice. It distinguishes distinct accepted fix intervals (mean/max local
receipt gap) from changes to position or same-reference altitude. Maximum
motion-update gap can include stationary time; rejected jumps, duplicate
polls and unobserved gaps are not accepted sample intervals. Approach
reacquisitions are counted separately. For each accepted crossing, the
diagnostic measures the original segment time and endpoint span (radial
3D when both samples use radius-relative altitude; horizontal otherwise).
It counts crossings whose sample span exceeds the gate diameter as an
interpolation warning, not a timing error or evidence of a missed gate.
No raw observations, new background reads, stored history or telemetry
exports are introduced. Capture the readout after a slow wide-gate run and
again at desired race speed; compare the gaps and spans, together with the
visual behavior. The readout is not renderer FPS or an estimate of the
unobserved flight path. It clears when the course or commander changes.
A true
world-anchored ring would require independently qualified full camera pose /
projection data and is not claimed by this release.
