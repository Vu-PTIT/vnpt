# Luồng hoạt động hiện tại của TeamAgent (Harness)

Tài liệu này mô tả chi tiết luồng chạy hiện tại sau khi tách rõ `prompts/` và `tools/` trong [`back/harness/`](../back/harness/).

---

## 1. Sơ đồ tổng quan luồng chạy

```mermaid
flowchart TD
    H["Harbor (track2 run / batch run)"] --> A["back/agent.py · TeamAgent.run()<br/>(timeout 560s, connect VNPT Gateway)"]
    A --> P1["1. Tiền xử lý & Phân loại"]
    P1 --> P1a["policy.classify() -> (domain, family)<br/>policy.outputs() -> danh sách /app/output/..."]
    P1 --> P1b["tools/documents.py · rules()<br/>(trích sẵn tối đa 2 PDF/TXT quy chế)"]
    P1 --> P1c["tools/legacy.py · candidates()<br/>(chỉ bật cho D3 chuyen-du-lieu-cu)"]
    P1 --> P1d["prompts/ · system_prompt(guidance)<br/>tools/ · schemas_for(desktop)"]

    P1a & P1b & P1c & P1d --> L["2. Vòng lặp chính · loop.solve()<br/>(tối đa 24 bước)"]

    L --> C1{"Checkpoint?<br/>(bước 6, 12, 18, 21)"}
    C1 -- Có --> CP["Chèn prompts/system.py · checkpoint_prompt()"]
    C1 -- Không --> M
    CP --> M["policy.choose() chọn model<br/>(v-pro / v-flash / v-swift)"]

    M --> CMP["loop.compact(history)<br/>(giữ tối đa 2 ảnh, cắt output cũ, <= 30k ký tự)"]
    CMP --> G["pacing.gate().request()<br/>(giãn cách 1-12s, retry 429 & 502/503/504)"]
    G --> LOG["Lưu trajectory.json (+ rate_limits.json)<br/>Cập nhật token cho Harbor context"]

    LOG --> B1{"finish_reason == 'length'?"}
    B1 -- Có --> LEN["Nhắc chia nhỏ script, failed=True"] --> L
    B1 -- Không --> B2{"Có tool_calls?"}

    B2 -- Không --> V{"tools/verify.py · verify()<br/>kiểm tra /app/output/..."}
    V -- Lỗi --> VERR["Trả lỗi cho model sửa, failed=True"] --> L
    V -- Hợp lệ --> DONE["Kết thúc lượt -> Harbor thu artifacts & chấm điểm"]

    B2 -- Có --> D["tools/ · dispatch(environment, call)"]
    D --> D1["shell.py · shell()<br/>(lọc cookie/token, chặn lặp lệnh, timeout 45s)"]
    D --> D2["vision.py · view_image() / screen()<br/>(ảnh JPEG/PNG base64, timeout 20-25s)"]
    D1 & D2 --> APP["Nối kết quả tool vào history"] --> L

    L -- Hết 24 bước --> LIM{"verify() đạt & không failed?"}
    LIM -- Có --> TERM["Ghi termination.json (step_limit) -> Kết thúc"]
    LIM -- Không --> ERR["Raise RuntimeError"]
```

---

## 2. Bản đồ thư mục `back/harness/` hiện tại

| Thành phần | Đường dẫn | Vai trò |
|---|---|---|
| **Entry point** | [`back/agent.py`](../back/agent.py) | Kế thừa `BaseAgent` của Harbor, nhận `model_connection` + `VNPTAI_MODELS`, mở `AsyncOpenAI`, đặt `asyncio.timeout(560)` và gọi `solve()`. |
| **Vòng lặp chính** | [`back/harness/loop.py`](../back/harness/loop.py) | Điều phối tối đa 24 bước, nén lịch sử `compact()`, lưu `trajectory.json` / `termination.json`, chống lặp lệnh shell liên tiếp. |
| **Định tuyến** | [`back/harness/policy.py`](../back/harness/policy.py) | `classify()` nhận diện nhóm D1–D6 bằng từ khóa; `choose()` chọn model; `outputs()` tìm đường dẫn `/app/output/...` trong đề. |
| **Kết nối & Pacing** | [`gateway.py`](../back/harness/gateway.py), [`pacing.py`](../back/harness/pacing.py) | Tạo client `timeout=60, retries=0`; khóa tuần tự theo event loop, giãn cách 1–12s theo token, xử lý `429` (`Retry-After`, tối đa 3 lần, dừng nếu chờ > 90s hoặc `insufficient_quota`) và lỗi mạng/502/503/504 (thử lại 1 lần). |
| **Thư mục `prompts/`** | [`back/harness/prompts/`](../back/harness/prompts/) | Tách riêng toàn bộ nội dung chữ gửi cho LLM: `system.py` (`SYSTEM`, `CHECKPOINT`), `criteria.py` (tiêu chí D1–D6), `d1.py`–`d6.py` (focus từng dạng bài), `__init__.py` (`guidance()`). |
| **Thư mục `tools/`** | [`back/harness/tools/`](../back/harness/tools/) | Tách riêng toàn bộ tool & helper chạy trong container: `__init__.py` (`TOOLS`, `schemas_for()`, `dispatch()`), `shell.py`, `vision.py`, `documents.py`, `legacy.py`, `verify.py`. |

