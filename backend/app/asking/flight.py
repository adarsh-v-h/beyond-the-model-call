import threading
from collections.abc import Callable, Hashable

from app.asking.events import Outcome


class _Flight:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.outcome: Outcome | None = None


class SingleFlight:
    def __init__(self, wait_seconds: float, failed: Outcome) -> None:
        self._wait_seconds = wait_seconds
        self._failed = failed
        self._flights: dict[Hashable, _Flight] = {}
        self._lock = threading.Lock()

    def run(
        self,
        key: Hashable,
        find_saved: Callable[[], Outcome | None],
        call: Callable[[], Outcome],
    ) -> Outcome:
        with self._lock:
            running = self._flights.get(key)
            if running is None:
                saved = find_saved()
                if saved is not None:
                    return saved
                flight = self._flights[key] = _Flight()
        if running is not None:
            running.done.wait(self._wait_seconds)
            return running.outcome or self._failed
        try:
            flight.outcome = call()
            return flight.outcome
        finally:
            with self._lock:
                del self._flights[key]
            flight.done.set()
