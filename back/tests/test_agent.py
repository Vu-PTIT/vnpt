import inspect
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from openai.types.chat import ChatCompletion
from agent import TeamAgent
from harness.loop import solve
from harness.tools import dispatch


def reply(number, calls=None):
    return ChatCompletion(id=str(number), created=0, model="fake", object="chat.completion",
                          choices=[dict(index=0, finish_reason="tool_calls" if calls else "stop",
                                        message=dict(role="assistant", content="ok", tool_calls=calls))])


class AgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_loop(self):
        from harness.gateway import connect
        async with connect("http://mock.local", "k", retries=0) as real_client:
            self.assertEqual(real_client.timeout.read, 25.0)
        self.assertFalse(inspect.isabstract(TeamAgent))
        client = Mock()
        tool = dict(id="one", type="function", function=dict(name="shell", arguments='{"command":"pwd"}'))
        create = AsyncMock(side_effect=[reply(1, [tool]), reply(2)])
        client.chat.completions.create = create
        env = AsyncMock()
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="/app", stderr="")
        with TemporaryDirectory() as tmp:
            await solve(client, "fake", env, "test", Path(tmp))
            log = json.loads((Path(tmp) / "trajectory.json").read_text(encoding="utf8"))
        self.assertEqual([s["id"] for s in log], ["1", "2"])
        env.exec.assert_awaited_once_with(command="pwd", timeout_sec=45)
        self.assertEqual(create.call_args.kwargs["messages"][-1]["tool_call_id"], "one")

    async def test_invalid_tool(self):
        env = AsyncMock()
        call = SimpleNamespace(function=SimpleNamespace(name="shell", arguments="{"))
        self.assertIn("không hợp lệ", await dispatch(env, call))
        env.exec.assert_not_called()

    async def test_reject_ambiguous_turn_without_partial_execution(self):
        from unittest.mock import patch
        from harness.pacing import Gate
        client = Mock()
        env = AsyncMock()
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="/app", stderr="")
        def call(key, arguments):
            return dict(id=key, type="function", function=dict(name="shell", arguments=arguments))
        first = call("a", '{"command":"echo first"}')
        second = call("b", '{"command":"echo second"}')
        client.chat.completions.create = AsyncMock(side_effect=[
            reply(1,[first, second]), reply(2,[call("bad", "{")]),
            reply(3,[call("ok",'{"command":"pwd"}')]), reply(4)
        ])
        limiter = Gate()
        limiter.spacing = 0
        with TemporaryDirectory() as tmp, patch("harness.loop.gate",return_value=limiter):
            await solve(client,"fake",env,"test",Path(tmp))
            log = json.loads((Path(tmp)/"trajectory.json").read_text("utf8"))
        self.assertEqual([s["verification"] for s in log[:2]],["invalid_tool_call"]*2)
        env.exec.assert_awaited_once_with(command="pwd", timeout_sec=45)


    async def test_step_limit_with_checked_artifact(self):
        client = Mock()
        tool = dict(id="one", type="function", function=dict(name="shell", arguments='{"command":"pwd"}'))
        client.chat.completions.create = AsyncMock(return_value=reply(1,[tool]))
        env = AsyncMock()
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="/app", stderr="")
        with TemporaryDirectory() as tmp:
            await solve(client, "fake", env, "Ghi /app/output/answer.json", Path(tmp), limit=1)
            self.assertEqual(env.exec.await_count, 2)
            self.assertTrue(json.loads((Path(tmp) / "termination.json").read_text())["files_valid"])

    async def test_redact_container_session(self):
        from harness.tools import shell
        env = AsyncMock()
        await shell(env, "cat /app/.session")
        env.exec.assert_not_called()
        env.exec.return_value = SimpleNamespace(return_code=0, stdout="session=sample123", stderr="")
        self.assertNotIn("sample123", await shell(env, "echo test"))
