# Routine distribution review supplement — Windows GitHub response encoding

Reviewed official source: f7a27ccf8a20ba92db1a0d22d8ef0594f32b3079.
The normal publication attempt 53068884419 (prospective Build 338) stopped
during the read-only release-history preflight, before building or publishing.
The guard reported unexpected approval/notes for Build 330. The exact public
tag was independently rechecked against the original hold metadata, all five
asset digests/sizes, and 100 Advanced HUD releases; the hold was unchanged.
The exact Unicode title and notice pass validation when decoded as UTF-8.
Decoding the same UTF-8 JSON with the Windows CP1252 locale reproduces the
reported validation error. This does not indicate new malware evidence or
a change to the held release.

The sole source change since the prior reviewed approval commit
2ac3217e0652ddcb54b46b92407a75f8b0bb495e is explicit UTF-8 decoding at the
GitHub CLI textual subprocess boundary, plus an offline regression that
reproduces the locale corruption, rejects corrupt metadata, and validates
the exact unchanged hold through the corrected CLI boundary. No guard or
metadata is relaxed. Routine and public-release regression suites passed.
There are no changes to application, setup, dependencies, renderer, native
components, source offers, notices or user-managed replacement instructions.

Retain the technical distribution scope
a02fd9c3a3128e2fde90fc7d81e2780069339d35fce08c05219cd58bf79051cc
reviewed in docs/advanced-hud-release-review-2026-12-31-routine-recovery.md.
The earlier candidate qualified the unchanged application/package inputs,
not the future official executable bytes. The new official run must actually
rebuild, check this exact dependency scope, observe publisher state, run fresh
source provenance and Windows functional, packaging and available security
checks, enforce unique sequence and unchanged Build 330 hold/Build 331
boundary, and independently download and validate the draft assets before
publication. No previous protected scan or exact binary security result is
reused. Build 330 must remain excluded from installation, rollback and delta
reuse. Unsigned distribution is intentional; do not bypass protection warnings.
