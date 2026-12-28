from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future
from threading import Lock
from time import monotonic

from app.schemas.market import StockSummary

class QuoteCache:
    """Share completed quotes and in progress lookups within one process"""

    def __init__(self, ttl_seconds: int, max_size: int, clock=monotonic):
        self._ttl = ttl_seconds
        self._max_size = max_size
        # Read elapsed time when needed
        self._clock = clock

        # Each provider symbol maps to (expiry time, quote)
        # Keep the least recently used entry first and the most recent last (tuple - LRU)
        self._entries: OrderedDict[str, tuple[float, StockSummary]] = OrderedDict()

        # Each lookup in progress has one Future shared by callers for that symbol
        # The first caller (the owner) will fill it with either a quote or an error
        self._pending: dict[str, Future[StockSummary]] = {}

        # One lock protects both dictionaries across all symbols in this cache
        self._lock = Lock()

    def get_or_load(self, key: str, load: Callable[[str], StockSummary]) -> StockSummary:
        with self._lock:
            # Check the cache and claim any missing lookup under the same lock
            entry = self._entries.get(key)
            if entry is not None:
                expires_at, quote = entry
                if self._clock() < expires_at:
                    # A hit updates recency without extending the expiry time
                    self._entries.move_to_end(key)
                    return quote
                # The old quote has expired. Treat this as a miss
                del self._entries[key]

            # If a lookup already exists, keep a reference to its Future
            pending = self._pending.get(key)
            owner = pending is None
            if owner:
                # Register our Future before releasing the lock so others can join
                pending = Future()
                self._pending[key] = pending

        # Waiting and network calls must leave the lock free for other symbols
        if not owner:
            # Block only this worker thread until the owner supplies a quote or an exception
            return pending.result()

        try:
            # Only the owner calls the provider. Other symbols can load in parallel
            quote = load(key)
            with self._lock:
                # Start the TTL when the completed quote enters the cache
                self._entries[key] = (self._clock() + self._ttl, quote)
                if len(self._entries) > self._max_size:
                    # At capacity, evict the least recently used quote
                    self._entries.popitem(last=False)
            # Publish the result to all callers waiting on this Future
            pending.set_result(quote)
            return quote
        except BaseException as error:
            # Wake all waiters even if the loading thread is interrupted
            pending.set_exception(error)
            # The owner also needs to see the original error
            raise
        finally:
            with self._lock:
                # After a failure, the next caller can try again because no failed quote was cached.
                del self._pending[key]
