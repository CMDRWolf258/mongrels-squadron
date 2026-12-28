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

## Stage 2 checkpoint A — focused Member Portal and Logistics

The private dashboard defaults to Overview with Daily Orders, reward ledger, operational tool dock, actual Frontier account status, and squad activity. The other four views are Logistics, Personal (including existing quick links), Connections (including existing verified activity and account context), and Officer Tools. The existing officer/site-admin authorization checks still decide role visibility. A denied officer deep link returns to Overview with a clear notice.

Logistics is one mounted workspace with five views: Job Boards, Wing Mining, Mixed Cargo, Carrier Staging, Crew. Shared cargo capacity and workflow links remain accessible above every pane. Explicit imports/crew handoffs reveal the relevant destination; they do not trigger new reads, create new plans, or change custody. Existing filters, confirmation rules, lazy construction/Scout reads, cross-tab capacity invalidation and lookup popups are unchanged. Every planner DOM/form stays mounted while inactive (not keyboard-focusable or visually rendered). The in-document "Return to…" shortcut is intentionally not a persistent saved-draft promise. Reload/close still loses unsaved plans.

The presentation router is separate from the feed/controller logic. Existing deep links, browser back/forward, the one-shot Scout setup return parameter, global finder and same-page Portal shortcut are retained. Page-specific header navigation is sticky with measured scroll offsets. New status is explicitly Elite account connectivity, never an inference about live Scout Link telemetry. No new storage, polling, API, authorization, reward, or planner calculation logic.

Verification: local static HTML/JS checks and existing pure planner comparisons, full site smoke, actual desktop/mobile Member Portal regression with focused workspace interactions, exact route/role checks and default overview geometry versus previous stacked layout; browser previews for hauling, software and Wolf BGS. Require all exact candidate checks before merge. This is only the first primary-operational-page checkpoint; the separate Trader's Outpost, Mission Control, Carrier Operations and Wolf BGS page redesigns remain outside this change.

## Stage 2 checkpoint B — Trader's Outpost

The Outpost defaults to a concise overview of posted-route metrics and task-based links. Commodity Search, Trade Loops, Route Board (squad/member anchors), Construction, Community Goals and Trade Operations Control are focused same-document workspaces. Existing authorization/data controllers retain their original hidden flags and editor lifetimes. Protected links appear only when those controllers reveal their corresponding section; an unavailable deep link displays a clear access/loading notice and resolves when its existing loader succeeds. Direct commodity/loop/CG/control/construction routes, dynamic trade/CG/watch IDs, profile member filters, saved-watch preparation, prepared wing/operation searches, history and same-page global navigation remain supported.

Essential search criteria are first; advanced filters have a persistent plain-text summary of their selected values even while closed. No query is changed by presentation navigation. Market matches and compatible sourcing/route proposals have dedicated jump links only when available. Results prioritize price, supply/demand, travel and pad information, while freshness, stock, provenance, stale ownership and CG/loop warnings remain visible. The existing sourcing planner, integrated comparison, staging handoff, watch editor, trade posting, Frontier verification and role gates remain mounted. The existing cache-refresh behavior still applies on tab return/build changes; no new persistence, polling, route calculation, submission, API request or permission system is introduced.

Qualification adds actual browser workflows on desktop and phone, including explicit market and loop searches against synthetic fixtures, filters, result pagination, retained proposals, role/access, deep links and saved-watch handoffs; compares the default overview against the preceding layout at four widths. Existing Member Portal sourcing, prepared searches, logistics regressions and full site smoke remain required. Mission Control, Carrier Operations and Wolf BGS Control are separate primary-page checkpoints.
