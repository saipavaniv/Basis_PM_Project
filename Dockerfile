# Basis API. CPU-only, light embedding backend (fastembed/ONNX) to keep the image small.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 EMBEDDING_BACKEND=fastembed BASIS_DATA_DIR=/data
WORKDIR /app
COPY requirements-light.txt .
RUN pip install --no-cache-dir -r requirements-light.txt "psycopg[binary]>=3.1"
COPY basis ./basis
COPY config ./config
COPY research ./research
COPY migrations ./migrations
COPY alembic.ini .
VOLUME ["/data"]
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "basis.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
