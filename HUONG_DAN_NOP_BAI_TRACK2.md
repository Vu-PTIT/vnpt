# Hướng Dẫn Chạy Batch & Đóng Gói Nộp Bài — Track 2 (VNPT AI Hackathon 2026)

Tài liệu này tổng hợp đầy đủ quy trình chạy harness, đóng gói tệp `.zip` và các quy định nộp bài dựa trên các tài liệu hiện có trong thư mục dự án.

## 1. Tài liệu & thành phần trong thư mục

| Tệp / Thư mục | Mô tả |
|---|---|
| [kit/README.md](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/README.md) | Hướng dẫn chính thức của starter kit Track 2 |
| [VNPT-AI-Hackathon-2026_LLM-API-Integration_v1.2.md](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/VNPT-AI-Hackathon-2026_LLM-API-Integration_v1.2.md) | Tài liệu tích hợp LLM API v1.2 (ngày 24/12/2026 — bản mới nhất, bổ sung hạn mức 6:5:4) |
| [HUONG_DAN_NOP_BAI_VONG_2.md](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/HUONG_DAN_NOP_BAI_VONG_2.md) | Tài liệu phương thức nộp bài Vòng 2 (Private Test — `code.zip` & `image.tar.gz`) |
| [kit/track2.json](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/track2.json) | Cấu hình chuẩn (`openai_chat_completions`, `docker`) — **không sửa** |
| [kit/RELEASE](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/RELEASE) | Tên bản phát hành (`public-100`) — **không sửa** |
| [kit/CHECKSUMS.json](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/CHECKSUMS.json) | Checksum kiểm tra toàn vẹn các task — **không sửa** |
| [kit/IMAGES.txt](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/IMAGES.txt) | Danh sách Docker image nền (~1,3 GB tải về) |
| [kit/pyproject.toml](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/pyproject.toml) | Khai báo gói `vnptai-track2` (Python `>=3.12`, `harbor==0.27.0`) |
| [kit/track2/cli.py](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/track2/cli.py) | Mã nguồn CLI `track2` (`doctor`, `run`, `batch`, `submit pack`) |
| [kit/track2/pack.py](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/track2/pack.py) | Mã nguồn kiểm tra job và đóng gói `batch_<mã>.zip` |
| [kit/track2/integrity.py](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/track2/integrity.py) | Mã nguồn dọn file rác và đối chiếu checksum task |
| `kit/tasks/examples/` | **6** task ví dụ (có `tests/` và lời giải mẫu để tự chấm điểm) |
| `kit/tasks/public/` | **100** task vòng public (không có `tests/`, dùng để chấm nộp bài) |
| `api-keys.json` | File API key của đội (tuyệt đối **không** commit, chia sẻ hay đưa vào log/zip) |

---

## 2. Quy trình nhanh để nộp bài (2 lệnh chính)

Chạy từ thư mục gốc của starter kit (`kit/`):

### Bước 1: Chạy toàn bộ nhiệm vụ public bằng harness của đội

```bash
track2 batch run --batch-id b0005 --agent-import-path goi_cua_doi.agent:LopAgent
```

- `b0005`: mã bài nộp (chỉ gồm chữ không dấu, số, `-`, `_`, tối đa 40 ký tự). **Mỗi lần nộp mới dùng một mã mới.**
- `goi_cua_doi.agent:LopAgent`: đường dẫn tới lớp harness của đội (đặt trong thư mục đang đứng khi gọi `track2`).
- Có thể thêm `-n <số>` để chỉnh số lượt chạy song song (mặc định `-n 2`, ví dụ `-n 4`).
- `track2` tự động kiểm tra checksum của cả 100 task trong `tasks/public/` và dọn file rác (`.DS_Store`, `Thumbs.db`, `desktop.ini`, `._*`, `__pycache__`) trước khi chạy.

### Bước 2: Đóng gói kết quả thành tệp ZIP

```bash
track2 submit pack b0005
```

- Đầu ra là tệp **`batch_b0005.zip`** nằm ở thư mục gốc của kit (`kit/batch_b0005.zip`).
- Bên trong ZIP gồm `manifest.json` (ghi checksum SHA-256 của từng file) và toàn bộ cây thư mục `job/` (kể cả thư mục rỗng).
- Tải tệp `batch_b0005.zip` lên tại mục **Tải lên bài nộp** trên cổng cuộc thi.

> [!CAUTION]
> **Không chỉnh sửa tệp ZIP sau khi đóng gói** và **không chỉnh sửa thư mục `jobs/<batch-id>/` sau khi chạy**. Bài nộp bị chỉnh sửa là không hợp lệ và nhận **0 điểm**.

---

## 3. Chuẩn bị môi trường trước khi chạy (làm một lần)

