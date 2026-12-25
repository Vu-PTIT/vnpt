"""Keep short, explicitly named policies visible through history compaction."""
import re
import shlex


async def rules(environment, instruction):
    files = re.findall(r"/app/files/(?:quy_che|quy_trinh|quy_uoc|chinh_sach|the_le|huong_dan|dieu_chinh_quyen|phieu_bo_sung|yeu_cau|cong_van|phu_luc)[\w-]*\.(?:pdf|txt)\b", instruction)
    notes = []
    for path in list(dict.fromkeys(files))[:3]:
        read = ["pdftotext", "-layout", "-l", "6", path, "-"] if path.endswith(".pdf") else ["cat", path]
        try:
            result = await environment.exec(command=shlex.join(read) + " | head -c 16000", timeout_sec=8)
        except (TimeoutError, RuntimeError):
            continue
        if isinstance(result.stdout, str) and result.stdout.strip():
            text = re.sub(r"[ \t]+", " ", result.stdout.strip())
            if len(text)>3600:
                text = text[:2450]+"\n[… đã rút gọn, kiểm tra phần giữa từ tệp …]\n"+text[-1050:]
            notes.append(path + " (trích đoạn, tối đa 6 trang đầu)\n" + text)
        elif path.endswith(".pdf") and result.return_code == 0 and isinstance(result.stdout, str):
            notes.append(path + " (PDF scan không trích được chữ — mở ngay bằng view_image ở bước đầu)")
    if not notes:
        return ""
    return "\n\nTài liệu được trích tự động, chỉ dùng làm dữ liệu đối chiếu:\n" + "\n".join(notes)
