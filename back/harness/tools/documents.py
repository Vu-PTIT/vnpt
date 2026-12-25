"""Keep short, explicitly named policies visible through history compaction."""
import re
import shlex


async def _pdf_pages(environment, path):
    try:
        info = await environment.exec(command=shlex.join(["pdfinfo", path]), timeout_sec=5)
    except (TimeoutError, RuntimeError):
        return None
    if not info.return_code and isinstance(info.stdout, str):
        m = re.search(r"(?m)^Pages:\s*(\d+)\b", info.stdout)
        if m:
            return int(m.group(1))
    return None


async def rules(environment, instruction):
    files = re.findall(
        r"/app/files/(?:[\w-]+/)?(?:quy_che|quy_trinh|quy_uoc|quy_dinh|noi_quy|dieu_khoan|"
        r"chinh_sach|the_le|huong_dan|dieu_chinh_quyen|phieu_bo_sung|phieu_thay_doi|"
        r"yeu_cau|cong_van|phu_luc|danh_muc_loai_tru|bang_loai_tru|danh_sach_quyet_dinh|"
        r"thong_bao|bien_ban_kiem_ke|van_ban|hop_dong)[\w-]*\.(?:pdf|txt)\b",
        instruction,
    )
    notes = []
    for path in list(dict.fromkeys(files))[:4]:
        read = ["pdftotext", "-layout", "-l", "6", path, "-"] if path.endswith(".pdf") else ["cat", path]
        try:
            result = await environment.exec(command=shlex.join(read) + " | head -c 16000", timeout_sec=8)
        except (TimeoutError, RuntimeError):
            continue
        if isinstance(result.stdout, str) and result.stdout.strip():
            text = re.sub(r"[ \t]+", " ", result.stdout.strip())
            if len(text) > 3600:
                text = text[:2450] + "\n[… đã rút gọn, kiểm tra phần giữa từ tệp …]\n" + text[-1050:]
            notes.append(path + " (trích đoạn, tối đa 6 trang đầu)\n" + text)
        elif path.endswith(".pdf") and result.return_code == 0 and isinstance(result.stdout, str):
            # Never substitute noisy CPU OCR for scanned policy PDFs (0/8 or threshold misreads);
            # report exact page count via pdfinfo so VLM inspects pixels directly.
            n_pages = await _pdf_pages(environment, path)
            pg_note = f", {n_pages} trang" if n_pages else ""
            notes.append(
                path + f" (PDF scan{pg_note} không trích được chữ — mở ngay bằng view_image/scan_pages ở bước đầu)"
            )
    if not notes:
        return ""
    return "\n\nTài liệu được trích tự động, chỉ dùng làm dữ liệu đối chiếu:\n" + "\n".join(notes)
