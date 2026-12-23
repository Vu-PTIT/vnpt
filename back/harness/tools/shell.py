"""Shell execution tool inside the task container."""
import re

SHELL = {
    "type": "function",
    "function": {
        "name": "shell",
        "description": "Chạy lệnh trong container của bài.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
            "additionalProperties": False,
        },
    },
}


async def shell(environment, command):
    if not isinstance(command, str) or not command.strip():
        raise ValueError("Cần lệnh dạng chuỗi")
    if re.search(r"\b(?:cat|head|tail|less|more)\s+(?:-\S+\s+)*(?:/app/|\./)?\.(session|gui_token)\b", command):
        return "Không in phiên/token. Với web dùng sitekit (hoặc Python đọc /app/.session truyền vào Cookie); với gui.local dùng công cụ gui_act."
    if re.search(r"(?:^|[;&|\n])\s*(?:find\s+/|grep\s+[^;\n|]*\s/)(?=\s|$)", command):
        return "Không quét toàn bộ /. Giới hạn tìm kiếm trong thư mục dữ liệu được đề cho phép."
    result = await environment.exec(command=command, timeout_sec=45)
    text = f"exit={result.return_code}\n{result.stdout or ''}\n{result.stderr or ''}"
    text = re.sub(r"(?i)\b(session=|bearer\s+)[A-Za-z0-9._~%+/=-]+", r"\1[ẩn]", text)
    return text if len(text) <= 6000 else text[:4300] + "\n… cắt bớt …\n" + text[-1600:]
