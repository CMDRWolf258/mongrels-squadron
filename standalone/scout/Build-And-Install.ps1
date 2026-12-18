# Build from a trusted checked-out revision, then install for the current user.
# No execution policy changes, elevation, EDMC modification, or public upload.
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$work = Join-Path ([System.IO.Path]::GetTempPath()) ('mongrel-scout-build-' + [guid]::NewGuid().ToString('N'))
function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Build or install command failed: $Program" }
}
New-Item -ItemType Directory -Path $work | Out-Null
try {
    Invoke-Checked 'py' @('-3.12','-m','venv',(Join-Path $work 'venv'))
    $python = Join-Path $work 'venv\Scripts\python.exe'
    Invoke-Checked $python @('-m','pip','install','--disable-pip-version-check','-r',
        (Join-Path $PSScriptRoot 'requirements-windows.txt'),'-r',(Join-Path $PSScriptRoot 'build-requirements-windows.txt'))
    Invoke-Checked $python @('-m','pip','check')
    Invoke-Checked $python @('-m','PyInstaller','--noconfirm','--clean','--onefile','--windowed',
        '--name','MongrelScout','--paths',(Join-Path $repo 'downloads\mongrel-scout'),
        '--hidden-import','pystray._win32','--collect-all','truststore','--add-data',((Join-Path $repo 'scripts\Start-Mongrel.ps1')+';.'),'--distpath',(Join-Path $work 'dist'),
        '--workpath',(Join-Path $work 'build'),'--specpath',$work,(Join-Path $PSScriptRoot 'desktop.py'))
    $exe = Join-Path $work 'dist\MongrelScout.exe'
    $digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $exe).Hash.ToLowerInvariant()
    Write-Host "Local build SHA-256: $digest"
    Invoke-Checked $python @((Join-Path $PSScriptRoot 'local_install.py'),'--source',$exe,'--sha256',$digest)
    Write-Host 'Installed for this Windows user. Existing EDMC and HUD are unchanged.'
    Write-Host 'Launch %LOCALAPPDATA%\MongrelScoutStandaloneDevApp\MongrelScout.exe'
} finally {
    Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
}
