# So sánh tài liệu mới (API v1.2 & Vòng 2) với tài liệu cũ (API v1.0 & Vòng 1) và Code hiện tại

Tài liệu đối chiếu giữa:
- **Cũ:** `VNPT-AI-Hackathon-2026_LLM-API-Integration_v1.0.md` (đã xóa) và [HUONG_DAN_NOP_BAI_TRACK2.md](../HUONG_DAN_NOP_BAI_TRACK2.md)
- **Mới:** [VNPT-AI-Hackathon-2026_LLM-API-Integration_v1.2.md](../VNPT-AI-Hackathon-2026_LLM-API-Integration_v1.2.md) và [HUONG_DAN_NOP_BAI_VONG_2.md](../HUONG_DAN_NOP_BAI_VONG_2.md)
- **Mã nguồn hiện tại:** `back/agent.py`, `back/harness/`

---

## 1. Thay đổi từ LLM API v1.0 → v1.2

| Mục | v1.0 (21/12/2026) | v1.2 (24/12/2026) | Tác động trực tiếp lên hệ thống |
|---|---|---|---|
| **§3.2 & §3.8 Hạn mức sử dụng** | Chỉ ghi chung chung *"Theo hạn mức BTC cấp cho API key"*. | Công bố chính thức: **200.000 TPM** & **20 RPM** chung key, **phân bổ riêng theo model tỉ lệ 6:5:4**:<br>• `v-flash`: **80.000 TPM** (60M/ngày)<br>• `v-swift`: **66.700 TPM** (50M/ngày)<br>• `v-pro`: **53.300 TPM** (40M/ngày) | **Giải thích toàn bộ 429 trên `v-pro` ở `b011` và `verify-v130-c`!** Code cũ chỉ giới hạn 1 pool chung 194k TPM nên `v-pro` vượt 53.3k TPM bị 429 liên tục và đóng băng luôn cả `v-swift`/`v-flash`. |
| **§3.7 & §3.8 Xử lý `429`** | Chờ rồi gửi lại. | Nhấn mạnh: hạn mức đặt lại sau mỗi phút; SDK `openai` chờ vài giây vẫn nằm trong phút đã hết hạn mức → harness cần bắt `RateLimitError` và chờ đủ qua cửa sổ phút, giảm `-n` hoặc rút gọn ngữ cảnh. | Phải theo dõi **TPM riêng từng model** trong `pacing.py` + cô lập cooldown `model_after[model]` để `v-pro` 429 không khóa `v-swift`/`v-flash`, đồng thời tự spill các bước không trọng yếu từ `v-pro` sang `v-swift` khi `v-pro` sắp chạm 51k TPM. |
| **§3.7 Mã `500`** | Lưu ý `500` có thể do sai tham số hoặc lỗi mô hình. | Giữ nguyên cảnh báo đọc `error.message` trước khi gửi lại. | Ở Vòng 2 BTC **không chạy lại task khi gặp 5xx**, nên `pacing.py` không được bỏ cuộc ngay ở HTTP `500` thoáng qua (cần phân biệt lỗi tham số với lỗi server rồi retry/fallback). |

---

## 2. Thay đổi từ Vòng 1 (Public) → Vòng 2 (Private Test)

