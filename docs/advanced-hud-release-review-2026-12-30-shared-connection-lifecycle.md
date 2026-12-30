# Advanced HUD distribution review — shared connection lifecycle (2026-12-30 CT)

Technical review under the owner's established routine coordinated qualified release workflow and reviewed unsigned channel. No installation, game control, navigation activation, added sharing, or live reporting authority is granted by this record.

## Exact qualified application

- [PR #834](https://github.com/CMDRWolf258/mongrels-squadron/pull/834), head `3253f88bec157b315102918e61bdc06f17cecf68`, qualification merge `9184b37ccb3f4ed40725a96ddf4ee2f599087b48`, official main merge `df398aa0ee8d856eb649d8785bcb3891efa0c5a8`. Verified identical Git trees `f984f1866802c87f7d369d13a79ad64663c7f476` and matching ordered parents. All seven source/test file blobs were verified against the local source before commit. The follow-up test-only change compiles exact production polling methods without Tk in headless CI.
- All thirteen exact-head checks passed:
- [Mongrel Surveyor checks 52806063927](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806063927) — success
- [Windows updater recovery 52806063948](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806063948) — success
- [Overlay Lab WebView2 host 52806063911](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806063911) — success
- [Site smoke tests 52806063954](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806063954) — success
- [Standalone Scout Windows checks 52806063993](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806063993) — success
- [Overlay compact readability 52806064049](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806064049) — success
- [HUD Refinement Regression 52806063913](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806063913) — success
- [Command Deck WebView2 preview 52806064009](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806064009) — success
- [Build standalone Scout development Windows 52806064051](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806064051) — success
- [Build Mongrel HUD Windows 52806063999](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806063999) — success
- [Build standalone Scout reporting candidate Windows 52806063942](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806063942) — success
- [Overlay Lab Qt candidate 52806063912](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806063912) — success
- [Build isolated advanced HUD candidate 52806063922](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52806063922) — success

- Independently reproduced the previous defect with real JournalReader, Status.json, and HudFeedWorker source: partial Music append discarded the read cache; after 2.4 simulated seconds the old bridge reported hard state unavailability; recovery needed a second request and lost the HUD receipt. Candidate retained the original feed, scoped catch-up notice, and receipt with one request total. Actual HTTP, real journal partial lines and future observation-only timestamp, map focus, rapid target bursts, credential/owner/cache retention, explicit typed socket interruptions, and hard loss and expiry passed. Passive display only; the unavailable state/event/command authority remains fail-closed. Source overlay, Command Deck, HUD refinement, native Qt ten-window and package checks passed. No live Elite gameplay/compositor behavior on the owner's computer is claimed verified.
- Race fighter work is staged separately and is not included in this release. Market/reporting schemas remain unchanged.

## Frozen distribution scope

Compared complete qualification inventory artifact 18264386263 (sequence 326, qualification merge above) against retained exact, reviewed qualification artifact 18260703692 (sequence 323). Canonical SHA-256 recomputed for both: old `630102a5679a3b3860ea7d381c5e3529f9b079d866a88e3c042e5fdceb1ef745`; new `cd71e6f666263a6d0baa706414f0c482677f2053f73c00aaae5fe9ee105a756d`. Each recorded digest matches the canonical scope. Renderer (2,118 entries), HUD notices (92 entries), and both frozen native inventories are identical. HUD runtime entry set (2,574) is identical; only the intended first-party compiled `frame_transport.pyc` and `mongrel_hud.pyc` digests differ. All other runtime entries are identical. Archive member set identical; nine generated inventory/build/publisher/contents evidence members differ, no third-party runtime or notice/source correspondence change. Existing source offers remain applicable; prior public [build 324](https://github.com/CMDRWolf258/mongrels-squadron/releases/tag/mongrel-hud-advanced-43b7f2acde27) retains its notices and receipt.

Candidate checked shortcut, extended 320-character path, explicit runtime consent with unchanged terms reuse, separate runtime and versioned updater, actual package installation/rollback, native windows and frozen HUD controls. User-managed QtCore and GEOS library evidence matches the previous exact reviewed inventory, including separate synthetic copy, loaded modified libraries, and official copy unchanged. Arbitrary rebuilt binary compatibility is not claimed. All three Windows executables are NotSigned, consistent with existing reviewed unsigned channel. No new legal/security guarantee is represented.

Approval applies only to exact official main merge above and this reviewed digest; official workflow must build again and check the exact reviewed scope before publishing its own verified assets. Qualification artifact is not a public installer.
