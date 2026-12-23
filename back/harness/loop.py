import json
from .pacing import gate
from .policy import choose, classify, outputs
from .prompts import checkpoint_prompt, guidance, system_prompt
from .tools import candidates, dispatch, rules, schemas_for, verify


def compact(history):
    # Preserve complete assistant/tool pairs, original instructions and recent observations.
    images = 0
    for i in range(len(history)-1, 1, -1):
        item = history[i]
        if item["role"] != "tool":
            continue
        value = item["content"]
        if isinstance(value, list):
            images += 1
            if images > 2:
                item["content"] = "Ảnh cũ đã bỏ, mở lại khi cần."
        elif i < len(history)-6 and len(value) > 700:
            item["content"] = value[:350] + "\n… rút gọn …\n" + value[-240:]
    while len(history) > 10 and sum(len(str(m)) for m in history if not isinstance(m.get("content"), list)) > 30000:
        history.pop(2)
        while len(history) > 2 and history[2]["role"] == "tool":
            history.pop(2)


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


async def solve(client, model, environment, instruction, logs_dir, limit=28, context=None):
    models = [model] if isinstance(model, str) else model
    domain, family = classify(instruction)
    paths = outputs(instruction)
    desktop = "gui.local" in instruction or "DISPLAY=:99" in instruction
    schemas = schemas_for(desktop=desktop, web="/app/.session" in instruction,
                          sales=family == "tra-cuu-doanh-so")
    available = {schema["function"]["name"] for schema in schemas}
    needs_screen = desktop and domain == "d4" and not paths
    reference = await rules(environment, instruction)
    if family == "chuyen-du-lieu-cu" and "/app/files/bang_ma_chuyen_doi.pdf" in instruction:
        try:
            reference += await candidates(environment)
        except TimeoutError:
            pass
    history = [dict(role="system", content=system_prompt(guidance(domain, family))),
               dict(role="user", content=instruction + reference)]
    steps, events = [], []
    failed = visual = False
    previous = None
    repeated = 0
    for index in range(limit):
        checkpoint = index in (6, 12, 18, limit-3)
        if checkpoint:
            history.append(dict(role="user", content=checkpoint_prompt(limit - index)))
        if limit >= 6 and index in (limit - 3, limit - 2) and paths and not failed and not needs_screen:
            if not await verify(environment, paths, family, instruction):
                history.append(dict(
                    role="user",
                    content="Các tệp đầu ra đã vượt qua kiểm tra định dạng. Nếu đã hoàn thành mọi thao tác yêu cầu, hãy kết thúc ngay bằng báo cáo ngắn mà không gọi thêm công cụ.",
                ))
        name = choose(models, domain, index, failed or checkpoint, visual)
        compact(history)
        try:
            response = await gate().request(
                client.chat.completions.create, events,
                model=name, messages=history, stream=False, max_tokens=3500,
                tools=schemas,
                tool_choice="required" if not steps or failed else "auto", parallel_tool_calls=False)
        finally:
            if events:
                save(logs_dir / "rate_limits.json", events)
        choice = response.choices[0]
        message = choice.message
        data = message.model_dump(exclude_none=True, include={"role", "content", "tool_calls"})
        usage = response.usage
        steps.append(dict(id=response.id, model=name, message=data, domain=domain, family=family,
                          tokens=usage.total_tokens if usage else None))
        save(logs_dir / "trajectory.json", steps)
        if context is not None and usage:
            context.n_input_tokens = (context.n_input_tokens or 0) + usage.prompt_tokens
            context.n_output_tokens = (context.n_output_tokens or 0) + usage.completion_tokens
        if choice.finish_reason == "length":
            history.append(dict(role="user", content="Phản hồi bị cắt. Chia script thành bước nhỏ hơn."))
            failed = True
            continue
        if not message.tool_calls:
            if choice.finish_reason != "stop":
                raise RuntimeError("Model dừng bất thường")
            error = await verify(environment, paths, family, instruction) if index else "Chưa thực thi"
            if needs_screen:
                error = "Hãy lưu đáp án và dùng screen để kiểm tra trạng thái sau thao tác."
            if error:
                history.append(dict(role="user", content="Kiểm tra thất bại, hãy sửa: "+error))
                failed = True
                continue
            return
        history.append(data)
        visual = failed = False
        for call in message.tool_calls:
            signature = (call.function.name, call.function.arguments)
            repeated = repeated + 1 if signature == previous else 0
            previous = signature
            if call.function.name not in available:
                output = "Công cụ này không khả dụng cho bài này."
            elif repeated and call.function.name == "shell":
                output = "Đã chặn lặp lệnh. Đọc lại trạng thái bằng cách khác trước khi thử tiếp."
            else:
                try:
                    output = await dispatch(environment, call)
                except TimeoutError:
                    output = "Lệnh hết giờ. Hãy kiểm tra trạng thái trước, không ghi lại giao dịch."
            if desktop and domain == "d4" and not paths:
                if call.function.name == "shell":
                    needs_screen = True
                elif call.function.name == "screen" and isinstance(output, list):
                    needs_screen = False
            if isinstance(output, list):
                visual = True
            elif not output.startswith("exit=0\n"):
                failed = True
            history.append(dict(role="tool", tool_call_id=call.id, content=output))
    if paths and not failed and not await verify(environment, paths, family, instruction):
        # Harbor grades the actual state. Record that no final model assessment was received.
        save(logs_dir / "termination.json", {"reason": "step_limit", "files_valid": True})
        return
    raise RuntimeError("Đã hết số bước, chưa xác minh được kết quả")
