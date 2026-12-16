# Single-launch Mongrel session

This initial Windows launcher starts the existing Scout and stable HUD executables, not an additional resident service. It uses Windows PowerShell (no Python) and requires the trusted, already-installed HUD executable path. Scout defaults to the existing standalone installation directory.

After the explicit EDMC-to-Scout handoff has been completed, test the launch plan:

```powershell
& .\scripts\Start-Mongrel.ps1 -HudExe 'C:\Path\To\MongrelHUD.exe' -PlanOnly
```

Remove `-PlanOnly` to launch. Use your actual HUD path. An alternate trusted installed Scout path may be supplied with `-ScoutExe`. The script does not change Windows startup, existing batch files, install locations, settings, credentials, writer state or release channels. It does not stop EDMC, activate reporting, or claim that a running process is a functioning data provider. It refuses recognized EDMC processes, unknown executable instances and unverified owners of ports 43857 (Scout bridge) or 43858 (HUD/iPad controller). Exact-path running processes are reused. Scout starts first; HUD can connect after Scout qualifies its fresh journal and remembered/explicit HUD connection. A failed second launch leaves the first application running for inspection. No blind process termination or automatic retries.

The Windows tests cover synthetic process/port conflicts and actual process/listener enumeration without launching applications. This is a launch coordinator, not a replacement for application-owned singleton, writer handoff or update recovery; unrelated applications can still race the checks. It must not be used to infer exclusive reporting ownership. The user's existing batch file and installed applications remain unchanged. The eventual desktop integration may embed the same launch policy in Scout after practical qualification, rather than require a separate script.

## Command Deck integration

In a packaged Scout build, Connections → Launch / reuse stable HUD opens a native executable picker and confirmation. Choose the trusted installed MongrelHUD.exe, not the advanced candidate. The existing launcher runs in HUD-only mode, requiring the requesting Scout PID and exact executable path. It shares the existing per-user mutex and rechecks process/port ownership before launch. It does not launch another Scout. An advanced HUD candidate is also a recognized blocker. No renderer-supplied path, automatic launch, automatic connection, writer activation, process termination, or persistence of the selected path. The status card reports a launch request result, not liveness or telemetry. Use the separate HUD data connection action to connect or disconnect. If Windows blocks inspection or launch, use the existing manual launcher with -PlanOnly for detailed diagnosis. A timeout leaves launch outcome uncertain: inspect running applications before retrying. Source builds keep this control unavailable. The packaged launcher resource and synthetic process checks are qualified automatically; actual PC launch, reuse, focus and shutdown remain manual qualification.
