FROM python:3.10-slim

WORKDIR /app

# Backend + worker share the same app code
COPY backend/requirements.txt /app/backend-requirements.txt
COPY worker/requirements.txt /app/worker-requirements.txt

RUN pip install --no-cache-dir -r /app/backend-requirements.txt \
    && pip install --no-cache-dir -r /app/worker-requirements.txt

COPY backend/app /app/app
COPY worker/redis_worker.py /app/worker/redis_worker.py

ENV PYTHONPATH=/app

CMD ["python", "worker/redis_worker.py"]
