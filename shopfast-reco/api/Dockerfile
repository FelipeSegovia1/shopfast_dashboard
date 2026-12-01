# rec-api (FastAPI) – imagen ligera linux/arm64 para ECS Fargate (Graviton)
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 MODEL_MODE=sagemaker
RUN useradd -r -u 10001 app
WORKDIR /srv
COPY api/requirements.txt .
RUN pip install -r requirements.txt
COPY src/ ./src/
COPY sagemaker/inference.py ./sagemaker/inference.py
COPY api/app/ ./api/app/
# datos para el dashboard web (catálogo, métricas del modelo y resultados de pruebas)
COPY data/raw/ ./data/raw/
COPY artifacts/ ./artifacts/
COPY results/ ./results/
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')"
WORKDIR /srv/api
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
