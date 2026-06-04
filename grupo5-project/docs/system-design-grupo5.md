# Grupo 5 - Diagrama de diseño del sistema

```mermaid
flowchart LR
    A[50+ reviews crudas JSON] --> B[Job generate_reviews.py]
    B --> C[(MinIO bucket raw-reviews)]
    C --> D[Job enrich_reviews.py]
    D --> E{Gemini API disponible?}
    E -- Si --> F[Gemini: sentiment/topic/summary/urgency]
    E -- No --> G[Fallback local auditable]
    F --> H[(MinIO bucket enriched-reviews)]
    G --> H
    H --> I[FastAPI Reviews API]
    I --> J[/reviews/product/{product_code}]
    I --> K[/reviews/sentiment/{sentiment}]
    I --> L[/reviews/topics]
    I --> M[/reviews/summary/{review_id}]
```

## Idea clave

La IA enriquece el pipeline, pero no reemplaza el pipeline. FastAPI consulta datos ya procesados y almacenados, evitando llamar a Gemini en cada request de usuario.