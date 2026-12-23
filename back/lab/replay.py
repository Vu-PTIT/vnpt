"""Read-only structural audit of stored outputs. Never replay model commands."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

from harness.policy import classify, outputs
from harness.tools.verify import CHECK, payload
from .catalog import KIT, catalog
from .outcomes import audit_effects


def check_files(root: Path, instruction: str, source: Path, *, crlf=False):
    paths = outputs(instruction)
    if not paths:
        return "no_files", ""
    root = root.resolve()
    for file in root.rglob("*"):
        if file.is_symlink() or not file.resolve().is_relative_to(root):
            return "unavailable", "Liên kết ngoài phạm vi"
    _, family = classify(instruction)
    local = [str(root / p.removeprefix("/app/")) for p in paths]
    if not all(Path(p).is_file() for p in local):
        return "missing", "Thiếu tệp đã khai báo"
    # Only run our bundled checks. Paths and task data stay in arguments.
    code = CHECK.replace('"/app/output/', 'APP + "/output/').replace('"/app/', 'SOURCE + "/')
    if crlf:
        code = code.replace("replay_crlf = False", "replay_crlf = True")
    if not source.is_dir():
        return "unavailable", "Thiếu bản nguồn"
    try:
        result = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c",
                                 "import sys\nAPP,SOURCE=sys.argv[2:]\n"+code,
                                 payload(local, family, instruction), str(root), str(source)],
                                capture_output=True, encoding="utf8", timeout=10)
    except subprocess.TimeoutExpired:
        return "unavailable", "Quá giờ kiểm tra"
    if result.returncode:
        if family == "don-thu-muc-chung" and not crlf:
            state, _ = check_files(root, instruction, source, crlf=True)
            if state == "structure_ok":
                return "line_endings", "Khớp khi chuẩn hóa CRLF trong .txt, cần kiểm tra bản gốc"
        error = (result.stderr.strip().splitlines() or ["Lỗi"])[-1]
        return "invalid", error[:160]
    return "structure_ok", ""


def audit(job):
    tasks = catalog()
    for trial in sorted(job.iterdir()):
        file = trial/"result.json"
        if not file.is_file():
            continue
        result = json.loads(file.read_text(encoding="utf8"))
        task = tasks.get(result["task_name"].split("/")[-1])
        if task is None:
            continue
        failure = result.get("exception_info") or {}
        state, issue = check_files(trial/"artifacts/app", task.instruction, task.path/"environment")
        yield dict(task=task.name, execution=failure.get("exception_type") or "ok",
                   structure=state, issue=issue, effects=audit_effects(trial, task.name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job")
    parser.add_argument("--json",action="store_true")
    args = parser.parse_args()
    base = (KIT/"jobs").resolve()
    folder = (base/args.job).resolve()
    if folder.parent != base or not (folder/"config.json").is_file():
        parser.error("Không tìm thấy job")
    rows = list(audit(folder))
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print("Kiểm tra cấu trúc, không phải điểm chấm")
        for key, n in sorted(Counter((r["execution"],r["structure"]) for r in rows).items()):
            print(*key, n)
        for row in rows:
            if row["structure"] in ("invalid","line_endings"):
                print(row["task"], row["issue"])
            if row["effects"]:
                print(row["task"], " · ".join(row["effects"]))
