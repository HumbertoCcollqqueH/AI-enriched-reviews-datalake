# Presentación corta - Grupo 5

---

## 1. Problema

Una empresa ecommerce recibe reviews no estructuradas. El objetivo es convertir texto libre en datos consultables: sentimiento, tema principal, resumen y urgencia.

---

## 2. Arquitectura

Reviews crudas -> MinIO raw-reviews -> Job de enriquecimiento con IA -> MinIO enriched-reviews -> FastAPI.

---

## 3. Por qué MinIO

MinIO simula object storage tipo S3. Permite separar datos crudos y datos procesados, mantener trazabilidad y reprocesar si cambia el modelo de IA.

---

## 4. Por qué guardar raw antes de IA

Guardar raw permite auditoría, recuperación ante fallos, comparación entre versiones de prompts y reprocesamiento con mejores modelos.

---

## 5. Por qué guardar enriched

La API responde rápido y no depende de llamar a Gemini en cada solicitud. Reduce costo, latencia y riesgo de caída por API externa.

---

## 6. Tradeoffs

- JSON es simple, pero menos eficiente que Parquet.
- Gemini mejora el enriquecimiento, pero puede fallar o generar respuestas inconsistentes.
- FastAPI es ideal para demo, pero en producción se agregaría cache, autenticación y monitoreo.

---

## 7. Demo

Endpoints:

- GET /health
- GET /reviews/product/S18_3029
- GET /reviews/sentiment/positive
- GET /reviews/topics
- GET /reviews/summary/rev-001