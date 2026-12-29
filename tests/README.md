# Tests

Do the setup in [`docs/SETUP.md`](../docs/SETUP.md) first. Run all commands in the project folder.

The two browser checks need Chromium once: `PLAYWRIGHT_BROWSERS_PATH="$PWD/.playwright" .venv-app/bin/playwright install chromium`.
```bash
.venv/bin/python -m unittest discover -s tests/unit
.venv-app/bin/python -m unittest discover -s tests/app
.venv/bin/python scripts/check_data.py
.venv/bin/python scripts/validate_assistant.py
.venv-app/bin/python scripts/evaluate.py --name local   # test conversations, needs the services running
.venv-app/bin/python scripts/evaluate.py --folder tests/regression --name regression   # conversations that once failed
PLAYWRIGHT_BROWSERS_PATH="$PWD/.playwright" .venv-app/bin/python scripts/ui_checks.py   # page checks, needs the services
.venv-app/bin/python scripts/browser_checks.py speech.wav photo.png   # voice, photo and safety checks, with your own files
```
The first four are also set up to run on every push (`.github/workflows/checks.yml`). How to write test conversations:
`tests/conversations/README.md`. The load test is in `tests/load/` and
needs one more package: `uv pip install --python .venv-app/bin/python locust==2.48.0`.
