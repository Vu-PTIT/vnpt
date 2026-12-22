import json

SHELL = {"type": "function", "function": {
    "name": "shell", "description": "Chạy lệnh trong container của bài.",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"}},
                   "required": ["command"], "additionalProperties": False}
}}


async def shell(environment, command):
    if not isinstance(command, str) or not command.strip():
        raise ValueError("Cần lệnh dạng chuỗi")
    result = await environment.exec(command=command, timeout_sec=45)
    return f"exit={result.return_code}\n{result.stdout or ''}\n{result.stderr or ''}"[:6000]


TOOLS = {"shell": (SHELL, shell)}


async def dispatch(environment, call):
    try:
        _, handler = TOOLS[call.function.name]
        args = json.loads(call.function.arguments)
        if not isinstance(args, dict):
            raise ValueError
        return await handler(environment, **args)
    except (KeyError, TypeError, ValueError):
        return "Tên công cụ hoặc tham số không hợp lệ. Hãy sửa và gọi lại."

