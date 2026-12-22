"""Run the official CLI serially, without accepting free-form commands."""
import os
import re
import subprocess
import sys
from threading import Lock, Thread

from .catalog import KIT, ROOT

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}")
AGENT = ["--agent-import-path", "agent:TeamAgent"]
LOCK = Lock()
state = dict(active=False, action="", batch="", code=None, lines=[])


def arguments(data):
    if not isinstance(data, dict):
        raise ValueError
    action = data.get("action")
    if action == "doctor":
        return ["doctor"]
    if action in ("oracle", "agent"):
        return ["run", "-p", "tasks/examples", *(["-a", "oracle"] if action == "oracle" else AGENT)]
    batch = data.get("batch")
    if not isinstance(batch, str) or not ID.fullmatch(batch):
        raise ValueError("Mã batch phải bắt đầu bằng chữ hoặc số, tối đa 40 ký tự ASCII.")
    if action == "run":
        n = data.get("parallel", 2)
        if type(n) is not int or n < 1 or n > 100:
            raise ValueError("Số lượt song song từ 1 đến 100.")
        return ["batch", "run", "--batch-id", batch, *AGENT, "-n", str(n)]
    if action == "resume":
        return ["batch", "resume", batch]
    if action == "pack":
        return ["submit", "pack", batch]
    raise ValueError


def command(args):
    if os.name == "nt":
        return ["wsl.exe", "-d", "Ubuntu", "--cd", str(KIT), "--exec",
                "python3", "../back/launch_track2.py", *args]
    return [sys.executable, "-m", "track2", *args]


def snapshot():
    with LOCK:
        result = {**state, "lines": state["lines"].copy()}
    result["configured"] = (KIT / ".env.team").is_file()
    result["jobs"] = sorted(p.parent.name for p in (KIT / "jobs").glob("*/config.json")
                            if ID.fullmatch(p.parent.name))
    result["archives"] = {p.stem[6:]: p.stat().st_size for p in KIT.glob("batch_*.zip")
                          if ID.fullmatch(p.stem[6:]) and p.is_file()}
    return result


def execute(args):
    code = -1
    try:
        env = {**os.environ, "PYTHONPATH": str(ROOT / "back"), "PYTHONUNBUFFERED": "1"}
        with subprocess.Popen(command(args), cwd=KIT, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, encoding="utf8", errors="replace") as process:
            for line in process.stdout:
                # Expose only known CLI diagnostics, never raw model or SDK output.
                line = line.strip()
                if line.startswith(("OK ", "LỖI ", "CẢNH BÁO", "track2:", "Hãy chép")):
                    if "key" in line.lower() or "bearer" in line.lower():
                        line = "Kiểm tra cấu hình hoặc cảnh báo khóa trong CLI."
                    with LOCK:
                        state["lines"].append(line[:500])
                        del state["lines"][:-200]
            code = process.wait()
    except OSError:
        with LOCK:
            state["lines"].append("Không khởi động được CLI. Kiểm tra Ubuntu WSL và môi trường Python.")
    finally:
        with LOCK:
            state.update(active=False, code=code)


def start(data):
    try:
        args = arguments(data)
    except ValueError as exc:
        return {"error": str(exc) or "Lệnh không hợp lệ"}, 400
    action = data["action"]
    batch = data["batch"] if action in ("run", "resume", "pack") else ""
    with LOCK:
        if state["active"]:
            return {"error": "CLI đang chạy"}, 409
        job = KIT / "jobs" / batch
        if action == "run" and job.exists():
            return {"error": "Batch đã tồn tại. Dùng chạy tiếp hoặc chọn mã mới."}, 409
        if action in ("resume", "pack") and not (job / "config.json").is_file():
            return {"error": "Không tìm thấy job của batch này."}, 400
        if action == "pack" and (KIT / f"batch_{batch}.zip").exists():
            return {"error": "Đã có ZIP cùng tên. Không ghi đè gói cũ."}, 409
        if action in ("run", "resume", "agent", "pack") and not (KIT / ".env.team").is_file():
            return {"error": "Thiếu kit/.env.team"}, 400
        state.update(active=True, code=None, batch=batch, action=action, lines=["track2 " + " ".join(args)])
        Thread(target=execute, args=(args,), daemon=True).start()
    return snapshot(), 202


