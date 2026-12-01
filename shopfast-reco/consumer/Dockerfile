FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN useradd -r -u 10001 app && pip install pika==1.3.2 pymysql==1.1.1
WORKDIR /srv
COPY consumer/worker.py .
USER 10001
CMD ["python", "worker.py"]
