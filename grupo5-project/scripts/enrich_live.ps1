param(
    [ValidateSet("gemini", "openai", "auto", "local")]
    [string]$Provider = "auto",
    [int]$MaxRpm = 1,
    [int]$Retries = 5,
    [switch]$ReprocessAll,
    [ValidateSet("local", "openai", "gemini", "none")]
    [string]$FallbackProvider = "local"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

$env:AI_PROVIDER = $Provider
$env:AI_FALLBACK_PROVIDER = $FallbackProvider
$env:ENRICH_MAX_RPM = [string]$MaxRpm
$env:ENRICH_RETRIES = [string]$Retries
if ($ReprocessAll) {
    $env:ENRICH_ONLY_MISSING = "false"
} else {
    $env:ENRICH_ONLY_MISSING = "true"
}
$env:ENRICH_SAVE_EACH = "1"

$python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

Write-Host "[INFO] Enrichment live: provider=$Provider fallback=$FallbackProvider max_rpm=$MaxRpm retries=$Retries" -ForegroundColor Cyan
Write-Host "[INFO] Dashboard: http://localhost:8020/dashboard" -ForegroundColor Cyan
& $python ".\scripts\enrich_reviews.py"
