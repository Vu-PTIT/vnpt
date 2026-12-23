"""Image, PDF page rendering, and desktop screenshot tools."""
import shlex
import asyncio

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
        "description": "Chỉ chụp desktop. Gọi screen với capture=true. Mọi lệnh và thao tác chuột/phím phải dùng shell.",
        "parameters": {"type": "object", "properties": {"capture": {"type": "boolean", "enum": [True]}},
                       "required": ["capture"], "additionalProperties": False},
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


X11_FILL = {"type":"function","function":{
    "name":"x11_fill",
    "description":"Điền 3 hoặc 4 ô liên tiếp của form X11 theo thứ tự Tab, bắt đầu ở tọa độ ô đầu. Trả ảnh kiểm tra, CHƯA bấm Lưu. Sau khi đúng, dùng gui_step bấm Lưu đáp án một lần.",
    "parameters":{"type":"object","properties":{
        "x":{"type":"integer","minimum":0,"maximum":1279},
        "y":{"type":"integer","minimum":0,"maximum":799},
        "values":{"type":"array","items":{"type":"string"},"minItems":3,"maxItems":4}},
        "required":["x","y","values"],"additionalProperties":False}
}}


async def x11_fill(environment, x, y, values):
    if type(x) is not int or type(y) is not int or not (0<=x<1280 and 0<=y<800):
        raise ValueError
    if not isinstance(values,list) or len(values) not in (3,4):
        raise ValueError
    commands = [shlex.join(["xdotool","mousemove",str(x),str(y),"click","1"])]
    for index,value in enumerate(values):
        if not isinstance(value,str) or not value.strip() or not value.isprintable() or len(value)>200:
            raise ValueError
        if index:
            commands.append("xdotool key Tab")
        commands += ["xdotool key ctrl+a", shlex.join(["xdotool","type","--delay","20","--",value])]
    command = "export DISPLAY=:99 && " + " && ".join(commands)
    result = await environment.exec(command=command,timeout_sec=28)
    if result.return_code:
        return "Chưa xác nhận nhập đủ. Dùng screen để kiểm tra trước khi tiếp tục."
    await asyncio.sleep(0.25)
    snapshot = await screen(environment)
    if not isinstance(snapshot,list):
        return "Đã nhập nhưng chưa lưu. Dùng screen kiểm tra."
    return [{"type":"text","text":"Chưa lưu. Đối chiếu từng ô và dấu tiếng Việt rồi dùng gui_step bấm Lưu đáp án."}, *snapshot]


async def screen(environment, capture=True):
    if capture is not True:
        raise ValueError
    result = await environment.exec(command=shlex.join(["python3", "-c", CAPTURE]), timeout_sec=20)
    if result.return_code or not result.stdout:
        return "Không chụp được desktop. Kiểm tra GUI hoặc DISPLAY."
    return [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + result.stdout.strip()}}]
