# Laboratorio de Ingenieria de Datos 2: Pipelines Locales Batch y Streaming

Este repositorio contiene un laboratorio local de ingenieria de datos para
ensenar pipelines batch y streaming para sistemas de recomendacion.

![Diagrama de diseno del sistema](docs/system-design.svg)

El laboratorio replica patrones comunes de ingenieria de datos en la nube usando
servicios locales con Docker:

- Amazon RDS MySQL como base de datos operacional de origen.
- ETL batch estilo Spark para preparar datos.
- Amazon S3 como data lake y destino de recomendaciones.
- Amazon RDS PostgreSQL con `pgvector` como base de datos vectorial.
- Servicios HTTP para inferencia de modelo y transformacion de streaming.
- Un broker compatible con Kafka para el pipeline de streaming.

El objetivo es que todo el flujo se pueda ejecutar en cualquier maquina con
Docker y Docker Compose, siguiendo el mismo estilo practico de
`data-engineering-lab-1`.

## Arquitectura Local Objetivo

```text
Batch path:

MySQL classicmodels + ratings
  -> local ETL job
  -> MinIO data lake
  -> Parquet training dataset

Streaming path:

event producer
  -> local stream broker
  -> stream processor
  -> recommendation API
  -> PostgreSQL + pgvector
  -> MinIO recommendations output
```

## Mapeo de Nube a Local

| Servicio estilo nube | Reemplazo local | Carpeta |
| --- | --- | --- |
| Amazon RDS MySQL | Contenedor MySQL | `db/` |
| Batch ETL job | Contenedor PySpark ETL | `etl/` |
| Amazon S3 data lake | MinIO | `min_io/` |
| RDS PostgreSQL + pgvector | Contenedor PostgreSQL con pgvector | `vector_db/` |
| Funcion de inferencia de modelo | Servicio FastAPI de recomendaciones | `recommendation_api/` |
| Kinesis Data Streams / Firehose | Redpanda, Kafka o broker local compatible | `streaming_broker/` |
| Funcion de transformacion de stream | Procesador Python de streaming | `stream_processor/` |
| Actividad simulada de la plataforma | Productor de eventos en Python | `event_producer/` |

## Estructura de Carpetas

```text
.
├── db/                     # Base de datos local MySQL de origen.
├── etl/                    # Pipeline batch local que reemplaza AWS Glue.
├── event_producer/         # Actividad simulada de usuarios en tiempo real.
├── min_io/                 # Almacenamiento local compatible con S3.
├── ml-artifacts/           # Copia local de artefactos ML descargados.
├── recommendation_api/     # API local de modelo/recomendaciones que reemplaza inference Lambda.
├── stream_processor/       # Job de transformacion streaming que reemplaza transformation Lambda.
├── streaming_broker/       # Servicio local de streaming.
└── vector_db/              # Servicio PostgreSQL + pgvector.
```

## Principios de Diseno

1. Construir un componente a la vez.
2. Hacer que cada servicio se pueda ejecutar con Docker Compose desde su propia carpeta.
3. Preferir datasets pequenos e inspeccionables para los estudiantes.
4. Mantener la historia de negocio: recomendaciones de productos usando datos de clientes, productos, ratings y navegacion.
5. Mantener el contraste arquitectonico entre batch y streaming.
6. Mantener claros los contratos de datos entre servicios.

## Plan de Implementacion

### Fase 1: Base de Datos de Origen

Crea el servicio local de MySQL en `db/`.

Entradas necesarias:

- Dump SQL de `classicmodels`.
- Definicion y datos de la tabla `ratings`.

El archivo `db/classicmodels_lab2.sql` contiene el esquema y los datos de
origen, incluida la tabla requerida `ratings`.

Resultado esperado:

```text
MySQL container running classicmodels with:
- customers
- products
- orders
- orderdetails
- ratings
```

Ejecutalo con:

```bash
cd db
docker-compose up -d --build
```

Conectate desde tu maquina host en el puerto `3307`:

```bash
mysql --host=127.0.0.1 --port=3307 --user=admin --password=adminpwrd classicmodels
```

### Fase 2: Object Storage

Crea el servicio MinIO en `min_io/`.

Buckets a crear:

- `classicmodels-lab2`
- `ml-artifacts`
- `recommendations`

Proposito:

- `classicmodels-lab2`: salida del ETL batch.
- `ml-artifacts`: embeddings, archivos del modelo, scalers y artefactos exportados.
- `recommendations`: salida del pipeline de streaming.

