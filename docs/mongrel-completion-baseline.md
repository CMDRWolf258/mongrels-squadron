# Mongrel ecosystem — fixed completion baseline

Established 2026-12-16 after owner feedback about moving goalposts. Source baseline: main 7e67a9703399e6a9ce96bfb632cf0d210ff007ae; PR 519 is separate and pending at review time. This document is the authoritative **scope** for completion of the current development effort, superseding historical "next steps" as planning instructions, not deleting historical evidence. No percentage or time estimate is justified by this review. No production activation, new Cloudflare resources, publication of unqualified binaries or removal of EDMC is authorized here.

## Seven acceptance gates

| ID | Scope and class | Evidence at baseline | Definition of done |
|---|---|---|---|
| C1 | Standalone Scout / required + automated qualification | Independent reader, candidate writer, durable outbox, protected credentials, Raven, Surveyor, HUD bridge, route controls, candidate Command Deck, cargo priority (#517) and explicit alert ack/mission sync status (#518) implemented. Last three PRs passed 14 workflows. | Complete finite inventory of existing EDMC runtime imports, legacy HUD routes/actions and mission/reporting/provider dependencies; classify each as implemented, safe fallback, intentionally unsupported or genuine blocker. Resolve only missing existing core workflows or critical defects, with targeted tests. No live production claim. |
| C2 | Advanced HUD / required + automated qualification | Qt instruments, Studio, frozen sidecar, native visibility/health and limited Route Director takeover implemented; PR 519 user-managed runtime and dependency evidence pending. | Qualify PR 519 (or fix/reject documented failures), review existing instrument/profile coverage, default legacy/fallback and installed lifecycle. No further renderer features needed to start audit. Distribution is a separate conditional release gate below. |
| C3 | Application consolidation / required + qualification | Single PowerShell launch coordinator (#515), packaged native Scout launch/reuse stable HUD (#516); neither auto-starts writers or displaces other instances. | Verify existing single launch/reuse, singleton/port conflict, native recovery, ordinary exit/restart and existing updater/rollback. Separate processes and independent updaters acceptable. Do not add managed force-kill, one EXE, separate service, or embedded advanced candidate launcher as a precondition. Physical validation deferred to C7. |
| C4 | Integration audit / required + automated qualification | Phase 9 has documented QA-001–035, actual offline endpoint regressions, fixes and remaining uncertainty; later PRs add standalone parity. Not a complete current-version audit. | Produce one current evidence matrix across journal→Scout→website/Raven/HUD→iPad/renderer. Review owner/identity, data schemas, source/age/unknown-vs-zero, units, queue/dedup/receipts, credential/port/route authority, BGS/rewards, missions, mining, exploration, logistics and carriers. Link existing relevant tests and verify material gaps. Resolve P0/P1 defects; do not duplicate already valid tests or rework code merely for preference. |
| C5 | Presentation audit / required + qualification | QA-034/035 formatting and responsive improvements; real WebView2/Chromium/Qt synthetic rendering available. | Review representative existing screens and instruments, not a redesign. Compare units, terminology, precision, clipping/overflow, touch targets, contrast, stale states, focus and fallback; record actual synthetic test evidence and limitations. Fix unusable or misleading presentation; defer polish. Actual game/device/DPI experience belongs to C7. |
| C6 | Independent review / qualification | Repo-specific audit prompt exists in phase-11-ecosystem-qualification.md. No independent Codex audit result verified. | Owner launches independent Codex review when convenient; review exact revision, commands/results, severity and reproducibility. Triage findings into existing gates and resolve P0/P1 before relevant release. Codex can begin now on current main; later review delta is enough if appropriate. Do not wait for C7 or Qt redistribution clearance to audit Scout. |
| C7 | Owner's representative gameplay and release acceptance / qualification | Synthetic CI is not game, production receipts, device or real handoff evidence. Current PC and production evidence not available remotely. | Verify intended published candidate revision/checksum, install/update/restart, normal jump+dock, bridge/paired iPad and representative data. Only explicit controlled writer handoff, one ordinary reportable event with authoritative receipt, Raven if relevant. Stop on uncertain/duplicate/wrong report. Retain EDMC rollback. Advanced HUD real focus/click-through/transparency/mixed DPI/performance/fallback on actual hardware when candidate may be lawfully provided. Unexercised niche activities remain explicitly unqualified; no demand to test every feature in one session. |

## Two distinct finish lines

**Remote development/audit ready:** C1–C5 code/evidence complete, required CI passed on the relevant exact revision; C6 prompt and baseline available. Owner may start C6 now. C6 findings can change the release decision, not silently expand feature scope. C7 is not a remote implementation task.

**Scout controlled release / actual EDMC replacement:** C1/C3/C4/C5/C6 relevant blockers resolved, verified publication of the intended candidate, C7 Scout portion and owner approval. Keep EDMC installed as fallback; never automatically activate either writer. No dependency on advanced Qt distribution clearance.

**Advanced HUD distribution:** C2/C4/C5/C6 relevant blockers plus C7 renderer portion, exact dependency and security review, applicable license/notice and corresponding source availability, demonstrated actual covered library replacement where required, approval of distribution and safe candidate installation/update/rollback. PR 519's altered-notice test is separation evidence, not rebuilt-library compatibility or legal clearance. If distribution remains blocked, keep stable HUD available, renderer internal only, and report that specific blocker. Do not portray internal qualification as public release. No full legacy overlay removal without parity and owner authorization.

## Severity and scope control

- P0: safety/security/credential compromise, destructive state loss, duplicate/incorrect consequential writes or major release blocker. Fix or stop affected release.
- P1: reproducible failure of agreed core workflow, materially incorrect data or unusable primary UI, broken installation/recovery. Fix before affected acceptance.
- P2: nonblocking improvement, limited edge case or noncritical usability issue. Document with workaround if available; do not extend completion.
- P3: cosmetic polish, enhancements or speculative concerns. Backlog.

A newly discovered issue must cite existing gate ID, evidence/reproduction, severity, user impact, and why prior coverage missed it. A P0/P1 can legitimately require more work under the same gate. New feature scope requires explicit owner agreement. Unverified risks are not confirmed defects; list the evidence needed. Failed CI cannot be marked passed. No automatic merging against stale head; verify exact current commit and all applicable checks.

## Excluded from current completion scope

More advanced overlays or artwork variants, replicas of Elite icons without confirmed permission, new gameplay capabilities, complete replacement of native security dialogs, single executable/process, automatic background updates/start/stop of all applications, new cloud resources, new provider integrations, exhaustive manual test of every niche event, aesthetic refinement beyond practical usability. Existing original artwork and legacy fallbacks acceptable. Keep these in backlog, not in the critical path.

## Reporting convention

Report only gate IDs changed, exact PR/commit/check outcome, remaining blocking findings, and owner-dependent items. Distinguish merged code, published package, simulated behavior, independent audit and live acceptance. Do not give completion percentage or count of future turns without evidence. Never invent additional mandatory stages. If the review itself changes a gate's status, state why. Do not ask the owner to repeat approval already supplied for routine scoped development and successful merges.

## Evidence links

- [Standalone candidate handoff](standalone-scout-candidate-handoff.md)
- [Ecosystem QA history](phase-9-ecosystem-quality-assurance.md)
- [Overlay modernization history](phase-10-overlay-modernization.md)
- [Codex audit prompt and gameplay qualification](phase-11-ecosystem-qualification.md)
- [Suite launcher](mongrel-suite-launch.md)
- [Renderer release gates](../experiments/overlay-renderer/RELEASE-GATES.md)
- [PR 516](https://github.com/CMDRWolf258/mongrels-squadron/pull/516), [PR 517](https://github.com/CMDRWolf258/mongrels-squadron/pull/517), [PR 518](https://github.com/CMDRWolf258/mongrels-squadron/pull/518), [PR 519](https://github.com/CMDRWolf258/mongrels-squadron/pull/519).

At baseline PR 519 had 3/4 workflows successful and packaged candidate pending. No direct release for 7e67a9703399 was found by exact candidate tag lookup; earlier published candidate releases exist. Confirm actual newest channel publication independently before any install; this is not a release recommendation.
