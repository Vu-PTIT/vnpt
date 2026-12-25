"""Stage a clean Round 2 Private Test package (code.zip + Docker build context).

Ensures vnpt_team/ in code.zip matches /harness/vnpt_team in the Docker image
byte-for-byte, with zero secrets, .env.team, or local lab files included.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

BACK = Path(__file__).resolve().parent
ROUND2 = BACK / "round2"
FORBIDDEN_NAMES = {".env", ".env.team", "api-keys.json", "__pycache__", ".DS_Store", "Thumbs.db"}
SECRET_RE = re.compile(r"(?:llmVirtualKey|VNPTAI_API_KEY\s*=\s*\S|sk-[A-Za-z0-9_-]{16,})")


def _copy_clean_tree(src: Path, dst: Path):
    dst.mkdir(parents=True, exist_ok=True)
    for item in sorted(src.iterdir()):
        if item.name in FORBIDDEN_NAMES or item.name.endswith((".pyc", ".pyo")):
            continue
        target = dst / item.name
        if item.is_dir():
            _copy_clean_tree(item, target)
        elif item.is_file():
            shutil.copy2(item, target)


def _scan_secrets(root: Path):
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if p.name in FORBIDDEN_NAMES:
            raise ValueError(f"Tệp bị cấm trong gói nộp: {p.relative_to(root)}")
        if p.suffix.lower() in (".py", ".txt", ".json", ".md", ".toml", ".yaml", ".yml", ""):
            text = p.read_text(encoding="utf-8", errors="ignore")
            if SECRET_RE.search(text):
                raise ValueError(f"Phát hiện chuỗi nhạy cảm trong {p.relative_to(root)}")


def stage(out_dir: Path, report_pdf: Path | None = None) -> Path:
    out_dir = out_dir.resolve()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    pkg = out_dir / "vnpt_team"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    shutil.copy2(BACK / "agent.py", pkg / "agent.py")
    _copy_clean_tree(BACK / "harness", pkg / "harness")

    for name in ("Dockerfile", "requirements.txt", "submission.json", "README.md"):
        shutil.copy2(ROUND2 / name, out_dir / name)

    sub = json.loads((out_dir / "submission.json").read_text(encoding="utf-8"))
    if sub.get("agent_import_path") != "vnpt_team.agent:TeamAgent":
        raise ValueError("submission.json không khớp vnpt_team.agent:TeamAgent")

    if report_pdf is not None:
        if not report_pdf.is_file():
            raise FileNotFoundError(f"Không tìm thấy báo cáo: {report_pdf}")
        shutil.copy2(report_pdf, out_dir / "bao_cao_ky_thuat.pdf")

    _scan_secrets(out_dir)

    zip_path = out_dir / "code.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(out_dir.rglob("*")):
            if p == zip_path or not p.is_file():
                continue
            zf.write(p, p.relative_to(out_dir).as_posix())
    return zip_path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description="Đóng gói harness Vòng 2 (code.zip + Docker context)")
    parser.add_argument("--out", default="dist/round2", help="Thư mục xuất gói build (mặc định: dist/round2)")
    parser.add_argument("--report", default="", help="Đường dẫn tới bao_cao_ky_thuat.pdf (bắt buộc khi nộp thật)")
    args = parser.parse_args()
    report = Path(args.report).resolve() if args.report else None
    zip_path = stage(Path(args.out), report)
    print(f"OK staged: {zip_path.parent}")
    print(f"OK zip:    {zip_path} ({zip_path.stat().st_size:,} bytes)")
    print(f"SHA256:    {sha256_file(zip_path)}")
    if report is None:
        print("LƯU Ý: Chưa kèm bao_cao_ky_thuat.pdf — nhớ truyền --report trước khi nộp chính thức!")


if __name__ == "__main__":
    main()
