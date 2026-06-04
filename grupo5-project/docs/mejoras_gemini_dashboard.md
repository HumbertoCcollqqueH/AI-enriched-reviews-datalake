# Mejoras Grupo 5: Gemini lento + dashboard

## Que cambia

1. `scripts/enrich_reviews.py` ahora respeta rate limits de Gemini.
2. Mantiene los registros que ya fueron enriquecidos por Gemini.
3. Reintenta cuando aparece error 429 y espera segun `retryDelay`.
4. Si Gemini vuelve a fallar, usa fallback local para no romper el pipeline.
5. `reviews_api/app/main.py` ahora incluye `/dashboard` y `/dashboard/data`.

## Comandos recomendados

```powershell
cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\grupo5-project"
.\scripts\enrich_slow_gemini.ps1 -MaxRpm 4
```

Con cuota de 5 RPM, usa `-MaxRpm 4` para dejar margen.
Para intentar llegar de 17 a 50, ejecuta el comando varias veces; el script conserva los ya hechos con Gemini e intenta solo los faltantes.

## Visualizacion web

- Dashboard: http://localhost:8020/dashboard
- Swagger: http://localhost:8020/docs
- Health: http://localhost:8020/health
- Producto ejemplo: http://localhost:8020/reviews/product/S18_3029
- Temas: http://localhost:8020/reviews/topics
