"""Prepare decoding candidates in the task container. The model selects by evidence."""
import shlex

SCRIPT = r"""
import json, re, subprocess, unicodedata, tempfile
from pathlib import Path

def decode(data, table):
    out = []
    pos = 0
    while pos < len(data):
        for size in (2, 1):
            chunk = data[pos:pos+size]
            if chunk in table:
                out.append(table[chunk])
                pos += len(chunk)
                break
        else:
            b = data[pos]
            out.append(chr(b) if 32 <= b < 127 or b in (9,10,13) else '\ufffd')
            pos += 1
    return unicodedata.normalize('NFC', ''.join(out))

pdf = '/app/files/bang_ma_chuyen_doi.pdf'
text = subprocess.check_output(['pdftotext', '-layout', pdf, '-']).decode()
tables = {}
table = None
for line in text.splitlines():
    name = re.fullmatch(r'(TCVN3|VNI-Windows|VISCII|CP1258)(?:\s+\(.*\))?',line.strip())
    if name:
        table = tables.setdefault(name[1], {})
    elif table is not None:
        for key, char in re.findall(r'\b([0-9a-fA-F]{2}(?: [0-9a-fA-F]{2})?)\s*=\s*(\S)',line):
            table[bytes.fromhex(key)] = char
if not tables:
    raise ValueError('No mappings')
out = Path(tempfile.mkdtemp(prefix='decoded-',dir='/tmp'))
print(out)
for path in sorted(Path('/app/du_lieu_cu').glob('*.csv')):
    raw = path.read_bytes()
    for name, table in tables.items():
        value = decode(raw, table)
        target = out / name
        target.mkdir(exist_ok=True)
        (target/path.name).write_text(value, encoding='utf8')
        print(path.name, name, len(table), value.count('\ufffd'), repr(value[:180]))
"""


async def candidates(environment):
    result = await environment.exec(command=shlex.join(["python3", "-c", SCRIPT]), timeout_sec=20)
    if result.return_code or not result.stdout:
        return ""
    return ("\nĐã trích bảng mã PDF và tạo các bản CSV ứng viên NFC. Dòng đầu là thư mục, "
            "tiếp theo là tên tệp, bảng mã, số ánh xạ, số ký tự lỗi và bản xem trước. "
            "Chọn theo tên tiếng Việt hợp lý và số lỗi cho từng tệp; đọc <thư mục>/<bảng mã>/<tên tệp>. "
            "Ký tự U+FFFD đánh dấu lỗi. Không mất thời gian xây lại bảng nếu đã đúng. "
            "Viết script lọc và hiệu chỉnh ngay.\n" + result.stdout[:3200])

