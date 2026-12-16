# Mongrel Overlay Lab (development only)

This isolated experiment uses the same pinned pywebview dependency as the Scout Command Deck, not a new production dependency. It opens a frameless Windows WebView2 window with requested transparency, topmost and nonfocusable settings and five synthetic navigation states. It closes automatically. No live HUD connection, API exposure, clipboard actions, game input, route activation, credentials, or website polling.

On a development Windows machine with WebView2 installed:

```powershell
python -m pip install -r standalone/scout/requirements-command-deck-preview.txt
python experiments/overlay-renderer/host.py --seconds 25
```

The normal preview is time-limited to 5–60 seconds and has an independent hard timeout. For automated evidence use `--self-test overlay-report.json`. This checks real renderer state, viewport fit, transparent CSS background and observes native window style flags. Style flags alone do not demonstrate click-through, focus retention or per-pixel transparency on the desktop. The report explicitly leaves those and game compatibility unverified. This does not install or start anything on a user's PC automatically.

Manual qualification: compare bright and dark backgrounds, transparent margins and alpha edges, click through to an expendable window, verify keyboard focus stays in that window, inspect borderless gameplay and mixed-DPI monitors, and compare CPU/GPU/RAM to the native HUD. Do not run over gameplay until input pass-through has been verified. No production integration until recovery, lifecycle and performance gates are met. If pywebview cannot meet them, evaluate a dedicated native WebView2 composition host before selecting a heavier framework.

## Native input experiment

`python experiments/overlay-renderer/host.py --native-probe --self-test overlay-native-report.json` requests hidden startup, applies layered/transparent/noactivate flags only to the lab-owned HWND, and shows it with SetWindowPos(NOACTIVATE). It records foreground equality and WindowFromPoint observations at two panel points without moving the pointer, clicking, activating another window or injecting input. The constant-alpha setting (255) is deliberately an input-routing experiment, not a per-pixel transparency solution. A negative result is recorded separately from the baseline render test. Native input routing, actual focus retention, and transparent graphics still require a controlled desktop witness and visual comparison. Do not use the experimental flag over gameplay.

## Source-only HUD navigation preview

Developer qualification only, not the installed updater. On Windows with a repository checkout, existing HUD source requirements and the separate Qt lab requirements installed in the same environment, close the normal HUD first, then run `python experiments/overlay-renderer/launch_hud_preview.py` instead of its usual launcher. Scout may remain running. The existing HUD owns the optional preview child; legacy overlays are not disabled. No new network endpoints. The advanced panel uses a fixed upper-left preview position and only appears for connected observations; EOF or stale feed hides it. Closing HUD stops the child. If the preview cannot start, legacy HUD still runs. Do not use this as a production deployment or assume tested behavior in Elite Dangerous. The installed HUD does not import or bundle Qt. CI runs the preview child with synthetic observations, not the full game.


### Logistics preview

Use `python experiments/overlay-renderer/launch_hud_preview.py --logistics` instead of the normal HUD launcher to select the navigation and colonization instruments. This is an optional developer mode, not an installation step. The logistics panel follows the existing colonization profile, master visibility, continuous/automatic mode, and scan-capture exclusion. It displays only the existing projected Raven cart, with no additional queries or writes. A saved offline cart is explicitly unverified; an expired or closed frame stream hides the panel. The fixed development layout requires a primary screen with at least 980×650 logical pixels of available space. The panel fits as many ordered rows and projects as possible, explicitly counts omissions and preserves the complete source totals. Use the legacy HUD or controller to inspect the full manifest; selectable paging, configurable placement and physical game qualification are still outstanding. The preview and legacy panels may coexist during development testing.

## Shared cockpit appearance (development foundation)

All nine template families contain a generated block from `shared-style.css`. Update the canonical source, run `python scripts/sync-overlay-style.py --write`, and verify with `python scripts/test-overlay-appearance.py`. The three reviewed paint-only presets are standard (default), glass (reduced panel opacity) and contrast (stronger contrast for bright backgrounds); all preserve safety-state colors. Motion may follow the OS or be explicitly disabled. The allowlisted `appearance_html` helper only changes two root attributes; arbitrary HTML/CSS, remote assets and persistent settings are not accepted. Browser qualification compares actual computed backgrounds and unchanged panel geometry. These are development presets, not yet an interactive Overlay Studio, automatic monitor detection, custom placement or installed HUD settings. Actual game readability, focus, DPI and resource qualification remain open.

## Interactive Overlay Studio (source development only)

With the existing Qt lab requirements installed, run `python experiments/overlay-renderer/overlay_studio.py`. The editor uses the actual local HTML instrument templates with synthetic fixtures, a monitor layout diagram, independent profile/instrument visibility and normalized placement/size, zoom, appearance and motion controls. Save explicitly to the separate `%LOCALAPPDATA%/MongrelOverlayLab/studio-layout.json` development file (or use `--layout PATH`). Revert discards the draft, and reset affects only the selected profile/instrument. A missing monitor resolves to the primary display without changing the stored preference. Invalid configuration fails closed on load. This editor does not launch, connect to or modify the installed HUD/Scout, even when the future renderer enable checkbox is selected. Native layout application, drag editing, live telemetry, full instrument fit and production qualification remain separate work. The Windows regression exercises actual UI and WebEngine rendering against a temporary layout and synthetic monitor rectangles; it does not test physical mixed-DPI displays.
