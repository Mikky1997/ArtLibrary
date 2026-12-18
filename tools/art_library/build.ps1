param([string]$OutputDirectory)
# Build a self-contained launcher. Only this checkout needs Node, uv and Python.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$cache = Join-Path $root '.art-cache\gallery'
$output = if ($OutputDirectory) { [System.IO.Path]::GetFullPath($OutputDirectory) }
          elseif (Test-Path -LiteralPath (Join-Path $root 'project.godot')) { Join-Path $root 'assets\Studio' }
          else { Join-Path $cache 'release' }
$python = Join-Path $cache 'venv\Scripts\python.exe'

function Invoke-CheckedTool {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE" }
}

Push-Location $PSScriptRoot
try {
    if (-not (Test-Path -LiteralPath $python)) {
        Invoke-CheckedTool uv @('venv','--python','3.13',(Join-Path $cache 'venv'))
    }
    Invoke-CheckedTool uv @('pip','install','--python',$python,'-r','requirements.txt')
    Invoke-CheckedTool npm.cmd @('ci','--ignore-scripts','--no-audit','--no-fund')
    Invoke-CheckedTool npm.cmd @('run','build')

    & (Join-Path $PSScriptRoot 'desktop.ps1') -Cache $cache
    $desktop = Join-Path $cache 'desktop'
    $three = Get-Content -LiteralPath 'node_modules\three\LICENSE' -Raw -Encoding UTF8
    $mesh = $three.Replace('2010-2025 three.js authors', '2016-2024 Arseny Kapoulkine')
    $lucide = Get-Content -LiteralPath 'node_modules\lucide\LICENSE' -Raw -Encoding UTF8
    Set-Content -LiteralPath 'dist\notices.txt' -Value @($three,$mesh,$lucide) -Encoding UTF8
    Invoke-CheckedTool $python @('-m','PyInstaller','--noconfirm','--onefile','--windowed',
        '--name','Open Studio','--icon',(Join-Path $cache 'library.ico'),
        '--add-data',($desktop+';desktop'),
        '--add-data',((Join-Path $PSScriptRoot 'web\index.html')+';web'),
        '--add-data',((Join-Path $PSScriptRoot 'web\style.css')+';web'),
        '--add-data',((Join-Path $PSScriptRoot 'dist')+';dist'),
        '--copy-metadata','pillow','--specpath',$cache,'--workpath',(Join-Path $cache 'build'),
        '--distpath',$output,'--log-level','WARN',(Join-Path $PSScriptRoot 'server.py'))
    Write-Output (Join-Path $output 'Open Studio.exe')
}
finally {
    Pop-Location
}
