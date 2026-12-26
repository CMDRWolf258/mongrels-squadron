# Advanced HUD visual consistency — cockpit chrome

A presentation-only refinement of the 26 existing Advanced HUD instruments.
Existing Studio layouts, window budgets, per-profile visibility and emphasis,
transparency, appearance and motion preferences all remain authoritative.

- A common blue cockpit surface and quieter header rule unify the 12 offline
  templates. Main headers use slightly larger type and less letter spacing;
  label and detail type increase by one pixel at ordinary widths. The compact
  breakpoint keeps the established smaller type sizes and reduces header
  spacing/ornament without changing saved window geometry.
- Header and compact Discovery Alerts status text remains the original verified renderer label. Blue
  indicates recognized current/active labels, amber explicit attention or
  uncertainty, green explicit completion/arrival, and muted neutral idle,
  historical, offline or unknown labels. The default is neutral. Existing
  explicit warning flags still override the chip color. No status is promoted
  by guessing from game telemetry or account authorization.
- The status chip is separate from target legal classification, critical
  alert banners, compass arrows and existing progress cues. None of those
  meanings or animations change. No new external asset, font, network request,
  monitoring interval or persistent preference is introduced.
- Standard, Glass and Contrast retain their original opacity presets and
  reduced-motion behavior. The CSS and bounded status text helper are generated
  into each offline template through `scripts/sync-overlay-style.py --write`.
  The generated files contain all runtime assets, including status code.

Tests cover deterministic generation, script syntax, neutral fallback, text-only
updates, and repeat-write suppression. Packaged native Studio qualification
loads all 26 panels and confirms the visible status label, bounded chromatic
mapping, deliberate warning/arrival semantics, and chip containment. Existing
live preview qualification still checks compact-window fitting, data values,
legacy visibility, ghosting and protected cue behavior.

Physical display readability, transparent blending against live Elite scenes,
and paired iPad interaction remain gameplay checks.
