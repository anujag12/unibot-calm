"""A sliding-window counter for failed logins and message rate. In memory: correct for one server process only."""

import threading
import time
from collections import defaultdict, deque


class Limiter:
    def __init__(self, maximum: int, seconds: float):
        self.maximum, self.seconds = maximum, seconds
        self.hits, self.lock = defaultdict(deque), threading.Lock()

    def _recent(self, key: str, now: float) -> deque:
        hits = self.hits[key]
        while hits and hits[0] <= now - self.seconds:
            hits.popleft()
        if not hits:
            del self.hits[key]
            return deque()
        return hits

    def wait(self, key: str, now: float = None) -> int:
        """Seconds until this key may try again; 0 means it may go ahead."""
        now = time.monotonic() if now is None else now
        with self.lock:
            hits = self._recent(key, now)
            return max(1, int(hits[0] + self.seconds - now)) if len(hits) >= self.maximum else 0

    def hit(self, key: str, now: float = None) -> None:
        now = time.monotonic() if now is None else now
        with self.lock:
            if len(self.hits) > 10_000:  # forget idle keys so that memory stays small
                for old in list(self.hits):
                    self._recent(old, now)
            self.hits[key].append(now)

    def clear(self, key: str = None) -> None:
        with self.lock:
            self.hits.clear() if key is None else self.hits.pop(key, None)
