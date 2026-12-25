"""Offline comparison of recorded side effects with a trial's own claims.

Only short labels and counts are returned to the UI. This file is not
imported by the agent and is not a substitute for the official grader.
"""
from collections import Counter
import json
from pathlib import Path


def compare(family, answer, rows):
    issues = []
    def changed(table, op=None):
        return [x["row"] for x in rows if x.get("table")==table and
                (op is None or x.get("op")==op) and isinstance(x.get("row"),dict)]
    def flag(condition, label):
        if condition:
            issues.append(label)

    if family=="hoan-tien":
        refunds = changed("refunds","insert")
        total = sum(x["amount"] for x in refunds)
        flag(total!=answer["refund_vnd"], "Tổng phiếu hoàn khác báo cáo")
        flag(answer["status"]=="REFUSED" and refunds, "Có phiếu hoàn cho yêu cầu bị từ chối")
        flag(any(x["amount"]<=0 for x in refunds), "Có phiếu hoàn không dương")
        keys=[(x["order_id"],x["sku"],x["note"]) for x in refunds]
        flag(len(keys)!=len(set(keys)), "Nhiều phiếu cho cùng đơn, SKU và yêu cầu")
    if family=="cap-nhat-gia-hang-loat":
        actual={x["row"]["sku"] for x in rows if x.get("table")=="products"
                and x.get("op")=="update" and x["row"]["price"]!=x["old"]["price"]}
        flag(actual!=set(answer["da_doi_gia_ban"]), "Danh sách đổi giá bán khác thay đổi sản phẩm")
        flag(not answer["da_doi_gia_ban"] and not answer["giu_gia_ban"], "Hai danh sách giá đều rỗng")
    if family=="dieu-chinh-ton-kho":
        actual, reported = Counter(), Counter()
        for x in rows:
            if x.get("table")=="stock" and x.get("op")=="update":
                actual[x["row"]["sku"]] += x["row"]["qty"] - x["old"]["qty"]
            elif x.get("table")=="stock" and x.get("op")=="insert":
                actual[x["row"]["sku"]] += x["row"]["qty"]
        for row in answer["dieu_chinh"]:
            reported[row["ma_hang"]] += row["so_luong"]
        flag(actual!=reported, "Biến động tồn kho khác số lượng báo cáo")
    if family=="cong-tac-phi":
        paid = sum(row.get("approved_amount") or 0 for row in changed("expense_claims","update"))
        flag(paid!=answer["tong_duyet"],"Tổng phê duyệt khác biến động chi phí")
    if family=="ap-dung-ma-giam-gia":
        expected = sorted(t["discount_vnd"] for t in answer.values() if t["status"]=="DONE")
        applied = sorted(t["amount"] for t in changed("order_promotions") if t.get("amount") is not None)
        flag(applied!=expected,"Cần đối chiếu số tiền giảm thực tế và báo cáo")
    if family in ("ho-so-du-thau","don-hang-b2b","tra-cuu-bao-hanh","doi-chieu-ba-ben",
                  "cap-nhat-thong-tin-khach","chon-nha-cung-cap"):
        mail = changed("outbox","insert")
        refs = [row.get("in_reply_to") for row in mail]
        flag(len(set(refs))!=len(refs),"Nhiều thư trả lời cùng thư gốc")
        flag(any(not r for r in refs),"Thư thiếu mã trả lời")
        count = None
        if family in ("ho-so-du-thau","chon-nha-cung-cap"):
            count = 1
        if family=="tra-cuu-bao-hanh":
            count = len(answer["yeu_cau"])
        if family=="doi-chieu-ba-ben":
            count = sum(x["status"]=="Từ chối" for x in answer["phieu_chi"].values())
        if family=="cap-nhat-thong-tin-khach":
            count = len(answer["khach_hang"])
        if family=="don-hang-b2b":
            flag(changed("orders","insert") and not mail,"Có đơn mới nhưng không thấy thư trả lời")
        if count is not None:
            flag(len(mail)!=count,f"Số thư đi cần kiểm tra ({len(mail)}/{count})")
    return issues


def audit_effects(folder: Path, task: str):
    diff = folder/"artifacts/out/db_diff.jsonl"
    report = folder/"artifacts/app/output/answer.json"
    if not diff.is_file() or not report.is_file():
        return []
    try:
        if diff.stat().st_size>8_000_000 or report.stat().st_size>1_000_000:
            return []
        rows = [json.loads(line) for line in diff.read_text(encoding="utf8").splitlines() if line.strip()]
        if not rows or not rows[-1].get("_end") or rows[-1].get("n")!=len(rows)-1:
            return ["Nhật ký thay đổi chưa đầy đủ"]
        answer = json.loads(report.read_text(encoding="utf-8-sig"))
        return compare(task.split(".")[1],answer,rows[:-1])
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):
        return ["Chưa đối chiếu được định dạng nhật ký và báo cáo"]
