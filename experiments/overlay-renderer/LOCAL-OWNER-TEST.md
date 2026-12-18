# Personal advanced HUD candidate (source-only)

This owner-operated Windows x64 builder downloads an exact public repository
source revision and installs the pinned dependencies into a temporary virtual
environment. It builds the existing frozen HUD and renderer, stages and
verifies the local archive, captures dependency notices, and runs the installed
HUD's synthetic control test before creating a separate desktop shortcut.
It does not publish binaries, change the stable HUD updater, or install
anything in Scout. Python 3.12 is only a build tool; the resulting executables
are standalone. Python installation via Windows Package Manager, if needed,
requires an explicit local confirmation.

Use the full commit containing both local-builder scripts. Obtain the
PowerShell script from the corresponding exact source revision and run it with
`-Revision FULL_COMMIT`. The build downloads substantial dependencies and needs
several GB of temporary free disk space. Do not play the game during the final
synthetic test: brief test windows are expected. The transcript, installed
candidate, manifest, notices and qualification report are left under
`%LOCALAPPDATA%/MongrelHUD-Test`. A failure does not create a new shortcut.

Close the stable HUD before opening the advanced test shortcut. Leave Scout
running. Candidate settings and iPad pairing are separate; no stable HUD state
is imported. Click Enable advanced preview. The starter Studio layout is
editable, with at most two instruments enabled in each profile; actual live
visibility still depends on the corresponding HUD gates and data. The preview
starts disabled each session, and legacy overlays remain available. Studio can
be used independently of live telemetry. Duplicate legacy/preview instruments
are expected. Close the candidate and Studio, then launch the normal HUD to
return to stable operation. Do not run two HUDs simultaneously.

Local construction and synthetic controls do not prove hardware behavior,
full gameplay integration, or security/licensing clearance for redistribution.
Verify click-through, focus and transparency on an expendable desktop window
before playing. Do not distribute the resulting binaries.
