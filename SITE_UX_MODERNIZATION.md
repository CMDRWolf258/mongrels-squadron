# Website UX modernization — Stage 1

## Goal and boundaries

Make a growing squadron portal navigable by intent, without redesigning the underlying BGS, logistics, Scout, reward, or access systems. Stage 1 is the shared navigation, visual foundation, and a small homepage pilot. Subsequent workspaces are deliberately outside this change.

## Architecture

- `js/site.js` is the single shared, curated destination registry. Each entry carries a human-readable title, stable relative route, area, short purpose, search aliases, and discovery audience. Menus, account links, and quick finder use that registry. Search is deterministic and entirely in-memory. No content indexing, API search, telemetry, cookies, saved preferences, new polling, or storage.
- The public navigation remains Start Here, Activities, Command, Resources, Community, Join Us. Activities has an actual overview link. Account and Member Portal are separate affordances. Site Admin, Officer, Member, no-access, unavailable-session, and guest discovery levels are distinguished using the existing session response. This is UI discovery, not authorization: private APIs and pages retain their existing checks. The generic Member Portal and Daily Orders gates remain discoverable by visitors.
- Header finder opens with its labeled button or Ctrl/Cmd+K; real links support native keyboard navigation, arrow navigation, Enter, Escape, focus return, and reduced-motion. It has a bounded list of at most 12 destinations, unique by URL. Run search locally; input is not transmitted or persisted.
- Nested paths and hashes are relative to the existing brand root. Member Portal planners retain their pre-existing deep-link handler, drafts, and workflow IDs. Newly added trading anchors wait for the existing loader to reveal the requested section; the observer never changes permissions or hidden flags. No new automatic trade search.
- Header layout: primary nav at 1061px and above; compact menu below. An expanded compact group has a visible "All categories" back control. At small widths the portal/login text stays visible in shortened form, with full accessible names; account identity is in its own panel.
- `css/command-ui.css` provides opt-in palette, card types, metric/alert/progress primitives, semantic status colors, typography, and responsive sizing. Existing tools don't inherit a wholesale style reset. Feature cards use visual emphasis; tool cards are compact; data and status should be expressed by value, text, and controls, not image decoration. Use cyan for primary action, green only for confirmed success, amber for attention, red for critical. Never imply verification through color alone. The homepage destination directory is the pilot. Authentic gallery imagery remains.

## Design and acceptance

Treat the public homepage as an orientation surface and signed-in Member Portal as an operational start point. Every frequently used tool should be reachable by direct route or finder; preserve working hashes and role gates. Long operational workspaces should get focused internal section navigation in Stage 2 rather than indiscriminately collapsing content or unmounting existing planners.

The existing member portal Chromium suite now checks the actual public homepage and authenticated header at 320, 390, 820, 1061, 1366 and 2560 widths; guest, no-access, member, officer and admin discovery; keyboard, mobile back, no finder API reads, exact route/anchor validity, and direct/same-document planner navigation. Existing site smoke and portal scenarios remain required. Fixture checks are not production member acceptance.

## Next bounded stages

2. Primary operational pages: concise member dashboard and focused logistics workspace; Trader's Outpost, Mission Control, carrier operations and Wolf BGS Control. Keep actual forms, access, draft retention, data provenance and confirmation gates. Test actual work sequences before reorganizing a second page.
3. Site-wide consistency: remaining public pages and guides, accessibility, responsive navigation, permission and regression audit. Add favorites/recent work only if justified separately; they are not Stage 1 requirements.
