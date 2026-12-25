import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from harness.pacing import Gate
from harness.tools.site import SITE, entry_url, web_forms
from harness.tools.transactions import POST_ONCE, RefundGuard
from harness.tools.contracts import report_keys
from harness.tools.verify import payload
from harness.tools import gui_step, schemas_for
from lab.diagnostics import summarize, flags
from lab.catalog import catalog
from lab.outcomes import compare


class SiteTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.scope = {"ORIGIN":"http://shop.local:8080"}
        exec(SITE+POST_ONCE,self.scope)

    def test_forms_and_links(self):
        result=self.scope["inspect_page"]("http://shop.local:8080/a/", """
            <a href='detail?id=123'>Đơn 1</a><a href='//other.local/s'>Other</a>
            <a href='/x?token=secret'>Private</a>
            <form method="post" action="save">
            <input type="hidden" name="csrf" value="secret">
            <select name="code"><option value="YES" selected>Được</option></select>
            <button name="go">Ghi</button></form>
            <table><tr><th>ID</th></tr><tr><td>A</td></tr></table>""")
        self.assertEqual(result["rows"],[{"ID":"A"}])
        self.assertEqual(result["links"],[{"href":"/a/detail?id=123","label":"Đơn 1"}])
        form=result["forms"][0]
        self.assertEqual(form["action"],"/a/save")
        self.assertEqual(form["fields"][1]["options"][0]["value"],"YES")
        self.assertNotIn("secret",str(result))

    async def test_origin(self):
        env=AsyncMock()
        self.assertIsNone(entry_url("http://shop.local:8080/"))
        for url in ("https://shop.local:8080", "http://shop.local:8080@other", "http://other"):
            with self.assertRaises(ValueError):
                await web_forms(env,url)
        env.exec.assert_not_awaited()
        with self.assertRaises(ValueError):
            self.scope["address"]("//other.local/test")
        # Relative paths resolve against task origin while protocol-relative paths stay blocked
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="/tmp/web_abc\nOK", stderr="")
        res = await web_forms(env, "/erp?m=hang-hoa", origin="http://shop.local:8080")
        self.assertTrue(res.startswith("exit=0\n"))
        with self.assertRaises(ValueError):
            await web_forms(env, "//evil.local/x", origin="http://shop.local:8080")
        from harness.tools.web import read_tables
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="/tmp/t.json 1 dòng", stderr="")
        rt = await read_tables(env, "/erp?m=hang-hoa", origin="http://shop.local:8080")
        self.assertTrue(rt.startswith("exit=0\n"))

    def test_post_deduplicates_on_ambiguous_response(self):
        opener=Mock()
        opener.open.side_effect=TimeoutError()
        self.scope["build_opener"]=lambda *args:opener
        post=self.scope["post_once"]
        with TemporaryDirectory() as tmp:
            session=Path(tmp)/"session"
            session.write_text("session=fake")
            self.scope["Path"]=lambda p:session if p=="/app/.session" else Path(tmp)
            fields=dict(amount=0,sku="A",orderId="OD-1")
            with self.assertRaises(ValueError):
                post("/api/v1/refunds",fields,"key1",True)
            opener.open.assert_not_called()
            fields["amount"]=20
            with self.assertRaises(TimeoutError):
                post("/api/v1/refunds",fields,"key1",True)
            fields["amount"]=30
            with self.assertRaisesRegex(ValueError,"Đã thử"):
                post("/api/v1/refunds",fields,"key2",True)
            opener.open.assert_called_once()

    def test_links_belong_to_the_correct_row(self):
        self.scope["fetch"] = lambda url: """
            <a href="/home">Home</a><table><tr><th>ID</th></tr>
            <tr><td><a href="a">A</a></td></tr>
            <tr><td><a href="http://other/b">B</a></td></tr></table>"""
        rows = self.scope["all_rows"]
        self.assertEqual(rows("/list/"), [{"ID":"A"},{"ID":"B"}])
        linked = rows("/list/", with_links=True)
        self.assertEqual(linked[0]["_links"], [{"href":"/list/a","label":"A"}])
        self.assertEqual(linked[1]["_links"], [])

    def test_order_scope_and_duplicate(self):
        self.scope["TASK_FAMILY"] = "don-hang-b2b"
        opener = Mock()
        opener.open.side_effect = TimeoutError()
        self.scope["build_opener"] = lambda *args: opener
        post = self.scope["post_once"]
        with TemporaryDirectory() as tmp:
            session = Path(tmp)/"session"
            session.write_text("session=fake")
            self.scope["Path"] = lambda p: session if p == "/app/.session" else Path(tmp)
            fields = {"customer_id":"KH-1"}
            for path, key in [("/admin/orders/new","probe/order"), ("/admin/orders/1/cancel","cancel")]:
                with self.assertRaises(ValueError):
                    post(path,fields,key)
            opener.open.assert_not_called()
            with self.assertRaises(TimeoutError):
                post("/admin/orders/new",fields,"create")
            with self.assertRaisesRegex(ValueError,"Đã thử"):
                post("/admin/orders/new",fields,"changed_key")
            opener.open.assert_called_once()

    def test_reply_uses_real_form(self):
        markup = """<form action="/send" method="post"><input name="to">
            <input name="subject"><input name="in_reply_to"><textarea name="body"></textarea>
            <input name="mode" type="hidden" value="reply"></form>"""
        self.scope["fetch"] = lambda url: markup
        send = self.scope["post_once"] = Mock()
        args = ("M-1", "a@example.org", "Re", "body")
        self.scope["reply_once"](*args)
        send.assert_called_once_with("/send", {"to":args[1],"subject":"Re","body":"body",
                                              "in_reply_to":"M-1","mode":"reply"}, "mail/M-1")
        markup *= 2
        with self.assertRaises(ValueError):
            self.scope["reply_once"](*args)
        send.assert_called_once()

    def test_confirmation_is_recoverable_without_reposting(self):
        opener = Mock()
        self.scope["build_opener"] = lambda *args: opener
        from unittest.mock import MagicMock
        long_body = "Kính gửi khách hàng, " + ("nội dung xác nhận chi tiết " * 10)
        response = MagicMock()
        response.status = 200
        response.read.return_value = (
            '<p>Xác nhận gửi thư cho M-128</p>'
            '<form action="/quan-ly/thu/gui" method="post">'
            '<input type="hidden" name="xac_nhan" value="1">'
            f'<input type="hidden" name="noi_dung" value="{long_body}">'
            '<input type="hidden" name="tra_loi" value="M-128">'
            '<input type="hidden" name="csrf" value="secret">'
            '<button type="submit" name="btn" value="ok">Xác nhận</button></form>'
        ).encode("utf-8")
        opener.open.return_value = response
        response.__enter__.return_value = response
        with TemporaryDirectory() as tmp:
            session = Path(tmp)/"session"
            session.write_text("session=fake")
            self.scope["Path"] = lambda p: session if p == "/app/.session" else Path(tmp)
            self.scope["post_once"]("/quan-ly/thu/gui", {"tra_loi": "M-128", "noi_dung": long_body}, "raw-key-128")
            rec_raw = self.scope["receipt"]("raw-key-128")
            rec_can = self.scope["receipt"]("mail/M-128")
            self.assertEqual(rec_raw, rec_can)
            self.assertEqual(rec_can["forms"][0]["fields"][0]["value"], "1")
            self.assertEqual(rec_can["forms"][0]["fields"][1]["value"], long_body)
            self.assertEqual(rec_can["forms"][0]["fields"][4]["value"], "ok")
            self.assertIn("Xác nhận gửi thư", rec_can["text"])
            self.assertNotIn("secret", str(rec_can))
            # Duplicate call reports canonical key and form count without resending
            with self.assertRaisesRegex(ValueError, "mail/M-128.*status=200.*1 form"):
                self.scope["post_once"]("/quan-ly/thu/gui", {"tra_loi": "M-128", "noi_dung": long_body}, "other-raw")
            # receipts() summarizes recorded keys
            all_rec = self.scope["receipts"]()
            self.assertIn("mail/M-128", all_rec)
            self.assertEqual(all_rec["mail/M-128"]["forms_count"], 1)
            # confirm_fields refuses hidden secret without value, succeeds when no redacted hidden field
            with self.assertRaises(ValueError):
                self.scope["confirm_fields"](rec_can["forms"][0])
            clean_form = dict(rec_can["forms"][0], fields=[f for f in rec_can["forms"][0]["fields"] if f["name"] != "csrf"])
            act, data = self.scope["confirm_fields"](clean_form)
            self.assertEqual(act, "/quan-ly/thu/gui")
            self.assertEqual(data["xac_nhan"], "1")
            self.assertEqual(data["noi_dung"], long_body)
            self.assertEqual(data["btn"], "ok")
            opener.open.assert_called_once()

    def test_reply_once_supports_vietnamese_and_erp_forms(self):
        ql_html = """<form action="/quan-ly/thu/gui" method="post">
            <input name="nguoi_nhan"><input name="tieu_de"><input name="tra_loi">
            <textarea name="noi_dung"></textarea></form>"""
        self.scope["fetch"] = lambda url: ql_html
        send = self.scope["post_once"] = Mock()
        self.scope["reply_once"]("M-9", "a@b.vn", "Sub", "Body", page="/quan-ly/thu")
        send.assert_called_once_with(
            "/quan-ly/thu/gui",
            {"nguoi_nhan": "a@b.vn", "tieu_de": "Sub", "noi_dung": "Body", "tra_loi": "M-9"},
            "mail/M-9",
        )
        erp_html = """<form action="/erp" method="post">
            <input type="hidden" name="m" value="thu">
            <input name="MOI[NGUOI_NHAN]"><input name="MOI[TIEU_DE]">
            <input name="MOI[TRA_LOI]"><textarea name="MOI[NOI_DUNG]"></textarea></form>"""
        self.scope["fetch"] = lambda url: erp_html
        send.reset_mock()
        self.scope["reply_once"]("M-10", "x@y.vn", "S", "B", page="/erp?m=thu")
        send.assert_called_once_with(
            "/erp",
            {"MOI[NGUOI_NHAN]": "x@y.vn", "MOI[TIEU_DE]": "S", "MOI[NOI_DUNG]": "B", "MOI[TRA_LOI]": "M-10", "m": "thu"},
            "mail/M-10",
        )

    def test_erp_once(self):
        opener=Mock()
        opener.open.side_effect=TimeoutError()
        self.scope["build_opener"]=lambda *args:opener
        post=self.scope["post_once"]
        with TemporaryDirectory() as tmp:
            session=Path(tmp)/"session"
            session.write_text("session=fake")
            self.scope["Path"]=lambda p:session if p=="/app/.session" else Path(tmp)
            refund={"m":"tra-hang","MOI[SO_DH]":"DH-X","MOI[MA_VT]":"A","MOI[TIEN]":"0"}
            with self.assertRaises(ValueError):
                post("/erp",refund,"key")
            refund["MOI[TIEN]"]=50
            mail={"m":"thu","MOI[TRA_LOI]":"M-9","MOI[NOI_DUNG]":"hello"}
            for fields in (refund,mail):
                with self.assertRaises(TimeoutError):
                    post("/erp",fields,"first")
                with self.assertRaisesRegex(ValueError,"Đã thử"):
                    post("/erp",fields,"new-key")
            # 2-step mail confirmation should use separate mail-confirm/ key
            confirm_mail = {**mail, "xac_nhan": "1"}
            with self.assertRaises(TimeoutError):
                post("/erp", confirm_mail, "confirm-key")
            with self.assertRaisesRegex(ValueError, "Đã thử"):
                post("/erp", confirm_mail, "confirm-key-2")
            # SPA camelCase inReplyTo should also deduplicate on mail/<id>
            spa_mail = {"inReplyTo": "M-107", "body": "hello"}
            with self.assertRaises(TimeoutError):
                post("/api/v1/mails", spa_mail, "spa-1", True)
            with self.assertRaisesRegex(ValueError, "Đã thử"):
                post("/api/v1/mails", spa_mail, "spa-2", True)
            # /quan-ly Vietnamese tra_loi should also deduplicate on mail/<id>
            ql_mail = {"tra_loi": "M-401", "noi_dung": "hello"}
            with self.assertRaises(TimeoutError):
                post("/quan-ly/thu/gui", ql_mail, "ql-1")
            with self.assertRaisesRegex(ValueError, "Đã thử"):
                post("/quan-ly/thu/gui", ql_mail, "ql-2-fix")
            self.assertEqual(opener.open.call_count,5)

    def test_guard(self):
        guard=RefundGuard("Áp dụng YC-123")
        def cmd(amount,note="YC-123"):
            data={"ma_don":"DH-99","ma_hang":"SP-1","so_tien":amount,"ghi_chu":note}
            return "python3 - <<'PY'\npost('/hoan-tien/lap',"+repr(data)+")\nPY"
        self.assertIn("không dương",guard.inspect(cmd(0)))
        self.assertIn("không dương",guard.inspect("python3 -c \"d={'m':'tra-hang','SO_DH':'DH-1','MA_VT':'A','TIEN':'0'}\""))
        # Raw urllib/urlencode heredoc with amount=0 must also be blocked
        raw_zero = "python3 - <<'PY'\nimport urllib.parse\nd={'order_id':'DH-1','sku':'MS-H10','amount':0}\nurllib.parse.urlencode(d)\nPY"
        self.assertIn("không dương", guard.inspect(raw_zero))
        self.assertIn("sai mã",guard.inspect(cmd(5,"YC-124")))
        self.assertEqual(guard.inspect(cmd(5)),"")
        self.assertIn("Đã có",guard.inspect(cmd(6)))
        self.assertEqual(guard.inspect("python3 - <<'PY'\nprint(1)\nPY"),"")

    async def test_shell_tool_error_prevention(self):
        from harness.tools.shell import shell
        env = AsyncMock()
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="ok", stderr="")
        # Comment-only command rejected without calling container
        r1 = await shell(env, "# Wait - let me think\n# Maybe X")
        self.assertIn("chú thích", r1)
        env.exec.assert_not_awaited()
        # view_image called as bash command rejected cleanly
        r2 = await shell(env, "view_image /app/files/a.png")
        self.assertIn("công cụ riêng", r2)
        env.exec.assert_not_awaited()
        # Pipe into pdftotext -layout - auto-adds second dash
        r3 = await shell(env, "cat /app/files/a.pdf | pdftotext -layout -")
        self.assertTrue(r3.startswith("exit=0\n"))
        self.assertIn("| pdftotext -layout - -", env.exec.call_args.kwargs["command"])
        # sitekit/sheetkit auto-exports PYTHONPATH including /tmp/web_* /tmp/xlsx_*
        r4 = await shell(env, "python3 -c 'import sheetkit'")
        self.assertTrue(r4.startswith("exit=0\n"))
        self.assertIn("/tmp/xlsx_*", env.exec.call_args.kwargs["command"])
        # .gui_token + urllib/curl blocked immediately without container exec
        env.exec.reset_mock()
        r5 = await shell(env, "python3 -c \"import urllib.request; open('/app/.gui_token')\"")
        self.assertIn("gui_act", r5)
        env.exec.assert_not_awaited()
        # import fitz / pytesseract blocked immediately without container exec
        r6 = await shell(env, "python3 -c 'import fitz; print(1)'")
        self.assertIn("scan_pages", r6)
        env.exec.assert_not_awaited()
        # Missing PIL appends helpful hint
        env.exec.return_value = SimpleNamespace(return_code=1, stdout="", stderr="ModuleNotFoundError: No module named 'PIL'")
        r7 = await shell(env, "python3 -c 'from PIL import Image'")
        self.assertIn("Gợi ý", r7)
        # sitekit.get().status, Decimal header error, and ImageMagick PDF policy hints
        env.exec.return_value = SimpleNamespace(return_code=1, stdout="", stderr="AttributeError: 'str' object has no attribute 'status'")
        self.assertIn("sitekit.get", await shell(env, "python3 -c 'x'"))
        env.exec.return_value = SimpleNamespace(return_code=1, stdout="", stderr="decimal.InvalidOperation: [<class 'decimal.ConversionSyntax'>]")
        self.assertIn("Decimal", await shell(env, "python3 -c 'x'"))
        env.exec.return_value = SimpleNamespace(return_code=1, stdout="", stderr="attempt to perform an operation not allowed by the security policy 'PDF'")
        self.assertIn("pdftoppm", await shell(env, "convert a.pdf a.png"))

    async def test_view_image_region_and_enhance_validation(self):
        from harness.tools.vision import view_image
        env = AsyncMock()
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="YQ==", stderr="")
        res = await view_image(env, "/app/files/hd.png", region=[0, 50, 100, 100], enhance=True)
        self.assertIsInstance(res, list)
        self.assertIn("0,50,100,100", env.exec.call_args.kwargs["command"])
        for bad in ([80, 0, 20, 100], [0, 0, 101, 50], [0, 0, 50]):
            with self.assertRaises(ValueError):
                await view_image(env, "/app/files/hd.png", region=bad)

    def test_report_keys(self):
        self.assertEqual(report_keys('/app/output/answer.json ' + chr(96)*3 +
          'json\n{"a1":[{"b":"..."}],"c":<số nguyên>}' + chr(96)*3),["a1","c"])
        for task in catalog().values():
            keys=report_keys(task.instruction)
            self.assertEqual(len(keys),len(set(keys)))
            if "trich-cong-van" in task.name:
                self.assertEqual(len(json.loads(payload([], "trich-cong-van",task.instruction))[2]),3)

    async def test_gui_failure_no_repeat(self):
        env=AsyncMock()
        env.exec.side_effect=[SimpleNamespace(return_code=0,stdout="",stderr=""),
                              SimpleNamespace(return_code=1,stdout="",stderr="")]
        result=await gui_step(env,"echo click")
        self.assertIn("không lặp",result)
        self.assertEqual(env.exec.await_count,2)

    async def test_gate_overlap_and_cap(self):
        gate=Gate()
        gate.spacing=0
        running=0
        peak=0
        started=asyncio.Event()
        release=asyncio.Event()
        async def fake():
            nonlocal running,peak
            running+=1
            peak=max(peak,running)
            if running==2:
                started.set()
            await release.wait()
            running-=1
            return SimpleNamespace(usage=None)
        timings=[{} for _ in range(3)]
        tasks=[asyncio.create_task(gate.request(fake,[],timing=t)) for t in timings]
        try:
            await asyncio.wait_for(started.wait(),1)
            self.assertEqual(peak,2)
        finally:
            release.set()
            await asyncio.gather(*tasks)
        self.assertEqual(peak,2)
        self.assertTrue(all("queue_s" in t and "api_s" in t for t in timings))

    def test_diagnostics_sanitized(self):
        raw=[{"model":"test/v-swift","response_model":"test/v-pro","phase":"inspect",
              "timing":{"queue_s":1,"api_s":4},"message":{"content":"secret",
              "tool_calls":[{"function":{"name":"screen","arguments":'{"command":"secret"}'}}]},
              "tools":[{"name":"screen","duration_s":1,"outcome":"error"}]}]
        stats=summarize(raw)
        self.assertNotIn("secret",json.dumps(stats))
        self.assertEqual(stats["totals"]["tool_s"],1)
        self.assertEqual(set(flags({"diagnostics":stats})),{"tools","screen","model"})

    def test_effects(self):
        row={"table":"refunds","op":"insert","row":dict(order_id="O",sku="SKU",amount=100,note="Y")}
        self.assertEqual(compare("hoan-tien",dict(status="DONE",refund_vnd=100),[row]),[])
        issues=compare("hoan-tien",dict(status="REFUSED",refund_vnd=0),[row,row])
        self.assertEqual(len(issues),3)
        self.assertTrue(compare("ho-so-du-thau",{},[]))
        self.assertFalse(compare("ho-so-du-thau",{},[{"table":"outbox","op":"insert","row":{"in_reply_to":"M"}}]))

    def test_schemas_independent(self):
        a=schemas_for(web=True)
        a[0]["function"]["name"]="changed"
        self.assertNotEqual(schemas_for(web=True)[0]["function"]["name"],"changed")
