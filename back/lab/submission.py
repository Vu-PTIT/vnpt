"""Run the official CLI serially, without accepting free-form commands."""
from datetime import datetime
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
from threading import Lock, Thread

from .catalog import KIT, ROOT
from .diagnostics import summarize, flags
from .outcomes import audit_effects
from functools import lru_cache

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}")
GROUP = re.compile(r"^(d[1-6])\.")
SECRET = re.compile(r"(Bearer\s+\S+|sk-[A-Za-z0-9_-]{8,}|vnpt[A-Za-z0-9_-]{12,})", re.I)
AGENT = ["--agent-import-path", "agent:TeamAgent"]
MODEL_WEIGHTS = {"v-flash": 1, "v-swift": 2, "v-pro": 4}
# Representative 12-task Canary suite (~12-18 min vs 3-4h full batch): covers D1-D6,
# 4 web skins, HTTP GUI, X11 GUI, Excel, hybrid PDF scan, handwriting, B2B orders & ERP refunds.
CANARY_12 = (
    "d1.dieu-chinh-ton-kho.s0105",
    "d1.duyet-phieu-chi-gui.s0105",
    "d2.duyet-thanh-toan-ncc.s0102",
    "d2.duyet-chi-quy.s0101",
    "d3.ra-soat-du-lieu-ca-nhan.s0100",
    "d3.don-thu-muc-chung.s0102",
    "d4.xem-bao-cao.s0100",
    "d4.hoa-don-viet-tay.s0100",
    "d5.don-hang-b2b.s0101",
    "d5.chon-nha-cung-cap.s0103",
    "d6.cong-tac-phi.s0101",
    "d6.hoan-tien.s0106",
)
LOCK = Lock()
state = dict(active=False, stopping=False, action="", batch="", code=None, lines=[])
_proc: subprocess.Popen | None = None


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf8"))
    except (OSError, json.JSONDecodeError):
        return None


def _group_of(task_name: str) -> str:
    m = GROUP.match(task_name)
    return m.group(1).upper() if m else "Khác"


def _duration_s(started, finished):
    if not isinstance(started, str) or not isinstance(finished, str):
        return None
    try:
        t0 = datetime.fromisoformat(started.replace("Z", "+00:00"))
        t1 = datetime.fromisoformat(finished.replace("Z", "+00:00"))
        if (t0.tzinfo is None) != (t1.tzinfo is None):
            t0 = t0.replace(tzinfo=None)
            t1 = t1.replace(tzinfo=None)
        return round(max(0.0, (t1 - t0).total_seconds()), 1)
    except (ValueError, TypeError):
        return None


def _sanitize_error(text) -> str:
    if not isinstance(text, str):
        return ""
    clean = " ".join(text.split())
    clean = SECRET.sub("[REDACTED]", clean)
    if "key" in clean.lower() and "=" in clean:
        clean = "Lỗi cấu hình hoặc xác thực API."
    return clean[:200]


def _expected_tasks(cfg: dict) -> list[str]:
    names = []
    tasks_root = (KIT / "tasks").resolve()
    for ds in cfg.get("datasets") or []:
        raw = ds.get("path") if isinstance(ds, dict) else None
        if not isinstance(raw, str):
            continue
        p = Path(raw)
        if not p.is_absolute():
            p = (KIT / p).resolve()
        else:
            p = p.resolve()
        # Fallback if job was created in another checkout/OS path (e.g. tasks/public)
        if not p.is_dir():
            for split in ("public", "examples"):
                if p.name == split and (KIT / "tasks" / split).is_dir():
                    p = (KIT / "tasks" / split).resolve()
                    break
        if p.is_dir() and p.is_relative_to(tasks_root):
            for child in sorted(p.iterdir()):
                if child.is_dir() and (child / "task.toml").is_file():
                    if (any(fnmatchcase(child.name, pat) for pat in ds.get("task_names") or ["*"])
                            and not any(fnmatchcase(child.name, pat) for pat in ds.get("exclude_task_names") or [])):
                        names.append(child.name)
    for t in cfg.get("tasks") or []:
        raw = t.get("path") if isinstance(t, dict) else None
        if isinstance(raw, str):
            name = Path(raw).name
            if name and name not in names:
                names.append(name)
    return names


