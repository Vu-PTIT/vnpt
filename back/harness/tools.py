import json
import re
from .vision import VIEW, view_image, SCREEN, screen

SHELL = {"type": "function", "function": {
    "name": "shell", "description": "Chạy lệnh trong container của bài.",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"}},
                   "required": ["command"], "additionalProperties": False}
}}


async def shell(environment, command):
    if not isinstance(command, str) or not command.strip():
        raise ValueError("Cần lệnh dạng chuỗi")
    if re.search(r"\b(?:cat|head|tail|less|more)\s+(?:-\S+\s+)*(?:/app/|\./)?\.(session|gui_token)\b", command):
        return "Không in phiên. Dùng Python đọc /app/.session rồi truyền thẳng giá trị vào header Cookie."
    result = await environment.exec(command=command, timeout_sec=45)
    text = f"exit={result.return_code}\n{result.stdout or ''}\n{result.stderr or ''}"
    text = re.sub(r"(?i)\b(session=|bearer\s+)[A-Za-z0-9._~%+/=-]+", r"\1[ẩn]", text)
    return text if len(text) <= 6000 else text[:4300] + "\n… cắt bớt …\n" + text[-1600:]


TOOLS = {"shell": (SHELL, shell), "view_image": (VIEW, view_image), "screen": (SCREEN, screen)}


async def dispatch(environment, call):
    try:
        _, handler = TOOLS[call.function.name]
        args = json.loads(call.function.arguments)
        if not isinstance(args, dict):
            raise ValueError
        return await handler(environment, **args)
    except (KeyError, TypeError, ValueError):
        return "Tên công cụ hoặc tham số không hợp lệ. Hãy sửa và gọi lại."
