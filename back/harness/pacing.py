"""Bound concurrent calls and space starts per Harbor event loop."""
import asyncio
import random
import time
import weakref
from email.utils import parsedate_to_datetime

from openai import APIConnectionError, InternalServerError, RateLimitError

_gates = weakref.WeakKeyDictionary()


def delay(headers, attempt):
    value = headers.get("retry-after", "")
    try:
        seconds = float(value)
    except ValueError:
        try:
            seconds = parsedate_to_datetime(value).timestamp() - time.time()
        except (TypeError, ValueError, OverflowError):
            seconds = 0
    try:
        seconds = max(seconds, float(headers.get("retry-after-ms", 0)) / 1000)
    except ValueError:
        pass
    return max(15 * 2 ** attempt, seconds) + random.random()


class Gate:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.after = 0
        self.slots = asyncio.Semaphore(2)
        self.spacing = 2.0
        self.penalty = 0.0

    async def request(self, create, events, *, timing=None, **kwargs):
        for attempt in range(3):
            queued = time.monotonic()
            async with self.slots:
                async with self.lock:
                    # A concurrent response can extend the cooldown while we wait.
                    until = self.after
                    await asyncio.sleep(max(0, until - time.monotonic()))
                    while self.after > until:
                        until = self.after
                        await asyncio.sleep(max(0, until - time.monotonic()))
                    started = time.monotonic()
                    self.after = started + max(self.spacing, self.penalty)
                if timing is not None:
                    timing["queue_s"] = round(timing.get("queue_s", 0) + started - queued, 3)
                try:
                    result = await create(**kwargs)
                except (APIConnectionError, InternalServerError, ConnectionError) as exc:
                    if attempt == 2 or (isinstance(exc, InternalServerError)
                                        and exc.status_code not in (502, 503, 504)):
                        raise
                    self.after = max(self.after, time.monotonic() + 3 * (attempt + 1) + random.random())
                except RateLimitError as exc:
                    wait = delay(exc.response.headers, attempt)
                    self.penalty = min(15, max(5,self.penalty*1.6))
                    self.after = max(self.after, time.monotonic() + wait)
                    events.append({"status": 429, "delay": round(wait, 2)})
                    if attempt == 2 or wait > 90 or exc.code == "insufficient_quota":
                        raise
                else:
                    # Spacing heuristic, not a published VNPT quota.
                    usage = getattr(result, "usage", None)
                    tokens = getattr(usage, "total_tokens", 0) or 0
                    self.spacing = min(10, max(1, tokens / 2000))
                    self.penalty *= .92
                    self.after = max(self.after, started + self.spacing)
                    return result
                finally:
                    if timing is not None:
                        timing["api_s"] = round(timing.get("api_s", 0) + time.monotonic() - started, 3)


def gate():
    loop = asyncio.get_running_loop()
    return _gates.setdefault(loop, Gate())
