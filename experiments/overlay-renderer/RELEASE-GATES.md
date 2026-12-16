# Advanced HUD candidate release gates (2026-12-16)

Status: internal qualification only. No distribution approval or legal conclusion.

## Licensing review

Official Qt references:
- https://doc.qt.io/qtforpython-6.8/
- https://www.qt.io/development/open-source-lgpl-obligations
- https://doc.qt.io/qt-6.8/qtwebengine-licensing.html
- https://doc.qt.io/qtforpython-6/licenses.html

The pinned PySide6 6.8.3 community runtime is offered under LGPLv3/GPLv3 or commercial licensing. Qt WebEngine incorporates Chromium and other third-party components with separate license requirements, including LGPLv2.1 code. A private repository and free distribution do not eliminate obligations. The one-directory package keeps Qt DLLs separate, but this alone does not establish LGPL compliance.

Before distribution, inventory actual included binaries and notices, determine the applicable licensing option for each component, provide required notices/license texts and corresponding source access (including exact build/version and third-party sources as applicable), and demonstrate the user's ability to use modified covered libraries. Obtain appropriate review of the intended distribution and source offer. Preserve the relevant notices and source/replacement instructions with the release. No claim of blanket licensing clearance.

Important engineering conflict: the candidate's exact-file verification rejects modified libraries. That is useful for verifying official builds but cannot be the only execution path if the applicable license requires user-modified library replacement. Design and qualify a clearly separate user-managed runtime path that never treats modified libraries as trusted official updates; review the exact license requirements before shipping. Do not simply remove integrity verification from official packages.

## Security and versioning

The candidate uses embedded data only. The shared WebEngine profile blocks external/file URLs, disables unneeded browser permissions and local storage, cancels downloads, and remains off the record. This is defense in depth, not an OS-level network sandbox. Runtime qualification records PySide6, Qt, and exposed Chromium/security-patch versions; missing introspection stays unknown. Review the exact runtime against supported security updates and requalify any dependency upgrades before distribution. Do not disable Chromium's sandbox to make CI pass.

Reference: https://doc.qt.io/qt-6.8/qtwebengine-overview.html and https://doc.qt.io/qt-6.8/qtwebengine-security.html.

## Exit criteria

- Exact frozen HUD and installed sidecar qualification, offline behavior, visible status and bounded stop/retry.
- Actual live HUD/game test: focus/click-through, transparency, mixed-DPI placement, capture suppression, performance, controller/Scout interoperability, fallback.
- Explicit activation and easy rollback, no parallel HUD or duplicate Scout reporting.
- Current dependency/security and licensing evidence, source/replacement path and complete distribution notices.
- Separate candidate distribution/update contract and authorization; no stable rolling-release change until all relevant gates are met.
- Instrument replacement only for independently qualified parity; retain remaining legacy instruments.

The standalone Scout completion and wider ecosystem audit can proceed independently of the remaining advanced renderer release gates. Do not make production Scout cutover contingent on further HUD visual features.

## Separate user-managed runtime experiment (Phase 11E)

The internal HUD candidate now accepts an explicit `--user-runtime` directory outside the official sidecar storage. This path launches user-selected code for the current session only, is labeled unverified in the UI, does not change the official pointer or update channel, and cannot enable legacy Route Director suppression. Use a separate copy of the entire one-directory package and a separate test layout; never edit an official version directory or run alongside stable HUD. Both renderer and Studio use the selected copy. No executable is distributed by this workflow. The qualification exercises actual frozen parent/child launch with a harmless changed notice file and confirms official verification rejects that changed copy. This does **not** establish actual modified Qt library ABI compatibility or legal compliance. A genuine rebuilt-library replacement test and exact corresponding source/license review remain release gates.

The candidate workflow now inventories both renderer and HUD package dependency metadata, available notices, notice digests, exact build identity and executable inventory. Source URLs are discovery hints only. Python/native hook contents, complete Chromium/Qt third-party source and notices, applicable licensing terms and source offer remain subject to review. Evidence artifacts contain inventory metadata only, not redistributable application binaries.
