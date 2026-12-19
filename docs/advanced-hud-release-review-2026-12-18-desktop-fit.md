# Advanced HUD — desktop arrangement, opacity and updater release delta review

Date: 2026-12-18. Technical exact-scope follow-up to the earlier [initial
distribution review](advanced-hud-release-review-2026-12-18.md) and [Build 38
review](advanced-hud-release-review-2026-12-18-gameplay-polish.md). Same
owner-approved verified unsigned advanced prerelease channel; not an
independent legal opinion, new third-party dependency audit or code-signing
claim. No changes to production reporting, stable HUD, Scout, website or
pinned package versions.

- Public baseline Build 38, `2a5860bf0dc7edd386230cc4067245d80fb841e8`.
  Baseline official scope `b037a67cee31e914359222105fd952e99869f5e630ca6bd130ee7da1ebe5276e`.
- [PR #568](https://github.com/CMDRWolf258/mongrels-squadron/pull/568)
  passed all four workflows and merged as `9767ee2a484173b214954f068aa4cae96222c5fa`.
  Actual qualification source `e19a5a78bae4b4f0def9a476389785cb07f37346`,
  PR head and reviewed main have identical complete Git tree `0bf61eb0f2c0f6b472bb03fffd8a91e5ef706981`.
- Windows frozen qualification [run 50413745357](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/50413745357),
  artifact 17278147785, downloaded ZIP SHA-256
  `b350d1fe09eae7c77ab638c2056648e978a921ef7806d2c8c90a34caa735631e`.
  Recomputed exact scope `df8c8093e8b4abcebbebca55bb1a6b4a5d5caa4c6959e56cb7968f054eaa5081`.
  All previous native and model fingerprints, existing third-party runtime
  files and every HUD notice file are unchanged versus the official Build 38
  scope. No removed files; sole changed renderer resource is
  `_internal/experiments/overlay-renderer/ship-combat-showcase.html`.
  Loose HUD runtime changes: added first-party `advanced_runtime_terms.pyc`,
  `advanced_setup.pyc`, `advanced_update.pyc`, `studio_opacity.pyc`;
  modified `hud_candidate_controls.pyc`, `studio_runtime.pyc`,
  `studio_supervisor.pyc`. Entry-point executable code is reviewed via
  the identical source tree, with fresh package and executable hashes.
- Importing the existing setup functions into the HUD also added exactly
  five compiled CPython standard-library Tk modules:
  `tkinter/commondialog.pyc`, `tkinter/dialog.pyc`,
  `tkinter/filedialog.pyc`, `tkinter/messagebox.pyc`,
  `tkinter/simpledialog.pyc`. The actual Windows job explicitly used
  CPython 3.12.10; native Python/Tcl/Tk fingerprints are unchanged. The already
  retained full CPython source reference at
  [0cc81280367df838c4b199f8f0378837165071c2](https://github.com/python/cpython/tree/0cc81280367df838c4b199f8f0378837165071c2)
  contains all five matching `Lib/tkinter` source modules, independently
  fetched and their exact Git blob hashes checked:
  `86f5387e001bf28a4c073b4e75316b8ac138845d`,
  `36ae6c277cb66ac86a48f42d07ce4c08dce10738`,
  `e2eff98e601c07c00baf66a4797915c47866acc3`,
  `5f0343b660c68c5a884f38ca78291caf14936231`,
  `2c1417f73821ad6b668656ee83f695d4af22e275`, respectively.
  The exact unchanged bundled Python runtime notice contains the complete
  original upstream CPython LICENSE; notice SHA-256
  `e502c6b880ff58d614901495a9009c136539cd0b1e2a2abb8fc00b934c203419`.
  This is compiler/source-version correspondence, not a claim of identical
  bytecode from a different Python patch release or platform. No added wheel,
  native DLL or external source offer is needed for these stdlib files.
- Rechecked all 224 previously matched upstream-wheel files, all 16 original
  native source/license materials in both packages, unchanged notices, actual
  QtCore/GEOS replacement proof, explicit Microsoft runtime terms acceptance,
  installed shortcuts, versioned updater identity and actual installation/
  rollback tests. Actual Windows publisher evidence: all three frozen
  executables NotSigned, no signer. Existing retained source/notice offers
  and replacement instructions still apply.
- [Native Qt run 50413745413](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/50413745413)
  verified a real 300 x 240 logical-pixel navigation window at requested 1.5
  content scale and 0.6 native window opacity. It reduced zoom through 1.2,
  0.96, 0.768 and 0.6144, verified frame fit and independently displayed the
  alert window; all six-window and health/EOF tests passed. The saved layout
  remains unchanged, and only a verified frame may become visible. Compact
  pips and conditional last-reported hull remove unused ship-status space.
  Per-profile/instrument opacity uses a separate validated file, preserving
  the old layout schema and shared settings across rollback.
- The integrated HUD update flow checks and downloads via the original
  verified advanced channel without a second GUI, then invokes the verified
  versioned headless updater after clean closure; it rechecks the exact
  official offer and installs atomically, preserves the previous version and
  relaunches the verified active HUD. Offline fixtures verified no activation
  while downloading, successful handoff and changed-offer rejection with
  relaunch. Actual package install and rollback passed. No forced Scout or
  Studio termination, and no new reporting or credentials path.
  An end-to-end live HTTPS update to a successor not yet published and physical
  gameplay desktop behavior remain owner smoke tests; the old Build 38
  updater is needed once to obtain this build. A valid frame that cannot fit
  even at minimum zoom is hidden individually rather than shown clipped.
  Build 38's generic child-exit message did not identify the sole local cause;
  this corrects the proven fatal fit path.

Approval applies only to the specified source revision and measured scope.
A fresh official-main dispatch must build, verify and publish through the
existing exact-scope gates; never promote the qualification artifact.
Retain the separate non-latest advanced prerelease and normal recovery
installer for first setup or rollback. No production site promotion.
