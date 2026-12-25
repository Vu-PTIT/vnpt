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
