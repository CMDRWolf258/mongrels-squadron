# Read-only readiness probe. Run before copying any suspect/candidate file
# into an isolated disposable Windows test VM. Never change user PC settings.
param([Parameter(Mandatory)][string]$EmptyTestFolder,
      [Parameter(Mandatory)][switch]$DedicatedDisposableVM)
$ErrorActionPreference = 'Stop'
# CheckExclusion uses exit code 1 for a non-excluded target; handle it ourselves.
$PSNativeCommandUseErrorActionPreference = $false
if (-not $DedicatedDisposableVM) { throw 'Only a dedicated disposable Windows security test VM is supported.' }
$folder = Get-Item -LiteralPath $EmptyTestFolder -ErrorAction Stop
if (-not $folder.PSIsContainer -or ($folder.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
    @(Get-ChildItem -Force -LiteralPath $folder.FullName).Count -ne 0) {
    throw 'Supply a real, empty test folder before introducing any file.'
}
$s = Get-MpComputerStatus -ErrorAction Stop
$p = Get-MpPreference -ErrorAction Stop
$now = [DateTime]::UtcNow
$signatureTime = if ($s.AntivirusSignatureLastUpdated) { ([DateTime]$s.AntivirusSignatureLastUpdated).ToUniversalTime() } else { $null }
$ageHours = if ($signatureTime) { ($now-$signatureTime).TotalHours } else { $null }
$checks = [ordered]@{
    ActiveDefender = ($s.AMServiceEnabled -eq $true -and $s.AntivirusEnabled -eq $true -and $s.AMRunningMode -eq 'Normal')
    RealTimeProtection = ($s.RealTimeProtectionEnabled -eq $true)
    BehaviorMonitor = ($s.BehaviorMonitorEnabled -eq $true)
    DownloadProtection = ($s.IoavProtectionEnabled -eq $true -and $p.DisableIOAVProtection -eq $false)
    OnAccessProtection = ($s.OnAccessProtectionEnabled -eq $true)
    ArchiveScanning = ($p.DisableArchiveScanning -eq $false)
    FreshSignatures = ($null -ne $ageHours -and $ageHours -ge 0 -and $ageHours -le 48)
    CloudProtectionEnabled = ($null -ne $p.MAPSReporting -and [int]$p.MAPSReporting -in @(1,2))
    NeverSendAutomaticSamples = ($null -ne $p.SubmitSamplesConsent -and [int]$p.SubmitSamplesConsent -eq 2)
    NoConfiguredPathExtensionProcessExclusions = (
        @($p.ExclusionPath | Where-Object { $_ }).Count -eq 0 -and
        @($p.ExclusionExtension | Where-Object { $_ }).Count -eq 0 -and
        @($p.ExclusionProcess | Where-Object { $_ }).Count -eq 0)
    TestFolderAndExpectedTargetsNotExcluded = $false
}
$engine = Get-ChildItem -Path "$env:ProgramData\Microsoft\Windows Defender\Platform\*\MpCmdRun.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1
if (-not $engine) { $engine = Get-Item "$env:ProgramFiles\Windows Defender\MpCmdRun.exe" -ErrorAction SilentlyContinue }
if ($engine) {
    $allowed = $true
    foreach ($path in @($folder.FullName,
        (Join-Path $folder.FullName 'MongrelHUDAdvancedSetup.exe'),
        (Join-Path $folder.FullName 'MongrelHUDAdvanced-Windows.zip'),
        (Join-Path $folder.FullName 'MongrelHUDAdvanced-ThirdPartyNotices.zip'),
        (Join-Path $folder.FullName 'advanced-public-receipt.json'))) {
        # Microsoft documents result 1 + "is not excluded" for this command.
        # Any unknown output (including unsupported/localized output) fails closed.
        $outputLines = @(& $engine.FullName -CheckExclusion -Path $path 2>&1)
        $exit = $LASTEXITCODE
        $outputText = $outputLines -join "`n"
        if ($exit -ne 1 -or $outputText -notmatch '(?i)\bis not excluded\b') { $allowed = $false }
    }
    $checks.TestFolderAndExpectedTargetsNotExcluded = $allowed
}
$unmet = @($checks.Keys | Where-Object { -not $checks[$_] })
[pscustomobject]@{
    observationUTC=$now.ToString('o')
    operatingMode=[string]$s.AMRunningMode
    antivirusSignatureVersion=$s.AntivirusSignatureVersion
    antivirusSignatureLastUpdatedUTC=if ($signatureTime) {$signatureTime.ToString('o')} else {$null}
    checks=$checks
    unmet=$unmet
    ready=($unmet.Count -eq 0)
    note='Readiness only. No sample was downloaded, scanned, uploaded or executed. No security preference was changed.'
} | ConvertTo-Json -Depth 5
if ($unmet.Count) { throw 'LAB NOT READY: do not introduce candidate files. A valid protected Windows VM is required.' }
