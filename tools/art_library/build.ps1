param([string]$OutputDirectory)
# Build a self-contained launcher. Only this checkout needs Node, uv and Python.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$cache = Join-Path $root '.art-cache\gallery'
$output = if ($OutputDirectory) { [System.IO.Path]::GetFullPath($OutputDirectory) }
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
    $version = & $python -B -c "from updates import VERSION; print(VERSION)"
    if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid release version' }
    $name = "ArtLibrary"
    $numbers = $version.Replace('.',',') + ',0'
    $metadata = Join-Path $cache 'version-info.txt'
    # Windows uses FileDescription to name taskbar shortcuts. Keep dotted
    # version numbers out of that label, including after in-place updates.
    @"
VSVersionInfo(
 ffi=FixedFileInfo(filevers=($numbers),prodvers=($numbers),mask=63,flags=0,OS=0x40004,fileType=1,subtype=0,date=(0,0)),
 kids=[StringFileInfo([StringTable('040904B0',[
   StringStruct('FileDescription','Art Library'),
   StringStruct('FileVersion','$version'),
   StringStruct('ProductName','Art Library'),
   StringStruct('ProductVersion','$version'),
   StringStruct('OriginalFilename','$name.exe')])]),
   VarFileInfo([VarStruct('Translation',[1033,1200])])])
"@ | Set-Content -LiteralPath $metadata -Encoding utf8NoBOM
    $desktop = Join-Path $cache 'desktop'
    $three = Get-Content -LiteralPath 'node_modules\three\LICENSE' -Raw -Encoding UTF8
    $mesh = $three.Replace('2010-2025 three.js authors', '2016-2024 Arseny Kapoulkine')
    $lucide = Get-Content -LiteralPath 'node_modules\lucide\LICENSE' -Raw -Encoding UTF8
    Set-Content -LiteralPath 'dist\notices.txt' -Value @($three,$mesh,$lucide) -Encoding UTF8
    Invoke-CheckedTool $python @('-m','PyInstaller','--noconfirm','--onefile','--windowed',
        '--name',$name,'--version-file',$metadata,'--icon',(Join-Path $cache 'library.ico'),
        '--add-data',($desktop+';desktop'),
        '--add-data',((Join-Path $PSScriptRoot 'blender_import.py')+';.'),
        '--add-data',((Join-Path $PSScriptRoot 'web\index.html')+';web'),
        '--add-data',((Join-Path $PSScriptRoot 'web\style.css')+';web'),
        '--add-data',((Join-Path $PSScriptRoot 'dist')+';dist'),
        '--copy-metadata','pillow','--specpath',$cache,'--workpath',(Join-Path $cache 'build'),
        '--distpath',$output,'--log-level','WARN',(Join-Path $PSScriptRoot 'server.py'))
    $launcher = Get-Item -LiteralPath (Join-Path $output "$name.exe")
    $info = $launcher.VersionInfo
    if ($info.FileDescription -cne 'Art Library' -or $info.ProductName -cne 'Art Library' -or
        $info.OriginalFilename -cne 'ArtLibrary.exe' -or $info.FileVersion -ne $version -or $info.ProductVersion -ne $version) {
        throw 'The launcher name or version does not match the release metadata.'
    }
    Write-Output $launcher.FullName
}
finally {
    Pop-Location
}
