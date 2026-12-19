# Advanced renderer packaging candidate

The existing MongrelHUD.exe is a PyInstaller one-file executable. Its rolling updater verifies the ZIP digest, replaces the single EXE, and rolls back on failed replacement. Do not add Qt DLLs to that update contract or change the stable release merely to test the new renderer.

This candidate is an independent PyInstaller one-directory Windows build with the pinned Qt runtime, WebEngine helpers, nine instrument templates and shared icon sprite. A single executable has explicit renderer and Studio entry points. No Python installation is required in the target environment. The renderer receives only the inherited bounded display pipe; the Studio opens a separate development layout. No installed HUD/Scout startup, updater, state, credentials, or reporting changes. Use the complete directory, not the EXE alone.

The read-only PR workflow builds locally on a Windows runner, collects supplied dependency notices, copies the bundle outside the checkout, verifies all seventeen preview templates and representative actual Studio DOM rendering, then tests ten simultaneous renderer windows. It reports file digests and bundle size; it does **not** upload the executable bundle or publish a release.

Remaining release gates:
- Review exact Qt/PySide6 and Qt WebEngine/Chromium redistribution terms, third-party notices, source availability and relinking obligations. The dependency inventory is not legal clearance.
- Qualify a separate versioned local sidecar install, digest verification and rollback, with no changes to the existing stable HUD updater until the new contract is proven.
- Add explicit opt-in HUD-managed launch and a safe legacy fallback. Hide the matching legacy overlays only when the replacement is actually qualified and available.
- Verify physical game focus, click-through, transparency, mixed-DPI and resource usage; retain source and installed rollback paths.
- The maximum is ten per profile; existing profiles retain their selected instruments. Save up to four extra visibility choices separately so a previous six-window build can still render its baseline during rollback.

The candidate intentionally avoids creating a new Cloudflare resource, a rolling release asset, or a second Scout data/reporting path.