def _trial_summary(trial_dir: Path) -> dict:
    # Completed Harbor trials are immutable. Keep only the sanitized summary.
    try:
        stat = (trial_dir / "result.json").stat()
    except OSError:
        return _read_trial(trial_dir)
    return dict(_completed_trial(trial_dir, stat.st_mtime_ns, stat.st_size))


@lru_cache(maxsize=512)
def _completed_trial(trial_dir, mtime_ns, size):
    return _read_trial(trial_dir)


def _read_trial(trial_dir: Path) -> dict:
    folder = trial_dir.name
    task = folder.split("__", 1)[0]
    res = _read_json(trial_dir / "result.json")
    traj_file = trial_dir / "agent" / "trajectory.json"
    has_traj = traj_file.is_file()
    limits = _read_json(trial_dir / "agent" / "rate_limits.json")
    metrics = {"rate_limits": len(limits) if isinstance(limits, list) else 0,
               "tokens": 0, "eq_tokens": 0, "models": [], "model_calls": {}, "model_tokens": {}}
    report = _read_json(trial_dir / "verifier" / "checks.json")
    metrics["failed_gates"] = []
    metrics["failed_checks"] = []
    end = _read_json(trial_dir / "agent" / "termination.json")
    metrics["step_limit"] = isinstance(end,dict) and end.get("reason")=="step_limit"
    metrics["time_limit"] = isinstance(end,dict) and end.get("reason")=="time_limit"
    if isinstance(report, dict):
        for item in report.get("gates") or []:
            if isinstance(item, dict) and item.get("ok") is False:
                metrics["failed_gates"].append(_sanitize_error(item.get("name")))
        for item in report.get("checks") or []:
            if (isinstance(item, dict) and item.get("required")
                    and isinstance(item.get("score"), (int, float)) and item["score"] < 1):
                metrics["failed_checks"].append(_sanitize_error(item.get("name")))
    steps = 0
    if has_traj:
        traj = _read_json(traj_file)
        if isinstance(traj, list):
            steps = len(traj)
            metrics["diagnostics"] = summarize(traj)
            for item in traj:
                if not isinstance(item, dict):
                    continue
                tok = item.get("tokens") if isinstance(item.get("tokens"), int) else 0
                if tok:
                    metrics["tokens"] += tok
                name = str(item.get("model", "")).split("/")[-1]
                if name in MODEL_WEIGHTS:
                    calls = metrics["model_calls"]
                    calls[name] = calls.get(name, 0) + 1
                    if tok:
                        mt = metrics["model_tokens"]
                        mt[name] = mt.get(name, 0) + tok
                        metrics["eq_tokens"] += tok * MODEL_WEIGHTS[name]
                    if name not in metrics["models"]:
                        metrics["models"].append(name)
                elif tok:
                    metrics["eq_tokens"] += tok * 2
        elif isinstance(traj, dict) and isinstance(traj.get("steps"), list):
            steps = len(traj["steps"])
    if not isinstance(res, dict):
        live = _read_json(trial_dir/"agent"/"live.json")
        if isinstance(live,dict) and live.get("model") in ("v-pro","v-swift","v-flash"):
            if all(type(live.get(k)) is int and live[k]>=0 for k in ("step","chunks","chars")):
                import time
                if type(live.get("updated")) in (int,float) and abs(time.time()-live["updated"])<90:
                    metrics["live"] = {k:live[k] for k in ("step","chunks","chars","model")}
        return {
            "task": task,
            "group": _group_of(task),
            "trial": folder,
            "status": "running",
            "reward": None,
            "f": None,
            "g": None,
            "p": None,
            "steps": steps, **metrics,
            "has_trajectory": has_traj,
            "duration_s": None,
            "agent": "",
            "model": "",
            "error_type": "",
            "error_message": "",
        }
    raw_task = res.get("task_name")
    if isinstance(raw_task, str) and raw_task:
        task = raw_task.split("/")[-1]
    metrics["effects"] = audit_effects(trial_dir, task)
    exc = res.get("exception_info")
    err_type = exc.get("exception_type", "") if isinstance(exc, dict) else ""
    err_msg = _sanitize_error(exc.get("exception_message", "")) if isinstance(exc, dict) else ""
    vr = res.get("verifier_result")
    rewards = vr.get("rewards") if isinstance(vr, dict) and isinstance(vr.get("rewards"), dict) else {}
    reward = rewards.get("reward") if isinstance(rewards.get("reward"), (int, float)) else None
    agent_info = res.get("agent_info") if isinstance(res.get("agent_info"), dict) else {}
    model_info = agent_info.get("model_info") if isinstance(agent_info.get("model_info"), dict) else {}
    model = str(model_info.get("name") or "")
    if "/" in model:
        model = model.rsplit("/", 1)[-1]
    return {
        "task": task,
        "group": _group_of(task),
        "trial": folder,
        "status": "error" if err_type else "ok",
        "reward": reward,
        "f": rewards.get("f") if isinstance(rewards.get("f"), (int, float)) else None,
        "g": rewards.get("g") if isinstance(rewards.get("g"), (int, float)) else None,
        "p": rewards.get("p") if isinstance(rewards.get("p"), (int, float)) else None,
        "steps": steps, **metrics,
        "has_trajectory": has_traj,
        "duration_s": _duration_s(res.get("started_at"), res.get("finished_at")),
        "agent": str(agent_info.get("name") or ""),
        "model": model,
        "error_type": str(err_type),
        "error_message": err_msg,
    }


