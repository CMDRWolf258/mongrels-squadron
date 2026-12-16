# Studio-managed renderer preview

Development-only source launch, not a shipped application or migration of installed settings.

Use `python experiments/overlay-renderer/launch_studio_preview.py --layout PATH --mode alerts` instead of the normal HUD (never alongside a second HUD). Requires Windows, the existing HUD source dependencies and Qt lab requirements. Available modes: surface, combat, carrier, logistics, inventory, operations, intel, local_intel, alerts.

The supervisor reads the saved Studio layout and active HUD profile, and replaces only the preview child when visible instrument settings in that mode/profile change. The main HUD and Scout continue running. It freezes a validated copy for each generation, closes the previous child before starting another, and removes the temporary copy afterward. Disabled, empty, invalid or master-hidden layouts run no child. Unrelated profile/instrument changes do not trigger restarts.

The existing renderer evidence gates and maximum of three simultaneous windows still apply. Switching profiles is automatic within the selected mode; arbitrary mixed-mode combinations and larger resource budgets are not yet implemented. Preview replacement may briefly hide overlays. Unexpected child exit (including monitor topology changes) is contained without repeated automatic restart; a relevant saved layout change or master-hide/show permits a new attempt. The monitor fallback on the next launch is retained.

Automated qualification includes a deterministic lifecycle regression and the existing Windows native preview tests. Real game focus, transparency, mixed-DPI monitor identity, performance and production packaging remain open. No new network calls or game actions.
