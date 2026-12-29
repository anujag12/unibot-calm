#!/usr/bin/env bash
# Start the image/voice service and the web page on this computer only. Rasa runs separately (scripts/rasa.sh).
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"; cd "$root"
export VISION_BACKEND="${VISION_BACKEND:-ollama}" STT_BACKEND="${STT_BACKEND:-whisper}"
.venv-app/bin/uvicorn vision.service:app --host 127.0.0.1 --port 8000 --no-access-log &
trap 'kill $!' EXIT
.venv-app/bin/uvicorn webapp.server:app --host 127.0.0.1 --port 8501 --no-access-log
