"""Shared read-only spreadsheet inspection inside the container, no pip needed."""
import re
import shlex
from .xlsx_writer import WRITER

XLSX = r"""
import posixpath, zipfile, re
from decimal import Decimal
from xml.etree import ElementTree as ET

def workbook(path, cached=False):
    def strings(node):
        return "".join(t.text or "" for t in node.findall(".//{*}t"))
    with zipfile.ZipFile(path) as z:
        xml = lambda file: ET.fromstring(z.read(file))
        targets = {node.get("Id"):node.get("Target") for node in xml("xl/_rels/workbook.xml.rels")}
        shared = [strings(n) for n in xml("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in z.namelist() else []
        book = {}
        for sheet in xml("xl/workbook.xml").findall(".//{*}sheet"):
            target = targets[next(v for k,v in sheet.attrib.items() if k.endswith("}id"))]
            part = posixpath.normpath(posixpath.join("xl",target)).lstrip("/")
            cells = book[sheet.get("name")] = {}
            for c in xml(part).findall(".//{*}sheetData/{*}row/{*}c"):
                kind, val = c.get("t","n"), c.findtext("{*}v")
                f = c.find("{*}f")
                if f is not None and not cached:
                    val = "=" + (f.text or "")
                elif kind == "inlineStr":
                    val = strings(c)
                elif kind == "s":
                    val = shared[int(val)]
                elif val and kind == "n":
                    val = Decimal(val)
                elif kind == "e":
                    val = ("error", val)
                if val is not None and val != "":
                    cells[c.get("r")] = val
    return book

def rows(cells):
    # Group nonempty cells without shifting sparse columns.
    result = {}
    for cell, value in cells.items():
        match = re.fullmatch(r"([A-Z]+)([0-9]+)", cell)
        if match:
            result.setdefault(int(match[2]), {})[match[1]] = value
    return dict(sorted(result.items()))
"""

AUDIT = r"""
def check_workbook(p, family, options):
    book = workbook(p, cached=family=="bang-cong-luong")
    for name, cells in book.items():
        bad = [k for k,v in cells.items() if isinstance(v,tuple)]
        require(not bad, "Excel lỗi tại "+name+" "+str(bad[:6]))
    if family in ("bang-cong-luong", "tong-theo-cua-hang","tach-thanh-dong"):
        if family == "tong-theo-cua-hang":
            require(list(book)==["Tong hop"], "Chỉ được có sheet Tong hop")
            headers = ["Cửa hàng","Tổng tiền"]
        elif family == "bang-cong-luong":
            headers = ["Mã NV","Lương theo công","Làm thêm","Phụ cấp","Khấu trừ","Thực lĩnh"]
        else:
            headers = ["Mã nhân viên","Số hiệu đơn"]
        cells = book["Kết quả"] if family=="tach-thanh-dong" else next(iter(book.values()))
        cols = "ABCDEF"[:len(headers)]
        require([cells.get(k+"1") for k in cols]==headers, "Sai tiêu đề, cần "+str(headers))
        require(all(k.rstrip("0123456789") in list(cols) for k in cells), "Dư cột kết quả")
        seen = set()
        numbers = sorted({int(k[1:]) for k in cells if k[1:]!="1"})
        require(numbers and numbers==list(range(2,len(numbers)+2)), "Thiếu dòng hoặc có dòng trống")
        for n in numbers:
            key, *values = [cells.get(c+str(n)) for c in cols]
            if family=="tach-thanh-dong" and key:
                key = (key,values[0])
            require(key and key not in seen, "Thiếu mã hoặc trùng dòng "+str(n))
            seen.add(key)
            for v in values:
                if family=="tach-thanh-dong" and v is None:
                    continue
                if family=="tong-theo-cua-hang" and v=="không đọc được":
                    continue
                if family!="bang-cong-luong" and isinstance(v,str) and v.startswith("="):
                    continue
                require(isinstance(v,Decimal) and v==v.to_integral_value(), "Cần số nguyên trong ô, dòng "+str(n))
    if p.name != "data.xlsx" or family not in {"tra-nhieu-ma","max-theo-nhom","tach-thanh-dong","cong-theo-thang","dien-gia-tri"}:
        return
    source = workbook("/app/files/data.xlsx")
    require(list(source)==list(book), "Không được thêm, xóa hoặc đổi tên sheet")
    bounds = options[1] if len(options)>1 else None
    for name, old in source.items():
        new = book[name]
        def allowed(cell):
            col, row = re.fullmatch(r"([A-Z]+)(\d+)",cell).groups()
            if family=="tach-thanh-dong":
                return name=="Kết quả"
            if family=="dien-gia-tri":
                return name=="Bảng điểm" and old.get(col+"1") in ("KT15","KT45","Thi cuối")
            if family=="max-theo-nhom":
                return name=="Doanh thu" and col=="E" and int(row)>1
            if family=="cong-theo-thang":
                return name=="Sổ chi" and col in list("CDEF") and 2<=int(row)<=int(bounds or 99999)
            return name=="Sheet1" and col=="D"
        changed = sorted(k for k in old.keys() | new.keys() if new.get(k)!=old.get(k) and not allowed(k))
        require(not changed, "Đã sửa ngoài phạm vi tại "+name+" "+str(changed[:8]))
        if family=="cong-theo-thang" and bounds and name=="Sổ chi":
            require(all(c+str(n) in new for n in range(2,int(bounds)+1) for c in "CDEF"), "Bảng tổng hợp còn thiếu ô")
"""

