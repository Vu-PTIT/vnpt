# Kế hoạch phát triển Track 2

## Mốc hiện tại · TeamAgent 0.3

1. Đã hoàn thành lượt kiểm tra không dùng token và [đối chiếu b0003](B0003_REVIEW.md).
2. Chưa chạy phiên bản này qua VNPT. Khi có quyền dùng token, đo 6 ví dụ bằng verifier và so từng điều kiện với bản trước. Ghi số lỗi 429, thời gian, token, giao dịch lặp và tỉ lệ qua từng lần.
3. Trước lần nộp tiếp theo, kiểm tra các cảnh báo của job mới. Không sửa bài làm đã chạy. Mục tiêu 90/100 chỉ được xác nhận bằng điểm ban tổ chức.

Các phần dưới lưu lại kế hoạch của những phiên bản trước.

## 1. Nền tảng cục bộ — đã xong

Tách môi trường Python, agent, bộ kiểm tra và React TSX. Kiểm tra 6 ví dụ và 100 bài public từ bản phát hành public-100. Phát hiện lỗi theo từng bài và chạy lại được.

## 2. Kiểm chứng agent — tiếp theo

1. Bật Docker trong WSL, cấu hình kết nối và kiểm tra doctor.
2. Chạy oracle trên 6 ví dụ. Xác nhận từng bài đạt 1.0 trước khi đo agent.
3. Chạy TeamAgent từng ví dụ. Đối chiếu kết quả, trajectory, thời gian và token. Bổ sung kiểm thử API lỗi, phản hồi bị cắt, hết thời gian và giới hạn lịch sử.
4. Thêm chế độ xem job Harbor trên dashboard. Chỉ đọc thông tin cần thiết, không hiển thị khóa hoặc cookie.

## 3. Phát triển theo nhóm

| Nhóm | Hạng mục | Điều kiện kiểm tra |
|---|---|---|
| D1 | Kho và bán hàng | Đúng mã, đúng số lượng, không sửa ngoài phạm vi |
| D2 | Excel, kế toán | Kiểm tra kiểu ô, công thức và các ô phải giữ nguyên |
| D3 | Tệp, log, cấu hình | Đúng đường dẫn, quyền và dữ liệu nguồn nguyên vẹn |
| D4 | PDF, ảnh, chứng từ | Đọc đúng trường và lưu vào đúng file hoặc form |
| D5 | Thư và quy trình nhiều bước | Phản hồi đúng luồng, không gửi trùng |
| D6 | Chính sách và phê duyệt | Đúng mã lý do, số tiền, trạng thái cuối |

Ưu tiên công cụ dùng chung cho file, web, ảnh, GUI API và X11. Dùng dữ liệu giả lập cho test đơn vị. Chỉ quyết định chiến lược chọn model sau khi đo trên ví dụ.

## 4. Trước khi nộp

Kiểm tra giới hạn 600 giây mỗi bài, dung lượng log và ngân sách token. Đọc [hướng dẫn nộp](../HUONG_DAN_NOP_BAI_TRACK2.md). Chạy một batch nguyên vẹn, dùng resume khi gián đoạn và đóng gói bằng CLI chính thức.

## Cập nhật thử nghiệm API

Đã thử kết nối ba model và đối chiếu JSON cho hai bài D2, D4. Tiếp theo kiểm tra đầu ra thực trong Docker và so sánh với kết quả từng trường. Xem [hướng dẫn](VNPT.md).

## Tích hợp nộp bài

Đã nối CLI chính thức vào dashboard. Trước khi chạy thật cần xác nhận doctor, điểm Oracle và TeamAgent trên 6 ví dụ, rồi rà cảnh báo ZIP theo [quy trình](NOP_BAI.md).

## Sau vòng thử TeamAgent 0.2

- Đo riêng từng dạng bài, giữ cùng phiên bản khi so sánh. Xem [thiết kế](HARNESS.md).
- D1 cần đối soát tổng theo từng nguồn, kiểm tra ngày giao, ngày khóa sổ và ngoại lệ. D3 cần phân biệt bảng mã và rút ngắn số bước đọc.
- Chạy lặp nhiều lần các bài có thao tác ghi D5/D6 trong môi trường ví dụ mới để kiểm tra tính ổn định. Không dùng lại job hoặc sửa kết quả cũ.
- Kiểm thử thủ công đầu ra GUI và X11. Ghi riêng số lần vượt giới hạn API, thời gian, số token và lỗi xác minh.
