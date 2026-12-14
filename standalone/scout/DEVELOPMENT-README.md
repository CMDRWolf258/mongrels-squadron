# Mongrel Scout — standalone development build

Version 0.1.0-dev.1. This is an experimental read-only Windows application, not the production EDMC plugin or a replacement for it.

Keep EDMC Scout running as usual. Extract the entire development archive into a separate folder if one is provided. Start MongrelScout.exe without administrator privileges. Select your Elite Dangerous journal folder if the default is incorrect. All gameplay information is historical and does not verify a running game or live galaxy. Reporting and the production HUD bridge are disabled. The program does not change the EDMC installation or its settings.

Local desktop preferences are stored separately in %LOCALAPPDATA%\MongrelScoutStandaloneDev. Tray and automatic startup are optional. Do not enable automatic startup from a temporary test folder. Exit explicitly before removing the executable, and disable its startup entry if enabled. Restart reopens the visible desktop; successful launch is not a readiness guarantee.

For synthetic, isolated qualification, run MongrelScout.exe --self-test "C:\path\qualification.json" with a writable output path. This does not read actual journals or production settings. The unsigned development executable may trigger Windows reputation warnings; verify its source and SHA-256 against the qualified build before running it. Do not disable security protections.

This build is not distributed through the normal Scout or HUD download channels. The CI workflow uploads an artifact only when the repository is private; public repository runs build and qualify without uploading a binary. Interactive tray, startup, restart, live game, HUD integration, reporting and updater migration are not yet qualified.

Source-only HUD comparison (developer testing, not packaged): exit the normal HUD, start standalone Scout with --dev-bridge, then run `python standalone/scout/hud_dev_launcher.py --enable-development-comparison` from the checkout with normal HUD source dependencies available. The source HUD uses existing production HUD preferences and EDMC services; it adds only a local manual comparison menu and disables its packaged updater. Do not run both HUD instances or add this command to startup. Enter the development endpoint and masked session token from Scout's connection dialog; do not save or share them. No standalone production reporting or overlay substitution. Interactive qualification is still outstanding.

The development bridge launch also offers Development expedition start/end markers in the local desktop. These persist in the separate standalone settings directory; reopen with --dev-bridge to recover them. Only the current/most recent marker is kept. No earnings, exclusions or production expedition controls are enabled. Do not use these markers instead of your normal EDMC expedition controls.

Development expedition candidate estimates now persist separately per marker, with reversible current-system cutoff exclusions. These are incomplete bounded replay estimates, not actual expedition earnings. Continue using EDMC expedition accounting; prior scan inclusion and biological credit accounting are not implemented.

Development expedition estimates also include completed biological species and explicitly selected recent previous scan candidates; completed markers are retained locally when a new expedition starts. Biological estimates are not confirmed sales and prior scan candidates are not proof of unsold data. Use the local Completed expedition history dialog; only matching commander/folder records appear.

In development bridge mode, open Development Surveyor for a dedicated four-tab historical exploration window. The source-only HUD offers the same window from its Development Surveyor menu. Refresh manually; the panel reads standalone Scout even when EDMC is disconnected. No live overlay substitution, iPad endpoint or remote expedition actions are enabled. Continue normal production controls for actual expedition accounting.

Source-only HUD: use Enable Development iPad Surveyor in the PC menu to explicitly share bounded historical read-only observations with paired devices on the trusted LAN (existing HTTP controller, not encrypted transport). Enter Scout loopback URL and token on PC only; open Development Surveyor at bottom of the main paired controller page, refresh manually. Disable from PC menu or close HUD to clear connection. Browser samples expire after 15 seconds. Production overlays and expedition controls remain unchanged.
