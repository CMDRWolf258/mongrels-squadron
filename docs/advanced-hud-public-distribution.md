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

The Windows qualification now exercises creating and verifying the actual
launcher and three Windows shortcuts in isolated directories. It does not
exercise gameplay, the full graphical setup interaction, or external update
delivery. The update index scans pages beyond the first 100 releases and fails
explicitly if it reaches its discovery bound.

## Concrete inventory review

The first successful packaged setup qualification (run 50383199455, commit
346b237aa75b7529b26e8522bfa90c96752dcada) produced an inventory of 2,847 renderer
files totaling 428,444,273 bytes. Review identified modules from the broad
PyInstaller QML collection that are listed as GPL-only in the Qt 6.8 licensing
documentation: https://doc.qt.io/qt-6.8/licensing.html . The overlay and Studio
are widgets hosting HTML; they do not require the surplus Qt Charts, Data
Visualization, Graphs, Quick 3D, Timeline and Virtual Keyboard packages.
The new qualification workflow removes the identified module families, records
their file names, byte sizes and hashes, and refuses to package if any retained
native binary has a normal or delayed import of a removed DLL. The original
frozen renderer inventory matches 746 files (23,087,678 bytes) for this reduction;
the next CI run is authoritative for the resulting package.

The new qualification artifact also includes recursive PyInstaller inventories
for the HUD and setup executables and their exact SHA-256 hashes and qualification
receipt. It is evidence-only, not a binary distribution or licensing approval.
PySide6 6.8.3/Qt WebEngine/Chromium source and notices still require verification.
The prior HUD metadata also reported zero notice files for
rapidocr-onnxruntime 1.4.4: review its exact bundled model files, upstream
attributions and notices, not merely its package-level license label.
Qt requires appropriate corresponding-source availability and instructions,
including for unmodified libraries, as described at
https://www.qt.io/faq/qt-open-source-licensing . Do not claim that upstream
source links alone establish compliance.

## Package-specific evidence after Qt pruning

Downloaded qualification artifact 17265599180 (run 50386236111) was
verified against GitHub's SHA-256
`3018e5b6ad92254fa049e27d9c2ad814a3cccb6a9ca5ff072c89fa272e448bed`.
It records 2,101 renderer files and lists actual frozen HUD and setup contents.
In addition to Qt, it identifies these specific outstanding redistribution
items:

- HUD: python-zeroconf 0.154.1 (LGPL), certifi 2026.11.20 and tqdm 4.70.1
  (MPL), Shapely 2.2.0 with GEOS native libraries, OpenCV 5.1.0.95 with
  `opencv_videoio_ffmpeg510_64.dll`, NumPy 2.5.5 with OpenBLAS, and native
  Pillow/ONNX Runtime components. Review source, third-party notices and
  any replacement/relinking requirements for their actual compiled inputs.
  The original qualified HUD was one-file frozen. Release qualification
  now builds the separate HUD runtime as an onedir bundle with loose Python
  bytecode and native libraries; the installer verifies and stages the
  complete tree, and detects modified or additional files before official
  launch and rollback. This avoids assuming that embedded LGPL libraries
  can be replaced simply because the Qt renderer is separable. A modified
  HUD must be run from a separate user-managed copy, with the official
  installed version retained for updates; corresponding-source and
  tested instructions are still required.
- RapidOCR 1.4.4: the wheel had no notice file, and the frozen package
  contains the exact three OCR model names listed in
  `scripts/third-party/rapidocr-1.4.4/ATTRIBUTION.txt`. The original
  version-specific RapidAI code license and attribution are now copied
  into package notices. The legacy wheel lacks a source distribution;
  The actual final frozen model hashes in artifact 17270380038 were
  matched to all three Apache-2.0 model files from the RapidOCR maintainer's
  model repository. Those exact hashes are now locked in qualification.
- HUD, renderer and setup: actual Python runtime, Tcl/Tk (where present),
  OpenSSL, libffi and Microsoft runtime libraries require their appropriate
  notices and applicable redistribution terms.
- Renderer: the retained Qt and PySide source archives still need
  wheel-build correspondence and WebEngine/Chromium notice review.
  Qt also bundles other native libraries; the exact-version Qt source
  release alone does not establish their correspondence.

