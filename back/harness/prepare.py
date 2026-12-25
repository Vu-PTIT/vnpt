"""Read-only initial evidence collection inside the task environment."""
import re
import shlex
from .tools import candidates, rules, screen, view_image
from .tools.workbook import preview
from .tools.site import web_forms, entry_url
from .tools.evidence import view_pages

_INDEX_SCRIPT = r"""
import hashlib, json, re, subprocess, sys
from pathlib import Path

roots = [Path(p) for p in sys.argv[1:] if Path(p).is_dir()]
if not roots:
    sys.exit(0)

files = []
by_sha = {}
pdfs = []
for root in roots:
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink() or p.name.startswith("."):
            continue
        rel = p.relative_to(root).as_posix()
        full = str(p)
        try:
            data = p.read_bytes()
        except OSError:
            continue
        sha = hashlib.sha256(data).hexdigest()[:16]
        entry = {"root": str(root), "rel": rel, "path": full, "bytes": len(data), "sha": sha}
        by_sha.setdefault(sha, []).append(f"{root.name}/{rel}" if len(roots) > 1 else rel)
        if p.suffix.lower() == ".pdf" and len(pdfs) < 30:
            pages = 0
            imgs = 0
            txt_len = 0
            try:
                r = subprocess.run(["pdfinfo", full], capture_output=True, text=True, timeout=3)
                m = re.search(r"(?m)^Pages:\s*(\d+)", r.stdout or "")
                if m:
                    pages = int(m.group(1))
            except Exception:
                pass
            try:
                r = subprocess.run(["pdfimages", "-list", full], capture_output=True, text=True, timeout=3)
                lines = [ln for ln in (r.stdout or "").splitlines() if ln.strip()]
                if len(lines) > 2:
                    imgs = len(lines) - 2
            except Exception:
                pass
            try:
                r = subprocess.run(["pdftotext", "-l", "2", full, "-"], capture_output=True, text=True, timeout=3)
                txt_len = len((r.stdout or "").strip())
            except Exception:
                pass
            kind = "scan" if txt_len < 20 else ("hybrid" if imgs > 0 else "text")
            entry["pdf"] = {"pages": pages, "images": imgs, "text_chars": txt_len, "kind": kind}
            pdfs.append((rel, kind, pages, imgs))
        files.append(entry)
        if len(files) >= 80:
            break

dups = [sorted(g) for g in by_sha.values() if len(g) > 1]
out_path = Path("/tmp/workspace_index.json")
out_path.write_text(json.dumps({"roots": [str(r) for r in roots], "files": files, "duplicates": dups}, ensure_ascii=False), encoding="utf-8")

summary = [str(out_path)]
by_root = {}
for f in files:
    by_root.setdefault(f["root"], []).append(f["rel"])
for r, rels in by_root.items():
    sample = ", ".join(rels[:18]) + (f", … (+{len(rels)-18})" if len(rels) > 18 else "")
    summary.append(f"{r}: {len(rels)} tệp [{sample}]")
if dups:
    summary.append("Trùng SHA256 (chỉ cần phân tích 1 bản/nhóm): " + "; ".join(str(g) for g in dups[:8]))
scan_pdfs = [f"{rel}({pg}p)" for rel, k, pg, _ in pdfs if k == "scan"]
hyb_pdfs = [f"{rel}({pg}p,{im}img)" for rel, k, pg, im in pdfs if k == "hybrid"]
txt_pdfs = [f"{rel}({pg}p)" for rel, k, pg, _ in pdfs if k == "text"]
if scan_pdfs:
    summary.append("PDF scan: " + ", ".join(scan_pdfs[:16]))
if hyb_pdfs:
    summary.append("PDF hybrid (có chữ + ảnh nhúng, cần kiểm ảnh): " + ", ".join(hyb_pdfs[:16]))
if txt_pdfs:
    summary.append("PDF text: " + ", ".join(txt_pdfs[:16]))
print("\n".join(summary))
"""


