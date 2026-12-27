# HUD Controller flight deck — 2026-12-27

First bounded Controller/MFD usability pass. The user wants a purpose-built spacecraft cockpit, not an administration dashboard, while retaining useful task density. No new game/telemetry features.

## Changes

- The five existing workspace buttons remain one-tap controls, in pilot-task order: Flight Deck (existing mission profiles), Ship Controls (existing mapped commands), Data Display, Carrier Comms, Logs & Health (existing local intelligence, commander records and diagnostics). Active workspace and confirmed profile have programmatic pressed state and a distinct cyan accent. No new tab or duplicate control.
- The six existing profiles remain independent and use the same mutation endpoints and layout authority. Reduced top navigation, profile, and Overlay Options spacing; compact drawer remains before the relevant mission workspace and is still accessible from AX/on-foot cards. All controls retain at least 44px touch targets in the reviewed layout. Confirmed selection is communicated by the active instrument (plus assistive announcement); a pending or failed profile switch is now visible next to the profile buttons even when Overlay Options is closed. The same queue, error handling and state authority remain in use.
- The connection control shows normal, retained/disconnected, event synchronization/history attention and display fault states. Full previously shown sanitized technical details are accessible in Connection health, via one tap on the header control or Logs & Health. Missing events remain explicitly marked as incomplete; no claim of automatic reconstruction. The shortcut opens the existing health card and focuses its summary. Normal status text unchanged and stable under identical refreshes. No change to Scout reporting, live scope, mining selections, actual overlay rendering, storage, routes, clipboard or network behavior.
- This is a small shared console shell refinement, not a redesign of all mission cards. Data Display's internal MFD arrangement is the next bounded pass.

## Verification

Local actual controller JS smoke (ordered concurrent actions, independent profile/legacy assignments, receipt and retained states, profile failure without layout change), HUD refinement/controller model, mining browser controller, shared presentation and Python syntax checks. New paired browser regression checks top-bar names/order/accessibility, profile failure outside a closed drawer, one-tap connection diagnosis/focus, recovery, all six profile states and touch/containment at 390/768/1024. Official Windows and actual Chromium qualification remain mandatory; no public packages or in-game acceptance implied.
