# Optional container (CPU). Build:  docker build -t voicegen .
# Run:    docker run -p 8790:8790 -v voicegen-data:/app/data -v voicegen-out:/app/outputs voicegen
# The image runs in web mode (rate + length limits). Set -e VOICEGEN_WEB_MODE=false for a private container.

FROM node:22-slim AS frontend
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    VOICEGEN_HOST=0.0.0.0 VOICEGEN_PORT=8790 VOICEGEN_OPEN_BROWSER=false VOICEGEN_WEB_MODE=true
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY voicegen/ voicegen/
COPY setup.py main.py ./
# download + checksum-verify the core models at build time (no network needed at run time)
RUN python -c "from pathlib import Path; from voicegen.models.registry import core_packages; \
from voicegen.models.downloader import download; \
[download(f.url, Path('models')/f.rel_path, f.size, f.checksum, f.algo) for p in core_packages() for f in p.files]"
COPY --from=frontend /fe/dist frontend/dist
RUN mkdir -p input/male input/female outputs data && useradd -m voicegen && chown -R voicegen /app
USER voicegen
EXPOSE 8790
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8790/api/health')"
CMD ["python", "-m", "uvicorn", "voicegen.api.app:app", "--host", "0.0.0.0", "--port", "8790"]
