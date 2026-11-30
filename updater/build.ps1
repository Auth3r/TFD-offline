$ErrorActionPreference='Stop'
$updateProjectRoot=Split-Path -Parent $PSScriptRoot
$updateSources=@(Get-ChildItem -LiteralPath (Join-Path $updateProjectRoot 'updates') -Filter '*.cs' | ForEach-Object { $_.FullName })
$updaterOutput=Join-Path $PSScriptRoot 'bin'
New-Item -ItemType Directory -Force -Path $updaterOutput | Out-Null
$updaterIdentitySource=Get-Content -LiteralPath (Join-Path $updateProjectRoot 'updates/ReleaseIdentity.cs') -Raw
$updaterAssemblyVersion=[regex]::Match($updaterIdentitySource,'AssemblyVersion\s*=\s*"([^"]+)"').Groups[1].Value
if(-not $updaterAssemblyVersion){throw 'ReleaseIdentity assembly version missing'}
[xml]$updaterManifest=Get-Content -LiteralPath (Join-Path $updateProjectRoot 'app/src/app.manifest') -Raw
$updaterManifest.assembly.assemblyIdentity.SetAttribute('name','TFD.Updater')
$updaterManifest.assembly.assemblyIdentity.SetAttribute('version',$updaterAssemblyVersion)
$updaterManifestPath=Join-Path $updaterOutput 'TFD.Updater.manifest'
$updaterManifest.Save($updaterManifestPath)
$updaterArgs=@('/nologo','/target:winexe','/platform:x64','/warnaserror+','/optimize+','/codepage:65001',('/out:'+(Join-Path $updaterOutput 'TFD.Updater.exe')),
 ('/win32manifest:'+$updaterManifestPath),
 '/reference:System.dll','/reference:System.Core.dll','/reference:System.Xml.dll','/reference:System.Web.Extensions.dll','/reference:System.Security.dll','/reference:System.Net.Http.dll',
 '/reference:System.IO.Compression.dll','/reference:System.IO.Compression.FileSystem.dll','/reference:System.Drawing.dll','/reference:System.Windows.Forms.dll')
& 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe' @updaterArgs @updateSources (Join-Path $PSScriptRoot 'Program.cs')
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $updaterOutput 'TFD.Updater.exe')
