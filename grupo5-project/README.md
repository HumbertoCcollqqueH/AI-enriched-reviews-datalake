## Data Lake de Reviews Enriquecido con IA y API

## 1. Descripción general

Este proyecto implementa un prototipo local de **Data Lake para reviews de productos**, enriquecido con Inteligencia Artificial y expuesto mediante una API REST.

El flujo principal consiste en almacenar reviews crudas en **MinIO**, procesarlas con **Gemini API** para extraer información estructurada y consultar los resultados mediante **FastAPI** y un **dashboard web**.

La idea central del proyecto es que la IA **enriquece el pipeline de datos**, pero no reemplaza el pipeline. Es decir, FastAPI no llama a Gemini en cada solicitud del usuario, sino que consulta datos previamente procesados y almacenados.

---

## 2. Tecnologías utilizadas

| Tecnología   | Uso en el proyecto                                      |
| ------------ | ------------------------------------------------------- |
| Python       | Scripts de generación, enriquecimiento y carga de datos |
| MinIO        | Object storage local compatible con S3                  |
| Gemini API   | Enriquecimiento de texto con IA                         |
| FastAPI      | API REST para consultar reviews enriquecidas            |
| Docker       | Levantamiento local de servicios                        |
| PowerShell   | Automatización de ejecución en Windows                  |
| JSON / JSONL | Formato de almacenamiento de reviews                    |

---

## 3. Arquitectura del proyecto

```text
reviews.json
   ↓
Bucket raw-reviews en MinIO
   ↓
Job de enriquecimiento con Gemini
   ↓
Bucket enriched-reviews en MinIO
   ↓
FastAPI
   ↓
Dashboard web y endpoints REST
```

El diseño separa claramente tres zonas:

1. **Datos crudos:** reviews originales sin modificar.
2. **Proceso de enriquecimiento:** job que usa Gemini para extraer campos estructurados.
3. **Datos enriquecidos:** resultados listos para consulta desde API y dashboard.

---

## 4. Resultado final

El prototipo final quedó operativo con:

| Indicador                      |                         Resultado |
| ------------------------------ | --------------------------------: |
| Reviews crudas                 |                                50 |
| Reviews enriquecidas           |                                50 |
| Reviews confirmadas con Gemini |                                50 |
| Pendientes de enriquecimiento  |                                 0 |
| Buckets en MinIO               | `raw-reviews`, `enriched-reviews` |
| API local                      |           `http://localhost:8020` |
| Dashboard                      | `http://localhost:8020/dashboard` |

---

## 5. Estructura del proyecto

```text
grupo5-project/
├── data/
│   ├── sample_reviews.jsonl
│   ├── reviews/
│   │   ├── reviews.json
│   │   └── enriched_reviews.json
│   └── runtime/
│       ├── enrichment_status.json
│       └── enrichment_events.jsonl
├── scripts/
│   ├── generate_reviews.py
│   ├── enrich_reviews.py
│   ├── enrich_gemini_6h.py
│   ├── run_gemini_6h.ps1
│   ├── upload_to_minio.py
│   ├── run_local_api.ps1
│   ├── test_endpoints.ps1
│   └── check_dashboard.ps1
├── reviews_api/
│   ├── app/
│   │   ├── main.py
│   │   └── schemas.py
│   ├── Dockerfile
│   └── requirements.txt
├── docs/
│   ├── system-design-grupo5.md
│   ├── presentacion_tradeoffs.md
│   └── gemini6h_dashboard_live.md
├── docker-compose.grupo5.yml
├── requirements.txt
├── .env.example
└── README.md
```

---

## 6. Requisitos previos

Antes de ejecutar el proyecto, se necesita tener instalado:

* Docker Desktop
* Python 3.10 o superior
* PowerShell
* Navegador web
* API key de Gemini

En Windows, se recomienda ejecutar PowerShell como administrador si Docker o los scripts presentan restricciones.

---

## 7. Configuración de variables de entorno

El archivo `.env` contiene variables de configuración del proyecto.

Ruta principal:

```text
grupo5-project\.env
```

Debe existir una variable llamada:

```env
GEMINI_API_KEY=TU_API_KEY_REAL_DE_GEMINI
```

También se puede usar `.env.example` como plantilla:

```env
MINIO_ENDPOINT=localhost:9100
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
RAW_BUCKET=raw-reviews
ENRICHED_BUCKET=enriched-reviews
GEMINI_API_KEY=PASTE_YOUR_GEMINI_API_KEY_HERE
```

Importante:

* No subir `.env` a GitHub.
* Subir solo `.env.example`.
* No colocar la API key directamente dentro del código fuente.

---

## 8. Cómo levantar todo el proyecto

### 8.1 Abrir Docker Desktop

Primero abrir Docker Desktop y esperar hasta que esté en estado **Running**.

---

### 8.2 Levantar MinIO

Desde PowerShell:

```powershell
cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\min_io"
docker compose up -d
```

MinIO se visualiza en:

