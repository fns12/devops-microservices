FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py wsgi.py ./

ENV APP_VERSION=1.0 \
    ANALYSIS_ROUNDS=150000
EXPOSE 5002

# One worker with threads keeps the Prometheus metrics in a single process
CMD ["gunicorn", "--workers", "1", "--threads", "4", "--bind", "0.0.0.0:5002", "wsgi:app"]
