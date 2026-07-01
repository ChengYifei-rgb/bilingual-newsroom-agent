$ErrorActionPreference = "Stop"

$ProjectRoot = [System.IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$BuildDir = Join-Path $ProjectRoot "build"
$DistDir = Join-Path $ProjectRoot "dist"
$ReleaseDir = Join-Path $ProjectRoot "release"
$PortableDir = Join-Path $DistDir "BilingualNewsroomAgent"
$ReleaseZip = Join-Path $ReleaseDir "BilingualNewsroomAgent-Windows-x64.zip"

function Assert-ProjectChild([string] $Path) {
    $FullPath = [System.IO.Path]::GetFullPath($Path)
    $Prefix = $ProjectRoot.TrimEnd('\') + '\'
    if (-not $FullPath.StartsWith($Prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to modify a path outside the project: $FullPath"
    }
    return $FullPath
}

if (-not (Test-Path -LiteralPath $VenvPython)) {
    & (Join-Path $PSScriptRoot "setup_windows.ps1")
}

Set-Location $ProjectRoot
& $VenvPython -m pip install -r requirements-build.txt

foreach ($directory in @($BuildDir, $DistDir)) {
    $SafeDirectory = Assert-ProjectChild $directory
    if (Test-Path -LiteralPath $SafeDirectory) {
        Remove-Item -LiteralPath $SafeDirectory -Recurse -Force
    }
}

& $VenvPython -m PyInstaller `
    --noconfirm `
    --clean `
    --distpath $DistDir `
    --workpath $BuildDir `
    (Join-Path $ProjectRoot "packaging\BilingualNewsroomAgent.spec")
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE."
}

if (-not (Test-Path -LiteralPath (Join-Path $PortableDir "BilingualNewsroomAgent.exe"))) {
    throw "PyInstaller completed without producing the expected executable."
}

Copy-Item -LiteralPath (Join-Path $ProjectRoot "packaging\PORTABLE_README.txt") `
    -Destination (Join-Path $PortableDir "README.txt") -Force
Copy-Item -LiteralPath (Join-Path $ProjectRoot "LICENSE") `
    -Destination (Join-Path $PortableDir "LICENSE.txt") -Force

$SafeReleaseDir = Assert-ProjectChild $ReleaseDir
if (-not (Test-Path -LiteralPath $SafeReleaseDir)) {
    New-Item -ItemType Directory -Path $SafeReleaseDir | Out-Null
}
if (Test-Path -LiteralPath $ReleaseZip) {
    Remove-Item -LiteralPath $ReleaseZip -Force
}
Compress-Archive -Path (Join-Path $PortableDir "*") -DestinationPath $ReleaseZip -CompressionLevel Optimal

Write-Host "Executable: $(Join-Path $PortableDir 'BilingualNewsroomAgent.exe')"
Write-Host "Release ZIP: $ReleaseZip"
Get-Item -LiteralPath (Join-Path $PortableDir "BilingualNewsroomAgent.exe"), $ReleaseZip |
    Select-Object FullName, Length, LastWriteTime
