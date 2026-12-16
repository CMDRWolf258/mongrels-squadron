# Internal packaged HUD candidate

The separate MongrelHUDCandidate executable imports the existing HUD core and adds session-only advanced overlay controls: enable/disable, retry, health status and open Overlay Studio. It defaults to legacy rendering and disables the stable rolling updater. It is never uploaded or published by the candidate workflow.

The internal Windows CI qualifies the frozen candidate using synthetic telemetry, a temporary layout and the already verified installed renderer. It exercises actual Tk controls, renderer readiness, retirement and explicit retry, legacy default, Studio process launch and duplicate-launch prevention. It starts neither the HUD controller server nor Scout polling. The separate installed Studio DOM qualification remains in place. It does not prove the full live HUD GUI or real game behavior.

Live internal use requires explicit --run, --sidecar-root and --layout. It binds the existing HUD controller port before creating its HUD instance; do not run alongside the normal HUD. Candidate state uses MongrelHUD-Candidate/state.json, but existing HUD services and other resources are not completely sandboxed. The stable updater is disabled; no release is advertised. Advanced preview starts disabled each session. Optional --route-director-takeover explicitly enables the limited active-route experiment, not general replacement of all legacy overlays.

The existing stable HUD source, release workflow and updater are unchanged. Do not distribute these binaries until the Qt/WebEngine redistribution review, frozen parent/child launch qualification, production-safe update contract, end-to-end gameplay checks and owner-approved release plan are complete. No extra Scout reporting path or Cloudflare resources are added.

### User-managed runtime (internal experiment)

For a separate, explicitly trusted copy of the renderer directory, add `--user-runtime "C:\\path\\to\\custom-runtime"` to the usual candidate launch, retaining `--sidecar-root` for official storage and choosing a separate `--layout` file. The directory must not overlap the official storage. This executes user-controlled code; use only a runtime you trust. Preview starts disabled, the UI identifies the runtime as unverified, and legacy Route Director takeover is prohibited. No pointer change, automatic selection or updater integration. Omit the argument to return to normal verified sidecar selection. This is an internal replacement-path experiment, not a complete LGPL compliance conclusion.
