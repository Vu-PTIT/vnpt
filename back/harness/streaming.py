"""Aggregate a single VNPT choice. Never execute partial actions."""
import time
from openai.types.chat import ChatCompletion


async def collect(create, progress, **kwargs):
    stream = await create(**kwargs)
    if hasattr(stream, "choices"):  # non-streaming transport adapters
        return stream
    content, calls = [], {}
    first = finish = usage = None
    count = size = 0
    updated = 0
    async with stream:
        async for chunk in stream:
            count += 1
            first = first or chunk
            usage = chunk.usage or usage
            for choice in chunk.choices:
                if choice.index != 0:
                    raise ValueError("Chỉ hỗ trợ một phương án")
                delta = choice.delta
                if delta.content:
                    content.append(delta.content)
                    size += len(delta.content)
                rc = getattr(delta, "reasoning_content", None)
                if rc:
                    size += len(rc)
                for part in delta.tool_calls or []:
                    call = calls.setdefault(part.index, {"id":"","type":"function",
                                                         "function":{"name":"","arguments":""}})
                    if part.id:
                        call["id"] = part.id
                    if part.function:
                        call["function"]["name"] += part.function.name or ""
                        args = part.function.arguments or ""
                        size += len(args)
                        call["function"]["arguments"] += args
                finish = choice.finish_reason or finish
            now = time.monotonic()
            if count == 1 or now-updated >= .75:
                progress(count, size)
                updated = now
    if not first or not finish or not first.id:
        raise ConnectionError("Luồng thiếu kết thúc, chưa thực thi thao tác")
    if finish != "length" and (bool(calls) != (finish == "tool_calls")):
        raise ConnectionError("Luồng có trạng thái công cụ không nhất quán")
    if finish == "tool_calls":
        for call in calls.values():
            if not call["id"] or not call["function"]["name"]:
                raise ConnectionError("Thiếu mã hoặc tên công cụ")
    progress(count, size)
    msg = {"role":"assistant","content":"".join(content) or None}
    if calls:
        msg["tool_calls"] = [calls[k] for k in sorted(calls)]
    return ChatCompletion(id=first.id, model=first.model, created=first.created,
                          object="chat.completion", usage=usage,
                          choices=[dict(index=0, finish_reason=finish, message=msg)])
