"""Image, PDF page rendering, and desktop screenshot tools."""
import shlex

VIEW = {
    "type": "function",
    "function": {
        "name": "view_image",
        "description": "Đọc trực tiếp ảnh, ảnh chụp màn hình hoặc một trang PDF từ đường dẫn tuyệt đối trong container.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "page": {"type": "integer", "minimum": 1},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
}

RENDER = """
import sys,base64,subprocess
path,page=sys.argv[1:]
if path.lower().endswith('.pdf'):
    cmd=['pdftoppm','-singlefile','-f',page,'-l',page,'-scale-to','1800','-jpeg',path]
else:
    cmd=['convert',path,'-thumbnail','1800x1800>','-quality','92','jpeg:-']
print(base64.b64encode(subprocess.check_output(cmd)).decode())
"""


async def view_image(environment, path, page=1):
    if not isinstance(path, str) or not path.startswith("/") or type(page) is not int or page < 1:
        raise ValueError
    result = await environment.exec(command=shlex.join(["python3", "-c", RENDER, path, str(page)]),
                                    timeout_sec=25)
    if result.return_code or not result.stdout:
        return "Không mở được ảnh: " + (result.stderr or "")[-500:]
    return [{"type": "image_url", "image_url": {
        "url": "data:image/jpeg;base64," + result.stdout.strip()}}]


SCREEN = {
    "type": "function",
    "function": {
        "name": "screen",
        "description": "Chụp trạng thái mới của desktop sau thao tác GUI hoặc X11.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
}

CAPTURE = """
import base64,os,subprocess,urllib.request
from pathlib import Path
token=Path('/app/.gui_token')
if token.is_file():
    request=urllib.request.Request('http://gui.local:8000/v1/screenshot',
        headers={'Authorization':'Bearer '+token.read_text().strip()})
    with urllib.request.urlopen(request,timeout=10) as response:
        data=response.read()
else:
    data=subprocess.check_output(['import','-window','root','png:-'],env={**os.environ,'DISPLAY':':99'})
print(base64.b64encode(data).decode())
"""


async def screen(environment):
    result = await environment.exec(command=shlex.join(["python3", "-c", CAPTURE]), timeout_sec=20)
    if result.return_code or not result.stdout:
        return "Không chụp được desktop. Kiểm tra GUI hoặc DISPLAY."
    return [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + result.stdout.strip()}}]
