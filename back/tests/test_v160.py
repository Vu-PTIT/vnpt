"""TDD tests for Group A (Canary-12, retry-failed, 1:2:4 metrics) and Group B (preload, compact, review)."""
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from openai.types.chat import ChatCompletion

from harness.loop import compact, solve
from harness.prepare import prepare
from lab import diagnostics, submission as sub


class _Scripted:
    def __init__(self, plan):
        self.plan = iter(plan)
        self.requests = []

    async def request(self, create, events, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        idx = len(self.requests)
        step = next(self.plan)
        msg = {"role": "assistant", "content": "KHỚP" if "tools" not in kwargs else "ok"}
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


class V160SpeedAndWorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def test_workspace_index_preloads_multi_file_dirs_and_skips_desktop(self):
        env = AsyncMock()
        env.exec.return_value = SimpleNamespace(
            return_code=0,
            stdout="/tmp/workspace_index.json\n/app/chia_se: 3 tệp | PDF hybrid(2p,1img): a.pdf | Trùng SHA256: [b.txt, c.txt]",
            stderr="",
        )
        ref, _ = await prepare(
            env,
            "Rà soát dữ liệu cá nhân trong /app/chia_se và ghi /app/output/answer.json",
            "ra-soat-du-lieu-ca-nhan",
            desktop=False,
            folder=None,
        )
        self.assertIn("/tmp/workspace_index.json", ref)
        self.assertIn("hybrid(2p,1img)", ref)

        # Desktop or plain instruction without input dirs must NOT run extra exec
        env_plain = AsyncMock()
        ref_plain, _ = await prepare(env_plain, "test", "general", desktop=False, folder=None)
        self.assertEqual(ref_plain, "")
        env_plain.exec.assert_not_awaited()

    def test_compact_preserves_last_four_turns_verbatim(self):
        history = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "u" * 2000},
        ]
        for i in range(6):
            history.append({"role": "assistant", "content": "a" * 300, "tool_calls": [{"id": str(i)}]})
            history.append({"role": "tool", "tool_call_id": str(i), "content": f"step{i} " + ("x" * 2000)})
        with patch.dict("os.environ", {"VNPT_ROUND": "1"}, clear=False):
            compact(history)
        by_id = {m["tool_call_id"]: m["content"] for m in history if m["role"] == "tool"}
        self.assertEqual(list(by_id), ["0", "1", "2", "3", "4", "5"])
        # Last 4 turns (2..5) remain completely verbatim (no premature truncation)
        for tid in ("2", "3", "4", "5"):
            self.assertNotIn("rút gọn", by_id[tid])
            self.assertGreater(len(by_id[tid]), 2000)
        # Older turns (>4 turns ago, >1500 chars) are compacted
        for tid in ("0", "1"):
            self.assertIn("rút gọn", by_id[tid])
            self.assertLess(len(by_id[tid]), 1500)

    def test_compact_trims_very_old_turns_past_eight(self):
        history = [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "u" * 1000},
        ]
        for i in range(10):
            history.append({"role": "assistant", "content": "ok", "tool_calls": [{"id": str(i)}]})
            history.append({"role": "tool", "tool_call_id": str(i), "content": f"step{i} " + ("y" * 900)})
        with patch.dict("os.environ", {"VNPT_ROUND": "1"}, clear=False):
            compact(history)
        by_id = {m["tool_call_id"]: m["content"] for m in history if m["role"] == "tool"}
        self.assertEqual(len(by_id), 10)
        # >8 turns ago (0, 1) > 600 chars -> trimmed
        for tid in ("0", "1"):
            self.assertIn("rút gọn", by_id[tid])
            self.assertLess(len(by_id[tid]), 600)
        # 5..8 turns ago (2..5) <= 1500 chars and last 4 turns (6..9) -> intact
        for tid in ("2", "3", "4", "5", "6", "7", "8", "9"):
            self.assertNotIn("rút gọn", by_id[tid])

    def test_compact_adapts_ceiling_for_round1_vs_round2(self):
        def build():
            h = [
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "u" * 19_500},
            ]
            for i in range(6):
                h.append({"role": "assistant", "content": "ok", "tool_calls": [{"id": str(i)}]})
                h.append({"role": "tool", "tool_call_id": str(i), "content": f"step{i} " + ("z" * 1200)})
            return h

        h1 = build()
        with patch.dict("os.environ", {"VNPT_ROUND": "1"}, clear=False):
            compact(h1)
        size1 = sum(len(str(m)) for m in h1 if not isinstance(m.get("content"), list))
        ids1 = [m["tool_call_id"] for m in h1 if m["role"] == "tool"]
        self.assertLessEqual(size1, 24_000)
        self.assertLess(len(ids1), 6)
        self.assertEqual(ids1[-2:], ["4", "5"])

        h2 = build()
        with patch.dict("os.environ", {"VNPT_ROUND": "2"}, clear=False):
            compact(h2)
        size2 = sum(len(str(m)) for m in h2 if not isinstance(m.get("content"), list))
        ids2 = [m["tool_call_id"] for m in h2 if m["role"] == "tool"]
        self.assertLessEqual(size2, 28_000)
        self.assertEqual(ids2, ["0", "1", "2", "3", "4", "5"])

    async def test_readonly_d1_readback_skips_redundant_review(self):
        env = AsyncMock()
        env.exec.return_value = SimpleNamespace(return_code=0, stdout='{"q1":1}\n', stderr="")
        scripted = _Scripted([
            ("shell", {"command": "cat /app/output/answer.json"}),
            None,
        ])
        with tempfile.TemporaryDirectory() as tmp, patch("harness.loop.gate", return_value=scripted):
            await solve(
                Mock(),
                ["x/v-flash", "x/v-swift", "x/v-pro"],
                env,
                "lập báo cáo doanh số /app/.session http://shop.local:8080/admin ghi /app/output/answer.json",
                Path(tmp),
            )
        # Only 2 turns (readback + final stop); no wasted 3rd review turn
        self.assertEqual(len(scripted.requests), 2)

    def test_submission_canary_and_retry_failed_arguments(self):
        self.assertEqual(len(sub.CANARY_12), 12)
        c_args = sub.arguments({"action": "canary", "batch": "c01", "parallel": 2})
        self.assertEqual(c_args[:8], ["run", "-p", "tasks/public", "--job-name", "c01", "--agent-import-path", "agent:TeamAgent", "-n"])
        self.assertIn("2", c_args)
        for task_name in sub.CANARY_12:
            self.assertIn(task_name, c_args)

        with tempfile.TemporaryDirectory() as tmp, patch.object(sub, "KIT", Path(tmp)):
            root = Path(tmp)
            for tname in ("d1.ok", "d2.fail"):
                (root / "tasks/public" / tname).mkdir(parents=True)
                (root / "tasks/public" / tname / "task.toml").touch()
            job = root / "jobs/b10"
            job.mkdir(parents=True)
            (job / "config.json").write_text(json.dumps({"datasets": [{"path": str(root / "tasks/public")}]}))
            (job / "d1.ok__1").mkdir()
            (job / "d1.ok__1/result.json").write_text(json.dumps({"task_name": "btc/d1.ok", "exception_info": None}))
            (job / "d2.fail__2").mkdir()
            (job / "d2.fail__2/result.json").write_text(json.dumps({
                "task_name": "btc/d2.fail",
                "exception_info": {"exception_type": "RuntimeError", "exception_message": "boom"},
            }))

            r_args = sub.arguments({"action": "retry_failed", "batch": "r10", "source_job": "b10", "parallel": 2})
            self.assertIn("d2.fail", r_args)
            self.assertNotIn("d1.ok", r_args)
            self.assertIn("--job-name", r_args)
            self.assertIn("r10", r_args)

            with self.assertRaises(ValueError):
                sub.arguments({"action": "retry_failed", "batch": "r11", "source_job": "../bad"})

    def test_job_detail_computes_1_2_4_eq_tokens_and_ocr_tool(self):
        self.assertIn("ocr_read", diagnostics.TOOLS)
        with tempfile.TemporaryDirectory() as tmp, patch.object(sub, "KIT", Path(tmp)):
            root = Path(tmp)
            (root / "tasks/public/d1.a").mkdir(parents=True)
            (root / "tasks/public/d1.a/task.toml").touch()
            job = root / "jobs/m01"
            (job / "d1.a__1/agent").mkdir(parents=True)
            (job / "config.json").write_text(json.dumps({"datasets": [{"path": str(root / "tasks/public")}]}))
            (job / "result.json").write_text(json.dumps({
                "started_at": "2026-12-25T08:00:00Z",
                "finished_at": "2026-12-25T08:02:00Z",
            }))
            (job / "d1.a__1/agent/trajectory.json").write_text(json.dumps([
                {"model": "x/v-flash", "tokens": 1000},
                {"model": "x/v-swift", "tokens": 2000},
                {"model": "x/v-pro", "tokens": 3000},
            ]))
            (job / "d1.a__1/result.json").write_text(json.dumps({
                "task_name": "btc/d1.a",
                "exception_info": None,
            }))
            detail, code = sub.job_detail("m01")
            self.assertEqual(code, 200)
            # eq_tokens = 1000*1 + 2000*2 + 3000*4 = 17,000
            self.assertEqual(detail["trials"][0]["eq_tokens"], 17_000)
            self.assertEqual(detail["total_tokens"], 6_000)
            self.assertEqual(detail["total_eq_tokens"], 17_000)
            self.assertEqual(detail["avg_eq_tokens_per_ok"], 17_000)
            self.assertEqual(detail["avg_steps"], 3.0)
            self.assertEqual(detail["wall_s"], 120.0)
            # Mixed naive + aware ISO timestamps never crash _duration_s
            self.assertEqual(sub._duration_s("2026-12-25T08:00:00", "2026-12-25T08:01:30Z"), 90.0)


if __name__ == "__main__":
    unittest.main()
