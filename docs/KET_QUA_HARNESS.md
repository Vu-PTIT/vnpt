# Báo cáo Kết quả Harness & Mức tiêu thụ Token (Hạn mức 150M)

Tài liệu tổng hợp toàn bộ kết quả đo `TeamAgent` trên bộ ví dụ và theo dõi mức tiêu thụ token thực tế so với **hạn mức 150.000.000 token (150M)** dùng chung cho cả 3 model (`v-pro`, `v-swift`, `v-flash`).

---

## 1. Tổng quan ngân sách Token (so với hạn mức 150.000.000)

| Hạng mục | Số lượt | Token ghi nhận | Tỷ lệ / 150M | Ghi chú |
|---|---:|---:|---:|---|
| Đợt `harness-v2-a` → `harness-v2-h` *(lịch sử)* | 13 | 1.605.390 | 1,07% | 2 phản hồi 429; thư mục job cũ đã được dọn |
| Đợt chạy thử `b0001` *(lịch sử trước khi dọn)* | 3 | 156.449 | 0,10% | `s0100` (66.166) + `s0101` (88.426) + `s0103` (1.857) |
| Đợt kiểm chứng mới `2026-12-23__*` *(còn trên đĩa)* | 7 | 673.903 | 0,45% | 648.058 input + 25.845 output; 6/6 ví dụ đạt **1.0** |
| **Tổng đã ghi nhận trong các job** | **23** | **2.435.742** | **1,62%** | **~2,44M token** |
| **Ước tính còn lại** | — | **~147.564.258** | **98,38%** | **~147,56M token** |

> **Lưu ý:** Số liệu trên tính từ `trajectory.json` / `result.json` của các job. Lượng tiêu thụ thực tế trên VNPT Gateway có thể cao hơn một phần nhỏ do các lần gọi thử API trực tiếp (`VNPT.md`), `track2 doctor`, hoặc các request lỗi mạng/429 không trả về `usage`.

### Dự toán cho 1 batch 100 bài `public`
- **Chi phí thực đo cho 6 bài đạt 1.0 (D1–D6):** `461.686` token → trung bình **~76.948 token / bài**.
- **Ước tính 1 batch 100 bài `public`:**
  - Kịch bản trung bình (~77K–100K/bài): **~7,7M – 10M token** (~5%–6,7% hạn mức).
  - Kịch bản nặng (nhiều bài GUI/ảnh/retry, ~150K/bài): **~15M token** (~10% hạn mức).
- Với **~147,5M token còn lại**, ngân sách vẫn đủ chạy an toàn khoảng **9 – 15 batch 100 bài**.

---

## 2. Đợt kiểm chứng mới nhất (đạt 6/6 điểm `1.0`)

Tất cả 7 job dưới đây hiện còn đầy đủ trong [`kit/jobs/`](../kit/jobs/). Riêng 6 lượt cuối của D1–D6 đều đạt **1.0** (`F=1, G=1, P=1.0`), **0 exception**, không chạm `step_limit`.

| Job | Nhóm | Reward | Bước | Input | Output | Tổng Token | Thời gian | Trạng thái |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `2026-12-23__02-59-00` | D1 | **1.0** | 10 | 47.731 | 2.175 | 49.906 | 3m24s | ok |
| `2026-12-23__03-03-08` | D5 *(vòng 1)* | 0.0 | 25 | 203.889 | 8.328 | 212.217 | — | ok *(gửi trùng thư, đã sửa)* |
| `2026-12-23__03-20-37` | D5 *(vòng 2)* | **1.0** | 23 | 164.269 | 4.985 | 169.254 | 3m55s | ok |
| `2026-12-23__03-25-15` | D2 | **1.0** | 6 | 11.875 | 1.427 | 13.302 | 0m58s | ok |
| `2026-12-23__03-26-51` | D3 | **1.0** | 14 | 99.416 | 4.960 | 104.376 | 2m20s | ok |
| `2026-12-23__03-29-51` | D4 | **1.0** | 4 | 8.103 | 474 | 8.577 | 0m52s | ok |
| `2026-12-23__03-31-22` | D6 | **1.0** | 18 | 112.775 | 3.496 | 116.271 | 3m16s | ok |
| **Tổng đợt mới** | **7 lượt** | **6/6 đạt 1.0** | — | **648.058** | **25.845** | **673.903** | — | — |

### Phân bổ token theo model (trong đợt mới `673.903` token)

| Model | Token | Tỷ trọng |
|---|---:|---:|
| `v-pro` | 535.639 | 79,5% |
| `v-swift` | 126.369 | 18,8% |
| `v-flash` | 11.895 | 1,8% |

> **Gợi ý tối ưu token nếu cần chạy nhiều batch:** D5 (`169K`) và D6 (`116K`) chiếm phần lớn `v-pro` do ngữ cảnh dài qua 18–23 bước. Khi chạy 100 bài public, cấu hình hiện tại vẫn rất an toàn trong hạn mức 150M.

---

## 3. Lịch sử các đợt trước (`harness-v2-a` → `harness-v2-h`)

Các lượt dưới đây thuộc giai đoạn tinh chỉnh ban đầu (tổng **1.605.390 token**, 2 phản hồi `429`):

| Job | Nhóm | Reward | Bước | Token | 429 | Trạng thái |
|---|---|---:|---:|---:|---:|---|
| harness-v2-a | D2 | 1.0 | 4 | 7.423 | 0 | ok |
| harness-v2-a | D4 | 1.0 | 18 | 54.510 | 0 | ok |
| harness-v2-b | D1 | 0.0 | 11 | 68.711 | 0 | APITimeoutError |
| harness-v2-b | D4 | 1.0 | 5 | 10.458 | 0 | ok |
| harness-v2-c | D3 | 0.0 | 24 | 192.512 | 2 | RuntimeError |
| harness-v2-c | D5 | 1.0 | 24 | 166.798 | 0 | RuntimeError |
| harness-v2-c | D6 | 0.0 | 19 | 97.276 | 0 | ok |
| harness-v2-d | D1 | 0.125 | 24 | 181.025 | 0 | ok |
| harness-v2-d | D3 | 0.0 | 24 | 183.360 | 0 | RuntimeError |
| harness-v2-e | D6 | 0.0 | 15 | 94.033 | 0 | ok |
| harness-v2-f | D3 | 1.0 | 24 | 195.871 | 0 | ok |
| harness-v2-g | D6 | 1.0 | 24 | 162.408 | 0 | step_limit |
| harness-v2-h | D1 | 0.375 | 23 | 191.005 | 0 | ok |

---

## 4. Lệnh tạo lại bảng báo cáo từ các job hiện có

Chạy từ thư mục `back/`:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m lab.report 2026-12-23__02-59-00 2026-12-23__03-03-08 2026-12-23__03-20-37 2026-12-23__03-25-15 2026-12-23__03-26-51 2026-12-23__03-29-51 2026-12-23__03-31-22
```
