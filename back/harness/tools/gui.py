"""Unified desktop interaction tool for gui.local:8000 and X11 DISPLAY=:99."""
import asyncio
import json
import re
import shlex

from .vision import screen

GUI_ACT = {
    "type": "function",
    "function": {
        "name": "gui_act",
        "description": (
            "Thao tác GUI trực tiếp trên desktop ảo (tự nhận diện gui.local:8000 hoặc X11 DISPLAY=:99) "
            "rồi tự chụp ảnh kèm lưới tọa độ đỏ 100px và đánh dấu tâm đỏ tại điểm vừa thao tác. "
            "Truyền mảng 1–6 hành động tuần tự bằng tọa độ pixel (x,y) đọc từ lưới đỏ. "
            "Không dùng CSS selector hay xpath cho gui.local. "
            "Không gộp nút lưu/duyệt/gửi không thể hoàn tác vào chuỗi chưa xác minh."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "actions": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 6,
                    "items": {
                        "type": "object",
                        "properties": {
                            "type": {
                                "type": "string",
                                "enum": ["click", "double_click", "type", "key", "scroll", "drag", "wait"],
                            },
                            "x": {"type": "integer", "minimum": 0, "maximum": 1279},
                            "y": {"type": "integer", "minimum": 0, "maximum": 799},
                            "to_x": {"type": "integer", "minimum": 0, "maximum": 1279},
                            "to_y": {"type": "integer", "minimum": 0, "maximum": 799},
                            "text": {"type": "string"},
                            "key": {"type": "string"},
                            "dy": {"type": "integer", "minimum": -2000, "maximum": 2000},
                            "seconds": {"type": "number", "minimum": 0.1, "maximum": 3.0},
                        },
                        "required": ["type"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["actions"],
            "additionalProperties": False,
        },
    },
}

DRIVER = r"""
import json, os, re, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

actions = json.loads(sys.argv[1])
token_file = Path("/app/.gui_token")

X11_KEYS = {
    "enter": "Return", "return": "Return", "esc": "Escape", "escape": "Escape",
    "tab": "Tab", "backspace": "BackSpace", "delete": "Delete", "space": "space",
    "pagedown": "Next", "page_down": "Next", "pageup": "Prior", "page_up": "Prior",
    "home": "Home", "end": "End",
    "arrowdown": "Down", "down": "Down", "arrowup": "Up", "up": "Up",
    "arrowleft": "Left", "left": "Left", "arrowright": "Right", "right": "Right",
}

def norm_x11_key(key):
    parts = [p.strip() for p in key.split("+") if p.strip()]
    mapped = []
    for p in parts:
        low = p.lower()
        if low in ("ctrl", "control", "control_l"):
            mapped.append("ctrl")
        elif low in ("alt", "alt_l"):
            mapped.append("alt")
        elif low in ("shift", "shift_l"):
            mapped.append("shift")
        else:
            mapped.append(X11_KEYS.get(low, p))
    return "+".join(mapped) or key

def post_gui(tok, payload):
    req = urllib.request.Request(
        "http://gui.local:8000/v1/action",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        return resp.status, resp.read().decode("utf-8", errors="replace")[:200]

log = []
if token_file.is_file():
    tok = token_file.read_text(encoding="utf-8").strip()
    for i, a in enumerate(actions):
        t = a["type"]
        if t == "wait":
            secs = max(0.1, min(3.0, float(a.get("seconds", 0.5))))
            time.sleep(secs)
            log.append(f"{i+1}.wait({secs}s)=ok")
            continue
        candidates = []
        if t in ("click", "double_click"):
            candidates.append({"type": t, "x": a["x"], "y": a["y"]})
        elif t == "type":
            candidates.append({"type": "type", "text": a["text"]})
        elif t == "key":
            candidates.append({"type": "key", "key": a["key"]})
        elif t == "scroll":
            dy = a.get("dy", 300)
            candidates.append({"type": "scroll", "x": a["x"], "y": a["y"], "dy": dy})
            candidates.append({"type": "scroll", "x": a["x"], "y": a["y"], "delta_y": dy})
            candidates.append({"type": "scroll", "x": a["x"], "y": a["y"], "amount": dy})
        elif t == "drag":
            candidates.append({"type": "drag", "x": a["x"], "y": a["y"], "to_x": a["to_x"], "to_y": a["to_y"]})
            candidates.append({"type": "drag", "x1": a["x"], "y1": a["y"], "x2": a["to_x"], "y2": a["to_y"]})
        last_err = None
        for idx, payload in enumerate(candidates):
            try:
                status, body = post_gui(tok, payload)
                log.append(f"{i+1}.{t}=HTTP {status}")
                last_err = None
                break
            except urllib.error.HTTPError as exc:
                msg = exc.read().decode("utf-8", errors="replace")[:220]
                last_err = f"HTTP {exc.code}: {msg}"
                if exc.code not in (400, 422) or idx == len(candidates) - 1:
                    break
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                break
        if last_err:
            sys.stderr.write(f"Lỗi ở bước {i+1} ({t}): {last_err}\n")
            print(" | ".join(log))
            sys.exit(1)
        if i < len(actions) - 1:
            time.sleep(0.25)
else:
    env = {**os.environ, "DISPLAY": os.environ.get("DISPLAY") or ":99"}
    for i, a in enumerate(actions):
        t = a["type"]
        if t == "wait":
            secs = max(0.1, min(3.0, float(a.get("seconds", 0.5))))
            time.sleep(secs)
            log.append(f"{i+1}.wait({secs}s)=ok")
            continue
        if t == "click":
            cmd = ["xdotool", "mousemove", str(a["x"]), str(a["y"]), "click", "1"]
        elif t == "double_click":
            cmd = ["xdotool", "mousemove", str(a["x"]), str(a["y"]), "click", "--repeat", "2", "--delay", "80", "1"]
        elif t == "drag":
            cmd = ["xdotool", "mousemove", str(a["x"]), str(a["y"]), "mousedown", "1",
                   "mousemove", str(a["to_x"]), str(a["to_y"]), "mouseup", "1"]
        elif t == "type":
            cmd = ["xdotool", "type", "--clearmodifiers", "--delay", "18", "--", a["text"]]
        elif t == "key":
            cmd = ["xdotool", "key", "--clearmodifiers", norm_x11_key(a["key"])]
        elif t == "scroll":
            dy = int(a.get("dy", 300))
            btn = "5" if dy > 0 else "4"
            reps = str(max(1, min(12, abs(dy) // 60 or 3)))
            cmd = ["xdotool", "mousemove", str(a["x"]), str(a["y"]), "click", "--repeat", reps, "--delay", "30", btn]
        res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=12)
        if res.returncode:
            sys.stderr.write(f"Lỗi X11 ở bước {i+1} ({t}): {(res.stderr or res.stdout)[:240]}\n")
            print(" | ".join(log))
            sys.exit(1)
        log.append(f"{i+1}.{t}=ok")
        if i < len(actions) - 1:
            time.sleep(0.2)

print(" | ".join(log))
"""


def _valid_int(val, lo, hi):
    return type(val) is int and lo <= val <= hi


def validate_actions(actions):
    if not isinstance(actions, list) or not (1 <= len(actions) <= 6):
        raise ValueError("Cần 1–6 hành động")
    cleaned = []
    mark = None
    for item in actions:
        if not isinstance(item, dict):
            raise ValueError("Hành động phải là object")
        t = item.get("type")
        if t in ("click", "double_click"):
            if not (_valid_int(item.get("x"), 0, 1279) and _valid_int(item.get("y"), 0, 799)):
                raise ValueError("Tọa độ click không hợp lệ")
            mark = (item["x"], item["y"])
            cleaned.append({"type": t, "x": item["x"], "y": item["y"]})
        elif t == "drag":
            if not (
                _valid_int(item.get("x"), 0, 1279) and _valid_int(item.get("y"), 0, 799)
                and _valid_int(item.get("to_x"), 0, 1279) and _valid_int(item.get("to_y"), 0, 799)
            ):
                raise ValueError("Tọa độ drag không hợp lệ")
            mark = (item["to_x"], item["to_y"])
            cleaned.append({"type": t, "x": item["x"], "y": item["y"], "to_x": item["to_x"], "to_y": item["to_y"]})
        elif t == "type":
            text = item.get("text")
            if not isinstance(text, str) or not text or len(text) > 2000:
                raise ValueError("Văn bản nhập không hợp lệ")
            cleaned.append({"type": t, "text": text})
        elif t == "key":
            key = item.get("key")
            if not isinstance(key, str) or not key.strip() or len(key) > 40:
                raise ValueError("Phím không hợp lệ")
            cleaned.append({"type": t, "key": key.strip()})
        elif t == "scroll":
            if not (_valid_int(item.get("x"), 0, 1279) and _valid_int(item.get("y"), 0, 799)):
                raise ValueError("Tọa độ scroll không hợp lệ")
            dy = item.get("dy", 300)
            if type(dy) is not int or dy == 0 or not (-2000 <= dy <= 2000):
                raise ValueError("dy không hợp lệ")
            mark = (item["x"], item["y"])
            cleaned.append({"type": t, "x": item["x"], "y": item["y"], "dy": dy})
        elif t == "wait":
            secs = item.get("seconds", 0.5)
            if type(secs) not in (int, float) or not (0.1 <= secs <= 3.0):
                raise ValueError("Thời gian chờ phải trong 0.1..3.0 giây")
            cleaned.append({"type": t, "seconds": float(secs)})
        else:
            raise ValueError("Loại hành động không hợp lệ")
    return cleaned, mark


async def gui_act(environment, actions):
    cleaned, mark = validate_actions(actions)
    cmd = shlex.join(["python3", "-c", DRIVER, json.dumps(cleaned, ensure_ascii=False)])
    result = await environment.exec(command=cmd, timeout_sec=35)
    summary = ((result.stdout or "").strip() + "\n" + (result.stderr or "").strip()).strip()
    summary = re.sub(r"(?i)\b(session=|bearer\s+)[A-Za-z0-9._~%+/=-]+", r"\1[ẩn]", summary)
    if result.return_code:
        return f"exit={result.return_code}\n{summary[:600]}\nKiểm tra bằng screen trước khi thử lại, không lặp thao tác ghi."
    await asyncio.sleep(0.35)
    snapshot = await screen(environment, mark=mark)
    if not isinstance(snapshot, list):
        return "Thao tác đã chạy nhưng thiếu ảnh. Chỉ dùng screen để xác minh, không lặp lệnh."
    return [{"type": "text", "text": f"exit=0\n{summary[:400]}"}, *snapshot]
