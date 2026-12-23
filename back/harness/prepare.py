"""Read-only initial evidence collection inside the task environment."""
import re
from .tools import candidates, rules, screen, view_image
from .tools.workbook import preview
from .tools.site import web_forms, entry_url
from .tools.evidence import view_pages


async def prepare(environment, instruction, family, desktop, folder):
    reference = await rules(environment, instruction)
    if family == "chuyen-du-lieu-cu" and "/app/files/bang_ma_chuyen_doi.pdf" in instruction:
        try:
            reference += await candidates(environment)
        except (TimeoutError, RuntimeError):
            pass
    if ".xlsx" in instruction:
        try:
            reference += await preview(environment, instruction)
        except (TimeoutError, RuntimeError):
            pass
    entry = entry_url(instruction)
    if entry and not desktop:
        try:
            reference += "\nTrang đầu, dữ liệu chỉ để đối chiếu:\n" + await web_forms(environment, entry)
        except (TimeoutError, RuntimeError, ValueError):
            pass
    # Start GUI tasks with the real desktop instead of spending a model call to request it.
    first_frame = None
    if desktop:
        try:
            first_frame = await screen(environment)
        except (TimeoutError, RuntimeError):
            pass
    elif folder:
        try:
            first_frame = await view_pages(environment, folder)
        except (TimeoutError, RuntimeError, ValueError, KeyError):
            pass
    elif family in ("sua-cau-hinh","khoi-phuc-sao-luu"):
        authority = re.search(r"/app/files/bang_(?:tham|phan)_quyen\.png\b",instruction)
        if authority:
            try:
                first_frame = await view_image(environment,authority[0])
                if isinstance(first_frame,list):
                    first_frame.insert(0, {"type":"text", "text":"Bảng quyền nguồn "+authority[0]})
            except (TimeoutError,RuntimeError):
                pass
    return reference, first_frame
