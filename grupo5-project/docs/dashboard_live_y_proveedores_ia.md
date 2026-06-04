# Grupo 5 - Dashboard live y proveedores IA

## Que cambio este parche

- El enriquecimiento guarda `enriched_reviews.json` despues de cada review.
- Tambien escribe `enrichment_status.json` y `enrichment_events.jsonl`.
- El dashboard consulta `/api/dashboard` cada 2 segundos.
- Docker monta `./data` como `/data`, por eso el dashboard puede ver cambios en vivo.
- Se soportan proveedores: `gemini`, `openai`, `auto` y `local`.

## Comandos

```powershell
cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\grupo5-project"

# Gemini muy lento para no chocar con free tier
.\scripts\enrich_live.ps1 -Provider gemini -MaxRpm 1 -Retries 5

# OpenAI, si configuraste OPENAI_API_KEY en .env
.\scripts\enrich_live.ps1 -Provider openai -MaxRpm 20 -Retries 3

# Modo auto: Gemini -> OpenAI -> local, segun claves disponibles
.\scripts\enrich_live.ps1 -Provider auto -MaxRpm 5 -Retries 3 -FallbackProvider openai
```

## Web

- Dashboard: http://localhost:8020/dashboard
- Swagger: http://localhost:8020/docs
- Estado: http://localhost:8020/health
- Debug paths: http://localhost:8020/debug/paths

## Nota sobre Gemini

Si aparece `429 RESOURCE_EXHAUSTED`, no es un bug del proyecto: es limite de cuota/rate limit. Baja `-MaxRpm` o reintenta mas tarde.
