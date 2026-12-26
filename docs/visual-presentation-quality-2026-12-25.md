# Visual presentation quality — 2026-12-25

## Scope

This pass cleans up known English display vocabulary, provenance timestamps,
and dense read-only data rows in Advanced HUD, its Studio-hosted preview
templates, Data Display / iPad controller and the standalone Scout squadron
feed. The existing blue cockpit theme, selected appearance, panel placement,
data source and reporting authority are unchanged. No new artwork or
dependencies are introduced.

- Body classes, atmospheres, reserves/rings/signals, station types, services,
  faction states/allegiance and economy names use field-specific reviewed
  display labels; the raw names/IDs remain the source of truth.
- Known feed states/priorities/roles/severities receive readable labels;
  commander, faction, system, ship and custom task names are never title-cased.
  Unknown/localized strings retain their supplied text.
- Qualified timezone-aware evidence timestamps use a consistent
  `YYYY-MM-DD HH:mm:ss UTC` presentation. Invalid or timezone-free values
  are displayed unchanged. Freshness, sorting, receipt evidence and identity
  are not changed.
- Data Display rows and Scout feed cards wrap long labels and align values
  with tabular numerals. Feed card headings are no longer repeated in rows;
  signed negative profit remains visible with a restrained loss colour,
  and zero, missing data and false are distinct.
- Shared presentation logic is checked for exact synchronization into nine
  offline HTML templates; updating the shared source requires running
  `python scripts/sync-presentation-labels.py --write`.

## Validation

The overlay appearance test includes the presentation vocabulary, time
formatting, complete inline JavaScript parsing and Scout field tests. The independent
native exact-text rendering guard mirrors only the reviewed body/atmosphere
catalog rather than accepting arbitrary rendered text. Automated parity
checks enumerate every label and known spelling variant.
Native desktop overlay fixtures and the existing offline tablet browser test
exercise the actual display code. Browser execution is qualified in CI where
the native/browser runtimes are available, not on the owner's gaming PC.

## Deliberately unchanged

No polling cadence, refresh scheduling, overlay animation trigger, authority,
Raven arming, Surveyor continuity, telemetry frame, mining sharing, storage
schema, API request or credential changes. No live-game validation is
claimed; the owner may identify further individual overlay/layout requests
after trying the update.
