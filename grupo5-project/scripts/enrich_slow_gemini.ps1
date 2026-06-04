param([int]$MaxRpm = 1, [int]$Retries = 5, [switch]$ReprocessAll)
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
& (Join-Path $Root "scripts\enrich_live.ps1") -Provider gemini -MaxRpm $MaxRpm -Retries $Retries -ReprocessAll:$ReprocessAll -FallbackProvider local
