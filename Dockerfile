# docker build --target app .   /   docker build --target assistant .   for compose.yml, and --target cloud for one container online.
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

# Everything in one container for the online demo: cloud model, trained assistant, fresh invented data, voice model.
# It contains Rasa's licensed software, so never publish the image. The licence is needed for the training, but is not stored:
#   docker build --target cloud --secret id=rasa_license,src=<file with the key> -t unibot-cloud .
FROM assistant AS cloud
USER root
WORKDIR /srv
COPY requirements-app.txt .
RUN uv venv /srv/app-env && VIRTUAL_ENV=/srv/app-env uv pip install --no-cache -r requirements-app.txt
COPY webapp/ webapp/
COPY vision/ vision/
COPY scripts/build_data.py scripts/policy_pages.py scripts/cloud.sh scripts/
RUN mkdir -p data models && chown -R unibot data models
USER unibot
ENV UNIBOT_HTTPS=1 UNIBOT_SHARED=1 VISION_BACKEND=stub STT_BACKEND=whisper \
    UNIBOT_DELETE_AFTER_HOURS=24 UNIBOT_CONVERSATION_DB=/srv/data/conversation.db
RUN python scripts/build_data.py
RUN --mount=type=secret,id=rasa_license,uid=10001 cd assistant && \
    RASA_LICENSE="$(cat /run/secrets/rasa_license)" CLOUDFLARE_ACCOUNT_ID=unused CLOUDFLARE_API_TOKEN=unused rasa train --endpoints endpoints.hosted.yml
RUN /srv/app-env/bin/python -c "from vision.service import WhisperSpeech; WhisperSpeech()"
ENV HF_HUB_OFFLINE=1
EXPOSE 8501
CMD ["bash", "scripts/cloud.sh"]