Ejecutalo antes del ETL porque el ETL escribe salida Parquet en MinIO:

```bash
cd min_io
docker-compose up -d
```

Verificalo en la consola web de MinIO:

```text
URL: http://localhost:9101
Username: minioadmin
Password: minioadmin
```

Abre el bucket `ml-artifacts` y confirma que contiene las carpetas iniciales:

```text
embeddings/
model/
scalers/
```

### Fase 3: Batch ETL

Crea el servicio ETL local en `etl/`.

El job ETL batch lee:

- `classicmodels.products`
- `classicmodels.customers`
- `classicmodels.ratings`

Luego crea un dataset de entrenamiento con features de clientes, features de
productos y `productRating`.

Reemplazo local:

- Job en Python o PySpark.
- Lee desde MySQL local.
- Escribe Parquet en MinIO.
- Mantiene particionamiento por `customerNumber` si es util para la leccion.

Salida esperada:

```text
s3a://classicmodels-lab2/ratings_ml_training/customerNumber=<number>/...
```

Ejecutalo despues de que MySQL y MinIO esten corriendo:

```bash
cd etl
docker-compose up --build etl-driver
```

Nota de red:

El contenedor ETL necesita alcanzar el contenedor MySQL. En algunos entornos de
Docker, especialmente Docker nativo en Linux, `host.docker.internal` puede no
resolver igual que en Docker Desktop. Si el ETL no puede conectarse a MySQL, usa
el DNS interno de contenedores de Docker:

```text
classicmodels-lab2-mysql:3306
```

Eso significa que los contenedores hablan con MySQL usando el nombre del
contenedor y el puerto interno de MySQL. La maquina host todavia puede conectarse
por el puerto publicado:

```text
127.0.0.1:3307
```

Verificalo en la consola web de MinIO:

```text
http://localhost:9101
```

Abre el bucket `classicmodels-lab2` y revisa que existan:

```text
ratings_ml_training/
_SUCCESS
customerNumber=<number>/
```

Las carpetas exactas `customerNumber=<number>/` dependen de los datos de origen,
pero su presencia confirma que Spark escribio archivos Parquet particionados
para entrenamiento.

### Fase 4: Base de Datos Vectorial

Crea la base de datos vectorial local en `vector_db/`.

En un flujo real, un cientifico de datos entrena un modelo de recomendacion fuera
de este laboratorio de infraestructura. Ese modelo entrenado produce embeddings
para usuarios y productos. Nuestra tarea de ingenieria de datos es tomar esos
archivos de embeddings exportados y cargarlos en PostgreSQL con `pgvector`, para
que la aplicacion pueda ejecutar busquedas de similitud para recomendaciones.

Reemplazo local:

- Contenedor PostgreSQL con `pgvector`.
- Tablas equivalentes a:
  - `item_emb`
  - `user_emb`

Entradas necesarias:

- `item_embeddings.csv`
- `user_embeddings.csv`

PostgreSQL en la nube puede importar desde object storage con extensiones
especificas del proveedor. Localmente esto se maneja con un loader de Python.

Ejecutalo despues de que MinIO este corriendo y el bucket `ml-artifacts` haya
sido inicializado:

```bash
cd vector_db
docker-compose up -d --build
```

El loader importa los embeddings y luego termina. PostgreSQL queda corriendo.

Verifica la importacion desde tu maquina host:

```bash
psql --host=127.0.0.1 --port=5433 --username=postgres --dbname=recommender
```

Password:

```text
postgrespwrd
```

Luego ejecuta:

```sql
SELECT COUNT(*) FROM item_emb;
SELECT COUNT(*) FROM user_emb;
```

### Fase 5: Recommendation API

Crea la API local de recomendaciones en `recommendation_api/`.

Este servicio expone endpoints estilo inferencia de modelo para el pipeline de
streaming.

Los sistemas modernos de recomendacion suelen representar usuarios y productos
como vectores, tambien llamados embeddings. Un vector es una lista de numeros que
captura patrones aprendidos sobre un usuario o producto. Los productos con
vectores similares se tratan como productos similares, y los usuarios cuyos
vectores estan cerca de vectores de productos son buenos candidatos para
recomendaciones.

En este laboratorio, la API le pide a `pgvector` que compare embeddings. Por
ejemplo:

```text
GET /items_from_item?item_id=S10_1678&limit=5
```

devuelve productos con vectores cercanos al producto `S10_1678`.

La respuesta incluye:

```json
{
  "id": "S72_1253",
  "score": 0.864779877779838,
  "distance": 0.15636363159526157
}
```

