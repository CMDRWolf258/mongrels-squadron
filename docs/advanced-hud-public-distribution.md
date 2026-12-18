# Advanced HUD: public Windows distribution

Owner target: squadron members download a normal Windows setup executable and
subsequently obtain prebuilt updates. Neither Python, a source checkout, nor a
local compiler is required. Scout is a separate application; installing or
updating HUD must not replace Scout, contact its reporting endpoints, or change
its credentials.

## Distribution status

**Qualification only — do not publish binaries yet.** This is an intentionally
separate release channel, not a stable-HUD replacement. A successful Windows
build or a passing synthetic renderer test is not by itself publication approval.

Implemented in this change:

- A frozen Windows setup/launcher, built from `advanced_setup.py`.
- A package of the actual frozen HUD and renderer with exact version, file
  inventory, checksums, starter layout, proof and dependency notices. The
  qualification packer deliberately cannot emit public packages.
- Explicit first-install layout import, shared layout across versions,
  verified staging and activation, and the verified previous version.
- A dedicated release offer/download contract; no stable update fallback,
  verified TLS, release metadata, size and SHA-256 checks.
- Official installed HUD only: its update control launches the dedicated
  advanced updater; a local build does not pretend it can update.
- An isolated CI setup executable/package test, using the actual prebuilt
  binaries rather than compiling them on the target computer.

The test does not exercise gameplay, install shortcuts, the full graphical
setup interaction, or external update delivery.

## Remaining release gates (all must be met)

1. Windows setup and installed HUD qualification passes. Test setup launch,
   graphical install/check/update results, failure/retry, shortcuts,
   updater self-maintenance and exit/restart behavior on supported Windows.
   Install and update from an actual staged HTTPS release with no local
   toolchain; confirm saved layouts, profiles, controller pairing and Scout
   connection remain intact. Keep stable HUD untouched.
2. Review the exact dependency/native binary inventory, including Qt/PySide6,
   Qt WebEngine, Chromium, and the frozen HUD and setup. Verify applicable
   license and notice delivery, corresponding source availability, and any
   required provisions for using modified libraries. The existing package
   notice generator explicitly records that distribution approval and
   corresponding-source verification are not established. Do not change these
   declarations merely to get a release through CI. Document the approved
   package's source/notice locations and review evidence for its exact inputs.
3. Establish installer provenance, publisher/security review (including
   signing and Windows trust handling), and immutable public release automation.
   Ensure a public package includes the setup and appropriate notices/source
   material, with an unambiguous verified setup download. Scope packaging
   approval to the reviewed dependencies and package contents. No PR-generated
   qualification artifact may be promoted or downloaded as an official public
   build. Explicitly exercise wrong-channel and hash failure.
4. End-to-end owner smoke test on Windows against the working Scout, including
   advanced and legacy overlays, position/layout persistence, Raven and iPad
   controls. Only then link the public setup from the squadron website and
   enable routine public updates. The release index also needs a retention or
   discovery strategy ensuring advanced offers remain visible as stable
   releases accumulate.

## Proposed public release interface

- Public Windows setup asset: `MongrelHUDAdvancedSetup.exe` (not yet published).
- Release tag: `mongrel-hud-advanced-<first 12 characters of source commit>`.
- Separate GitHub prerelease; exact body metadata:
  `Advanced HUD build sequence: <positive monotonic number>`,
  `Advanced HUD commit: <40 lowercase hexadecimal characters>`,
  `Advanced HUD distribution: approved`.
- Package asset: `MongrelHUDAdvanced-Windows.zip` with GitHub SHA-256 digest.
  The package manifest must explicitly identify an approved non-qualification
  build and exact reviewed source revision.
- Per-user installation: `%LOCALAPPDATA%\MongrelHUD-Advanced`; launcher
  `MongrelHUDAdvanced.exe`. Versions and the shared Studio layout are separated.
  Existing local candidate configuration is retained in place; previous Studio
  layout may be imported once by explicit selection. The setup requires the HUD
  and Overlay Studio to be closed for installation; Scout stays running.
- Setup shows distinct check outcomes, install/update only when an approved
  newer build is found, and previous-version recovery.

Until the release gates are closed, the existing locally installed preview
remains unchanged. Do not instruct squadron members to rebuild its source.
