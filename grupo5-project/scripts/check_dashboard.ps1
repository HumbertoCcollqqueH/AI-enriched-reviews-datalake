$ErrorActionPreference = "Stop"
Write-Host "Probando API Grupo 5..." -ForegroundColor Cyan
$health = Invoke-RestMethod http://localhost:8020/health
$dash = Invoke-RestMethod http://localhost:8020/api/dashboard
Write-Host "Health:" -ForegroundColor Green
$health | Format-List
Write-Host "Dashboard resumen:" -ForegroundColor Green
$dash | Select-Object total_reviews,enriched_rows,gemini_confirmed,pending_gemini,local,legacy_unknown,pending_rows | Format-List
Start-Process "http://localhost:8020/dashboard?ts=$(Get-Date -Format yyyyMMddHHmmss)"