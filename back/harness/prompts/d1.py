FOCUS = {
    "tra-cuu-doanh-so": "Chỉ đọc số liệu, phân biệt số 0 và thiếu dữ liệu. Sau khi đọc quy chế, ưu tiên gọi sales_summary từng tháng (chọn skin /admin=co-dien, /quan-ly=quan-tri, /erp=tab-erp, /api/v1=mot-trang; truyền đúng close_day, appendix_from, channel). Đối chiếu mẫu bằng read_tables. Nếu cần viết Python đọc HTML trực tiếp, TUYỆT ĐỐI không lấy cột theo chỉ số <td> cố định — luôn ánh xạ theo tiêu đề <th> hoặc dùng read_tables; xác định phân trang, lấy đủ trang, lưu cache /tmp, timeout 5 giây mỗi request. Đọc đủ các bảng liên quan (đơn hàng, hoàn tiền, chi tiết dòng hàng, khách). Khoản hoàn tiền trễ hạn khóa sổ phải TRỪ vào doanh thu thuần và tổng theo khách của kỳ theo ngày lập phiếu hoàn, không cộng ngược. Kiểm tra ngoại lệ quà tặng giá 0, ngày giao, hạng khách, phí, quy tắc đồng hạng. Không dùng số tổng hiển thị nếu cách tính khác quy chế.",
    "cap-nhat-gia-hang-loat": "Khớp mã nhà cung cấp với mã kho trước khi xét giá bán.",
    "dieu-chinh-ton-kho": "Tính chênh lệch có dấu theo thời điểm chốt và loại dòng sai.",
    "duyet-phieu-chi-gui": "Kiểm tra phòng ban, con dấu và chữ ký trước khi duyệt.",
    "nhap-kho-theo-giao-hang": "Khớp đơn mua với phiếu giao, tránh nhập trùng."
}
