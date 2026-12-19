param([Parameter(Mandatory)][string]$Cache)
$ErrorActionPreference = 'Stop'
$version = '1.0.4402.50'
$zip = Join-Path $Cache "webview2.$version.zip"
$desktop = Join-Path $Cache 'desktop'
New-Item -ItemType Directory -Force -Path $desktop | Out-Null
if (-not (Test-Path -LiteralPath $zip)) {
    Invoke-WebRequest -Uri "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$version/microsoft.web.webview2.$version.nupkg" -OutFile $zip
}
if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne 'CE932A5FC2E49A050839434EEC3D31F8FF0B7CB8E2FFCC79CB541B256F4B1F2B') {
    throw 'WebView2 SDK integrity check failed.'
}
$archive = [System.IO.Compression.ZipFile]::OpenRead($zip)
try {
    foreach ($file in @('lib/net462/Microsoft.Web.WebView2.Core.dll','lib/net462/Microsoft.Web.WebView2.WinForms.dll',
                        'runtimes/win-x64/native/WebView2Loader.dll','LICENSE.txt','NOTICE.txt')) {
        $entry = $archive.GetEntry($file)
        [System.IO.Compression.ZipFileExtensions]::ExtractToFile($entry,(Join-Path $desktop $entry.Name),$true)
    }
} finally { $archive.Dispose() }

# The same stack of layers as the gallery header, drawn for the taskbar and Explorer.
Add-Type -AssemblyName System.Drawing
$icon = Join-Path $Cache 'library.ico'
$bitmap = [System.Drawing.Bitmap]::new(64,64)
$canvas = [System.Drawing.Graphics]::FromImage($bitmap)
$brush = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(41,100,192))
$pen = [System.Drawing.Pen]::new([System.Drawing.Color]::White,4)
$canvas.SmoothingMode = 'AntiAlias'
$canvas.FillRectangle($brush, 2, 2, 60, 60)
$canvas.DrawPolygon($pen,[System.Drawing.Point[]]@('11,22','32,12','53,22','32,32'))
foreach ($y in @(32,42)) {
    $canvas.DrawLine($pen,11,$y,32,($y+10))
    $canvas.DrawLine($pen,32,($y+10),53,$y)
}
$stream = [System.IO.File]::Create($icon)
$ico = [System.Drawing.Icon]::FromHandle($bitmap.GetHicon())
try { $ico.Save($stream) } finally {
    $stream.Dispose()
    $ico.Dispose()
    $canvas.Dispose()
    $pen.Dispose()
    $brush.Dispose()
    $bitmap.Dispose()
}
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$flags = @('/nologo','/target:winexe','/platform:x64',"/win32icon:$icon","/out:$desktop\ArtLibraryWindow.exe",
    '/r:System.Windows.Forms.dll','/r:System.Drawing.dll',"/r:$desktop\Microsoft.Web.WebView2.Core.dll",
    "/r:$desktop\Microsoft.Web.WebView2.WinForms.dll",(Join-Path $PSScriptRoot 'Desktop.cs'),
    (Join-Path $PSScriptRoot 'Tray.cs'))
& $compiler @flags
if ($LASTEXITCODE) { throw 'Windows host compilation failed.' }
