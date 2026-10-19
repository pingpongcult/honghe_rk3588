param(
    [ValidateSet('ubuntu','fnnas','both')][string]$Distro = 'ubuntu',
    [string]$Version = (Get-Date -Format 'yyyyMMdd-HHmmss'),
    [string]$OutputDir,
    [string]$Config,
    [switch]$NoDownload,
    [switch]$FetchOnly
)
$ErrorActionPreference = 'Stop'
if ($Distro -eq 'both' -and $Config) { throw 'Use separate Ubuntu and FnNAS configs; -Config cannot be combined with -Distro both.' }
$taskBuildParameters = @{ Version = $Version; NoDownload = $NoDownload; FetchOnly = $FetchOnly }
if ($OutputDir) { $taskBuildParameters.OutputDir = $OutputDir }
if ($Config) {
    # Translate historical root configs to their independent counterparts.
    $taskConfigPath = [IO.Path]::GetFullPath($Config)
    $taskLegacyConfigDir = [IO.Path]::GetFullPath("$PSScriptRoot/configs")
    if ([IO.Path]::GetDirectoryName($taskConfigPath) -eq $taskLegacyConfigDir) {
        $taskConfigName = [IO.Path]::GetFileName($taskConfigPath)
        if ($Distro -eq 'ubuntu' -and $taskConfigName -eq 'build.json') {
            $taskConfigPath = "$PSScriptRoot/configs/ubuntu/stable.json"
        } elseif ($Distro -eq 'fnnas') {
            $taskConfigName = $taskConfigName -replace '^fnnas-', ''
            $taskConfigPath = "$PSScriptRoot/configs/fnnas/$taskConfigName"
        }
    }
    $taskBuildParameters.Config = $taskConfigPath
}
if ($Distro -eq 'ubuntu' -or $Distro -eq 'both') { & "$PSScriptRoot/Build-Ubuntu.ps1" @taskBuildParameters }
if ($Distro -eq 'fnnas' -or $Distro -eq 'both') { & "$PSScriptRoot/Build-FnNAS.ps1" @taskBuildParameters }
