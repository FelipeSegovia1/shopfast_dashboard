# ShopFast · Sistema de Recomendación con IA (EP3 – Equipo 10)

ITY1102 Arquitectura de Sistemas de Inteligencia Artificial · Duoc UC
Integrantes: Ignacio Menares, Gabriel Sánchez, Felipe Segovia

Sistema de recomendación personalizada (Top‑N) para el e‑commerce ShopFast: modelo SVD híbrido
entrenado y servido en **Amazon SageMaker**, API REST **FastAPI** (Swagger en `/docs`) en **ECS Fargate**
detrás de **ALB + Nginx**, ingesta de eventos con **RabbitMQ 3.13** (contenedor en Fargate), persistencia en **RDS MySQL**,
**dashboard web** (servido por la misma API en `/`) y observabilidad en **CloudWatch**.

```
Tienda React ─HTTPS─► ALB ─► Nginx ─► rec-api (FastAPI) ─invoke_endpoint─► SageMaker endpoint (SVD)
                                         │                                      ▲
                                         └─publish─► RabbitMQ ─► event-consumer ─► RDS MySQL
Dashboard web (/) ──► /v1/dashboard/*, /v1/stats, /v1/recommendations?explain=true│
EventBridge (dom 02:00) ─► SageMaker Training Job ─► model.tar.gz en S3 ──────────┘
```

## Estructura

| Carpeta | Contenido |
|---|---|
| `data/` | `generate_dataset.py` (50k usuarios, 5k productos, ~150k interacciones, IDs anonimizados) |
| `src/reco_core/` | Modelo SVD con sesgos (NumPy) + métricas (RMSE, accuracy, precision, recall, F1, Precision@K) |
| `training/train.py` | Training job (Script Mode SageMaker) |
| `sagemaker/` | `inference.py` (handler del endpoint) y `deploy.py` (entrenamiento, endpoint y auto‑scaling) |
| `api/` | rec-api FastAPI + `Dockerfile` |
| `consumer/` | event-consumer RabbitMQ → MySQL (idempotente, DLX) + `Dockerfile` |
| `api/app/static/` | **Dashboard web** (HTML + JS, gráficos SVG propios, funciona sin internet) |
| `tests/` | 15 pruebas unitarias/integración + 8 pruebas de contrato de la API |
| `loadtest/` | `locustfile.py` |
| `bench/` | servidor y generador de carga locales usados en el informe |
| `deploy/` | `nginx.conf`, `schema.sql` |

## Ejecución local (Windows)

```powershell
py -m pip install fastapi uvicorn pydantic numpy pandas boto3 pika httpx pytest
py preparar_demo.py                     # datos + modelos v1/v2 + pruebas (results/junit.xml)
cd api
py -m uvicorn app.main:app --port 8000
```

- **Dashboard:** http://localhost:8000
- **Swagger:** http://localhost:8000/docs

Con Docker (incluye RabbitMQ, MySQL y Nginx): `docker compose up --build` → http://localhost:8080

### Secciones del dashboard

| Sección | Qué muestra | Indicador de la pauta |
|---|---|---|
| Resumen | KPIs del negocio, 6 gráficos, estado de servicios, costo AWS | IE5 |
| Recomendaciones en vivo | Flujo entrada → API → modelo → resultados, Top-N explicado, JSON de la API, registrar clic/compra | IE1, IE2, IE9 |
| Modelo de IA | Accuracy, precision, recall, F1, RMSE, MAE, Precision@10, HitRate@10, matriz de confusión, curva de entrenamiento, hiperparámetros | IE1, IE10 |
| Rendimiento y carga | p50/p95/p99, throughput y errores en vivo, códigos HTTP, simulador de carga, resultados registrados y optimización | IE4, IE10, IE11 |
| Integración y seguridad | Arquitectura, endpoints REST, mensajería RabbitMQ en vivo, pruebas de 401/422/429/fallback, costos vs presupuesto | IE4, IE6, IE7, IE8 |
| Pruebas y calidad | Casos de prueba pytest con estado, tiempo y tipo | IE10 |

Claves de demo (`API_KEYS`): `dev-key-shopfast` (uso normal), `loadtest-key` (sin rate limit, simulador de carga), `demo-ratelimit` (prueba de límite).

## Despliegue en AWS (Learner Lab)

```bash
aws s3 mb s3://shopfast-ep3-equipo10
python sagemaker/deploy.py --bucket shopfast-ep3-equipo10     # training job + endpoint + auto-scaling
# Imagen de la API
aws ecr create-repository --repository-name shopfast/rec-api
docker buildx build --platform linux/arm64 -f api/Dockerfile -t <acct>.dkr.ecr.us-east-1.amazonaws.com/shopfast/rec-api:<sha> --push .
# ECS Fargate: servicio rec-api (MODEL_MODE=sagemaker, SAGEMAKER_ENDPOINT=shopfast-reco-endpoint) detrás del ALB
```

## Consumo de la API

```bash
curl -H "x-api-key: $KEY" "https://<alb-dns>/v1/recommendations/1234?n=10&explain=true&history=15,230"
curl -X POST -H "x-api-key: $KEY" -H "Content-Type: application/json" \
     -d '{"user_hash":"ab12cd34ef56aa00","product_id":15,"type":"purchase"}' https://<alb-dns>/v1/interactions
```

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/health` | Health check (ALB) |
| GET | `/v1/recommendations/{user_id}` | Top‑N (`n`, `explain`, `history`) |
| POST | `/v1/interactions` | Registra clic/compra → RabbitMQ (202) |
| GET | `/v1/model/info` | Versión del modelo y nº de fallbacks |
| GET | `/v1/stats` | p50/p95/p99, errores (alimenta el dashboard) |

## Prueba de carga

```bash
locust -f loadtest/locustfile.py --host https://<alb-dns> --users 50 --spawn-rate 5 --run-time 5m --headless --csv results/locust
```

## URLs del sistema desplegado

| Componente | URL |
|---|---|
| API (Swagger) | `https://<alb-dns>/docs` |
| Dashboard | `https://<alb-dns>/` |
| Endpoint SageMaker | `shopfast-reco-endpoint` (us-east-1) |
