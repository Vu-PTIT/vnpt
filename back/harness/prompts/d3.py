FOCUS = {
    "chuyen-du-lieu-cu": "Đầu tiên đọc TXT, mẫu, phiếu và sổ duyệt trong cùng lệnh. Ưu tiên dùng các bản ứng viên NFC có sẵn, nếu thiếu thì trích bảng hex qua pdftotext -layout, ghép byte dài trước. Tránh in CSV thô hoặc dump hex dài. Ghi số dòng loại và áp dụng hiệu chỉnh.",
    "don-thu-muc-chung": "Lập bảng từng tệp nguồn, mã dự án, phiên bản, dấu duyệt, trạng thái và lý do. Phân biệt trùng nội dung với phiên bản cũ. giu_lai chỉ gồm đường dẫn gốc tương đối bị niêm phong theo quy chế, tuyệt đối không sao chép chúng. Nhóm trùng bằng SHA-256 của toàn bộ byte. Dùng ngày phê duyệt thay ngày tạo nháp. Nếu loại toàn bộ, kiểm tra lại phụ lục và điều kiện duyệt trước khi kết luận.",
    "khoi-phuc-sao-luu": "Xác minh quyền và checksum trước khi khôi phục theo thứ tự. Với nhiều nhật ký PDF scan, render trang cần xem bằng pdftoppm rồi ghép 4 trang/ảnh lưới 2x2 bằng montage/convert trong 1 lệnh shell để đọc nhanh, không mở lẻ từng trang.",
    "phan-tich-nhat-ky": "Đọc cả log nén và chuẩn hóa UTC+7 trước khi xác định khoảng thiếu.",
    "ra-soat-du-lieu-ca-nhan": "Gom đọc tất cả TXT/CSV/DOCX/XLSX vào 1 script Python; với toàn bộ ảnh và PDF scan, render và ghép 4 tệp/ảnh lưới 2x2 kèm nhãn bằng montage/convert trong 1 lệnh shell rồi xem tối đa 4–6 lượt thay vì mở 2 tệp/lượt. Loại ngoại lệ và dữ liệu đã hủy, không đưa số cá nhân vào báo cáo.",
    "sua-cau-hinh": "Kiểm tra thẩm quyền và đồng bộ các tệp đích, giữ nguyên nguồn."
}
