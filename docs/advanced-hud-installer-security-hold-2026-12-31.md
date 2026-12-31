# Advanced HUD installer security review (2026-12-31)

The owner reported Windows Defender blocking the public Advanced HUD setup
as Trojan:Win32/Bearfoos.A!ml (threat ID 2147731250). Windows recorded removed,
not active, and did not execute. This is a detection to investigate, not
an established false positive or proof of compromise.

The affected GitHub release asset was identified independently by comparing
the owner's reported asset identifier with the official asset redirect:
build 330, tag `mongrel-hud-advanced-80fe6d61caac`,
commit `80fe6d61caac41a1e1d8b71303d0a85767a5baba`.
The independently downloaded installer is 12,817,501 bytes and matches
GitHub's SHA-256 `cd7e36b52a2e7e86b91a53cd7f042dddd298aa37996a60e6a5b152ec30836f6e`.
The artifact was not executed. The prior build/package checks establish
provenance and functional qualification, not malware clearance.

## Containment scope

- The Mongrel Tools website's new Advanced HUD installer and related
  release links are held, including the server redirect and client
  GitHub fallback. Existing Scout downloads are not implicated by the
  reported file; their last-verified fallback is refreshed to build 505.
- A separate outdated website fallback had previously offered build 110
  when the release API was unavailable. The detected asset is build 330,
  so the stale-link issue does not explain the detection.
- No GitHub release assets or historic evidence are deleted. Direct
  GitHub links and installed updaters applying separate packages are
  not disabled by this website hold. Members should pause new Advanced
  HUD installations and updates, and never bypass protection warnings.
- This incident does not authorize an installer rebuild, re-release,
  scanner exclusion, disabling security controls, or an automatic
  change to members' existing installations.

## Investigation and reopening

Trace the exact installer source/build, scan its unchanged published bytes
with current active Defender in an isolated environment where available,
and retain a private comparison record. The owner has chosen not to
submit the binary to Microsoft's developer analysis service. No file
was submitted. A failed or unavailable scan is not a clean scan. A single
non-detection is not a definitive malware analysis.

The first hosted Windows diagnostic stopped because the runner already
had real-time protection inactive. An explicitly labeled on-demand
diagnostic may use an active local Defender engine and fresh signatures
on that ephemeral runner only, with automatic sample submission set to
NeverSend and verified before download or scanning. It does not reproduce
a protected desktop download and can never clear the distribution hold.
No user-machine security preference is changed.

The second diagnostic, [job 164136359391](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/53009768202/job/164136359391),
verified the published SHA-256, signatures dated December 31, and NeverSend.
However, MpCmdRun reported that scanning the file was **skipped**, despite
a zero exit code. This job is inconclusive; it is not a negative scan. The
diagnostic now requires explicit per-target scan completion with no threats
and rejects skipped or ambiguous output. Hosted CI cannot substitute for
a normally protected Windows test environment; do not change exclusions or
security settings to force a result. Manual dispatch only for future tests.

Microsoft references:
- https://www.microsoft.com/en-us/wdsi/threats/malware-encyclopedia-description?name=Trojan%3AWin32%2FBearfoos.A%21ml&threatid=2147731250
- https://www.microsoft.com/en-us/wdsi/filesubmission

Before lifting the hold, document the investigation and determination,
verify the exact intended install/update artifacts with current
security tooling and normal Windows protection enabled, and require
an explicit reviewed release decision. Longer term, investigate
trusted signing, an immutable tested release record, and a security
qualification gate in addition to the existing functional tests.

## Build provenance and distribution interlock

Build 330 was produced by official main-branch [workflow run 52811257799](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52811257799), using Python 3.12.10 and PyInstaller 6.22.3. Both the package and publication jobs completed. The existing publisher review was explicitly unsigned; it did not check for malware.

Without executing the installer or submitting it to a malware-analysis service, the exact published setup was parsed as a PyInstaller archive. All seven first-party entry/module code objects matched the corresponding original Git blobs from the exact release commit when compiled offline using CPython 3.12.16 (bytecode, recursively nested constants and code objects, names, argument/stack/flag fields, line and exception tables matched; embedded filename differences excluded). The modules were advanced_setup, advanced_delta, advanced_install, advanced_runtime_terms, advanced_update, sidecar_install, and studio_layout. All seven source blob hashes matched GitHub. This verifies the frozen first-party code structure, not native bootloader/dependency safety or malware clearance. The 327 comparison found identical executable .text and the same first-party archive members; it is not clearance for build 327.

Existing installed updaters query GitHub independently of the website. Their selection code rejects the newest build when the exact approval line is absent; it does not silently fall back to older builds. The incident-specific release action is limited to GitHub release ID 504351439, exact tag/commit, all five recorded asset sizes and SHA-256 digests. It changes only title and approval/notice text, retains the source offers, leaves assets unchanged, and verifies the result. It must run only on a successful official-main push, after offline regression tests; no file is uploaded or executed. Direct links remain available; any client already holding a download is not remotely changed. Public candidate packaging is temporarily paused while source-only tests remain available; a requested public release fails explicitly. Public release authorization now has a separate fail-closed incident interlock in addition to the old scope/publisher checks; a routine distribution approval cannot clear it.

