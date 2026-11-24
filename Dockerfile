# --- 1. build the React frontend ---
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- 2. API + ML runtime (serves the built app from frontend/dist) ---
FROM python:3.11-slim
WORKDIR /app
# SBERT weights are not in git and torch is not installed: similarity uses TF-IDF + Word2Vec
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 USE_TF=0 LOAD_SBERT=false
# Fit a 512 MB instance: few malloc arenas, single-threaded BLAS/OpenMP (XGBoost, numpy), a small request pool
ENV MALLOC_ARENA_MAX=2 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 THREADPOOL_SIZE=4
COPY backend/requirements-deploy.txt backend/requirements-deploy.txt
RUN pip install --no-cache-dir -r backend/requirements-deploy.txt \
 && python -m spacy download en_core_web_sm \
 && python -c "import nltk; [nltk.download(p, download_dir='/app/.nltk_data', quiet=True) for p in ('stopwords','wordnet','omw-1.4','punkt_tab')]"
COPY backend backend
COPY models models
COPY --from=web /web/dist frontend/dist
COPY database database
WORKDIR /app/backend
EXPOSE 8000
# Render (and most hosts) pass the port to listen on in $PORT
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
