# Grupo 5 - Data Lake de Reviews Enriquecido con IA y API

## Objetivo

Este proyecto implementa un pequeño data lake para reviews de productos. Las reviews crudas se guardan en MinIO, luego un job de enriquecimiento extrae campos estructurados con Gemini o con fallback local, y finalmente FastAPI expone endpoints para consultar los datos enriquecidos.

## Arquitectura

```text
reviews.json -> raw-reviews en MinIO -> enrich_reviews.py -> enriched-reviews en MinIO -> FastAPI
```

La idea clave es que la API de IA enriquece el pipeline, pero no reemplaza el pipeline. FastAPI no llama a Gemini por cada solicitud; lee datos ya procesados.

## Estructura

```text
grupo5-project/
├── data/
│   ├── sample_reviews.jsonl
│   └── reviews/
│       ├── reviews.json
│       └── enriched_reviews.json
├── scripts/
│   ├── generate_reviews.py
│   ├── enrich_reviews.py
│   ├── upload_to_minio.py
│   ├── run_local_api.ps1
│   └── test_endpoints.ps1
├── reviews_api/
│   ├── app/
│   │   ├── main.py
│   │   └── schemas.py
│   ├── Dockerfile
│   └── requirements.txt
├── docs/
│   ├── system-design-grupo5.md
│   └── presentacion_tradeoffs.md
├── docker-compose.grupo5.yml
├── .env.example
└── README.md
```

## Configuración de API key

1. Copia `.env.example` como `.env` si no existe.
2. Edita `.env`.
3. Reemplaza:

```env
GEMINI_API_KEY=PASTE_YOUR_GEMINI_API_KEY_HERE
```

por tu API key real.

No subas `.env` a GitHub.

## Ejecutar pipeline

Desde la raíz del repo:

```powershell
pwsh -ExecutionPolicy Bypass -File .\setup_grupo5_completo.ps1
```

Con Gemini directamente:

```powershell
pwsh -ExecutionPolicy Bypass -File .\setup_grupo5_completo.ps1 -GeminiApiKey "TU_API_KEY"
```

## Levantar API local

```powershell
cd grupo5-project
.\scripts\run_local_api.ps1
```

Abrir:

```text
http://localhost:8020/docs
```

## Levantar API con Docker

```powershell
cd grupo5-project
docker compose -f docker-compose.grupo5.yml up -d --build
```

## Endpoints

```text
GET /health
GET /reviews/product/{product_code}
GET /reviews/sentiment/{sentiment}
GET /reviews/topics
GET /reviews/summary/{review_id}
GET /contracts/raw
GET /contracts/enriched
```

## Contrato raw

```json
{
  "review_id": "rev-001",
  "product_code": "S18_3029",
  "customer_id": 276,
  "rating": 4,
  "review_text": "The boat model looks beautiful, but the packaging arrived damaged.",
  "event_time": "2026-05-29T10:15:00Z"
}
```

## Contrato enriched

```json
{
  "review_id": "rev-001",
  "product_code": "S18_3029",
  "sentiment": "mixed",
  "main_topic": "packaging",
  "summary": "Customer liked the model but complained about damaged packaging.",
  "urgency": "medium",
  "confidence": 0.86,
  "model": "gemini-2.5-flash",
  "prompt_version": "v1",
  "processed_at": "2026-06-02T23:00:00Z",
  "source_object": "raw-reviews/reviews/rev-001.json",
  "raw_text_hash": "..."
}
```

## Seguridad

- `.env` contiene secretos reales y no debe subirse.
- `.env.example` documenta variables sin secretos.
- `GEMINI_API_KEY` se lee desde variable de entorno.
- Si Gemini falla, el pipeline usa fallback local para mantener continuidad.

## Tradeoffs

- Guardar raw ocupa más espacio, pero permite auditoría y reprocesamiento.
- Guardar enriched reduce latencia y costo, pero puede quedar desactualizado.
- Gemini mejora el análisis semántico, pero introduce dependencia externa.
- FastAPI es simple para consulta, pero en producción se agregaría autenticación y cache.