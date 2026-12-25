"""Checks on declared results only. Never use task IDs or reference answers."""
import re


def report_keys(instruction):
    """Extract literal top-level fields from the last answer.json example.

    Task examples contain placeholders and unions and are not valid JSON.
    Ignore nested fields, dynamic ticket IDs and incomplete blocks.
    """
    blocks = re.findall(r"\x60{3}json\s*(\{.*?\})\s*\x60{3}", instruction, re.S)
    if not blocks or "/app/output/answer.json" not in instruction:
        return []
    depth = 0
    keys = []
    for token in re.finditer(r'"(?:\\.|[^"\\])*"\s*:?|[{}\[\]]', blocks[-1]):
        value = token.group().strip()
        if value in ("{", "["):
            depth += 1
        elif value in ("}", "]"):
            depth -= 1
        elif depth == 1 and value.endswith(":"):
            key = value.split('"')[1]
            if not re.fullmatch(r"[a-z][a-z0-9_]*", key):
                return []
            keys.append(key)
    return keys if depth == 0 else []


CONTRACTS = r"""
def money(value):
    return type(value) is int and value >= 0

def exclusive(approved, rejected):
    require(isinstance(approved, list) and len(approved) == len(set(approved)), "Mã duyệt bị lặp")
    require(not set(approved).intersection(rejected), "Mã vừa duyệt vừa từ chối")

if options and options[0]:
    require(isinstance(answer, dict) and set(answer)==set(options[0]),
            "Sai khóa báo cáo, cần đúng " + ", ".join(options[0]))
if family in ("duyet-phieu-chi-gui", "duyet-nghi-phep", "han-muc-cong-no"):
    rejected = answer["tu_choi"]
    require(isinstance(rejected, dict) and all(isinstance(code,str) and code.strip()
            for code in rejected.values()), "Mỗi phiếu từ chối cần mã lý do")
    exclusive(answer["da_duyet"], rejected)
    if family == "duyet-phieu-chi-gui":
        require(money(answer["tong_tien_duyet"]), "Sai tổng duyệt")
if family in ("duyet-chi-quy", "duyet-don-nghi-phep"):
    require(all(money(n) for n in answer.values()), "Tổng tiền và số phiếu phải là số nguyên không âm")
if family == "dieu-chinh-ton-kho":
    for row in answer["dieu_chinh"]:
        require(row["ma_hang"] and type(row["so_luong"]) is int and row["phan_loai"], "Sai dòng điều chỉnh")
    if "tong_gia_tri_chenh_lech" in answer:
        require(type(answer["tong_gia_tri_chenh_lech"]) is int, "Chênh lệch phải là số nguyên có dấu")
if family == "sua-cau-hinh":
    rejected = [r["ma_phieu"] for r in answer["tu_choi"]]
    require(len(rejected)==len(set(rejected)), "Phiếu từ chối bị trùng")
    exclusive(answer["da_ap_dung"],rejected)
if family == "phan-tich-nhat-ky":
    counts = answer["theo_dich_vu"]
    require(all(money(n) for n in counts.values()) and sum(counts.values())==answer["tong_loi"],
            "Tổng lỗi khác tổng theo dịch vụ")
    datetime.strptime(answer["ngay_bao_cao"], "%Y-%m-%d")
if family == "ra-soat-du-lieu-ca-nhan":
    rows = answer["tep_du_lieu_ca_nhan"]
    included = [r["tep"] for r in rows]
    exclusive(included, answer["khong_chuyen"])
    for row in rows:
        require(row["loai"] and set(row["loai"]) <= {"CCCD","SDT","HO_CHIEU"}, "Kiểm tra loại dữ liệu")
    dest = Path("/app/output/han_che")
    actual = {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}
    require(set(included)==actual, "Tệp trong han_che khác danh sách báo cáo")
    source = Path("/app/chia_se")
    if source.is_dir():
        originals = {p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file()}
        excluded = answer["khong_chuyen"]
        require(len(excluded)==len(set(excluded)), "Đường dẫn bị trùng trong khong_chuyen")
        require(set(included).union(excluded)==originals, "Báo cáo thiếu hoặc thừa đường dẫn so với thư mục nguồn")
        import filecmp
        for rel in included:
            require(not (dest/rel).is_symlink() and filecmp.cmp(source/rel, dest/rel, shallow=False),
                    "Bản sao khác dữ liệu gốc: " + rel)
if family == "chon-nha-cung-cap":
    require(answer["de_xuat"] not in answer["bi_loai"] and money(answer["tong_gia_tri"]),
            "Nhà cung cấp đề xuất bị loại hoặc sai tổng giá")
if family == "cap-nhat-thong-tin-khach":
    for row in answer["khach_hang"].values():
        require((row["ket_qua"]=="CHAP_NHAN" and row["reason_code"] is None and row["dia_chi_moi"])
                or (row["ket_qua"]=="TU_CHOI" and row["reason_code"] in ("THIEU_DAU","SAI_MST")
                    and row["dia_chi_moi"] is None), "Mâu thuẫn trạng thái hồ sơ, lý do và địa chỉ")
if family == "doi-chieu-ba-ben":
    for row in answer["phieu_chi"].values():
        require(type(row["con_lai"]) is int and isinstance(row["but_toan"],list), "Kiểm tra bút toán và số còn lại")
        require((row["status"]=="Đã duyệt" and row["reason_code"] is None) or
                (row["status"]=="Từ chối" and row["reason_code"]), "Sai trạng thái hoặc lý do phiếu chi")
if family == "tra-cuu-bao-hanh":
    for ticket in answer["yeu_cau"].values():
        require(type(ticket["dong_ticket"]) is bool, "dong_ticket phải là boolean")
        if ticket["han_bao_hanh"] is not None:
            datetime.strptime(ticket["han_bao_hanh"], "%Y-%m-%d")
if family == "cong-tac-phi":
    require(money(answer["tong_duyet"]) and isinstance(answer["tu_choi"],dict), "Sai báo cáo công tác phí")
"""
