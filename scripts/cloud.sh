#!/usr/bin/env bash
# Start all of UniBot in one container (see the "cloud" part of the Dockerfile). Needs RASA_LICENSE, CLOUDFLARE_ACCOUNT_ID
# and CLOUDFLARE_API_TOKEN, and for the privacy page UNIBOT_OPERATOR (your name) and UNIBOT_CONTACT (an email or a web page).
# If one part stops, the container stops, and the hosting service starts a new one.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${RASA_LICENSE:?is missing}" "${CLOUDFLARE_ACCOUNT_ID:?is missing}" "${CLOUDFLARE_API_TOKEN:?is missing}"
: "${UNIBOT_OPERATOR:?is missing}" "${UNIBOT_CONTACT:?is missing}"   # no public page without a privacy notice
app="${UNIBOT_APP_ENV:-/srv/app-env}/bin/uvicorn"
trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
trap 'exit 0' TERM INT

(cd assistant && exec "${RASA_BIN:-rasa}" run -i 127.0.0.1 --endpoints endpoints.hosted.yml) & rasa=$!
"$app" vision.service:app --host 127.0.0.1 --port 8000 --no-access-log &

# The web page opens last, so the hosting service sends no visitor before the assistant can answer.
until curl -fs -o /dev/null -m 2 http://127.0.0.1:5005/; do
  kill -0 "$rasa" 2>/dev/null || { echo "The assistant did not start"; exit 1; }
  sleep 1
done
# Only the hosting service's own proxy can reach this port, so its address headers are trusted.
"$app" webapp.server:app --host 0.0.0.0 --port 8501 --no-access-log --proxy-headers --forwarded-allow-ips '*' & web=$!
echo "UniBot is ready"
while kill -0 "$rasa" 2>/dev/null && kill -0 "$web" 2>/dev/null; do sleep 2 & wait $!; done
echo "One part has stopped"; exit 1
