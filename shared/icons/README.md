# Mongrel shared icon foundation

The stable semantic names in manifest.json are independent of renderer and appearance. The SVG sprite contains original local design work, not official Elite Dangerous artwork or copied community artwork. New assets are not automatically included in production builds.

Use the sprite at build time: embed the reviewed symbol definitions in local HTML, then use internal fragment references such as `<svg viewBox="0 0 32 32" aria-hidden="true"><use href="#mongrel-route-director"/></svg>`. For web consumers use a local same-origin sprite after qualification. No runtime external fetch, SVG scripts, embedded external URLs, user-supplied markup, or remote icon selection. Retain visible text labels; icons must not be the only indication of warnings. Use currentColor for state, keeping cyan active, silver standby, amber caution and green verified completion.

## Authentic Elite graphics
Prefer the actual in-game symbol or an accurate vector replica where redistribution and modification are permitted. Each external icon requires a pinned revision, source path, author, underlying IP owner, license/permission text, applicable attribution, whether recoloring is permitted, and approved distribution scope. Project-wide software licenses do not necessarily cover game-derived artwork. See the candidate list in manifest.json. No candidate assets have been imported. Do not extract protected game files, copy EDCoPilot assets or claim Frontier endorsement. If terms remain unclear, use a clearly original local fallback or request permission. The Almanac map marker catalogue is a promising starting point; review its LICENSE and ATTRIBUTIONS.md and Frontier terms before copying any marker.

## Integration
Use the same semantic icon in website, Scout Command Deck, controller and overlays. Keep icon provenance independent of UI state. Replacing a fallback with a reviewed authentic icon must not change action bindings or telemetry. For self-contained overlay HTML, embed the sprite deterministically at host load with no new network access. This initial library is experimental; production clients remain unchanged.
