import asyncio
import json
from time import perf_counter

from openai import APIError

from harness.gateway import connect
from harness.streaming import collect
from .catalog import ROOT, integrity
from .tasks import adapter, evaluate, prompt

URL = "https://api.genai.vnpt.vn/llm/v1"
MODELS = ("v-swift", "v-flash", "v-pro")


def read_key():
    try:
        key = json.loads((ROOT / "api-keys.json").read_text(encoding="utf-8-sig"))["llmVirtualKey"]
        if isinstance(key, str) and key.strip():
            return key.strip()
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise ValueError("Kiểm tra llmVirtualKey trong api-keys.json")


async def call(model, task=None):
    if model not in MODELS:
        raise ValueError("Model không hợp lệ")
    key = read_key()
    kind = "ping"
    system, content = "Return exactly OK", "ping"
    if task:
        integrity(task)
        kind = "sample" if adapter(task) else "plan"
        system, content = prompt(task)
    started = perf_counter()
    try:
        async with asyncio.timeout(70), connect(URL, key, retries=0) as client:
            response = await collect(client.chat.completions.create, lambda *_: None,
                model="vnptai-hackathon-2026/" + model, stream=True, stream_options={"include_usage":True},
                messages=[{"role": "system", "content": system}, {"role": "user", "content": content}],
                max_tokens=16 if kind == "ping" else 900, temperature=0)
    except APIError as exc:
        code = getattr(exc, "status_code", None)
        raise RuntimeError(f"VNPT HTTP {code}" if code else "Không kết nối được VNPT") from None
    except ConnectionError:
        raise RuntimeError("Phản hồi VNPT bị gián đoạn") from None
    except TimeoutError:
        raise RuntimeError("VNPT quá thời gian chờ") from None
    choice = response.choices[0]
    answer = (choice.message.content or "").strip().replace(key, "[ẩn]")
    if not answer or choice.finish_reason != "stop":
        raise RuntimeError("Phản hồi rỗng hoặc bị cắt")
    if kind == "ping" and answer != "OK":
        raise RuntimeError("Phản hồi kiểm tra khác OK")
    return dict(model=model, kind=kind, answer=answer, id=response.id,
                tokens=response.usage.total_tokens if response.usage else None,
                ms=round((perf_counter() - started) * 1000),
                evaluation=evaluate(task, answer) if kind == "sample" else None)

