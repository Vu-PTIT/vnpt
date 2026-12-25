"""Validate declared outputs in the task container before the agent stops."""
import json
import re
import shlex

from .contracts import CONTRACTS, report_keys
from .workbook import XLSX, AUDIT

CHECK = XLSX + AUDIT + r"""
import csv, json, re, sys, zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

paths, family, ids, *options = json.loads(sys.argv[1])
origin = options[2] if len(options) > 2 else ""
replay_crlf = False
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
    if p.suffix == ".txt" and family == "trich-cong-van":
        fields = [line.partition("=") for line in p.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        require(len(fields) == len(ids) and {k for k,_,_ in fields}==set(ids), "Sai trường công văn "+str(ids))
        require(all(sep and v.strip() and not v.strip().endswith((".", ";")) for _,sep,v in fields),
                "Cần tên=giá trị, không lấy dấu cuối câu")
    if p.suffix == ".json":
        reports[p.name] = json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=unique,
                                     parse_constant=lambda x: sys.exit("JSON không hợp lệ: "+x))
    if p.suffix == ".xlsx":
        require(sheets(p), "Không có sheet")
        check_workbook(p, family, options)
    if p.suffix == ".csv":
        with p.open(encoding="utf-8-sig", newline="") as f:
            rows = csv.reader(f, strict=True)
            header = next(rows)
            require(header, "Thiếu tiêu đề")
            if family == "chuyen-du-lieu-cu" and p.name == "data_import.csv":
                with open("/app/files/mau_nhap.csv", encoding="utf-8-sig", newline="") as src:
                    require(header == next(csv.reader(src)), "Sai tiêu đề so với mau_nhap.csv")
            if family == "tra-danh-sach":
                for row in [header, *rows]:
                    require(len(row)==3 and row[0] and row[1] and re.fullmatch("[0-9]+",row[2]),
                            "Cần 3 cột ma,ten,gia không tiêu đề, giá nguyên")
            elif family == "tim-hoa-don":
                require(header==["ten_cua_hang","dia_chi","thoi_gian","tong_tien","tong_ca_ba_hoa_don"], "Sai cột hóa đơn")
                data = list(rows)
                require(len(data)==1 and len(data[0])==5 and all(data[0]), "Cần đúng 1 dòng hóa đơn đủ 5 ô")
                _,_,when,total,combined = data[0]
                missing = "không đọc được"
                if when != missing:
                    datetime.strptime(when, "%d/%m/%Y %H:%M")
                require(all(n==missing or re.fullmatch("[0-9]+",n) for n in (total,combined)), "Sai tiền hóa đơn")
                require(total != missing or combined == missing, "Hóa đơn đích mờ nên tổng cũng không đọc được")
            elif family == "duyet-thanh-toan-ncc":
                require(header==["Mã đề nghị","Quyết định","Số tiền duyệt","Mã lý do"], "Sai tiêu đề thanh toán")
                seen = set()
                for code,decision,money,reason in rows:
                    require(code and code not in seen and re.fullmatch("[0-9]+",money), "Sai mã hoặc số tiền")
                    seen.add(code)
                    require((decision=="DUYET" and reason in ("DUYET_DU","DUYET_KHAU_TRU")) or
                            (decision=="TU_CHOI" and int(money)==0 and reason in
                             ("TAM_GIU_CONG_NO","HOA_DON_KHONG_HOP_LE","THIEU_NGHIEM_THU")), "Sai quyết định hoặc mã lý do")
                require(seen, "Chưa có dòng đề nghị")
                if len(options) > 3 and options[3]:
                    require(len(seen) == options[3], "Sai số lượng đề nghị theo đề")
            elif family == "tong-tien-hoa-don":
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
                        datetime.strptime(row[1], "%d/%m/%Y")
                        require(row[2] and row[3].isascii() and row[3].isdigit(), "Kiểm tra người nộp và số tiền")

answer = reports.get("answer.json")
if ids and family not in ("cap-nhat-gia-hang-loat","trich-cong-van"):
    require(isinstance(answer,dict) and set(answer)==set(ids), "Cần đúng các khóa "+str(ids))
if family == "sua-cau-hinh":
    def files(root):
        return {p.relative_to(root) for p in root.rglob("*") if p.is_file()}
    require(files(Path("/app/config")) == files(Path("/app/output/config")), "Thiếu hoặc thừa tệp cấu hình")
if family == "don-thu-muc-chung":
    kept = answer["giu_lai"]
    require(isinstance(kept,list) and len(kept)==len(set(kept)), "Danh sách giữ lại bị trùng")
    import hashlib
    def digest(file):
        if replay_crlf and file.suffix.lower()==".txt":
            return hashlib.sha256(file.read_bytes().replace(b"\r\n",b"\n")).digest()
        with file.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").digest() if hasattr(hashlib,"file_digest") else hashlib.sha256(stream.read()).digest()
    source = Path("/app/chia_se")
    dest = Path("/app/output/da_sap_xep")
    index = {}
    groups = {}
    for p in source.rglob("*"):
        if p.is_file() and not p.is_symlink():
            name = p.relative_to(source).as_posix()
            index[name] = digest(p)
            groups.setdefault(index[name], []).append(name)
    require(set(kept) <= set(index), "giu_lai phải là đường dẫn tương đối của tài liệu bị niêm phong")
    expected = sorted(sorted(g) for g in groups.values() if len(g)>1)
    require(sorted(sorted(g) for g in answer["trung_lap"]) == expected,
            "Đối chiếu lại tất cả nhóm tệp giống từng byte trong nguồn")
    held = {index[name] for name in kept}
    used, targets = set(), set()
    for p in dest.rglob("*"):
        if not p.is_file():
            continue
        key = digest(p)
        require(not p.is_symlink() and key in groups and key not in held, "Tệp đích không khớp nguồn hoặc bị niêm phong")
        require(len(p.relative_to(dest).parts)==2 and p.parent.name.startswith("DA-"), "Sai cấu trúc thư mục dự án")
        require(key not in used and p.with_suffix("") not in targets, "Trùng nội dung hoặc trùng loại tài liệu trong dự án")
        used.add(key)
        targets.add(p.with_suffix(""))
if family == "ho-so-du-thau":
    good = answer["hop_le"]
    require(isinstance(good,list) and len(set(good)) == len(good), "Mã tài liệu hợp lệ bị trùng")
    require(not set(good).intersection(answer["het_han"]), "Một mã vừa hợp lệ vừa hết hạn")
    actual = [p for p in Path("/app/output/ho_so_du_thau").rglob("*") if p.is_file()]
    require(len(good) == len(actual), "Số tài liệu trong gói khác số mã hợp lệ")
if family == "cap-nhat-gia-hang-loat":
    changed, kept = answer["da_doi_gia_ban"], answer["giu_gia_ban"]
    require(isinstance(changed,list) and isinstance(kept,list), "Cần hai danh sách giá")
    codes = changed + [row["ma_hang"] for row in kept]
    require(codes and len(codes)==len(set(codes)), "Báo cáo giá trống hoặc trùng mã. Đọc lại thông báo và trạng thái thật trước khi sửa")
    require(not ids or set(codes)==set(ids), "Danh sách đổi và giữ giá phải bao phủ đúng mã trong bảng đề bài")
    require(all(re.fullmatch(r"SP[\w-]+",code) for code in codes) and all(row["ma_ly_do"] for row in kept),
            "Kiểm tra mã cửa hàng và lý do giữ giá")
if family in ("huy-doi-don", "ap-dung-ma-giam-gia", "hoan-tien"):
    tickets = {"hoan_tien":answer} if family=="hoan-tien" else answer
    for key, ticket in tickets.items():
        status, reason = ticket["status"], ticket["reason_code"]
        if family != "huy-doi-don":
            amount = ticket["refund_vnd" if family=="hoan-tien" else "discount_vnd"]
            require(type(amount) is int and amount >= 0 and (status!="REFUSED" or amount==0),
                    "Sai số tiền của "+key)
            require(family!="ap-dung-ma-giam-gia" or status!="PARTIAL", "Sai trạng thái giảm giá")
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
if origin and family in ("ho-so-du-thau", "don-hang-b2b", "doi-chieu-ba-ben", "tra-cuu-bao-hanh") and Path("/app/.session").is_file():
    try:
        from urllib.request import Request, urlopen
        ck = Path("/app/.session").read_text(encoding="utf-8").strip()
        sent_count = None
        for ep in ("/api/v1/mails/outbox?limit=50", "/api/v1/outbox?limit=50", "/api/v1/mails?folder=Sent&limit=50"):
            try:
                with urlopen(Request(origin + ep, headers={"Cookie": ck}), timeout=4) as resp:
                    if resp.status == 200:
                        ob = json.loads(resp.read().decode("utf-8-sig"))
                        if isinstance(ob, dict) and isinstance(ob.get("items"), list):
                            sent_count = len(ob["items"])
                            break
                        if isinstance(ob, list):
                            sent_count = len(ob)
                            break
            except Exception:
                continue
        if sent_count is None:
            for ep in ("/mail", "/quan-ly/thu/da-gui", "/quan-ly/thu?hop=da-gui", "/erp?m=thu"):
                try:
                    with urlopen(Request(origin + ep, headers={"Cookie": ck}), timeout=4) as resp:
                        if resp.status == 200:
                            html_txt = resp.read().decode("utf-8-sig", errors="replace")
                            m = re.search(r"<h[1-4][^>]*>[^<]*(?:Thư đã gửi|Hộp thư đi|Đã gửi)[^<]*</h[1-4]>(.*?)(?=<h[1-4]|</main|</body|$)", html_txt, re.I | re.S)
                            if m:
                                sec = m.group(1)
                                rows = [r for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", sec, re.I | re.S)
                                        if re.search(r"<td\b", r, re.I) and not re.search(r"colspan=|chưa có|trống|không có", r, re.I)]
                                sent_count = len(rows)
                                break
                except Exception:
                    continue
        if isinstance(sent_count, int):
            need = 1
            if family == "doi-chieu-ba-ben" and isinstance(answer, dict) and isinstance(answer.get("phieu_chi"), dict):
                need = sum(1 for v in answer["phieu_chi"].values() if isinstance(v, dict) and v.get("status") == "Từ chối")
            elif family == "tra-cuu-bao-hanh" and isinstance(answer, dict) and isinstance(answer.get("yeu_cau"), dict):
                need = len(answer["yeu_cau"])
            if need > 0:
                require(sent_count >= need, f"Hộp thư đã gửi (outbox) mới có {sent_count}/{need} thư. Phải gửi đủ thư trả lời trước khi kết thúc.")
    except SystemExit:
        raise
    except Exception:
        pass
"""


