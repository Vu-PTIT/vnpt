import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from harness.tools import schemas_for
from harness.tools.sales import LEDGER
from harness.tools.verify import CHECK
from harness.tools.web import SCRIPT, read_tables
from lab.catalog import catalog


class ExampleTools(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.scope = {}
        exec(SCRIPT + LEDGER, self.scope)

    async def test_scope(self):
        names = lambda **kw: {s["function"]["name"] for s in schemas_for(**kw)}
        self.assertEqual(names(web=True, sales=True)-names(), {"read_tables", "sales_summary", "web_forms"})
        self.assertNotIn("screen", names())
        with self.assertRaises(ValueError):
            await read_tables(None, "http://shop.local:8080@example.org/admin")

    def test_gui_inventory(self):
        tasks = [t.instruction for t in catalog().values() if t.split == "public"]
        self.assertEqual([sum(k in t for t in tasks) for k in ("gui.local","DISPLAY=:99")], [11,12])

    def test_pagination(self):
        collect = self.scope["collect"]
        url = "http://shop.local:8080/erp?m=x"
        table = "<table><tr><th>ID</th></tr><tr><td>{}</td></tr></table>"
        pages = {url:table.format(1)+'<a href="?m=x&amp;trang=2">2</a>',
                 url+"&trang=2":table.format(2)}
        self.assertEqual(collect(url,pages.get), [{"ID":"1"},{"ID":"2"}])
        pages_en = {url:table.format(1)+'<a href="?m=x&amp;page=2">2</a>',
                    url+"&page=2":table.format(2)}
        self.assertEqual(collect(url,pages_en.get), [{"ID":"1"},{"ID":"2"}])
        pages = {url:'{"items":[1],"nextOffset":1}',url+"&offset=1":'{"items":[2]}'}
        self.assertEqual(collect(url,pages.get), [1,2])
        with self.assertRaises(ValueError):
            collect(url,lambda _:pages[url])

    def test_closing(self):
        orders = {"a":("2025-12-30","web","C","Lẻ"), "b":("2026-01-01","web","D","Sỉ"),
                  "c":("2026-01-02","store","E","Lẻ")}
        refunds = [("a","2026-01-05",10), ("a","2026-01-06",20), ("b","2026-02-01",30)]
        def compute(start):
            return self.scope["ledger"]("2026-01",5,start,"web",orders,refunds,
                                        lambda _: [("item",100,2),("gift",0,1)])
        result = compute("")
        self.assertEqual(result["net"],150)
        self.assertEqual(result["quantities"],{"item":2})
        self.assertEqual(result["customers"],{"C":-20,"D":170})
        self.assertEqual(compute("2026-02-01")["net"],180)
        # Short next month (February) with close_day=31 must not raise ValueError
        feb_close = self.scope["ledger"]("2026-01",31,"","web",orders,refunds,
                                         lambda _: [("item",100,2)])
        self.assertEqual(feb_close["net"],170)

    def check(self, family, files, ids=()):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name, value in files.items():
                p = Path(tmp)/name
                p.write_text(value if isinstance(value,str) else json.dumps(value), encoding="utf-8")
                paths.append(str(p))
            result = subprocess.run([sys.executable,"-c",CHECK,json.dumps([paths,family,ids])],
                                    capture_output=True)
            return result.returncode == 0

    def test_invoice(self):
        data = "truong,gia_tri\nngay,01/02/2026\ntong_tien,10\ntong_so_luong,1"
        self.assertTrue(self.check("tong-tien-hoa-don",{"ket_qua.csv":data}))
        self.assertFalse(self.check("tong-tien-hoa-don",{"ket_qua.csv":data.replace("tong_tien","ngay")}))

    def test_schedule(self):
        files = {"answer.json":{"da_xep":["A","B"],"chua_xep":[]},
                 "lich_phong_van.json":[{"ma_uv":k,"ngay":"2026-01-01","gio":time}
                    for k,time in zip("AB",["08:00-09:00","09:00-10:00"])]}
        self.assertTrue(self.check("xep-lich-phong-van",files))
        files["lich_phong_van.json"][1]["gio"]="08:30-09:30"
        self.assertFalse(self.check("xep-lich-phong-van",files))

    def test_tickets(self):
        ticket = {"status":"DONE","reason_code":None}
        files = {"answer.json":{"YC-1":ticket}}
        self.assertTrue(self.check("huy-doi-don",files,["YC-1"]))
        self.assertFalse(self.check("huy-doi-don",files,["YC-2"]))
        ticket["status"]="PARTIAL"
        self.assertFalse(self.check("huy-doi-don",files,["YC-1"]))

    def test_sales_sources(self):
        def table(keys, values):
            return "<table><tr><th>"+"</th><th>".join(keys.split("|"))+"</th></tr><tr><td>"+"</td><td>".join(values)+"</td></tr></table>"
        for skin, keys, detail, refund, status in [
            ("co-dien","Mã đơn|Trạng thái","SKU|SL","Đơn|Tạo lúc","Đã giao"),
            ("quan-tri","Số đơn|Tình trạng","Mã hàng|Số lượng","Đơn bán|Lập lúc","Đã giao"),
            ("tab-erp","Số CT|TT","Mã VT|SL","Chứng từ bán|Ngày lập","DG"),
        ]:
            pages = iter([
                table(keys+"|Ngày giao|Mã KH|Hạng KH",["DH-1",status,"12/01/2026","KH-1","Sỉ"]),
                table(refund+"|Số tiền",["DH-1","13/01/2026","200"]),
                table(detail+"|Đơn giá",["ABC","2","1.000"])])
            self.scope["fetch"] = lambda url: next(pages)
            self.assertEqual(self.scope["run"](skin,"2026-01",5,"","")["net"],1800)
        pages = iter([
            {"items":[dict(id="DH-1",status="Đã giao",deliveredOn="2026-01-12")]},
            {"items":[dict(orderId="DH-1",createdAt="2026-01-13",amount=200)]},
            {"lines":[dict(sku="ABC",quantity=2,unitPrice=1000)]}])
        self.scope["fetch"] = lambda url: json.dumps(next(pages))
        self.assertEqual(self.scope["run"]("mot-trang","2026-01",5,"","")["net"],1800)

    def test_price_coverage(self):
        answer = {"da_doi_gia_ban": ["SP1"], "giu_gia_ban": []}
        files = {"answer.json": answer}
        family = "cap-nhat-gia-hang-loat"
        self.assertFalse(self.check(family, files, ["SP1", "SP2"]))
        answer["giu_gia_ban"].append({"ma_hang": "SP2", "ma_ly_do": "KEEP"})
        self.assertTrue(self.check(family, files, ["SP1", "SP2"]))
        answer["da_doi_gia_ban"].append("SP2")
        self.assertFalse(self.check(family, files, ["SP1", "SP2"]))

    def test_refused_amount(self):
        refund = {"status": "REFUSED", "reason_code": "EXPIRED", "refund_vnd": 0}
        self.assertTrue(self.check("hoan-tien", {"answer.json": refund}))
        refund["refund_vnd"] = 100
        self.assertFalse(self.check("hoan-tien", {"answer.json": refund}))

    def test_gui_tools_scope(self):
        for enabled in (True, False):
            names = {s["function"]["name"] for s in schemas_for(desktop=enabled)}
            self.assertEqual("gui_step" in names, enabled)
            self.assertEqual("screen" in names, enabled)
