# Advanced HUD replacement setup — build-only check

The build 330 incident hold remains active. The main Advanced HUD release
workflow and publisher are not reopened by this check.

The owner has deferred the isolated Windows VM and requested no malware
sample submission. To make concrete progress without distributing unqualified
bytes, the separate build-only workflow freezes the corrected first-party
setup source on an official, disposable GitHub-hosted Windows x64 runner.
It checks the runner's existing sample-submission preference without changing
it, and stops before building if that preference cannot be verified. This is
not a protected Windows lab or a Defender test. PR jobs run only source fixtures;
the executable build is limited to the official main branch.

The setup uses Python 3.12.10 x64 and exact SHA-256-pinned upstream wheel
dependencies in a new venv. The existing PyInstaller format and flags are
preserved. The check does not execute the resulting executable. It compares
the native bootloader .text section against the pinned upstream wheel,
compares the seven frozen first-party code objects to current source ignoring
only rewritten file names, and compares all bundled native members to the
previously independently reviewed build 330 native inventory. Any differences
are reported and require further provenance review. Matching those members
does not establish that either installer is safe.

Public logs record only the source commit, dependency versions, comparison
results, and binary digests/sizes. No executable/package artifact or release
is uploaded, no code signing takes place, and the temporary build is discarded.
This is a compile/provenance check, not a retained candidate or a clean
malware result. It does not change or replace the old public assets, which
remain held. A passing build must not be offered to squad members.

The final release still requires a private, immutable, signed staging
candidate and qualification of its exact bytes under the existing
[security qualification plan](advanced-hud-final-security-qualification.md).
A subsequent build is different bytes until measured; the result of this
check must never be used as a substitute for its protected download, scans,
runtime tests, signatures, review, or the explicit release reopening decision.
