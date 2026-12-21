# Launch installed Scout and HUD; no install, reporting or takeover.
[CmdletBinding()]
param(
    [string]$ScoutExe = (Join-Path $env:LOCALAPPDATA 'MongrelScoutStandaloneDevApp\MongrelScout.exe'),
    [Parameter(Mandatory=$true)][string]$HudExe,
    [switch]$PlanOnly,
    [switch]$HudOnly,
    [int]$ScoutPid = 0,
    [switch]$AdvancedHud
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

function Resolve-AdvancedHud([string]$Launcher) {
    $root = Join-Path $env:LOCALAPPDATA 'MongrelHUD-Advanced'
    $expected = Join-Path $root 'MongrelHUDAdvanced.exe'
    $target = Resolve-App $Launcher 'MongrelHUDAdvanced.exe'
    if ($target -ine $expected) { throw 'Advanced HUD installation location is not recognized.' }
    $versions = Join-Path $root 'versions'
    $pointerPath = Join-Path $root 'active.json'
    foreach ($path in @($root,$versions,$pointerPath)) {
        $item = Get-Item -LiteralPath $path -ErrorAction Stop
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Advanced HUD installation contains linked paths.' }
    }
    $pointer = Get-Item -LiteralPath $pointerPath -ErrorAction Stop
    if ($pointer.PSIsContainer -or $pointer.Length -gt 4096) { throw 'Advanced HUD installation metadata is invalid.' }
    $state = Get-Content -LiteralPath $pointerPath -Raw -ErrorAction Stop | ConvertFrom-Json
    if ($state.schema -ne 1 -or $state.active -isnot [string] -or $state.active -cnotmatch '^[a-f0-9]{40}$') {
        throw 'Advanced HUD installation metadata is invalid.'
    }
    $directory = Get-Item -LiteralPath (Join-Path $versions $state.active) -ErrorAction Stop
    if (-not $directory.PSIsContainer -or ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Advanced HUD installation version is unsafe.'
    }
    # Only the published launcher performs the full inventory/terms checks.
    # This path is used solely to identify the process that may be reused.
    return (Resolve-App (Join-Path $directory.FullName 'MongrelHUDCandidate.exe') 'MongrelHUDCandidate.exe')
}

function Get-SuiteObservation {
    # Query all listeners: absence of a particular port is normal, not an error.
    # Only applications relevant to the plan need executable-path inspection.
    # Keep the current coordinator process as a real inventory health probe.
    $names = @('MongrelScout.exe','MongrelHUD.exe','MongrelHUDCandidate.exe','MongrelHUDAdvanced.exe',
        'MongrelHUDAdvancedSetup.exe','MongrelOverlayCandidate.exe','EDMarketConnector.exe','EDMarketConnector','EDMC.exe','EDMC')
    $filter = (($names | ForEach-Object { "Name = '$_'" }) + "ProcessId = $PID") -join ' OR '
    $processes = @(Get-CimInstance Win32_Process -Filter $filter -Property ProcessId,Name,ExecutablePath -ErrorAction Stop | ForEach-Object {
        [pscustomobject]@{ Id=[int]$_.ProcessId; Name=[string]$_.Name; Path=[string]$_.ExecutablePath }
    })
    $listeners = @(Get-NetTCPConnection -State Listen -ErrorAction Stop |
        Where-Object { $_.LocalPort -in 43857,43858 } |
        ForEach-Object { [pscustomobject]@{ Port=[int]$_.LocalPort; Id=[int]$_.OwningProcess } })
    return [pscustomobject]@{ Processes=$processes; Listeners=$listeners }
}

function Get-SuitePlan([string]$Scout,[string]$Hud,$Observation,[int]$RequiredScoutPid=0,[bool]$Advanced=$false) {
    if ($RequiredScoutPid -gt 0 -and -not @($Observation.Processes | Where-Object {
        $_.Id -eq $RequiredScoutPid -and $_.Name -ieq 'MongrelScout.exe' -and $_.Path -ieq $Scout
    }).Count) { throw 'The requesting Scout is no longer verified. No application will be started.' }
    if (-not $Advanced -and @($Observation.Processes | Where-Object { $_.Name -ieq 'MongrelHUDCandidate.exe' }).Count) {
        throw 'An advanced HUD candidate is running. Exit it before launching stable HUD.'
    }
    if ($Advanced -and @($Observation.Processes | Where-Object { $_.Name -ieq 'MongrelHUD.exe' }).Count) {
        throw 'A stable HUD is running. Exit it before launching Advanced HUD.'
    }
    $hudName = if ($Advanced) { 'MongrelHUDCandidate.exe' } else { 'MongrelHUD.exe' }
    $apps = @(
        [pscustomobject]@{ Name='MongrelScout.exe'; Path=$Scout; Port=43857 },
        [pscustomobject]@{ Name=$hudName; Path=$Hud; Port=43858 }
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
    if ($result[1].Action -eq 'launch' -and @($Observation.Processes | Where-Object {
        $_.Name -in 'MongrelHUDAdvanced.exe','MongrelHUDAdvancedSetup.exe','MongrelOverlayCandidate.exe'
    }).Count) { throw 'An Advanced HUD launcher, updater or renderer is busy. Wait or close it before retrying.' }
    return $result
}

function Invoke-SuiteLaunch([string]$Scout,[string]$Hud,[bool]$OnlyPlan,[bool]$OnlyHud=$false,[int]$RequiredScoutPid=0,[bool]$Advanced=$false) {
    if ($OnlyHud -and $RequiredScoutPid -le 0) { throw 'HUD-only launch requires the running Scout process.' }
    if (-not $OnlyHud -and $RequiredScoutPid -ne 0) { throw 'Scout process constraint requires HUD-only mode.' }
    $scoutPath = Resolve-App $Scout 'MongrelScout.exe'
    $hudPath = if ($Advanced) { Resolve-AdvancedHud $Hud } else { Resolve-App $Hud 'MongrelHUD.exe' }
    $hudName = if ($Advanced) { 'MongrelHUDCandidate.exe' } else { 'MongrelHUD.exe' }
    # Serialize this launcher's own invocations for the current Windows user.
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $mutex = [Threading.Mutex]::new($false, "Local\MongrelSuiteLaunch-$sid")
    $held = $false
    try {
        try { $held = $mutex.WaitOne(0) }
        catch [Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { throw 'Another Mongrel launcher is already running.' }
        $plan = @(Get-SuitePlan $scoutPath $hudPath (Get-SuiteObservation) $RequiredScoutPid $Advanced)
        if ($OnlyHud) { $plan = @($plan | Where-Object { $_.Name -eq $hudName }) }
        if ($OnlyPlan) { return $plan }
        foreach ($item in $plan) {
            # HUD-only already took its final observation under the mutex.
            # There was no intervening launch. The full suite still reobserves
            # before each application because starting Scout changes ownership.
            if ($Advanced -and (Resolve-AdvancedHud $Hud) -ine $hudPath) { throw 'Advanced HUD installation changed during launch. Try again.' }
            $current = if ($OnlyHud) { $item } else {
                @(Get-SuitePlan $scoutPath $hudPath (Get-SuiteObservation) $RequiredScoutPid $Advanced |
                    Where-Object { $_.Name -eq $item.Name })[0]
            }
            if ($current.Action -eq 'launch') {
                if ($Advanced -and $current.Name -eq $hudName) {
                    # Use the official shortcut target; never execute the
                    # versioned candidate directly or skip publisher checks.
                    Start-Process -FilePath $Hud -ArgumentList '--launch' -WorkingDirectory (Split-Path -Parent $Hud) -ErrorAction Stop
                } else {
                    Start-Process -FilePath $current.Path -WorkingDirectory (Split-Path -Parent $current.Path) -ErrorAction Stop
                }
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
    Invoke-SuiteLaunch $ScoutExe $HudExe ([bool]$PlanOnly) ([bool]$HudOnly) $ScoutPid ([bool]$AdvancedHud)
}
