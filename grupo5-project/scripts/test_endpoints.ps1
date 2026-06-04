param(
    [string]$BaseUrl = "http://localhost:8020"
)
$ErrorActionPreference = "Continue"
$paths = @(
    "/health",
    "/docs",
    "/reviews/product/S18_3029",
    "/reviews/sentiment/positive",
    "/reviews/sentiment/negative",
    "/reviews/sentiment/mixed",
    "/reviews/topics",
    "/reviews/summary/rev-001",
    "/contracts/raw",
    "/contracts/enriched"
)
foreach ($p in $paths) {
    $url = "$BaseUrl$p"
    try {
        $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 10
        Write-Host "[OK] $url -> HTTP $($r.StatusCode)" -ForegroundColor Green
    } catch {
        Write-Host "[FAIL] $url -> $($_.Exception.Message)" -ForegroundColor Red
    }
}