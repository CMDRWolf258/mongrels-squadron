# Advanced HUD return-to-service security qualification

The build 330 incident hold remains active. This is preparation for a
separately approved, properly qualified release, not permission to reopen
distribution. The two independent gates (incident hold and exact-byte
security qualification) are deliberately separate. No real security approval
or malware verdict is created by source-only test fixtures.

## Owner decision: defer paid code signing

The owner elects to keep Mongrel HUD unsigned for now; a verified publisher
and paid signing service are future improvements, not prerequisites for a
new release. The existing distribution review already supports an explicit
`unsigned-and-reviewed` state. The final exact-byte gate now supports that
state as well, with no representation that the publisher is verified. The
`signed-and-reviewed` path remains available when the owner later opts in.
There is no automatic downgrade from a failed, invalid, or untrusted
signature to unsigned status. Signing is separate from malware detection;
the original build 330 detection is not established to be a false positive.
This decision does not clear the incident hold, approve any candidate,
change antivirus settings, or qualify the private trial artifact for release.

## Before candidate packaging

1. Review the unresolved build 330 detection and provenance evidence. Do not
   declare it a false positive based on source or dependency matches alone.
2. Arrange a **dedicated disposable Windows VM**, not a squad member's daily
   machine. Use ordinary active Defender, current definitions, real-time,
   download, behavior and archive protection, and no relevant exclusions.
   The owner has declined sample submission; verify NeverSend in that
   dedicated environment before any sample is introduced. Cloud reputation
   queries may still involve metadata. Microsoft states that NeverSend also
   disables sample-based Block at First Sight; a no-submission lab is not
   equivalent to every consumer's default protection. Document this scope
   and do not imply a Defender or Microsoft malware clearance. Do not change security settings on
   the daily laptop or bypass a detection. No cloud account, costs or signing
   identity are authorized by this document.
3. Run the read-only readiness script against an empty lab folder:
   `scripts/Test-AdvancedHUDSecurityLab.ps1`. It checks protection,
   freshness, submission preference, configured exclusions and the
   intended candidate paths using Defender's documented exclusion query.
   A failed preflight means stop, without introducing executable files.
   Hosted Windows readiness is diagnostic only.

## Exact candidate qualification

The intended future workflow is build once, retain an immutable
official-main staging artifact, and qualify the same final bytes within
the dedicated VM. If a future release is signed, it must be signed before
measurement and the owner must accept the identity and any costs. Do not
sign or redistribute the held build 330. The first prospective return-to-service build is full-package
only: do not make a delta from the held release or generate untested
incremental content during publication. Restore incremental releases
only with separately reviewed delta qualification.

The exact four staged assets are the setup executable, full Windows ZIP,
third-party notices ZIP and advanced public receipt. The measurement
tool `python scripts/advanced_hud_security_gate.py <stage-folder>` records
their sizes and SHA-256 digests, all outer and renderer ZIP member digests
in a canonical inventory, and the four first-party executable identities
(setup, installed updater, HUD and renderer). It does not run or approve
any installer. Any changed stage bytes or extra asset requires fresh
qualification.

Use normal protected Windows download of the exact setup bytes from an
authorized **non-public** test location. Record the Mark-of-the-Web,
post-download digest and whether the transfer completed without detection.
Do not change protections to make a blocked transfer succeed. In the
isolated lab, scan every exact asset, plus the safely expanded full
package and nested renderer; verify the measured expanded inventory.
Require explicit successful target scan output, no detections, no
skipped/error results, and unchanged digests. For all four first-party
executables, review the actual Authenticode results and bind them to the
measured SHA-256. In unsigned mode each must explicitly report `NotSigned`,
with no signer or certificate thumbprint; do not accept missing checks,
invalid/untrusted signatures, mixed states, or inspection errors. In signed
mode each must report `Valid` under the same reviewed publisher subject.
Neither status is a malware verdict.
No scan result is automatically inferred from zero exit status. Do not
execute the installer until the security review permits controlled testing.

Retain sanitized original lab readiness, scan, download and signature
logs in the owner's controlled evidence store. Keep actual per-target log
digests and start/end protected-lab checks. Review the original logs;
a manually filled record cannot substitute for these observations. No
binary or private machine logs are submitted to a malware analysis service.

## Publication

`advanced_hud_security_gate.py` validates the separately reviewed
`docs/advanced-hud-final-security-evidence.json` and
`docs/advanced-hud-final-security-approval.json` (intentionally absent).
The schema is exercised by inert test fixtures in
`scripts/test-advanced-hud-security-gate.py`; never use fixture records or
make a real approval until the owner has reviewed genuine evidence.
The version 2 evidence and review records explicitly include `windowsTrust`
matching the separate distribution review (`unsigned-and-reviewed` or
`signed-and-reviewed`). The unsigned review has `publisherSubject: null`;
all unsigned Authenticode rows have `status: NotSigned`, `subject: null`,
and `certificateThumbprint: null`. There are no real prior records to migrate.
The gate binds the exact build identity, all final asset hashes and
sizes, expanded package inventory, ordinary protected download, active
Defender and current definitions before/after, every scan and inspected
first-party executable to the reviewed evidence digest. It rejects build
330, mismatched executable/asset bytes, missing or skipped scan evidence,
stale Defender definitions (48h), review older than seven days after the scan,
unverified downloads, signature evidence inconsistent with the reviewed trust
mode or claimed publisher, and
late/unreviewed assets. Evidence JSON is a reviewed attestation, not
cryptographically authenticated scanner output; the owner must verify
underlying logs and approval separately.

The legacy publisher now requires consistent reviewed Authenticode status and calls
the exact-byte gate before any GitHub release API operation; it no
longer generates a delta after measurement. It still refuses all
publication via the incident guard. Future unsigned release notes must
explicitly say there is no verified publisher and not to bypass security
warnings. The old same-run build/publish
handoff is **not** a complete two-stage workflow: before release, wire
the official immutable staging artifact through a separately authorized
publication dispatch using the original build identity and reviewed
evidence. Keep ordinary source/distribution/functional checks mandatory.
Do not rebuild after the scan, do not substitute PR artifacts and never
make a public draft/approval while the hold is active. Reopen the
website only after a separately accepted security disposition and a
verified, qualified publication.


## Current practical status

The owner has deferred creating a dedicated VM to focus on correct
installer source, provenance, and release preparation. This does not waive
the actual security qualification or permit executing a held installer.
A future non-executing protected download check is a useful diagnostic
only after a reviewed candidate is ready, with the owner's sample
submission preference respected; do not change a daily computer's
security settings. The exact-byte gate and public incident hold remain
unchanged. See the incident record for the complete native provenance
follow-up and source-level update/launcher containment corrections.
