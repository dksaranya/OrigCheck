# OrigCheck — start API + React dev server (run from anywhere)
$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $ProjectRoot

$env:PYTHONPATH = $ProjectRoot.Path

Write-Host "Starting OrigCheck API on http://127.0.0.1:8000"
Start-Process powershell -ArgumentList @(
    "-NoExit", "-Command",
    "Set-Location '$($ProjectRoot.Path)'; `$env:PYTHONPATH='$($ProjectRoot.Path)'; python -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8000"
)

$WebDir = Join-Path $ProjectRoot "web"
if (-not (Test-Path (Join-Path $WebDir "node_modules"))) {
    Write-Host "Installing frontend dependencies..."
    Set-Location $WebDir
    npm install
    Set-Location $ProjectRoot
}

Write-Host "Starting OrigCheck UI on http://127.0.0.1:5173"
Start-Process powershell -ArgumentList @(
    "-NoExit", "-Command",
    "Set-Location '$WebDir'; npm run dev"
)

Write-Host ""
Write-Host "OrigCheck is starting:"
Write-Host "  UI:  http://127.0.0.1:5173"
Write-Host "  API: http://127.0.0.1:8000/docs"
