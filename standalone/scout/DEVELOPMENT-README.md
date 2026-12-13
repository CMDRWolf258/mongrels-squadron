# Mongrel Scout — standalone development build

Version 0.1.0-dev.1. This is an experimental read-only Windows application, not the production EDMC plugin or a replacement for it.

Keep EDMC Scout running as usual. Extract the entire development archive into a separate folder if one is provided. Start MongrelScout.exe without administrator privileges. Select your Elite Dangerous journal folder if the default is incorrect. All gameplay information is historical and does not verify a running game or live galaxy. Reporting and the production HUD bridge are disabled. The program does not change the EDMC installation or its settings.

Local desktop preferences are stored separately in %LOCALAPPDATA%\MongrelScoutStandaloneDev. Tray and automatic startup are optional. Do not enable automatic startup from a temporary test folder. Exit explicitly before removing the executable, and disable its startup entry if enabled. Restart reopens the visible desktop; successful launch is not a readiness guarantee.

For synthetic, isolated qualification, run MongrelScout.exe --self-test "C:\path\qualification.json" with a writable output path. This does not read actual journals or production settings. The unsigned development executable may trigger Windows reputation warnings; verify its source and SHA-256 against the qualified build before running it. Do not disable security protections.

This build is not distributed through the normal Scout or HUD download channels. The CI workflow uploads an artifact only when the repository is private; public repository runs build and qualify without uploading a binary. Interactive tray, startup, restart, live game, HUD integration, reporting and updater migration are not yet qualified.
