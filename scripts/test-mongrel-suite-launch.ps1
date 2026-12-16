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
$obs=[pscustomobject]@{Processes=@($s);Listeners=@()}
$p=@(Get-SuitePlan $scout $hud $obs 100)
Assert-That ($p[0].Action -eq 'reuse' -and $p[1].Action -eq 'launch') 'Verified requesting Scout'
$caught=$false
try { $null=Get-SuitePlan $scout $hud $obs 999 } catch {
    if ($_.Exception.Message -notlike '*requesting Scout*') { throw }
    $caught=$true
}
Assert-That $caught 'Missing requesting Scout must block'
# Check actual Windows inspection without starting any application.
$observation=Get-SuiteObservation
Assert-That ($null -ne $observation.Processes -and $observation.Processes.Count -gt 0) 'Process inventory unavailable'
Write-Output 'Mongrel suite launch: ordered launch, reuse, duplicate prevention and conflict rejection passed.'
