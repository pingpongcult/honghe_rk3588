param(
    [string]$Version = (Get-Date -Format 'yyyyMMdd-HHmmss'),
    [string]$OutputDir,
    [string]$Config = "$PSScriptRoot/configs/fnnas/build.json",
    [switch]$NoDownload,
    [switch]$FetchOnly,
    [ValidateSet('raw', 'gzip')]
    [string]$Transfer = 'raw'
)
$ErrorActionPreference = 'Stop'
$taskBuildArgs = @("$PSScriptRoot/builds/fnnas/src/onekey_build.py", '--distro', 'fnnas', '--version', $Version, '--config', $Config)
$taskBuildArgs += @('--transfer', $Transfer)
if ($OutputDir) { $taskBuildArgs += @('--output-dir', $OutputDir) }
if ($NoDownload) { $taskBuildArgs += '--no-download' }
if ($FetchOnly) { $taskBuildArgs += '--fetch-only' }
python @taskBuildArgs
if ($LASTEXITCODE -ne 0) { throw "FnNAS build failed with exit code $LASTEXITCODE" }