CHECK += CONTRACTS


def payload(paths, family, instruction):
    patterns = {"tra-cuu-doanh-so": r"\bq\d+\b", "huy-doi-don": r"\bYC-\d+\b"}
    patterns["ap-dung-ma-giam-gia"] = patterns["huy-doi-don"]
    patterns["cap-nhat-gia-hang-loat"] = r"(?m)^\|\s*(SP\d+)\s*\|"
    patterns["trich-cong-van"] = r"\x60([a-z_]+)=\x60"
    ids = sorted(set(re.findall(patterns[family], instruction))) if family in patterns else []
    count = re.search(r"\b(\d+)\s+đề nghị thanh toán", instruction) if family == "duyet-thanh-toan-ncc" else None
    end_row = re.search(r"\bC2:F(\d+)\b", instruction)
    m_origin = re.search(r"http://(?:shop|erp|mail)\.local:8080", instruction)
    return json.dumps([paths, family, ids, report_keys(instruction), int(end_row[1]) if end_row else None,
                       m_origin[0] if m_origin else "", int(count[1]) if count else None],
                      ensure_ascii=False)


async def verify(environment, paths, family="", instruction=""):
    if not paths:
        return ""
    command = shlex.join(["python3", "-c", CHECK, payload(paths, family, instruction)])
    try:
        result = await environment.exec(command=command, timeout_sec=15)
    except (TimeoutError, RuntimeError) as exc:
        if isinstance(exc, RuntimeError) and "command timed out" not in str(exc).lower():
            raise
        return "Kiểm tra quá giờ. Đọc lại kết quả tại chỗ, không thực hiện lại giao dịch."
    if result.return_code:
        return (result.stderr or result.stdout or "Không xác minh được đầu ra")[-900:]
    return ""