PREVIEW = r"""
import sys, tempfile
from pathlib import Path
folder = Path(tempfile.mkdtemp(prefix="xlsx_"))
(folder / "sheetkit.py").write_text(sys.argv[1],encoding="utf8")
try:
    (Path(tempfile.gettempdir()) / "sheetkit.py").write_text(sys.argv[1], encoding="utf8")
except OSError:
    pass
print(folder)
sys.path.insert(0,str(folder))
from sheetkit import workbook, rows
""" + r"""
import json
for path in sys.argv[2:]:
    print(path, "(ngày Excel có thể là số serial)")
    book = workbook(path)
    if sum(map(len,book.values())) <= 300:
        lines = []
        for name, cells in book.items():
            lines.append(name)
            for index, values in rows(cells).items():
                lines.append(str(index)+" "+json.dumps(values,ensure_ascii=False,default=str,separators=(',',':')))
        full = "\n".join(lines)
        if len(full) <= 4400 and len(sys.argv)==3:
            print("Đủ các ô có dữ liệu, theo hàng và cột (số hiển thị dạng chuỗi).")
            print(full)
            continue
    for name, cells in book.items():
        print(name, len(cells), "ô có dữ liệu")
        print(" | ".join(k+"="+str(v)[:50] for k,v in list(cells.items())[:14]))
"""


async def preview(environment, instruction):
    files = list(dict.fromkeys(re.findall(r"/app/files/[\w-]+\.xlsx\b", instruction)))[:2]
    result = await environment.exec(command=shlex.join(["python3","-c",PREVIEW,XLSX+WRITER,*files]), timeout_sec=8)
    if not result.return_code and isinstance(result.stdout,str):
        folder, _, sample = result.stdout.partition("\n")
        if re.fullmatch(r"/tmp/xlsx_[a-z0-9_]+",folder):
            return (f"\nĐã tạo helper Excel cục bộ. Trong shell Python dùng import sys; sys.path.insert(0,{folder!r}); "
                    "from sheetkit import workbook, rows, patch, create. workbook(path) trả {tên_sheet:{'A1':giá_trị}}, "
                    "rows(workbook(path)[tên_sheet]) trả {1:{'A':giá_trị,...},...} theo số hàng, "
                    "số là Decimal, bỏ ô trống. patch(src,dst,{'Tên sheet':{'C4':123,'D4':None}}) giữ các ô khác. "
                    "create(dst,'Tên sheet',[[tiêu_đề_1,tiêu_đề_2],[tên,123]]) tạo file một sheet. "
                    "Ghi giá trị tĩnh, chuỗi không phải công thức. Đọc lại file sau khi ghi.\n"
                    "Dữ liệu Excel, nếu chỉ có mẫu hãy đọc đủ bằng script khi tính:\n"
                    + (sample if "Đủ các ô có dữ liệu" in sample else sample[:2200]))
    return ""
