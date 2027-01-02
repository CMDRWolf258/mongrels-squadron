# Advanced HUD distribution review for Flight Deck access

The owner requested this bounded Controller usability change and routine
automated release. The reviewed main revision is
98908167550e3c8eb30e3eac1aa54789cbc2b3f2. Its tree
d0d7836f257443e7033615c3cc146f02f1d6cec0 matches PR #886 head
39bcdf4dc5eb9901c573c26f729480d6f3ce3c86 and qualification merge
a0b7fbac9d887c4e6735f204dcc4b7becb128c77. The sole application change is
controller.html; the existing control and activity authority are unchanged.
See the [Flight Deck access record](controller-flight-deck-access-2027-01-01.md).

All six exact-head workflows passed (site 53231213930, UX 53231213903,
Surveyor 53231213910, HUD refinement 53231213974, Windows HUD 53231213943,
isolated Advanced HUD 53231213908). Real paired Chromium tested confirmed
profile changes, failure retention, card order, focus, touch targets, unsaved
notes and independent overlay layout at 390, 768 and 1024px. Downloaded
screenshot artifacts 18437877344 and 18435680583 matched their GitHub hashes.
The 768px Exploration primary card begins approximately 158px higher in the
new fixture. Native Windows installation, rollback and control qualification
passed. The available detection-log step succeeded. Actual log availability
was not independently established; no protected malware scan or gameplay
acceptance is claimed.

Downloaded inventory artifact 18439280106 and matched SHA-256
62f2bcb112c1b4bc774e930b2f7dfc1a0cc1f741c34dc7676daa4a97a944a6f9.
Canonical schema-3 scope recomputed as
d004af07a5e30180c34902e45740282e34886462031853f97f4ab0e1bfc58cf1.
Compared against the previous official Build 343 qualification inventory,
SHA-256 d14873b494c9b4ed202ae2a71fe0d89dbd0a1050424e4eedd10646b3bc4a771c
and scope 79714adadfad0c3ee393fea670a5c49933631758e462c0c4f52e6d3e8766e7af.
All 2,118 renderer entries, 92 HUD notice entries, 2,574 HUD runtime paths,
both frozen native asset inventories and all 160 ZIP path memberships match.
The only canonical runtime change is controller.html, whose hash matches
the reviewed Windows-line-ending source. Raw RECORD differences are confined
to hashes of five generated non-shipped Scripts launchers (f2py, numpy-config,
onnxruntime_test, rapidocr_onnxruntime, tqdm) with identical listed sizes.
Setup archive and PYZ membership and uncompressed sizes match. Only
base_library.zip compressed size differs in the listing. Official and separate
user-managed Qt/GEOS qualification succeeded and the prior library proof
matches. The retained source and notice releases still have 3, 2, 8 and 3
uploaded nonempty assets. No third-party source, native or licensing change
was identified.

The qualification setup digest is
d206f808f39feccaeb1b14118bd597480bc6bd42b3c2bc3b00f40cff8e927a2c.
Bootloader text matches the pinned installed wheel and all seven expected
frozen first-party modules match current source in this run. Setup, HUD and
renderer are NotSigned with null signer and thumbprint. The official-main
workflow must rebuild and independently validate the exact reviewed scope,
fully qualified archive, publisher evidence, fresh setup provenance, monotonic
build sequence and permanent Build 330 hold. It must independently download
and verify all four draft assets before publication. Build 331 security
evidence is not applicable to different binaries. No signing purchase, VM,
external malware submission or security bypass is required.
