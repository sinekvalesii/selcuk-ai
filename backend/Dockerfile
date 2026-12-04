FROM python:3.12-slim
# ffmpeg: medya meta verisi/işleme · tesseract: görsel OCR (Türkçe + İngilizce)
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg tesseract-ocr tesseract-ocr-tur curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
ARG WITH_SPEECH=true
COPY requirements.txt requirements-optional.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && if [ "$WITH_SPEECH" = "true" ]; then pip install --no-cache-dir -r requirements-optional.txt; fi
COPY app ./app
RUN useradd -m -u 1000 selcuk && mkdir -p /app/backend/data && chown -R selcuk /app
USER selcuk
ENV SELCUK_DATA_DIR=/app/backend/data SELCUK_WORKFLOWS_DIR=/app/storage/workflows HF_HOME=/app/backend/data/hf
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD curl -fs http://localhost:8000/api/health || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
