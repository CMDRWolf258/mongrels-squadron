# Scout Activity workspace — 2026-12-27

This is a bounded presentation-only change in the existing cockpit quality pass. No change to the activity ledger, journal ingestion, commander scope, wire schema/caps, historical statistics, saved data, reporting or navigation authority.

## Reproduced defect and changes

The existing select option signature included only session identifiers. In a deterministic isolated test of the exact base JavaScript, a session closed while retaining the same identifier; its option stayed labeled Current. Its event rows also displayed only time-of-day with a UTC suffix, dropping the date and potentially mislabeling timezone-aware non-UTC input. The observed renderer now updates existing option labels from each session's closed flag without replacing the option, changing selection or disturbing unchanged row/total nodes. Use the existing explicit timezone-aware display helper to render complete date/time in UTC, and retain an unparseable observation as supplied rather than invent a time zone.

The Activity view groups the existing seven totals into compact session instruments, with one shared explanation of qualified values and mission observation counts. Session totals remain independent of the selected category. The exact visible filtered count, recent preview size, total retained records and omitted older rows remain explicit; a bounded recent preview is not a complete journal search. No new status inference. Remove the generic page note and empty action feedback space from Activity only. Full history and Historical statistics retain their existing native action requests, controls, authorization and accessibility. No changes to other pages or to the full history.

## Test and release gates

Local exact-base source SHA verified; JavaScript and Python syntax passed; deterministic isolated execution reproduced the former label/time discrepancy and verified fixed label/state, normalized UTC date crossing, unchanged option/row identity, filtered counts, retained totals and stale clearing/recovery. The underlying local Chromium binary is unavailable, so local visual acceptance is not claimed.

The existing actual Windows browser qualification now captures before/after Activity pages at 880/1024/1250/1600 widths, records the original session-label behaviour, tests no horizontal overflow or increase in first-row position/total-block height, and tests current/closed transition, focus and retained DOM, cross-date and offset times, invalid time, negative/zero/unknown values, filtered counts including empty results, selection and stale recovery, and unchanged native action dispatch. Earlier HUD layout baseline comparison permits equality on unrelated later passes. Actual Windows WebView2 and frozen Scout qualification and verified official release remain required before announcing availability. No gameplay or actual Windows resource measurement.
