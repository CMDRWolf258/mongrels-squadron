# Routine distribution-scope review — installer recovery and HUD status

The owner authorized normal post-331 releases with routine automated functional,
packaging, integrity and available security checks. This is an exact-source
technical distribution review for a fresh ordinary CI release, not a protected
malware scan or a determination about Build 330. The prior Build 331 security
qualification is not reused for these binaries. Build 330 remains held.

Reviewed official main source: ef337e9305d4102b9e42762797e5b1277d773f62.
The merged source tree is 0b35e98c10f72f3713353eab651483e305d7d836, which is
identical to the successfully qualified PR #867 merge tree at
8360d52c5257cf0b20aa3558191c847eb4669322 (head
4549a0d4cebb09162b08a279bdffca9802aa6a5a). All 12 PR workflows passed,
including site smoke, overlay regression, release hold, updater recovery and
actual frozen Windows qualification. The latter is run 53067789475,
job 164328310033, artifact 18372711718, independently downloaded SHA-256
1b38292b8cbaa210d4c92a5f471e1b6aea2e4f24dd5754f2525bdd7e74c63dc7.
The Windows tests exercised actual archive installation, rollback, native
windows, frozen HUD controls, launcher repair, long paths and ten-window
installed qualification. Both dependency consistency checks passed. The
available Defender detection log reported no related detections during that
candidate run; no protected Defender scan or malware-clearance claim is made.

Recomputed the canonical scope from the actual qualification inventory:
a02fd9c3a3128e2fde90fc7d81e2780069339d35fce08c05219cd58bf79051cc.
This matches the first successful candidate's scope as well. Compared with the
retained earlier technical dependency/source correspondence inventory
(artifact 18266635656, independently downloaded SHA-256
71de8b4a179695884fae5ecd3b98dfc9754566ecef198bfe489031be7838cb33,
canonical scope c3b43bd0603a7756ab97dceb7a3a30d906260f1d0a18e1a05e47e6b0d5fae8fe).
All 2,118 renderer entries, 92 HUD notice entries, both frozen-native
inventories and the full 2,574-file HUD runtime entry set match; only four
first-party runtime bytecode hashes differ: advanced_delta.pyc,
advanced_install.pyc, advanced_setup.pyc and mongrel_hud.pyc. The first three
include the already-reviewed Build 331 recovery/security-hold changes and
the new recovery work; the last includes the desktop connection-status
change. No third-party dependency, native component, license notice, model
or source-offer changes were identified. Retain the established source
offers and user-managed replacement instructions. The current candidate's
separate-copy synthetic Qt/GEOS load qualification matched the earlier
proof (not an arbitrary rebuilt binary compatibility certification).

The actual candidate setup SHA-256 is
680d0854f367567ce835c4e7e5c784387c7239593de563a4ce5a228582a1770a.
Its fresh pre-execution static checks compared the PyInstaller bootloader
.text with the installed wheel and seven frozen first-party modules with the
exact checkout: advanced_setup, advanced_delta, advanced_install,
advanced_runtime_terms, advanced_update, sidecar_install, studio_layout.
The three Windows publisher observations (setup, HUD, renderer) were all
NotSigned with null signers/thumbprints. The intentionally unsigned channel
is acceptable; no verified publisher identity or malware-free assertion is
made. Do not bypass Windows protection warnings.

The routine publication workflow must rebuild from this reviewed source,
verify the same exact distribution scope, fresh setup provenance and
publisher state, all required functional/package checks, the unchanged
permanent Build 330 hold, exact Build 331 boundary and unique newer build
sequence. It must independently download and verify all four newly uploaded
draft assets before publication. Candidate artifact digests are not the
future official assets' digests. No earlier binary is promoted, no held
asset is republished or offered for rollback, and no late delta is added.
