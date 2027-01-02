# Advanced HUD distribution review for paired pickup guidance

This technical review covers the owner-authorized routine unsigned release
process. The reviewed main revision is 19d61338b931c3adbf6b5a0481035c556b084714.
Its tree f099b50970c398c8ef1e25613bfdeba51c03d96a matches PR #885 head
068f6b5b22c44aef7221e37cef803485c4a773d3 and the Windows qualification
merge dc80693d78d503daa7cef79126cbe653289fde47. The HUD changes are confined
to controller.html and mongrel_hud.py. The separate Scout change projects
accepted one-trip rows and purchase counts on the existing local bridge.
The Controller adds no new network destination, navigation command or write.

All twelve PR workflows passed. These include HUD refinement and paired
Chromium 53224114345, Windows updater recovery 53224114387, Windows HUD
53224114386, Qt 53224114404, isolated Advanced HUD 53224114454, site smoke
53224114388, UX audit 53224114340, Surveyor 53224114458, Scout Windows
53224114364, Scout development 53224114409, reporting candidate 53224114353
and Command Deck 53224114362. The available Windows detection-log step
succeeded. Actual log availability was not independently established.
No protected scan or security clearance is claimed. In-game and physical
iPad behavior remain untested.

## Exact package inventory

Downloaded artifact 18435546912 and matched its GitHub SHA-256
a0411e9188bea1eb61036a17ba9983d088f4b6c30847705dd71d0b1540a9f329.
The recomputed canonical schema-3 scope is
79714adadfad0c3ee393fea670a5c49933631758e462c0c4f52e6d3e8766e7af.

The comparison inventory for the prior Build 341 review was verified against
SHA-256 181fb6fbaadab986791f1be760102fc5a193ecf4400858759f3f0a173d504f5f
and canonical scope 8976693ffae72b5490aeba1a17457189d7ce6edff3cab0ff8ae31322582b71ff.
All 2,118 renderer entries, 92 HUD notice entries, both frozen native inventories
and 2,574 HUD runtime paths match in membership. Only controller.html and
mongrel_hud.pyc changed in the runtime. The packaged Controller hash matches
the reviewed source with Windows line endings. All 160 inventory paths
match. The raw RECORD differences are confined to the five generated
non-shipped Scripts launchers for f2py, numpy-config, onnxruntime_test,
rapidocr_onnxruntime and tqdm. Their listed sizes are unchanged.
Setup and HUD archive membership and uncompressed lengths match.
Only base_library.zip differs in compressed length in the setup listing.

Packaging succeeded with the official runtime. The separate user-managed
Qt and GEOS loading test passed with the official files unchanged. The
retained published Qt source, Qt notices, Python source and native source
releases still contain 3, 2, 8 and 3 uploaded nonempty assets respectively.
Source correspondence, notices, native terms and replacement instructions
remain applicable. No arbitrary rebuilt library compatibility is implied.

Qualification setup SHA-256 is
00683ff4f64455cbabf25479775081feec4dec30cc00919d27900467e5d4215f.
The current run matched the installed bootloader code and all seven expected
first-party setup modules. Setup, HUD and renderer reported NotSigned with
null signer and thumbprint. Intentional unsigned distribution is approved for
these reviewed inputs subject to the ordinary official-main workflow.

The official run must independently build, match scope, validate provenance,
publisher state and the permanent Build 330 hold, then verify its own draft
assets before publication. The approval excludes the qualification binaries.
Build 331 evidence applies only to Build 331.
