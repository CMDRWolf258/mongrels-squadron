# Advanced HUD distribution review — Paired squad bookmarks (2026-12-29 CT)

This technical review covers the exact qualified coordinated update under the owner's established reviewed unsigned channel and routine release-batch workflow. It is not authorization to automatically share personal bookmarks, read private notes remotely, plot or activate routes, or install on a member's PC without their action.

## Exact qualified source

- [PR #821](https://github.com/CMDRWolf258/mongrels-squadron/pull/821), exact head `9a0fa48da6c6f13f9d9f27abecbc01a16e57ee15`, qualification merge `01d225afdd9b61ff31c4f30a40886e4506c0f469`, and official-main feature merge `de5fdbad76aebd4eadb3981fe609fd5f68662144` all have identical Git tree `b795ea9030c6d0cb64db6baa75b10c5171fca97a`. Both merge commits have the unchanged previous main and exact qualified head as their two parents.
- All ten exact-head qualification workflows succeeded:
  - [Windows updater recovery 52610976448](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52610976448)
  - [Site-wide UX audit 52610976470](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52610976470)
  - [Mongrel Surveyor checks 52610976476](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52610976476)
  - [Site smoke tests 52610976504](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52610976504)
  - [Standalone Scout Windows checks 52610976485](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52610976485)
  - [HUD Refinement Regression 52610976510](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52610976510)
  - [Build standalone Scout reporting candidate Windows 52610976517](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52610976517)
  - [Build standalone Scout development Windows 52610976576](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52610976576)
  - [Build Mongrel HUD Windows 52610976482](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52610976482)
  - [Build isolated advanced HUD candidate 52610976563](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52610976563)
- Synthetic API and Scout tests validate membership, revision fences, credential and commander changes, local route-destination prefill, shared/private separation, explicit sharing, and no background bookmark requests. Real paired HTTP/Chromium qualification exercises browsing, sharing, permissions, saving a private copy, stale-state clearing and route handoffs. Windows and packaging tests passed. No real squad-member account, deployed D1/Discord membership or owner-PC/iPad flight is represented as tested.
- Qualification sequence 315, stableVersion 0.18.83. Packaged proof confirms desktop management, Studio readiness, native runtime, long path/shortcut, user acceptance and versioned updater qualification. No dependency changes.

## Exact frozen distribution scope

- [Candidate inventory 18181494602](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52610976563/artifacts/18181494602) downloaded; ZIP SHA-256 independently matches GitHub `007a72dd2638d50e28fca518300ebe82f0acbd316c5409238b52926272794093`. Canonical sorted compact schema-3 scope SHA-256 independently recomputed: `d194f10b7893b7fac4e945690848824f9f9f2b2a13d776ae60bd7adaeaf51748`. Build receipt identifies qualification merge `01d225afdd9b61ff31c4f30a40886e4506c0f469` and packaged proof ok.
- Compared to the prior approved [race guidance review](advanced-hud-release-review-2026-12-29-race-guidance.md) and inventory 18174774785, independently verified archive SHA-256 `96fb634bbdb73fb8d315bb4059c4fb273b918ff8e90d3fda476db71c66195680`. All 2118 renderer paths, all 92 HUD notice paths and both frozen-native collections (134 and 68 paths) are identical. All 2574 HUD runtime paths retain membership; only first-party `controller.html` (SHA-256 `8e145fda21ce512fa19ebb6869694e01a0939c5ed39820da3e2436c4b669365f`, independently reproduced from CRLF source checkout) and `mongrel_hud.pyc` (SHA-256 `b5eb7875ee8c0e5cbd18a4dde3a508a5a7ea6851fd640875ba9c009dacb40729`) differ.
- All 159 qualification archive paths retain membership. Nine archive files differ, limited to build receipts, inventories, publisher evidence, setup listing and generated RECORD evidence. Raw RECORD changes are confined to five generated non-shipped Scripts launchers (f2py, numpy-config, onnxruntime_test, rapidocr_onnxruntime, tqdm), identical membership and sizes. Setup CArchive retains 1020 members; only base_library.zip compressed size and subsequent offsets change; uncompressed size is unchanged. Normalized third-party runtime, native fingerprints, Qt pruning, source materials and notices are unchanged. Existing source correspondence and replacement instructions remain applicable; no arbitrary ABI compatibility or new legal conclusion.
- Retained source/notices release assets independently confirmed uploaded and nonempty: Qt source (3), Qt notices (2), Python dependencies (8), native sources (3). Exact source offers unchanged.
- Qualification publisher evidence remains NotSigned with null signer and thumbprint: HUD `b8a74863c9e674df379e6fd757d305f5a123e0c28e9b6515e8f8c30f53ff2c88`, setup `60e55b40332a433100e0b687209befbf4a6e897747989cc04f1ae26492e59866`, renderer `d39c25e1c4b2856b777eb49caa730a7c3fd6a534cf12949c4fed4c10ae50d590`. Existing reviewed unsigned channel only.

The publication trigger is the immediate single-parent approval-only commit. The fresh official-main build must independently reproduce the reviewed scope and pass all installer, rollback, publisher and release guards. Do not publish a qualification PR artifact.
