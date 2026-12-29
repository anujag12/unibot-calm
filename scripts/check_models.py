"""Ask each configured model one short question, through the same code path Rasa uses.

Needs no Rasa licence. Start Ollama first.
Settings come from assistant/endpoints.*.yml and .env. Keys are never printed.
"""

import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
env = ROOT / ".env"
for line in env.read_text().splitlines() if env.exists() else []:
    key, sep, value = line.partition("=")
    if sep and not key.strip().startswith("#") and value.strip():
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))

os.environ.setdefault("UNIBOT_CONVERSATION_DB", str(ROOT / "data" / "conversation.db"))  # named in the files, not used here
from rasa.shared.utils.llm import llm_factory, resolve_model_client_config  # noqa: E402
from rasa.shared.utils.yaml import read_yaml_file  # noqa: E402

NEEDS = {"local": ("LOCAL_MODEL", "LOCAL_API_BASE"), "hosted": ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN")}

for mode, needed in NEEDS.items():
    missing = [name for name in needed if not os.getenv(name)]
    if missing:
        print(f"{mode}: skipped, set {', '.join(missing)} in .env")
        continue
    try:
        groups = read_yaml_file(ROOT / "assistant" / f"endpoints.{mode}.yml")["model_groups"]
        config = resolve_model_client_config({"model_group": "conversation_llm"}, "check_models", groups)
        client = llm_factory(config, {"provider": "openai", "model": "unused"})
        started = time.perf_counter()
        reply = client.completion(["Reply with the single word: ready"]).choices[0]
        print(f"{mode}: OK in {time.perf_counter() - started:.1f}s -> {reply.strip()[:80]!r}")
    except Exception as error:
        print(f"{mode}: FAILED ({type(error).__name__}) {str(error)[:200]}")
