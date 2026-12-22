"""Structural verification of expected files in /app/output."""
import json
import shlex

CHECK = """
import json,sys,zipfile,csv
from pathlib import Path
for name in json.loads(sys.argv[1]):
    p=Path(name)
    if not p.is_file() or not p.stat().st_size:
        sys.exit('Thiếu hoặc rỗng: '+name)
    if p.suffix=='.json':
        json.loads(p.read_text(encoding='utf-8'))
    if p.suffix=='.xlsx':
        with zipfile.ZipFile(p) as z:
            if 'xl/workbook.xml' not in z.namelist() or z.testzip():
                sys.exit('XLSX lỗi: '+name)
    if p.suffix=='.csv':
        with p.open(encoding='utf-8-sig',newline='') as f:
            rows=csv.reader(f,strict=True)
            width=len(next(rows))
            if not width or any(len(r)!=width for r in rows):
                sys.exit('Số cột không đều: '+name)
"""


async def verify(environment, paths):
    if not paths:
        return ""
    command = shlex.join(["python3", "-c", CHECK, json.dumps(paths)])
    result = await environment.exec(command=command, timeout_sec=15)
    if result.return_code:
        return (result.stderr or result.stdout or "Không xác minh được đầu ra")[-900:]
    return ""
