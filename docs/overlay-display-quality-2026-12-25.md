# Quality control — display data and naming (2026-12-25)

Scope: Advanced HUD presentation contracts, not a change to stored telemetry,
website reporting, authorization, or gameplay calculations.

## Findings and corrections

- Cargo already shared a commodity catalog, but mining targets/intent,
  mining intelligence, Raven logistics and trade legs could show raw IDs.
  Apply the same catalog at their display boundaries. Keep the canonical Raven
  reference identical; correct Liquid Oxygen through a display alias.
- Own ship, contacts and contact loadout now share the existing controller's
  ship display names, including Type-10 Defender and Panther Clipper Mk II.
- Local intelligence uses readable faction state, government, allegiance,
  economy, and security fields; Scout coordinate provenance is readable.
  Security/government interpretation follows the existing controller policy;
  an unknown security token must not imply a known security level.
- Preserve player-selected names, notes, localized labels, acronyms, validated
  quantities (including zero and negative profit), deposit selection, delivery
  confirmation, and current/stale/offline qualification. Do not change identifiers
  used for ranking, persistence, or reporting.

## Verification

All nine specialized frame regression scripts and the shared frame transport
script passed locally, including aliases, idempotent receiver sanitation,
preservation of user text and pending states, and offline qualification.
Native Windows and installed packaging checks remain required before release.

## Remaining quality-control scope

1. Check installer/update/startup, backup/recovery and data persistence between
   Scout, HUD and the squadron site; verify safe behavior on interrupted updates.
2. Validate outstanding real-game evidence through a focused live checklist.
3. Record future presentation polish separately; do not expand this pass into
   blanket title-casing or a visual redesign.

Session reconnect for Raven/Surveyor remains deferred by the owner. No change
to mining sharing policy is included here.