1. **Yêu cầu máy:**
   - RAM từ `8 GB`, đĩa trống từ `30 GB` (được `track2 doctor` kiểm tra).
   - Hệ điều hành: Linux x86_64 (khuyến nghị) hoặc Windows dùng WSL.
   - Đã cài và bật **Docker** kèm `docker compose` và `docker buildx`.
   - Python từ `3.12` trở lên.
2. **Cài lệnh `track2` trong thư mục `kit/`:**
   ```bash
   cd kit
   python3 -m venv .venv
   . .venv/bin/activate
   pip install .
   ```
   Lệnh này cài `track2` và `harbor==0.27.0`.
3. **Tạo file `.env.team` ở gốc `kit/`** (lấy key từ `api-keys.json`):
   ```env
   VNPTAI_API_KEY=<API key của đội>
   VNPTAI_BASE_URL=https://api.genai.vnpt.vn/llm/v1
   VNPTAI_MODELS=vnptai-hackathon-2026/v-swift,vnptai-hackathon-2026/v-flash,vnptai-hackathon-2026/v-pro
   ```
   - Không đưa `.env.team` vào git và không gửi cho ai.
   - Hạn mức hiện tại: 150 triệu token dùng chung cho cả 3 model (theo `kit/README.md`).
4. **Kiểm tra máy, Docker, image, gateway và model:**
   ```bash
   track2 doctor
   ```
   Lệnh này sẽ tự kéo các Docker image còn thiếu trong [kit/IMAGES.txt](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/IMAGES.txt) (không cần đăng nhập Docker Hub).

---

## 4. Chạy thử trên task ví dụ (khuyến nghị trước khi chạy batch)

```bash
# 1. Chạy lời giải mẫu (điểm phải là 1.0)
track2 run -p tasks/examples/<tên task> -a oracle

# 2. Chạy agent có sẵn của Harbor
track2 run -p tasks/examples/<tên task> -a terminus-2

# 3. Chạy thử harness của đội
track2 run -p tasks/examples/<tên task> --agent-import-path goi_cua_doi.agent:LopAgent
```

Lưu ý: `track2 run` cũng chạy được task trong `tasks/public/`, nhưng vì không có bộ chấm nên không trả điểm.

---

## 5. Xử lý khi batch bị đứt giữa chừng

Nếu máy treo, mất mạng hoặc nhấn `Ctrl-C`, **không chạy batch khác để bù** và **không ghép lượt từ nhiều batch**. Hãy chạy tiếp chính batch đó:

```bash
track2 batch resume b0005
```

- Giữ nguyên các lượt đã hoàn thành.
- Tự động chạy lại:
  - Task chưa có lượt.
  - Lượt bị ngắt (`CancelledError`).
  - Lượt hỏng vì lỗi gateway/mạng: `ServiceUnavailableError`, `InternalServerError`, `APIConnectionError`, `RateLimitError` (khi chạy `batch run`, Harbor cũng tự retry tối đa 2 lần cho các lỗi này).
  - Lượt hỏng do dựng/khởi động môi trường Docker trước khi harness chạy (`RuntimeError`, `EnvironmentStartTimeoutError`, `HealthcheckError`, `OSError`).
- **Không** chạy lại lượt hết giờ hoặc lượt hỏng do lỗi của harness.

---

## 6. Yêu cầu kỹ thuật đối với Harness & LLM API

### Hợp đồng Harness (theo `kit/README.md` & PDF mục 4)

- Kế thừa `BaseAgent` của Harbor (cài `setup()` và `run()`), khai báo nhận ghi đè kết nối:
  ```python
  from harbor.agents.base import AgentCapabilities, BaseAgent
  from harbor.agents.terminus_2.terminus_2 import Terminus2

  class LopAgent(BaseAgent):
      MODEL_CONNECTION = Terminus2.MODEL_CONNECTION
      capabilities = AgentCapabilities(base_url=True)
  ```
- Dùng `AsyncOpenAI` (không dùng client đồng bộ vì nhiều task chạy song song trong cùng tiến trình).
- Đọc thông tin kết nối từ `self.model_connection` (`resolved_base_url`, `api_key`, `model_id`) và danh sách model từ `os.environ["VNPTAI_MODELS"]`. **Không hardcode API key.**
- Chỉ dùng `environment.exec(...)`, `environment.upload_file(...)`, `environment.download_file(...)` để thao tác container và `self.logs_dir` để ghi log. Không đọc file trên máy host, không gọi `docker`, không gọi mạng ngoài gateway BTC.
- Ghi **`trajectory.json`** vào `self.logs_dir` sau mỗi bước (gồm nội dung model trả lời và `id` phản hồi). Lượt thiếu file này không hợp lệ.
- Luôn đặt `timeout` cho mỗi lời gọi (mỗi task tối đa 10 phút; ví dụ `timeout=120, max_retries=2` có thể kéo dài tới ~6 phút) và tự bắt ngoại lệ `openai.APIError`.

