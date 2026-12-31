# Private unsigned Advanced HUD setup staging

The owner elected to defer code signing and proceed with restricted security
testing. The incident hold stays in force and no public-release requirement has
been lowered. The build-only Windows check already compiled the corrected setup
with seven matching first-party modules and 68 matching native members; its
temporary executable was discarded. That was static evidence, not a Defender
verdict. The next lane retains one measured **unsigned setup only**, not the
full HUD/renderer release, and must not be used to install or distribute it.

## One-time private repository setup

Use an owner-controlled private repository named
`CMDRWolf258/mongrels-release-staging`. Do not reuse an unrelated repository
or change the visibility of the public project. Do not invite collaborators,
grant new access, or make the repository public while any test artifact exists.
The private repo should have a main branch and no release publisher.
GitHub's connector cannot create the repository; an authenticated owner must
create it. Verify its private visibility and owner before installing the
single template from `.github/private-staging/advanced-hud-private-setup.yml`
as `.github/workflows/advanced-hud-private-setup.yml` in that private repo.
The public copy lives outside the active workflows directory intentionally.

The workflow is manual dispatch only. GitHub private-repository compute and
artifact retention consume the account's included usage; any overage may be
billable. Confirm sufficient included quota or an approved budget before
dispatch. Use the exact current official main source commit after source tests
pass, and explicitly select restricted review only. There is no public
workflow dispatch, no new account, and no paid signing service in this lane.

## What one run does

- verifies the private repository identity against the GitHub API and checks
  that its exact public source checkout is current official main, not held
  build 330; refuses fork, public, wrong-repo, PR and non-main execution;
- verifies the existing hosted runner's no-sample-submission preference
  without changing its security settings; this is a compilation environment,
  not equivalent to a protected consumer Windows machine;
- uses the same x64 Python 3.12.10, exact pinned wheels and supported freezer
  flags as the public build-only check;
- compares the frozen seven first-party modules, upstream bootloader code and
  all 68 native members; any mismatch stops the artifact upload;
- observes NotSigned via Windows Authenticode inspection without executing
  the setup, copies the exact bytes once to a fresh private runner folder, and
  records a restricted-review receipt with the source commit, separate private
  workflow commit, run ID, attempt, size, digest and native inventory;
- checks the actual private repo identity and exact bytes again before retaining
  the two-file artifact, uploads with no overwrite, and records the immutable
  artifact ID and ZIP digest; retention is three days. No zip or exe is
  placed in the public repo, release storage or public logs.

The public build-only workflow reuses the same freeze/audit functions but never
uses this retention path. Its output remains ephemeral.

## Scope and subsequent testing

The retained file is only a **restricted unsigned setup diagnostic**. Never run
it on a daily computer, disclose it to squad members, use it as a malware scan
result, or submit it to a malware-analysis service without owner approval.
Do not change Defender settings or bypass any detection. Review the artifact
identity and the exact setup digest before any later scan. A protected,
non-executing download/scan needs an authorized isolated Windows environment
with the owner's sample-submission preference respected. The ordinary protected
download, exact-byte scans, and runtime tests are still pending. If protection
blocks the file, stop and investigate rather than attempting to make the
detection disappear by changing the packaging. A clean static match is not
malware clearance, and an unsigned diagnostic is not a final release candidate.

No valid public release receipt or build sequence is produced by this lane.
Do not feed its unsigned setup receipt into the public release publisher or
the independent exact-byte security gate. The separate incident hold remains
unchanged. The owner's subsequent decision to defer paid signing for future
fully qualified releases does not make this diagnostic a release candidate;
authorization to test an unsigned file is not authorization to distribute it.

## First private run: signature inspection follow-up

The first restricted run (53026503862) built the setup and matched all seven
first-party code objects and 68 native members. It stopped before retention
because the nested Windows PowerShell 5.1 process could not load its
Microsoft.PowerShell.Security module. This was a tooling error, not a Defender
detection or an observed signature status. No artifact was uploaded.

The read-only Authenticode check now uses the hosted runner's PowerShell 7
installation, explicitly loads the Security module, requires a single exact
NotSigned result, and fails on any tool error or other status. The public
build-only check exercises the same operation on its discarded executable
before another private retention attempt. This corrects the inspection tool;
it does not change the installer format, protection settings, or the
publication hold.
