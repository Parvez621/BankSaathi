from collections import deque
from contextlib import contextmanager
from time import monotonic


class ProviderBusy(Exception):
    pass


class ProviderLimit:
    def __init__(self, concurrency: int, per_minute: int, per_owner: int):
        self.concurrency = concurrency
        self.per_minute = per_minute
        self.per_owner = per_owner
        self.active = 0
        self.requests: deque[tuple[float, str]] = deque()

    @contextmanager
    def take(self, owner: str):
        # All calls run on the application's event loop. No request queues here.
        now = monotonic()
        while self.requests and now - self.requests[0][0] >= 60:
            self.requests.popleft()
        if (
            self.active >= self.concurrency
            or len(self.requests) >= self.per_minute
            or sum(previous == owner for _, previous in self.requests) >= self.per_owner
        ):
            raise ProviderBusy
        self.requests.append((now, owner))
        self.active += 1
        try:
            yield
        finally:
            self.active -= 1
