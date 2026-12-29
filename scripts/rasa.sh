#!/usr/bin/env bash
# Usage: scripts/rasa.sh <local|hosted> <train|inspect|run> [extra rasa options]
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
mode="${1:?local or hosted}"; command="${2:?train, inspect or run}"; shift 2
[ -f "$root/.env" ] || { echo "Create .env from .env.example first"; exit 1; }
set -a; . "$root/.env"; set +a
export UNIBOT_CONVERSATION_DB="${UNIBOT_CONVERSATION_DB:-$root/data/conversation.db}"
cd "$root/assistant"
# The web app is the only intended client, so listen on this computer only (a container sets RASA_HOST).
[ "$command" = run ] && set -- -i "${RASA_HOST:-127.0.0.1}" "$@"
exec "$root/.venv/bin/rasa" "$command" --endpoints "endpoints.$mode.yml" "$@"
