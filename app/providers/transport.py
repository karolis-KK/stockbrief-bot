"""How the application communicates with Yahoo Finance over HTTP"""
import json
import logging
import random
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from threading import Lock

import yfinance as yf
from curl_cffi import requests
from curl_cffi.requests import exceptions

from app.config import settings

logger = logging.getLogger(__name__)


class YahooUnavailable(Exception):
    pass


# Rate limits
class RequestGate:
    """Space request starts across threads. Never sleep while holding the lock"""

    def __init__(self, per_second, clock=time.monotonic, sleep=time.sleep):
        # Time between requests
        self.interval = 1 / per_second

        self.clock = clock
        self.sleep = sleep

        # Lock shared state
        self.lock = Lock()

        # Earliest allowed start time for the next request and time until which requests are temporarily rejected
        self.next_start = self.cooldown_end = 0.0

    # Acquire permission to send a request
    def acquire(self):
        while True:
            with self.lock:
                now = self.clock()

                # Check for cooldown
                if now < self.cooldown_end:
                    raise YahooUnavailable("Yahoo cooldown active")

                # Calculate how long to wait
                wait = self.next_start - now

                # Grant permission and determine when the following request is allowed to start
                if wait <= 0:
                    self.next_start = now + self.interval
                    return
                
            # Otherwise sleep
            self.sleep(wait)

    # Activate cooldown
    def pause(self, seconds):
        with self.lock:
            self.cooldown_end = max(self.cooldown_end, self.clock() + seconds)

# Check when to retry (seconds or date)
def retry_after(value: str | None) -> float:
    # Seconds
    if value and value.isdigit():
        return max(1, int(value))

    # Date
    if value:
        try:
            return max(1, (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            pass
    return 60

# Create shared rate limiter per application process
gate = RequestGate(settings.yahoo_requests_per_second)

# Define custom timeout, retry logic, custom rate limiting
class YahooSession(requests.Session):
    # ** collects additional keyword arguments into a dict (kwargs - whats left)
    def request(self, method, url, **kwargs):
        timeout = kwargs.get("timeout") or settings.yahoo_timeout_seconds
        kwargs["timeout"] = min(timeout, settings.yahoo_timeout_seconds)
        
        # Only replay reads, including Yahoos read-only news query
        payload = kwargs.get("json")
        news = isinstance(payload, dict) and payload.get("operationName") == "FinanceTickerListNews"
        attempts = settings.yahoo_max_attempts if method.upper() == "GET" or news else 1

        for attempt in range(1, attempts + 1):
            gate.acquire()
            try:
                # Call original request implementation inherited from requests.Session (prevent recursion)
                response = super().request(method, url, **kwargs)

            # Handle errors
            except exceptions.SSLError:
                raise
            except (exceptions.ConnectionError, exceptions.Timeout, TimeoutError, ConnectionError) as error:
                reason = type(error).__name__

            # Handle HTTP respomnse
            else:
                status = response.status_code

                # Handle rate limits
                if status == 429 or (status == 503 and "Retry-After" in response.headers):
                    delay = retry_after(response.headers.get("Retry-After"))
                    gate.pause(delay)
                    # Activate shared cooldown
                    logger.warning(json.dumps(dict(event="yahoo_cooldown", status=status, seconds=delay)))

                    # Record what happened
                    raise YahooUnavailable("Provider requested a pause")
                
                # Decide whether to retry
                if status not in (408, 500, 502, 503, 504):
                    return response

                # Continue to retry
                reason = str(status)

            # No URLs, cookies, or provider error bodies in application logs
            # If exhausted attempts (default is 3), stop trying
            if attempt == attempts:
                logger.warning(json.dumps(dict(event="yahoo_failed", attempt=attempt, reason=reason)))
                raise YahooUnavailable("Provider attempts exhausted")

            # No exhaustion
            # Add jitter (initial delay of 0.5 seconds)
            delay = 0.5 * 2 ** (attempt - 1) + random.uniform(0, 0.25)
            logger.warning(json.dumps(dict(event="yahoo_retry", attempt=attempt, reason=reason, seconds=delay)))
            time.sleep(delay)

# Create shared HTTP session
_session = YahooSession(impersonate="chrome")


def yahoo_ticker(symbol: str):
    return yf.Ticker(symbol, session=_session)
