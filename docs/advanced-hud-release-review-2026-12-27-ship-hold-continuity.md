# Advanced HUD distribution review — ship/hold continuity (2026-12-27)

Reviewed official feature merge `a4d53b50e371bad13f5631e43794f87f5ec88229` (PR #731). All thirteen applicable PR workflows passed on head `bfe717e180af54a2232ad2f48a8bdc4b5a697a6e`:
- Mongrel Surveyor checks: [52075214323](undefined)
- Windows updater recovery: [52075214453](undefined)
- Site smoke tests: [52075214328](undefined)
- Overlay Lab WebView2 host: [52075214336](undefined)
- Command Deck WebView2 preview: [52075214367](undefined)
- Standalone Scout Windows checks: [52075214298](undefined)
- Overlay compact readability: [52075214452](undefined)
- Build standalone Scout development Windows: [52075214476](undefined)
- Build Mongrel HUD Windows: [52075214524](undefined)
- Build standalone Scout reporting candidate Windows: [52075214318](undefined)
- HUD Refinement Regression: [52075214352](undefined)
- Overlay Lab Qt candidate: [52075214300](undefined)
- Build isolated advanced HUD candidate: [52075214373](undefined)

The Advanced candidate qualification used exact PR merge `4465ec97e44f15db27a38b2d55cd94d267319143`. Head-to-qualified and qualified-to-official source comparisons report zero changed files. Original reviewed feature tree SHA `60b5efeeb8d750fb70f567aaf8804743494929ad`. Downloaded qualification inventory artifact 17962307337 and independently verified ZIP SHA-256 `ad4b2fb37b503c28670532e34b7736c46ebccb216498633363326cc9ced44567`. Canonical scope digest independently recomputed `4acfd5c309d5039af8c1814d58cc1a08f07355e09bc9fd5c5e6c58f8403b2677`, matching artifact scope field.

Compared against previous approved AX Target Intelligence qualification artifact 17960724162: ZIP SHA-256 `2b767f8790f62e065ad92036d1c75fd168afe9cad683757b4d1ae64b91716caf`, scope `4a04a009f59351bbf305b9aede97e869998b607011334ffd2b16b9985677fc60`. All 92 HUD notices, both frozen native fingerprints, 2,567 of 2,570 HUD runtime entries and 2,114 of 2,116 renderer entries unchanged. Five changed scope entries:
- cargo-mining-showcase.html SHA-256 `ae2b61af520a4ac7483a4e1417ce27a0907f303e8cc1a53c5f60d7b102a1874b`;
- ship-combat-showcase.html SHA-256 `8cecced7e48fc58c223b26a9e82b1e73336ab63822ef1d083da79eb9b257de36`;
- cargo_mining_frame.pyc, combat_frame.pyc, mongrel_hud.pyc (first-party code compiled from exact reviewed source by the unchanged pinned noarchive build).

Both HTML hashes independently matched reviewed source Windows CRLF bytes. Both frozen executable native asset inventories are byte-identical. Raw wheel RECORD changes confined to non-shipped generated Scripts launchers f2py.exe, numpy-config.exe, onnxruntime_test.exe, rapidocr_onnxruntime.exe and tqdm.exe. No notice, dependency, source offer or replacement instruction changes. Runtime terms and user-managed replacement instructions byte-identical. Publisher evidence is NotSigned with null signer and thumbprint for all three executables, consistent with previously authorized verified unsigned channel.

Actual archive install, rollback, native windows, frozen HUD controls, GEOS/Qt loading, long path, shortcut, separate runtime acceptance and versioned updater qualifications passed. Synthetic user-managed runtime proof identical; arbitrary rebuilt binary compatibility remains unverified. Native Qt, compact readability and WebView2 qualifications passed. Standalone Scout dev and reporting frozen candidates, desktop, HUD refinement, journal/route/mining regressions, Surveyor, site and updater checks passed. Local restart, count/zero replacement, signed transfer replay, cargo and combat projections, Command Deck and transport checks passed.

Continuity is bounded local display-only persistence with explicit last-known labels; current journal identity, cargo and Status remain authoritative. Scope is the same commander/journal folder/system, and an observed mothership loadout plus cargo observation after installation seeds the cache. Mission reservation/stolen status are not assumed; no routing, squad reporting or mining session authority changes. Actual Elite gameplay restart is unverified. See docs/ship-hold-continuity-2026-12-27.md.

Review applies only to exact approved scope and immediately preceding feature merge. Official-main release must freshly rebuild, independently qualify and satisfy existing scope, authority and trust guards; no PR binary is reused.
