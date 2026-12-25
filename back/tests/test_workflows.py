"""End-to-end orchestration tests with a scripted in-memory gateway."""
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
from openai.types.chat import ChatCompletion

from harness.budget import Budget
from harness.loop import solve
from harness.tools.verify import CHECK
from lab.catalog import catalog


class Scripted:
    def __init__(self, plan):
        self.plan=iter(plan)
        self.requests=[]

    async def request(self, create, events, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        number=len(self.requests)
        step=next(self.plan)
        if isinstance(step,Exception):
            raise step
        message=dict(role="assistant",content="ok" if "tools" in kwargs else "KHỚP")
        if step:
            name,args=step
            message["tool_calls"]=[dict(type="function",id=str(number),function=dict(name=name,arguments=json.dumps(args)))]
        return ChatCompletion(id=str(number),created=0,model=kwargs["model"],object="chat.completion",
                              choices=[dict(index=0,finish_reason="tool_calls" if step else "stop",message=message)])


def result(text="",code=0):
    return SimpleNamespace(return_code=code,stdout=text,stderr="")


class WorkflowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.env=AsyncMock()
        self.env.exec.return_value=result()
        self.models=["x/v-swift","x/v-flash","x/v-pro"]

    async def run_plan(self,plan,task,**kwargs):
        self.agent=Scripted(plan)
        with patch("harness.loop.gate",return_value=self.agent):
            await solve(Mock(),self.models,self.env,task,self.folder,**kwargs)
        return json.loads((self.folder/"trajectory.json").read_text(encoding="utf8"))

    async def test_gui_snapshot_in_one_step(self):
        self.env.exec.side_effect=[result("YQ=="),result(),result("Yg==")]
        trace=await self.run_plan([("gui_step",{"command":"echo click","note":"tên mặt hàng"}),None],
                                  "mặt hàng nhận thiếu DISPLAY=:99")
        self.assertEqual(self.env.exec.await_count,3)
        self.assertEqual(trace[-1]["verification"],"visual_review")
        self.assertEqual(trace[0]["tools"][0]["outcome"],"image")
        messages=self.agent.requests[-1]["messages"]
        self.assertIn("tên mặt hàng",messages[1]["content"])
        self.assertEqual(messages[-1]["content"][-1]["type"],"image_url")
        self.assertNotIn("Yg==",str(trace))

    async def test_gui_capture_repair(self):
        self.env.exec.side_effect=[result("YQ=="),result(),result("Yg==")]
        plan=[("shell",{"command":"echo click"}),None,("screen",{"capture":True}),None]
        trace=await self.run_plan(plan,"mặt hàng nhận thiếu DISPLAY=:99")
        self.assertEqual(trace[1]["verification"],"screen_required")
        self.assertEqual([s["function"]["name"] for s in self.agent.requests[2]["tools"]],["screen"])
        self.assertEqual(self.env.exec.await_count,3)

    async def test_fill_requires_save(self):
        self.env.exec.side_effect=[result("YQ=="),result(),result("Yg=="),result(),result("Yw==")]
        plan=[("x11_fill",{"x":100,"y":100,"values":["1","2","3"]}),None,
              ("gui_step",{"command":"echo save"}),None]
        trace=await self.run_plan(plan,"tỷ suất lợi nhuận DISPLAY=:99")
        self.assertEqual(trace[1]["verification"],"screen_required")
        self.assertEqual(trace[3]["verification"],"visual_review")
        self.assertEqual(self.env.exec.await_count,5)

    async def test_review_once(self):
        trace=await self.run_plan([("shell",{"command":"echo file"}),None,None],
                                  "bảng điểm /app/output/answer.json")
        self.assertEqual([x["model"] for x in trace],["x/v-flash","x/v-flash","x/v-pro"])
        self.assertEqual(trace[-1]["phase"],"review")
        self.assertEqual(self.agent.requests[-1]["reasoning_effort"],"low")
        self.assertEqual(sum("reasoning_effort" in r for r in self.agent.requests),1)

    async def test_stop_after_local_readback(self):
        trace=await self.run_plan([("shell",{"command":"cat /app/output/answer.json"}),None],
                                  "bảng điểm /app/output/answer.json")
        self.assertEqual(len(trace),2)
        self.assertEqual(trace[-1]["verification"],"structure_ok")

    async def test_payment_readback_requests_conclusion(self):
        trace=await self.run_plan([("shell",{"command":"cat /app/output/ket_qua.csv"}),None],
                                  "de_nghi_tt.xlsx /app/output/ket_qua.csv")
        self.assertEqual(trace[-1]["verification"],"structure_ok")
        self.assertNotIn("tools",self.agent.requests[-1])
        self.assertNotIn("reasoning_effort",self.agent.requests[0])
        self.assertEqual(self.agent.requests[-1].get("reasoning_effort"),"low")
        self.assertEqual(self.agent.requests[-1]["max_tokens"],8192)

    async def test_decide_reopens_on_sua_and_accepts_python_readback(self):
        class CustomScripted(Scripted):
            async def request(self, create, events, **kwargs):
                self.requests.append(copy.deepcopy(kwargs))
                number = len(self.requests)
                step = next(self.plan)
                if isinstance(step, str):
                    message = dict(role="assistant", content=step)
                    return ChatCompletion(id=str(number), created=0, model=kwargs["model"], object="chat.completion",
                                          choices=[dict(index=0, finish_reason="stop", message=message)])
                message = dict(role="assistant", content="ok")
                if step:
                    name, args = step
                    message["tool_calls"] = [dict(type="function", id=str(number),
                                                  function=dict(name=name, arguments=json.dumps(args)))]
                return ChatCompletion(id=str(number), created=0, model=kwargs["model"], object="chat.completion",
                                      choices=[dict(index=0, finish_reason="tool_calls" if step else "stop", message=message)])

        self.env.exec.return_value = result("DN01,DUYET,100,DUYET_DU\n")
        plan = [
            ("shell", {"command": "python3 -c \"print(open('/app/output/ket_qua.csv').read())\""}),
            "SỬA: DN04 sai mức phạt 15%",
            ("shell", {"command": "python3 -c \"open('/app/output/ket_qua.csv','w').write('ok')\""}),
            ("shell", {"command": "cat /app/output/ket_qua.csv"}),
            "Kết luận: KHỚP — 8 duyệt, 4 từ chối",
        ]
        self.agent = CustomScripted(plan)
        with patch("harness.loop.gate", return_value=self.agent):
            await solve(Mock(), self.models, self.env, "de_nghi_tt.xlsx /app/output/ket_qua.csv", self.folder)
        trace = json.loads((self.folder / "trajectory.json").read_text(encoding="utf8"))
        # Step 1 was tool-free decide -> SỬA -> Step 2 reopened tools with assistant diagnosis preserved
        self.assertNotIn("tools", self.agent.requests[1])
        self.assertIn("tools", self.agent.requests[2])
        self.assertIn("DN04 sai mức phạt", str(self.agent.requests[2]["messages"]))
        # Step 2 wrote file -> Step 3 did NOT trigger decide prematurely
        self.assertIn("tools", self.agent.requests[3])
        # Step 3 cat read-back -> Step 4 triggered decide -> Kết luận: KHỚP accepted!
        self.assertNotIn("tools", self.agent.requests[4])
        self.assertEqual(trace[-1]["verification"], "structure_ok")
        self.assertEqual(len(trace), 5)

    async def test_non_desktop_scan_routes_to_swift(self):
        self.env.exec.side_effect = [
            result("PAGES:0\n/9j/AAAA"),
            result("PAGES:0\n/9j/BBBB"),
            result("ok"),
            result(""),
            result(""),
        ]
        plan = [
            ("scan_pages", {"pages": [{"path": "/app/chia_se/a.pdf", "page": 1}]}),
            ("scan_pages", {"pages": [{"path": "/app/chia_se/b.pdf", "page": 1}]}),
            ("shell", {"command": "cat /app/output/answer.json"}),
            None,
        ]
        trace = await self.run_plan(plan, "dữ liệu cá nhân /app/output/answer.json")
        self.assertEqual(trace[0]["model"], "x/v-pro")
        self.assertEqual(trace[1]["model"], "x/v-swift")
        self.assertEqual(trace[2]["model"], "x/v-swift")
        self.assertEqual(trace[3]["model"], "x/v-pro")

    async def test_round2_model_order_still_selects_pro_for_d1_step0(self):
        self.models = ["vnptai-hackathon-2026/v-flash", "vnptai-hackathon-2026/v-swift", "vnptai-hackathon-2026/v-pro"]
        trace = await self.run_plan([("shell", {"command": "echo check"}), None, None],
                                    "kiểm kê hàng hóa /app/output/answer.json")
        self.assertEqual(trace[0]["model"], "vnptai-hackathon-2026/v-pro")
        self.assertEqual(trace[1]["model"], "vnptai-hackathon-2026/v-swift")
        self.assertEqual(trace[2]["model"], "vnptai-hackathon-2026/v-pro")

    async def test_shell_calculation_does_not_save_gui_form(self):
        self.env.exec.return_value=result("YQ==")
        trace=await self.run_plan([("x11_fill",{"x":3,"y":4,"values":["8.25"]}),
                                   ("shell",{"command":"echo check"}),None,
                                   ("gui_step",{"command":"echo save"}),None],
                                  "tỷ suất lợi nhuận DISPLAY=:99")
        self.assertNotEqual(trace[2]["verification"], "visual_review")
        self.assertEqual(trace[-1]["verification"], "visual_review")

    def test_estimate_after_throttling(self):
        steps=[{"elapsed_s":n} for n in (200,235,270,305,340)]
        self.assertLess(Budget().estimate(340,14,steps)[1],Budget().estimate(340,14)[1])

    def test_extra_mail_window_requires_recent_progress(self):
        b=Budget(limit=44, adaptive=True, max_extensions=3, extensions=2)
        steps=[dict(tools=[dict(name="shell",outcome="ok")],
                    message={"tool_calls":[{"function":{"arguments":json.dumps({"command":f"cat p{i}"})}}]})
               for i in range(38)]
        self.assertFalse(b.extend(240,steps))
        steps[-1]["message"]["tool_calls"][0]["function"]["arguments"] = json.dumps({"command":"post_once(...)"})
        self.assertFalse(b.extend(400,steps))
        self.assertTrue(b.extend(240,steps))
        self.assertEqual(b.limit,52)

    async def test_timeout_preserves_checked_output(self):
        trace=await self.run_plan([("shell",{"command":"echo file"}),TimeoutError()],
                                  "/app/output/answer.json")
        self.assertEqual(len(trace),1)
        self.assertEqual(json.loads((self.folder/"termination.json").read_text())["reason"],"time_limit")

    async def test_timeout_without_output_is_error(self):
        self.env.exec.side_effect=[result(),result("missing",1)]
        with self.assertRaises(TimeoutError):
            await self.run_plan([("shell",{"command":"echo x"}),TimeoutError()],"/app/output/answer.json")
        self.assertFalse((self.folder/"termination.json").exists())

    async def test_initial_evidence(self):
        self.env.exec.side_effect=[result(json.dumps({"names":["A.jpg"],"frames":["/9g="]})),result(),result()]
        await self.run_plan([("shell",{"command":"echo csv"}),None],
                            "phiếu thu /app/files/phieu_thu/ /app/output/phieu_thu.csv",limit=2)
        self.assertIn("image_url",str(self.agent.requests[0]["messages"]))
        self.assertEqual(self.env.exec.await_count,3)

    def test_extend_only_if_progress(self):
        active=[dict(tools=[dict(name="gui_step",outcome="image")],
                     message={"tool_calls":[{"function":{"arguments":str(i)}}]}) for i in range(22)]
        self.assertFalse(Budget().extend(200,active))
        b=Budget(adaptive=True)
        self.assertFalse(b.extend(490,active))
        self.assertFalse(b.extend(220,active[:1]*22))
        self.assertTrue(b.extend(400,active))
        self.assertEqual(b.limit,36)
        self.assertFalse(b.extend(240,active))
        self.assertLessEqual(b.estimate(500,25)[1],3)
        # Second extension & view_image progress
        b2=Budget(adaptive=True,max_extensions=2)
        imgs=[dict(tools=[dict(name="view_image",outcome="image")],
                   message={"tool_calls":[{"function":{"arguments":f'{{"path":"/tmp/p{i}.png"}}'}}]}) for i in range(22)]
        self.assertTrue(b2.extend(420,imgs))
        self.assertEqual(b2.limit,36)
        self.assertTrue(b2.extend(495,imgs + imgs[:8]))
        self.assertEqual(b2.limit,44)
        self.assertFalse(b2.extend(495,imgs + imgs[:16]))

    async def test_all_instructions_initial_turn(self):
        # Simulate only initial routing, tool availability, and stop conditions.
        # Passing these checks does not imply any answer has been solved.
        for task in catalog().values():
            with self.subTest(name=task.name):
                text=task.instruction
                desktop="DISPLAY=:99" in text or "gui.local" in text
                self.env.exec.return_value=result()
                if "gui.local" in text:
                    self.env.exec.return_value=result("YQ==")
                    plan=[("screen",{"capture":True}),None]
                elif desktop:
                    self.env.exec.return_value=result("YQ==")
                    plan=[("gui_step",{"command":"echo preview"}),None]
                else:
                    plan=[("shell",{"command":"echo preview"}),None]
                with patch("harness.tools.asyncio.sleep",new_callable=AsyncMock):
                    trace=await self.run_plan(plan,text,limit=2)
                names={tool["function"]["name"] for tool in self.agent.requests[0]["tools"]}
                self.assertEqual("gui_step" in names,desktop and "gui.local" not in text)
                self.assertEqual("gui_act" in names,desktop)
                self.assertEqual("web_forms" in names,"/app/.session" in text)
                self.assertEqual("x11_fill" in names,desktop and task.name.startswith("d4."))
                self.assertEqual(trace[0]["family"],task.name.split(".")[1])

    def test_all_desktop_detection(self):
        from harness.policy import outputs, classify
        for t in catalog().values():
            text=t.instruction
            if "DISPLAY=:99" in text or "gui.local" in text:
                self.assertEqual(classify(text)[0]=="d4",not outputs(text))

    def test_verify_command_size(self):
        self.assertLess(len(CHECK),30000)

    async def test_gui_act_and_meta_grid(self):
        from harness.tools.gui import DRIVER, gui_act, validate_actions
        cleaned, mark = validate_actions([{"type":"click","x":120,"y":340},{"type":"type","text":"Xin chào"}])
        self.assertEqual(mark, (120, 340))
        self.assertEqual(len(cleaned), 2)
        # Auto-expand type(x,y) into click + type, multi-key list, scroll default coords
        expanded, mark2 = validate_actions([
            {"type":"type","x":400,"y":500,"text":"VUOT_HAN_MUC"},
            {"type":"key","keys":["ctrl","l"]},
            {"type":"scroll","dy":300},
            {"type":"screenshot"},
        ])
        self.assertEqual(len(expanded), 4)
        # v-pro quirks: stringified actions JSON + x=[x,y] pair + y=0 + bbox lists + squashed keys + click+key + left_click
        str_exp, str_mark = validate_actions(json.dumps([
            {"type":"triple_click","x":[78,303],"y":0},
            {"type":"left_click","x":[48,50],"y":[308,372]},
            {"type":"click","x":833,"y":[334,458],"key":"Down"},
            {"type":"key","key":"ctrlminus"},
            {"type":"key","keys":"ctrl+Home"},
            {"type":"key","key":"XF86Back"},
        ]))
        self.assertEqual(str_exp, [
            {"type":"triple_click","x":78,"y":303},
            {"type":"click","x":49,"y":340},
            {"type":"click","x":833,"y":396},
            {"type":"key","key":"Down"},
            {"type":"key","key":"ctrl+minus"},
            {"type":"key","key":"ctrl+Home"},
            {"type":"key","key":"Alt+Left"},
        ])
        self.assertEqual(str_mark, (833, 396))
        with self.assertRaises(ValueError):
            validate_actions([{"type":"key","key":"ctrl+w"}])
        self.assertEqual(expanded[0], {"type":"click","x":400,"y":500})
        self.assertEqual(expanded[1], {"type":"type","text":"VUOT_HAN_MUC"})
        self.assertEqual(expanded[2], {"type":"key","key":"ctrl+l"})
        self.assertEqual(expanded[3], {"type":"scroll","x":640,"y":360,"dy":300})
        self.assertEqual(mark2, (640, 360))
        self.assertIn('"keys": [alt]', DRIVER)
        self.assertIn('"keys": [fk]', DRIVER)
        self.assertIn('lines = txt.split("\\n")', DRIVER)
        self.assertIn('"keys": [m, "a"]', DRIVER)
        self.assertIn('"alt_l"', DRIVER)
        # Real b011 v-pro quirks: malformed stringified JSON, __unparsed item, space-separated keys
        q1, _ = validate_actions('[{"type": "click", "x": [496, ], "y": [20]}]')
        self.assertEqual(q1, [{"type": "click", "x": 496, "y": 20}])
        q2, _ = validate_actions('[{"type": "click", "x": 151, y: 101}]')
        self.assertEqual(q2, [{"type": "click", "x": 151, "y": 101}])
        q3, _ = validate_actions('[{"type": "click", "x": [405, 414]}}]')
        self.assertEqual(q3, [{"type": "click", "x": 405, "y": 414}])
        q4, _ = validate_actions([{"__unparsed": ""}, {"type": "click", "x": 130, "y": 20},
                                  {"type": "key", "keys": "alt Left"}, {"type": "key", "key": "Alt_L+Left"}])
        self.assertEqual(q4, [{"type": "click", "x": 130, "y": 20},
                              {"type": "key", "key": "alt+Left"}, {"type": "key", "key": "Alt_L+Left"}])
        with self.assertRaises(ValueError):
            validate_actions([{"type":"click","x":1300,"y":10}])
        self.env.exec.side_effect=[result("1.click=ok"), result("META:1280x800\nYQ==")]
        out = await gui_act(self.env, [{"type":"click","x":120,"y":340}])
        self.assertIsInstance(out, list)
        self.assertIn("1280x800", out[1]["text"])
        self.assertIn("(120,340)", out[1]["text"])
        self.assertEqual(out[-1]["type"], "image_url")
        # Also verify gui_act clears unsaved_form / needs_screen in solve()
        self.env.exec.side_effect=[result("META:1280x800\nYQ=="), result("1.click=ok"), result("META:1280x800\nYg==")]
        trace = await self.run_plan([("gui_act", {"actions":[{"type":"click","x":150,"y":760}]}), None],
                                    "mặt hàng nhận thiếu DISPLAY=:99")
        self.assertEqual(trace[-1]["verification"], "visual_review")
        self.assertEqual(trace[0]["tools"][0]["outcome"], "image")

    def test_sitekit_download_and_spa_scripts(self):
        from harness.tools.site import SITE
        scope = {"ORIGIN": "http://shop.local:8080"}
        exec(SITE, scope)
        data = scope["inspect_page"]("http://shop.local:8080/", '<script src="/static/app.js"></script><script src="https://evil.test/x.js"></script>')
        self.assertEqual(data["scripts"], ["/static/app.js"])
        self.assertIn("download", scope)
        self.assertIn("get_bytes", scope)
        # Hidden field value captured (non-secret) & secret hidden field value withheld
        form_html = '<form method="post" action="/erp"><input type="hidden" name="m" value="ton-kho"><input type="hidden" name="csrf_token" value="abc"><input type="text" name="MOI[SO_BB]"></form>'
        fdata = scope["inspect_page"]("http://shop.local:8080/erp", form_html)
        fields = {f["name"]: f for f in fdata["forms"][0]["fields"]}
        self.assertEqual(fields["m"].get("value"), "ton-kho")
        self.assertNotIn("value", fields["csrf_token"])
        self.assertIn("MOI[SO_BB]", fields)
