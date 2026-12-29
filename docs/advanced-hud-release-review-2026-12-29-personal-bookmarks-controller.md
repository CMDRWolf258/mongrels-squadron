# Advanced HUD distribution review — Paired personal bookmarks (2026-12-29 CT)

Owner authorized routine qualified coordinated releases under the existing reviewed unsigned channel. This technical review covers only official-main feature merge `efc6f3d4396419348bc5a846c8e5e32bd436bd0d`. It is not authorization to send personal data to the website or enable reporting, automatically plot or activate routes, or change a surface target without a deliberate pilot action.

## Exact qualified source

- [PR #815](https://github.com/CMDRWolf258/mongrels-squadron/pull/815), exact head `d44e82ae419277e1e8f20c4abdc894c85033fc58` and qualification merge `edac95b55a0c384db7c1fd68b9f83b33b16f20cd`. Official main and the qualification merge each have zero file changes relative to that exact head. Main tree `1b3644515ab5e6d083a90ad2e4386a69301938ea` equals the qualified head tree.
- All ten exact-head workflows succeeded:
  - [Windows updater recovery 52567129013](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52567129013)
  - [Mongrel Surveyor checks 52567129179](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52567129179)
  - [Site-wide UX audit 52567129024](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52567129024)
  - [Site smoke tests 52567128988](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52567128988)
  - [HUD Refinement Regression 52567128945](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52567128945)
  - [Standalone Scout Windows checks 52567128989](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52567128989)
  - [Build standalone Scout development Windows 52567128972](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52567128972)
  - [Build standalone Scout reporting candidate Windows 52567129057](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52567129057)
  - [Build Mongrel HUD Windows 52567129023](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52567129023)
  - [Build isolated advanced HUD candidate 52567129001](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52567129001)
- New Flight Deck drawer supports private demand-only paging, system/body filters, CRUD, and revision-checked destination handoffs using Scout's existing SQLite database. Verified paired HTTP/Chromium tests exercise selection, mutation, escaped text, body coordinate filtering, no background bookmark requests, and stale-response isolation. Windows Scout checks exercise the actual compatibility bridge and its publication lease. No change to route activation, clipboard, reporting or mining data. No dependency changes.
- Advanced HUD qualification build 309: packaged installation, rollback, separate runtime, native placement, Studio readiness, desktop management, long paths and frozen controls qualified; proof reports stableVersion 0.18.83. This artifact is qualification evidence, not a public release. Actual owner-PC and iPad gameplay remain untested.

## Exact frozen distribution scope

- Candidate [inventory 18164566716](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52567129001) downloaded and ZIP SHA-256 independently verified against GitHub: `1d0350bad86e38041bee30ad6561b2789c6ffb697778acd87e7a47436ea07201`. Canonical sorted compact schema-3 scope recomputed: `7fbd9b793adae82ec50446eca34ef7cad6f46772cef422966efb927cc94c1ce5`. Qualification evidence records synthetic merge `edac95b55a0c384db7c1fd68b9f83b33b16f20cd`.
- Compared to previous approved [Surface Navigation review](advanced-hud-release-review-2026-12-29-surface-navigation.md) and inventory 18156933076 (archive SHA-256 `4023fb0bdee5d4ff9befe4faaf25144004ae9420c660b8037568239245e7ec0f`; scope `9c72fedfab346eeaea674347d79dd70934e5fdd02b00db202f37bc94afda6358`). All 2118 renderer paths, all 92 HUD notices and both frozen-native collections are identical. All 2573 HUD runtime paths retain membership; only `controller.html` (SHA-256 `0e4038b36ff6a66515f63fa6258d0c79be7b91afa1d9bee4d1eba9c908b929e2`, independently reproduced from Windows CRLF checkout) and first-party `mongrel_hud.pyc` (SHA-256 `af2e584b1fc40b1693379baa01ceae1159217645543271b666fcc09c1517fb60`) differ.
- All 159 qualification archive member paths retain membership. Differences are build receipts, inventories, publisher hashes, generated dependency metadata and raw wheel RECORD evidence; native build details, Qt pruning and retained source/notices are byte-identical. Raw RECORD changes are limited to five generated non-shipped Scripts launchers (f2py, numpy-config, onnxruntime_test, rapidocr_onnxruntime, tqdm), with unchanged membership and sizes and identical normalized shipped records. Setup archive listing retains all 1020 members; only base_library.zip compressed size and subsequent offsets differ (uncompressed size unchanged). Exact semantic frozen runtime scope and native fingerprints are unchanged outside the two first-party files.
- Retained Qt source and notices, Python dependency source and native material source releases independently checked, all assets present and uploaded. Existing technical source correspondence, notices and replacement instructions remain applicable for the unchanged third-party runtime. No new blanket legal conclusion or arbitrary replacement ABI claim.
- Qualification publisher evidence is still NotSigned, null signer and thumbprint: HUD `5646260b61f174498766d509139a06a571516b3ff6434d0abb1476675da211bd`, setup `d3cf78517d238ffdd01dcc20eacfa88cb42e77b1a626731bb15649512a69fe18`, renderer `6c38b4a336b75195557076ae828597e7fbba2cf22075138aebb5fea953d3111e`. Existing authorized unsigned policy only.

The publication trigger is the immediate single-parent approval-only commit; the fresh official-main build must independently reproduce the reviewed scope and pass the existing installer, rollback, publisher, and release guards. Do not publish a qualification PR artifact.