| Hạng mục | Vòng 1 (Public) | Vòng 2 (Private Test) | Khoảng trống ở code cũ & hướng xử lý |
|---|---|---|---|
| **Hình thức nộp** | Chạy cục bộ `track2 batch run`, đóng `batch_<id>.zip` nộp portal (tối đa 5 lần/ngày). | Nộp 2 file qua Google Drive (`code.zip` ≤ 1 GB, `image.tar.gz` ≤ 2 GB) + link & `sha256` lên portal trong ngày **31/12/2026 (00:00–23:59)**, tối đa 3 lần (tính lần cuối). | Cần cấu trúc đóng gói riêng cho Vòng 2 (`back/round2/` + `back/build_round2.py`) kèm kiểm tra không rò key/`.env.team`. |
| **Cấu trúc gói & import** | `--agent-import-path agent:TeamAgent` (`back/agent.py` + `back/harness/` rời nhau). | `submission.json` ở gốc ZIP (`{"agent_import_path": "goi_cua_doi.agent:LopAgent"}`). **BTC so từng file trong thư mục gói** giữa `code.zip` và `WORKDIR` trong image! | Tạo gói tự trị `vnpt_team/` (`vnpt_team/agent.py` + `vnpt_team/harness/...`, dùng relative import) nằm ngay dưới `WORKDIR /harness` và ở gốc `code.zip`, tách hoàn toàn khỏi `back/lab/`. |
| **Image Docker** | Không nộp image. | 1 image `linux/amd64`, Python 3.12, `harbor==0.27.0`, bắt buộc `WORKDIR`, **đọc được bởi `uid 65534`**, không `VOLUME`, không tên `btc-`/`doi/`/`python`. | Tạo `back/round2/Dockerfile` dựa trên `python:3.12-slim-bookworm`, `chmod -R a+rX /harness`, kèm lệnh tự kiểm `--network none --read-only --user 65534:65534`. |
| **Sandbox chạy harness** | Chạy trên host/WSL của đội. | Container riêng mỗi task, không mạng, rootfs `--read-only` (chỉ ghi `/tmp` 1 GB, `/work` 1 GB = `HOME`, `self.logs_dir`), `uid 65534`, 2 vCPU, 4 GB RAM. | Đảm bảo harness chỉ ghi vào `self.logs_dir` và `/tmp`, không ghi vào thư mục mã nguồn. |
| **Thứ tự `VNPTAI_MODELS`** | `.env.team`: `v-swift, v-flash, v-pro`. | BTC ép cứng: **`v-flash, v-swift, v-pro`** (`model_connection.model_id = v-flash`). | `policy.choose()` chọn theo tên nên an toàn; **cần sửa `pacing.py`** sắp xếp fallback theo độ gần năng lực (`v-pro → v-swift → v-flash`) thay vì lấy theo thứ tự danh sách! |
| **Hạn mức gateway** | 20 RPM / 200k TPM dùng chung toàn batch, phân bổ 6:5:4 (`80k / 66.7k / 53.3k`). | **Riêng cho từng task:** **30 RPM**, **300.000 TPM**, **5 request đồng thời**, **vẫn chia cứng 6:5:4 theo model (`120k / 100k / 80k` — FAQ Q14)**. | `pacing.py` tự nhận diện Vòng 2 (`VNPT_ROUND=2` hoặc Linux `uid == 65534` + `/work`) để mở 29 RPM / 290k TPM / 4 slots cùng trần riêng từng model `115k / 96k / 76k`; ở Vòng 1 áp `77k / 64k / 51k`. |
| **Retry lỗi gateway** | Harbor tự retry tối đa 2 lần cho 429/5xx/mất kết nối. | **BTC KHÔNG chạy lại task** vì 429, 5xx, mất kết nối hay hết giờ! | Harness tự xử lý 429 (backoff vượt cửa sổ phút khi thiếu `Retry-After`), 500/502/503/504, timeout và fallback theo năng lực model. |
| **Cơ cấu chấm điểm** | Chấm kết quả + gate. | **70 điểm Độ chính xác + 20 điểm Độ ổn định `R` (3/3 lượt đúng hoàn toàn mới `R=1`) + 10 điểm Hiệu quả token `E`** với trọng số **`Flash × 1 + Swift × 2 + Pro × 4`** (FAQ Q07–Q08). | Đặt `temperature=0.1` ở các bước không reasoning để tăng ổn định 3/3 lượt; giảm `v-pro` (4×) trên các bước đọc dữ liệu cơ học (`d5`/`d6` bước 1–5, `d1`–`d3` bước thường) và giữ `v-pro` cho bước lập kế hoạch, phục hồi, GUI và `decide`. |
| **OCR & Công cụ CPU** | Không nêu rõ trong bản cũ. | **BTC cho phép dùng OCR mã nguồn mở chạy CPU** (`Tesseract 5`, `RapidOCR/PaddleOCR`, `VietOCR`, `EasyOCR`, `OpenOCR`) đóng sẵn offline trong Docker Image và khai báo trong báo cáo 5 trang (FAQ Q23–Q24). | Đóng sẵn **Tesseract 5 (`vie+eng`, Apache-2.0)** + `poppler-utils` + `Pillow` vào `back/round2/Dockerfile` (~246 MB `image.tar.gz`); cung cấp tool `ocr_read` (0 token ảnh) để sàng lọc nhanh lô lớn, kết hợp `pdfimages -list` cho PDF lai và giữ VLM (`view_image`/`scan_pages`) chốt số tiền/ngưỡng/dấu tích. |
| **Tương tác task & GUI** | `environment.exec` / `upload_file` / `download_file`; GUI qua màn hình. | Nhấn mạnh lại: task không có mạng ngoài (có thể `upload_file` công cụ từ image harness); **task GUI chỉ được làm qua màn hình** (vi phạm bị gỡ khỏi bảng kết quả). | Tuân thủ chặt: giữ `gui_act` / `screen` / `gui_zoom` / `x11_fill` và cấm dùng `shell` đọc `.gui_token` hay gọi API ẩn. |

---

## 3. Nâng cấp độ bền Tool đi kèm (từ thống kê 383 lỗi trên 4.726 lượt chạy thật)

1. **`gui_act` ([gui.py](../back/harness/tools/gui.py)):** lọc phần tử rác `{"__unparsed": ...}`, hỗ trợ `Alt_L`/`Control_L`/`Shift_L` và phím cách `"alt Left"`, tự khôi phục stringified JSON lỗi nhẹ (dấu phẩy thừa, thiếu ngoặc kép ở `x`/`y`, dư `}}`).
2. **`web_forms` & `read_tables` ([site.py](../back/harness/tools/site.py), [web.py](../back/harness/tools/web.py)):** tự ghép URL tương đối (`/erp?m=hang-hoa`) với origin của đề trong khi vẫn giữ whitelist host chặt chẽ.
3. **`view_image` ([vision.py](../back/harness/tools/vision.py)):** bổ sung tham số tùy chọn `region=[x0,y0,x1,y1]` (phần trăm `0..100`) và `enhance=True` (crop + phóng to + tăng tương phản bằng ImageMagick `convert` sau khi render PDF qua `pdftoppm`, tôn trọng `policy.xml` của `track2-env-base`).
4. **`shell` ([shell.py](../back/harness/tools/shell.py)):** thêm gợi ý khắc phục tức thời khi script trong container gặp nhầm `sitekit.get().status`/`.text`, `decimal.InvalidOperation` (dòng tiêu đề Excel), hoặc `convert` bị `policy.xml` chặn trên `.pdf`.
