"""TDD test suite for v1.5.0 (FAQ 25/12/2026: Round 2 6:5:4, 70/20/10 scoring, CPU OCR, unseen tasks)."""
import asyncio
import copy
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from openai.types.chat import ChatCompletion

from agent import TeamAgent
from harness.loop import solve
from harness.pacing import delay, gate
from harness.policy import choose
from harness.prompts import CRITERIA
from harness.tools import dispatch, schemas_for


class _ScriptedGate:
    def __init__(self, plan):
        self.plan = iter(plan)
        self.requests = []

    async def request(self, create, events, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        idx = len(self.requests)
        step = next(self.plan)
        msg = {"role": "assistant", "content": "ok" if "tools" in kwargs else "KHỚP"}
        if step:
            name, args = step
            msg["tool_calls"] = [{
                "type": "function",
                "id": str(idx),
                "function": {"name": name, "arguments": json.dumps(args)},
            }]
        return ChatCompletion(
            id=str(idx),
            created=0,
            model=kwargs["model"],
            object="chat.completion",
            choices=[{"index": 0, "finish_reason": "tool_calls" if step else "stop", "message": msg}],
        )


class V150Tests(unittest.IsolatedAsyncioTestCase):
    async def test_round2_enforces_6_5_4_per_model_tpm(self):
        from harness.pacing import ROUND2_MODEL_TPM, _gates

        self.assertEqual(ROUND2_MODEL_TPM, {"v-flash": 115_000, "v-swift": 96_000, "v-pro": 76_000})
        loop = asyncio.get_running_loop()
        _gates.pop(loop, None)
        try:
            with patch.dict(os.environ, {"VNPT_ROUND": "2"}, clear=False):
                g = gate()
                self.assertEqual(g.model_tpm, ROUND2_MODEL_TPM)
                self.assertEqual(g.rpm_limit, 29)
                self.assertEqual(g.tpm_limit, 290_000)
        finally:
            _gates.pop(loop, None)

    def test_429_backoff_without_retry_after_clears_minute_window(self):
        self.assertGreaterEqual(delay({}, 0), 6.0)
        self.assertGreaterEqual(delay({}, 3), 28.0)
        self.assertGreaterEqual(delay({}, 5), 50.0)
        # Explicit Retry-After header still honored
        d = delay({"retry-after": "15"}, 0)
        self.assertGreaterEqual(d, 15.0)
        self.assertLess(d, 17.0)

    async def test_low_temperature_for_reliability_and_omitted_for_reasoning(self):
        models = ["x/v-flash", "x/v-swift", "x/v-pro"]
        env = AsyncMock()
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="ok", stderr="")
        scripted = _ScriptedGate([("shell", {"command": "cat /app/output/ket_qua.csv"}), None])
        with tempfile.TemporaryDirectory() as tmp, patch("harness.loop.gate", return_value=scripted):
            await solve(Mock(), models, env, "de_nghi_tt.xlsx /app/output/ket_qua.csv", Path(tmp))
        # Step 0 (no reasoning) must use low temperature <= 0.2 for 3/3 reliability
        self.assertLessEqual(scripted.requests[0].get("temperature", 1.0), 0.2)
        # Step 1 (decide with reasoning_effort='low') must omit temperature
        self.assertEqual(scripted.requests[1].get("reasoning_effort"), "low")
        self.assertNotIn("temperature", scripted.requests[1])

    def test_cost_efficient_1_2_4_routing(self):
        models = ["x/v-flash", "x/v-swift", "x/v-pro"]
        # D5/D6: step 0 uses v-pro for plan, steps 1..5 use v-swift (2x vs 4x) for data collection,
        # step >= 6 returns to v-pro for write/decision complexity.
        self.assertEqual(choose(models, "d5", 0), "x/v-pro")
        self.assertEqual(choose(models, "d5", 3), "x/v-swift")
        self.assertEqual(choose(models, "d5", 5), "x/v-swift")
        self.assertEqual(choose(models, "d5", 6), "x/v-pro")
        self.assertEqual(choose(models, "d6", 4), "x/v-swift")
        self.assertEqual(choose(models, "d6", 6), "x/v-pro")

    async def test_heavy_d3_avoids_flash_spiral_and_uses_swift(self):
        models = ["x/v-flash", "x/v-swift", "x/v-pro"]
        env = AsyncMock()
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="ok", stderr="")
        plan = [
            ("shell", {"command": "echo s0"}),
            ("shell", {"command": "echo s1"}),
            ("shell", {"command": "echo s2"}),
            ("shell", {"command": "cat /app/output/answer.json"}),
            None,
        ]
        scripted = _ScriptedGate(plan)
        with tempfile.TemporaryDirectory() as tmp, patch("harness.loop.gate", return_value=scripted):
            await solve(Mock(), models, env, "dữ liệu cá nhân /app/output/answer.json", Path(tmp))
        # Step 0 plan -> v-pro, Steps 1..3 routine D3 PII -> v-swift (never v-flash spiral), Step 4 decide -> v-pro
        self.assertEqual(
            [r["model"] for r in scripted.requests],
            ["x/v-pro", "x/v-swift", "x/v-swift", "x/v-swift", "x/v-pro"],
        )

    async def test_general_domain_support_for_unseen_private_tasks(self):
        from harness.tools.documents import rules

        self.assertTrue(CRITERIA.get("general", "").strip())
        models = ["x/v-flash", "x/v-swift", "x/v-pro"]
        self.assertEqual(choose(models, "general", 0), "x/v-pro")
        self.assertEqual(choose(models, "general", 1), "x/v-swift")

        env = AsyncMock()
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="Nội quy kiểm duyệt", stderr="")
        out = await rules(env, "Áp dụng /app/files/noi_quy_duyet.pdf và /app/files/dieu_khoan_moi.txt")
        self.assertIn("noi_quy_duyet.pdf", out)
        self.assertIn("dieu_khoan_moi.txt", out)

        # Unseen general task mentioning /app/files/ gets scan_pages even without '.pdf' literal
        env2 = AsyncMock()
        env2.exec.return_value = SimpleNamespace(return_code=0, stdout="ok", stderr="")
        scripted = _ScriptedGate([("shell", {"command": "ls /app/files"}), None])
        with tempfile.TemporaryDirectory() as tmp, patch("harness.loop.gate", return_value=scripted):
            await solve(Mock(), models, env2, "Xử lý hồ sơ trong /app/files/ và ghi /app/output/answer.json", Path(tmp))
        tool_names = {t["function"]["name"] for t in scripted.requests[0]["tools"]}
        self.assertIn("scan_pages", tool_names)

    async def test_ocr_read_tool_download_and_schema_gating(self):
        from harness.tools.ocr import ocr_read

        names_off = {t["function"]["name"] for t in schemas_for(pdf=True, ocr=False)}
        names_on = {t["function"]["name"] for t in schemas_for(pdf=True, ocr=True)}
        self.assertNotIn("ocr_read", names_off)
        self.assertIn("ocr_read", names_on)

        env = AsyncMock()
        async def fake_download(src, dst):
            Path(dst).write_bytes(b"fake-image")
        env.download_file.side_effect = fake_download

        with patch("harness.tools.ocr.ocr_available", return_value=True), \
             patch("harness.tools.ocr.ocr_local_file", return_value="Hóa đơn 1.290.000 đ"):
            res = await ocr_read(env, ["/app/files/hd.png"])
        self.assertTrue(res.startswith("exit=0\n"))
        self.assertIn("1.290.000", res)
        self.assertIn("/app/files/hd.png", res)
        env.download_file.assert_awaited_once()

        # Path traversal or outside /app & /tmp rejected before download
        env2 = AsyncMock()
        with self.assertRaises(ValueError):
            await ocr_read(env2, ["/etc/passwd"])
        with self.assertRaises(ValueError):
            await ocr_read(env2, ["/app/files/../.session"])
        env2.download_file.assert_not_awaited()

        # Dispatch routes ocr_read cleanly
        call = SimpleNamespace(function=SimpleNamespace(name="ocr_read", arguments='{"paths":["/app/files/a.png"]}'))
        with patch("harness.tools.ocr.ocr_available", return_value=True), \
             patch("harness.tools.ocr.ocr_local_file", return_value="SĐT: 0984123456"):
            out = await dispatch(env, call)
        self.assertIn("0984123456", out)

    async def test_documents_scanned_pdf_reports_pages_without_noisy_ocr(self):
        from harness.tools.documents import rules

        env = AsyncMock()
        env.exec.side_effect = [
            SimpleNamespace(return_code=0, stdout="", stderr=""),
            SimpleNamespace(return_code=0, stdout="Pages: 2\n", stderr=""),
        ]
        out = await rules(env, "Đọc /app/files/quy_che_scan.pdf")
        self.assertIn("2 trang", out)
        self.assertIn("view_image/scan_pages", out)
        env.download_file.assert_not_awaited()

    def test_round2_dockerfile_and_version_150(self):
        self.assertEqual(TeamAgent(logs_dir=Path(".")).version(), "1.5.0")
        df = (Path(__file__).resolve().parents[1] / "round2" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("tesseract-ocr", df)
        self.assertIn("tesseract-ocr-vie", df)
        self.assertIn("poppler-utils", df)


if __name__ == "__main__":
    unittest.main()
