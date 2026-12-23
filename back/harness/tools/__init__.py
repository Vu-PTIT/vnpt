"""Container tools and helper utilities for the agent."""
import json

from .documents import rules
from .legacy import candidates
from .shell import SHELL, shell
from .verify import verify
from .vision import SCREEN, VIEW, screen, view_image

from .web import WEB, read_tables
from .sales import SALES, sales_summary

TOOLS = {
    "read_tables": (WEB, read_tables),
    "sales_summary": (SALES, sales_summary),
    "shell": (SHELL, shell),
    "view_image": (VIEW, view_image),
    "screen": (SCREEN, screen),
}


def schemas_for(desktop=False, web=False, sales=False):
    enabled = {"screen": desktop, "read_tables": web, "sales_summary": sales}
    return [entry[0] for key, entry in TOOLS.items() if enabled.get(key, True)]


async def dispatch(environment, call):
    try:
        _, handler = TOOLS[call.function.name]
        args = json.loads(call.function.arguments)
        if not isinstance(args, dict):
            raise ValueError
        return await handler(environment, **args)
    except (KeyError, TypeError, ValueError):
        return "Tên công cụ hoặc tham số không hợp lệ. Hãy sửa và gọi lại."


__all__ = [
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
