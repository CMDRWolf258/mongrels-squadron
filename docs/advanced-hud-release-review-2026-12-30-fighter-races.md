# Advanced HUD distribution review — stationary fighter race authoring (2026-12-30 CT)

Technical review under the owner's established routine coordinated qualified release workflow and reviewed unsigned channel. No installation, gameplay control, automatic flight, navigation activation, sharing or live reporting authority is granted.

## Exact qualified application

- [PR #835](https://github.com/CMDRWolf258/mongrels-squadron/pull/835), corrected head `bbe2f1208ab37e8fca7ab835c600251832ac989c`, qualification merge `3853ec030ed61315189f211dfaa4496dfe6b0219`, official main merge `e9f62f12b56a2d8e700a4dd376da627d22be1f1d`. The qualification and official main merges have identical Git tree `0f4bca07c3f5ca497a53390bf8803ba862362b36` and matching ordered parents. Nine staged race paths retain their exact previous staged blobs; the shared bridge was reconciled onto the released connection-lifecycle version and subsequently corrected for partial/legacy ship and SRV Status reports. All ten intended file blobs were verified.
- All nine applicable exact-head checks passed:
  - [Build isolated advanced HUD candidate 52809760442](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52809760442) — success
  - [Site smoke tests 52809760411](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52809760411) — success
  - [Overlay Lab WebView2 host 52809760403](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52809760403) — success
  - [Standalone Scout Windows checks 52809760395](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52809760395) — success
  - [HUD Refinement Regression 52809760397](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52809760397) — success
  - [Build standalone Scout development Windows 52809760417](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52809760417) — success
  - [Overlay compact readability 52809760482](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52809760482) — success
  - [Build standalone Scout reporting candidate Windows 52809760479](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52809760479) — success
  - [Overlay Lab Qt candidate 52809760842](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52809760842) — success
- Initial broader smoke, Scout Windows and HUD refinement regressions caught missing Flags2 in partial SRV Status frames. Corrected scope qualification preserves existing ship/SRV display semantics independently of strict fighter/race authority; full development bridge, race course and runtime, rapid target/map/partial-journal lifecycle, overlay transport and Windows CI passed on corrected source. The Command Deck suite passed on the integrated source prior to the scope correction; corrected source ran complete native Windows and HUD refinement checks.
- Synthetic acceptance uses the actual journal reader, bridge, and isolated race consumer: stationary creation/capture, two gate crossings, delayed arm, persisted PB, player/NPC fighter launch, switching out and back, destruction, direct-frame altitude/datum, strict transition/body/age/token fences and HUD sanitization. No live Elite fighter GPS, real-world in-game ring fidelity or gameplay on the owner's computer has been verified. A scope loss aborts timing without falsely crediting an unobserved run; a private same-generation draft may recover. Market/reporting and shared surface capture permissions are unchanged.

## Frozen distribution scope

Compared complete corrected qualification inventory artifact 18266635656 (sequence 329, qualification merge above) against the retained exact reviewed published build 327 qualification inventory. Both canonical SHA-256 digests match their records: old `cd71e6f666263a6d0baa706414f0c482677f2053f73c00aaae5fe9ee105a756d`, new `c3b43bd0603a7756ab97dceb7a3a30d906260f1d0a18e1a05e47e6b0d5fae8fe`. Renderer (2,118 entries), HUD notices (92), and both frozen native inventories are identical. HUD runtime entry set (2,574) is identical; **only first-party compiled race_guidance_frame.pyc changes**. Archive member set is identical; all notice materials except per-build evidence remain byte-identical. User-managed-library proof is identical. All three publisher records are NotSigned with no signer/thumbprint, consistent with previously authorized reviewed unsigned channel.

Archive offer qualification: sequence 329, size 312819211 bytes, SHA-256 `825bd3874feebb310cfb43a3a1ab8bc780b404dbf7c6a9304ccde4ebb3c45c5d`. Actual packaged runtime acceptance, shortcut, extended 320-character path, versioned updater, separate HUD runtime, native desktop management and Studio ready/verification passed. Qt Core and GEOS loaded hashes remain unchanged. Runtime replacement proof remains synthetic only (no claim of arbitrary rebuilt binary compatibility). Retained source offers and replacement instructions are unchanged; unchanged source/notices/native scope matches previous reviewed approval. Approval is limited to this exact reviewed application tree and this distribution scope; official publishing still requires the independent package workflow to pass and match the approved scope.

