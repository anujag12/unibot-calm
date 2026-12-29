"""Image and voice service: suggests the item and damage in a photo, and turns speech into text. Nothing is stored.

The model loads on the first photo and unloads after idle time. VISION_BACKEND=stub recognises nothing (the student types
the details); VISION_BACKEND=ollama uses a local vision model.
"""

import asyncio
import base64
import io
import json
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

import requests
from fastapi import FastAPI, HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from unibot.model_manager import ManagedModel

MAX_BYTES, MAX_PIXELS = 4 * 1024 * 1024, 25_000_000
MAX_AUDIO = 4 * 1024 * 1024


class StubBackend:
    def analyze(self, image) -> dict:
        return {"item": "", "damage": ""}


class OllamaBackend:
    """Asks a local vision model (through Ollama) for the item and the damage. Ollama unloads it after idle time."""

    PROMPT = ("This photo may show broken or damaged equipment or furniture on a university campus. "
              'Reply with JSON only: {"item": "<the object, 1-3 words>", "damage": "<what is wrong, under 12 words>"}. '
              'If you cannot tell, use empty strings.')

    def __init__(self):
        self.url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/chat"
        self.model = os.environ.get("VISION_MODEL", "qwen3.5:4b-mlx")

    def analyze(self, image) -> dict:
        buffer = io.BytesIO()
        image.thumbnail((896, 896))
        image.save(buffer, format="JPEG")
        reply = requests.post(self.url, timeout=120, json={
            "model": self.model, "stream": False, "think": False, "format": "json", "keep_alive": "2m",
            "options": {"temperature": 0},
            "messages": [{"role": "user", "content": self.PROMPT,
                          "images": [base64.b64encode(buffer.getvalue()).decode()]}]})
        reply.raise_for_status()
        try:
            data = json.loads(reply.json()["message"]["content"])
            return {"item": str(data.get("item", ""))[:80], "damage": str(data.get("damage", ""))[:200]}
        except (ValueError, AttributeError, KeyError):
            return {"item": "", "damage": ""}


BACKENDS = {"stub": StubBackend, "ollama": OllamaBackend}
NAME = os.environ.get("VISION_BACKEND", "stub")
model = ManagedModel(BACKENDS[NAME], idle_seconds=float(os.environ.get("VISION_IDLE_SECONDS", 300)))


class StubSpeech:
    def transcribe(self, path: str) -> str:
        return ""


class WhisperSpeech:
    """Small local speech-to-text model. The files are kept in the project's models/ folder."""

    def __init__(self):
        from faster_whisper import WhisperModel
        folder = os.environ.get("STT_DIR") or str(Path(__file__).resolve().parents[1] / "models" / "whisper")
        self.model = WhisperModel(os.environ.get("STT_MODEL", "base.en"), device="cpu", compute_type="int8",
                                  download_root=folder)

    def transcribe(self, path: str) -> str:
        segments, _ = self.model.transcribe(path, beam_size=1, vad_filter=True, language="en")
        return " ".join(segment.text.strip() for segment in segments).strip()


SPEECH = {"stub": StubSpeech, "whisper": WhisperSpeech}
speech = ManagedModel(SPEECH[os.environ.get("STT_BACKEND", "stub")],
                      idle_seconds=float(os.environ.get("VISION_IDLE_SECONDS", 300)))


@asynccontextmanager
async def lifespan(_):
    async def unload_loop():
        while True:
            await asyncio.sleep(15)
            model.unload_if_idle()
            speech.unload_if_idle()

    task = asyncio.create_task(unload_loop())
    yield
    task.cancel()


app = FastAPI(title="UniBot image service", lifespan=lifespan)


def read_image(data: bytes) -> Image.Image:
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(413, "The photo must be 4 MB or smaller")
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in {"PNG", "JPEG"}:
                raise HTTPException(415, "Use a PNG or JPEG photo")
            if image.width * image.height > MAX_PIXELS:
                raise HTTPException(413, "The photo has too many pixels")
            image.draft("RGB", (1600, 1600))  # decode large JPEG photos at a reduced size
            image = ImageOps.exif_transpose(image)
            image.thumbnail((1600, 1600))
            return image.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(415, "That file is not a readable photo")


@app.get("/health")
def health():
    return {"backend": NAME, "loaded": model.loaded, "speech_loaded": speech.loaded}


@app.post("/analyze")
async def analyze(file: UploadFile):
    image = read_image(await file.read(MAX_BYTES + 1))
    return await run_in_threadpool(model.run, lambda backend: backend.analyze(image))


@app.post("/transcribe")
async def transcribe(file: UploadFile):
    data = await file.read(MAX_AUDIO + 1)
    if not data or len(data) > MAX_AUDIO:
        raise HTTPException(413, "The recording must be 4 MB or smaller")
    with tempfile.NamedTemporaryFile(suffix=".audio") as handle:
        handle.write(data)
        handle.flush()
        try:
            text = await run_in_threadpool(speech.run, lambda backend: backend.transcribe(handle.name))
        except Exception:
            raise HTTPException(415, "That recording could not be read")
    return {"text": text}
