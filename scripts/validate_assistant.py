"""Run Rasa's own checks on flows and domain. No model or licence key is used."""

import asyncio
import inspect
import os
import sys
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1] / "assistant")

from rasa.shared.importers.importer import TrainingDataImporter  # noqa: E402
from rasa.validator import Validator  # noqa: E402


def done(value):
    return asyncio.run(value) if inspect.iscoroutine(value) else value


importer = TrainingDataImporter.load_from_config("config.yml", "domain.yml", ["data"])
validator = done(Validator.from_importer(importer))
ok = True
for check in ("verify_flows", "verify_flows_steps_against_domain"):
    result = done(getattr(validator, check)())
    print("PASS" if result else "FAIL", check)
    ok = ok and result
sys.exit(0 if ok else 1)
