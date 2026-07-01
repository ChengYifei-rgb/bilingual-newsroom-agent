$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $VenvPython)) {
    & (Join-Path $PSScriptRoot "setup_windows.ps1")
}

Set-Location $ProjectRoot
& $VenvPython -m streamlit run app\ui\streamlit_app.py `
    --server.address 127.0.0.1 `
    --server.port 8501 `
    --browser.gatherUsageStats false
