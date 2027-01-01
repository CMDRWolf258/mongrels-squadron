# Read-only readiness probe. Run before copying any suspect/candidate file
# into a protected owner workstation or optional dedicated VM. Never change settings.
param([Parameter(Mandatory)][string]$EmptyTestFolder,
      [switch]$DedicatedDisposableVM,
      [switch]$OwnerWorkstation,
      [ValidateSet(1,2)][int]$ReviewedExistingSampleConsent = 2,
      [switch]$LocalNonSharedInspectionFolder,
      [switch]$EndCheck)
$ErrorActionPreference = 'Stop'
# CheckExclusion uses exit code 1 for a non-excluded target; handle it ourselves.
$PSNativeCommandUseErrorActionPreference = $false
if ($DedicatedDisposableVM.IsPresent -eq $OwnerWorkstation.IsPresent) { throw 'Specify exactly one actual environment. Do not relabel a workstation as a VM.' }
if ($DedicatedDisposableVM -and $ReviewedExistingSampleConsent -ne 2) { throw 'VM mode requires reviewed NeverSend preference.' }
if ($OwnerWorkstation -and -not $LocalNonSharedInspectionFolder) { throw 'Confirm a dedicated ordinary local, non-shared, non-synchronized inspection folder.' }
$kind = if ($OwnerWorkstation) { 'owner-workstation-nonexecuting' } else { 'disposable-windows-vm' }
$folder = Get-Item -LiteralPath $EmptyTestFolder -ErrorAction Stop
if (-not $folder.PSIsContainer -or ($folder.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
    (-not $EndCheck -and @(Get-ChildItem -Force -LiteralPath $folder.FullName).Count -ne 0)) {
    throw 'Supply a real, non-linked test folder; it must be empty for the start check.'
}
# Check the path and each ancestor without following a reparse point.
$walk = $folder
while ($null -ne $walk) {
    if ($walk.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Linked inspection path is not allowed.' }
    $walk = $walk.Parent
}
if ($folder.FullName -notmatch '^[A-Za-z]:\\') { throw 'Use an ordinary local disk folder.' }
$root = $folder.PSDrive.Root
$drive = Get-CimInstance Win32_LogicalDisk -Filter ("DeviceID='" + $folder.FullName.Substring(0,2) + "'")
if ($null -eq $drive -or $drive.DriveType -ne 3) { throw 'Use a local fixed disk.' }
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
    PUAProtection = ($null -ne $p.PUAProtection -and [int]$p.PUAProtection -eq 1)
    LocalNonSharedInspectionFolder = ($DedicatedDisposableVM.IsPresent -or $LocalNonSharedInspectionFolder.IsPresent)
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
if ($null -eq $p.SubmitSamplesConsent -or [int]$p.SubmitSamplesConsent -ne $ReviewedExistingSampleConsent) { $unmet += 'ExistingSamplePreferenceMatchesOwnerReview' }
[pscustomobject]@{
    observationUTC=$now.ToString('o')
    environmentKind=$kind
    operatingMode=[string]$s.AMRunningMode
    sampleSubmissionConsent=[int]$p.SubmitSamplesConsent
    antivirusSignatureVersion=$s.AntivirusSignatureVersion
    antivirusSignatureLastUpdatedUTC=if ($signatureTime) {$signatureTime.ToString('o')} else {$null}
    checks=$checks
    unmet=$unmet
    ready=($unmet.Count -eq 0)
    note='Readiness only. No sample was downloaded, scanned, uploaded or executed. No security preference was changed.'
} | ConvertTo-Json -Depth 5
if ($unmet.Count) { throw 'PROTECTED TEST NOT READY: stop; do not introduce candidate files or change security preferences.' }
