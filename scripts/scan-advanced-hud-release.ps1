# Non-executing diagnostic on an isolated Windows CI runner. An unavailable
# scanner, outdated signatures or a failed download is not a clean result.
param(
    [Parameter(Mandatory)][ValidatePattern('^mongrel-hud-advanced-[a-f0-9]{12}$')][string]$Tag,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{64}$')][string]$ExpectedSHA256
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$repo = 'CMDRWolf258/mongrels-squadron'
$started = Get-Date
$work = Join-Path $env:RUNNER_TEMP ('hud-security-review-' + $Tag)
$asset = Join-Path $work 'MongrelHUDAdvancedSetup.exe'
New-Item -ItemType Directory -Force -Path $work | Out-Null

function RelatedDetections {
    # Return only detection IDs, dates, threat names and execution indicators.
    # Never print a Resource string (it can contain a signed redirect URL).
    $detections = @(Get-MpThreatDetection -ErrorAction Stop | Where-Object {
        $_.InitialDetectionTime -ge $started.AddSeconds(-5) -and
        @($_.Resources | Where-Object { $_ -like "*$work*" }).Count -gt 0
    })
    $threats = @(Get-MpThreat -ErrorAction Stop)
    foreach ($d in $detections) {
        $m = $threats | Where-Object ThreatID -eq $d.ThreatID | Select-Object -First 1
        [pscustomobject]@{
            ThreatID = $d.ThreatID
            ThreatName = $m.ThreatName
            Active = $m.IsActive
            DidThreatExecute = $m.DidThreatExecute
            DetectionTime = $d.InitialDetectionTime
            ActionSuccess = $d.ActionSuccess
        }
    }
}
function RequireActiveDefender {
    $s = Get-MpComputerStatus -ErrorAction Stop
    Write-Host ($s | Select-Object AMServiceEnabled, AntivirusEnabled, RealTimeProtectionEnabled, AMRunningMode, AntivirusSignatureVersion, AntivirusSignatureLastUpdated | ConvertTo-Json)
    if (-not $s.AMServiceEnabled -or -not $s.AntivirusEnabled -or -not $s.RealTimeProtectionEnabled -or $s.AMRunningMode -ne 'Normal') {
        throw 'Defender is not active with normal real-time protection. SCAN UNAVAILABLE, not a clean result.'
    }
    return $s
}
try {
    $null = RequireActiveDefender
    Update-MpSignature -ErrorAction Stop
    $status = RequireActiveDefender
    if (-not $status.AntivirusSignatureLastUpdated -or ((Get-Date) - $status.AntivirusSignatureLastUpdated) -gt [TimeSpan]::FromDays(2)) {
        throw 'Defender signatures are not current. SCAN UNAVAILABLE.'
    }
    # GitHub publishes the expected exact immutable asset digest.
    $raw = gh api "repos/$repo/releases/tags/$Tag"
    if ($LASTEXITCODE -ne 0) { throw 'Release metadata unavailable' }
    $metadata = $raw | ConvertFrom-Json
    $matches = @($metadata.assets | Where-Object name -eq 'MongrelHUDAdvancedSetup.exe')
    if ($matches.Count -ne 1 -or $matches[0].digest -ne "sha256:$ExpectedSHA256") { throw 'Release metadata digest mismatch' }
    gh release download $Tag --repo $repo --pattern MongrelHUDAdvancedSetup.exe --dir $work
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $asset)) { throw 'Download failed or was blocked. Check Defender detections.' }
    $sha = (Get-FileHash -LiteralPath $asset -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($sha -ne $ExpectedSHA256) { throw 'Downloaded binary hash mismatch' }
    Write-Host "Exact published asset verified: $Tag SHA256 $sha"
    $exe = Get-ChildItem -Path "$env:ProgramData\Microsoft\Windows Defender\Platform\*\MpCmdRun.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $exe) { $exe = Get-Item "$env:ProgramFiles\Windows Defender\MpCmdRun.exe" -ErrorAction Stop }
    # Only Defender is executed. The HUD setup file is never started.
    & $exe.FullName -Scan -ScanType 3 -File $asset
    $code = $LASTEXITCODE
    $d = @(RelatedDetections)
    if ($d.Count) { $d | ConvertTo-Json; throw 'Defender detected a threat in the reviewed download.' }
    if ($code -ne 0 -or -not (Test-Path -LiteralPath $asset)) { throw "Defender scan did not complete cleanly (exit $code)." }
    if ((Get-FileHash -LiteralPath $asset -Algorithm SHA256).Hash.ToLowerInvariant() -ne $ExpectedSHA256) { throw 'Post-scan digest mismatch' }
    Write-Host 'No detection recorded by this isolated scan with the logged definitions. This is not proof of safety or permission to resume distribution.'
} catch {
    try { $d = @(RelatedDetections); if ($d.Count) { $d | ConvertTo-Json } } catch { Write-Host 'Defender detection details unavailable.' }
    throw
} finally {
    # Never upload or execute the suspect binary. Hosted runner is ephemeral.
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue }
}
