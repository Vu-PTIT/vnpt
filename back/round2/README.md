# VNPT Team Harness — Đóng gói Vòng 2 (Private Test)

## Cấu trúc gói nộp (`code.zip`)

- `submission.json` — khai báo `{"agent_import_path": "vnpt_team.agent:TeamAgent"}`
- `vnpt_team/` — mã nguồn harness tự trị (khớp từng byte với `/harness/vnpt_team` trong Docker image)
- `Dockerfile` — Dockerfile dựng image nộp (`linux/amd64`, Python 3.12, `harbor==0.27.0`, `tesseract-ocr` 5 `vie+eng`, `poppler-utils`)
- `requirements.txt` — danh sách thư viện Python (`harbor==0.27.0`, `openai==3.74.1`, `Pillow`)
- `README.md` — hướng dẫn dựng và tự kiểm image
- `bao_cao_ky_thuat.pdf` — báo cáo kỹ thuật tối đa 5 trang (bổ sung trước khi nộp)

## Thành phần mã nguồn mở bên ngoài (khai báo trong `bao_cao_ky_thuat.pdf` theo FAQ Q23–Q24)

| Thành phần | Mục đích | Giấy phép | Ghi chú tuân thủ |
|---|---|---|---|
| `harbor==0.27.0` | Framework chạy agent theo chuẩn Track 2 | Theo phát hành BTC | Cài sẵn trong image |
| `openai==3.74.1` | SDK giao tiếp VNPT LLM Gateway (`AsyncOpenAI`) | Apache-2.0 | Chỉ gọi 3 model VNPT qua gateway BTC |
| `tesseract-ocr` 5 + `tesseract-ocr-vie` + `tesseract-ocr-eng` | Nhận dạng chữ (OCR) cục bộ trên CPU | Apache-2.0 | Đóng sẵn offline trong image, chỉ OCR chữ/số (FAQ Q24) |
| `poppler-utils` (`pdftoppm`, `pdfinfo`) | Chuyển trang PDF sang ảnh cục bộ cho OCR | GPL-2.0 | Chạy CPU offline trong container harness |
| `Pillow` | Thư viện xử lý ảnh Python trên CPU | MIT-CMU | Chạy CPU offline |

## Cách dựng và tự kiểm image (chạy trong Ubuntu WSL / Linux)

1. Chuẩn bị thư mục build sạch và `code.zip` từ gốc dự án:
   ```bash
   python3 back/build_round2.py --out dist/round2 --report path/to/bao_cao_ky_thuat.pdf
   ```

2. Dựng image Docker từ thư mục `dist/round2`:
   ```bash
   cd dist/round2
   docker build --platform linux/amd64 -t vnpt-team-harness:v1 .
   ```

3. Tự kiểm import lớp agent và OCR offline với đúng giới hạn sandbox vòng 2 (`--network none`, `--read-only`, `--user 65534:65534`, 2 vCPU, 4 GB RAM):
   ```bash
   docker run --rm --network none --read-only --user 65534:65534 \
     --tmpfs /tmp:size=1g --tmpfs /work:size=1g -e HOME=/work \
     --cap-drop ALL --security-opt no-new-privileges --memory 4g --cpus 2 \
     -e LITELLM_LOCAL_MODEL_COST_MAP=True --entrypoint python vnpt-team-harness:v1 -c "
   import importlib, importlib.metadata, platform, shutil, subprocess
   from harbor.agents.base import BaseAgent
   m, c = 'vnpt_team.agent:TeamAgent'.split(':')
   cls = getattr(importlib.import_module(m), c)
   assert issubclass(cls, BaseAgent), 'lớp agent phải là lớp con BaseAgent'
   assert shutil.which('tesseract') and shutil.which('pdftoppm'), 'thiếu OCR/Poppler'
   langs = subprocess.check_output(['tesseract', '--list-langs'], text=True)
   assert 'vie' in langs and 'eng' in langs, 'thiếu gói ngôn ngữ vie/eng'
   print('OK', platform.python_version(), 'harbor', importlib.metadata.version('harbor'), 'OCR:vie+eng')
   "
   docker image inspect -f '{{.Architecture}} {{.Config.WorkingDir}}' vnpt-team-harness:v1
   ```

4. Xuất `image.tar.gz` và tính `sha256`:
   ```bash
   docker save vnpt-team-harness:v1 | gzip > image.tar.gz
   sha256sum image.tar.gz code.zip
   ```
