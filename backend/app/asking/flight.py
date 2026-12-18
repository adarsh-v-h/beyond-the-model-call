import threading
from collections.abc import Callable, Generator, Hashable

from app.asking.events import Event, Outcome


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
        call: Callable[[], Generator[Event, None, Outcome]],
    ) -> Generator[Event, None, Outcome]:
        with self._lock:
            flight = self._flights.get(key)
            outcome = find_saved() if flight is None else None
            leading = flight is None and outcome is None
            if leading:
                flight = self._flights[key] = _Flight()
        if leading:
            return (yield from self._lead(key, flight, call))
        if outcome is None:
            flight.done.wait(self._wait_seconds)
            outcome = flight.outcome or self._failed
        yield from outcome.events
        return outcome

    def _lead(
        self, key: Hashable, flight: _Flight, call: Callable[[], Generator[Event, None, Outcome]]
    ) -> Generator[Event, None, Outcome]:
        try:
            flight.outcome = yield from call()
        finally:
            with self._lock:
                del self._flights[key]
            flight.done.set()
        yield flight.outcome.events[-1]
        return flight.outcome