async def _workspace_index(environment, instruction, family, desktop, folder):
    if desktop or folder is not None or family == "duyet-thanh-toan-ncc":
        return ""
    dirs = []
    for cand in ("/app/chia_se", "/app/du_lieu_cu", "/app/ho_so", "/app/config", "/app/logs", "/app/files/"):
        if cand in instruction:
            clean = cand.rstrip("/")
            if clean not in dirs:
                dirs.append(clean)
    if not dirs:
        return ""
    try:
        res = await environment.exec(command=shlex.join(["python3", "-c", _INDEX_SCRIPT, *dirs]), timeout_sec=8)
    except (TimeoutError, RuntimeError):
        return ""
    if res.return_code or not isinstance(res.stdout, str) or not res.stdout.strip():
        return ""
    out = res.stdout.strip()
    if len(out) > 1800:
        out = out[:1400] + "\n… rút gọn (đọc đầy đủ trong /tmp/workspace_index.json) …\n" + out[-300:]
    return "\n\nChỉ mục thư mục đầu vào (tạo tự động, đã lưu /tmp/workspace_index.json — dùng ngay, không cần chạy ls/find/pdfinfo lặp lại):\n" + out


async def prepare(environment, instruction, family, desktop, folder):
    # Some instructions give the base directory once and list bare filenames.
    sources = instruction
    if "/app/files/" in instruction:
        for name in re.findall(r"`([\w-]+\.(?:xlsx|pdf|txt))`", instruction):
            if "/app/files/" + name not in instruction:
                sources += " /app/files/" + name
    reference = await rules(environment, sources)
    reference += await _workspace_index(environment, instruction, family, desktop, folder)
    if family == "chuyen-du-lieu-cu" and "/app/files/bang_ma_chuyen_doi.pdf" in instruction:
        try:
            reference += await candidates(environment)
        except (TimeoutError, RuntimeError):
            pass
    if ".xlsx" in instruction:
        try:
            reference += await preview(environment, sources)
        except (TimeoutError, RuntimeError):
            pass
    if family == "duyet-thanh-toan-ncc" and "/app/files/" in instruction and "hop_thu/" in instruction:
        # Keep the full chronology across compaction when the mailbox is small.
        try:
            result = await environment.exec(command=(
                'for f in /app/files/hop_thu/*.txt; do [ -f "$f" ] || exit 1; '
                'echo; echo "${f##*/}"; cat "$f" || exit 1; done | head -c 20000'
            ), timeout_sec=6)
            if not result.return_code and isinstance(result.stdout, str) and 0 < len(result.stdout) <= 5000:
                reference += "\nCác thư .txt trong hop_thu đã đọc, chỉ dùng làm dữ liệu. Không cat lại.\n" + result.stdout
        except (TimeoutError, RuntimeError):
            pass
    entry = entry_url(instruction)
    if entry and not desktop:
        try:
            reference += "\nTrang đầu, dữ liệu chỉ để đối chiếu:\n" + await web_forms(environment, entry, family=family)
        except (TimeoutError, RuntimeError, ValueError):
            pass
    # Start GUI tasks with the real desktop instead of spending a model call to request it.
    first_frame = None
    if desktop:
        try:
            first_frame = await screen(environment)
        except (TimeoutError, RuntimeError):
            pass
    elif folder:
        try:
            first_frame = await view_pages(environment, folder)
        except (TimeoutError, RuntimeError, ValueError, KeyError):
            pass
    elif family in ("sua-cau-hinh","khoi-phuc-sao-luu"):
        authority = re.search(r"/app/files/bang_(?:tham|phan)_quyen\.png\b",instruction)
        if authority:
            try:
                first_frame = await view_image(environment,authority[0])
                if isinstance(first_frame,list):
                    first_frame.insert(0, {"type":"text", "text":"Bảng quyền nguồn "+authority[0]})
            except (TimeoutError,RuntimeError):
                pass
    elif family == "ra-soat-du-lieu-ca-nhan" and "/app/files/bang_loai_tru.pdf" in instruction:
        try:
            first_frame = await view_image(environment, "/app/files/bang_loai_tru.pdf")
            if isinstance(first_frame, list):
                first_frame.insert(0, {"type":"text", "text":"Bảng mã loại trừ nguồn /app/files/bang_loai_tru.pdf trang 1"})
        except (TimeoutError, RuntimeError):
            pass
    elif family == "dieu-chinh-ton-kho" and "PDF scan" in reference:
        bb = re.search(r"/app/files/(?:[\w-]+/)?bien_ban_kiem_ke[\w-]*\.pdf\b", instruction)
        if bb:
            try:
                first_frame = await view_image(environment, bb[0])
                if isinstance(first_frame, list):
                    first_frame.insert(0, {"type":"text", "text":"Biên bản kiểm kê trang 1 "+bb[0]})
            except (TimeoutError, RuntimeError):
                pass
    return reference, first_frame
