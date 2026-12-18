# Advanced HUD — gameplay polish exact-scope follow-up review

Date: 2026-12-18. This is a technical delta review for the same already-authorized
verified unsigned advanced prerelease channel, not a new third-party license
audit or legal opinion. The initial full technical source/notice/publisher review
remains in [advanced-hud-release-review-2026-12-18.md](advanced-hud-release-review-2026-12-18.md).
No change to the stable HUD or Scout, no new dependency, no new reporting or
provider operation, no website promotion.

- First public release: Build 35, `6bd4231eac9fac97217b066fbb3375894f955e12`.
- Merged follow-up [PR #566](https://github.com/CMDRWolf258/mongrels-squadron/pull/566),
  reviewed revision `ec06fef2bc30425452b27b45e1c3f02654cb1622`.
- Actual qualification checkout `19444367be7a563667c716ad4bf3e49764b58e29`
  and reviewed main have identical complete Git tree
  `02f3d56229e81646e058d33989006dc01c6447a7`.
- All four workflows passed, including [Windows qualification run
  50409344126](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/50409344126).
  Downloaded artifact 17275952928 SHA-256
  `ab6329be88249b69c9f32fedf40e9ee5c337b28c419bdd0f8d060ace85670e19`.
- Old scope `9bcfdf6930b38bd282393e0a732f9a8470d2cbd6b9647a8e20133ba5f421ac40`;
  exact new scope `b037a67cee31e914359222105fd952e99869f5e630ca6bd130ee7da1ebe5276e`. Recomputed both scope digests
  from actual downloaded artifacts. Compared every scoped file to the
  official published Build 35 qualification (run 50403957760, artifact
  17273754590, verified ZIP SHA-256
  `74de25f814f52d68b53cdae90a3df3b9e626f0226cf08ecea2b02e28d10dca65`).
  Renderer runtime/dependency tree, HUD notice files, all embedded/native/model
  fingerprint rows, and original source/license material are identical.
  The only loose HUD runtime changes are new first-party
  `commodity_labels.pyc` and modified first-party `cargo_mining_frame.pyc`,
  `hud_candidate_controls.pyc`. Reviewed first-party renderer/entry code was
  changed as listed in #566; no third-party module has changed.
- All 224 previously independently matched upstream wheel files and all
  16 retained upstream native source/license files were rechecked against this
  artifact; exact original bytes still match. Existing four retained source and
  notice releases and immutable upstream source references still apply.
  Actual modified QtCore/GEOS replacement tests, downstream Microsoft terms,
  installed shortcuts, updater, and rollback qualification passed again.
  The three exact frozen candidate executables were inspected as NotSigned,
  no signer/certificate. This is the same authorized verified unsigned trust
  state, not code signing and not a Windows-verified publisher identity.
- The frozen renderer's package diagnostic explicitly reports
  `desktopGuide: true` and `liveFooterRemoved: true` and passed its offline
  resource witness. The actual packaged guide was moved and resized via mouse
  events using resolved desktop coordinates, updating draft only and reverting
  without writing a layout file. The normal renderer remains click-through.
  Isolated frozen HUD tests verify the persistent legacy-off setting remains
  in effect on a new supervisor and through restart/retry/disabled renderer,
  until manually enabled. A user-managed renderer cannot suppress legacy.
- All first-party cargo formatting is display-only; the existing 270-name
  catalog supplies canonical labels, with fallback for unknown tokens and
  preservation of localized readable names. Frame transport and all cargo
  quantities, legacy saved visibility/profile flags and production reporting
  are unchanged. The legacy preference is stored beside the shared Studio
  layout and not inside a version directory so official updates preserve it.

Approval applies only to the specified new scope and revision. The existing
fresh official-main dispatch, source/notice verification, publisher state,
actual install and immutable asset checks remain mandatory. No previous
qualification artifact is promoted to public distribution. The initial
real-game testing is ongoing; physical multi-monitor placement and live
HTTPS updating between released advanced HUD versions remain owner smoke
tests, not claims of completed live testing. Retain the separate non-latest
prerelease channel; do not update the website download page yet.
