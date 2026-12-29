"""Each test class works on its own copy of a freshly built database."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "assistant")]


_MASTER = {}


def master_database() -> Path:
    """A fresh build of the demo data in a temporary folder, so tests never see tickets from real chats or load tests."""
    if not _MASTER:
        _MASTER["folder"] = tempfile.mkdtemp()
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_data.py"), _MASTER["folder"]], check=True,
                       stdout=subprocess.DEVNULL)
    return Path(_MASTER["folder"])


class DataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = master_database()
        cls.folder = tempfile.mkdtemp()
        os.environ["UNIBOT_DB"] = str(shutil.copy(source / "unibot.db", cls.folder))
        rows = re.findall(r"^\| (S\d+) \| .*? \| (\S+) \|$", (source / "DEMO_LOGINS.md").read_text(), re.M)
        cls.logins = dict(rows)

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("UNIBOT_DB", None)
        shutil.rmtree(cls.folder)


class Dispatcher:
    def __init__(self):
        self.texts = []

    def utter_message(self, text=None, **_):
        self.texts.append(text)


class Tracker:
    latest_message = {}
    events = []

    def __init__(self, sender="nobody", **slots):
        self.sender_id, self.slots = sender, slots

    def get_slot(self, name):
        return self.slots.get(name)


def run(action, tracker):
    dispatcher = Dispatcher()
    events = action.run(dispatcher, tracker, {})
    return " ".join(dispatcher.texts), {e["name"]: e["value"] for e in events}
