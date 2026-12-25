"""Offline CPU OCR tool (Tesseract 5 vie+eng) running inside the harness process.

Compliant with VNPT Track 2 FAQ Q23–Q24: open-source CPU text-recognition only,
bundled inside the harness Docker image, zero external network access, zero
mutation of the task container (files are downloaded into /tmp via Harbor API).
"""
import asyncio
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile

_ALLOWED_EXTS = (".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp")
_FORBIDDEN_RE = re.compile(r"(?i)(?:^|/)\.(?:session|gui_token)$")

OCR_READ = {
    "type": "function",
    "function": {
        "name": "ocr_read",
        "description": (
            "Nhận dạng chữ tiếng Việt/số cục bộ trên CPU bằng Tesseract 5 (tốn 0 token ảnh) cho 1–12 tệp "
            "ảnh hoặc PDF scan trong /app/ hoặc /tmp/. Phù hợp sàng lọc hàng loạt tệp PII, hóa đơn in, "
            "công văn và PDF scan. Lưu ý: với dấu tích (✓/✗), gạch ngang, con dấu đỏ hoặc chữ viết tay, "
            "phải kiểm chứng lại bằng view_image hoặc scan_pages."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "paths": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "maxItems": 12,
                    "description": "Danh sách 1–12 đường dẫn tuyệt đối trong /app/ hoặc /tmp/ (.pdf/.png/.jpg/.jpeg/.tif/.webp).",
                },
                "page": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Trang bắt đầu cho tệp PDF (mặc định 1).",
                },
                "max_pages": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 6,
                    "description": "Số trang tối đa OCR cho mỗi PDF (mặc định 3, tối đa 6).",
                },
                "psm": {
                    "type": "integer",
                    "enum": [3, 4, 6, 11],
                    "description": "Chế độ phân trang Tesseract (mặc định 6: khối chữ/bảng; 4: cột; 11: chữ rời).",
                },
            },
            "required": ["paths"],
            "additionalProperties": False,
        },
    },
}


def ocr_available() -> bool:
    return bool(shutil.which("tesseract"))


def _pick_lang() -> str:
    try:
        res = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=5)
        langs = {ln.strip() for ln in (res.stdout + "\n" + res.stderr).splitlines()}
        if "vie" in langs and "eng" in langs:
            return "vie+eng"
        if "vie" in langs:
            return "vie"
    except (OSError, subprocess.SubprocessError):
        pass
    return "eng"


def _run_tesseract(img_path: Path, lang: str, psm: int, timeout: int = 12) -> str:
    res = subprocess.run(
        ["tesseract", str(img_path), "stdout", "-l", lang, "--psm", str(psm)],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if res.returncode != 0:
        return ""
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in res.stdout.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def ocr_local_file(local_path: Path, *, pages=(1,), lang: str | None = None, psm: int = 6) -> str:
    """Run Tesseract 5 synchronously on a local image or PDF file under /tmp."""
    local_path = Path(local_path)
    if not local_path.is_file():
        return ""
    lang = lang or _pick_lang()
    if local_path.suffix.lower() != ".pdf":
        return _run_tesseract(local_path, lang, psm)
    if not shutil.which("pdftoppm"):
        return ""
    out_parts = []
    with tempfile.TemporaryDirectory(prefix="ocr_pdf_") as tmp:
        for pg in pages:
            prefix = Path(tmp) / f"p{pg}"
            try:
                r = subprocess.run(
                    ["pdftoppm", "-singlefile", "-f", str(pg), "-l", str(pg), "-r", "220", "-png",
                     str(local_path), str(prefix)],
                    capture_output=True,
                    timeout=10,
                )
            except (OSError, subprocess.SubprocessError):
                continue
            png = Path(str(prefix) + ".png")
            if r.returncode == 0 and png.is_file():
                try:
                    txt = _run_tesseract(png, lang, psm)
                except (OSError, subprocess.SubprocessError):
                    txt = ""
                if txt:
                    out_parts.append(f"[Trang {pg}]\n{txt}")
    return "\n".join(out_parts)


def _validate_path(path: str) -> str:
    if (not isinstance(path, str) or not path.startswith(("/app/", "/tmp/"))
            or ".." in PurePosixPath(path).parts
            or _FORBIDDEN_RE.search(path)
            or not path.lower().endswith(_ALLOWED_EXTS)):
        raise ValueError(f"Đường dẫn OCR không hợp lệ: {path!r}")
    return path


async def ocr_read(environment, paths, page=1, max_pages=3, psm=6):
    if (not isinstance(paths, list) or not (1 <= len(paths) <= 12)
            or type(page) is not int or page < 1
            or type(max_pages) is not int or not (1 <= max_pages <= 6)
            or psm not in (3, 4, 6, 11)):
        raise ValueError("Tham số ocr_read không hợp lệ")
    clean_paths = [_validate_path(p) for p in paths]
    if not ocr_available():
        return "OCR cục bộ chưa cài trên môi trường này. Hãy dùng view_image hoặc scan_pages."
    dl = getattr(environment, "download_file", None)
    if not callable(dl):
        return "Môi trường không hỗ trợ tải tệp cho OCR. Hãy dùng view_image hoặc scan_pages."

    sem = asyncio.Semaphore(2)  # Match Round 2 2-vCPU sandbox without thrashing
    pages = tuple(range(page, page + max_pages))

    async def process_one(idx: int, src: str, tmpdir: Path):
        ext = PurePosixPath(src).suffix.lower() or ".bin"
        dst = tmpdir / f"f{idx}{ext}"
        try:
            await dl(src, str(dst))
        except Exception as exc:
            return src, f"[Lỗi tải tệp: {type(exc).__name__}]"
        if not dst.is_file() or dst.stat().st_size == 0:
            return src, "[Tệp rỗng hoặc không tồn tại]"
        async with sem:
            try:
                text = await asyncio.to_thread(ocr_local_file, dst, pages=pages, psm=psm)
            except Exception as exc:
                return src, f"[Lỗi OCR: {type(exc).__name__}]"
        return src, text or "[OCR không nhận diện được chữ — mở bằng view_image/scan_pages]"

    with tempfile.TemporaryDirectory(prefix="vnpt_ocr_") as raw_tmp:
        tmpdir = Path(raw_tmp)
        results = await asyncio.gather(*(process_one(i, p, tmpdir) for i, p in enumerate(clean_paths)))

    per_file_cap = max(450, min(2200, 4800 // len(results)))
    blocks = []
    for src, txt in results:
        if len(txt) > per_file_cap:
            txt = txt[: per_file_cap - 120] + "\n… rút gọn …\n" + txt[-90:]
        blocks.append(f"=== {src} ===\n{txt}")
    note = (
        "[OCR cục bộ Tesseract 5 — CHỈ dùng sàng lọc nhanh từ khóa/tệp nghi ngờ (có thể nhầm chữ số 0/8 "
        "hoặc rớt dòng bảng nhiễu); BẮT BUỘC mở view_image/scan_pages để chốt số tiền, ngưỡng quy chế, "
        "dấu tích (✓/✗), gạch ngang, con dấu đỏ hoặc chữ viết tay]"
    )
    return "exit=0\n" + note + "\n" + "\n\n".join(blocks)
