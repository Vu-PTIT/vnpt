"""Bound concurrent calls with EDF priority and rolling RPM/TPM limits (API v1.2 + Round 2)."""
import asyncio
from collections import deque
import heapq
import os
from pathlib import Path
import random
import re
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
# API v1.2 §3.8 & FAQ Q14: Round 1 (200k TPM) and Round 2 (300k TPM/task) both
# enforce fixed 6:5:4 per-model TPM caps (80k/66.7k/53.3k and 120k/100k/80k).
ROUND1_MODEL_TPM = {"v-flash": 75_000, "v-swift": 62_000, "v-pro": 49_000}
ROUND2_MODEL_TPM = {"v-flash": 115_000, "v-swift": 96_000, "v-pro": 76_000}
# Round 2 §6.3: Dedicated per-task quota of 30 RPM, 300k TPM, 5 concurrent.
ROUND2_RPM = 29
ROUND2_TPM = 290_000
URGENT_LEFT_S = 180.0

_FALLBACK_ORDER = {
    "v-pro": ("v-swift", "v-flash"),
    "v-swift": ("v-pro", "v-flash"),
    "v-flash": ("v-swift", "v-pro"),
}
_FATAL_500_RE = re.compile(
    r"bad_request|invalid_request|context|too\s+long|unsupported|not\s+found|permission|policy",
    re.I,
)


def _short_model(name):
    return str(name or "").rsplit("/", 1)[-1]


def _ordered_fallbacks(current, fallback_models):
    cur_short = _short_model(current)
    others = [m for m in fallback_models if m != current]
    preferred = _FALLBACK_ORDER.get(cur_short, ())
    rank = {name: idx for idx, name in enumerate(preferred)}
    return sorted(others, key=lambda m: rank.get(_short_model(m), len(preferred)))


