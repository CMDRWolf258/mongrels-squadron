# Race courses — Phase 2: altitude-aware local practice

**Scout → Navigation → Race courses**. Private original courses and timed
practice for ships and SRVs. No automatic flight control, route/clipboard
activation, surface-destination writes, telemetry upload, shared archive
writes, or Advanced HUD gate rendering. Keep the race window open during
practice (it can be minimized); closing it explicitly aborts.

## Authoring

Create a course on a qualified current surface body. Choose Ship or SRV,
Point-to-point (one lap) or Circuit (1–50 laps). Capture checkpoints from
the current position, or enter latitude/longitude and range (1–10,000 m).
Select and apply changes, reorder, or remove; save explicitly. The complete
system address, full body and observed mean radius are immutable body
identity; a later matching capture may fill a previously unavailable radius.

Ship gates require a signed altitude in meters and an explicit reference:

* **Planet radius**: Status Flags bit 29 (AltitudeFromAverageRadius) is
  set. The altitude is above the mean planetary radius; the modeled gate
  center is at the corresponding radial distance from the planet center.
* **Terrain (AGL)**: bit 29 is clear. The game reports altitude relative to
  the terrain raycast. This is an approximate clearance-band checkpoint,
  not an absolutely positioned world-space ring.

Capture uses a current strict local Status.json fix (not display-retained
fields) on the exact current journal body. It records available signed
altitude and reference from the same frame. If unavailable, enter a height
manually using a known reference; existing 2D ship courses remain editable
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
   live ship (not landed, supercruise, glide or docked) or SRV on its body.
2. Choose **Arm practice**. The frozen course revision cannot be edited
   during the session. Start by crossing the first checkpoint plane in the
   forward direction; being inside a gate or reversing does not count.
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
is not current. No new idle background poller or public telemetry fields.

## Persistence and qualification

Private per-commander SQLite under preferences/race-courses, version 2
(migrates v1 in place without losing courses; older Scout releases reject
the newer schema rather than overwrite it). 100 courses, 64 checkpoints per
course. One bounded best full-course time per saved revision. Real course
edits invalidate that revision's PB; saving an unchanged course preserves it.
No session history or cross-PC sync. Commander/journal context changes clear
private lists and terminate practice. Revision checks prevent recording a
time for a replaced course. Race samples never enter the normal HUD snapshot.

Synthetic geometry, altitude, timestamp, mode, storage and native Windows
UI tests qualify the implementation. Real gameplay remains outstanding.
Phase 3: HUD checkpoint guidance, explicit target/next-gate status and a
distinct visual cue for approximate AGL vs radial gates, then physical canyon
and SRV acceptance. A true continuously world-anchored projected ring cannot
be guaranteed from standard Status alone (no full camera pose or terrain).
