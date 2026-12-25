import unittest
from unittest.mock import AsyncMock, patch
import httpx
from openai import RateLimitError, APITimeoutError

from harness.pacing import Gate
from harness.policy import classify, choose, outputs
from harness.prompts import guidance
from harness.loop import compact
from harness.tools.verify import verify
from harness.tools.vision import view_image
from lab.catalog import catalog


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    def test_all_instructions(self):
        for task in catalog().values():
            domain, family = classify(task.instruction)
            self.assertEqual([domain, family], task.name.split(".")[:2])
            self.assertTrue(guidance(domain, family).strip())
        self.assertEqual(classify("unknown"), ("general", ""))

    def test_router(self):
        names = ["a/v-swift", "a/v-pro", "a/v-flash"]
        self.assertEqual(choose(names, "d2", 1), names[2])
        self.assertEqual(choose(names, "d3", 1), names[0])
        self.assertEqual(choose(names, "d2", 1, failed=True), names[1])
        self.assertEqual(choose(names, "d2", 1, visual=True), names[0])
        self.assertEqual(choose(names[:1], "d6", 0), names[0])

    def test_compaction(self):
        history = [dict(role="system"), dict(role="user")]
        for i in range(24):
            history.extend([dict(role="assistant", content="b"*3000),
                            dict(role="tool", content="a"*3000)])
        compact(history)
        self.assertEqual(history[2]["role"], "assistant")
        self.assertLess(len(history), 50)
        self.assertEqual(history[-1]["content"], "a"*3000)

    @patch("harness.pacing.asyncio.sleep", new_callable=AsyncMock)
    async def test_cooldown(self, pause):
        response = httpx.Response(429, request=httpx.Request("POST", "https://example.org"),
                                  headers={"Retry-After": "15"})
        exc = RateLimitError("limit", response=response, body=None)
        events = []
        create = AsyncMock(side_effect=[exc, 42])
        self.assertEqual(await Gate().request(create, events), 42)
        self.assertGreaterEqual(events[0]["delay"], 15)
        self.assertGreater(pause.await_args.args[0], 14)
        with self.assertRaises(RateLimitError):
            await Gate().request(AsyncMock(side_effect=exc), [])

    @patch("harness.pacing.asyncio.sleep", new_callable=AsyncMock)
    async def test_timeout(self, pause):
        exc = APITimeoutError(request=httpx.Request("POST", "https://example.org"))
        create = AsyncMock(side_effect=[exc, exc, exc, 42])
        self.assertEqual(await Gate(max_net_retries=4).request(create, []), 42)
        self.assertEqual(create.await_count, 4)
        # Default survives 7 consecutive timeouts (2-3 min gateway blip)
        create8 = AsyncMock(side_effect=[exc] * 7 + [77])
        self.assertEqual(await Gate().request(create8, []), 77)
        self.assertEqual(create8.await_count, 8)
        # Also retry mid-stream httpx.ReadTimeout
        rt = httpx.ReadTimeout("stream stalled")
        self.assertEqual(await Gate().request(AsyncMock(side_effect=[rt, 99]), []), 99)
        with self.assertRaises(APITimeoutError):
            await Gate().request(AsyncMock(side_effect=exc), [])

    async def test_edf_priority_order(self):
        import asyncio
        g = Gate(slots=4, rpm=19, tpm=195_000)
        g.spacing = 0
        order = []
        await g.lock.acquire((0, 0.0))
        async def worker(name, prio):
            await g.lock.acquire(prio)
            order.append(name)
            g.lock.release()
        # Two normal-tier tasks preserve strict FIFO (no starvation), while urgent tier jumps ahead
        t_norm1 = asyncio.create_task(worker("norm1", (1, 10.0)))
        t_norm2 = asyncio.create_task(worker("norm2", (1, 11.0)))
        t_urg = asyncio.create_task(worker("urgent", (0, 12.0)))
        await asyncio.sleep(0.01)
        g.lock.release()
        await asyncio.gather(t_norm1, t_norm2, t_urg)
        self.assertEqual(order, ["urgent", "norm1", "norm2"])

    @patch("harness.pacing.asyncio.sleep", new_callable=AsyncMock)
    async def test_rpm_tpm_window_pacing(self, pause):
        from types import SimpleNamespace
        from harness.pacing import _estimate_tokens
        # Image URL base64 must NOT explode token estimate
        est = _estimate_tokens({"messages": [{"role": "user", "content": [
            {"type": "text", "text": "hello"},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * 200_000}},
        ]}]})
        self.assertLess(est, 5000)
        # Rolling RPM/TPM gate stays bounded, updates completion timestamp, and does NOT double-throttle spacing
        g = Gate(slots=4, rpm=19, tpm=194_000)
        resp = SimpleNamespace(usage=SimpleNamespace(total_tokens=15_000))
        out = await g.request(AsyncMock(return_value=resp), [], messages=[{"role": "user", "content": "hi"}])
        self.assertIs(out, resp)
        self.assertEqual(g.tok_log[-1][1], 15_000)
        # Smooth uniform pacing (~3.03s at 19 RPM) must NOT inflate to 4.8s+ on a single 15k-token response
        self.assertLessEqual(g.spacing, 3.2)

    async def test_image(self):
        env = AsyncMock()
        env.exec.return_value.return_code = 0
        env.exec.return_value.stdout = "YQ=="
        result = await view_image(env, "/tmp/test.png")
        self.assertTrue(result[0]["image_url"]["url"].endswith("YQ=="))

    async def test_outputs(self):
        text = "Ghi /app/output/x.csv và /app/output/answer.json."
        self.assertEqual(outputs(text), ["/app/output/answer.json", "/app/output/x.csv"])
        env = AsyncMock()
        env.exec.return_value.return_code = 1
        env.exec.return_value.stderr = "missing"
        self.assertEqual(await verify(env, outputs(text)), "missing")

    async def test_explicit_policy_only(self):
        from harness.tools.documents import rules
        env = AsyncMock()
        env.exec.return_value.stdout = "Policy A"
        self.assertIn("Policy A", await rules(env, "Đọc /app/files/quy_che_ban.pdf"))
        self.assertIn("pdftotext", env.exec.call_args.kwargs["command"])
        self.assertEqual(await rules(env, "/app/files/../.session"), "")
        self.assertEqual(env.exec.await_count, 1)

    async def test_legacy_fallback(self):
        from harness.tools.legacy import candidates
        env = AsyncMock()
        env.exec.return_value.return_code = 1
        self.assertEqual(await candidates(env), "")
        env.exec.return_value.return_code = 0
        env.exec.return_value.stdout = "/tmp/decoded-x\nfile.csv TCVN3 134 0"
        self.assertIn("/tmp/decoded-x", await candidates(env))
