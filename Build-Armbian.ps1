param(
    [string]$Version = (Get-Date -Format 'yyyyMMdd-HHmmss'),
    [string]$OutputDir,
    [string]$Config = "$PSScriptRoot/configs/armbian/build.json",
    [switch]$NoDownload,
    [switch]$FetchOnly,
    [switch]$ReuseUpstreamImage
)
$ErrorActionPreference = 'Stop'
$taskBuildArgs = @("$PSScriptRoot/builds/armbian/src/onekey_build.py", '--config', $Config, '--version', $Version)
if ($OutputDir) { $taskBuildArgs += @('--output-dir', $OutputDir) }
if ($NoDownload) { $taskBuildArgs += '--no-download' }
if ($FetchOnly) { $taskBuildArgs += '--fetch-only' }
if ($ReuseUpstreamImage) { $taskBuildArgs += '--reuse-upstream-image' }
python @taskBuildArgs
if ($LASTEXITCODE -ne 0) { throw "Armbian build failed with exit code $LASTEXITCODE" }
