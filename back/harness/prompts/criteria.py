"""Domain-level criteria prompts (D1-D6)."""

CRITERIA = {
    "d1": "Đối chiếu chứng từ, mã, đơn vị, tồn trước/sau và ngày chốt. Tra cứu chỉ đọc. Kiểm tra lại giao dịch trước khi báo cáo.",
    "d2": "Dùng Python tính chính xác, kiểm tra kiểu, ngày, làm tròn. Giữ nguyên ô ngoài vùng đích và sheet, mở lại kết quả. Kiểm tra quy chế trước khi duyệt trên GUI.",
    "d3": "Kiểm tra encoding, quyền, bản trùng và hiệu lực phụ lục. Không sửa nguồn. Đối chiếu số lượng đầu vào, giữ, loại và đường dẫn đích.",
    "d4": "Xem ảnh thật, phóng vùng mờ, phân biệt tiền và số lượng. Kiểm tra ngày, số 0 đầu, số dòng, tiêu đề và dấu. Với GUI xác nhận đã lưu.",
    "d5": "Đọc đủ thư, tệp đính kèm và đính chính. Đối chiếu người gửi, phiên bản, mã thư cần trả lời, đúng nhãn. Gửi thư không thể hoàn tác: chỉ gửi đúng 1 lần SAU KHI đã kiểm tra toàn bộ dữ liệu gốc và tệp kết quả khớp nhau, tuyệt đối không gửi trùng. Kiểm tra thư đã gửi đúng 1 lần rồi kết thúc.",
    "d6": "Trước POST, dùng Python lập bảng theo khóa: mã yêu cầu -> liên kết đơn lấy từ chính phiếu -> mã đơn trên trang chi tiết -> khách -> trạng thái -> chính sách -> thay đổi được phép. Đọc riêng từng trang và in bản tóm tắt ngắn có mã để tránh bị cắt. Không ghép theo vị trí danh sách, không suy đoán ID. Dùng assert kiểm tra mã và trạng thái ngay trước khi ghi, tránh cập nhật hàng loạt. Đối chiếu trạng thái thật, số tiền, lý do. Không thay đổi đối tượng bị từ chối trừ khi đề yêu cầu.",
}
