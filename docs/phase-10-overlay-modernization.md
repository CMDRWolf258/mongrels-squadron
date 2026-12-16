# Phase 10 — Advanced overlay renderer

## Goal and decision
Preserve HUD/Scout data, local authority, layout settings, voice, and iPad control while upgrading only the overlay presentation. Use a restrained tactical design: blue/black/silver, a high-contrast information hierarchy, no decorative clutter or fabricated spatial guidance. Begin with HTML/CSS/SVG and investigate a Windows WebView2 host; Scout's Command Deck already uses WebView2 but its ordinary window is not proof of overlay compatibility.

Reference: Microsoft CoreWebView2Controller DefaultBackgroundColor documentation (https://learn.microsoft.com/en-us/dotnet/api/microsoft.web.webview2.core.corewebview2controller.defaultbackgroundcolor) and pywebview transparent example (https://pywebview.flowrl.com/examples/transparent). True transparency and host-level input pass-through must be verified on Windows; CSS pointer-events alone is not OS-level click-through. Consider a native WebView2 composition host or Qt/PySide fallback only if the host qualification fails. Avoid adding another manually launched app.

## Design system
- Segoe UI/system sans-serif; numeric tabular figures; 10–11px secondary labels at 100% scale, 14px reading text, 18–26px critical values; test at actual monitor DPI before adopting.
- 4/8/12/16px spacing steps, consistent left and right edges, restrained angular corners, fine cool-blue borders, charcoal translucent surfaces, bright silver values. Amber for actionable caution, green for actual success, muted silver for unavailable observations. No orange as primary branding.
- Prefer informative graphics (mining compass, scan/route progress, actual fuel gauges) over arbitrary animation. Progress arcs must be derived from known values; unknown remains unknown. No fake headings, star geometry or route direction. No pulsing unless a time-limited existing alert requires it; respect reduced motion.
- Long labels wrap; compact vs expanded layouts preserve user position and scale. Critical text stays legible over bright and dark game scenes. Preserve label semantics, verified-versus-estimated distinctions, panel visibility and profile rules.

## Stage A — visual foundation (this PR)
`experiments/overlay-renderer/navigation.html` is a self-contained visual prototype, not a packaged overlay or production endpoint. It runs without external assets, network or credentials; its initial example is explicitly synthetic. A read-only frame can be passed to `window.renderOverlay` with schema 1, connected boolean, currentSystem, navigation and savedNavigation. Use the existing navigation keys (active, completed, destination, nextSystem, remainingTargets, navigationTargetCount, completedTargets, estimatedRemainingJumps, routeType, refuelPending). It hides disconnected route guidance; saved routes are labeled frozen and unverified. Progress requires internally consistent counts. No auto-copy, activation, game commands, location polling or data reporting. The visual arc is progress only, not a compass. This prototype is not connected to a real HUD feed and has no release version bump.

## Stage B — host feasibility (before any migration)
Build a separate development-only native window using WebView2, initially fed only synthetic read-only frames through a bounded local transport. Test per-pixel transparency (including black and alpha edges), click-through/no focus stealing at the HWND level, always-on-top, window position across multiple monitors and DPI, resize, suspend/reconnect, fast exit, game borderless compatibility, and CPU/GPU/memory vs existing Tk Canvas. Test true fullscreen separately; do not promise it. Fail closed to current HUD if unavailable or unresponsive. No injection, hooks into the game, remote HTML, arbitrary script evaluation, additional ports, credentials or writer privileges. Preserve native recovery and current launcher. Decide packaging only after real Windows evidence.

## Stage C — gradual migration
1. Navigation course card and fuel/status cues; preserve exact vs neutron route semantics, no new navigation authority.
2. Mining compass and surface navigation (preserve existing real coordinate and bearing calculations); mining session and exploration/exobiology cards.
3. Ship/target, carrier, Raven logistics, mission/trade/scout boards, alerts. Share data projections, formatting, palette and typography instead of porting duplicate calculations.
4. Retain legacy overlay fallback, opt-in per-panel preview, local settings migration with rollback, iPad controls, single startup entry. Remove old renderer only after parity, visual/performance acceptance and explicit approval.

## Acceptance
Use offline fixtures for missing, stale, zero, partial and verified values; test long labels and multiple viewport sizes; compare renderer output against current HUD projection. Record screenshots at representative DPI with bright/dark backgrounds, actual borderless gameplay, screen positions and input/focus recovery. Automated browser tests prove DOM layout and state rendering only, not in-game transparency or performance. No production change or manual writer handoff is authorized by this document.
