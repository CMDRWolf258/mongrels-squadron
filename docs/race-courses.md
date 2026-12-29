# Race courses — Phase 1: course builder

This phase delivers original, locally authored surface courses in **Scout →
Navigation → Race courses**. It does not implement race execution, timing,
checkpoint crossing authority, projected gate rings, or game controls yet.
The Advanced HUD, existing surface destination file, active coordinate target,
galaxy route, and mining compass are unchanged.

## Authoring

1. While Scout/HUD is connected and a current surface position is qualified,
   click **New on current body**. The complete current system name, unsigned
   system address, full body name, and available observed planet radius are
   copied into the course draft. No altitude datum or coordinates are guessed.
2. Name the course, choose Ship or SRV, and choose Point-to-point or Circuit.
   Circuits can specify 1–50 laps; point-to-point has exactly one.
3. Enter a checkpoint label, range (1–10,000 m), and coordinates, then use
   **Add manual**, or use **Capture current** to record the current live
   latitude/longitude on the exact course body. Capture uses a direct strict
   surface fix no more than five seconds old, not a held display fix. It also
   independently matches the current journal arrival. If the status file is
   stale, move slightly and retry. Missing radius is allowed for a draft;
   a later matching capture can supply it.
4. Select a checkpoint to edit its displayed fields and **Apply to selected**,
   move it up/down, or remove it. The course stores a copy of each coordinate,
   not a link to a mutable saved destination. There is no automatic checkpoint
   progression, route activation, clipboard action, telemetry upload or
   shared archive write.
5. Save course explicitly. Use Open to resume a saved course on any body,
   including offline authoring when a commander journal is available.
   A physical capture requires the matching live body. A saved course's
   body identity is immutable; create another course to use a different body.

Drafts may be saved with zero or more checkpoints. A defined point-to-point
course needs two checkpoints; a defined circuit needs three. The first
checkpoint is the circuit start/finish, so do not repeat it as the last
checkpoint. Closure is implicit; consecutive identical locations (including
closure) are rejected, even at poles or across ±180°. Nonconsecutive revisits
are allowed. Overlapping circular ranges are flagged for review rather than
silently altered. This is authoring validity, not a racing qualification.

Approximate distance is the sum of shortest great-circle surface distances
using the saved observed body radius, multiplied by circuit lap count. It
does not measure terrain, canyon paths or 3-D flight distance. If the radius
has not been observed, distance remains unavailable. A material contradictory
radius or a different body rejects capture; no radius is synthesized.

There is a separate, bounded SQLite library per locally qualified commander
under `race-courses/` in Scout preferences (100 courses, up to 64 checkpoints
per course). Course revisions fence stale edits/deletes; damaged files are not
overwritten. Commander or journal-folder scope changes clear draft data and private lists.
No website synchronization, squadron sharing or iPad builder is included.
Current-body capture reuses Scout's existing bridge only on explicit click:
no new periodic disk reader, HUD command, renderer payload or report authority.

## Next qualification stage

- Use a single explicit session authority for practice/racing; no automatic
  start at a waypoint. Freeze the selected course revision so an edit never
  changes an active lap.
- Qualify actual Status altitude reference and available heading/orientation
  fields before supporting genuine ship gates. Horizontal ranges alone do not
  prove that a pilot flew through a 3-D ring. Distinguish an SRV ground
  checkpoint from a ship gate and disclose any telemetry limitations.
- Implement sequential crossing with segment-based detection, anti-duplicate
  and direction rules, in-flight sample-gap handling, and monotonic lap timing.
  Qualify high-speed, stationary, wrong-body/vehicle, discontinuity, pole and
  antimeridian cases. No autopilot or movement injection.
- Then add an independent Advanced HUD racing overlay, paired controller
  controls, and physical gameplay acceptance. Saved destination import,
  sharing and cross-device course sync are separate future decisions.

Synthetic storage/geometry tests and native Windows UI qualification are
required before release. Physical ship/SRV testing of actual captures remains
outstanding.