The new evidence collection preserves original notice files (including
previously missed ONNX Runtime ThirdPartyNotices, LICENCE spellings, and
CPython's runtime license when present). It records build-input native
and OCR hashes against the installed distribution RECORD; the frozen
HUD/setup native inventory fingerprints the final embedded files.
The workflow preserves the actual notice texts alongside the inventories
rather than just listing names and digests. These are qualification
artifacts, not release approval. There is no change to stable HUD or Scout.

The seven exact Python dependency source archives (zeroconf, certifi, tqdm,
Shapely, OpenCV-Python, NumPy and PyInstaller) were retained in a separate
published, checksum-verified source-only release:
https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-hud-third-party-source-python-deps-v1 .
The native component identity receipt (OpenCV/FFmpeg build configuration,
GEOS, OpenBLAS, Pillow, ONNX Runtime, OpenSSL and Tcl versions) is collected
from the exact build environment and needs to be joined to the frozen
runtime fingerprints. Source archives for the Python projects do not by
themselves cover the separately compiled native libraries.

The prebuilt setup is now included in the versioned application archive.
The first-install shortcut launcher delegates update checks to the verified
active version's updater, so installing or rolling back a version selects
its matching updater without attempting to replace an executing Windows
binary. Qualification launches the actual installed updater in an isolated
non-network probe. External live HTTPS update and graphical operation
are still separate release tests.

## Source retention for the qualified Qt version

The exact-version Qt 6.8.3 and PySide6/Shiboken source archives have official
upstream SHA-256 and length records in `scripts/advanced-hud-qt-sources.json`.
The full Qt source is expected to include the WebEngine/Chromium tree; CI checks for those
source-tree markers and for QtBase/QtDeclarative, PySide and Shiboken. Source
retention is a **separate release, not a HUD installer**. The main-branch
workflow verifies each archive and publishes only those two unmodified archives
and a source-retention receipt, using a draft, non-latest, prerelease tag
`mongrel-hud-third-party-source-qt-6.8.3`. Uploaded sizes and SHA-256 digests
must match; published assets are not overwritten. No public binary release
flags are changed. Normal installation never downloads these sources.

The source retention receipt intentionally does not assert correspondence or
binary approval. Verify the relationship between the wheel build and retained
source, required build inputs and notices, plus other components from the exact
frozen inventories. The remaining public release must link the retained source
and inspectable notices, and provide the tested replacement-runtime instructions.
Source retention is not legal clearance.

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



## Reviewed public release automation

The Windows workflow starts a fresh **public build only after the exact-scope
approval and its review record are merged together as a single documentation-only
commit on official main**. The approval must name that commit's immediate reviewed
parent. Ordinary source changes and PR runs remain qualification-only. A manual
official-main dispatch with the explicit `publish_approved` input remains a
fallback. The automatic path rejects forced or multi-commit pushes and any
unrelated changed files. No PR artifact is read or promoted. The workflow:
- Produces a deterministic review-scope receipt from the actual renderer,
  complete loose HUD runtime, dependency notice files and embedded native
  fingerprints.
- Requires a committed `docs/advanced-hud-release-approval.json` from the
  completed review. No approval record is supplied by this change. It must
  identify the reviewed source revision, exact scope SHA-256, reviewer and
  review record, source correspondence, notices, tested replacement
  instructions, approved Windows publisher/trust state, and source offers
  including retained Qt and Python sources, pinned FFmpeg/GEOS materials,
  and Qt source notices. The verified Qt/PySide/Chromium source-notice ZIP and
  receipt are included in the installation and separate notice download. A changed source tree or dependency scope is rejected.
- Tests all actual outputs before staging the fresh public archive, setup,
  separate third-party notices archive and integrity receipt. The setup
  Authenticode status must match the independently reviewed state.
- Transfers those exact files within the same official-main run to a
  write-permitted publishing job, which creates a draft, verifies immutable
  asset digests and publishes as a separate non-latest prerelease. It refuses
  to overwrite published assets. No stable or Scout release is modified.

The scope receipt is intentionally conservative: if a fresh build differs in
any scoped runtime content or original notice byte, the publish path fails closed.
Two successful qualification runs (50395574195 and 50396641570) had identical
native fingerprints and original notices but differed in the generated
`base_library.zip` and four distribution `RECORD` file hashes. The schema-2
review scope hashes all ZIP member names/bytes and all RECORD path/hash/size
fields, ignoring only container order, timestamps, compression and CSV row
order/line endings. The package manifest still verifies the full actual
file bytes. Changes to any contained source, bytecode, RECORD field, native
library or notice remain visible to the review.
The reviewer must verify the precise difference before authorizing a new
scope rather than changing approval flags. Main-only release preparation
does not replace the external HTTPS update and live owner smoke tests.


## User-managed library replacement and Windows publisher evidence

The official HUD/setup retains its integrity checks. The optional,
separate user-managed runtime instructions are included in the HUD notices
and the standalone notice download. They are not required for normal setup.
The Windows qualification exercises actual loaded GEOS and QtCore libraries
in independent copies with harmless synthetic ABI-compatible PE trailing
markers; the official installation must be unchanged and verified. The test
does not claim compatibility of every possible rebuilt binary. The evidence
records the original and actual loaded modified file SHA-256 values.
The release workflow also records Authenticode status and certificate identity
(if present) of the exact setup, HUD, and renderer executables. Publication
requires all three to match the reviewed Windows trust state. An unsigned
release, if reviewed and authorized, must be described as unsigned; it is
not a Windows-verified publisher signature.


## Windows runtime terms and generated wheel metadata

The bundled Python Windows license explicitly requires downstream agreement
to protections for Microsoft Distributable Code. Setup presents a one-time
explicit acceptance limited to that code, stores only the versioned text
digest locally and leaves open-source license rights unchanged. The ordinary
install/update/launch operations require the current agreement; it is not
requested again on unchanged text. The public package contains the exact
terms. This mechanism is subject to the maintainer's final distribution review
and does not assert that any build is already approved.

A repeat of Windows qualification run 50398076843 produced artifact 17272950620.
Identical native, original notice and renderer hashes were verified, while four
pip-generated RECORD hashes differed even after row ordering normalization.
The schema-3 review scope retains the paths of all original RECORD rows and
the hash/size fields of actually shipped files; it excludes only hash/size
values of wheel-install entries that are absent from the frozen runtime.
The raw RECORD rows and complete file hashes remain available in qualification
evidence, and the package manifest continues verifying every shipped byte.

## Optional incremental updates

New updaters prefer a single-base, changed-file ZIP when the latest approved
release offers a patch from their exact active build. The release publisher
reconstructs the target from two independently verified full packages and
publishes the patch only if it reduces transfer size by at least 20%.
The updater verifies the downloaded asset, copies unchanged installed files
into a separate version, verifies every target file, and stages the result
before restarting the HUD. The shared Studio layout and rollback version are
not patched in place. A failed download or reconstruction falls back to the
full verified package. First-time installs, old updaters, and users who skipped
the patch's base build continue to use the normal full package. The first
update to an incremental-capable updater is therefore still a full download.
