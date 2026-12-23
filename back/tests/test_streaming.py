import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock
from types import SimpleNamespace

from openai.types.chat import ChatCompletionChunk

from harness.streaming import collect
from harness.loop import solve
from harness.progress import Progress, signature
from lab.submission import _trial_summary


def chunk(delta=None, finish=None):
    return ChatCompletionChunk(id="run", created=1, model="v-swift", object="chat.completion.chunk",
        choices=[] if delta is None else [dict(index=0,delta=delta,finish_reason=finish)],
        usage=dict(prompt_tokens=4,completion_tokens=6,total_tokens=10) if delta is None else None)


class Stream:
    def __init__(self, *items):
        self.items=items

    async def __aenter__(self):
        return self

    async def __aexit__(self,*args):
        self.closed=True

    async def __aiter__(self):
        for item in self.items:
            yield item


def image(key):
    return [{"type":"image_url","_frame":key}]


class StreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_sdk_sse(self):
        import httpx
        from openai import AsyncOpenAI
        def handler(req):
            self.assertTrue(json.loads(req.content)["stream"])
            events = [chunk(dict(content="xin")),chunk(dict(content=" chào"),"stop"),chunk()]
            body = "".join("data: "+e.model_dump_json()+"\n\n" for e in events)+"data: [DONE]\n\n"
            return httpx.Response(200,headers={"content-type":"text/event-stream"},content=body)
        async with AsyncOpenAI(api_key="offline",base_url="http://mock.local",
                               http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler))) as client:
            result = await collect(client.chat.completions.create,Mock(),model="v-swift",
                messages=[dict(role="user",content="hi")],stream=True,stream_options={"include_usage":True})
        self.assertEqual(result.choices[0].message.content,"xin chào")
        self.assertEqual(result.usage.total_tokens,10)

    async def test_full_stream(self):
        calls=Stream(chunk(dict(role="assistant",tool_calls=[dict(index=0,id="t",type="function",
                     function=dict(name="shell",arguments='{"command":'))])),
                     chunk(dict(tool_calls=[dict(index=0,function=dict(arguments='"pwd"}'))])),
                     chunk({},"tool_calls"),chunk())
        client=Mock()
        create=client.chat.completions.create=AsyncMock(return_value=calls)
        env=AsyncMock()
        env.exec.return_value=SimpleNamespace(return_code=0,stdout="ok",stderr="")
        with tempfile.TemporaryDirectory() as tmp:
            await solve(client,"v-swift",env,"Ghi /app/output/answer.json",Path(tmp),limit=1)
            self.assertFalse((Path(tmp)/"live.json").exists())
            step=json.loads((Path(tmp)/"trajectory.json").read_text())[0]
        self.assertTrue(create.call_args.kwargs["stream"])
        self.assertEqual(step["tokens"],10)
        self.assertEqual(env.exec.await_args_list[0].kwargs["command"],"pwd")
        self.assertTrue(calls.closed)

    async def test_text_and_partial(self):
        result=await collect(AsyncMock(return_value=Stream(chunk(dict(content="x")),chunk(dict(content="y"),"stop"))),Mock())
        self.assertEqual(result.choices[0].message.content,"xy")
        with self.assertRaises(ConnectionError):
            await collect(AsyncMock(return_value=Stream(chunk(dict(content="x")))),Mock())

    def test_same_button_on_new_page(self):
        key=signature("gui_act",{"actions":[{"type":"click","x":1,"y":2}]})
        p=Progress(image("page1"))
        self.assertFalse(p.observe(key,image("page2"),True))
        self.assertFalse(p.blocked(key))
        self.assertTrue(p.observe(key,image("page2"),True))
        self.assertTrue(p.blocked(key))
        p.observe(signature("screen",{}),image("page3"),True)
        self.assertFalse(p.blocked(key))

    def test_cycle(self):
        p=Progress(None)
        a=signature("shell",{"command":"pwd"})
        b=signature("shell",{"command":"ls"})
        for k in (a,b,a,b):
            p.observe(k,"exit=0",True)
        self.assertTrue(p.blocked(signature("shell",{"note":"different","command":"pwd"})))

    def test_live_no_content(self):
        import time
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"agent").mkdir()
            (root/"agent/live.json").write_text(json.dumps(dict(model="v-pro",step=1,chars=5,
                  updated=time.time(),chunks=3,content="secret")))
            live=_trial_summary(root)["live"]
            self.assertEqual(live["chunks"],3)
            self.assertNotIn("secret",str(live))
