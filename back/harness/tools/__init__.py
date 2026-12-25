"""Container tools and helper utilities for the agent."""
import json
import asyncio
import re
from copy import deepcopy

from .documents import rules
from .evidence import PAGES, view_pages
from .gui import GUI_ACT, GUI_ZOOM, gui_act, gui_zoom
from .legacy import candidates
from .shell import SHELL, shell
from .verify import verify
from .vision import SCREEN, VIEW, X11_FILL, screen, view_image, x11_fill

from .web import WEB, read_tables
from .sales import SALES, sales_summary
from .site import FORMS, web_forms

GUI_STEP = deepcopy(SHELL)
GUI_STEP["function"].update(
    name="gui_step",
    description="Chạy một lệnh shell thao tác GUI theo đề rồi tự chụp màn hình có lưới tọa độ. Ưu tiên dùng gui_act thay cho viết lệnh thủ công. Không tự lặp thao tác ghi."
)


async def gui_step(environment, command):
    run_cmd = command
    if isinstance(command, str) and ("xdotool" in command or "import " in command) and "DISPLAY=" not in command:
        run_cmd = "export DISPLAY=${DISPLAY:-:99}; " + command
    result = await shell(environment, run_cmd)
    if not result.startswith("exit=0\n"):
        return result + "\nKiểm tra bằng screen trước khi thử lại."
    await asyncio.sleep(0.35)
    mark = None
    if isinstance(command, str):
        hits = re.findall(r"mousemove\s+(?:--sync\s+)?(\d{1,4})\s+(\d{1,4})", command)
        if hits:
            x, y = int(hits[-1][0]), int(hits[-1][1])
            if 0 <= x < 1280 and 0 <= y < 800:
                mark = (x, y)
    snapshot = await screen(environment, mark=mark)
    if not isinstance(snapshot, list):
        return "Lệnh đã chạy nhưng thiếu ảnh. Chỉ dùng screen để xác minh, không lặp lệnh."
    return [{"type": "text", "text": result[:800]}, *snapshot]


TOOLS = {
    "gui_act": (GUI_ACT, gui_act),
    "gui_zoom": (GUI_ZOOM, gui_zoom),
    "gui_step": (GUI_STEP, gui_step),
    "x11_fill": (X11_FILL, x11_fill),
    "view_pages": (PAGES, view_pages),
    "web_forms": (FORMS, web_forms),
    "read_tables": (WEB, read_tables),
    "sales_summary": (SALES, sales_summary),
    "shell": (SHELL, shell),
    "view_image": (VIEW, view_image),
    "screen": (SCREEN, screen),
}


def schemas_for(desktop=False, web=False, sales=False, pages=False, form=False):
    enabled = {"gui_act": desktop, "gui_zoom": desktop, "x11_fill": desktop and form, "view_pages": pages, "gui_step": desktop, "screen": desktop, "web_forms": web, "read_tables": web, "sales_summary": sales}
    result = [deepcopy(entry[0]) for key, entry in TOOLS.items() if enabled.get(key, True)]
    for schema in result:
        schema["function"]["parameters"]["properties"]["note"] = {
            "type": "string", "description": "Ghi nhớ dữ kiện đã xác minh từ bước trước, kèm nguồn. Không chứa token, cookie hay lệnh."
        }
    return result


async def dispatch(environment, call):
    try:
        _, handler = TOOLS[call.function.name]
        args = json.loads(call.function.arguments)
        if not isinstance(args, dict):
            raise ValueError
        args.pop("note", None)
        if call.function.name=="gui_act":
            from .gui import validate_actions
            try:
                validate_actions(args.get("actions"))
            except ValueError as exc:
                return f"Chưa thực thi GUI. {exc}. Chia thành tối đa 12 thao tác. click cần x,y. key cần key. type cần text."
        return await handler(environment, **args)
    except (KeyError, TypeError, ValueError):
        if call.function.name == "screen":
            return 'Không thao tác nào được chạy. Chụp bằng screen({"capture":true}). Muốn thao tác hãy dùng gui_act hoặc shell({"command":"..."}).'
        return "Tên công cụ hoặc tham số không hợp lệ. Hãy sửa và gọi lại."


__all__ = [
    "GUI_ACT",
    "GUI_ZOOM",
    "gui_act",
    "gui_zoom",
    "gui_step",
    "x11_fill",
    "web_forms",
    "view_pages",
    "SCREEN",
    "SHELL",
    "TOOLS",
    "VIEW",
    "candidates",
    "dispatch",
    "rules",
    "schemas_for",
    "screen",
    "shell",
    "verify",
    "view_image",
]
