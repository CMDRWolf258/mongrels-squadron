# Pilot-facing status hierarchy — compact overlay refinement

Owner direction: immersive spacecraft instruments, useful operational information,
quiet routine source diagnostics, meaningful milestone motion. This pass follows
Controller performance passes and the qualified one-shot FSS completion cue.

## Instrument face

- Only the exact five normal provenance labels OBSERVED, CURRENT, LOCAL SCAN,
  LOCAL TELEMETRY and JOURNAL OBSERVED receive the new source emphasis. The existing
  status text and tone remain unchanged for native verification, assistive reading
  and diagnostics. At 380 CSS px or less, eligible header source labels are
  visually hidden (not aria-hidden); at wider sizes they are plain readable
  secondary text rather than a bordered chip.
- Operational/attention/neutral/positive labels retain their original full
  chips. ACTIVE, ROUTE ACTIVE, OWNER SCOPED, BODY VERIFIED, TRANSFER TRACKED,
  OBSERVED HOLD, LAST OBSERVED, historical/saved/unverified, offline, no target
  and actionable warnings are not classified as routine source. An explicit
  warning override always defeats quiet treatment, including if a source label
  carries the warning flag. No status is inferred from color.
- Remove repeating MONGREL // prefix from non-mining instrument category
  captions, retaining short task/mode names, original icons, colored gauges,
  panel outlines, and animations. Titles and substantive data remain.
- Surface navigation, Mining Intel, Mining Session, Cargo Hold and the special
  Discovery Alerts banner retain the existing status visuals. Surface/mining
  and cargo category captions are unchanged. No modification to Scout data,
  mining/session accounting, navigation, PA, profile settings, or window
  placement. No new animation in this pass; preserve the FSS cue.

## Verification

Local offline shared-style generation, JS syntax and existing appearance,
presentation labels, instrument layouts and operations/Scout layouts passed.
Python compilation of actual Qt/frozen qualification harnesses passed. The
compact test excludes only the explicit assistive-only source box from clipping
checks, validates the label allowlist and dimensions, and checks status
visibility by width. The frozen qualification exercises routine source, actual
operating, attention, completion and explicit warning override in the existing
native WebEngine views. Actual Windows/compact browser checks are required
before merging. No in-game acceptance, CPU improvement or publication claim.

## First native compact evidence and compatibility correction

Initial head `87eecfd66b310e4f83685fd2b815b93f7d5d2c5c`: actual Windows
compact readability workflow 52151403466 passed 192 after-layout observations,
zero containment/clip/numeric-wrap issues. Artifact 17991374780 downloaded
and its SHA-256 verified:
`c77cac9431b2f4f2db70ea6a3873694adb6b4ee93c7d47e8977109a33a446762`.
Compared actual synthetic before/after captures for Ship Status, Exploration
Summary and Target Intelligence. At 300 CSS px, Exploration Summary header
62→42 px, whole panel 306→285 px; Target Intelligence header 64→44 px,
panel 332→311 px; Ship Status panel 407→407 px (quiet source only).
At 360 px, Exploration Summary panel 332→305 px and Logistics 508→480 px.
WANTED, distinct quantities, gauges, and typography remained visible. These
are layout measurements, not game performance.

The separate Qt three-panel isolation assertion found a string collision:
shared style excluded the mining/cargo panels using aria-label selectors, which
put the exact Surface Navigation label into the isolated Survey HTML stylesheet.
Changed the exclusions to existing instrument IDs instead. Verified the actual
Survey HTML builder locally against the original exact isolation assertion;
preserved the test, not relaxed it. The source-status visuals are otherwise
unchanged. All corrected-head workflows still need fresh qualification.
