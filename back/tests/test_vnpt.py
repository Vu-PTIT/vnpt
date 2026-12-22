import json
import unittest
from unittest.mock import patch, AsyncMock

from lab.api import invoke
from lab.catalog import catalog
from lab.tasks import adapter, evaluate, prompt
from lab.vnpt import call


class VnptTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tasks = catalog()

    def test_all_families(self):
        for task in self.tasks.values():
            if not adapter(task):
                self.assertEqual(prompt(task)[1], task.instruction)
        self.assertEqual(sum(bool(adapter(t)) for t in self.tasks.values()), 2)

    def test_reject_untrusted_input(self):
        for params in [{"task": None, "model": "external"},
                       {"task": "../../", "model": "v-pro"},
                       {"task": None, "model": "v-pro", "url": "example.com"}]:
            self.assertEqual(invoke(params, self.tasks)[1], 400)

    def test_eval(self):
        task = self.tasks["d4.tong-tien-hoa-don.s0008"]
        self.assertIn("error", evaluate(task, "bad"))
        result = evaluate(task, json.dumps({"other": 1}))
        self.assertEqual(len(result["wrong"]), 3)
        self.assertEqual(result["extra"], ["other"])

    @patch("lab.vnpt.read_key", return_value="test-secret")
    @patch("lab.vnpt.connect")
    async def test_sample(self, connect, _):
        client = connect.return_value.__aenter__.return_value
        create = client.chat.completions.create = AsyncMock()
        response = create.return_value
        response.id = "response"
        response.usage.total_tokens = 100
        choice = unittest.mock.Mock(finish_reason="stop")
        choice.message.content = '{"D5":"test-secret"}'
        response.choices = [choice]
        result = await call("v-swift", self.tasks["d2.tra-nhieu-ma.s0004"])
        self.assertNotIn("test-secret", json.dumps(result))
        self.assertEqual(result["kind"], "sample")
        self.assertEqual(result["evaluation"]["total"], 7)
        self.assertIn("D11", create.call_args.kwargs["messages"][1]["content"])

