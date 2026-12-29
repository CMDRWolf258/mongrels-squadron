# Advanced HUD distribution review — FSS steadiness and gameplay labels (2026-12-29 CT)

This technical review covers the exact qualified coordinated update under the owner's established reviewed unsigned channel and routine release-batch workflow. It does not authorize navigation activation, sharing personal data or installation on a member's PC without their action.

## Exact qualified source

- [PR #823](https://github.com/CMDRWolf258/mongrels-squadron/pull/823), exact head `fd7e6d3d1b7ee6e3caecef331da0757b678eeefa`, qualification merge `a90d3a60653ae4d35db6ae3161aeb762bdc89260`, and official-main feature merge `96309b1dd1f7e6c876938321ac0071b9ccb90ff5` share identical Git tree `9b0c8248a0206213bd286056032474e774d4d98d`. The latter merge has unchanged prior main and exact qualified head as its parents.
- All thirteen exact-head qualification workflows succeeded:
  - [Mongrel Surveyor checks 52620189235](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189235)
  - [Site smoke tests 52620189486](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189486)
  - [Overlay Lab WebView2 host 52620189263](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189263)
  - [Site-wide UX audit 52620189194](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189194)
  - [HUD Refinement Regression 52620189531](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189531)
  - [Command Deck WebView2 preview 52620189458](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189458)
  - [Overlay compact readability 52620189348](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189348)
  - [Build standalone Scout development Windows 52620189288](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189288)
  - [Build standalone Scout reporting candidate Windows 52620189369](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189369)
  - [Build Mongrel HUD Windows 52620189257](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189257)
  - [Standalone Scout Windows checks 52620189381](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189381)
  - [Overlay Lab Qt candidate 52620189410](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189410)
  - [Build isolated advanced HUD candidate 52620189416](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189416)
- Local synthetic regression and Windows packaged qualification cover native FSS body-focus transitions, passive survey stability, strict target/surface/active-sample gates, shared atmosphere vocabulary and all eleven catalogue weapon labels, Controller and native on-foot status. Existing Nomad replay, combat and HUD regressions passed. Actual owner-PC FSS and on-foot gameplay have not been tested. Unknown coded weapons are shown as Unknown Weapon / Tool, without inventing a mapping; renderer/frame delivery faults are not suppressed.
- Qualification sequence 317, stableVersion 0.18.83. Packaged proof reports ok, packaged desktop management, Studio ready, runtime and shortcut/long path, acceptance and versioned updater qualification.

## Exact frozen distribution scope

- [Candidate inventory 18186137657](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52620189416/artifacts/18186137657) downloaded; independent ZIP SHA-256 matches GitHub `8dad96b4895e4d4ef4350090f68ffffb0029a811e06bba77601849307dceffbe`. Canonical sorted compact schema-3 scope SHA-256 independently recomputed: `2511c07e412316e2f678c887e6e160e3d0490efaeec9a68df8539354198bb145`. Build receipt identifies qualification merge `a90d3a60653ae4d35db6ae3161aeb762bdc89260` and packaged proof ok.
- Compared against [prior approved squad bookmarks review](advanced-hud-release-review-2026-12-29-squad-bookmarks-controller.md) and qualification inventory 18181494602, whose ZIP SHA-256 independently matches `007a72dd2638d50e28fca518300ebe82f0acbd316c5409238b52926272794093`. All 2118 renderer paths retain membership; exactly ten first-party embedded overlay HTML files differ. All 2574 HUD runtime paths retain membership; exactly three first-party files differ: `activity_focus.pyc`, `controller.html`, `survey_frame.pyc`. All eleven changed HTML file hashes independently reproduce from CRLF checkout of exact qualified source. All 92 HUD notice paths and both frozen native collections (134, 68) are identical.
- All 159 qualification archive paths retain membership. Nine differ, limited to build receipts, inventories, publisher evidence, setup listing and generated RECORD evidence. Raw RECORD changes are confined to five generated non-shipped Scripts launchers (f2py, numpy-config, onnxruntime_test, rapidocr_onnxruntime, tqdm); identical membership and sizes. Setup CArchive retains 1020 members; only base_library.zip compressed size and offsets change; uncompressed size unchanged. Normalized third-party runtime, native fingerprints, Qt pruning, source materials and notices unchanged. Existing source correspondence and replacement instructions remain applicable; no new legal conclusion or arbitrary ABI compatibility assertion.
- Retained source/notices release assets independently confirmed uploaded and nonempty: Qt source (3), Qt notices (2), Python dependencies (8), native sources (3). Exact source offers unchanged.
- Qualification publisher evidence remains NotSigned with null signer and thumbprint: HUD `ea2a318f9c7b6aaf8950a534dcccea2232d8085c0169cfa84760e6ff25cc6e13`, setup `9dcf97a724e8deecca369acd7da48b6ed2ca3f3dbfe8e1394bc1d046fa9936a7`, renderer `2c7ac3b0174ab5dde66faf53c982e3821289f399c4a12ffb921f85b98383610f`. Existing reviewed unsigned channel only.

The publication trigger is the immediate single-parent approval-only commit. The fresh official-main build must independently reproduce the reviewed scope and pass all installer, rollback, publisher and release guards. Do not publish a qualification PR artifact.
