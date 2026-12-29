[CmdletBinding()]
param(
    [ValidateRange(1,65535)] [int]$Port = 5026,
    [ValidateSet('zh','en')] [string]$Lang,
    [switch]$Cpu,
    [switch]$Cuda,
    [switch]$Build,
    [switch]$Check,
    [switch]$Open,
    [switch]$Once,
    [string]$DataDir
)
$ErrorActionPreference = 'Stop'
$launch = @()
if ($PSBoundParameters.ContainsKey('Port')) { $launch += @('-Port', "$Port") }
if ($Check) { $launch += '-Check' }
if ($Lang) { $launch += @('-Lang', $Lang) }
if ($Cpu) { $launch += '-Cpu' }
if ($Cuda) { $launch += '-Cuda' }
if ($Build) { $launch += '-Build' }
if ($Once) { $launch += '-Once' }
if (!$Open) { $launch += '-NoBrowser' }
if ($DataDir) {
    $launch += @('-DataDir', $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($DataDir))
}
& (Join-Path $PSScriptRoot 'RoadLens-ALPR.cmd') @launch
if ($LASTEXITCODE) { throw "RoadLens-ALPR stopped with code $LASTEXITCODE." }
