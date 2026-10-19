param(
    [string]$Version = (Get-Date -Format 'yyyyMMdd-HHmmss'),
    [string]$OutputDir,
    [string]$Config = "$PSScriptRoot/configs/ubuntu/stable.json",
    [switch]$NoDownload,
    [switch]$FetchOnly
)
$ErrorActionPreference = 'Stop'
$taskBuildArgs = @("$PSScriptRoot/builds/ubuntu/src/onekey_build.py", '--distro', 'ubuntu', '--version', $Version, '--config', $Config)
if ($OutputDir) { $taskBuildArgs += @('--output-dir', $OutputDir) }
if ($NoDownload) { $taskBuildArgs += '--no-download' }
if ($FetchOnly) { $taskBuildArgs += '--fetch-only' }
python @taskBuildArgs
if ($LASTEXITCODE -ne 0) { throw "Ubuntu build failed with exit code $LASTEXITCODE" }
