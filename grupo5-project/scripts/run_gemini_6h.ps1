param(
    [int]$MaxHours = 6,
    [int]$DelaySeconds = 8,
    [string]$Models = "",
    [int]$Target = 50,
    [int]$RetriesPerModel = 2
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

Write-Host "[INFO] Ejecutando enrichment Gemini-only hasta $MaxHours horas" -ForegroundColor Cyan
Write-Host "[INFO] Dashboard: http://localhost:8020/dashboard" -ForegroundColor Cyan
Write-Host "[INFO] No se usara OpenAI ni fallback local para marcar pendientes como Gemini." -ForegroundColor Cyan

$argsList = @(
    "scripts\enrich_gemini_6h.py",
    "--max-hours", "$MaxHours",
    "--delay-seconds", "$DelaySeconds",
    "--target", "$Target",
    "--retries-per-model", "$RetriesPerModel"
)
if ($Models -and $Models.Trim().Length -gt 0) {
    $argsList += @("--models", $Models)
}

& $python @argsList
$code = $LASTEXITCODE
Write-Host "[INFO] enrich_gemini_6h.py termino con codigo $code" -ForegroundColor Cyan

if (Test-Path "scripts\upload_to_minio.py") {
    Write-Host "[INFO] Subiendo estado final a MinIO..." -ForegroundColor Cyan
    & $python "scripts\upload_to_minio.py"
}

exit $code