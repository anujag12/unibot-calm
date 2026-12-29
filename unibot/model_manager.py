"""Load a model only when it is needed, unload it when idle, and run one heavy job at a time."""

import gc
import threading
import time

HEAVY_JOB = threading.Lock()  # shared by every managed model in this process


class ManagedModel:
    def __init__(self, loader, idle_seconds: float = 300, clock=time.monotonic):
        self._loader, self._idle, self._clock = loader, idle_seconds, clock
        self._model, self._last_used = None, 0.0

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def run(self, job):
        """Call job(model). Waits while another heavy job is running."""
        with HEAVY_JOB:
            if self._model is None:
                self._model = self._loader()
            try:
                return job(self._model)
            finally:
                self._last_used = self._clock()

    def unload_if_idle(self) -> bool:
        if not HEAVY_JOB.acquire(blocking=False):
            return False  # never unload while a job is running
        try:
            if self._model is None or self._clock() - self._last_used < self._idle:
                return False
            self._model = None
            gc.collect()
            return True
        finally:
            HEAVY_JOB.release()