def is_round2():
    env_round = os.environ.get("VNPT_ROUND", "").strip()
    if env_round == "1":
        return False
    if env_round == "2" or os.environ.get("VNPT_PRIVATE_TEST") == "1":
        return True
    geteuid = getattr(os, "geteuid", None)
    if callable(geteuid):
        try:
            if geteuid() == 65534 and Path("/work").is_dir():
                return True
        except OSError:
            pass
    return False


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
    # Gateway often omits Retry-After on 429; ramp briskly past the 60s minute reset (API v1.2 §3.8).
    schedule = (6, 12, 20, 30, 42, 55, 62)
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
    # API v1.2 §3.4: ~1 token per 1,024 px (a 1920x1080 or 3x2 scan_pages grid uses 2,000-4,000 tokens).
    est = int((chars + tool_chars) / 2.45) + images * 2600 + 600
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
    def __init__(self, slots=2, rpm=DEFAULT_RPM, tpm=DEFAULT_TPM, max_net_retries=8,
                 model_tpm=None, spacing=None):
        self.lock = _PriorityLock()
        self.after = 0.0
        self.model_after = {}
        self.slots = asyncio.Semaphore(max(1, min(6, int(slots))))
        self.rpm_limit = max(1, int(rpm))
        self.tpm_limit = max(10_000, int(tpm))
        self.model_tpm = {k: max(10_000, int(v)) for k, v in (model_tpm or {}).items()}
        self.max_net_retries = max(1, int(max_net_retries))
        # Smooth uniform pacing (~3.05s at 19 RPM in Round 1; low spacing in Round 2 single-task),
        # while rolling req_log/tok_log guard global RPM/TPM and per-model TPM walls.
        if spacing is None:
            self.spacing = round(max(1.5, (60.0 / self.rpm_limit) * 0.96), 3)
        else:
            self.spacing = max(0.0, float(spacing))
        self.penalty = 0.0
        self.last_429 = 0.0
        self.req_log = deque()
        self.tok_log = []  # list of [ts, tokens, model_short]

    def model_headroom(self, model_name):
        """Return remaining 60s TPM headroom for a model if per-model caps apply, else None."""
        short = _short_model(model_name)
        limit = self.model_tpm.get(short)
        if limit is None:
            return None
        now = time.monotonic()
        if self.model_after.get(short, 0.0) > now + 2.0:
            return 0
        used = sum(item[1] for item in self.tok_log if item[1] > 0 and now - item[0] < WINDOW and item[2] == short)
        return max(0, limit - used)

    @staticmethod
    def _tpm_wait(entries, limit, est, now):
        used = sum(item[1] for item in entries)
        if not entries or used + est <= limit:
            return 0.0
        need = used + est - limit
        freed = 0
        ordered = sorted(entries, key=lambda x: x[0])
        for item in ordered:
            freed += item[1]
            if freed >= need:
                return max(0.0, item[0] + WINDOW - now)
        return max(0.0, ordered[-1][0] + WINDOW - now)

    async def request(self, create, events, *, timing=None, deadline=None, fallback_models=(), **kwargs):
        rate_attempts = 0
        net_attempts = 0
        alternatives = iter(_ordered_fallbacks(kwargs.get("model"), fallback_models))
        est = _estimate_tokens(kwargs)
        max_total = self.max_net_retries + 8
        for _ in range(max_total):
            queued = time.monotonic()
            local_wait = 0.0
            tok_entry = None
            model_short = _short_model(kwargs.get("model"))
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

                        wait_s = max(0.0, self.after - now, self.model_after.get(model_short, 0.0) - now)

                        if len(self.req_log) >= self.rpm_limit:
                            wait_s = max(wait_s, self.req_log[0] + WINDOW - now)

                        wait_s = max(wait_s, self._tpm_wait(self.tok_log, self.tpm_limit, est, now))

                        m_limit = self.model_tpm.get(model_short)
                        if m_limit is not None:
                            m_entries = [item for item in self.tok_log if item[2] == model_short]
                            wait_s = max(wait_s, self._tpm_wait(m_entries, m_limit, est, now))

                        if wait_s <= 0.0:
                            break
                        if deadline is not None and now + wait_s + 4 >= deadline:
                            raise TimeoutError("Không đủ thời gian chờ lượt model")
                        before = now
                        await asyncio.sleep(wait_s)
                        if wait_s >= 0.05 and (time.monotonic() - before) < wait_s * 0.1:
                            break
                    started = time.monotonic()
                    req_entry = started
                    self.req_log.append(req_entry)
                    tok_entry = [started, est, model_short]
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
                    try:
                        self.req_log.remove(req_entry)
                    except ValueError:
                        pass
                    net_attempts += 1
                    if timing is not None:
                        timing["network_errors"] = net_attempts
                    is_500 = isinstance(exc, InternalServerError) and exc.status_code == 500
                    fatal_500 = is_500 and (
                        bool(_FATAL_500_RE.search(str(exc))) or net_attempts >= min(4, self.max_net_retries)
                    )
                    if net_attempts >= self.max_net_retries or (
                        isinstance(exc, InternalServerError)
                        and exc.status_code not in (500, 502, 503, 504)
                    ) or fatal_500:
                        raise
                    if is_500:
                        kwargs.pop("reasoning_effort", None)
                    # Only retry generation, before dispatching any tool. A shared
                    # quota response (429) never triggers model switching.
                    if net_attempts % 2 == 0:
                        alternative = next(alternatives, None)
                        if alternative:
                            kwargs["model"] = alternative
                            kwargs.pop("reasoning_effort", None)
                            kwargs.pop("timeout", None)
                    if isinstance(exc, InternalServerError):
                        self.after = max(self.after, time.monotonic() + min(15.0, 2.5 * net_attempts) + random.random())
                    else:
                        backoff = (2.0, 4.0, 6.0, 10.0, 14.0, 18.0, 22.0)
                        local_wait = backoff[min(net_attempts - 1, len(backoff) - 1)] + random.random()
                except RateLimitError as exc:
                    if tok_entry is not None:
                        tok_entry[1] = 0
                    try:
                        self.req_log.remove(req_entry)
                    except ValueError:
                        pass
                    wait = delay(exc.response.headers, rate_attempts)
                    rate_attempts += 1
                    now_429 = time.monotonic()
                    # Deduplicate penalty escalation when multiple concurrent slots hit 429 together.
                    if now_429 - self.last_429 >= 2.5:
                        self.last_429 = now_429
                        self.penalty = min(6.0, max(self.spacing * 1.3, self.penalty * 1.2))
                    if model_short in self.model_tpm:
                        # Isolate per-model TPM cooldown so v-pro 429 does not freeze v-swift/v-flash.
                        self.model_after[model_short] = max(self.model_after.get(model_short, 0.0), now_429 + wait)
                        self.after = max(self.after, now_429 + min(wait, 4.0))
                    else:
                        self.after = max(self.after, now_429 + wait)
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
                    self.penalty *= 0.85
                    if self.penalty < self.spacing:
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
        r2 = is_round2()
        try:
            slots = int(os.environ.get("VNPT_GATE_SLOTS", "4"))
        except ValueError:
            slots = 4
        try:
            rpm = int(os.environ.get("VNPT_GATE_RPM", str(ROUND2_RPM if r2 else DEFAULT_RPM)))
        except ValueError:
            rpm = ROUND2_RPM if r2 else DEFAULT_RPM
        try:
            tpm = int(os.environ.get("VNPT_GATE_TPM", str(ROUND2_TPM if r2 else DEFAULT_TPM)))
        except ValueError:
            tpm = ROUND2_TPM if r2 else DEFAULT_TPM
        model_tpm = dict(ROUND2_MODEL_TPM if r2 else ROUND1_MODEL_TPM)
        spacing = 0.5 if r2 else None
        _gates[loop] = Gate(slots=slots, rpm=rpm, tpm=tpm, model_tpm=model_tpm, spacing=spacing)
    return _gates[loop]
