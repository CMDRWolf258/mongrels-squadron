# Advanced HUD distribution review — Cartographics and surface biology stability (2026-12-28 CT)

Owner explicitly authorized publication of the qualified Scout and HUD improvements under the existing verified unsigned channel. This review approves only official-main feature merge `958354cb5bd59fdbac42a03543361f684b2e07aa`; no reporting consent, mission-sync migration, or storage activation changes are authorized.

## Source and qualification

- [PR #807](https://github.com/CMDRWolf258/mongrels-squadron/pull/807), exact qualified head `468638bc7c85321b25a37177d754553c62e1006e`, synthetic Windows qualification merge `4dc586e2fc9febfdc069c5241f942ea2eb8e21f1`. GitHub comparisons confirmed both synthetic and official-main merges have the exact head as merge base and zero file changes after it. The feature PR changed 11 first-party files only, with no requirements, workflow, third-party, or licensing changes.
- All twelve exact-head workflows succeeded:
  - [Mongrel Surveyor checks 52456074120](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074120)
  - [Overlay Lab WebView2 host 52456074095](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074095)
  - [Site smoke tests 52456074285](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074285)
  - [HUD Refinement Regression 52456074093](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074093)
  - [Site-wide UX audit 52456074113](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074113)
  - [Command Deck WebView2 preview 52456074139](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074139)
  - [Standalone Scout Windows checks 52456074079](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074079)
  - [Build standalone Scout reporting candidate Windows 52456074067](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074067)
  - [Build standalone Scout development Windows 52456074072](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074072)
  - [Overlay compact readability 52456074083](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074083)
  - [Overlay Lab Qt candidate 52456074149](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074149)
  - [Build isolated advanced HUD candidate 52456074075](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074075)
- Surface identity now consumes the already-qualified scoped surface display lease rather than an incomplete general Status poll; actual system/body/vehicle changes invalidate the fix. Journal-confirmed sample progress is independent of brief position loss and distance guidance uses only a fresh direct position. 180 alternating active/completed sample and transition regression frames plus existing bridge, biological pipeline and mining checks passed. No increased polling or reporting authority. Live Nomad flight verification remains pending.
- Scout diagnostics compare pre-sale estimate and native receipts, preserve legacy survey history, qualify empty checkpoints conservatively, and require enough trustworthy reconciled periods before showing a cautious calibration. No unverified sale clears the portfolio. Actual live Cartographics reconciliation and calibration remain dependent on future player receipts.
- Windows candidate archive install, native windows, long path, shortcuts, rollback, legacy visibility, Studio-ready receipt, versioned updater and separate runtime qualification passed. Candidate evidence stableVersion=0.18.83, qualification sequence 300, distributionApproved=false. Qualification packages are evidence only.

## Exact package scope and existing third-party approvals

- [Inventory artifact 18117219018](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52456074075) downloaded and SHA-256 verified against GitHub digest `ee2f6623842eed7822ff93cdbaae6757ce687331b6799f2f506d3d461bf75ab3`. Canonical compact sorted schema-3 scope hash independently recomputed as `d142cea771741a9a590ddbdc2a360ea280ce9311153501ccd3191729bd4edb8a`. Previous approved [scope record](advanced-hud-release-review-2026-12-28-logistics-and-motion.md) and artifact 18113858524 also verified, ZIP hash `b15e1085a627e3a3d187d1bcc686782c66e21b7ab0fddf8ba91fbda1fde61136`, scope `6ed57e8f2d19b747fbd93ed72ba6304b30e4b7d135dff11773ae28aaf05c19ef`.
- Renderer scope 2118 paths, HUD notices scope 92 paths, and both complete frozen native inventory collections are identical. HUD runtime scope 2573 paths retains exactly the same membership; only the reviewed first-party `survey_frame.pyc` differs: `e3b10fd8dffc041e13a48759f8ca654d70600468e3184d8122cb537900f195b9` -> `00b2ad92cc8e69c29e3c17d12ca18ac6273e41ea8831760aa14963f94da715b2`. Native build details, Qt pruning proof and user-managed Qt/GEOS proof are identical. All 146 inventoried notice files retain membership and only the two generated build-evidence JSON files differ. Raw wheel RECORD differences limited to five generated non-shipped Scripts launchers (f2py, numpy-config, onnxruntime_test, rapidocr_onnxruntime, tqdm); equal lengths and membership; scoped shipped RECORD hashes unchanged. No new third-party source obligations identified; previous source offers, notice and runtime replacement instructions remain applicable. CI independently reverified retained Qt notices.
- Candidate trust evidence is NotSigned (null signer and thumbprint) for all three checked executables: HUD `34b139f84e7a3c675ae82db0e8c6fd65f44853675e0147a7b740ced9f8d24450`, setup `58e104891ec854f18cc9c5c449aa9f733c5c73430718760e38903672ff74fded`, renderer `5263d554ee226b94eb37610f1229c3460b96b0ae3bfc6a691ab0a3b42ea33fac`. Existing authorized unsigned trust policy only, no Windows security settings changes.

The next direct single-parent commit contains only this review and the exact-scope approval JSON. The official main Windows public build must freshly reproduce scope and pass all existing publisher, archive, installer, rollback, and publication guards. Actual publication and local live gameplay confirmation remain distinct.
