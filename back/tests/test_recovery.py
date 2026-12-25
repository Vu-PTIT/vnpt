import json
import time
import tempfile
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from harness.loop import compact
from harness.pacing import Gate
from harness.progress import Progress, signature
from harness.prompts import system_prompt
from harness.tools import dispatch, schemas_for
from harness.tools.gui import validate_actions
from harness.tools.site import SITE
from harness.tools.verify import payload
from harness.tools.vision import scan_pages


class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    def test_tool_scope(self):
        names = lambda **kw: {t["function"]["name"] for t in schemas_for(**kw)}
        self.assertNotIn("scan_pages", names())
        self.assertIn("scan_pages", names(pdf=True))
        self.assertNotIn("gui_step", names(desktop=True, remote=True))
        self.assertNotIn("gui_act", system_prompt("test"))
        self.assertIn("gui_act", system_prompt("test", desktop=True))

    def test_gui_alias_does_not_repeat(self):
        action = {"type":"click", "x":12, "y":40}
        a = signature("gui_act", {"actions":[action]})
        b = signature("gui_act", {"actions":[dict(action, type="left_click"),
                                            {"type":"wait", "seconds":1}], "note":"new"})
        self.assertEqual(a, b)
        with self.assertRaises(ValueError):
            validate_actions([dict(action, key="ctrlw")])

    def test_same_data_different_command(self):
        p = Progress(None)
        data = "\n".join(str(i) + "a"*80 for i in range(12))
        self.assertFalse(p.observe(signature("shell", {"command":"cat a"}), data, True))
        self.assertTrue(p.observe(signature("shell", {"command":"cat ./a"}), "heading\n"+data, True))
        self.assertFalse(p.observe(signature("shell", {"command":"cat b"}), "changed", True))
        self.assertEqual(p.stalls, 0)

    def test_keep_complete_exchanges(self):
        history = [dict(role="system", content="rules"), dict(role="user", content="x"*30000)]
        for i in range(8):
            history.extend([dict(role="assistant", tool_calls=[{"id":i}]),
                            dict(role="tool", tool_call_id=i, content="ok")])
        compact(history)
        self.assertEqual([m["tool_call_id"] for m in history if m["role"]=="tool"], [6,7])
        self.assertEqual(history[2]["tool_calls"][0]["id"], 6)

    def test_expected_count_from_instruction(self):
        self.assertEqual(json.loads(payload([], "duyet-thanh-toan-ncc",
                                            "Xét 13 đề nghị thanh toán"))[-1], 13)

    async def test_reject_bad_parameters(self):
        env = AsyncMock()
        call = SimpleNamespace(function=SimpleNamespace(name="shell", arguments='{"cmd":"ls"}'))
        self.assertIn("command", await dispatch(env, call))
        with self.assertRaises(ValueError):
            await scan_pages(env, [{"path":"/app/files/a.pdf", "page":False}])
        env.exec.assert_not_called()

    def test_batch_read(self):
        scope = {"ORIGIN":"http://shop.local:8080"}
        exec(SITE, scope)
        seen = []
        def fetch(url):
            seen.append(url)
            if url.endswith("/missing"):
                raise OSError()
            return "<p>Visible</p><script>hidden</script>"
        scope["fetch"] = fetch
        pages = scope["inspect_many"](["/a","/a","/missing"])
        self.assertEqual(pages["/a"]["text"], "Visible")
        self.assertIn("error", pages["/missing"])
        with self.assertRaises(ValueError):
            scope["inspect_many"](["/b","http://example.org"])
        self.assertEqual(len(seen), 2)

    def test_mail_bundle_uses_linked_files_only(self):
        scope = {"ORIGIN":"http://shop.local:8080"}
        exec(SITE, scope)
        seen = []
        def fetch(url):
            seen.append(url)
            return ('<p>Hello</p><a href="/files/a.pdf">PDF</a>'
                    '<a href="/delete">Skip</a><a href="http://other/files/b.pdf">Skip</a>')
        scope["fetch"] = fetch
        scope["download"] = lambda src,dest: dest.write_text(src)
        with tempfile.TemporaryDirectory() as folder:
            with patch("tempfile.mkdtemp", return_value=folder):
                index = Path(scope["mail_bundle"](["M-1","M-1"]))
                record = json.loads(index.read_text("utf8"))["M-1"]
                self.assertEqual(list(record["files"]), ["/files/a.pdf"])
                self.assertEqual(seen, ["http://shop.local:8080/mail/M-1"])
                with self.assertRaises(ValueError):
                    scope["mail_bundle"](["../wrong"])

    @patch("harness.pacing.asyncio.sleep", new_callable=AsyncMock)
    async def test_model_fallback_after_two_network_errors(self, sleep):
        create = AsyncMock(side_effect=[ConnectionError(), ConnectionError(), 42])
        timing = {}
        result = await Gate().request(create, [], timing=timing, model="v-pro",
                                      reasoning_effort="low", fallback_models=["v-pro","v-swift"])
        self.assertEqual(result, 42)
        self.assertEqual(timing["network_errors"], 2)
        self.assertEqual(create.await_args.kwargs, {"model":"v-swift"})

    async def test_expiring_request_yields_to_next(self):
        gate = Gate()
        gate.after = time.monotonic()+30
        create = AsyncMock(return_value=42)
        with self.assertRaises(TimeoutError):
            await gate.request(create, [], deadline=time.monotonic()+10)
        create.assert_not_called()
        gate.after = 0
        self.assertEqual(await gate.request(create, []), 42)

    @patch("harness.pacing.asyncio.sleep", new_callable=AsyncMock)
    async def test_429_does_not_leak_req_log_and_penalty_is_capped(self, sleep):
        import httpx
        from openai import RateLimitError
        gate = Gate()
        gate.spacing = 2.0
        resp = httpx.Response(429, request=httpx.Request("POST", "https://example.org"))
        exc = RateLimitError("limit", response=resp, body=None)
        ok = SimpleNamespace(usage=SimpleNamespace(total_tokens=1000))
        create = AsyncMock(side_effect=[exc, ok])
        out = await gate.request(create, [])
        self.assertIs(out, ok)
        # Rejected 429 attempt must be removed from req_log; only the successful call counts
        self.assertEqual(len(gate.req_log), 1)
        self.assertLessEqual(gate.penalty, 6.0)

    async def test_scan_pages_up_to_six_and_rules_expanded(self):
        from harness.tools.documents import rules
        env = AsyncMock()
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="PAGES:0,1,2,3,4,5\n/9j/AAAA", stderr="")
        pages = [{"path": "/app/files/a.pdf", "page": i} for i in range(1, 7)]
        res = await scan_pages(env, pages)
        self.assertIsInstance(res, list)
        self.assertIn("Ô 6:", res[0]["text"])
        with self.assertRaises(ValueError):
            await scan_pages(env, pages + [{"path": "/app/files/a.pdf", "page": 7}])
        env2 = AsyncMock()
        env2.exec.return_value = SimpleNamespace(return_code=0, stdout="Rule text", stderr="")
        inst = ("Đọc /app/files/danh_muc_loai_tru.txt, /app/files/bang_loai_tru.pdf, "
                "/app/files/bien_ban_kiem_ke/bien_ban_kiem_ke.pdf và /app/files/../.session")
        out = await rules(env2, inst)
        self.assertIn("danh_muc_loai_tru.txt", out)
        self.assertIn("bang_loai_tru.pdf", out)
        self.assertIn("bien_ban_kiem_ke.pdf", out)
        self.assertNotIn(".session", out)
        self.assertEqual(env2.exec.await_count, 3)

    @patch("harness.pacing.asyncio.sleep", new_callable=AsyncMock)
    async def test_round1_per_model_tpm_and_round2_fallback_and_500(self, sleep):
        import httpx
        import os
        from openai import InternalServerError, RateLimitError
        from harness.pacing import ROUND1_MODEL_TPM, _ordered_fallbacks, is_round2

        # Round 2 VNPTAI_MODELS order: [v-flash, v-swift, v-pro] -> v-pro must prefer v-swift first
        r2_models = ["vnptai-hackathon-2026/v-flash", "vnptai-hackathon-2026/v-swift", "vnptai-hackathon-2026/v-pro"]
        self.assertEqual(_ordered_fallbacks(r2_models[2], r2_models), [r2_models[1], r2_models[0]])
        with patch.dict(os.environ, {"VNPT_ROUND": "2"}):
            self.assertTrue(is_round2())
        with patch.dict(os.environ, {"VNPT_ROUND": "1"}):
            self.assertFalse(is_round2())

        # Per-model TPM headroom and isolated 429 cooldown
        g = Gate(slots=4, rpm=19, tpm=194_000, model_tpm=ROUND1_MODEL_TPM, spacing=0.0)
        ok_pro = SimpleNamespace(usage=SimpleNamespace(total_tokens=45_000))
        await g.request(AsyncMock(return_value=ok_pro), [], model=r2_models[2])
        self.assertLess(g.model_headroom(r2_models[2]), 10_000)
        self.assertEqual(g.model_headroom(r2_models[1]), ROUND1_MODEL_TPM["v-swift"])

        resp_429 = httpx.Response(429, request=httpx.Request("POST", "https://example.org"), headers={"Retry-After": "12"})
        exc_429 = RateLimitError("limit", response=resp_429, body=None)
        await g.request(AsyncMock(side_effect=[exc_429, ok_pro]), [], model=r2_models[2])
        self.assertIn("v-pro", g.model_after)
        self.assertNotIn("v-swift", g.model_after)

        # Transient 500 retries & strips reasoning_effort; fatal param 500 raises immediately
        req = httpx.Request("POST", "https://example.org")
        transient = InternalServerError("internal_error", response=httpx.Response(500, request=req), body=None)
        create = AsyncMock(side_effect=[transient, ok_pro])
        out = await Gate(spacing=0.0).request(create, [], model=r2_models[2], reasoning_effort="low")
        self.assertIs(out, ok_pro)
        self.assertNotIn("reasoning_effort", create.await_args.kwargs)

        fatal = InternalServerError("invalid_request: bad param", response=httpx.Response(500, request=req), body=None)
        with self.assertRaises(InternalServerError):
            await Gate(spacing=0.0).request(AsyncMock(side_effect=fatal), [], model=r2_models[2])

    def test_round2_packager_builds_importable_package(self):
        import importlib
        import sys
        import zipfile
        from harbor.agents.base import BaseAgent
        import build_round2

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r2"
            zip_path = build_round2.stage(out)
            self.assertTrue(zip_path.is_file())
            self.assertEqual(json.loads((out / "submission.json").read_text(encoding="utf-8"))["agent_import_path"],
                             "vnpt_team.agent:TeamAgent")
            self.assertIn("harbor==0.27.0", (out / "requirements.txt").read_text(encoding="utf-8"))
            with zipfile.ZipFile(zip_path) as zf:
                names = set(zf.namelist())
            self.assertIn("submission.json", names)
            self.assertIn("Dockerfile", names)
            self.assertIn("vnpt_team/agent.py", names)
            self.assertIn("vnpt_team/harness/loop.py", names)
            self.assertFalse(any(".env" in n or "api-keys" in n or "lab/" in n for n in names))
            sys.path.insert(0, str(out))
            try:
                mod = importlib.import_module("vnpt_team.agent")
                self.assertTrue(issubclass(mod.TeamAgent, BaseAgent))
            finally:
                sys.path.remove(str(out))
                for k in [k for k in sys.modules if k == "vnpt_team" or k.startswith("vnpt_team.")]:
                    sys.modules.pop(k, None)

    async def test_scan_schema_pdfinfo_shell_hint_and_reasoning_stream(self):
        from harness.streaming import collect
        from harness.tools.documents import rules
        from harness.tools.shell import shell
        from harness.tools.vision import SCAN

        # 1) SCAN items schema only exposes path and page (no region/enhance mismatch)
        props = SCAN["function"]["parameters"]["properties"]["pages"]["items"]["properties"]
        self.assertEqual(set(props), {"path", "page"})

        # 2) Scanned PDF reports page count via pdfinfo
        env = AsyncMock()
        env.exec.side_effect = [
            SimpleNamespace(return_code=0, stdout="", stderr=""),
            SimpleNamespace(return_code=0, stdout="Title: Scan\nPages:          4\n", stderr=""),
        ]
        out = await rules(env, "Xem /app/files/quy_che_ban_hang.pdf")
        self.assertIn("4 trang", out)

        # 3) shell hint catches missing pandas/requests/bs4 in track2-env-base
        env2 = AsyncMock()
        env2.exec.return_value = SimpleNamespace(
            return_code=1, stdout="", stderr="ModuleNotFoundError: No module named 'pandas'"
        )
        res = await shell(env2, "python3 -c 'import pandas'")
        self.assertIn("Python stdlib", res)

        # 4) streaming.collect counts delta.reasoning_content in progress size
        chunks = [
            SimpleNamespace(id="c1", model="v-pro", created=1, usage=None,
                            choices=[SimpleNamespace(index=0, finish_reason=None,
                                                     delta=SimpleNamespace(content=None, reasoning_content="thinking...", tool_calls=None))]),
            SimpleNamespace(id="c1", model="v-pro", created=1, usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                            choices=[SimpleNamespace(index=0, finish_reason="stop",
                                                     delta=SimpleNamespace(content="OK", reasoning_content=None, tool_calls=None))]),
        ]
        class _FakeStream:
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            def __aiter__(self):
                async def _gen():
                    for c in chunks:
                        yield c
                return _gen()
        seen = []
        comp = await collect(AsyncMock(return_value=_FakeStream()), lambda n, s: seen.append((n, s)))
        self.assertEqual(comp.choices[0].message.content, "OK")
        self.assertGreaterEqual(seen[-1][1], len("thinking...") + len("OK"))
