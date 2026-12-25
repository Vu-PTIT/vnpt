"""Collect a small first look at explicitly named image folders inside a task."""
import base64
import json
import re
import shlex
from pathlib import PurePosixPath

PACK = r"""
import base64, json, subprocess, sys
from pathlib import Path

def render(p):
    result = subprocess.run(["convert",str(p),"-auto-orient","-thumbnail","1450x1450>",
                             "-strip","-quality","89","jpeg:-"],capture_output=True,timeout=6)
    if not result.returncode and 0 < len(result.stdout) <= 1100000:
        return base64.b64encode(result.stdout).decode()
    return None

root = Path(sys.argv[1])
paths = sorted(p for p in root.iterdir() if p.is_file() and not p.is_symlink()
               and p.suffix.lower() in (".jpg",".jpeg",".png",".webp",".tif",".tiff"))
start = int(sys.argv[2])-1
print(json.dumps(dict(names=[p.name for p in paths], frames=[render(p) for p in paths[start:start+3]])))
"""

PAGES = {"type":"function","function":{
    "name":"view_pages",
    "description":"Xem tối đa 3 ảnh liên tiếp trong thư mục nguồn, có tên và số thứ tự. start=1 cho nhóm đầu, 4 cho nhóm sau. Không mở lại nhóm đã ghi chú.",
    "parameters":{"type":"object","properties":{
        "folder":{"type":"string","description":"Đường dẫn thư mục ảnh /app/files/... từ đề"},
        "start":{"type":"integer","minimum":1}},
        "required":["folder","start"],"additionalProperties":False}}}


def image_folder(instruction):
    match = re.search(r"/app/files/(phieu_thu|hoa_don|phieu_giao|chung_tu|anh|hinh|bien_ban)/", instruction)
    return match[0] if match else None


async def view_pages(environment, folder, start=1):
    if (type(start) is not int or start < 1 or not isinstance(folder,str)
            or not folder.startswith("/app/files/") or ".." in PurePosixPath(folder).parts):
        raise ValueError
    result = await environment.exec(command=shlex.join(["python3","-c",PACK,folder,str(start)]),timeout_sec=23)
    if result.return_code or not result.stdout:
        return "Không xem được thư mục. Kiểm tra tên rồi mở tệp bằng view_image."
    data = json.loads(result.stdout)
    names, frames = data["names"], data["frames"]
    if not frames:
        return f"Thư mục có {len(names)} ảnh. Không có ảnh từ vị trí {start}."
    msg = f"{folder} có {len(names)} ảnh. Đang xem {start}–{start+len(frames)-1}."
    if start+len(frames)<=len(names):
        msg += f" Ghi note trước khi xem tiếp từ start={start+len(frames)}."
    else:
        msg += " Đã tới cuối. Đối chiếu và lưu bảng ngay."
    parts = [{"type":"text","text":msg}]
    for index, data in enumerate(frames, start):
        name = names[index-1]
        parts.append({"type":"text","text":f"Ảnh {index}: {name}"})
        if data and base64.b64decode(data,validate=True).startswith(b"\xff\xd8"):
            parts.append({"type":"image_url","image_url":{"url":"data:image/jpeg;base64,"+data}})
        else:
            parts.append({"type":"text","text":"Không trích được, cần dùng view_image riêng."})
    if not any(item["type"]=="image_url" for item in parts):
        return "Không trích được ảnh, mở bằng view_image riêng."
    return parts
