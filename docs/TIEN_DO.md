# Tiến độ

## Đã làm và xác minh

- Thiết lập back/.venv với Python 3.12, Harbor 0.27.0 và CLI của kit. Kiểm tra tương thích các gói bằng uv pip check.
- Tách TeamAgent, vòng gọi model bất đồng bộ, công cụ shell trong container và ghi trajectory theo từng phản hồi. Mặc định dùng model đầu tiên, tối đa 18 bước và 560 giây cho vòng xử lý.
- Test Python ban đầu đạt 13/13. Bao gồm mô phỏng phản hồi gọi công cụ, ghi trajectory, tham số công cụ sai, danh sách bài sai, chạy trùng, cô lập lỗi và 6 ví dụ.
- TypeScript và Vite build thành công. Test Chrome chạy riêng một bài rồi chạy đủ danh mục, kiểm tra bộ lọc Public và chiều rộng di động.
- 106/106 bài đạt kiểm tra cấu trúc, cấu hình và checksum. Kết quả này chỉ xác nhận bộ đề cục bộ.

## Thử API VNPT

- [Hướng dẫn sử dụng](VNPT.md). Kiểm tra kết nối thành công trên V Swift, V Flash và V Pro. D1 nhận được kế hoạch từ đề.
- V Swift giải thử D2 đúng 4/7 ô khi gửi dữ liệu rời. Sau khi Python ghép mã theo bảng tra, kết quả đạt 7/7 ô. D4 đọc đúng 3/3 trường từ ảnh trong hai lượt. Chỉ so sánh giá trị JSON.
- 8 yêu cầu thử trực tiếp và qua Chrome dùng 5.706 token theo usage. Không tính những lần người dùng tự gọi.

## Chưa làm hoặc chưa xác minh

- Chưa đo Oracle. Kiểm tra lại dung lượng đĩa trước mỗi batch, khuyến nghị 30 GB trở lên.
- Chưa đánh giá chất lượng GUI và X11 trên public. Agent đã có công cụ ảnh, chụp màn hình và shell.
- Dashboard đọc lại job Harbor từ kit/jobs. Bài public không có bộ chấm tại máy.
- Chưa chạy batch, đóng gói hay nộp bài.

Cập nhật file này sau mỗi lần kiểm thử tích hợp, ghi rõ lệnh, số bài, lỗi còn lại và phạm vi đã kiểm tra.


## Tích hợp quy trình nộp

- Đã cấu hình kit/.env.team từ khóa cục bộ, cài Harbor trong Ubuntu WSL và kiểm tra import TeamAgent.
- Doctor qua API dashboard trả mã 0. Docker, Compose, Buildx, 5 image, gateway, 3 model và 100 bài public đều OK. Có cảnh báo dung lượng đĩa nêu trên.
- Kiểm thử đóng gói bằng CLI trên job giả trong thư mục tạm, xác nhận manifest và trajectory. Chrome kiểm tra từ chối mã sai. Xem [hướng dẫn nộp](NOP_BAI.md).

## TeamAgent 0.2

- [Thiết kế, nghiên cứu và nguyên tắc vận hành](HARNESS.md). Đã chuyển hướng dẫn theo nhóm sang harness, kiểm tra phân loại đủ 106 đề, thêm điều phối ba model, xem ảnh, kiểm tra tệp và xử lý 429.
- 26 test Python đạt. Đã build TSX và thử Chrome trên dashboard, gồm lọc nhóm ví dụ, xem lỗi 429 và điều kiện chấm chưa đạt.
- [Kết quả 13 lượt thử trên 6 ví dụ](KET_QUA_HARNESS.md). Ưu tiên tiếp theo là tính doanh số thuần D1, xác minh lại D5 và đo lặp D6. Chưa đánh giá độ ổn định của một phiên bản cố định.
