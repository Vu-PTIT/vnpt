"""Bound concurrent calls with EDF priority and rolling 20 RPM / 200k TPM limits."""
import asyncio
from collections import deque
import heapq
import os
import random
import time
import weakref
from email.utils import parsedate_to_datetime

import httpx
try:
    import httpx2
    _HTTP_TRANSIENT = (httpx.TimeoutException, httpx.TransportError,
                       httpx2.TimeoutException, httpx2.TransportError)
except ImportError:
    _HTTP_TRANSIENT = (httpx.TimeoutException, httpx.TransportError)
from openai import APIConnectionError, APITimeoutError, InternalServerError, RateLimitError

_gates = weakref.WeakKeyDictionary()

WINDOW = 60.5
DEFAULT_RPM = 19
DEFAULT_TPM = 194_000
URGENT_LEFT_S = 180.0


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
    if seconds > 0:
        return max(4.0, seconds) + random.random()
    schedule = (5, 8, 12, 16, 20, 25, 30, 30)
    base = schedule[min(attempt, len(schedule) - 1)]
    return base + random.random()


def _estimate_tokens(kwargs):
    msgs = kwargs.get("messages")
    if not isinstance(msgs, list):
        return 2500
    chars = 0
    images = 0
    for m in msgs:
        if not isinstance(m, dict):
            continue
        c = m.get("content")
        if isinstance(c, str):
            chars += len(c)
        elif isinstance(c, list):
            for part in c:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "image_url":
                    images += 1
                else:
                    chars += len(str(part.get("text") or ""))
        tc = m.get("tool_calls")
        if tc:
            chars += len(str(tc))
    tools = kwargs.get("tools")
    tool_chars = len(str(tools)) if tools else 0
    est = int((chars + tool_chars) / 2.45) + images * 1300 + 600
    return max(1500, min(35_000, est))


class _PriorityLock:
    """Async lock that grants access to the waiter with the earliest deadline (EDF)."""
    def __init__(self):
        self._locked = False
        self._seq = 0
        self._waiters = []  # heap of (deadline, seq, Event)

    async def acquire(self, priority=None):
        if not self._locked:
            self._locked = True
            return
        prio = (1, time.monotonic()) if priority is None else priority
        self._seq += 1
        ev = asyncio.Event()
        entry = (prio, self._seq, ev)
        heapq.heappush(self._waiters, entry)
        try:
            await ev.wait()
        except BaseException:
            if ev.is_set():
                # Ownership was transferred to us right as we were cancelled; hand off.
                self.release()
            else:
                try:
                    self._waiters.remove(entry)
                    heapq.heapify(self._waiters)
                except ValueError:
                    pass
            raise

    def release(self):
        while self._waiters:
            _, _, ev = heapq.heappop(self._waiters)
            if not ev.is_set():
                ev.set()
                return
        self._locked = False


