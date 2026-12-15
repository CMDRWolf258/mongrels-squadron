# Phase 8 — WebView2 Command Deck migration

Approved direction: Command Deck X visual language, replacing Tk presentation rather than rewriting Scout's engine. Four milestones, not a separate approval per page.

1. Foundation: isolated WebView2 host, narrow display contract, single engine owner, source-only side-by-side preview, actual Windows renderer qualification.
2. Live Command Deck: real dashboard, telemetry, guided connections, responsive navigation, performance profiling and production-like development packaging. Preserve unknown states; no simulated game values.
3. Feature migration: all existing pages and dialogs, typed command allowlist, explicit credential and reporting handoff, background/tray, settings and updater. Authenticate/authorize any future action at the engine; do not expose generic Python methods or unrestricted file/network operations. Secure local IPC, renderer navigation policy and lifecycle tests before enabling actions.
4. Cutover: packaged development and candidate qualification, live Windows use, resource budget, settings migration, rollback and final retirement of Tk.

## First implementation
The explicit source-only `desktop.py --command-deck-preview` flag launches a second presentation window using the existing Desktop engine's projected snapshots. It starts no second journal reader or writer, opens no new listener, sends bounded one-way data over inherited stdin and does not expose a production JavaScript API. The child has no reporting or navigation control. Closing the existing engine closes the preview. Unknown and stale values clear. Credentials and settings remain in existing Scout. Install the separate pinned preview requirements only for source testing. Production dependencies and package layout remain unchanged.

CI verifies the detached display projection and real Windows WebView2 synthetic rendering. It does not qualify real laptop/Serenity appearance or full feature parity. Existing stable packages and auto-updates are not changed by this preview host. No extra Cloudflare resources, and no automatic reporting handoff.

## Phase 8B — packaged development preview
The first source-only WebView2 test passed. The next build embeds the renderer and HTML in the existing development executable, using a restricted child mode before engine ownership is acquired. Windows' inherited stdin pipe supplies the same read-only frame to the packaged renderer; no new socket or listener. Settings exposes an explicit launcher, and closing/reopening the preview does not create another reader or reporting writer. The development CI must qualify the actual packaged renderer outside checkout using a synthetic frame over the inherited pipe before publishing; the candidate workflow retains its existing renderer and dependency set. The current native interface remains the operational fallback. This is an initial live preview, not the final full Command Deck X visual design or feature migration. Real-user visual/performance qualification is still outstanding.
