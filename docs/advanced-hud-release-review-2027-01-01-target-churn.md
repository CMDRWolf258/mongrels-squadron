# Routine distribution review — redundant event queue requests

The owner authorized normal automated post-331 release batches. This is a
technical exact-source/exact-scope distribution review, not a protected
malware scan or a decision about the original Build 330 detection. No prior
binary security evidence is applied to a different executable.

Reviewed main source: ef2562e9f6149f851d2806c33994ce56573cce0b.
Its tree 6202b5b18bfb787aa2f0a2d9ab3d0c734a0a1610 is identical to PR #871
head f3a15540ddc7d80dde6083b45f992add76b52e5a and the exact Windows
qualification merge 7fd6618d8d5ddd2557b9f7744829edddb550bf71. The sole
application change is in mongrel_hud.py, with a regression and documentation.
All six PR workflows passed: site smoke 53103857022, Surveyor 53103856976,
Windows updater 53103857025, HUD refinement 53103856996, standard
Windows build 53103857026 and isolated advanced qualification 53103857053.
The latter includes the permanent hold and routine publishing guards,
pinned dependency consistency, required Qt notices, native and archive
installation, rollback, long paths, frozen controls, saved layout, separate
runtime and the available read-only Windows detection-log step. The log
step succeeded; its actual log availability was not independently observed
and no protected Defender scan or malware-clearance claim is made.

Independently downloaded qualification inventory artifact 18387641762
and SHA-256 matched GitHub:
181fb6fbaadab986791f1be760102fc5a193ecf4400858759f3f0a173d504f5f.
Recomputed the canonical schema-3 scope:
8976693ffae72b5490aeba1a17457189d7ce6edff3cab0ff8ae31322582b71ff.
Compared to the previous official Build 339 inventory (local retained ZIP
SHA-256 537f13a7def8f622fe115595cd38f421922a47576bd5c0cf719fdb83a5528308,
canonical scope a02fd9c3a3128e2fde90fc7d81e2780069339d35fce08c05219cd58bf79051cc).
All 2,118 renderer entries, 92 HUD notice entries, both native inventories
and 2,574 HUD runtime paths match in membership; the only runtime hash
change is mongrel_hud.pyc, consistent with reviewed application source.
The 160 ZIP paths match, with differences confined to generated inventories,
receipts, build evidence and setup listing. The only raw RECORD row
differences are hashes of the same five generated, non-shipped Scripts
launchers (f2py, numpy-config, onnxruntime_test, rapidocr_onnxruntime,
tqdm); sizes and row membership match. Setup CArchive has the same 1,020
members and uncompressed lengths and its 197 PYZ listing entries match;
base_library.zip compressed size differs by 1,317 bytes. Both native asset
listings and separate user-managed Qt/GEOS loading proof are unchanged.
No third-party source/dependency, native model, license notice, runtime
replacement instructions or source-offer changes are identified. Retained
published Qt source (3 assets), Qt notices (2), Python source (8) and native
sources (3) were independently rechecked as uploaded and nonempty; the
existing technical source correspondence and replacement terms therefore
remain applicable. This is not an arbitrary rebuilt ABI guarantee.

The exact qualification setup SHA-256 is
ee33f73f39db4e8d59f85eef61b34a38adb295e7f7f5f1cccb6d3121d14b78ac.
Fresh setup provenance matched the installed PyInstaller bootloader .text
and all seven expected frozen first-party modules to the checked-out
source. Publisher evidence is NotSigned, null signer/thumbprint, for setup,
HUD and renderer; intentional unsigned distribution remains acceptable.
The qualification proof reports packaged success and current-run standalone
runtime qualification. The actual user's in-game flicker is not verified by
these fixtures. No changes to Scout or release guards.

The ordinary official-main publisher must generate a fresh newer sequence,
rebuild and verify the same review scope, verify actual setup provenance
and publisher state, run its own functional, packaging and available security
checks, verify the unchanged permanent Build 330 hold and approved Build 331
boundary, and independently download and check all four draft assets before
making them public. Prior qualification candidate bytes are not promoted.
No held binary, held rollback target or delta release is authorized. Paid
signing, manual scan and VM are not required. Security protections must
not be bypassed.
