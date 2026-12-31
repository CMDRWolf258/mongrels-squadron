# Non-executing diagnostic on an isolated Windows CI runner. An unavailable
# scanner, outdated signatures or a failed download is not a clean result.
param(
    [Parameter(Mandatory)][ValidatePattern('^mongrel-hud-advanced-[a-f0-9]{12}$')][string]$Tag,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{64}$')][string]$ExpectedSHA256,
    [switch]$OnDemandNoSubmission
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
    if (-not $s.AMServiceEnabled -or -not $s.AntivirusEnabled -or $s.AMRunningMode -ne 'Normal') {
        throw 'Defender engine unavailable. SCAN UNAVAILABLE, not a clean result.'
    }
    if (-not $s.RealTimeProtectionEnabled) {
        if (-not $OnDemandNoSubmission) { throw 'Defender real-time protection is unavailable. No ordinary Windows clearance.' }
        Write-Host 'On-demand diagnostic only: real-time protection is already inactive on this hosted runner. Do not equate this with a protected Windows download.'
    }
    return $s
}
try {
    if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
        throw 'Use only the ephemeral hosted GitHub runner, not a user machine.'
    }
    $null = RequireActiveDefender
    # The owner declined sending the binary to Microsoft. Never submit
    # samples; configure only this disposable runner if necessary, and
    # check the effective preference before downloading the suspect file.
    # Do not disable real-time protection, cloud detection, or remediation.
    $preference = Get-MpPreference -ErrorAction Stop
    if ([int]$preference.SubmitSamplesConsent -ne 2) {
        Set-MpPreference -SubmitSamplesConsent NeverSend -ErrorAction Stop
    }
    $preference = Get-MpPreference -ErrorAction Stop
    if ([int]$preference.SubmitSamplesConsent -ne 2) { throw 'Could not verify NeverSend. Do not download or scan the sample.' }
    Write-Host 'Verified Defender automatic sample submission: NeverSend. No explicit sample upload.'

    Update-MpSignature -ErrorAction Stop
    $status = RequireActiveDefender
    if (-not $status.AntivirusSignatureLastUpdated -or ((Get-Date) - $status.AntivirusSignatureLastUpdated) -gt [TimeSpan]::FromDays(2)) {
        throw 'Defender signatures are not current. SCAN UNAVAILABLE.'
    }
    if ([int](Get-MpPreference -ErrorAction Stop).SubmitSamplesConsent -ne 2) { throw 'NeverSend preference changed. Do not download the sample.' }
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
    if ([int](Get-MpPreference -ErrorAction Stop).SubmitSamplesConsent -ne 2) { throw 'NeverSend preference changed. Do not scan the sample.' }
    # Only Defender is executed. The HUD setup file is never started.
    $scanOutput = @(& $exe.FullName -Scan -ScanType 3 -File $asset 2>&1)
    $code = $LASTEXITCODE
    $scanOutput | ForEach-Object { Write-Host $_ }
    $scanText = $scanOutput -join "`n"
    $d = @(RelatedDetections)
    if ($d.Count) { $d | ConvertTo-Json; throw 'Defender detected a threat in the reviewed download.' }
    if ($code -ne 0 -or -not (Test-Path -LiteralPath $asset)) { throw "Defender scan did not complete cleanly (exit $code)." }
    # MpCmdRun can return zero while skipping a file. Require positive evidence
    # that this exact target was scanned; unknown/localized output fails closed.
    $expectedResult = "Scanning " + [regex]::Escape($asset) + " found no threats\.?"
    if ($scanText -match '(?i)skipped|not scanned|failed|error' -or $scanText -notmatch $expectedResult) {
        throw 'SCAN INCONCLUSIVE: Defender did not explicitly report a completed scan of this target with no threats.'
    }
    if ((Get-FileHash -LiteralPath $asset -Algorithm SHA256).Hash.ToLowerInvariant() -ne $ExpectedSHA256) { throw 'Post-scan digest mismatch' }
    Write-Host 'No detection recorded by this isolated on-demand scan with the logged definitions. Not a clearance of the download-time detection, and not permission to resume distribution.'
} catch {
    try { $d = @(RelatedDetections); if ($d.Count) { $d | ConvertTo-Json } } catch { Write-Host 'Defender detection details unavailable.' }
    throw
} finally {
    # Never upload or execute the suspect binary. Hosted runner is ephemeral.
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue }
}
