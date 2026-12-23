"""Optional Linux/WSL smoke test using only the pre-existing local base image.

Run from back/ with python3 tests/offline_container.py. No gateway access,
job creation, image pulls, credentials, write mounts or model code.
"""
import asyncio
import json
from pathlib import Path
import sys
import subprocess
from types import SimpleNamespace
import re
import shlex

BACK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACK))
from harness.tools.evidence import view_pages
from harness.tools.site import web_forms
from harness.tools.workbook import preview
from harness.tools.verify import verify
from harness.tools.vision import view_image, x11_fill


class Container:
    async def exec(self, command, timeout_sec):
        r = subprocess.run(["docker","exec",self.id,"sh","-c",command],
                           capture_output=True, text=True, timeout=timeout_sec+5)
        return SimpleNamespace(return_code=r.returncode,stdout=r.stdout,stderr=r.stderr)


async def main():
    base = BACK.parent/"kit/tasks/public"
    workbook = next(base.glob("d2.max-theo-nhom.*/environment/files/data.xlsx"))
    photos = next(p for p in base.glob("d4.hoa-don-viet-tay.*/environment/files/phieu_thu") if len(list(p.glob("*.png"))) >= 3)
    pdf = next(base.glob("d3.don-thu-muc-chung.*/environment/files/quy_che_don_dep.pdf"))
    image = (workbook.parents[1]/"Dockerfile").read_text().split()[1]
    assert re.fullmatch(r"vnptaihackathon/track2-env-base@sha256:[a-f0-9]{64}",image)
    env = Container()
    args = ["docker","run","--rm","--pull","never","-d","--network","none","--read-only","--add-host","shop.local:127.0.0.1",
            "--tmpfs","/tmp:rw,size=160m","--tmpfs","/app/output:rw,size=16m"]
    for source in (workbook,photos,pdf):
        args.extend(["--mount",f"type=bind,src={source},dst=/app/files/{source.name},readonly"])
    env.id = subprocess.check_output([*args,image,"sleep","120"],text=True).strip()
    try:
        pages = await view_pages(env,"/app/files/phieu_thu",1)
        assert isinstance(pages,list) and sum(p["type"]=="image_url" for p in pages)==3
        print("PASS 3 ảnh nguồn trong một lượt")
        image_result = await view_image(env,"/app/files/"+pdf.name)
        assert isinstance(image_result,list), str(image_result)[:120]
        print("PASS PDF sang JPEG")
        out = "/app/output/data.xlsx"
        instruction = "/app/files/data.xlsx -> "+out
        reference = await preview(env,instruction)
        folder = re.search(r"/tmp/xlsx_\w+",reference)[0]
        assert "Doanh thu" in reference
        async def write(cell):
            code = ("from sheetkit import patch; patch('/app/files/data.xlsx',"+repr(out)
                    +",{'Doanh thu':{"+repr(cell)+":123}})")
            result = await env.exec(shlex.join(["env","PYTHONPATH="+folder,"python3","-c",code]),10)
            assert result.return_code==0,result.stderr
            return await verify(env,[out],"max-theo-nhom",instruction)
        assert not await write("E2")
        assert "E1" in await write("E1")
        print("PASS Excel không pip và phát hiện sửa tiêu đề")
        def detached(*command):
            subprocess.run(["docker","exec","-d",env.id,*command],check=True)
        detached("Xvfb",":99","-screen","0","1280x800x24","-nolisten","tcp")
        await asyncio.sleep(.5)
        app = """
import tkinter as tk, json
from pathlib import Path
root=tk.Tk()
root.geometry("600x300+0+0")
fields=[]
for i in range(3):
    entry=tk.Entry(root)
    entry.place(x=30,y=20+50*i,width=400,height=30)
    fields.append(entry)
def update():
    Path("/tmp/values.json").write_text(json.dumps([x.get() for x in fields]))
    root.after(80, update)
root.after(100,root.focus_force)
update()
root.mainloop()
"""
        detached("env","DISPLAY=:99","python3","-c",app)
        await asyncio.sleep(.6)
        values=["8,25","01/BC","Đà Nẵng"]
        result=await x11_fill(env,65,36,values)
        assert isinstance(result,list),str(result)[:120]
        state=await env.exec("cat /tmp/values.json",3)
        assert json.loads(state.stdout)==values,state.stdout
        print("PASS X11 nhập 3 ô có dấu tiếng Việt và chụp lại form")
        # Isolated loopback only. No team credentials or real app data.
        fake = """
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path
Path("/tmp/session-test").write_text("session=offline")
class App(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Cookie")!="session=offline":
            return self.send_error(403)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'<form action="/confirm" method="post"><input name="ticket"></form>')
    def do_POST(self):
        with open("/tmp/count","a") as f:
            f.write("1")
        self.send_response(303)
        self.send_header("Location","/done")
        self.end_headers()
HTTPServer(("127.0.0.1",8080),App).serve_forever()
"""
        detached("python3","-c",fake)
        await asyncio.sleep(.5)
        class LocalWeb:
            async def exec(self,command,timeout_sec):
                return await env.exec(command.replace("/app/.session","/tmp/session-test"),timeout_sec)
        view = await web_forms(LocalWeb(),"http://shop.local:8080/admin")
        assert "POST /confirm" in view and "session=offline" not in view,view[:200]
        folder = re.search(r"/tmp/web_\w+",view)[0]
        code = """
from sitekit import post_once
assert post_once("/confirm",{"ticket":"A"},"mail/A")== (303,"/done")
try:
    post_once("/confirm",{"ticket":"A"},"mail/A")
except ValueError:
    pass
else:
    raise AssertionError("Duplicate accepted")
assert open("/tmp/count").read()=="1"
"""
        state=await env.exec(shlex.join(["env","PYTHONPATH="+folder,"python3","-c",code]),10)
        assert state.return_code==0,state.stderr
        print("PASS HTML, phiên giả, redirect 303 và chống gửi trùng bằng HTTP loopback")
    finally:
        subprocess.run(["docker","stop","-t","1",env.id],check=True,stdout=subprocess.DEVNULL)


if __name__=="__main__":
    asyncio.run(main())
