# Flight Deck activity access

Owner requested practical incremental improvement of control access and
discoverability. Preserve the five workspace tabs, six manually selected
profiles, controller pairing, installed configurations and overlay authority.

The existing Combat and Exploration section shortcuts now sit immediately
below the confirmed profile selector. Navigation, Surface Mining and On Foot
have equivalent links to existing task cards, and AX uses its existing Combat
dashboard with the AX-specific target label. Each link scrolls and focuses the
existing card. The shortcuts follow the confirmed selection, including a failed
profile request or an AX-to-Combat switch. They never select a profile, activate
navigation, send a game input, or change an overlay.

Overlay Options and any accepted active Pickup Itinerary remain above the
active dashboard. Personal Bookmarks, Squad Bookmarks and Surface Navigation
are still available on every profile. Their existing disclosures now follow
the active dashboard, with direct common-tool shortcuts near the top. Clicking
one opens and focuses that disclosure using the established toggle behavior.
No automatic opening, new network request, duplicate controls, storage change,
or replacement of notes/forms. Opening a bookmark tool can still initiate its
existing authorized read. Active profile selection and all open/edited state
remain independent.

The added targets have keyboard focus and at least 44px touch targets.
Qualification checks the actual shipped JavaScript and paired Chromium
Controller at 390, 768 and 1024px, preserving existing profile/card order,
scope, notes, failed profile selection and overlay preferences. No physical
iPad or in-game acceptance is implied by the fixtures.
