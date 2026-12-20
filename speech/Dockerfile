FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UV_NO_CACHE=1
WORKDIR /srv
RUN pip install --disable-pip-version-check --no-cache-dir uv==0.13.15
RUN apt-get update && apt-get install -y --no-install-recommends espeak-ng libgomp1 ca-certificates && rm -r /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-python-downloads
ENV PATH="/srv/.venv/bin:$PATH" HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
COPY app ./app
COPY download.py ./
USER 10001:10001
EXPOSE 8001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
