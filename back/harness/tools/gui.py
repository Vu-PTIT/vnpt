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
            "Truyền mảng 1–12 hành động tuần tự bằng tọa độ pixel (x,y) đọc từ lưới đỏ. "
            "Với scroll: dy>0 là cuộn xuống (ví dụ dy=400), dy<0 là cuộn lên; hoặc dùng key Page_Down/End để cuộn xuống. "
            "Không dùng CSS selector hay xpath cho gui.local. "
            "Không gộp nút lưu/duyệt/gửi không thể hoàn tác vào chuỗi chưa xác minh."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "actions": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 12,
                    "items": {
                        "type": "object",
                        "properties": {
                            "type": {
                                "type": "string",
                                "enum": ["click", "double_click", "triple_click", "type", "key", "scroll", "drag", "wait"],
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
    "home": "Home", "end": "End", "minus": "minus", "plus": "plus", "equal": "equal",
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

GUI_KEY_ALIASES = {
    "enter": ["Return", "Enter"],
    "return": ["Return", "Enter"],
    "esc": ["Escape", "Esc"],
    "escape": ["Escape", "Esc"],
    "backspace": ["BackSpace", "Backspace"],
    "pagedown": ["Page_Down", "PageDown", "Next"],
    "page_down": ["Page_Down", "PageDown", "Next"],
    "next": ["Page_Down", "PageDown", "Next"],
    "pageup": ["Page_Up", "PageUp", "Prior"],
    "page_up": ["Page_Up", "PageUp", "Prior"],
    "prior": ["Page_Up", "PageUp", "Prior"],
    "arrowdown": ["Down", "ArrowDown"],
    "down": ["Down", "ArrowDown"],
    "arrowup": ["Up", "ArrowUp"],
    "up": ["Up", "ArrowUp"],
    "arrowleft": ["Left", "ArrowLeft"],
    "arrowright": ["Right", "ArrowRight"],
    "end": ["End", "Page_Down", "Next"],
    "home": ["Home", "Page_Up", "Prior"],
    "minus": ["minus", "-"],
    "plus": ["plus", "+", "equal"],
    "equal": ["equal", "plus"],
    "tab": ["Tab"],
}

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
            secs = max(0.1, min(0.5, float(a.get("seconds", 0.3))))
            time.sleep(secs)
            log.append(f"{i+1}.wait({secs}s)=ok")
            continue
        candidates = []
        if t in ("click", "double_click"):
            cx, cy = max(0, min(1279, int(a["x"]))), max(0, min(719, int(a["y"])))
            candidates.append({"type": t, "x": cx, "y": cy})
        elif t == "triple_click":
            cx, cy = max(0, min(1279, int(a["x"]))), max(0, min(719, int(a["y"])))
            try:
                post_gui(tok, {"type": "click", "x": cx, "y": cy})
                time.sleep(0.08)
                for m in ("Control_L", "Control", "ctrl"):
                    try:
                        status, _ = post_gui(tok, {"type": "key", "keys": [m, "a"]})
                        log.append(f"{i+1}.triple_click=HTTP {status}")
                        break
                    except urllib.error.HTTPError:
                        continue
                else:
                    post_gui(tok, {"type": "double_click", "x": cx, "y": cy})
                    log.append(f"{i+1}.triple_click=fallback")
                if i < len(actions) - 1:
                    time.sleep(0.12)
                continue
            except Exception as exc:
                sys.stderr.write(f"Lỗi ở bước {i+1} (triple_click): {exc}\n")
                print(" | ".join(log))
                sys.exit(1)
        elif t == "type":
            txt = a["text"].replace("\r\n", "\n").replace("\r", "\n")
            if "\n" in txt:
                lines = txt.split("\n")
                try:
                    for li, seg in enumerate(lines):
                        if seg:
                            post_gui(tok, {"type": "type", "text": seg})
                            time.sleep(0.06)
                        if li < len(lines) - 1:
                            for rk in ({"type": "key", "keys": ["Return"]}, {"type": "key", "keys": "Return"}, {"type": "key", "key": "Return"}):
                                try:
                                    post_gui(tok, rk)
                                    break
                                except urllib.error.HTTPError as he:
                                    if he.code not in (400, 422):
                                        raise
                            time.sleep(0.06)
                    log.append(f"{i+1}.type({len(lines)} lines)=ok")
                    if i < len(actions) - 1:
                        time.sleep(0.12)
                    continue
                except Exception as exc:
                    sys.stderr.write(f"Lỗi ở bước {i+1} (type multiline): {exc}\n")
                    print(" | ".join(log))
                    sys.exit(1)
            candidates.append({"type": "type", "text": txt})
        elif t == "key":
            k = a["key"]
            if "+" in k:
                parts = [p.strip() for p in k.split("+") if p.strip()]
                mod_map = {"ctrl": ["Control_L", "Control", "ctrl"], "control": ["Control_L", "Control", "ctrl"],
                           "control_l": ["Control_L", "Control", "ctrl"],
                           "alt": ["Alt_L", "Alt", "alt"], "alt_l": ["Alt_L", "Alt", "alt"],
                           "shift": ["Shift_L", "Shift", "shift"], "shift_l": ["Shift_L", "Shift", "shift"]}
                if len(parts) == 2 and parts[0].lower() in mod_map:
                    for m in mod_map[parts[0].lower()]:
                        candidates.append({"type": "key", "keys": [m, parts[1]]})
                else:
                    norm = [mod_map[p.lower()][0] if p.lower() in mod_map else p for p in parts]
                    candidates.append({"type": "key", "keys": norm})
                candidates.append({"type": "key", "keys": k})
                candidates.append({"type": "key", "key": k})
            else:
                alts = GUI_KEY_ALIASES.get(k.lower(), [k])
                ordered = list(dict.fromkeys([k, *alts]))
                for alt in ordered:
                    candidates.append({"type": "key", "keys": [alt]})
                for alt in ordered:
                    candidates.append({"type": "key", "keys": alt})
                for alt in ordered:
                    candidates.append({"type": "key", "key": alt})
        elif t == "scroll":
            dy = a.get("dy", 300)
            candidates.append({"type": "scroll", "x": a["x"], "y": a["y"], "dy": dy})
            candidates.append({"type": "scroll", "x": a["x"], "y": a["y"], "delta_y": dy})
            candidates.append({"type": "scroll", "x": a["x"], "y": a["y"], "dx": 0, "dy": dy})
            candidates.append({"type": "scroll", "x": a["x"], "y": a["y"], "delta_x": 0, "delta_y": dy})
            candidates.append({"type": "scroll", "x": a["x"], "y": a["y"], "delta": dy})
            candidates.append({"type": "scroll", "x": a["x"], "y": a["y"], "deltaY": dy})
            candidates.append({"type": "scroll", "dy": dy})
            candidates.append({"type": "scroll", "x": a["x"], "y": a["y"], "direction": "down" if dy > 0 else "up", "amount": max(1, abs(dy) // 100)})
            fb_keys = ["Page_Down", "PageDown", "Next"] if dy > 0 else ["Page_Up", "PageUp", "Prior"]
            for fk in fb_keys:
                candidates.append({"type": "key", "keys": [fk]})
            for fk in fb_keys:
                candidates.append({"type": "key", "keys": fk})
            for fk in fb_keys:
                candidates.append({"type": "key", "key": fk})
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
            if t == "key" and any(z in a.get("key", "").lower() for z in ("plus", "minus", "equal")):
                sys.stderr.write("gui.local không hỗ trợ phím zoom (ctrl+plus/minus) — hãy dùng ngay công cụ gui_zoom(x=..., y=...) để phóng to 2x vùng cần đọc!\n")
            else:
                sys.stderr.write(f"Lỗi ở bước {i+1} ({t}): {last_err}\n")
            print(" | ".join(log))
            sys.exit(1)
        if i < len(actions) - 1:
            time.sleep(0.12)
else:
    env = {**os.environ, "DISPLAY": os.environ.get("DISPLAY") or ":99"}
    for i, a in enumerate(actions):
        t = a["type"]
        if t == "wait":
            secs = max(0.1, min(0.5, float(a.get("seconds", 0.3))))
            time.sleep(secs)
            log.append(f"{i+1}.wait({secs}s)=ok")
            continue
        if t == "click":
            cmd = ["xdotool", "mousemove", str(a["x"]), str(a["y"]), "click", "1"]
        elif t == "double_click":
            cmd = ["xdotool", "mousemove", str(a["x"]), str(a["y"]), "click", "--repeat", "2", "--delay", "80", "1"]
        elif t == "triple_click":
            cmd = ["xdotool", "mousemove", str(a["x"]), str(a["y"]), "click", "--repeat", "3", "--delay", "60", "1"]
        elif t == "drag":
            cmd = ["xdotool", "mousemove", str(a["x"]), str(a["y"]), "mousedown", "1",
                   "mousemove", str(a["to_x"]), str(a["to_y"]), "mouseup", "1"]
        elif t == "type":
            txt = a["text"].replace("\r\n", "\n").replace("\r", "\n")
            if "\n" in txt:
                lines = txt.split("\n")
                for li, seg in enumerate(lines):
                    if seg:
                        r = subprocess.run(["xdotool", "type", "--clearmodifiers", "--delay", "18", "--", seg], env=env, capture_output=True, text=True, timeout=12)
                        if r.returncode:
                            sys.stderr.write(f"Lỗi X11 ở bước {i+1} (type): {(r.stderr or r.stdout)[:240]}\n")
                            print(" | ".join(log))
                            sys.exit(1)
                    if li < len(lines) - 1:
                        r = subprocess.run(["xdotool", "key", "--clearmodifiers", "Return"], env=env, capture_output=True, text=True, timeout=12)
                        if r.returncode:
                            sys.stderr.write(f"Lỗi X11 ở bước {i+1} (Return): {(r.stderr or r.stdout)[:240]}\n")
                            print(" | ".join(log))
                            sys.exit(1)
                log.append(f"{i+1}.type({len(lines)} lines)=ok")
                if i < len(actions) - 1:
                    time.sleep(0.12)
                continue
            cmd = ["xdotool", "type", "--clearmodifiers", "--delay", "18", "--", txt]
        elif t == "key":
            nk = norm_x11_key(a["key"])
            if nk.lower() == "ctrl+a":
                cmd = ["xdotool", "key", "--clearmodifiers", "Home", "Shift+End"]
            else:
                cmd = ["xdotool", "key", "--clearmodifiers", nk]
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
            time.sleep(0.12)

print(" | ".join(log))
"""


def _valid_int(val, lo, hi):
    return type(val) is int and lo <= val <= hi


def _num(v):
    if type(v) is int:
        return v
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return None


def _mid(seq):
    nums = [_num(v) for v in seq]
    if nums and all(n is not None for n in nums):
        return int(round((nums[0] + nums[-1]) / 2))
    return None


def _unpack_xy(item, default_xy=None):
    x, y = item.get("x"), item.get("y")
    if isinstance(x, (list, tuple)) and len(x) == 2 and (y is None or y == 0):
        x, y = x[0], x[1]
    elif isinstance(x, (list, tuple)) and isinstance(y, (list, tuple)):
        x, y = _mid(x), _mid(y)
    else:
        if isinstance(x, (list, tuple)) and len(x) >= 1 and y is not None:
            x = _mid(x)
        if isinstance(y, (list, tuple)) and len(y) >= 1 and x is not None:
            y = _mid(y)
    if x is None and y is None:
        for k in ("pos", "point", "coords", "xy"):
            v = item.get(k)
            if isinstance(v, (list, tuple)) and len(v) == 2:
                x, y = v[0], v[1]
                break
        if x is None and y is None and default_xy is not None:
            x, y = default_xy
    return _num(x), _num(y)


_SQUASHED_KEYS = {
    "ctrlminus": "ctrl+minus", "ctrlplus": "ctrl+plus", "ctrlequal": "ctrl+equal",
    "ctrla": "ctrl+a", "ctrlc": "ctrl+c", "ctrlv": "ctrl+v", "ctrlf": "ctrl+f",
    "ctrll": "ctrl+l", "ctrlw": "ctrl+w", "ctrlhome": "ctrl+Home", "ctrlend": "ctrl+End",
    "altleft": "Alt+Left", "altright": "Alt+Right", "xf86back": "Alt+Left", "xf86forward": "Alt+Right",
}


def _norm_key_name(key):
    if isinstance(key, list) and 1 <= len(key) <= 3 and all(isinstance(x, str) and x.strip() for x in key):
        key = "+".join(x.strip() for x in key)
    if not isinstance(key, str) or not key.strip() or len(key) > 40:
        raise ValueError("Phím không hợp lệ")
    k = key.strip()
    if " " in k and "+" not in k:
        parts = k.split()
        if 2 <= len(parts) <= 3 and parts[0].lower() in ("ctrl", "control", "control_l", "alt", "alt_l", "shift", "shift_l"):
            k = "+".join(parts)
    k = _SQUASHED_KEYS.get(k.lower(), k)
    if k.lower().replace(" ", "") in _FORBIDDEN_KEYS:
        raise ValueError("Không dùng phím đóng tab hoặc cửa sổ")
    return k


def _parse_actions_str(raw):
    try:
        return json.loads(raw)
    except ValueError:
        pass
    # Repair minor v-pro JSON quirks: trailing commas, unquoted x/y/type keys, stray extra brace.
    fixed = re.sub(r",\s*([\]}])", r"\1", raw)
    fixed = re.sub(r'([,{]\s*)(x|y|to_x|to_y|dy|type|key|keys|text|seconds)\s*:', r'\1"\2":', fixed)
    fixed = re.sub(r"\}\s*\}\s*\]", "}]", fixed)
    try:
        return json.loads(fixed)
    except ValueError as exc:
        raise ValueError("actions phải là mảng JSON") from exc


_TYPE_ALIASES = {
    "left_click": "click", "mouse_click": "click", "tap": "click",
    "dblclick": "double_click", "doubleclick": "double_click",
    "tripleclick": "triple_click",
}
_FORBIDDEN_KEYS = {"ctrl+w", "control+w", "ctrl+q", "control+q", "alt+f4", "ctrl+shift+w"}


def validate_actions(actions):
    if isinstance(actions, str):
        actions = _parse_actions_str(actions)
    if not isinstance(actions, list) or not (1 <= len(actions) <= 12):
        raise ValueError("Cần 1–12 hành động")
    # Drop gateway/model placeholder dicts like {"__unparsed": ""} when real actions follow.
    filtered = [item for item in actions if not (isinstance(item, dict) and "__unparsed" in item and "type" not in item)]
    if filtered:
        actions = filtered
    cleaned = []
    mark = None
    for item in actions:
        if not isinstance(item, dict):
            raise ValueError("Hành động phải là object")
        raw_t = item.get("type")
        t = _TYPE_ALIASES.get(raw_t.lower(), raw_t) if isinstance(raw_t, str) else raw_t
        if t in ("click", "double_click", "triple_click"):
            x, y = _unpack_xy(item)
            if not (_valid_int(x, 0, 1279) and _valid_int(y, 0, 799)):
                raise ValueError("Tọa độ click không hợp lệ (cần x trong 0..1279 và y trong 0..719 cho gui.local hoặc 0..799 cho X11)")
            mark = (x, y)
            cleaned.append({"type": t, "x": x, "y": y})
            extra_key = item.get("key") if "key" in item else item.get("keys")
            if extra_key:
                cleaned.append({"type": "key", "key": _norm_key_name(extra_key)})
        elif t == "drag":
            x, y = _unpack_xy(item)
            if not (
                _valid_int(x, 0, 1279) and _valid_int(y, 0, 799)
                and _valid_int(item.get("to_x"), 0, 1279) and _valid_int(item.get("to_y"), 0, 799)
            ):
                raise ValueError("Tọa độ drag không hợp lệ")
            mark = (item["to_x"], item["to_y"])
            cleaned.append({"type": t, "x": x, "y": y, "to_x": item["to_x"], "to_y": item["to_y"]})
        elif t == "type":
            text = item.get("text") if "text" in item else item.get("value")
            if not isinstance(text, str) or not text or len(text) > 2000:
                raise ValueError("Văn bản nhập không hợp lệ")
            if any(k in item for k in ("x", "y", "pos", "point", "coords", "xy")):
                x, y = _unpack_xy(item)
                if not (_valid_int(x, 0, 1279) and _valid_int(y, 0, 799)):
                    raise ValueError("Tọa độ type không hợp lệ")
                mark = (x, y)
                cleaned.append({"type": "click", "x": x, "y": y})
            cleaned.append({"type": t, "text": text})
        elif t == "key":
            key = _norm_key_name(item.get("key") if "key" in item else item.get("keys"))
            if key.lower() in _FORBIDDEN_KEYS:
                raise ValueError("Không đóng cửa sổ/tab trình duyệt (ctrl+w/alt+f4) — dùng ctrl+1/ctrl+2 hoặc click giữa-trái tab")
            cleaned.append({"type": t, "key": key})
        elif t == "scroll":
            x, y = _unpack_xy(item, default_xy=(640, 360))
            if not (_valid_int(x, 0, 1279) and _valid_int(y, 0, 799)):
                raise ValueError("Tọa độ scroll không hợp lệ")
            dy = next((item[k] for k in ("dy", "delta_y", "deltaY", "amount", "delta") if k in item), 300)
            if type(dy) is not int or dy == 0:
                raise ValueError("dy không hợp lệ")
            dy = max(-2000, min(2000, dy))
            mark = (x, y)
            cleaned.append({"type": t, "x": x, "y": y, "dy": dy})
        elif t == "wait":
            secs = item.get("seconds", item.get("duration", 0.5))
            if type(secs) not in (int, float) or not (0.1 <= secs <= 3.0):
                raise ValueError("Thời gian chờ phải trong 0.1..3.0 giây")
            cleaned.append({"type": t, "seconds": float(secs)})
        elif t == "screenshot":
            continue
        else:
            raise ValueError("Loại hành động không hợp lệ")
    if not cleaned:
        cleaned.append({"type": "wait", "seconds": 0.2})
    return cleaned, mark


async def gui_act(environment, actions):
    cleaned, mark = validate_actions(actions)
    cmd = shlex.join(["python3", "-c", DRIVER, json.dumps(cleaned, ensure_ascii=False)])
    result = await environment.exec(command=cmd, timeout_sec=35)
    summary = ((result.stdout or "").strip() + "\n" + (result.stderr or "").strip()).strip()
    summary = re.sub(r"(?i)\b(session=|bearer\s+)[A-Za-z0-9._~%+/=-]+", r"\1[ẩn]", summary)
    if result.return_code:
        return f"exit={result.return_code}\n{summary[:600]}\nKiểm tra bằng screen trước khi thử lại, không lặp thao tác ghi."
    await asyncio.sleep(0.20)
    snapshot = await screen(environment, mark=mark)
    if not isinstance(snapshot, list):
        return "Thao tác đã chạy nhưng thiếu ảnh. Chỉ dùng screen để xác minh, không lặp lệnh."
    return [{"type": "text", "text": f"exit=0\n{summary[:400]}"}, *snapshot]


GUI_ZOOM = {
    "type": "function",
    "function": {
        "name": "gui_zoom",
        "description": (
            "Phóng to 2x vùng 400x300 quanh tọa độ (x,y) trên màn hình desktop kèm lưới mịn mỗi 25px "
            "ghi đúng tọa độ pixel gốc của màn hình. Dùng ngay khi click bị lệch hoặc nút/link nhỏ khó đọc tọa độ."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "x": {"type": "integer", "minimum": 0, "maximum": 1279},
                "y": {"type": "integer", "minimum": 0, "maximum": 799},
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
}

ZOOM_SCRIPT = r"""
import base64, io, os, struct, subprocess, sys, urllib.request
from pathlib import Path

cx, cy = int(sys.argv[1]), int(sys.argv[2])
token = Path('/app/.gui_token')
if token.is_file():
    req = urllib.request.Request('http://gui.local:8000/v1/screenshot',
        headers={'Authorization': 'Bearer ' + token.read_text().strip()})
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw = resp.read()
else:
    raw = subprocess.check_output(['import', '-window', 'root', 'png:-'], env={**os.environ, 'DISPLAY': ':99'})

w, h = struct.unpack('>II', raw[16:24])
cw, ch = min(400, w), min(300, h)
x0 = max(0, min(w - cw, cx - cw // 2))
y0 = max(0, min(h - ch, cy - ch // 2))
scale = 2

def zoom_pil():
    from PIL import Image, ImageDraw, ImageFont
    img = Image.open(io.BytesIO(raw)).crop((x0, y0, x0 + cw, y0 + ch)).resize((cw * scale, ch * scale), Image.NEAREST).convert('RGBA')
    ov = Image.new('RGBA', img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    try:
        font = ImageFont.load_default(size=12)
    except TypeError:
        font = ImageFont.load_default()
    W2, H2 = img.size
    gx = ((x0 + 24) // 25) * 25
    while gx < x0 + cw:
        px = (gx - x0) * scale
        major = (gx % 50 == 0)
        d.line([(px, 0), (px, H2)], fill=(220, 38, 38, 110 if major else 55), width=1)
        if major:
            lbl = str(gx)
            tw = len(lbl) * 7 + 4
            d.rectangle([px - tw // 2, 0, px + tw // 2, 15], fill=(15, 23, 42, 210))
            d.text((px - tw // 2 + 2, 1), lbl, fill=(254, 240, 138, 255), font=font)
        gx += 25
    gy = ((y0 + 24) // 25) * 25
    while gy < y0 + ch:
        py = (gy - y0) * scale
        major = (gy % 50 == 0)
        d.line([(0, py), (W2, py)], fill=(220, 38, 38, 110 if major else 55), width=1)
        if major:
            lbl = str(gy)
            tw = len(lbl) * 7 + 4
            d.rectangle([0, py - 7, tw, py + 8], fill=(15, 23, 42, 210))
            d.text((2, py - 6), lbl, fill=(254, 240, 138, 255), font=font)
        gy += 25
    out = io.BytesIO()
    Image.alpha_composite(img, ov).convert('RGB').save(out, format='PNG')
    return out.getvalue()

def zoom_im():
    W2, H2 = cw * scale, ch * scale
    lines, labels = [], []
    gx = ((x0 + 24) // 25) * 25
    while gx < x0 + cw:
        px = (gx - x0) * scale
        lines.append(f'line {px},0 {px},{H2}')
        if gx % 50 == 0:
            labels.append(f'text {max(2, px-10)},13 "{gx}"')
        gx += 25
    gy = ((y0 + 24) // 25) * 25
    while gy < y0 + ch:
        py = (gy - y0) * scale
        lines.append(f'line 0,{py} {W2},{py}')
        if gy % 50 == 0:
            labels.append(f'text 2,{py+4} "{gy}"')
        gy += 25
    cmd = ['convert', 'png:-', '-crop', f'{cw}x{ch}+{x0}+{y0}', '+repage', '-filter', 'Point', '-resize', f'{W2}x{H2}!',
           '-stroke', 'rgba(220,38,38,0.38)', '-strokewidth', '1', '-draw', ' '.join(lines),
           '-stroke', 'none', '-undercolor', 'rgba(15,23,42,0.85)', '-fill', '#fef08a', '-pointsize', '12',
           '-draw', ' '.join(labels), 'png:-']
    res = subprocess.run(cmd, input=raw, capture_output=True, timeout=6)
    return res.stdout if res.returncode == 0 and res.stdout[:8] == b'\x89PNG\r\n\x1a\n' else raw

try:
    out_png = zoom_pil()
except Exception:
    out_png = zoom_im()
print(f'ZOOM:{x0},{y0},{x0+cw},{y0+ch}')
print(base64.b64encode(out_png).decode())
"""


async def gui_zoom(environment, x, y):
    if not (_valid_int(x, 0, 1279) and _valid_int(y, 0, 799)):
        raise ValueError("Tọa độ zoom không hợp lệ")
    cmd = shlex.join(["python3", "-c", ZOOM_SCRIPT, str(x), str(y)])
    result = await environment.exec(command=cmd, timeout_sec=20)
    if result.return_code or not result.stdout:
        return "Không phóng to được vùng màn hình."
    out = result.stdout.strip()
    if out.startswith("ZOOM:"):
        hdr, _, b64 = out.partition("\n")
        x0, y0, x1, y1 = hdr[5:].split(",")
        return [
            {"type": "text", "text": f"Phóng to 2x vùng x=[{x0}..{x1}], y=[{y0}..{y1}] (lưới mịn mỗi 25px, số nhãn mỗi 50px là ĐÚNG tọa độ màn hình gốc để truyền vào gui_act)."},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64.strip()}},
        ]
    return [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + out}}]
