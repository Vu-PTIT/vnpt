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
    non_comment = [ln for ln in command.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not non_comment:
        return "Lệnh chỉ chứa chú thích (#), không thực thi gì. Hãy chạy lệnh thật hoặc viết script tính và lưu kết quả ngay."
    if re.search(r"(?:^|[;&|\n])\s*view_image\b", command):
        return 'view_image là công cụ riêng, KHÔNG phải lệnh bash. Gọi trực tiếp công cụ view_image({"path": "..."}).'
    if re.search(r"\b(?:cat|head|tail|less|more)\s+(?:-\S+\s+)*(?:/app/|\./)?\.(session|gui_token)\b", command):
        return "Không in phiên/token. Với web dùng sitekit (tự đọc /app/.session); với gui.local dùng công cụ gui_act."
    if ".gui_token" in command and re.search(r"urllib|curl|http|requests|socket", command, re.I):
        return "gui.local:8000 CHỈ tương tác qua công cụ gui_act và gui_zoom — không dùng shell/urllib/curl với .gui_token. Gọi gui_act ngay."
    if re.search(r"(?:^|[;&|\n])\s*(?:find\s+/|grep\s+[^;\n|]*\s/)(?=\s|$)", command):
        return "Không quét toàn bộ /. Giới hạn tìm kiếm trong thư mục dữ liệu được đề cho phép."
    run_cmd = re.sub(r"\|\s*pdftotext\s+-layout\s+-\s*(?=$|[|;&\n])", "| pdftotext -layout - -", command)
    if ("sitekit" in run_cmd or "sheetkit" in run_cmd) and "PYTHONPATH=" not in run_cmd:
        run_cmd = (
            'for _d in /tmp /tmp/web_* /tmp/xlsx_*; do [ -d "$_d" ] && PYTHONPATH="$_d${PYTHONPATH:+:$PYTHONPATH}"; done; '
            'export PYTHONPATH; ' + run_cmd
        )
    result = await environment.exec(command=run_cmd, timeout_sec=45)
    text = f"exit={result.return_code}\n{result.stdout or ''}\n{result.stderr or ''}"
    text = re.sub(r"(?i)\b(session=|bearer\s+)[A-Za-z0-9._~%+/=-]+", r"\1[ẩn]", text)
    return text if len(text) <= 6000 else text[:4300] + "\n… cắt bớt …\n" + text[-1600:]