def job_detail(name: str):
    if not isinstance(name, str) or not ID.fullmatch(name):
        return {"error": "Mã job không hợp lệ"}, 400
    jobs_root = (KIT / "jobs").resolve()
    job_dir = (jobs_root / name).resolve()
    if not job_dir.is_relative_to(jobs_root) or not (job_dir / "config.json").is_file():
        return {"error": "Không tìm thấy job này"}, 404
    cfg = _read_json(job_dir / "config.json") or {}
    job_res = _read_json(job_dir / "result.json") or {}
    expected = _expected_tasks(cfg)

    by_task = {}
    for child in sorted(job_dir.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        item = _trial_summary(child)
        # Prefer latest/completed trial if duplicates exist
        prev = by_task.get(item["task"])
        if prev is None or (prev["status"] == "running" and item["status"] != "running"):
            by_task[item["task"]] = item

    for task_name in expected:
        if task_name not in by_task:
            by_task[task_name] = {
                "task": task_name,
                "group": _group_of(task_name),
                "trial": "",
                "status": "pending",
                "reward": None,
                "f": None,
                "g": None,
                "p": None,
                "steps": 0,
                "has_trajectory": False,
                "duration_s": None,
                "agent": "",
                "model": "",
                "error_type": "",
                "error_message": "",
            }

    trials = sorted(by_task.values(), key=lambda x: x["task"])
    counts = {"total": len(trials), "ok": 0, "error": 0, "running": 0, "pending": 0}
    exceptions = {}
    groups = {}
    rewards = []

    model_calls = {}
    model_tokens = {}
    total_tokens = 0
    total_eq_tokens = 0
    total_rate_limits = 0
    step_samples = []
    failed_tasks = []
    for item in trials:
        item["flags"] = flags(item)
        for key, count in item.get("model_calls", {}).items():
            model_calls[key] = model_calls.get(key, 0) + count
        for key, tok in item.get("model_tokens", {}).items():
            model_tokens[key] = model_tokens.get(key, 0) + tok
        total_tokens += item.get("tokens") or 0
        total_eq_tokens += item.get("eq_tokens") or 0
        total_rate_limits += item.get("rate_limits") or 0
        if item.get("steps"):
            step_samples.append(item["steps"])
        st = item["status"]
        counts[st] = counts.get(st, 0) + 1
        if st == "error":
            failed_tasks.append(item["task"])
        if item["error_type"]:
            exceptions[item["error_type"]] = exceptions.get(item["error_type"], 0) + 1
        if item["reward"] is not None:
            rewards.append(item["reward"])
        g = groups.setdefault(item["group"], {"total": 0, "ok": 0, "error": 0, "running": 0, "pending": 0, "_rewards": []})
        g["total"] += 1
        g[st] = g.get(st, 0) + 1
        if item["reward"] is not None:
            g["_rewards"].append(item["reward"])

    groups_out = {}
    for gk in sorted(groups):
        g = groups[gk]
        rs = g.pop("_rewards")
        g["avg_reward"] = round(sum(rs) / len(rs), 3) if rs else None
        groups_out[gk] = g

    with LOCK:
        is_active = bool(state["active"] and state["batch"] == name)
    finished_at = job_res.get("finished_at") if isinstance(job_res, dict) else None
    if is_active:
        status = "running"
    elif finished_at:
        status = "done"
    elif counts["ok"] + counts["error"] == counts["total"] and counts["total"] > 0:
        status = "done"
    else:
        status = "stopped"

    wall_s = _duration_s(job_res.get("started_at"), finished_at or job_res.get("updated_at")) if isinstance(job_res, dict) else None
    avg_steps = round(sum(step_samples) / len(step_samples), 1) if step_samples else 0.0
    avg_eq_ok = round(total_eq_tokens / counts["ok"]) if counts["ok"] > 0 and total_eq_tokens > 0 else None

    return {
        "name": name,
        "status": status,
        "parallel": cfg.get("n_concurrent_trials"),
        "started_at": job_res.get("started_at"),
        "updated_at": job_res.get("updated_at"),
        "finished_at": finished_at,
        "wall_s": wall_s,
        "counts": counts,
        "avg_reward": round(sum(rewards) / len(rewards), 3) if rewards else None,
        "exceptions": exceptions,
        "groups": groups_out,
        "model_calls": model_calls,
        "model_tokens": model_tokens,
        "total_tokens": total_tokens,
        "total_eq_tokens": total_eq_tokens,
        "avg_eq_tokens_per_ok": avg_eq_ok,
        "avg_steps": avg_steps,
        "total_rate_limits": total_rate_limits,
        "failed_tasks": failed_tasks,
        "trials": trials,
    }, 200


def _job_summaries():
    jobs_dir = KIT / "jobs"
    if not jobs_dir.is_dir():
        return []
    entries = []
    for cfg_path in jobs_dir.glob("*/config.json"):
        name = cfg_path.parent.name
        if not ID.fullmatch(name):
            continue
        detail, code = job_detail(name)
        if code != 200:
            continue
        try:
            mtime = cfg_path.parent.stat().st_mtime
        except OSError:
            mtime = 0
        entries.append({
            "name": name,
            "status": detail["status"],
            "counts": detail["counts"],
            "avg_reward": detail["avg_reward"],
            "exceptions": detail["exceptions"],
            "mtime": mtime,
        })
    entries.sort(key=lambda e: e["mtime"], reverse=True)
    return entries


def arguments(data):
    if not isinstance(data, dict):
        raise ValueError
    action = data.get("action")
    if action == "doctor":
        return ["doctor"]
    if action in ("oracle", "agent"):
        domain = data.get("domain", "")
        if domain not in ("", "d1", "d2", "d3", "d4", "d5", "d6"):
            raise ValueError("Nhóm ví dụ không hợp lệ")
        args = ["run", "-p", "tasks/examples"]
        args += ["-a", "oracle"] if action == "oracle" else [*AGENT, "-n", "1"]
        return args + (["-i", domain + ".*"] if domain else [])
    batch = data.get("batch")
    if not isinstance(batch, str) or not ID.fullmatch(batch):
        raise ValueError("Mã batch phải bắt đầu bằng chữ hoặc số, tối đa 40 ký tự ASCII.")
    if action == "run":
        n = data.get("parallel", 1)
        if type(n) is not int or n < 1 or n > 100:
            raise ValueError("Số lượt song song từ 1 đến 100.")
        return ["batch", "run", "--batch-id", batch, *AGENT, "-n", str(n)]
    if action == "canary":
        n = data.get("parallel", 2)
        if type(n) is not int or n < 1 or n > 100:
            raise ValueError("Số lượt song song từ 1 đến 100.")
        cmd = ["run", "-p", "tasks/public", "--job-name", batch, *AGENT, "-n", str(n)]
        for task_name in CANARY_12:
            cmd += ["-i", task_name]
        return cmd
    if action == "retry_failed":
        n = data.get("parallel", 2)
        if type(n) is not int or n < 1 or n > 100:
            raise ValueError("Số lượt song song từ 1 đến 100.")
        source_job = data.get("source_job")
        if not isinstance(source_job, str) or not ID.fullmatch(source_job):
            raise ValueError("Mã job nguồn không hợp lệ.")
        detail, status = job_detail(source_job)
        if status != 200:
            raise ValueError(detail.get("error") or "Không tìm thấy job nguồn.")
        failed = detail.get("failed_tasks") or []
        if not failed:
            raise ValueError(f"Job {source_job} không có bài lỗi nào để chạy lại.")
        cmd = ["run", "-p", "tasks/public", "--job-name", batch, *AGENT, "-n", str(n)]
        for task_name in failed:
            cmd += ["-i", task_name]
        return cmd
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
    result["job_summaries"] = _job_summaries()
    result["archives"] = {p.stem[6:]: p.stat().st_size for p in KIT.glob("batch_*.zip")
                          if ID.fullmatch(p.stem[6:]) and p.is_file()}
    return result


def execute(args):
    global _proc
    code = -1
    try:
        env = {**os.environ, "PYTHONPATH": str(ROOT / "back"), "PYTHONUNBUFFERED": "1"}
        with subprocess.Popen(command(args), cwd=KIT, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, encoding="utf8", errors="replace") as process:
            with LOCK:
                _proc = process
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
            _proc = None
            state.update(active=False, stopping=False, code=code)


def _stop_wsl_batch(batch: str) -> bool:
    if os.name != "nt":
        return False
    patterns = (
        [f"launch_track2.py.*{batch}", f"harbor.*{batch}", f"track2.*{batch}", "launch_track2.py"]
        if batch
        else ["launch_track2.py", "track2"]
    )
    sent = False
    for pat in patterns:
        try:
            r = subprocess.run(
                ["wsl.exe", "-d", "Ubuntu", "--", "pkill", "-INT", "-f", pat],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
            )
            if r.returncode == 0:
                sent = True
        except (OSError, subprocess.SubprocessError):
            pass
    return sent


def _terminate_process(proc: subprocess.Popen, batch: str):
    if os.name == "nt":
        _stop_wsl_batch(batch)
    else:
        try:
            proc.send_signal(signal.SIGINT)
        except OSError:
            pass
    try:
        proc.wait(timeout=4)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            try:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
                )
            except (OSError, subprocess.SubprocessError):
                pass
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            try:
                proc.kill()
            except OSError:
                pass


