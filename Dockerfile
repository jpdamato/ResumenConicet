# The dashboard server. The data lives in a volume mounted at /data (see datos.py and README).
# (No VOLUME instruction: hosts such as Railway attach their own volumes.)
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATA_DIR=/data \
    PORT=8000

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py ./
COPY docker-entrypoint.sh ./
# Runs as root: hosted volumes (Railway's among them) are mounted owned by root.
RUN chmod +x docker-entrypoint.sh && mkdir -p /data

EXPOSE 8000
CMD ["./docker-entrypoint.sh"]
