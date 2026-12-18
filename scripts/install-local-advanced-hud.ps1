# Personal, source-only Windows HUD test builder. Never installs over stable HUD.
# Run as your normal Windows user. This may take several minutes and substantial disk space.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{40}$')][string]$Revision)
$ErrorActionPreference = 'Stop'
if (-not [Environment]::Is64BitOperatingSystem) { throw '64-bit Windows is required.' }
$base = Join-Path $env:LOCALAPPDATA 'MongrelHUD-Test'
New-Item -ItemType Directory -Force -Path $base | Out-Null
$id = [Guid]::NewGuid().ToString('N').Substring(0,8)
$work = Join-Path $base "w-$id"
$install = Join-Path $base "i-$id"
$log = Join-Path $base "build-$id.log"
New-Item -ItemType Directory -Path $work | Out-Null

function Get-Python312 {
    $probe = 'import sys,tkinter; assert sys.version_info[:2]==(3,12) and sys.maxsize>2**32; print(sys.executable)'
    $paths = @((Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'))
    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($pythonCommand -and $pythonCommand.Source -notlike '*\WindowsApps\*') { $paths += $pythonCommand.Source }
    foreach ($path in $paths) {
        if (Test-Path -LiteralPath $path -PathType Leaf) {
            try {
                $result = & $path -c $probe 2>$null
                if ($LASTEXITCODE -eq 0 -and $result) { return [string]$result }
            } catch {}
        }
    }
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) {
        try {
            $result = & $launcher.Source -3.12 -c $probe 2>$null
            if ($LASTEXITCODE -eq 0 -and $result) { return [string]$result }
        } catch {}
    }
    return $null
}

function Invoke-Checked {
    param([string]$Exe,[string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed (exit $LASTEXITCODE): $Exe" }
}

$success = $false
Start-Transcript -LiteralPath $log | Out-Null
try {
    Write-Host 'Mongrel HUD advanced personal test - local build only' -ForegroundColor Cyan
    Write-Host "Source revision: $Revision"
    Write-Host 'Existing Scout, stable HUD, settings, and updater are not replaced.'
    Write-Host 'The build downloads pinned dependencies, then opens brief synthetic test windows.'
    Write-Host 'Please do not play the game during the final synthetic control test.'
    $python = Get-Python312
    if (-not $python) {
        Write-Host 'A local Python 3.12 x64 build tool is required once. The finished candidate will run without Python.'
        if ((Read-Host 'Install Python 3.12 for your Windows user using Windows Package Manager? [Y/N]') -notmatch '^[Yy]$') {
            throw 'Python installation declined. Install Python 3.12 x64 and rerun the command.'
        }
        $winget = Get-Command winget.exe -ErrorAction Stop
        Invoke-Checked -Exe $winget.Source -Arguments @('install','--id','Python.Python.3.12','--exact','--scope','user','--accept-source-agreements','--accept-package-agreements')
        $python = Get-Python312
        if (-not $python) { throw 'Python installed but could not be located. Open a new PowerShell window and retry.' }
    }
    Write-Host 'Downloading the exact Mongrel source revision...'
    $zip = Join-Path $work 'source.zip'
    $url = "https://github.com/CMDRWolf258/mongrels-squadron/archive/$Revision.zip"
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip
    Expand-Archive -LiteralPath $zip -DestinationPath $work
    $source = Join-Path $work "mongrels-squadron-$Revision"
    $shortSource = Join-Path $work 'src'
    Move-Item -LiteralPath $source -Destination $shortSource
    $builder = Join-Path $shortSource 'scripts\build_local_overlay_candidate.py'
    if (-not (Test-Path -LiteralPath $builder -PathType Leaf)) { throw 'Pinned source archive did not contain the local builder.' }
    $venv = Join-Path $work 'venv'
    Invoke-Checked -Exe $python -Arguments @('-m','venv',$venv)
    $venvPython = Join-Path $venv 'Scripts\python.exe'
    Invoke-Checked -Exe $venvPython -Arguments @($builder,'--revision',$Revision,'--install',$install)
    if (-not (Test-Path -LiteralPath (Join-Path $install 'local-build.json') -PathType Leaf)) {
        throw 'Local build evidence is missing.'
    }
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    if (-not $desktop) { throw 'Windows desktop directory could not be located.' }
    $shell = New-Object -ComObject WScript.Shell
    $shortcutPath = Join-Path $desktop "Mongrel HUD Advanced Test $id.lnk"
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = Join-Path $install 'MongrelHUDCandidate.exe'
    $shortcut.Arguments = '--run --sidecar-root "' + (Join-Path $install 'sidecar') + '" --layout "' + (Join-Path $install 'studio-layout.json') + '"'
    $shortcut.WorkingDirectory = $install
    $shortcut.Description = 'Internal locally built Mongrel HUD preview; close stable HUD first.'
    $shortcut.Save()
    $success = $true
    Write-Host ''
    Write-Host 'READY - advanced candidate installed and local control test passed.' -ForegroundColor Green
    Write-Host "Desktop shortcut: Mongrel HUD Advanced Test $id"
    Write-Host 'Close the normal Mongrel HUD (not Scout), then open the shortcut.'
    Write-Host 'Click Enable advanced preview. Overlay Studio is available in the same window.'
    Write-Host "Local build log: $log"
} finally {
    Stop-Transcript | Out-Null
    if ($success) {
        # The precise, unique working directory is ours; keep the installed
        # candidate, qualification report, notices, and transcript.
        try { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction Stop }
        catch { Write-Warning "Temporary build files remain at $work" }
    } else {
        Write-Warning "Build not completed. No launch shortcut was intentionally created. Log: $log"
        Write-Warning "Build files retained for diagnosis: $work"
    }
}