def stop(data=None):
    req_batch = data.get("batch", "") if isinstance(data, dict) else ""
    if req_batch and (not isinstance(req_batch, str) or not ID.fullmatch(req_batch)):
        return {"error": "Mã batch không hợp lệ."}, 400
    with LOCK:
        active = state["active"]
        proc = _proc
        batch = state["batch"] or req_batch
        if active:
            if not state["stopping"]:
                state["stopping"] = True
                state["lines"].append("track2: Đang gửi tín hiệu dừng...")
                del state["lines"][:-200]
    if active:
        if proc is not None:
            Thread(target=_terminate_process, args=(proc, batch), daemon=True).start()
        return snapshot(), 202
    if _stop_wsl_batch(req_batch):
        with LOCK:
            state["lines"].append(f"track2: Đang gửi tín hiệu dừng (WSL) {req_batch}...".strip())
            del state["lines"][:-200]
        return snapshot(), 202
    return {"error": "Tiến trình đã dừng sẵn (không có tiến trình track2 nào đang chạy trong WSL)."}, 409


def start(data):
    try:
        args = arguments(data)
    except ValueError as exc:
        return {"error": str(exc) or "Lệnh không hợp lệ"}, 400
    action = data["action"]
    batch = data["batch"] if action in ("run", "resume", "pack", "canary", "retry_failed") else ""
    with LOCK:
        if state["active"]:
            return {"error": "CLI đang chạy"}, 409
        job = KIT / "jobs" / batch
        if action in ("run", "canary", "retry_failed") and job.exists():
            return {"error": "Batch đã tồn tại. Dùng chạy tiếp hoặc chọn mã mới."}, 409
        if action in ("resume", "pack") and not (job / "config.json").is_file():
            return {"error": "Không tìm thấy job của batch này."}, 400
        if action == "pack" and (KIT / f"batch_{batch}.zip").exists():
            return {"error": "Đã có ZIP cùng tên. Không ghi đè gói cũ."}, 409
        if action in ("run", "resume", "agent", "pack", "canary", "retry_failed") and not (KIT / ".env.team").is_file():
            return {"error": "Thiếu kit/.env.team"}, 400
        state.update(active=True, stopping=False, code=None, batch=batch, action=action, lines=["track2 " + " ".join(args)])
        Thread(target=execute, args=(args,), daemon=True).start()
    return snapshot(), 202