---

## 3. Chi tiết từng giai đoạn

### Giai đoạn A — Khởi tạo & Tiền xử lý (trước lượt gọi model đầu tiên)
1. `TeamAgent.run()` lấy `resolved_base_url`, `api_key` từ Harbor và danh sách model từ `VNPTAI_MODELS`.
2. `classify(instruction)` xác định `(domain, family)` (nếu không khớp thì trả về `("general", "")`).
3. `outputs(instruction)` quét các đường dẫn `/app/output/*.{xlsx,json,csv,txt}` xuất hiện trong đề để phục vụ bước tự kiểm tra cuối lượt.
4. Nếu đề có `gui.local` hoặc `DISPLAY=:99`, `schemas_for(desktop=True)` bật thêm tool `screen`; ngược lại chỉ mở `shell` và `view_image`.
5. `tools/documents.py · rules()` tự đọc trước tối đa 2 file quy chế/chính sách nêu đích danh trong đề (bằng `pdftotext -layout -l 6` hoặc `cat`, cắt tối đa 3.500 ký tự/file) và ghép vào message đầu để không bị mất khi `compact()`.
6. Nếu là bài `chuyen-du-lieu-cu` có `bang_ma_chuyen_doi.pdf`, `tools/legacy.py · candidates()` tự giải mã sẵn các bản ứng viên NFC (TCVN3, VNI-Windows, VISCII, CP1258) vào `/tmp/decoded-*` trong container.

### Giai đoạn B — Vòng lặp suy luận & gọi tool (`index = 0..23`)
1. **Nhắc tiến độ (Checkpoint):** Ở các bước `6`, `12`, `18`, `21`, chèn `checkpoint_prompt()` nhắc model dừng khám phá lặp lại và ưu tiên hoàn thành đầu ra.
2. **Chọn model (`policy.choose`):**
   - `v-pro`: khi bước trước lỗi (`failed`), tại bước `checkpoint`, ở nhóm `d5`/`d6`, hoặc bước đầu (`step == 0`) của `d1`/`d3`.
   - `v-flash`: khi không có ảnh mới (`not visual`) ở nhóm `d2`/`d3`.
   - `v-swift`: các bước còn lại (kể cả khi vừa xem ảnh).
3. **Nén hội thoại (`compact`):** Giữ nguyên `system`, đề gốc, tối đa 2 ảnh gần nhất (ảnh cũ thay bằng chuỗi ngắn), rút gọn output tool dài > 700 ký tự ở các bước cũ, và bỏ dần cặp `assistant + tool` cũ nhất khi tổng văn bản vượt 30.000 ký tự.
4. **Gọi LLM & lưu log:**
   - Lượt đầu tiên hoặc ngay sau lỗi đặt `tool_choice="required"`, các lượt khác `"auto"`, `parallel_tool_calls=False`, `max_tokens=3500`, `stream=False`.
   - Ngay khi có phản hồi, ghi nguyên vẹn vào `logs_dir/trajectory.json` (gồm `id`, `model`, `message`, `domain`, `family`, `tokens`).
5. **Thực thi tool (`tools.dispatch`):**
   - Chặn lệnh `shell` giống hệt lệnh liền trước.
   - `shell`: chặn đọc trực tiếp `.session` / `.gui_token` ra stdout, ẩn chuỗi `session=` / `Bearer `, cắt output tối đa 6.000 ký tự, timeout 45s.
   - `view_image`: render trang PDF (`pdftoppm`) hoặc ảnh (`convert`) ra JPEG base64 tối đa 1800px, timeout 25s.
   - `screen`: gọi `http://gui.local:8000/v1/screenshot` (nếu có `/app/.gui_token`) hoặc `import -window root` trên `DISPLAY=:99`, timeout 20s.

### Giai đoạn C — Tự kiểm tra & Bàn giao cho Harbor
1. Khi model dừng (`finish_reason == "stop"` và không còn `tool_calls`), `tools/verify.py · verify()` chạy kiểm tra trong container cho mọi đường dẫn trong `paths`:
   - File tồn tại và khác rỗng.
   - `.json`: parse được bằng `json.loads`.
   - `.xlsx`: mở được ZIP, có `xl/workbook.xml` và không hỏng CRC.
   - `.csv`: đọc được UTF-8, đều số cột giữa mọi dòng.
2. Nếu có lỗi, trả lỗi về cho model sửa trong lượt tiếp theo. Nếu hợp lệ, `solve()` kết thúc.
3. Harbor chạy `verifier.collect` (ví dụ `export-diff > /out/db_diff.jsonl`), thu thập `artifacts` vào `jobs/<batch_id>/<trial>/`, rồi chấm trong container `verifier` riêng (với `examples`) hoặc đóng gói bằng `track2 submit pack` để nộp lên server VNPT (với `public`).
