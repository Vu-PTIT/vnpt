# Đánh giá b0004 và harness 0.5.0

Điểm do người dùng báo. Trạng thái ok trong [bảng 100 bài](B0004_AUDIT.csv) chỉ có nghĩa là kết thúc bình thường. Không thể tính điểm chính thức từ trạng thái này.

| Chỉ số | b0003 | b0004 |
|---|---:|---:|
| Điểm | 26,4 | 34 |
| Lỗi thực thi | 39 | 24 |
| Chạm trần bước | 39 | 42 |
| Cảnh báo giao dịch lệch | 11 | 13 |

## Dấu hiệu trong log

- D1 đến D6 lần lượt có 3, 2, 3, 1, 9, 6 lỗi. D5 và D6 chiếm 15/24. Có 23 RuntimeError và một APITimeoutError. Chạm trần bước có thể trùng với lỗi hoặc kết thúc bình thường.
- Có 47 lần HTTP 429 ở 31 bài. Đếm phản hồi model cho thấy Pro 1.131, Swift 1.054, Flash 406. Log không cho biết lựa chọn nào đạt điểm cao nhất.
- Cột duplicates đếm lượt gọi sau lần đầu có cùng tên công cụ và tham số trong một bài, bỏ note và thứ tự khóa. Trong 217 lượt trùng, gui_act chiếm 160 trên 542 lượt dùng công cụ này. Cùng tọa độ trên trang mới có thể hợp lệ.
- D6.hoan-tien.s0106 có nhiều lần thử trường hoàn tiền trên /erp. D5.tra-cuu-bao-hanh.s0102 có hai lượt trả lời thay vì một.

## Đã thay đổi sau b0004

- Giữ cơ chế thao tác GUI và ghi chú. So sánh ảnh trước khi vẽ lưới, chặn bấm lại khi cùng trạng thái, cảnh báo chu kỳ ngắn. Khi bị kẹt, ưu tiên Pro và tạm thu hẹp công cụ. Không cộng bước vì thao tác đứng yên.
- Bật stream=true kèm usage. Dashboard đọc số phần, ký tự, bước và model khi đang chạy. Chỉ xử lý lệnh đã ghép xong. Không hiển thị nội dung thô qua kênh tiến độ.
- Tăng khoảng cách giữa các yêu cầu sau 429 rồi giảm dần khi thành công. Đây là điều chỉnh theo quan sát, chưa xác nhận hạn mức thực tế.
- Bổ sung nhận diện trường ERP, kiểm tra đơn và số tiền, chống gửi trùng qua post_once. Lệnh shell tự viết ngoài helper vẫn có thể bỏ qua bảo vệ.

## Kiểm chứng và kế hoạch

Chạy trong back bằng `.venv/Scripts/python.exe -X utf8 -m unittest discover -s tests`. Trong fontend chạy `npm.cmd run build`. Đã qua 72 test cục bộ và build, gồm giả lập SDK nhận SSE, mất kết nối, lật trang và giao dịch ERP.

Chưa chạy VNPT hoặc nộp bản mới. Lần chạy được phép tiếp theo nên đối chiếu cùng mã bài, ưu tiên D5/D6 và các bài có cờ effects. Đo riêng lỗi thực thi, chạm trần bước, giao dịch lệch, 429, thời gian và điểm chấm. Kiểm tra cả bài ok nhưng sai nội dung. Ảnh động có thể khiến bộ so sánh ảnh bỏ sót thao tác lặp. Không dùng số lượt trùng làm tiêu chí duy nhất.
