"""Image, PDF page rendering, and desktop screenshot tools."""
import shlex
import asyncio

VIEW = {
    "type": "function",
    "function": {
        "name": "view_image",
        "description": "Đọc trực tiếp ảnh, ảnh chụp màn hình hoặc một trang PDF từ đường dẫn tuyệt đối trong container. Có thể truyền region=[x0,y0,x1,y1] theo phần trăm 0..100 để cắt phóng to vùng chữ nhỏ/mờ và enhance=true để tăng nét.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "page": {"type": "integer", "minimum": 1},
                "region": {
                    "type": "array",
                    "items": {"type": "number", "minimum": 0, "maximum": 100},
                    "minItems": 4,
                    "maxItems": 4,
                    "description": "Cắt phóng to vùng [x0, y0, x1, y1] theo phần trăm 0..100 của ảnh/trang (x0<x1, y0<y1).",
                },
                "enhance": {
                    "type": "boolean",
                    "description": "Tăng tương phản và độ nét cho ảnh mờ/chữ viết tay.",
                },
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
}

RENDER = """
import sys, base64, subprocess, tempfile
from pathlib import Path

path, page, region_arg, enhance_arg = sys.argv[1:5]
enhance = enhance_arg == "1"
region = [float(x) for x in region_arg.split(",")] if region_arg else None

if not region and not enhance:
    if path.lower().endswith('.pdf'):
        cmd = ['pdftoppm','-singlefile','-f',page,'-l',page,'-scale-to','1800','-jpeg',path]
    else:
        cmd = ['convert',path,'-thumbnail','1800x1800>','-quality','92','jpeg:-']
    print(base64.b64encode(subprocess.check_output(cmd)).decode())
else:
    with tempfile.TemporaryDirectory() as folder:
        if path.lower().endswith('.pdf'):
            # Render via pdftoppm first (Debian ImageMagick policy blocks PDF coder).
            dest = folder + '/page'
            scale = '2400' if region else '1800'
            subprocess.run(['pdftoppm','-singlefile','-f',page,'-l',page,'-scale-to',scale,'-png',path,dest],
                           check=True, capture_output=True)
            src = dest + '.png'
        else:
            src = path
        cmd = ['convert', src]
        if region:
            dims = subprocess.check_output(['identify', '-format', '%w %h', src], text=True).strip().split()
            w, h = int(dims[0]), int(dims[1])
            x0, y0, x1, y1 = region
            px = max(0, min(w - 1, int(round(w * x0 / 100.0))))
            py = max(0, min(h - 1, int(round(h * y0 / 100.0))))
            cw = max(16, min(w - px, int(round(w * (x1 - x0) / 100.0))))
            ch = max(16, min(h - py, int(round(h * (y1 - y0) / 100.0))))
            cmd += ['-crop', f'{cw}x{ch}+{px}+{py}', '+repage', '-resize', '1800x1800>']
        else:
            cmd += ['-thumbnail', '1800x1800>']
        if enhance:
            cmd += ['-auto-level', '-sharpen', '0x1.2']
        cmd += ['-quality', '92', 'jpeg:-']
        print(base64.b64encode(subprocess.check_output(cmd)).decode())
"""


async def view_image(environment, path, page=1, region=None, enhance=False):
    if not isinstance(path, str) or not path.startswith("/") or type(page) is not int or page < 1:
        raise ValueError
    if type(enhance) is not bool:
        raise ValueError
    region_str = ""
    if region is not None:
        if (not isinstance(region, list) or len(region) != 4
                or any(type(v) not in (int, float) or v < 0 or v > 100 for v in region)
                or region[0] >= region[2] or region[1] >= region[3]):
            raise ValueError
        region_str = ",".join(f"{float(v):g}" for v in region)
    result = await environment.exec(
        command=shlex.join(["python3", "-c", RENDER, path, str(page), region_str, "1" if enhance else "0"]),
        timeout_sec=28,
    )
    if result.return_code or not result.stdout:
        return "Không mở được ảnh: " + (result.stderr or "")[-500:]
    return [{"type": "image_url", "image_url": {
        "url": "data:image/jpeg;base64," + result.stdout.strip()}}]


SCAN = {
    "type": "function",
    "function": {
        "name": "scan_pages",
        "description": "Xem cùng lúc tối đa 6 trang PDF hoặc ảnh PNG/JPEG theo thứ tự trái sang phải, trên xuống dưới (nhận trực tiếp .pdf kèm page, không cần tự pdftoppm). Chỉ tệp đề cho phép trong /app hoặc /tmp. Trang tính từ 1, ảnh chỉ có trang 1.",
        "parameters": {
            "type": "object", "additionalProperties": False, "required": ["pages"],
            "properties": {"pages": {
                "type": "array", "minItems": 1, "maxItems": 6,
                "items": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "page": {"type": "integer", "minimum": 1},
                    },
                    "required": ["path"],
                    "additionalProperties": False,
                },
            }},
        },
    },
}