class Gate:
    def __init__(self, slots=2, rpm=DEFAULT_RPM, tpm=DEFAULT_TPM, max_net_retries=8):
        self.lock = _PriorityLock()
        self.after = 0.0
        self.slots = asyncio.Semaphore(max(1, min(6, int(slots))))
        self.rpm_limit = max(1, int(rpm))
        self.tpm_limit = max(10_000, int(tpm))
        self.max_net_retries = max(1, int(max_net_retries))
        # Smooth uniform pacing (~3.05s at 19 RPM): sustains ~18.5-19.0 RPM with ~0 429s
        # and no 35s freeze stalls, while rolling req_log/tok_log guard the 20 RPM / 200k TPM wall.
        self.spacing = round(max(1.5, (60.0 / self.rpm_limit) * 0.96), 3)
        self.penalty = 0.0
        self.last_429 = 0.0
        self.req_log = deque()
        self.tok_log = []

    async def request(self, create, events, *, timing=None, deadline=None, **kwargs):
        rate_attempts = 0
        net_attempts = 0
        est = _estimate_tokens(kwargs)
        max_total = self.max_net_retries + 8
        for _ in range(max_total):
            queued = time.monotonic()
            local_wait = 0.0
            tok_entry = None
            async with self.slots:
                urgent = deadline is not None and (deadline - queued) < URGENT_LEFT_S
                await self.lock.acquire((0, deadline) if urgent else (1, queued))
                try:
                    while True:
                        now = time.monotonic()
                        while self.req_log and now - self.req_log[0] >= WINDOW:
                            self.req_log.popleft()
                        if self.tok_log:
                            self.tok_log = [item for item in self.tok_log if item[1] > 0 and now - item[0] < WINDOW]

                        wait_s = max(0.0, self.after - now)

                        if len(self.req_log) >= self.rpm_limit:
                            wait_s = max(wait_s, self.req_log[0] + WINDOW - now)

                        used_tok = sum(item[1] for item in self.tok_log)
                        if self.tok_log and used_tok + est > self.tpm_limit:
                            need = used_tok + est - self.tpm_limit
                            freed = 0
                            ordered = sorted(self.tok_log, key=lambda x: x[0])
                            for ts, tval in ordered:
                                freed += tval
                                if freed >= need:
                                    wait_s = max(wait_s, ts + WINDOW - now)
                                    break
                            else:
                                wait_s = max(wait_s, ordered[-1][0] + WINDOW - now)

                        if wait_s <= 0.0:
                            break
                        before = now
                        await asyncio.sleep(wait_s)
                        if wait_s >= 0.05 and (time.monotonic() - before) < wait_s * 0.1:
                            break
                    started = time.monotonic()
                    self.req_log.append(started)
                    tok_entry = [started, est]
                    self.tok_log.append(tok_entry)
                    self.after = started + max(self.spacing, self.penalty)
                finally:
                    self.lock.release()
                if timing is not None:
                    timing["queue_s"] = round(timing.get("queue_s", 0) + started - queued, 3)
                try:
                    result = await create(**kwargs)
                except (APITimeoutError, APIConnectionError, InternalServerError, ConnectionError,
                        *_HTTP_TRANSIENT) as exc:
                    if tok_entry is not None:
                        tok_entry[1] = 0
                    net_attempts += 1
                    if net_attempts >= self.max_net_retries or (
                        isinstance(exc, InternalServerError)
                        and exc.status_code not in (502, 503, 504)
                    ):
                        raise
                    if isinstance(exc, InternalServerError):
                        self.after = max(self.after, time.monotonic() + min(15.0, 2.5 * net_attempts) + random.random())
                    else:
                        backoff = (2.0, 4.0, 6.0, 10.0, 14.0, 18.0, 22.0)
                        local_wait = backoff[min(net_attempts - 1, len(backoff) - 1)] + random.random()
                except RateLimitError as exc:
                    if tok_entry is not None:
                        tok_entry[1] = 0
                    wait = delay(exc.response.headers, rate_attempts)
                    rate_attempts += 1
                    now_429 = time.monotonic()
                    # Deduplicate penalty escalation when multiple concurrent slots hit 429 together.
                    if now_429 - self.last_429 >= 2.5:
                        self.last_429 = now_429
                        self.penalty = min(3.5, max(2.2, self.penalty * 1.2))
                    self.after = max(self.after, now_429 + wait)
                    model_short = str(kwargs.get("model", "")).rsplit("/", 1)[-1]
                    msg = str(getattr(exc, "message", "") or "")[:120]
                    events.append({"status": 429, "delay": round(wait, 2), "model": model_short, "msg": msg})
                    if rate_attempts >= 8 or wait > 90 or exc.code == "insufficient_quota":
                        raise
                else:
                    finished = time.monotonic()
                    usage = getattr(result, "usage", None)
                    tokens = getattr(usage, "total_tokens", 0) or 0
                    if tok_entry is not None:
                        tok_entry[0] = finished
                        tok_entry[1] = tokens if tokens > 0 else est
                    self.penalty *= 0.55
                    if self.penalty < 0.15:
                        self.penalty = 0.0
                    return result
                finally:
                    if timing is not None:
                        timing["api_s"] = round(timing.get("api_s", 0) + time.monotonic() - started, 3)
            if local_wait > 0:
                await asyncio.sleep(local_wait)


def gate():
    loop = asyncio.get_running_loop()
    if loop not in _gates:
        try:
            slots = int(os.environ.get("VNPT_GATE_SLOTS", "4"))
        except ValueError:
            slots = 4
        try:
            rpm = int(os.environ.get("VNPT_GATE_RPM", str(DEFAULT_RPM)))
        except ValueError:
            rpm = DEFAULT_RPM
        try:
            tpm = int(os.environ.get("VNPT_GATE_TPM", str(DEFAULT_TPM)))
        except ValueError:
            tpm = DEFAULT_TPM
        _gates[loop] = Gate(slots=slots, rpm=rpm, tpm=tpm)
    return _gates[loop]
