# Internal HUD-managed sidecar integration

Use the source-only launcher with `--sidecar-root PATH --layout PATH` to start the HUD with the verified installed sidecar supervisor. Add `--studio` to explicitly open the installed editor instead. The sidecar command resolves only the active verified executable, clears inherited Python module paths and resets the PyInstaller environment. The existing HUD lifecycle owns renderer startup, profile replacement and shutdown; it uses the same bounded display pipe. No separate polling or reporting path is introduced.

The candidate CI now exercises actual visible installed navigation windows with synthetic HUD-shaped telemetry, switches the active profile, verifies the old renderer process exits before replacement, and hides the preview by stopping the child when master visibility is disabled. The ordinary packaged ten-window test and inventory verification remain in place.

This is a source-launched internal qualification path, not automatic startup in the shipped HUD executable. Legacy overlays remain active; no suppression or readiness-based fallback is claimed. A renderer health/readiness contract, explicit user opt-in and production-safe integration, public Qt redistribution clearance, and actual gameplay qualification remain required. No stable release or existing user settings are changed.
