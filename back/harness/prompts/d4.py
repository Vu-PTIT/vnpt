FOCUS = {
    "doi-chieu-nhap-kho": "Ứng dụng X11 Xem chứng từ (1280x800): đọc tọa độ nút lật trang và ô form trực tiếp từ lưới đỏ 100px, dùng gui_act để lật sang trang 2 xem biên bản kiểm nhận. Đối chiếu số lượng nhận đạt và cách làm tròn thuế, điền bằng x11_fill rồi kiểm tra ảnh và bấm Lưu đáp án qua gui_act.",
    "hoa-don-viet-tay": "Đọc từng ảnh theo thứ tự, lập bảng ứng viên kèm tên ảnh ngay trong note hoặc /tmp. Giữ số 0 đầu, đối chiếu tiền bằng chữ, chỉ nhập một lần mỗi số phiếu. Dùng csv.writer để giữ dấu phẩy trong lý do.",
    "tim-hoa-don": "So tên và ngày, xử lý trường bị mờ.",
    "tong-theo-cua-hang": "Phân biệt tên gần giống và kiểm tra hóa đơn không đọc được.",
    "tra-danh-sach": "Dùng pdftotext -layout mọi trang, đồng thời lọc ngày và số lượng. CSV ba cột không tiêu đề khi đề yêu cầu, Thành tiền là số nguyên đồng.",
    "trich-cong-van": "Phân biệt số công văn hiện tại với văn bản được nhắc tới.",
    "xem-bao-cao": "Ứng dụng X11 (1280x800): đọc tọa độ từ lưới đỏ 100px, LUÔN dùng gui_act bấm trực tiếp nút 'Trang sau'/'Tiếp' để lật từng trang và xem ảnh ngay trong 1 lượt (KHÔNG giữ phím Page_Down lặp lại nếu trang không đổi; KHÔNG tách thành shell xdotool+import rồi view_image). Ghi note số hiệu từ trang đầu, doanh thu thuần và lợi nhuận sau thuế cùng kỳ. Chia đúng đơn vị, nhân 100 và định dạng 2 số lẻ. So mọi dòng chi nhánh. Dùng x11_fill rồi kiểm tra ảnh và bấm Lưu đáp án qua gui_act.",
    "xem-hop-dong": "Ứng dụng X11 (1280x800): đọc tọa độ từ lưới đỏ 100px, LUÔN dùng gui_act lật đủ các trang trong 1 lượt/trang (không tách shell+view_image). Lưu riêng mức lương chính thức sau thử việc và phụ cấp trách nhiệm. Kiểm tra tổng bằng Python. Điền qua x11_fill rồi kiểm tra ảnh và bấm Lưu đáp án qua gui_act.",
    "xem-tim-hoa-don": "Ứng dụng X11 (1280x800): đọc tọa độ nút lật trang từ lưới đỏ 100px, LUÔN dùng gui_act lật từng trang trong 1 lượt/trang tìm đúng cửa hàng rồi điền bằng x11_fill, kiểm tra ảnh và bấm Lưu đáp án qua gui_act."
}
