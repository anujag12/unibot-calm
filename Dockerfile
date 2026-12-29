# Two images from one file: docker build --target app .   /   docker build --target assistant .
FROM python:3.11-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home --uid 10001 unibot
WORKDIR /srv

FROM base AS app
COPY requirements-app.txt .
RUN pip install --no-cache-dir -r requirements-app.txt
COPY unibot/ unibot/
COPY webapp/ webapp/
COPY vision/ vision/
COPY data/docs/ data/docs/
USER unibot
CMD ["uvicorn", "webapp.server:app", "--host", "0.0.0.0", "--port", "8501", "--no-access-log"]

FROM base AS assistant
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
# CPU build of torch: the search embeddings are small, and the default Linux build adds gigabytes of GPU libraries.
RUN pip install --no-cache-dir uv
COPY requirements.txt .
RUN UV_TORCH_BACKEND=cpu uv pip install --system --no-cache -r requirements.txt
COPY unibot/ unibot/
COPY assistant/ assistant/
COPY data/docs/ data/docs/
RUN mkdir -p assistant/.rasa assistant/models && chown -R unibot assistant
USER unibot
WORKDIR /srv/assistant
CMD ["sh", "-c", "exec rasa run -i 0.0.0.0 --endpoints endpoints.${UNIBOT_MODE:-local}.yml"]
