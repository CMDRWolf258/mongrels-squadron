$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Start-Mongrel.ps1') -HudExe 'C:\Fixture\MongrelHUD.exe'
$scout = 'C:\Fixture\MongrelScout.exe'
$hud = 'C:\Fixture\MongrelHUD.exe'
function Assert-That([bool]$Value,[string]$Message) { if (-not $Value) { throw $Message } }
function App([int]$Id,[string]$Name,[string]$Path) {
    [pscustomobject]@{Id=$Id;Name=$Name;Path=$Path}
}
function Listener([int]$Port,[int]$Id) {
    [pscustomobject]@{Port=$Port;Id=$Id}
}
function Plan($Processes,$Listeners) {
    @(Get-SuitePlan $scout $hud ([pscustomobject]@{Processes=@($Processes);Listeners=@($Listeners)}))
}
function Reject($Processes,$Listeners,[string]$Expected) {
    $caught=$false
    try { $null=Plan $Processes $Listeners }
    catch {
        if ($_.Exception.Message -notlike "*$Expected*") { throw }
        $caught=$true
    }
    Assert-That $caught "Expected rejection: $Expected"
}
$p=Plan @() @()
Assert-That ($p.Count -eq 2 -and $p[0].Action -eq 'launch' -and $p[1].Action -eq 'launch') 'Cold launch order'
$s=App 100 'MongrelScout.exe' $scout
$h=App 200 'MongrelHUD.exe' $hud
$p=Plan @($s) @((Listener 43857 100))
Assert-That ($p[0].Action -eq 'reuse' -and $p[1].Action -eq 'launch') 'Reuse Scout'
$p=Plan @($s,$h) @((Listener 43857 100),(Listener 43858 200))
Assert-That ($p[0].Action -eq 'reuse' -and $p[1].Action -eq 'reuse') 'Reuse both'
$p=Plan @($s,(App 101 'MongrelScout.exe' $scout)) @((Listener 43857 101))
Assert-That ($p[0].Action -eq 'reuse') 'Frozen parent and child same path'
Reject @() @((Listener 43857 999)) 'unverified owner'
Reject @($s) @((Listener 43858 999)) 'unverified owner'
Reject @((App 9 'MongrelHUD.exe' 'C:\Other\MongrelHUD.exe')) @() 'unverified MongrelHUD.exe'
Reject @((App 9 'MongrelScout.exe' '')) @() 'unverified MongrelScout.exe'
Reject @((App 7 'EDMarketConnector.exe' 'C:\EDMC\EDMarketConnector.exe')) @() 'EDMC is running'
Reject @($s,$h) @((Listener 43857 200)) 'unverified owner'
Reject @($s,(App 8 'MongrelHUDCandidate.exe' 'C:\Candidate\MongrelHUDCandidate.exe')) @() 'advanced HUD candidate'
Reject @($s,(App 8 'MongrelHUDAdvancedSetup.exe' 'C:\Other\MongrelHUDAdvancedSetup.exe')) @() 'is busy'
$obs=[pscustomobject]@{Processes=@($s);Listeners=@()}
$p=@(Get-SuitePlan $scout $hud $obs 100)
Assert-That ($p[0].Action -eq 'reuse' -and $p[1].Action -eq 'launch') 'Verified requesting Scout'
$caught=$false
try { $null=Get-SuitePlan $scout $hud $obs 999 } catch {
    if ($_.Exception.Message -notlike '*requesting Scout*') { throw }
    $caught=$true
}
Assert-That $caught 'Missing requesting Scout must block'
# Advanced uses the active candidate identity only to assess conflicts.
$advanced = 'C:\Fixture\MongrelHUD-Advanced\versions\0123456789abcdef0123456789abcdef01234567\MongrelHUDCandidate.exe'
$a = App 300 'MongrelHUDCandidate.exe' $advanced
function AdvancedPlan($Processes,$Listeners) {
    @(Get-SuitePlan $scout $advanced ([pscustomobject]@{Processes=@($Processes);Listeners=@($Listeners)}) 100 $true)
}
$p=AdvancedPlan @($s) @((Listener 43857 100))
Assert-That ($p.Count -eq 2 -and $p[1].Name -eq 'MongrelHUDCandidate.exe' -and $p[1].Action -eq 'launch') 'Advanced cold launch'
$p=AdvancedPlan @($s,$a,(App 301 'MongrelHUDCandidate.exe' $advanced)) @((Listener 43857 100),(Listener 43858 301))
Assert-That ($p[1].Action -eq 'reuse') 'Advanced frozen parent/child reuse'
function RejectAdvanced($Processes,$Listeners,[string]$Expected) {
    $caught=$false
    try { $null=AdvancedPlan $Processes $Listeners }
    catch { if ($_.Exception.Message -notlike "*$Expected*") { throw }; $caught=$true }
    Assert-That $caught "Expected advanced rejection: $Expected"
}
RejectAdvanced @($s,$h) @() 'stable HUD is running'
RejectAdvanced @($s,(App 8 'MongrelHUDCandidate.exe' 'C:\Other\MongrelHUDCandidate.exe')) @() 'unverified MongrelHUDCandidate.exe'
RejectAdvanced @($s) @((Listener 43858 999)) 'unverified owner'
RejectAdvanced @($s,(App 8 'EDMarketConnector.exe' 'C:\EDMC\EDMarketConnector.exe')) @() 'EDMC is running'
RejectAdvanced @($s,(App 8 'MongrelHUDAdvancedSetup.exe' 'C:\Other\MongrelHUDAdvancedSetup.exe')) @() 'is busy'
RejectAdvanced @($s,(App 8 'MongrelOverlayCandidate.exe' 'C:\Other\MongrelOverlayCandidate.exe')) @() 'is busy'
# Check actual Windows inspection without starting any application.
$stopwatch=[Diagnostics.Stopwatch]::StartNew()
$observation=Get-SuiteObservation
Write-Output ("Filtered process and listener inspection: " + $stopwatch.ElapsedMilliseconds + " ms")
Assert-That ($null -ne $observation.Processes -and $observation.Processes.Count -gt 0) 'Process inventory unavailable'
# Test the fixed installation discovery and actual command construction
# against inert files. Shadow Start-Process so no executable is ever run.
$originalLocal = $env:LOCALAPPDATA
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('mongrel-suite-' + [Guid]::NewGuid())
try {
    $env:LOCALAPPDATA=$fixture
    $root=Join-Path $fixture 'MongrelHUD-Advanced'
    $rev='0123456789abcdef0123456789abcdef01234567'
    $version=Join-Path (Join-Path $root 'versions') $rev
    [void](New-Item -ItemType Directory -Path $version -Force)
    $launcher=Join-Path $root 'MongrelHUDAdvanced.exe'
    $candidate=Join-Path $version 'MongrelHUDCandidate.exe'
    $scoutFile=Join-Path $fixture 'MongrelScout.exe'
    foreach($file in @($launcher,$candidate,$scoutFile)){ Set-Content -LiteralPath $file -Value 'inert' }
    $pointer=Join-Path $root 'active.json'
    @{schema=1;active=$rev;previous=$null} | ConvertTo-Json | Set-Content -LiteralPath $pointer
    Assert-That ((Resolve-AdvancedHud $launcher) -ieq $candidate) 'Active install discovery'
    $wrong=Join-Path $fixture 'MongrelHUDAdvanced.exe'
    Set-Content -LiteralPath $wrong -Value 'inert'
    $caught=$false
    try {$null=Resolve-AdvancedHud $wrong} catch {$caught=$true}
    Assert-That $caught 'Nonstandard launcher rejected'
    @{schema=1;active='../unsafe';previous=$null} | ConvertTo-Json | Set-Content -LiteralPath $pointer
    $caught=$false
    try {$null=Resolve-AdvancedHud $launcher} catch {$caught=$true}
    Assert-That $caught 'Malformed active pointer rejected'
    @{schema=1;active=$rev;previous=$null} | ConvertTo-Json | Set-Content -LiteralPath $pointer
    $script:fixtureProcesses=@((App 100 'MongrelScout.exe' $scoutFile))
    $script:fixtureLaunches=@()
    $script:observationCount=0
    function Get-SuiteObservation { $script:observationCount++; [pscustomobject]@{Processes=$script:fixtureProcesses;Listeners=@()} }
    function Start-Process([string]$FilePath,[string]$ArgumentList,[string]$WorkingDirectory,[string]$ErrorAction) {
        $script:fixtureLaunches+= [pscustomobject]@{Path=$FilePath;Args=$ArgumentList;Directory=$WorkingDirectory}
    }
    Invoke-SuiteLaunch $scoutFile $launcher $false $true 100 $true
    Assert-That ($script:fixtureLaunches.Count -eq 1 -and $script:fixtureLaunches[0].Path -ieq $launcher -and $script:fixtureLaunches[0].Args -eq '--launch') 'Only the official launcher is requested'
    Assert-That ($script:observationCount -eq 1) 'HUD-only launch uses one final observation'
    $script:fixtureProcesses+= (App 301 'MongrelHUDCandidate.exe' $candidate)
    Invoke-SuiteLaunch $scoutFile $launcher $false $true 100 $true
    Assert-That ($script:fixtureLaunches.Count -eq 1) 'Repeated request reuses running Advanced HUD'
    Assert-That ($script:observationCount -eq 2) 'Reuse observes once per request' 
} finally {
    $env:LOCALAPPDATA=$originalLocal
    Remove-Item -LiteralPath $fixture -Recurse -Force -ErrorAction SilentlyContinue
}
Write-Output 'Mongrel suite launch: stable and Advanced launch, reuse, installation selection and conflict rejection passed.'