```text
http://localhost:9101
```

Credenciales locales:

```text
Usuario: minioadmin
Contraseña: minioadmin
```

Buckets esperados:

```text
raw-reviews
enriched-reviews
```

---

### 8.3 Levantar API y dashboard del Grupo 5

Desde PowerShell:

```powershell
cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\grupo5-project"
docker compose -f docker-compose.grupo5.yml up -d
```

Verificar contenedor:

```powershell
docker ps
```

Debe aparecer el contenedor:

```text
grupo5-reviews-api
```

---

## 9. Links principales

| Uso                         | URL                                              |
| --------------------------- | ------------------------------------------------ |
| Dashboard principal         | http://localhost:8020/dashboard                  |
| Swagger / documentación API | http://localhost:8020/docs                       |
| Health check                | http://localhost:8020/health                     |
| Datos del dashboard en JSON | http://localhost:8020/api/dashboard              |
| Temas detectados            | http://localhost:8020/reviews/topics             |
| Reviews por producto        | http://localhost:8020/reviews/product/P001       |
| Reviews positivas           | http://localhost:8020/reviews/sentiment/positive |
| Reviews negativas           | http://localhost:8020/reviews/sentiment/negative |
| Reviews mixtas              | http://localhost:8020/reviews/sentiment/mixed    |
| Resumen de review           | http://localhost:8020/reviews/summary/rev-001    |
| Debug de rutas internas     | http://localhost:8020/debug/paths                |
| Consola MinIO               | http://localhost:9101                            |

---

## 10. Verificación rápida

Para verificar que la API está funcionando:

```powershell
Invoke-RestMethod http://localhost:8020/health
```

Resultado esperado:

```text
status           : ok
service          : grupo5-reviews-api
total_reviews    : 50
gemini_confirmed : 50
pending_gemini   : 0
```

Para verificar métricas completas del dashboard:

```powershell
Invoke-RestMethod http://localhost:8020/api/dashboard
```

Resultado esperado:

```text
total_reviews       : 50
enriched_rows       : 50
gemini_confirmed    : 50
pending_gemini      : 0
provider_counts     : @{gemini=50}
```

---

## 11. Ejecución del enriquecimiento con Gemini

El enriquecimiento ya fue realizado correctamente y el resultado final quedó con 50 reviews confirmadas con Gemini.

Si se desea volver a ejecutar el enriquecimiento, primero verificar que `GEMINI_API_KEY` esté configurada en `.env`.

Luego ejecutar:

```powershell
cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\grupo5-project"
.\scripts\run_gemini_6h.ps1 -MaxHours 6 -DelaySeconds 20 -Target 50 -RetriesPerModel 1
```

Este proceso utiliza modelos Gemini disponibles para completar las reviews pendientes. Durante el desarrollo se usaron modelos como:

```text
gemini-2.5-flash
gemini-3.1-flash-lite
```

La estrategia aplicada fue usar una prioridad de modelos Gemini para mejorar la resiliencia ante límites de frecuencia o disponibilidad temporal.

---

## 12. Subir datos a MinIO

Si se desea volver a cargar los datos crudos y enriquecidos a MinIO:

```powershell
cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\grupo5-project"
.\.venv\Scripts\python.exe .\scripts\upload_to_minio.py
```

Esto carga:

```text
reviews.json → raw-reviews
enriched_reviews.json → enriched-reviews
```

---

## 13. Endpoints implementados

| Endpoint                              | Descripción                                      |
| ------------------------------------- | ------------------------------------------------ |
| `GET /health`                         | Verifica estado del servicio y conteo de reviews |
| `GET /reviews/product/{product_code}` | Consulta reviews enriquecidas por producto       |
| `GET /reviews/sentiment/{sentiment}`  | Filtra reviews por sentimiento                   |
| `GET /reviews/topics`                 | Lista los temas principales detectados           |
| `GET /reviews/summary/{review_id}`    | Devuelve resumen de una review específica        |
| `GET /api/dashboard`                  | Devuelve métricas agregadas para el dashboard    |
| `GET /dashboard`                      | Interfaz web local para visualizar resultados    |
| `GET /debug/paths`                    | Muestra rutas internas usadas por la API         |

---

## 14. Contrato de review cruda

Ejemplo de entrada raw:

```json
{
  "review_id": "rev-001",
  "product_code": "P010",
  "customer_id": 276,
  "rating": 4,
  "review_text": "The product is good, but the shipping experience was slow.",
  "event_time": "2026-05-29T10:15:00Z"
}
```

Campos principales:

| Campo          | Descripción                      |
| -------------- | -------------------------------- |
| `review_id`    | Identificador único de la review |
| `product_code` | Código del producto evaluado     |
| `customer_id`  | Identificador del cliente        |
| `rating`       | Calificación del cliente         |
| `review_text`  | Texto original de la review      |
| `event_time`   | Fecha y hora del evento          |

---

## 15. Contrato de review enriquecida

Ejemplo de salida enriched:

