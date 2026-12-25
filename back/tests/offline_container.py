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
from harness.prepare import prepare
from harness.tools.site import web_forms
from harness.tools.workbook import preview
from harness.tools.verify import verify
from harness.tools.vision import scan_pages, view_image, x11_fill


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
    payment = base/"d2.duyet-thanh-toan-ncc.s0102"
    image = (workbook.parents[1]/"Dockerfile").read_text().split()[1]
    assert re.fullmatch(r"vnptaihackathon/track2-env-base@sha256:[a-f0-9]{64}",image)
    env = Container()
    args = ["docker","run","--rm","--pull","never","-d","--network","none","--read-only","--add-host","shop.local:127.0.0.1",
            "--tmpfs","/tmp:rw,size=160m","--tmpfs","/app/output:rw,size=16m"]
    policy = base/"d5.don-hang-b2b.s0101/environment/files/quy_che_ban_hang.pdf"
    for source in (workbook,photos,pdf,policy,*(payment/"environment/files").iterdir()):
        args.extend(["--mount",f"type=bind,src={source},dst=/app/files/{source.name},readonly"])
    env.id = subprocess.check_output([*args,image,"sleep","120"],text=True).strip()
    try:
        task = (payment/"instruction.md").read_text(encoding="utf8")
        reference, _ = await prepare(env, task, "duyet-thanh-toan-ncc", False, None)
        assert all(v in reference for v in ("Đủ các ô", "thu_01.txt", "quy_che_thanh_toan.pdf", "Hóa đơn"))
        out = "/app/output/ket_qua.csv"
        sample = "Mã đề nghị,Quyết định,Số tiền duyệt,Mã lý do\nX,DUYET,1,DUYET_DU\n"
        await env.exec("printf %s "+shlex.quote(sample)+" > "+out, 5)
        assert "số lượng đề nghị" in await verify(env, [out], "duyet-thanh-toan-ncc", task)
        print("PASS D2 nạp Excel, thư, quy chế và chặn CSV thiếu dòng")
        pages = await view_pages(env,"/app/files/phieu_thu",1)
        assert isinstance(pages,list) and sum(p["type"]=="image_url" for p in pages)==3
        print("PASS 3 ảnh nguồn trong một lượt")
        image_result = await view_image(env,"/app/files/"+pdf.name)
        assert isinstance(image_result,list), str(image_result)[:120]
        print("PASS PDF sang JPEG")
        cropped = await view_image(env, "/app/files/"+pdf.name, page=1, region=[0, 0, 100, 50], enhance=True)
        assert isinstance(cropped, list) and cropped[0]["image_url"]["url"].startswith("data:image/jpeg;base64,/9j"), str(cropped)[:120]
        print("PASS view_image cắt phóng to (region + enhance) trên PDF qua pdftoppm+convert")
        grid = await scan_pages(env, [{"path": "/app/files/"+pdf.name}]*2 + [{"path":"/tmp/missing.pdf"}])
        assert isinstance(grid,list) and "Không mở được: /tmp/missing.pdf" in grid[0]["text"]
        assert isinstance(grid, list) and grid[-1]["image_url"]["url"].startswith("data:image/jpeg;base64,/9j"), str(grid)[:120]
        print("PASS scan_pages ghép hai trang PDF")
        partial = await scan_pages(env, [{"path": "/app/files/"+policy.name, "page": n} for n in (1, 2)])
        assert isinstance(partial, list) and "Ô 1" in partial[0]["text"], str(partial)[:120]
        print("PASS D5 đọc quy chế khi yêu cầu dư trang")
        mixed = await scan_pages(env, [{"path": "/app/files/"+policy.name},
            {"path": "/app/files/phieu_thu/"+next(photos.glob("*.png")).name}])
        assert isinstance(mixed,list) and "Ô 2" in mixed[0]["text"], str(mixed)[:120]
        print("PASS scan_pages đọc PDF và PNG cùng lượt")
        six = await scan_pages(env, [{"path": "/app/files/"+policy.name, "page": 1}]*6)
        assert isinstance(six,list) and "Ô 6" in six[0]["text"] and six[-1]["image_url"]["url"].startswith("data:image/jpeg;base64,/9j"), str(six)[:120]
        print("PASS scan_pages ghép 6 trang (lưới 3x2 có nhãn)")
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
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode("utf-8", errors="replace")
        if self.path == "/step1" and "xac_nhan=1" not in body:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'<p>Xac nhan thao tac</p><form action="/step1" method="post">'
                             b'<input type="hidden" name="xac_nhan" value="1">'
                             b'<input type="hidden" name="item" value="SP1">'
                             b'<button type="submit" name="go" value="ok">Luu</button></form>')
            return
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
from sitekit import post_once, inspect_many, receipt, receipts, confirm_fields
pages = inspect_many(["/admin", "/admin"])
assert list(pages) == ["/admin"] and pages["/admin"]["forms"]
assert post_once("/confirm",{"ticket":"A"},"mail/A")== (303,"/done")
try:
    post_once("/confirm",{"ticket":"A"},"mail/A")
except ValueError:
    pass
else:
    raise AssertionError("Duplicate accepted")
st, _ = post_once("/step1", {"item": "SP1"}, "dc/SP1")
assert st == 200
rec = receipt("dc/SP1")
assert rec["status"] == 200 and rec["forms"] and "Xac nhan" in rec.get("text", "")
act, fields = confirm_fields(rec["forms"][0])
assert act == "/step1" and fields["xac_nhan"] == "1" and fields["go"] == "ok"
assert post_once(act, fields, "confirm/dc/SP1") == (303, "/done")
assert "dc/SP1" in receipts()
assert open("/tmp/count").read()=="11"
"""
        state=await env.exec(shlex.join(["env","PYTHONPATH="+folder,"python3","-c",code]),10)
        assert state.return_code==0,state.stderr
        print("PASS HTML, phiên giả, redirect 303 và chống gửi trùng bằng HTTP loopback")
    finally:
        subprocess.run(["docker","stop","-t","1",env.id],check=True,stdout=subprocess.DEVNULL)


if __name__=="__main__":
    asyncio.run(main())