GRID = """
import base64, subprocess, sys, tempfile
from pathlib import Path
with tempfile.TemporaryDirectory() as folder:
    pairs = [(sys.argv[i], sys.argv[i+1]) for i in range(1, len(sys.argv), 2)]
    count = len(pairs)
    scale = '1400' if count == 1 else ('960' if count <= 4 else '840')
    tile = '2x2' if count <= 4 else '3x2'
    files, indexes, tags = [], [], []
    for idx, (path, page) in enumerate(pairs):
        src = Path(path).resolve()
        if not src.is_file() or src.suffix.lower() not in ('.pdf','.jpg','.jpeg','.png') or not any(
            src.is_relative_to(root) for root in ('/app','/tmp')):
            continue
        dest = folder + '/' + str(idx)
        try:
            if src.suffix.lower() == '.pdf':
                cmd = ['pdftoppm','-singlefile','-f',page,'-l',page,'-scale-to',scale,
                       '-jpeg',str(src),dest]
            else:
                cmd = ['convert',str(src),'-thumbnail',f'{scale}x{scale}>','-background','white',
                       '-alpha','remove',dest+'.jpg']
            subprocess.run(cmd,check=True,timeout=6,capture_output=True)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            continue
        if Path(dest+'.jpg').is_file():
            files.append(dest+'.jpg')
            indexes.append(str(idx))
            tags.append(f'#{len(files)} {src.name}:p{page}' if src.suffix.lower()=='.pdf' else f'#{len(files)} {src.name}')
    if not files:
        sys.exit('Không có trang PDF hoặc ảnh hợp lệ')
    if len(files) == 1:
        image = Path(files[0]).read_bytes()
    else:
        labeled = []
        for f, tag in zip(files, tags):
            labeled.extend(['-label', tag, f])
        try:
            image = subprocess.check_output(
                ['montage', *labeled, '-tile', tile, '-geometry', '+4+4',
                 '-pointsize', '14', '-quality', '88', 'jpeg:-'],
                timeout=8, stderr=subprocess.PIPE)
        except subprocess.CalledProcessError:
            image = subprocess.check_output(
                ['montage', *files, '-tile', tile, '-geometry', '+3+3',
                 '-quality', '88', 'jpeg:-'],
                timeout=8, stderr=subprocess.PIPE)
    print('PAGES:'+','.join(indexes))
    print(base64.b64encode(image).decode())
"""


async def scan_pages(environment, pages):
    if not isinstance(pages, list) or not 1 <= len(pages) <= 6:
        raise ValueError
    args = ["python3", "-c", GRID]
    labels = []
    for item in pages:
        if not isinstance(item, dict) or item.keys() - {"path", "page"}:
            raise ValueError
        path, page = item.get("path"), item.get("page", 1)
        if (not isinstance(path, str) or not path.startswith(("/app/", "/tmp/"))
                or not path.lower().endswith((".pdf", ".png", ".jpg", ".jpeg"))
                or type(page) != int or page < 1 or (page != 1 and not path.lower().endswith(".pdf"))):
            raise ValueError
        args.extend([path, str(page)])
        labels.append(f"{path} trang {page}")
    result = await environment.exec(command=shlex.join(args), timeout_sec=35)
    if result.return_code or not (result.stdout or "").strip():
        return "Kiểm tra đường dẫn và số trang PDF, tách trang lỗi bằng view_image. " + (result.stderr or "")[-250:]
    # Harbor may merge stderr into stdout. Never include a warning in the JPEG.
    lines = result.stdout.rpartition("PAGES:")[2].splitlines()
    if len(lines) < 2 or not lines[1].startswith("/9j"):
        return "Thiếu dữ liệu ảnh, dùng view_image cho trang cần thiết."
    selected = [int(i) for i in lines[0].split(",") if i.isdigit() and 0 <= int(i) < len(labels)]
    image = lines[1].strip()
    caption = [f"Ô {n}: {labels[i]}" for n,i in enumerate(selected, 1)]
    caption.extend(f"Không mở được: {label}" for i,label in enumerate(labels) if i not in selected)
    return [{"type": "text", "text": "\n".join(caption)},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + image}}]


SCREEN = {
    "type": "function",
    "function": {
        "name": "screen",
        "description": "Chỉ chụp desktop với capture=true. Dùng gui_act cho chuột và phím.",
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
        # Xvfb may accept screenshots before the viewer has mapped its window.
        # Retry the capture only. Never replay the action that preceded it.
        if not token.is_file() and mx < 0:
            import time
            for delay in (.35, .65, 1.0):
                if pixels.count(b'\\x00') < .999 * len(pixels):
                    break
                time.sleep(delay)
                data = subprocess.check_output(['import','-window','root','png:-'],
                                               env={**os.environ,'DISPLAY':':99'},timeout=2)
                pixels = subprocess.check_output(["convert","png:-","-depth","8","rgb:-"],input=data,timeout=2)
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
