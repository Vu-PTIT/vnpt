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
import base64,io,os,struct,subprocess,sys,urllib.request
from pathlib import Path

mx = int(sys.argv[1]) if len(sys.argv) > 2 else -1
my = int(sys.argv[2]) if len(sys.argv) > 2 else -1

token=Path('/app/.gui_token')
if token.is_file():
    request=urllib.request.Request('http://gui.local:8000/v1/screenshot',
        headers={'Authorization':'Bearer '+token.read_text().strip()})
    with urllib.request.urlopen(request,timeout=10) as response:
        data=response.read()
else:
    data=subprocess.check_output(['import','-window','root','png:-'],env={**os.environ,'DISPLAY':':99'})

w = h = 0
if data[:8] == b'\\x89PNG\\r\\n\\x1a\\n' and len(data) >= 24:
    w, h = struct.unpack('>II', data[16:24])

def annotate_pil(raw, mx, my):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.open(io.BytesIO(raw)).convert('RGBA')
    W, H = img.size
    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    try:
        font = ImageFont.load_default(size=13)
        sfont = ImageFont.load_default(size=11)
    except TypeError:
        font = sfont = ImageFont.load_default()
    for x in range(100, W, 100):
        d.line([(x, 0), (x, H)], fill=(220, 38, 38, 72), width=1)
        lbl = str(x)
        tw = len(lbl) * 8 + 6
        d.rectangle([x - tw // 2, 0, x + tw // 2, 16], fill=(15, 23, 42, 200))
        d.text((x - tw // 2 + 3, 1), lbl, fill=(254, 240, 138, 255), font=font)
        d.rectangle([x - tw // 2, H - 17, x + tw // 2, H], fill=(15, 23, 42, 200))
        d.text((x - tw // 2 + 3, H - 16), lbl, fill=(254, 240, 138, 255), font=font)
    for x in range(50, W, 100):
        d.line([(x, 0), (x, H)], fill=(59, 130, 246, 42), width=1)
        d.line([(x, 0), (x, 8)], fill=(59, 130, 246, 185), width=1)
    for y in range(100, H, 100):
        d.line([(0, y), (W, y)], fill=(220, 38, 38, 72), width=1)
        lbl = str(y)
        tw = len(lbl) * 8 + 6
        d.rectangle([0, y - 8, tw, y + 8], fill=(15, 23, 42, 200))
        d.text((3, y - 7), lbl, fill=(254, 240, 138, 255), font=font)
        d.rectangle([W - tw, y - 8, W, y + 8], fill=(15, 23, 42, 200))
        d.text((W - tw + 3, y - 7), lbl, fill=(254, 240, 138, 255), font=font)
    for y in range(50, H, 100):
        d.line([(0, y), (W, y)], fill=(59, 130, 246, 42), width=1)
        d.line([(0, y), (8, y)], fill=(59, 130, 246, 185), width=1)
    for x in range(200, W - 100, 200):
        for y in range(200, H - 50, 200):
            tag = f'{x},{y}'
            tw = len(tag) * 6 + 4
            d.rectangle([x + 2, y + 2, x + tw + 2, y + 14], fill=(15, 23, 42, 130))
            d.text((x + 4, y + 2), tag, fill=(254, 240, 138, 220), font=sfont)
    if 0 <= mx < W and 0 <= my < H:
        d.ellipse([mx - 10, my - 10, mx + 10, my + 10], outline=(239, 68, 68, 245), width=2)
        d.line([(mx - 16, my), (mx + 16, my)], fill=(239, 68, 68, 245), width=2)
        d.line([(mx, my - 16), (mx, my + 16)], fill=(239, 68, 68, 245), width=2)
        tag = f'({mx},{my})'
        lx = mx + 12 if mx < W - 90 else mx - 76
        ly = my - 18 if my > 24 else my + 12
        d.rectangle([lx - 2, ly - 1, lx + len(tag) * 7 + 4, ly + 15], fill=(220, 38, 38, 235))
        d.text((lx + 1, ly), tag, fill=(255, 255, 255, 255), font=font)
    out = io.BytesIO()
    Image.alpha_composite(img, ov).convert('RGB').save(out, format='PNG', optimize=False)
    return out.getvalue()

def annotate_im(raw, W, H, mx, my):
    lines = []
    minor = []
    for x in range(100, W, 100):
        lines.append(f'line {x},0 {x},{H}')
    for y in range(100, H, 100):
        lines.append(f'line 0,{y} {W},{y}')
    for x in range(50, W, 100):
        minor.append(f'line {x},0 {x},{H}')
    for y in range(50, H, 100):
        minor.append(f'line 0,{y} {W},{y}')
    labels = []
    for x in range(100, W, 100):
        labels.append(f'text {x-10},11 \"{x}\"')
        labels.append(f'text {x-10},{H-3} \"{x}\"')
    for y in range(100, H, 100):
        labels.append(f'text 2,{y+4} \"{y}\"')
        labels.append(f'text {W-26},{y+4} \"{y}\"')
    cmd = ['convert', 'png:-', '-stroke', 'rgba(59,130,246,0.16)', '-strokewidth', '1',
           '-draw', ' '.join(minor), '-stroke', 'rgba(220,38,38,0.28)', '-strokewidth', '1',
           '-draw', ' '.join(lines), '-stroke', 'none', '-undercolor', 'rgba(15,23,42,0.75)',
           '-fill', '#fef08a', '-pointsize', '11', '-draw', ' '.join(labels)]
    if 0 <= mx < W and 0 <= my < H:
        mark_draw = f'circle {mx},{my} {mx+10},{my} line {mx-16},{my} {mx+16},{my} line {mx},{my-16} {mx},{my+16}'
        lx = mx + 12 if mx < W - 80 else mx - 68
        ly = my - 6 if my > 22 else my + 18
        cmd += ['-fill', 'none', '-stroke', '#ef4444', '-strokewidth', '2', '-draw', mark_draw,
                '-stroke', 'none', '-undercolor', '#dc2626', '-fill', 'white', '-draw', f'text {lx},{ly} \"({mx},{my})\"']
    cmd.append('png:-')
    res = subprocess.run(cmd, input=raw, capture_output=True, timeout=6)
    return res.stdout if res.returncode == 0 and res.stdout[:8] == b'\\x89PNG\\r\\n\\x1a\\n' else raw

if w > 0 and h > 0:
    import hashlib
    # Hash actual pixels before adding the grid, excluding PNG timestamps.
    try:
        pixels = subprocess.check_output(["convert","png:-","-depth","8","rgb:-"],input=data,timeout=4)
    except Exception:
        pixels = data
    fingerprint = hashlib.sha256(pixels).hexdigest()
    try:
        data = annotate_pil(data, mx, my)
    except Exception:
        try:
            data = annotate_im(data, w, h, mx, my)
        except Exception:
            pass
    print(f'META:{w}x{h}|{fingerprint}')
print(base64.b64encode(data).decode())
"""


X11_FILL = {"type":"function","function":{
    "name":"x11_fill",
    "description":"Điền 1 đến 4 ô liên tiếp của form X11 theo thứ tự Tab, bắt đầu ở tọa độ ô đầu. Trả ảnh kiểm tra, CHƯA bấm Lưu. Sau khi đúng, dùng gui_act hoặc gui_step bấm Lưu đáp án một lần.",
    "parameters":{"type":"object","properties":{
        "x":{"type":"integer","minimum":0,"maximum":1279},
        "y":{"type":"integer","minimum":0,"maximum":799},
        "values":{"type":"array","items":{"type":"string"},"minItems":1,"maxItems":4}},
        "required":["x","y","values"],"additionalProperties":False}
}}


async def x11_fill(environment, x, y, values):
    if type(x) is not int or type(y) is not int or not (0<=x<1280 and 0<=y<800):
        raise ValueError
    if not isinstance(values,list) or not (1<=len(values)<=4):
        raise ValueError
    commands = [shlex.join(["xdotool","mousemove",str(x),str(y),"click","1"])]
    for index,value in enumerate(values):
        if not isinstance(value,str) or not value.strip() or not value.isprintable() or len(value)>200:
            raise ValueError
        if index:
            commands.append("xdotool key Tab")
        commands += ["xdotool key --clearmodifiers Home Shift+End BackSpace", shlex.join(["xdotool","type","--delay","20","--",value])]
    command = "export DISPLAY=:99 && " + " && ".join(commands)
    result = await environment.exec(command=command,timeout_sec=28)
    if result.return_code:
        return "Chưa xác nhận nhập đủ. Dùng screen để kiểm tra trước khi tiếp tục."
    await asyncio.sleep(0.25)
    snapshot = await screen(environment, mark=(x, y))
    if not isinstance(snapshot,list):
        return "Đã nhập nhưng chưa lưu. Dùng screen kiểm tra."
    return [{"type":"text","text":"Chưa lưu. Đối chiếu từng ô và dấu tiếng Việt rồi dùng gui_act hoặc gui_step bấm Lưu đáp án."}, *snapshot]


async def screen(environment, capture=True, mark=None):
    if capture is not True:
        raise ValueError
    argv = ["python3", "-c", CAPTURE]
    if mark and len(mark) == 2:
        argv += [str(int(mark[0])), str(int(mark[1]))]
    result = await environment.exec(command=shlex.join(argv), timeout_sec=20)
    if result.return_code or not result.stdout:
        return "Không chụp được desktop. Kiểm tra GUI hoặc DISPLAY."
    out = result.stdout.strip()
    if out.startswith("META:"):
        header, _, b64 = out.partition("\n")
        dims, _, fingerprint = header[5:].strip().partition("|")
        hint = f"Màn hình {dims} px (lưới đỏ mỗi 100px, lưới xanh nhạt mỗi 50px khớp đúng tọa độ x,y"
        if mark and len(mark) == 2:
            hint += f"; tâm đỏ tại ({mark[0]},{mark[1]}) — nếu giao diện chưa đổi, kiểm tra trạng thái và vị trí trước khi thao tác tiếp"
        hint += ")."
        return [
            {"type": "text", "text": hint},
            {"type": "image_url", "_frame": fingerprint or None, "image_url": {"url": "data:image/png;base64," + b64.strip()}},
        ]
    return [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + out}}]
