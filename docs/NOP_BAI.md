# Nộp bài trên Track 2 Lab

Mở http://127.0.0.1:8765, tải lại trang rồi mở **Nộp bài Track 2**. Dashboard dùng CLI trong [kit](../kit/README.md) theo [hướng dẫn nộp bài](../HUONG_DAN_NOP_BAI_TRACK2.md). Các nút yêu cầu xác nhận trước khi thực thi. Giữ backend hoạt động đến khi CLI kết thúc.

## Chuẩn bị

Trên Windows, back/launch_track2.py chạy trong Ubuntu WSL, dùng ~/.venvs/vnpt-track2/bin/track2, lấy mã agent từ back qua PYTHONPATH. Cần Docker trong Ubuntu. Máy mới cài theo [README](../README.md) và tạo kit/.env.team từ thông tin BTC. Trạng thái có file chưa xác minh được khóa.

1. Bấm **Kiểm tra môi trường** để chạy track2 doctor. Lần đầu có thể tải khoảng 1,3 GB. Kiểm tra Docker, gateway, ba model và dung lượng đĩa. Tự kiểm tra RAM từ 8 GB.
2. Bấm **Chạy Oracle** cho 6 ví dụ. Xem kết quả trong kit/jobs và xác nhận 1,0 từng bài. **Thử TeamAgent** thực thi 6 ví dụ có dùng token. Kết quả giải JSON trên dashboard tách riêng với kết quả Harbor.
3. Nhập mã mới, ví dụ b0005, chọn số lượt song song (mặc định 1 trên dashboard). **Chạy 100 bài** gọi track2 batch run với agent:TeamAgent. Đây là lượt chính thức. Xem [báo cáo harness 1.3.0](HARNESS_130.md) và [đối chiếu API v1.2 & Vòng 2](SO_SANH_V12_VONG2_VA_CODE.md) rồi thử từng ví dụ trước khi dùng quota.
4. Nếu gián đoạn, chọn lại mã trong danh sách rồi **Chạy tiếp**. CLI giữ nguyên các lượt đã xong, không chạy lại lỗi harness hoặc hết thời gian. Không ghép job, sửa task hoặc sửa kết quả.
5. **Đóng gói ZIP** gọi track2 submit pack. Xem các cảnh báo trước khi nộp, kể cả khi lệnh thành công. Dashboard tránh ghi đè ZIP có sẵn. Xem file kit/batch_<mã>.zip bằng trình quản lý tệp. Không chỉnh sửa ZIP.

## Tải lên cổng

Dùng mục **Tải lên bài nộp** trên cổng thi. Tối đa 200 MB/gói và 5 lần/ngày theo giờ Việt Nam. Cổng xác định đội và lịch sử nhận mã. Chỉ gói bị từ chối ngay lúc nhận mới được dùng lại mã. Bảng xếp hạng lấy điểm cao nhất. Dashboard không tải bài lên, không biết lịch sử nộp trên cổng và chỉ giữ thông báo CLI gần nhất trong RAM.

Khi cần chẩn đoán sâu, xem log Harbor trong kit/jobs. Dashboard chỉ hiện một số thông báo CLI, không phát lại toàn bộ stdout của agent.
