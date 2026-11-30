param([switch]$Fixtures)
$ErrorActionPreference='Stop'
$publishWorkRoot=Split-Path -Parent $PSScriptRoot
$publishShared=@(Get-ChildItem -LiteralPath (Join-Path $publishWorkRoot 'updates') -Filter '*.cs' | ForEach-Object { $_.FullName })
$publishOutput=Join-Path $PSScriptRoot 'bin'
New-Item -ItemType Directory -Force -Path $publishOutput | Out-Null
$publishArgs=@('/nologo','/target:exe','/platform:x64','/warnaserror+','/optimize+','/codepage:65001',('/out:'+(Join-Path $publishOutput 'TFD.Publish.exe')),
 '/reference:System.dll','/reference:System.Core.dll','/reference:System.Xml.dll','/reference:System.Web.Extensions.dll','/reference:System.Security.dll','/reference:System.Net.Http.dll',
 '/reference:System.IO.Compression.dll','/reference:System.IO.Compression.FileSystem.dll')
& 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe' @publishArgs @publishShared (Join-Path $PSScriptRoot 'Program.cs')
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
if($Fixtures) {
 $fixtureArgs=$publishArgs | Where-Object { -not $_.StartsWith('/out:') }
 & 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe' @fixtureArgs ('/out:'+(Join-Path $publishOutput 'TFD.Publish.Fixtures.exe')) '/main:Gpw.Publishing.PublisherFixture' @publishShared (Join-Path $PSScriptRoot 'Program.cs') (Join-Path $PSScriptRoot 'PublisherFixture.cs')
 if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
}
Get-FileHash -LiteralPath (Join-Path $publishOutput 'TFD.Publish.exe') -Algorithm SHA256
