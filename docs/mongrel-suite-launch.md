# Single-launch Mongrel session

This initial Windows launcher starts the existing Scout and stable HUD executables, not an additional resident service. It uses Windows PowerShell (no Python) and requires the trusted, already-installed HUD executable path. Scout defaults to the existing standalone installation directory.

After the explicit EDMC-to-Scout handoff has been completed, test the launch plan:

```powershell
& .\scripts\Start-Mongrel.ps1 -HudExe 'C:\Path\To\MongrelHUD.exe' -PlanOnly
```

Remove `-PlanOnly` to launch. Use your actual HUD path. An alternate trusted installed Scout path may be supplied with `-ScoutExe`. The script does not change Windows startup, existing batch files, install locations, settings, credentials, writer state or release channels. It does not stop EDMC, activate reporting, or claim that a running process is a functioning data provider. It refuses recognized EDMC processes, unknown executable instances and unverified owners of ports 43857 (Scout bridge) or 43858 (HUD/iPad controller). Exact-path running processes are reused. Scout starts first; HUD can connect after Scout qualifies its fresh journal and remembered/explicit HUD connection. A failed second launch leaves the first application running for inspection. No blind process termination or automatic retries.

The Windows tests cover synthetic process/port conflicts and actual process/listener enumeration without launching applications. This is a launch coordinator, not a replacement for application-owned singleton, writer handoff or update recovery; unrelated applications can still race the checks. It must not be used to infer exclusive reporting ownership. The user's existing batch file and installed applications remain unchanged. The eventual desktop integration may embed the same launch policy in Scout after practical qualification, rather than require a separate script.
