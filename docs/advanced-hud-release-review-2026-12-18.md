# Advanced HUD — exact-scope initial prerelease review, 2026-12-18

This records technical package/source evidence and the repository owner's authorization
to publish the first **verified unsigned** advanced HUD installer. It is not a legal
opinion, an independent security certification, or evidence that a public installer
already exists. Publication is conditional on a fresh official main-branch Windows
build matching the exact scope and passing all existing gates. Stable HUD and Scout
channels are unchanged. The first release remains a separate non-latest prerelease;
do not advertise it on the squadron website before live owner testing.

## Exact qualified build

- Reviewed merged revision: `d9d473c62ba3942ef3dd42939e6afdf5918efe42`.
- Qualification build commit: `5624d58c3d5d6b1724600279f77c2839358b4790`.
- Git object inspection confirmed both commits have the **identical complete tree**
  `e21e1d8728db68be04433e40e842d8c05e56de3f`.
- Windows run [50402466280](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/50402466280),
  artifact 17273044576, downloaded ZIP SHA-256
  `2c8a0b27cb5ff463436bdc3de4775de6713e934d8b6be77205de9b6e40d3ed57`.
- Schema-3 runtime/notice scope SHA-256:
  `9bcfdf6930b38bd282393e0a732f9a8470d2cbd6b9647a8e20133ba5f421ac40`.
- All four PR #563 workflows passed. Actual checks include setup launch,
  staged installation, versioned updater dispatch, rollback, desktop/Start menu
  shortcuts, isolated first-install runtime agreement, renderer launch/disable,
  duplicate Studio prevention and legacy overlay visibility. No live production
  journal, website, Scout reporting, or credentials were used or changed.
- The scope record was recomputed from the downloaded artifact. All existing
  renderer/runtime bytes and native fingerprints from the previously reviewed
  qualification artifact (17271781218) match except semantic RECORD entries
  handled by schema 3 and the intended new notices and source materials.
  Raw RECORD evidence is retained; all actual files are package-manifest verified.

## Corresponding sources and notices

- Qt/PySide 6.8.3 official corresponding source archives and the source/Chromium
  notices are retained in checksum-verified public source-only releases. The
  Windows candidate removes previously identified unnecessary GPL-only families.
  The complete notice archives will be verified and included in the public package.
- The seven pinned Python dependency source archives (zeroconf, certifi, tqdm,
  Shapely, OpenCV-Python, NumPy, PyInstaller) are retained in the published Python
  source-only release. GEOS and the actual FFmpeg build's pinned source/build
  materials are retained in the published native source release. RapidOCR's
  exact upstream model bytes and original code/model attributions are locked.
- Independent original PyPI wheel verification run
  [50400657278](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/50400657278),
  artifact 17273100423, ZIP SHA-256
  `82321320cbf30b6a725775b5ae7caa3cdd5d5b2f517bb8551aca0425114d90cc`.
  Its extracted receipt SHA-256 is
  `4e4849b6e9f4ffa98b24e3258b1e0965b7f7d28ae2cd47cf4ff2a8582ca140c0`.
  All 224 member byte hashes match the final qualified runtime: PySide Essentials
  148, Addons 68, Shiboken 5, Shapely GEOS 2, SciPy OpenBLAS 1. The wheel and
  source-build references are locked in scripts/advanced-hud-wheel-provenance.json
  and the distributed native source correspondence file.
- Final artifacts carry all 16 original upstream license/header/build-patch
  files copied from the pinned upstream repositories, with exact Git blob and
  SHA-256 identity checked both against the committed tree and against both
  packaged notice profiles. This includes the Python Windows native dependencies,
  actual OpenH264 2.7.0 codec/api/wels headers and license, ONNX Runtime's pinned
  Eigen dependency build recipe and both Eigen patches. The exact source offers
  for CPython, GEOS/OpenBLAS build correspondence, ONNX Runtime/Eigen and OpenH264
  accompany the installed notices. The artifact checksum above refers to the
  ZIP containing the wheel verification receipt, not the extracted JSON itself.
- Microsoft runtime redistribution terms are a separate one-time explicit
  downstream acceptance, limited to Microsoft Distributable Code; they do not
  restrict open-source rights. The exact terms and underlying Python Windows
  license accompany the program. The isolated qualification verifies acceptance
  and reuse without storing user data.

## Actual modified-library mechanism

Qualification artifact proves an ABI-compatible synthetic change to QtCore
and GEOS was actually loaded from separate copies, with the official installation
unchanged and still verified. Both original/loaded SHA-256 pairs are present in
user-managed-library-proof.json. The included optional user-managed runtime
instructions allow compatible replacement, keep official updater integrity
separate, and do not claim arbitrary modified binaries are compatible. Normal
installation does not require any compiler or source checkout.

## Publisher / Windows trust and limitations

The owner explicitly selected verified unsigned for this first distribution on
2026-12-18, conditional on verification of installer, checksums, dependency
notices and updater. The three actual qualification executables were inspected
on Windows using Authenticode: NotSigned, no signer/certificate. This is not
code signing or a Windows-verified publisher identity. Windows may warn.
Do not turn off security software or bypass security protections.

The sole approval is the exact scope above with matching fresh official
build, signed/unsigned status, notice/source receipts, replacement proof, and
immutable same-run assets. A changed input or failed check remains a hard stop.
The Windows live HTTPS install/update delivery and actual gameplay smoke test
remain pending until the verified prerelease exists. Before website promotion
and routine public updates, test the official setup on Windows with existing
Scout and stable-HUD settings, controller pairing, overlay layout/visibility,
Raven, and read-only production observations. The technical review is not a
claim of external legal review or compatibility with arbitrary rebuilt libraries.
