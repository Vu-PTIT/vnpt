# Thử VNPT AI từ dashboard

Mở http://127.0.0.1:8765 và tải lại trang sau khi cập nhật. Nút chạy kiểm tra bộ đề chỉ kiểm tra cục bộ. Nút trong khung VNPT AI gửi một yêu cầu thật qua gateway và dùng token của đội. Không tự gọi khi mở trang.

1. Chọn V Swift, V Flash hoặc V Pro, bấm **Thử kết nối**. Kiểm tra phản hồi OK, mã phản hồi, thời gian và tổng token.
2. Chọn **Ví dụ**, mở D2 tra nhiều mã hoặc D4 tổng tiền hóa đơn, bấm **Giải thử với AI**. Xem câu trả lời, số trường khớp và tên trường sai. Kết quả giữ trong tab đến khi tải lại.
3. Với các bài khác, bấm **Lập kế hoạch** để gửi đề và hướng dẫn theo dạng bài. Lệnh này không tương tác web, gửi thư hay thay đổi dữ liệu.

## Luồng xử lý

- Trình duyệt gửi POST /api/vnpt với JSON `{"model":"v-swift","task":null}` để thử kết nối. Thay null bằng tên task trong danh mục nếu muốn thử bài.
- back/lab/api.py chỉ nhận một tác vụ mỗi lần. back/lab/vnpt.py đọc llmVirtualKey từ api-keys.json tại gốc dự án và chỉ gọi gateway chính thức. Không có khóa trong mã TSX. Tránh chia sẻ tệp này.
- back/harness/gateway.py tạo AsyncOpenAI cho cả hai luồng. TeamAgent chạy trong Harbor vẫn lấy kết nối từ model_connection và dùng kit/.env.team theo quy định.
- back/harness/prompts/d1.py đến d6.py chứa hướng dẫn lập kế hoạch theo từng dạng bài. Mỗi dạng dùng chung cho các biến thể có cùng tiền tố. Muốn bổ sung xử lý đầu vào cho một bài ví dụ, tạo module có prepare(task) và expected(gold), đăng ký trong EXAMPLES tại back/lab/tasks/__init__.py và thêm test trong back/tests/test_vnpt.py.
- excel_lookup.py tra mã bằng Python từ bảng tính rồi yêu cầu AI loại trùng, sắp xếp và định dạng. invoice.py gửi ảnh PNG dạng base64. Cả hai đối chiếu JSON sau khi có phản hồi, không đưa gold.json vào prompt. Đây là thử nghiệm từng phần, chưa tạo file đầu ra trong container hay chấm bằng Harbor.

Các test tự động dùng dữ liệu cục bộ và mock, không tính vào quota. Nếu đổi model, bấm chạy lại để lấy phản hồi mới.
