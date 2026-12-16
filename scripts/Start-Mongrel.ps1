# Launch existing standalone Scout and stable HUD; no install, reporting or takeover.
[CmdletBinding()]
param(
    [string]$ScoutExe = (Join-Path $env:LOCALAPPDATA 'MongrelScoutStandaloneDevApp\MongrelScout.exe'),
    [Parameter(Mandatory=$true)][string]$HudExe,
    [switch]$PlanOnly,
    [switch]$HudOnly,
    [int]$ScoutPid = 0
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Resolve-App([string]$Path, [string]$Name) {
    $item = Get-Item -LiteralPath $Path -ErrorAction Stop
    if ($item.PSIsContainer -or $item.Name -ine $Name) {
        throw "Select the existing $Name executable."
    }
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "Linked executable paths are not supported."
    }
    return $item.FullName
}

function Get-SuiteObservation {
    # Query all listeners: absence of a particular port is normal, not an error.
    $processes = @(Get-CimInstance Win32_Process -ErrorAction Stop | ForEach-Object {
        [pscustomobject]@{ Id=[int]$_.ProcessId; Name=[string]$_.Name; Path=[string]$_.ExecutablePath }
    })
    $listeners = @(Get-NetTCPConnection -State Listen -ErrorAction Stop |
        Where-Object { $_.LocalPort -in 43857,43858 } |
        ForEach-Object { [pscustomobject]@{ Port=[int]$_.LocalPort; Id=[int]$_.OwningProcess } })
    return [pscustomobject]@{ Processes=$processes; Listeners=$listeners }
}

function Get-SuitePlan([string]$Scout,[string]$Hud,$Observation,[int]$RequiredScoutPid=0) {
    if ($RequiredScoutPid -gt 0 -and -not @($Observation.Processes | Where-Object {
        $_.Id -eq $RequiredScoutPid -and $_.Name -ieq 'MongrelScout.exe' -and $_.Path -ieq $Scout
    }).Count) { throw 'The requesting Scout is no longer verified. No application will be started.' }
    if (@($Observation.Processes | Where-Object { $_.Name -ieq 'MongrelHUDCandidate.exe' }).Count) {
        throw 'An advanced HUD candidate is running. Exit it before launching stable HUD.'
    }
    $apps = @(
        [pscustomobject]@{ Name='MongrelScout.exe'; Path=$Scout; Port=43857 },
        [pscustomobject]@{ Name='MongrelHUD.exe'; Path=$Hud; Port=43858 }
    )
    # A recognized EDMC process is a blocker for standalone launch. This is
    # not proof of exclusive reporting ownership when no EDMC process is seen.
    if (@($Observation.Processes | Where-Object {
        $_.Name -match '^(EDMarketConnector|EDMC)(\.exe)?$'
    }).Count) { throw 'EDMC is running. Complete your manual handoff first; no processes were stopped.' }
    $result = @()
    foreach ($app in $apps) {
        $named = @($Observation.Processes | Where-Object { $_.Name -ieq $app.Name })
        if (@($named | Where-Object { -not $_.Path -or $_.Path -ine $app.Path }).Count) {
            throw "Another or unverified $($app.Name) process is running. Resolve the conflict manually."
        }
        $ids = @($named | ForEach-Object { $_.Id })
        if (@($Observation.Listeners | Where-Object {
            $_.Port -eq $app.Port -and $_.Id -notin $ids
        }).Count) { throw "Port $($app.Port) has an unverified owner. No process will be displaced." }
        $result += [pscustomobject]@{ Name=$app.Name; Path=$app.Path; Port=$app.Port;
            Action=$(if ($named.Count) { 'reuse' } else { 'launch' }) }
    }
    return $result
}

function Invoke-SuiteLaunch([string]$Scout,[string]$Hud,[bool]$OnlyPlan,[bool]$OnlyHud=$false,[int]$RequiredScoutPid=0) {
    if ($OnlyHud -and $RequiredScoutPid -le 0) { throw 'HUD-only launch requires the running Scout process.' }
    if (-not $OnlyHud -and $RequiredScoutPid -ne 0) { throw 'Scout process constraint requires HUD-only mode.' }
    $scoutPath = Resolve-App $Scout 'MongrelScout.exe'
    $hudPath = Resolve-App $Hud 'MongrelHUD.exe'
    # Serialize this launcher's own invocations for the current Windows user.
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $mutex = [Threading.Mutex]::new($false, "Local\MongrelSuiteLaunch-$sid")
    $held = $false
    try {
        try { $held = $mutex.WaitOne(0) }
        catch [Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { throw 'Another Mongrel launcher is already running.' }
        $plan = @(Get-SuitePlan $scoutPath $hudPath (Get-SuiteObservation) $RequiredScoutPid)
        if ($OnlyHud) { $plan = @($plan | Where-Object { $_.Name -eq 'MongrelHUD.exe' }) }
        if ($OnlyPlan) { return $plan }
        foreach ($item in $plan) {
            # Reobserve before each launch; do not trust a stale port snapshot.
            $current = @(Get-SuitePlan $scoutPath $hudPath (Get-SuiteObservation) $RequiredScoutPid |
                Where-Object { $_.Name -eq $item.Name })[0]
            if ($current.Action -eq 'launch') {
                Start-Process -FilePath $current.Path -WorkingDirectory (Split-Path -Parent $current.Path) -ErrorAction Stop
                Write-Output "Started $($current.Name)"
            } else { Write-Output "Reusing $($current.Name)" }
        }
        Write-Output 'Launch requested. Check Scout connection in HUD; a fresh journal and explicit HUD connection may still be required. Reporting ownership is unchanged.'
    } finally {
        if ($held) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
    }
}

# Dot-sourcing permits synthetic plan tests without executing applications.
if ($MyInvocation.InvocationName -ne '.') {
    Invoke-SuiteLaunch $ScoutExe $HudExe ([bool]$PlanOnly) ([bool]$HudOnly) $ScoutPid
}
