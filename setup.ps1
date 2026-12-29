[CmdletBinding()]
param(
    [switch]$Cuda,
    [ValidateSet('zh','en')] [string]$Lang,
    [switch]$Cpu,
    [switch]$Once,
    [string]$PythonPath
)
$ErrorActionPreference = 'Stop'
$launch = @('-Setup')
if ($Cuda) { $launch += '-Cuda' }
if ($Lang) { $launch += @('-Lang', $Lang) }
if ($Cpu) { $launch += '-Cpu' }
if ($Once) { $launch += '-Once' }
if ($PythonPath) {
    & $PythonPath (Join-Path $PSScriptRoot 'tools\launch.py') @launch
} else {
    & (Join-Path $PSScriptRoot 'RoadLens-ALPR.cmd') @launch
}
if ($LASTEXITCODE) { throw "Installation failed with code $LASTEXITCODE." }
