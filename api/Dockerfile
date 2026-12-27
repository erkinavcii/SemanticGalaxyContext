# Semantic Galaxy mobil API (PLAN_MOBIL M3.3). Repo kökünden derlenir:
#   docker build -f api/Dockerfile -t semantic-galaxy-api .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf \
    CACHE_DIR=/data/cache \
    DATA_BACKEND=supabase

WORKDIR /app
COPY api/requirements.txt api/requirements.txt
RUN pip install -r api/requirements.txt

COPY src/ src/
COPY api/ api/

# Model imaj derlenirken indirilir; konteyner açılışta ağa çıkmaz.
RUN python -c "from src.onnx_encoder import download_model_files as d; from src.categories import KATEGORI_REPO, KATEGORI_DOSYA; print(d(), d(KATEGORI_REPO, KATEGORI_DOSYA))"

RUN useradd --create-home --uid 10001 galaxy \
    && mkdir -p /data/cache \
    && chown -R galaxy:galaxy /data /opt/hf
USER galaxy

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
