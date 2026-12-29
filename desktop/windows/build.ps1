$ErrorActionPreference = 'Stop'
$root = Resolve-Path "$PSScriptRoot\..\.."
$out = Join-Path $root 'dist\Bloodjango-Windows-x64'
$work = Join-Path $root 'dist\WebView2-1.0.3650.58'
New-Item -ItemType Directory -Force $out,$work | Out-Null
$archive = Join-Path $work 'sdk.zip'
if (!(Test-Path $archive)) {
    Invoke-WebRequest -UseBasicParsing -Uri 'https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.3650.58/microsoft.web.webview2.1.0.3650.58.nupkg' -OutFile $archive
}
if ((Get-FileHash $archive -Algorithm SHA256).Hash -ne '911a472128c82ac8baa0c486c23342cc9dd6e7dc50d754e676726642ca065c60') { throw 'WebView2 SDK checksum mismatch' }
Expand-Archive -Force $archive $work
Copy-Item "$work\lib\net462\Microsoft.Web.WebView2.Core.dll","$work\lib\net462\Microsoft.Web.WebView2.WinForms.dll","$work\build\native\x64\WebView2Loader.dll" -Destination $out
Copy-Item "$work\LICENSE.txt" "$out\WebView2-LICENSE.txt"
Copy-Item "$root\LICENSE" $out
$exe = Join-Path $out 'Bloodjango.exe'
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /optimize+ "/win32icon:$PSScriptRoot\Bloodjango.ico" "/out:$exe" "/reference:$out\Microsoft.Web.WebView2.Core.dll" "/reference:$out\Microsoft.Web.WebView2.WinForms.dll" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll "$PSScriptRoot\Bloodjango.cs"
if ($LASTEXITCODE) { throw 'Compilation failed' }
$check = Start-Process -FilePath $exe -ArgumentList '--check' -Wait -PassThru
if ($check.ExitCode -ne 0) { throw 'Origin checks failed' }
Compress-Archive -Force -Path $out -DestinationPath "$out.zip"
