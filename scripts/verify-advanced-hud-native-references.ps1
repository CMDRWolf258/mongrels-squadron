# Compare the published setup's original inventory with independent, installed
# vendor reference files. No build 330 bytes are downloaded to Windows.
param([Parameter(Mandatory)][string]$Inventory)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or
    $env:GITHUB_REPOSITORY -ne 'CMDRWolf258/mongrels-squadron' -or $env:GITHUB_REF -ne 'refs/heads/main') {
    throw 'Run only on the official disposable hosted Windows reference runner.'
}
if ((Get-FileHash -LiteralPath $Inventory -Algorithm SHA256).Hash.ToLowerInvariant() -ne
    'b7d889bcd26784d5971b48cd76c37923b9756481df5e0b54b67bd17f545be4b3') {
    throw 'Original build inventory hash mismatch.'
}
$rows = @(Get-Content -Raw -LiteralPath $Inventory | ConvertFrom-Json)
if ($rows.Count -ne 68) { throw 'Unexpected original native inventory.' }
# These 19 native components already matched the official Python embed and
# psutil wheel in the previous Linux provenance audit. Check the other 49.
$verified = @('python312.dll','python3.dll','pyexpat.pyd','select.pyd','unicodedata.pyd',
    '_bz2.pyd','_ctypes.pyd','_decimal.pyd','_hashlib.pyd','_lzma.pyd','_multiprocessing.pyd',
    '_queue.pyd','_socket.pyd','_ssl.pyd','_wmi.pyd','libcrypto-3.dll','libffi-8.dll','libssl-3.dll',
    'psutil/_psutil_windows.pyd')
$seen = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
foreach ($row in $rows) {
    $name = $row.path.Replace('\','/')
    if ($name -notmatch '^(psutil/)?[A-Za-z0-9_.-]+\.(dll|pyd)$' -or
        $row.sha256 -notmatch '^[a-f0-9]{64}$' -or $row.bytes -le 0 -or -not $seen.Add($name)) {
        throw 'Unexpected or duplicate inventory entry.'
    }
}
$remaining = @($rows | Where-Object { $_.path.Replace('\','/') -notin $verified })
if ($remaining.Count -ne 49) { throw 'Unexpected reference coverage.' }
$python = (Get-Item -LiteralPath $env:pythonLocation).FullName
if (-not $python.EndsWith('\Python\3.12.10\x64',[StringComparison]::OrdinalIgnoreCase)) {
    throw 'Expected exact official hosted Python 3.12.10 x64 reference.'
}
$roots = [Collections.Generic.List[object]]::new()
function AddRoot([string]$Path,[string]$Source) {
    if (Test-Path -LiteralPath $Path -PathType Container) {
        $roots.Add([pscustomobject]@{Path=(Get-Item -LiteralPath $Path).FullName;Source=$Source})
    }
}
AddRoot $python 'Pinned Python 3.12.10 x64 toolcache'
AddRoot (Join-Path $python 'DLLs') 'Pinned Python 3.12.10 x64 DLLs'
AddRoot (Join-Path $env:SystemRoot 'System32') 'Windows System32 reference'
AddRoot (Join-Path $env:SystemRoot 'System32\downlevel') 'Windows downlevel reference'
$kits = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\Redist'
AddRoot (Join-Path $kits 'ucrt\DLLs\x64') 'Installed Windows SDK UCRT x64'
if (Test-Path -LiteralPath $kits) {
    foreach ($version in Get-ChildItem -LiteralPath $kits -Directory) {
        AddRoot (Join-Path $version.FullName 'ucrt\DLLs\x64') "Installed Windows SDK UCRT $($version.Name) x64"
    }
}
foreach ($edition in @('Enterprise','Professional','Community','BuildTools')) {
    $vc = Join-Path $env:ProgramFiles "Microsoft Visual Studio\2022\$edition\VC\Redist\MSVC"
    if (Test-Path -LiteralPath $vc) {
        foreach ($version in Get-ChildItem -LiteralPath $vc -Directory) {
            $x64 = Join-Path $version.FullName 'x64'
            if (Test-Path -LiteralPath $x64) {
                foreach ($crt in Get-ChildItem -LiteralPath $x64 -Directory -Filter 'Microsoft.VC*.CRT') {
                    AddRoot $crt.FullName "Installed MSVC redist $($version.Name) x64"
                }
            }
        }
    }
}
$results = @()
foreach ($row in $remaining) {
    $name = $row.path.Replace('\','/')
    $matching = @()
    $present = 0
    foreach ($root in $roots) {
        $path = Join-Path $root.Path $name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { continue }
        $present++
        $file = Get-Item -LiteralPath $path
        if ($file.Length -ne $row.bytes -or
            (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $row.sha256) { continue }
        # Signature inspection is of clean reference files, never the held installer.
        $auth = Get-AuthenticodeSignature -LiteralPath $path
        $subject = if ($auth.SignerCertificate) { $auth.SignerCertificate.Subject } else { $null }
        $matching += [pscustomobject]@{source=$root.Source;signature=[string]$auth.Status;signer=$subject}
    }
    $status = if ($matching.Count) { 'exact-reference-match' } elseif ($present) { 'different-reference-version-or-content' } else { 'reference-not-present' }
    $results += [pscustomobject]@{name=$name;result=$status;matches=$matching}
}
foreach ($result in $results) { Write-Host ($result | ConvertTo-Json -Depth 4 -Compress) }
$matched = @($results | Where-Object result -eq 'exact-reference-match').Count
Write-Host "Remaining native reference comparisons: $matched of $($remaining.Count) exactly matched; $($remaining.Count - $matched) unresolved."
Write-Host 'An exact reference match is provenance evidence, not a malware scan or release clearance.'
if ($matched -ne $remaining.Count) { throw 'Partial native reference coverage; unresolved items require review.' }
