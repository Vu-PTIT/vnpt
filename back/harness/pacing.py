"""One request at a time per Harbor event loop. Respect shared cooldowns."""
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

    async def request(self, create, events, **kwargs):
        async with self.lock:
            for attempt in range(3):
                await asyncio.sleep(max(0, self.after - time.monotonic()))
                try:
                    result = await create(**kwargs)
                except (APIConnectionError, InternalServerError) as exc:
                    if attempt == 2 or (isinstance(exc, InternalServerError)
                                        and exc.status_code not in (502, 503, 504)):
                        raise
                    self.after = time.monotonic() + 3 * (attempt + 1) + random.random()
                except RateLimitError as exc:
                    wait = delay(exc.response.headers, attempt)
                    self.after = time.monotonic() + wait
                    events.append({"status": 429, "delay": round(wait, 2)})
                    if attempt == 2 or wait > 90 or exc.code == "insufficient_quota":
                        raise
                else:
                    # Spacing heuristic, not a published VNPT quota.
                    usage = getattr(result, "usage", None)
                    tokens = getattr(usage, "total_tokens", 0) or 0
                    self.after = time.monotonic() + min(12, max(1, tokens / 1500))
                    return result


def gate():
    loop = asyncio.get_running_loop()
    return _gates.setdefault(loop, Gate())
