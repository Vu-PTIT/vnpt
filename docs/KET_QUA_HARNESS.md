# Kết quả đo TeamAgent trên ví dụ

Các lượt dưới đây dùng nhiều phiên bản trong quá trình chỉnh sửa. Không gộp thành điểm batch. Kết quả public chưa biết. Trạng thái ok chỉ có nghĩa là không có exception. step_limit là dừng khi hết bước sau khi kiểm tra tệp. Token là tổng usage của các phản hồi ghi được trong trajectory.

| Job | Nhóm | Reward | Bước | Token | 429 | Trạng thái |
|---|---|---:|---:|---:|---:|---|
| harness-v2-a | D2 | 1.0 | 4 | 7423 | 0 | ok |
| harness-v2-a | D4 | 1.0 | 18 | 54510 | 0 | ok |
| harness-v2-b | D1 | 0.0 | 11 | 68711 | 0 | APITimeoutError |
| harness-v2-b | D4 | 1.0 | 5 | 10458 | 0 | ok |
| harness-v2-c | D3 | 0.0 | 24 | 192512 | 2 | RuntimeError |
| harness-v2-c | D5 | 1.0 | 24 | 166798 | 0 | RuntimeError |
| harness-v2-c | D6 | 0.0 | 19 | 97276 | 0 | ok |
| harness-v2-d | D1 | 0.125 | 24 | 181025 | 0 | ok |
| harness-v2-d | D3 | 0.0 | 24 | 183360 | 0 | RuntimeError |
| harness-v2-e | D6 | 0.0 | 15 | 94033 | 0 | ok |
| harness-v2-f | D3 | 1.0 | 24 | 195871 | 0 | ok |
| harness-v2-g | D6 | 1.0 | 24 | 162408 | 0 | step_limit |
| harness-v2-h | D1 | 0.375 | 23 | 191005 | 0 | ok |

Tổng 1605390 token ghi nhận, 2 phản hồi 429.

## Nhận xét

- D1 tăng từ 0 qua 0,125 tới 0,375. Lượt h đúng 3/4 câu, còn sai doanh số thuần. Cần đối chiếu khoản hoàn theo ngày khóa sổ, phí giao hàng và tổng từng dòng.
- D2 đạt 1,0 trong 4 bước. D4 đạt 1,0 ở cả hai lượt, giảm từ 18 xuống 5 bước sau khi đổi công cụ ảnh.
- D3 gặp 2 lần 429 trong job c, sau đó tiếp tục nhưng hết bước. Lượt f đạt 1,0 khi có công cụ chuẩn bị bản giải mã.
- D5 đạt 1,0 theo verifier trong job c nhưng có RuntimeError vì hết bước. Đã sửa cách kết thúc sau đó và kiểm tra bằng unit test, chưa chạy lại D5.
- D6 trượt điều kiện không gây tác động phụ ở c và e. Lượt g đạt 1,0, có termination.json vì chạm 24 bước. Cần đo lại độ ổn định của các thao tác ghi.
- Đã chạy trực tiếp các ví dụ trong Docker. Chưa có đối chứng cùng phiên bản trên cả bộ, chưa chạy batch chính thức. Thử nghiệm không xác định ngưỡng giới hạn gateway.

Tạo lại bảng từ thư mục back bằng lệnh sau khi còn job cục bộ.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m lab.report harness-v2-a harness-v2-b harness-v2-c harness-v2-d harness-v2-e harness-v2-f harness-v2-g harness-v2-h
```