Significado:

- `id`: codigo del producto recomendado o similar.
- `distance`: que tan lejos esta este vector de producto del vector consultado. Una distancia menor significa mayor similitud.
- `score`: un valor mas amigable calculado a partir de la distancia con `1 / (1 + distance)`. Un score mas alto significa mayor similitud.

Entonces, un producto con `distance = 0.15` recibe un score mas alto que un
producto con `distance = 0.37`, porque esta mas cerca en el espacio vectorial.

La Lambda de transformacion espera estos endpoints:

```text
POST /user_embeddings
POST /items_from_user?limit=5
GET  /items_from_item?item_id=<product_code>&limit=5
```

Primera version posible:

- Usar embeddings simulados simples y deterministicos.
- Consultar `pgvector` para obtener items similares.
- Devolver JSON con la misma forma esperada por el stream processor.

Version posterior:

- Cargar los artefactos reales del modelo si estan disponibles.
- Cargar scalers y pesos del modelo desde `ml-artifacts/` o MinIO.

Ejecutalo despues de que la base de datos vectorial este corriendo:

```bash
cd recommendation_api
docker-compose up -d --build
```

La API estara disponible en:

```text
http://localhost:8000
```

Verificala con:

```bash
curl http://localhost:8000/health
```

Tambien puedes abrir la documentacion interactiva:

```text
http://localhost:8000/docs
```

### Fase 6: Streaming Pipeline

Crea el servicio de streaming en `streaming_broker/`.

Este servicio es el buffer de eventos entre la aplicacion que produce actividad
de usuarios y el procesador que genera recomendaciones. Sin un broker, el
productor y el procesador tendrian que estar en linea exactamente al mismo
tiempo y llamarse directamente. Con un broker, los eventos de usuario se escriben
en un topic, se mantienen en orden y son consumidos de forma independiente por el
stream processor.

En el diseno del sistema, este es el inicio del camino de streaming:

```text
event producer
  -> Redpanda topic: user-activity
  -> stream processor
  -> recommendation API
  -> MinIO recommendations output
```

Reemplazo local:

- Redpanda de un solo nodo compatible con Kafka.
- Contenedor de inicializacion de topic.
- Acceso desde host por `localhost:19092`.
- Acceso desde servicios Docker por `redpanda:9092`.

Topic:

```text
user-activity
```

Ejecutalo con:

```bash
cd streaming_broker
docker-compose up -d
```

Verifica que Redpanda este corriendo:

```bash
docker ps --filter name=lab2-redpanda
```

Verifica que el topic se haya creado:

```bash
docker exec -it lab2-redpanda rpk topic list
```

Deberias ver:

```text
user-activity
```

Prueba opcional end-to-end del broker:

```bash
docker exec -i lab2-redpanda rpk topic produce user-activity <<'EOF'
{"customer_number":103,"city":"Nantes","country":"France","credit_limit":21000,"browse_history":[{"product_code":"S10_1678"}]}
EOF
```

Luego consume un mensaje desde el inicio:

```bash
docker exec -it lab2-redpanda rpk topic consume user-activity --num 1 --offset start
```

### Fase 7: Event Producer

Crea el generador de eventos en `event_producer/`.

Este servicio simula la actividad que normalmente vendria de usuarios
interactuando con un sitio web o app movil de productos. Por ejemplo, un cliente
abre una pagina, ve un producto, agrega algo al carrito o navega varias paginas
de productos en una sesion. En un sistema real, esas interacciones de
frontend/backend emitirian eventos. En este laboratorio, el event producer genera
esos eventos para que los estudiantes puedan ver funcionando el pipeline de
streaming.

Comportamiento local:

- Lee clientes reales desde MySQL.
- Lee codigos de productos reales desde MySQL.
- Publica eventos JSON al topic `user-activity` de Redpanda.
- Provee endpoints HTTP para iniciar, detener, inspeccionar y producir un evento.

Simula eventos de una plataforma de ventas como:

- visualizaciones de productos
- historial de navegacion
- acciones de agregar al carrito
- actividad de sesion de cliente

El esquema del evento debe incluir suficientes campos para el stream processor:

```json
{
  "customer_number": 103,
  "city": "Nantes",
  "country": "France",
  "credit_limit": 21000,
  "browse_history": [
    {"product_code": "S10_1678"}
  ],
  "event_time": "2026-05-26T12:00:00Z"
}
```

Ejecutalo con:

```bash
cd event_producer
docker-compose up -d --build
```

La API de control esta disponible en:

