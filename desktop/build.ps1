param([string]$SdkFolder)
$ErrorActionPreference='Stop'
$root=Split-Path -Path $PSScriptRoot -Parent
$version='1.0.4370.26'
if (-not $SdkFolder) {
    $SdkFolder=Join-Path $env:TEMP "notebook-webview-$version"
    New-Item -Path $SdkFolder -ItemType Directory -Force | Out-Null
    $package=Join-Path $SdkFolder 'webview.zip'
    Invoke-WebRequest -Uri "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$version/microsoft.web.webview2.$version.nupkg" -OutFile $package
}
$package=Join-Path $SdkFolder 'webview.zip'
if((Get-FileHash -LiteralPath $package -Algorithm SHA256).Hash -ne '1C0DACAC84B70109B3FD42F90C53A0BA942ABC3A87590D7A4E0CCD86E4A06CF4'){throw 'Unexpected WebView2 package.'}
Expand-Archive -LiteralPath $package -DestinationPath $SdkFolder -Force
foreach($file in @('lib\net462\Microsoft.Web.WebView2.Core.dll','lib\net462\Microsoft.Web.WebView2.WinForms.dll','runtimes\win-x64\native\WebView2Loader.dll')){
    Copy-Item -LiteralPath (Join-Path $SdkFolder $file) -Destination $root
}
foreach($file in @('LICENSE.txt','NOTICE.txt')){
    Copy-Item -LiteralPath (Join-Path $SdkFolder $file) -Destination (Join-Path $PSScriptRoot "WebView2-$file")
}
$icon=Join-Path $PSScriptRoot 'notebook.ico'
if(-not (Test-Path -LiteralPath $icon)){python -B (Join-Path $PSScriptRoot 'icon.py')}
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$program=Join-Path $root '对话手记.exe'
& $compiler /nologo /target:winexe /platform:x64 /codepage:65001 /optimize+ "/win32icon:$icon" "/out:$program" /r:System.Windows.Forms.dll /r:System.Drawing.dll "/r:$root\Microsoft.Web.WebView2.Core.dll" "/r:$root\Microsoft.Web.WebView2.WinForms.dll" (Join-Path $PSScriptRoot 'Notebook.cs')
if($LASTEXITCODE -ne 0){throw 'Build failed.'}
Get-Item -LiteralPath $program | Select-Object Name,Length
