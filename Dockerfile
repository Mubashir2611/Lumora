FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements-runtime.txt .
RUN python -m pip install -r requirements-runtime.txt && \
    useradd --create-home --uid 10001 app

RUN apt-get update && \
    apt-get install --no-install-recommends -y tesseract-ocr && \
    rm -rf /var/lib/apt/lists/*

COPY --chown=app:app . /app
RUN mkdir -p /data/uploads && chown -R app:app /app /data

USER app

EXPOSE 8000 8501
