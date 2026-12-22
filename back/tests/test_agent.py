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

