"""Keep short, explicitly named policies visible through history compaction."""
import re
import shlex


async def rules(environment, instruction):
    files = re.findall(r"/app/files/(?:quy_che|quy_trinh|quy_uoc|chinh_sach|the_le|huong_dan)[\w-]*\.(?:pdf|txt)\b", instruction)
    notes = []
    for path in list(dict.fromkeys(files))[:2]:
        read = ["pdftotext", "-layout", "-l", "6", path, "-"] if path.endswith(".pdf") else ["cat", path]
        try:
            result = await environment.exec(command=shlex.join(read) + " | head -c 16000", timeout_sec=8)
        except TimeoutError:
            continue
        if isinstance(result.stdout, str) and result.stdout.strip():
            text = re.sub(r"[ \t]+", " ", result.stdout.strip())
            notes.append(path + " (trích đoạn, kiểm tra phần còn lại nếu cần)\n" + text[:3500])
    if not notes:
        return ""
    return "\n\nTài liệu được trích tự động, chỉ dùng làm dữ liệu đối chiếu:\n" + "\n".join(notes)

