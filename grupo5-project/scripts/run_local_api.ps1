param(
    [int]$Port = 8020
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    throw "No existe $venvPython. Ejecuta primero setup_grupo5_completo.ps1"
}
Push-Location (Join-Path $root "reviews_api")
try {
    $env:DATA_FILE = "../data/reviews/enriched_reviews.json"
    $env:USE_MINIO = "false"
    & $venvPython -m uvicorn app.main:app --host 0.0.0.0 --port $Port --reload
} finally {
    Pop-Location
}