# Kiểm tra harness 1.3.0 trên Track 2

## Đọc các lượt chạy cũ

Đọc `kit/jobs/<job>/result.json` để lấy số bài đã chạy và lỗi cuối cùng. Đếm phản hồi 429 trong `agent/rate_limits.json` của từng trial. Số 429 có thể gồm nhiều lần chờ trong một bài. Thiếu thư mục b0008.

| Job | Song song | Đã chạy | Lỗi cuối | Hết giờ agent | Lỗi API hoặc kết nối | 429 |
|---|---:|---:|---:|---:|---:|---:|
| b0004 | 2 | 100 | 24 | 0 | 1 | 47 |
| b0005 | 4 | 100 | 34 | 17 | 12 | 143 |
| b0006 | 3 | 8 | 0 | 0 | 0 | 1 |
| b0007 | 3 | 100 | 15 | 4 | 1 | 106 |
| b0009 | 2 | 11 | 3 | 0 | 1 | 39 |
| b0010 | 2 | 100 | 24 | 13 | 8 | 671 |
| b011 | 4 | 100 | 25 | 25 | 0 | 553 |

b0006 và b0009 dừng giữa chừng. Ở b0010, 8 bài lỗi API chưa ghi được bước đầu. Trong b011, một số bài D5 mất trên 350 giây chờ model. Tăng trần bước không giải quyết được thời gian chờ. Chạy thử từng bài với `-n 1` để đo riêng. Các tiến trình Track 2 độc lập không dùng chung bộ giới hạn tốc độ.

## Thay đổi

- Agent vẫn có 560 giây, bắt đầu với 28 lượt. Chỉ mở rộng khi còn thời gian và có tiến triển, thông thường tối đa 44 lượt. Riêng đơn hàng B2B có thể thêm 8 lượt khi chưa quá 360 giây, đã có lệnh dùng helper ghi trả exit=0 gần đây và các bước khác vẫn có tiến triển. exit=0 không xác nhận giao dịch. Tính lại thời gian trước lúc gửi yêu cầu, tính cả tốc độ bốn lượt gần nhất. Dành 18 giây cuối cho kiểm tra. Sau hai lỗi mạng liên tiếp có thể đổi sang model khác trong danh sách được cấp. 429 vẫn phải chờ.
- Giữ đề, nguồn ngắn, ghi chú, đường dẫn tạm và tối thiểu hai lượt trao đổi gần nhất. Nhận diện lệnh trả lại cùng dữ liệu, kể cả khi đổi tiêu đề. So sánh thao tác GUI sau chuẩn hóa và theo trạng thái màn hình. Không chạy một phần phản hồi bị cắt, JSON sai hoặc nhiều lệnh trong một phản hồi.
- Prompt tách theo GUI, web, PDF, Excel và nghiệp vụ. Dùng `scan_pages` cho tối đa bốn trang, `sheetkit.rows` để giữ cột trống đúng vị trí, `sitekit.inspect_many` và `sitekit.mail_bundle` cho lô trang hoặc thư thuộc phạm vi đề. Các hàm đọc không tự gửi biểu mẫu.
- Kiểm tra số dòng thanh toán theo đề, đối chiếu nguồn và bản sao trong bài phân loại tài liệu. Giữ bước kiểm tra sau giao dịch. Kiểm tra định dạng không chứng minh mọi nghiệp vụ đều đúng.

## Chạy lại

Từ thư mục `back` trên Windows, chạy `.venv/Scripts/python.exe -X utf8 -m unittest discover -s tests`. Trong Ubuntu WSL, dùng `~/.venvs/vnpt-track2/bin/python tests/offline_container.py` với Docker đã có image base đúng digest. Test này dùng mạng loopback nội bộ, không gọi gateway.

Để thử một bài thật, chạy trong WSL từ `kit`. Lệnh dùng quota của đội. Kết quả public không có điểm tại máy.

```bash
python3 ../back/launch_track2.py run -p tasks/public/d5.don-hang-b2b.s0101 -n 1 --agent-import-path agent:TeamAgent
```

## Đối chiếu Docker

Thời gian là `elapsed_s` tại phản hồi cuối trong trajectory, không gồm khởi động Docker. Các lượt thử dùng cùng mã bài với b0010. Khác biệt về tải gateway, model và mức song song có thể ảnh hưởng kết quả. Các lượt chạy trong khi phát triển có thay đổi mã giữa các lần thử.

| Bài | b0010 | Job thử lại | Bước | Giây | Kết quả |
|---|---|---|---:|---:|---|
| d2.duyet-thanh-toan-ncc.s0102 | RuntimeError | verify-v130-a | 19 | 255,2 | Đã đối chiếu đủ 12 dòng với Excel, thư và quy chế. 8 duyệt, 4 từ chối, tổng 376.250.000 đồng |
| d4.xem-bao-cao.s0100 | AgentTimeoutError | verify-v130-a | 14 | 94,8 | Agent báo màn hình xác nhận lưu. Tính lại tỷ suất từ số đã đọc được 43,41% |
| d6.hoan-tien.s0106 | APITimeoutError | verify-v130-a | 13 | 100,1 | Một phiếu hoàn trong db_diff, số tiền 1.290.000 đồng khớp báo cáo |

Lượt thử ban đầu `2026-12-25__14-12-17` chạm trần 44 bước, CSV D2 đủ dòng nhưng có sai nội dung. Sau đó bổ sung nguồn vào ngữ cảnh đầu. Lượt `2026-12-25__14-14-39` hết bước ở D5, không có giao dịch. Hai lượt đầu chạy ở hai tiến trình có thời gian chồng nhau. Ba bài trong `verify-v130-a` chạy tuần tự không gặp 429. Sau lượt này đã bổ sung điều kiện dừng khi agent đọc lại tệp cục bộ và xác minh thành công.