Before a later candidate can be distributed, use a reviewed trust and security qualification on the exact final setup and full/incremental update payloads: independently examine the bundled dependencies and source provenance, use normal Windows security protection in an isolated environment, require explicit scan completion and fail on detections or skipped/unavailable scans, and compare the tested and distributed digests. Do not rebuild or change packaging merely to avoid a detection, do not bypass antivirus, and do not assume a signed installer is malware-free. Consider a verified Authenticode publisher identity with signing before the final security test; account setup and charges require the owner's separate approval.

The release withdrawal was applied and independently re-read from the GitHub release API after main workflow run 53011894599. Build 330 is titled SECURITY HOLD, its machine-readable distribution marker is held-for-security-review, and all five asset IDs, sizes and hashes are unchanged. No direct links or files were deleted. Clients that have already downloaded or installed the package are not remotely altered.

An additional read-only Linux workflow compares exact setup data against independently downloaded official upstream references (PyPI wheel SHA-256 metadata for PyInstaller, psutil and truststore; official Python embeddable runtime from HTTPS). It also attempts a local ClamAV scan after refreshing official signatures, requiring recent daily definitions, explicit target OK and one scanned file, zero infected files, no skipped/error output. Neither diagnostic submits the executable to an external malware-analysis service, creates a new installer, or executes the existing installer. The comparisons cover a selected subset of native/runtime components; any skipped, differing, stale, or unavailable result remains inconclusive. Even a confirmed local non-detection does not resolve the original Windows Defender download-time detection or lift the release interlock.

### Independent Linux audit: first run (53012603818)

The [upstream comparison job](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/53012603818/job/164145980647) verified all 27 selected code/dependency comparison items: PyInstaller bootloader .text, psutil native extension, seven truststore files and 18 files from the Python embeddable reference (including Python and OpenSSL DLLs). Four other PE sections also matched; .rdata differed, and 49 other native members were not covered by those upstream references. The Python download was HTTPS-verified but not separately signature-verified. This is partial provenance evidence, not a clean antivirus verdict.

The [first ClamAV job](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/53012603818/job/164145980685) installed the distro scanner, but freshclam could not open/parse its custom configuration. It stopped before the installer download and scanned nothing. Retry once using the distro-provided configuration and standard database path, verify the official CDN and current signatures, and stop if those prerequisites remain unavailable. Do not weaken TLS, use untrusted mirrors, or repeatedly retry rate-limited services.


## Original build artifact provenance follow-up

The original build's [Actions run 52811257799](https://github.com/CMDRWolf258/mongrels-squadron/actions/runs/52811257799) still retained its native qualification inventory and reviewed public staging archive. Both artifact archives were retrieved from GitHub into isolated Linux scratch storage and their SHA-256 digests matched the original GitHub artifact metadata. No installer was executed or submitted to an external malware-analysis service.

- Artifact 18266721336 (qualification inventory): SHA-256 `c83e4da7f5a70b1ecb733ee85c6ab5bb1e9f2987f2a5b3bf314331da48b90b1e`. The exact original installer native inventory is preserved as [advanced-hud-build-330-native-inventory.json](advanced-hud-build-330-native-inventory.json), SHA-256 `b7d889bcd26784d5971b48cd76c37923b9756481df5e0b54b67bd17f545be4b3`. All 68 DLL/PYD members of the exact published setup matched the recorded original native file paths, sizes and SHA-256 digests, with no extra or missing members. This demonstrates build provenance, not independent vendor verification or a malware clearance.
- Artifact 18265982719 (reviewed public staging): SHA-256 `d4d0863ca169b9b97e9c5ce31d1dbf714a9809bcba23fad30055820cb3ec783a`. The three originally staged binary/archive assets (standalone setup, full Windows package and notices) matched their public release digest and size metadata exactly. The published receipt (SHA-256 `b2857f7370fc2a5527dcc889d345be3bec52af6106d4872a29be0c6af116b679`) has identical non-asset fields and the same original asset entries, plus one incremental-update ZIP added at publication. The delta payload has not been independently qualified. The full Windows package contains a versioned updater that is byte-for-byte identical to the flagged standalone setup, supporting the hold on both download and update routes.
- The original inventory is used for an additional, independent, read-only comparison of the 49 native files not previously covered by the Linux upstream-reference checks. A different vendor file version is not evidence of malware; missing or unequal references remain unverified. The comparison does not download or run build 330 on Windows.

The [final security qualification runbook](advanced-hud-final-security-qualification.md) defines the proposed dedicated Windows lab, exact-byte evidence and publisher interlock. The first future return-to-service package must be full-package-only; no incremental asset may be generated after review. The immutable two-stage packaging/signing/review/publish handoff still needs to be wired. No signing approval, genuine malware-scan evidence, or owner release authorization has been created. The existing publication hold remains in force.
