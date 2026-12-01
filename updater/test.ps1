param([string]$OldClientAssembly='')
$ErrorActionPreference='Stop'
$updateProjectRoot=Split-Path -Parent $PSScriptRoot
& (Join-Path $PSScriptRoot 'build.ps1')
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
$updateSources=@(Get-ChildItem -LiteralPath (Join-Path $updateProjectRoot 'updates') -Filter '*.cs' | ForEach-Object { $_.FullName })
$updateQa=Join-Path $PSScriptRoot 'qa'
New-Item -ItemType Directory -Force -Path $updateQa | Out-Null
$fixture=Join-Path $updateQa 'UpdateFixture.exe'
$fixtureArgs=@('/nologo','/target:exe','/platform:x64','/warnaserror+','/optimize+','/define:UPDATE_TESTS','/codepage:65001',('/out:'+$fixture),
 '/reference:System.dll','/reference:System.Core.dll','/reference:System.Xml.dll','/reference:System.Web.Extensions.dll','/reference:System.Security.dll','/reference:System.Net.Http.dll',
 '/reference:System.IO.Compression.dll','/reference:System.IO.Compression.FileSystem.dll')
& 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe' @fixtureArgs @updateSources (Join-Path $updateProjectRoot 'updates/tests/UpdateFixture.cs')
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
$fixtureRun=Join-Path $updateQa ('runs/'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
$fixtureRunArgs=@($fixtureRun,(Join-Path $PSScriptRoot 'bin/TFD.Updater.exe'))
if($OldClientAssembly){$fixtureRunArgs+=((Resolve-Path -LiteralPath $OldClientAssembly).Path)}
& $fixture @fixtureRunArgs
$fixtureExit=$LASTEXITCODE
Write-Output ('Fixture result: '+(Join-Path $fixtureRun 'results.json'))
exit $fixtureExit
