$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

function Find-Python {
    $candidates = @()
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand) { $candidates += $pythonCommand.Source }

    $commonPaths = @(
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "$HOME\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
    )
    $candidates += $commonPaths

    foreach ($candidate in $candidates | Select-Object -Unique) {
        if (-not (Test-Path -LiteralPath $candidate)) { continue }
        try {
            $version = & $candidate -c "import sys; print(sys.version_info.major, sys.version_info.minor)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $version -match "3 (11|12)") {
                return $candidate
            }
        } catch { }
    }
    throw "Python 3.11 or 3.12 was not found. Install it from https://www.python.org/downloads/windows/ and enable Add Python to PATH."
}

Set-Location $ProjectRoot
if (-not (Test-Path -LiteralPath $VenvPython)) {
    $Python = Find-Python
    Write-Host "Creating virtual environment with $Python"
    & $Python -m venv .venv
}

& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r requirements.txt
Write-Host "Setup complete. Run .\scripts\run_windows.ps1"
