"""Validate declared outputs in the task container before the agent stops."""
import json
import re
import shlex

CHECK = r"""
import csv, json, re, sys, zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

paths, family, ids = json.loads(sys.argv[1])
reports = {}

def require(ok, message):
    if not ok:
        sys.exit(message)

def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Khóa JSON bị trùng")
    return result

def sheets(path):
    with zipfile.ZipFile(path) as z:
        require(not z.testzip(), "XLSX lỗi")
        root = ElementTree.fromstring(z.read("xl/workbook.xml"))
        return [s.attrib["name"] for s in root.findall(".//{*}sheet")]

for name in paths:
    p = Path(name)
    require(p.is_file() and p.stat().st_size, "Thiếu hoặc rỗng: "+name)
    if p.suffix == ".json":
        reports[p.name] = json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=unique,
                                     parse_constant=lambda x: sys.exit("JSON không hợp lệ: "+x))
    if p.suffix == ".xlsx":
        names = sheets(p)
        if family == "tra-nhieu-ma" and p.name == "data.xlsx":
            require(names == sheets("/app/files/data.xlsx"), "Sai danh sách sheet")
    if p.suffix == ".csv":
        with p.open(encoding="utf-8-sig", newline="") as f:
            rows = csv.reader(f, strict=True)
            header = next(rows)
            require(header, "Thiếu tiêu đề")
            if family == "chuyen-du-lieu-cu" and p.name == "data_import.csv":
                with open("/app/files/mau_nhap.csv", encoding="utf-8-sig", newline="") as src:
                    require(header == next(csv.reader(src)), "Sai tiêu đề so với mau_nhap.csv")
            if family == "tong-tien-hoa-don":
                data = list(rows)
                require(header == ["truong","gia_tri"] and len(data)==3, "Sai header hoặc số dòng hóa đơn")
                fields = dict(data)
                require(set(fields)=={"ngay","tong_tien","tong_so_luong"}, "Thiếu hoặc trùng trường")
                require(all(re.fullmatch("[0-9]+",fields[k]) for k in ("tong_tien","tong_so_luong")), "Cần số nguyên")
                day = datetime.strptime(fields["ngay"], "%d/%m/%Y")
                require(day.strftime("%d/%m/%Y")==fields["ngay"], "Cần dd/mm/yyyy")
            else:
                if family == "hoa-don-viet-tay":
                    require(header == ["so_phieu","ngay","nguoi_nop","so_tien","ly_do"], "Sai tiêu đề phiếu thu")
                seen = set()
                for row in rows:
                    require(len(row)==len(header), "Số cột không đều: "+name)
                    if family == "hoa-don-viet-tay" and "so_phieu" in header:
                        key = row[header.index("so_phieu")]
                        require(key and key not in seen, "Thiếu hoặc trùng số phiếu")
                        seen.add(key)

answer = reports.get("answer.json")
if ids:
    require(isinstance(answer,dict) and set(answer)==set(ids), "Cần đúng các khóa "+str(ids))
if family == "huy-doi-don":
    for key, ticket in answer.items():
        status, reason = ticket["status"], ticket["reason_code"]
        require((status=="DONE" and reason is None) or
                (status in ("REFUSED","PARTIAL") and isinstance(reason,str) and reason.strip()),
                "Sai status hoặc reason_code của "+key)
if family == "xep-lich-phong-van":
    schedule = reports["lich_phong_van.json"]
    booked, waiting = answer["da_xep"], answer["chua_xep"]
    require(isinstance(booked,list) and isinstance(waiting,list) and
            len(set(booked+waiting))==len(booked+waiting), "Sai danh sách hoặc trùng ứng viên")
    require(sorted(booked)==sorted(r["ma_uv"] for r in schedule), "Lịch không khớp da_xep")
    slots = []
    for row in schedule:
        start, end = [datetime.strptime(row["ngay"]+" "+t, "%Y-%m-%d %H:%M") for t in row["gio"].split("-")]
        require(start < end, "Sai giờ")
        slots.append((start,end))
    slots.sort()
    require(all(a[1]<=b[0] for a,b in zip(slots,slots[1:])), "Trùng giờ phỏng vấn")
"""


async def verify(environment, paths, family="", instruction=""):
    if not paths:
        return ""
    patterns = {"tra-cuu-doanh-so": r"\bq\d+\b", "huy-doi-don": r"\bYC-\d+\b"}
    ids = sorted(set(re.findall(patterns[family], instruction))) if family in patterns else []
    command = shlex.join(["python3", "-c", CHECK, json.dumps([paths, family, ids])])
    result = await environment.exec(command=command, timeout_sec=15)
    if result.return_code:
        return (result.stderr or result.stdout or "Không xác minh được đầu ra")[-900:]
    return ""