```text
http://localhost:8010/docs
```

Comandos utiles:

```bash
curl http://localhost:8010/health
curl http://localhost:8010/status
curl http://localhost:8010/sample_event
```

Publica un evento de actividad de usuario:

```bash
curl -X POST http://localhost:8010/produce_once
```

Inicia la produccion continua de eventos cada 5 segundos:

```bash
curl -X POST http://localhost:8010/start \
  -H "Content-Type: application/json" \
  -d '{"interval_seconds": 5}'
```

Deten la produccion continua de eventos:

```bash
curl -X POST http://localhost:8010/stop
```

Verifica que los eventos esten llegando a Redpanda:

```bash
docker exec -it lab2-redpanda rpk topic consume user-activity --num 1 --offset start
```

### Fase 8: Stream Processor

Crea el stream processor en `stream_processor/`.

Este reemplaza la Lambda de transformacion.

En un sistema de producto en produccion, este componente normalmente enviaria
las recomendaciones calculadas de vuelta al sitio web, app movil, API backend,
cache u otra capa de serving para que el usuario vea productos recomendados casi
en tiempo real. En este laboratorio local, escribimos los registros enriquecidos
de recomendaciones en MinIO. Eso hace que el resultado sea facil de
inspeccionar, reproducir y discutir sin construir una experiencia frontend
completa de recomendaciones.

Responsabilidades:

- Consumir eventos desde el broker local de streaming.
- Llamar a la API local de recomendaciones.
- Agregar `recommended_items` y `similar_items`.
- Escribir eventos enriquecidos en el bucket `recommendations` de MinIO.
- Imprimir un resumen legible de recomendaciones en vivo con nombres de productos.

Ejecutalo con:

```bash
cd stream_processor
docker-compose up -d --build
docker logs -f lab2-stream-processor
```

Cuando todo el camino de streaming funciona, los logs deben mostrar un resumen
legible por cada evento de actividad de usuario consumido. Esta es la vista
amigable para el aula del flujo de recomendaciones: el procesador recibe un
evento de navegacion, pide sugerencias de productos a la recommendation API,
enriquece el evento con esas recomendaciones y escribe el registro JSON final en
MinIO.

Ejemplo de salida:

```text
========================================================================
[2026-05-29T17:58:28.216847+00:00] Customer 276 from North Sydney, Australia | product_view
Visited / browsed products:
  1. 1999 Yamaha Speed Boat (S18_3029, Ships)
  2. 1937 Lincoln Berline (S18_1342, Vintage Cars)
  3. 1965 Aston Martin DB5 (S18_1589, Classic Cars)

Recommended for this user:
  1. 1992 Porsche Cayenne Turbo Silver (S24_4048, Classic Cars) score=0.650
  2. 2002 Chevy Corvette (S24_3432, Classic Cars) score=0.624
  3. 1958 Chevy Corvette Limited Edition (S24_2840, Classic Cars) score=0.617
  4. 1960 BSA Gold Star DBD34 (S24_2000, Motorcycles) score=0.609
  5. American Airlines: B767-300 (S700_1691, Planes) score=0.606

Similar to: 1999 Yamaha Speed Boat (S18_3029)
  1. 2003 Harley-Davidson Eagle Drag Bike (S10_4698, Motorcycles) score=0.752
  2. 1948 Porsche Type 356 Roadster (S18_3685, Classic Cars) score=0.728
  3. 1974 Ducati 350 Mk3 Desmo (S32_4485, Motorcycles) score=0.723
  4. 1982 Camaro Z28 (S700_2824, Classic Cars) score=0.719
  5. 1961 Chevrolet Impala (S24_4620, Classic Cars) score=0.711

Wrote enriched event to MinIO: s3://recommendations/year=2026/month=05/day=29/hour=17/a60071d9-e698-4bc4-8abc-401045803cca.json
========================================================================
```

Como leer esta salida:

- La primera linea identifica el cliente, ubicacion y tipo de evento consumido desde Redpanda.
- `Visited / browsed products` muestra los productos que dispararon la solicitud de recomendacion.
- `Recommended for this user` usa el embedding del cliente para encontrar productos que coinciden con el perfil del usuario.
- `Similar to` usa el embedding del producto visitado para encontrar productos cercanos en el espacio vectorial.
- `score` es el puntaje de similitud devuelto por la recommendation API. Scores mas altos significan coincidencias mas fuertes.
- La ultima linea confirma que el evento enriquecido fue escrito en el bucket `recommendations` de MinIO, particionado por tiempo del evento.
