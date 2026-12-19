[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Stage,
    [Parameter(Mandatory)] [string] $PythonRuntime,
    [Parameter(Mandatory)] [string] $PythonDev,
    [Parameter(Mandatory)] [string] $NumPySite
)

$ErrorActionPreference = 'Stop'
$compiler = (Get-Command cl.exe).Source
$Stage = [IO.Path]::GetFullPath($Stage)
if (Test-Path -LiteralPath $Stage) { throw "The staging path already exists: $Stage" }

$plugins = Join-Path $Stage 'plugins'
$privateRuntime = Join-Path $plugins 'HeroComebackRuntime'
$tools = [IO.Directory]::CreateDirectory((Join-Path $privateRuntime 'tools')).FullName
$packages = [IO.Directory]::CreateDirectory((Join-Path $privateRuntime 'packages')).FullName
$objects = [IO.Directory]::CreateDirectory((Join-Path $Stage 'objects')).FullName

Push-Location -LiteralPath $objects
try {
    $options = @('/nologo', '/std:c++17', '/O2', '/MT', '/W4', '/WX', '/EHsc', '/utf-8', '/guard:cf', '/LD')
    & $compiler @options "$PSScriptRoot/runtime_appearance.cpp" /link "/OUT:$plugins/zzHeroComebackRuntime.dll" /DYNAMICBASE /NXCOMPAT
    if ($LASTEXITCODE) { throw 'Could not build the appearance plugin' }
    & $compiler @options "/external:I$PythonDev/include" /external:W0 "$PSScriptRoot/runtime_bridge.cpp" /link "/LIBPATH:$PythonDev/libs" "/OUT:$privateRuntime/HeroConverter.dll" /DYNAMICBASE /NXCOMPAT
    if ($LASTEXITCODE) { throw 'Could not build the converter bridge' }
} finally {
    Pop-Location
}

foreach ($name in 'python312.dll', 'python3.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'LICENSE.txt') {
    Copy-Item -LiteralPath (Join-Path $PythonRuntime $name) -Destination $privateRuntime
}
foreach ($name in 'DLLs', 'Lib') {
    $destination = [IO.Directory]::CreateDirectory((Join-Path $privateRuntime $name)).FullName
    Get-ChildItem -LiteralPath (Join-Path $PythonRuntime $name) |
        Where-Object Name -NotIn @('site-packages','__pycache__','test','tests','ensurepip','idlelib','turtledemo','tkinter') |
        Copy-Item -Recurse -Destination $destination
}
foreach ($name in 'numpy', 'numpy.libs', 'numpy-2.4.6.dist-info') {
    Copy-Item -LiteralPath (Join-Path $NumPySite $name) -Recurse -Destination $packages
}
foreach ($name in @(
    'appearance_cloth', 'appearance_model', 'appearance_skin', 'appearance_textures',
    'archive_cipher', 'build_appearance_overlay', 'build_head_overlay', 'equipment_blade', 'equipment_model',
    'equipment_route', 'find_installations', 'flower_conversion', 'inspect_source',
    'runtime_payload', 'runtime_session', 'source_avatar', 'source_catalog',
    'source_equipment', 'source_flower', 'source_parts', 'target_archive', 'target_cloth', 'target_overlay'
)) {
    Copy-Item -LiteralPath "$PSScriptRoot/$name.py" -Destination $tools
}
Copy-Item -LiteralPath "$PSScriptRoot/runtime_settings.ini" -Destination (Join-Path $plugins 'HeroComebackRuntime.ini')
Write-Output $plugins
