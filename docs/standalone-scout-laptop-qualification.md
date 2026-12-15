# Standalone Scout — first Windows laptop qualification

Status: development/read-only. Do not retire EDMC or change its Scout token yet.
No game session is required to test installation, preferences and existing journals.
Gameplay comparisons require Elite Dangerous on the laptop and normal EDMC Scout running.

## 1. Install

Download the standalone Scout development prerelease ZIP from the repository's Releases page. Verify its published SHA-256, extract the entire archive, and double-click MongrelScoutSetup.exe. Follow the installation prompt, then choose Launch. Python is bundled; no separate Python, checkout or PowerShell is required. Exit any previous standalone Scout first (including its tray icon). This unsigned development build is read-only; do not bypass Windows security protections. Existing EDMC and HUD remain unchanged.

## 2. First pass (no changes to squadron reporting)

- Check commander, ship, system, cargo and journal folder.
- Use Diagnostics and record version, reader state and poll age.
- Test close/reopen, tray and restart. Relaunch explicitly with
  --dev-bridge after restart; normal startup does not retain this flag.
- Open Development Surveyor and Activity reporting preview. Confirm
  historical-only labels and no reporting. Check familiar journal data.
- With normal EDMC running, use Compare with EDMC Scout, then Compare now.
  The desktop dialog already knows the local endpoint and read token.
  Compare system, ship and cargo. If snapshot timestamps differ (EDMC can
  update from Status.json while standalone uses journal time), inspect both
  values and the per-field evidence rather than treating Unknown as a mismatch.
  Scoped matching arrival journal times and independently aligned cargo
  timestamps can establish historical agreement without global time alignment.
  Do not send tokens in chat.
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
normal EDMC/HUD gameplay. Existing settings are independent. For a standalone upgrade failure, exit standalone Scout and reinstall the previously downloaded trusted development ZIP using its Setup. Rollback needs a previous local executable. Do not remove or revoke
production credentials. No standalone production reporting or ownership
transfer is authorized by this checklist.

## Later migration blockers

Actual live delivery storage and controlled activation, mission sync,
Raven reporting, source HUD compatibility, live galaxy confirmation,
trusted remote distribution/updater, and explicit EDMC handoff/rollback
remain required before retiring EDMC. Initial laptop qualification is
intended to guide those remaining changes, not certify migration readiness.
