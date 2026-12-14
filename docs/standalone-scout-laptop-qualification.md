# Standalone Scout — first Windows laptop qualification

Status: development/read-only. Do not retire EDMC or change its Scout token yet.
No game session is required to test installation, preferences and existing journals.
Gameplay comparisons require Elite Dangerous on the laptop and normal EDMC Scout running.

## 1. Install

Use a trusted merged checkout of CMDRWolf258/mongrels-squadron. Python 3.12
and the Windows Python launcher must be installed. No administrator privileges
are required. Exit any existing standalone Scout (including its tray icon).

From PowerShell at the repository root:

```powershell
py -3.12 --version
& .\standalone\scout\Build-And-Install.ps1
& "$env:LOCALAPPDATA\MongrelScoutStandaloneDevApp\MongrelScout.exe" --dev-bridge --show-window
```

If the local script execution policy blocks the script, stop and use the
normal trusted local script policy. Do not disable security software.
The development build is unsigned, self-tested before installation, and
not publicly distributed. The source build may need an internet connection
for pinned Python packages. Do not replace EDMC or HUD files.

## 2. First pass (no changes to squadron reporting)

- Check commander, ship, system, cargo and journal folder.
- Use Diagnostics and record version, reader state and poll age.
- Test close/reopen, tray and restart. Relaunch explicitly with
  --dev-bridge after restart; normal startup does not retain this flag.
- Open Development Surveyor and Activity reporting preview. Confirm
  historical-only labels and no reporting. Check familiar journal data.
- With normal EDMC running, use Compare with EDMC Scout. Enter the
  loopback endpoint and masked read token from Development bridge connection.
  Compare commander, system, ship and cargo. Do not send tokens in chat.
- Website identity is optional on the first pass: use a separately issued
  owner-bound development token only. Do not copy the EDMC token or revoke
  it. Check identity and manually refresh squadron data if configured.

## 3. First gameplay pass

Perform ordinary gameplay on a convenient existing route: one system jump,
dock, purchase/sale, or mission as available. Refresh the comparison and
report preview after the relevant event. Keep EDMC as the sole production
reporter. No need to perform all activity categories in one sitting.

Record the expected value, observed standalone value, and any disagreement.
Note whether a value is unavailable, stale, provisional, or incorrect.
For trade, avoid interpreting a local candidate as an awarded contribution.

## 4. Return results

Report which steps passed, which failed, and screenshots of relevant errors
or the redacted Diagnostics window. Do not share tokens, raw journals,
private URLs, or credentials. The full HUD development substitution is
source-only and is not needed for this first pass.

## 5. Stop conditions and rollback

If the app fails or consumes excessive resources, exit it and continue
normal EDMC/HUD gameplay. Existing settings are independent. To revert
an installed standalone upgrade, exit Scout and run:

```powershell
py -3.12 standalone/scout/local_install.py --rollback
```

Rollback needs a previous local executable. Do not remove or revoke
production credentials. No standalone production reporting or ownership
transfer is authorized by this checklist.

## Later migration blockers

Actual live delivery storage and controlled activation, mission sync,
Raven reporting, source HUD compatibility, live galaxy confirmation,
trusted remote distribution/updater, and explicit EDMC handoff/rollback
remain required before retiring EDMC. Initial laptop qualification is
intended to guide those remaining changes, not certify migration readiness.
