# Routine Advanced HUD releases after Build 331

The owner directed a return to normal automated development after the separately
approved public Build 331. Build 330 remains permanently on security hold: its
release metadata and original assets remain untouched, and its exact commit,
sequence and installer digest remain in the client denylist. This is not a finding
that the original detection was a false positive. The historical exact-331
qualification and one-build publication lane are unchanged; their records do
not qualify any future binaries.

The normal candidate workflow again builds and runs automated Windows
qualification. Public publishing still requires the official main workflow, a
fresh exact-source/exact-scope distribution review, retained source and notice
correspondence, verified publisher status (unsigned is permitted), successful
functional and packaging checks, a unique sequence above 331, and a verified
unchanged Build 330 hold. The next normal run's sequence is its workflow run
number plus one (331 was reserved outside that workflow). A collision or an
unavailable/inconsistent release index fails closed.

The actual setup is inspected before execution: seven first-party frozen
modules are compared with current source and PyInstaller bootloader code with
the installed wheel. The scope review still covers the packed native/runtime
files and notices. Dependency consistency and the read-only available Defender
detection log check are routine CI checks; any observed related detection or
failed required check stops publication and requires independent investigation.
The runner's detection log can be unavailable; neither that condition nor an
absence of logged detections constitutes a successful malware scan. No change
to security settings or exclusions, manual binary submission, protected
desktop scan, VM, signing purchase or publisher enrollment is required as part
of an ordinary release. No protected Defender scan or malware-clearance claim
is made for ordinary releases.

Only verified full packages are published for now. The fresh per-run receipt
binds the current source, exact setup digest, scope and actual staged assets.
After re-extracting and checking the full package (including the exact setup
as the versioned updater), GitHub uploads into a draft, independently downloads
each of the four assets, verifies digest/size and unchanged draft asset IDs,
rechecks Build 330's hold and sequence history, and only then publishes.
Published assets remain immutable; no late incremental package is generated.

Installer recovery: a pointer to the exact held Build 330 is a known update
floor even if its binaries were quarantined, deleted or corrupt. It is never
a launch/rollback or incremental-reuse source. The fresh setup retains the
old files and shared Studio layout, downloads a newer approved full package,
and atomically activates only its independently verified contents. An
unidentified corrupt installation still needs separate recovery; a missing
saved layout is not silently overwritten. Installation validation errors now
identify the failed phase instead of giving only a generic ValueError.

HUD status: expected offline polling no longer accumulates read-failure counts.
The desktop shows waiting for live data, reconnecting during an existing brief
transport lease, connected, or an actionable data error. Local diagnostic
counters remain available for actual connection losses, malformed reads and
renderer errors, without displaying lifetime totals on the main screen.
No extra requests or game-process detection are used; the status does not
assert that Elite is closed merely because a snapshot is unavailable.