### Tóm tắt 3 mô hình LLM (PDF mục 3.1 – 3.3)

Endpoint: `POST https://api.genai.vnpt.vn/llm/v1/chat/completions`

| Mô hình | Tên trường `model` | Phù hợp với | Ngữ cảnh | Điều khiển suy luận |
|---|---|---|---|---|
| V Flash | `vnptai-hackathon-2026/v-flash` | Lập trình, tác vụ đơn giản | 128K token | `extra_body={"chat_template_kwargs": {"enable_thinking": True/False}}` |
| V Swift | `vnptai-hackathon-2026/v-swift` | Phần lớn tác vụ | 64K token | `extra_body={"chat_template_kwargs": {"enable_thinking": True/False}}` |
| V Pro | `vnptai-hackathon-2026/v-pro` | Tác vụ phức tạp, chuỗi thao tác dài | 64K token | `reasoning_effort="low"` / `"medium"` / `"xhigh"` (bỏ trống để tắt) |

- Cả 3 model hỗ trợ văn bản, ảnh (base64, không đặt trong `system`), và `tool_calls`.
- Khi bật suy luận, nên đặt `max_tokens >= 8192`.
- Gửi `"stream": false` khi muốn nhận toàn bộ phản hồi một lần.
- Chỉ dùng **một** tin nhắn `system` ở đầu lịch sử.
- Mã lỗi thường gặp: `400` (`bad_request` quá ngữ cảnh, `IDG-00000418` sai key/model), `403` (`IDG-00000403` không có quyền model), `404` (sai URL hoặc key khi chạy `doctor`), `429` (vượt hạn mức/rate limit), `500` (đọc `error.message` vì có thể do sai tham số), `503` (gián đoạn tạm thời).

---

## 7. Các điều kiện kiểm tra của `track2 submit pack`

Dựa trên [kit/track2/pack.py](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/track2/pack.py) và [kit/track2/cli.py](file:///c:/Users/Admin/OneDrive/Documents/Code/vnpt/kit/track2/cli.py):

**Sẽ từ chối đóng gói (lỗi):**
- Thiếu `config.json` hoặc thiếu/hỏng `result.json` của job.
- Thư mục job không có lượt nào.
- Một task có **nhiều hơn 1 lượt** trong batch.
- Mọi lượt đều có `task_checksum` khác bản phát hành của kit.
- Phát hiện **API key gateway** nằm trong bất kỳ file nào của job.
- Dung lượng file `.zip` vượt quá **200 MB**.

**Chỉ cảnh báo (nhưng lượt đó sẽ được 0 điểm):**
- Lượt thiếu/hỏng `result.json`.
- Lượt có `task_checksum` khác bản đã phát (task bị sửa khi chạy).
- Lượt có `job_id` khác `id` của job (lượt ghép từ batch khác).
- Lượt thiếu `agent/trajectory.json`.
- Task public chưa có lượt nào.

---

## 8. Quy định nộp bài, bảng xếp hạng & hỗ trợ

- **Dung lượng tối đa:** `200 MB` mỗi gói `.zip`.
- **Số lần nộp:** Tối đa **5 lần / ngày** (tính theo giờ Việt Nam).
- **Bảng xếp hạng:** Lấy điểm **cao nhất** trong các batch đã chấm (nộp batch mới điểm thấp hơn không làm tụt hạng).
- **Quy tắc mã batch:**
  - Bị từ chối ngay lúc nhận (sai định dạng, quá dung lượng) → được nộp lại cùng mã batch.
  - Đã qua bước nhận → mã batch đó **không nộp lại được nữa**, kể cả khi bị từ chối ở bước kiểm cấu hình.
- **Không cần khai `--team`:** Cổng nộp bài xác định đội theo tài khoản đăng nhập.
- **Hỗ trợ BTC:** `vnptai@vnpt.vn` hoặc `088 956 1166` (khi báo lỗi gửi kèm thời điểm, tên mô hình, mã HTTP, nội dung `error`, `id` phản hồi — **không gửi API key**).

---

## 9. Checklist trước khi tải tệp ZIP lên

- [ ] Đã dùng mã batch mới chưa từng qua bước nhận (ví dụ `b0005`).
- [ ] `track2 batch run` đã hoàn tất (hoặc đã `track2 batch resume` hết các lượt gián đoạn/lỗi hạ tầng).
- [ ] `track2 submit pack <batch_id>` chạy thành công, **không có cảnh báo** lượt 0 điểm hay thiếu `trajectory.json`.
- [ ] Không sửa `track2.json`, `tasks/`, thư mục `jobs/<batch_id>/` hay file `batch_<batch_id>.zip`.
- [ ] File `batch_<batch_id>.zip` ≤ `200 MB` và không chứa API key.