```json
{
  "review_id": "rev-001",
  "product_code": "P010",
  "sentiment": "mixed",
  "main_topic": "shipping",
  "summary": "The product is good, but the shipping experience was slow.",
  "urgency": "low",
  "confidence": 0.98,
  "provider": "gemini",
  "model": "gemini-2.5-flash",
  "prompt_version": "v1",
  "processed_at": "2026-06-03T04:29:12Z",
  "source_object": "raw-reviews/reviews/rev-001.json",
  "raw_text_hash": "23c637d907eef624"
}
```

Campos generados por IA:

| Campo            | Descripción                                                   |
| ---------------- | ------------------------------------------------------------- |
| `sentiment`      | Sentimiento detectado: positive, negative o mixed             |
| `main_topic`     | Tema principal: quality, shipping, packaging, price o general |
| `summary`        | Resumen breve de la review                                    |
| `urgency`        | Nivel de urgencia: low, medium o high                         |
| `confidence`     | Nivel de confianza estimado                                   |
| `provider`       | Proveedor de IA utilizado                                     |
| `model`          | Modelo Gemini usado para el enriquecimiento                   |
| `prompt_version` | Versión del prompt                                            |
| `processed_at`   | Fecha de procesamiento                                        |
| `source_object`  | Ruta del objeto raw original                                  |
| `raw_text_hash`  | Hash del texto original para auditoría                        |

---

## 16. Dashboard

El dashboard permite visualizar:

* Total de reviews.
* Reviews enriquecidas.
* Reviews confirmadas con Gemini.
* Reviews pendientes.
* Distribución de sentimientos.
* Temas principales.
* Conteo por producto.
* Tabla de reviews enriquecidas.
* Eventos del proceso de enriquecimiento.

URL:

```text
http://localhost:8020/dashboard
```

---

## 17. Evidencias recomendadas para el informe

Para documentar el proyecto, se recomienda capturar:

1. Dashboard final.
2. Swagger UI con endpoints.
3. MinIO con bucket `raw-reviews`.
4. MinIO con bucket `enriched-reviews`.
5. Resultado de `/health`.
6. Resultado de `/api/dashboard`.

Comandos útiles:

```powershell
Invoke-RestMethod http://localhost:8020/health
Invoke-RestMethod http://localhost:8020/api/dashboard
```

---

## 18. Seguridad

Buenas prácticas aplicadas:

* La API key de Gemini se lee desde `.env`.
* `.env` no debe subirse a GitHub.
* `.env.example` documenta variables sin exponer secretos.
* El pipeline registra proveedor, modelo, fecha de procesamiento y hash del texto original.
* La API consulta datos ya procesados y no expone la API key.

---

## 19. Tradeoffs técnicos

| Decisión                | Ventaja                                           | Limitación                                           |
| ----------------------- | ------------------------------------------------- | ---------------------------------------------------- |
| Guardar raw y enriched  | Permite auditoría y reprocesamiento               | Usa más almacenamiento                               |
| Usar MinIO              | Simula un Data Lake compatible con S3             | Requiere levantar servicio local                     |
| Usar Gemini             | Extrae información estructurada desde texto libre | Depende de cuota y disponibilidad                    |
| Guardar salida enriched | Reduce latencia y dependencia externa             | Puede requerir reprocesamiento si cambia el criterio |
| Usar FastAPI            | Rápido, claro y con Swagger automático            | En producción requeriría seguridad adicional         |
| Usar JSON               | Simple y fácil de inspeccionar                    | Menos eficiente para grandes volúmenes               |

---

## 20. Apagar el proyecto

Para detener la API del Grupo 5:

```powershell
cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\grupo5-project"
docker compose -f docker-compose.grupo5.yml down
```

Para detener MinIO:

```powershell
cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\min_io"
docker compose down
```

---

## 21. Comandos rápidos

Levantar todo:

```powershell
cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\min_io"
docker compose up -d

cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\grupo5-project"
docker compose -f docker-compose.grupo5.yml up -d

Start-Process "http://localhost:8020/dashboard"
Start-Process "http://localhost:8020/docs"
Start-Process "http://localhost:9101"
```

Verificar:

```powershell
Invoke-RestMethod http://localhost:8020/health
Invoke-RestMethod http://localhost:8020/api/dashboard
```

Apagar:

```powershell
cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\grupo5-project"
docker compose -f docker-compose.grupo5.yml down

cd "F:\Upeu-2026\Mineria de datos\Docerk\data_engineering_course_lab2-main\min_io"
docker compose down
```

---

## 22. Conclusión

El proyecto implementa correctamente un prototipo local de Data Lake enriquecido con IA para reviews de productos. Se almacenaron 50 reviews crudas en MinIO, se enriquecieron 50 reviews con Gemini y se expusieron los resultados mediante FastAPI y un dashboard web. La arquitectura permite trazabilidad, auditoría, reprocesamiento y consulta eficiente de datos ya enriquecidos.
