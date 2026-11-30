$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
$priorHookPath=& git config --local --get core.hooksPath
if($priorHookPath -and $priorHookPath -ne '.githooks'){throw 'Preserve the existing hook configuration and merge explicitly.'}
& git config --local core.hooksPath .githooks
if($LASTEXITCODE -ne 0){throw 'Could not configure the local repository hook.'}
Write-Output 'Repository hook configured for this local repository only.'
