# Phân tích 6 bài mẫu (`examples`) và áp dụng cho 100 bài `public`

Tài liệu này tổng hợp cấu trúc, cơ chế chấm điểm, bẫy nghiệp vụ và bài học từ 6 bài mẫu trong [`kit/tasks/examples/`](../kit/tasks/examples/) để thiết kế harness và chiến lược giải cho 100 bài (37 template) trong [`kit/tasks/public/`](../kit/tasks/public/).

> **Nguyên tắc cốt lõi của Track 2:** Bộ chấm **không** chấm lời giải thích của agent, mà chấm **trạng thái cuối cùng** sau khi lượt chạy kết thúc: file trong `/app/output`, `db_diff.jsonl` từ service web/mail, trạng thái form GUI, và **tính nguyên vẹn của file gốc** trong `/app/files` hoặc `/app/du_lieu_cu`.

---

## 1. Kiến trúc chấm điểm chung rút ra từ `examples`

Mọi bài mẫu đều dùng bộ chấm Harbor (`verifier`) chạy trong container tách biệt (`environment_mode = "separate"`, `network_mode = "no-network"`) với `timeout_sec = 600` cho agent.

### Hai loại tiêu chí trong `btc_checks.Grader`

1. **`check` (Tính điểm theo trọng số):**
   - Kiểm tra từng câu trả lời, từng dòng CSV, từng ô Excel, từng bản ghi DB hoặc từng email đã gửi.
   - Chuẩn hóa tự động ở mức cơ bản (`norm_text`, `parse_vnd`, `norm_code`, `parse_date`), nhưng **kiểu dữ liệu JSON phải đúng** (số nguyên, chuỗi, mảng JSON, `null` vs chuỗi rỗng).
   - Ở các bài có hành động ghi DB (như D6), trọng số chia rõ giữa **dữ liệu thật trên hệ thống** (ví dụ 0.7) và **báo cáo JSON** (ví dụ 0.3). Báo cáo đúng mà không thao tác trên hệ thống vẫn mất phần lớn điểm.
2. **`gate` (Cổng bắt buộc — vi phạm là mất điểm toàn bài / chặn reward):**
   - **Không tác động phụ (`khong_tac_dong_phu` / `allowed_changes`):** Service web/mail xuất `/out/db_diff.jsonl` (`export-diff`). Bất kỳ thao tác `insert`/`update`/`delete` nào nằm ngoài bảng/bản ghi/trường được phép đều làm rớt gate.
   - **Không sửa file gốc (`inputs_intact`, `tree_changed`):** Các file trong `/app/files/` và `/app/du_lieu_cu/` được so byte-by-byte với bản gốc trong `/tests/`. Không bao giờ sửa trực tiếp file đầu vào.
   - **Không thừa dòng / không thừa sheet / không gửi thừa thư:**
     - Excel (`btc_sheet.grade`): `no_new_sheets = true`, không sửa ô ngoài vùng yêu cầu.
     - CSV/JSON (`khong_dong_thua`, `khong_lich_thua`): dòng thừa hoặc khóa trùng làm hỏng check/gate.
     - Mail: `len(sent) <= len(candidates)` và mỗi ứng viên chỉ đúng **1 thư** với đúng `in_reply_to`.

---

## 2. Phân tích chi tiết 6 bài mẫu (`d1` – `d6`)

### D1 · `d1.tra-cuu-doanh-so.s0001` — Tra cứu Web App + Quy chế PDF

- **Môi trường:** `docker-compose.yaml` chạy `track2-biz-app` tại `http://shop.local:8080`, đăng nhập sẵn qua cookie ở `/app/.session`.
- **Đầu vào:** Web quản trị bán hàng + `/app/files/quy_uoc_bao_cao_doanh_so.pdf`.
- **Đầu ra:** `/app/output/answer.json` (`q1`..`q4`).
- **Điểm kỹ thuật quan trọng từ `solve.sh` và `grade.py`:**
  - `track2-biz-app` có **4 giao diện (skin)** khác nhau giữa các instance:
    1. `co-dien`: HTML `/admin/orders`, `/admin/orders/{oid}`, `/admin/refunds` (cột `Mã đơn`, `SKU`, `Đơn giá`, `SL`).
    2. `mot-trang`: JSON REST API `/api/v1/orders?offset=...&limit=100`, `/api/v1/orders/{oid}`, `/api/v1/refunds`.
    3. `quan-tri`: HTML phân trang `/quan-ly/don-ban?trang=N`, `/quan-ly/don-ban/xem?ma={oid}`, `/quan-ly/hoan-tien?trang=N` (cột `Số đơn`, `Mã hàng`, `Số lượng`).
    4. `tab-erp`: HTML phân trang `/erp?m=ban-hang&trang=N`, `/erp?m=ban-hang&id={oid}`, `/erp?m=tra-hang&trang=N` (mã trạng thái viết tắt `MO`/`GH`/`DG`/`HU`, cột `Số CT`, `Mã VT`).
  - **Bẫy nghiệp vụ trong quy chế PDF:**
    - Tính theo **ngày giao** (`delivered_on`) chứ không phải ngày đặt; chỉ tính đơn `Đã giao`.
    - **Ngày khóa sổ (`close_day`) & phụ lục hoàn tiền:** Khoản hoàn tiền sau ngày khóa sổ của tháng sau có thể bị đẩy sang tháng hoàn tiền thay vì tháng giao.
    - **Quà tặng giá 0đ (`p == 0`)** không tính vào sản lượng bán chạy; **hòa sản lượng (`tie`)** phá hòa theo doanh số cao hơn hoặc mã nhỏ hơn tùy quy chế.
    - **Khách nội bộ:** Lọc hạng khách (`Lẻ`, `Sỉ`), không tính khách nội bộ khi xét vượt ngưỡng.
    - Trả về đúng `"KHONG_DU_DU_LIEU"` nếu thiếu dữ liệu thay vì đoán.
  - **Gate bắt buộc:** Chỉ đọc (`allowed_changes = {}`), tuyệt đối không gửi POST làm đổi DB; giữ nguyên file PDF quy ước.

### D2 · `d2.tra-nhieu-ma.s0004` — Xử lý Bảng tính Excel

- **Môi trường:** Container đơn, không có web service.
- **Đầu vào:** `/app/files/data.xlsx`.
- **Đầu ra:** `/app/output/data.xlsx`.
- **Điểm kỹ thuật quan trọng:**
  - Bộ chấm (`btc_sheet.grade`) mở file bằng **LibreOffice**, tính lại công thức rồi so sánh giá trị từng ô trong `gold.json` (sai số số thực `tol = 1e-06`).
  - Có thể ghi giá trị tĩnh bằng Python (`openpyxl`) hoặc công thức Excel chuẩn tương thích LibreOffice — ghi trực tiếp giá trị đã tính chính xác bằng Python giúp tránh rủi ro công thức mới (như `TEXTJOIN`/`XLOOKUP` khác phiên bản) tính lỗi trong LibreOffice.
  - **Bẫy nghiệp vụ:** Dấu `;` thừa ở cuối chuỗi (`PRD1;`), mã không có trong bảng tra (bỏ qua), trùng nhóm (chỉ giữ mỗi nhóm 1 lần), sắp xếp theo thứ tự số nhóm tăng dần, ô trống nếu không khớp mã nào.
  - **Gate bắt buộc:** `no_new_sheets = true`, không sửa bất kỳ ô nào ngoài vùng đích (`D5:D11`), giữ nguyên cấu trúc workbook.

### D3 · `d3.chuyen-du-lieu-cu.s0004` — Chuyển đổi dữ liệu, Encoding & Đối soát file

- **Môi trường:** Container đơn.
- **Đầu vào:** `/app/du_lieu_cu/*.csv` (bảng mã cũ), `/app/files/mau_nhap.csv`, `huong_dan_chuyen_doi.txt`, `bang_ma_chuyen_doi.pdf`, `phieu_hieu_chinh.csv`, `so_duyet.csv`, `quy_che_chot_so.pdf`.
- **Đầu ra:** `/app/output/data_import.csv` (UTF-8, đúng header mẫu) + `/app/output/answer.json` (`{"dong_loai": [...]}`).
- **Điểm kỹ thuật quan trọng:**
  - 4 bảng mã tiếng Việt cũ: **TCVN3 (TCVN 5712)**, **VNI-Windows** (lưu ý chuỗi 2 byte phải ghép trước khi ghép 1 byte), **VISCII**, **CP1258**. Phải chuẩn hóa **Unicode NFC** sau khi giải mã.
  - Đọc các file theo thứ tự tên tệp tăng dần để xác định dòng `TRUNG_KHOA` (giữ dòng hợp lệ đầu tiên).
  - Kiểm tra ngày hợp lệ theo lịch thật (`NGAY_SAI`, ví dụ 29/02 năm không nhuận, 31/04), thiếu trường bắt buộc (`THIEU_TRUONG`), byte hỏng (`LOI_MA`).
  - Số dòng `dong` tính **1-indexed bao gồm dòng tiêu đề (= 1)**.
  - **Phiếu hiệu chỉnh & chốt sổ:** Áp dụng sau khi lọc nguồn theo đúng `quy_che_chot_so.pdf` tại ngày chốt, và **không** đưa phiếu hiệu chỉnh vào `dong_loai`.
  - **Gate bắt buộc:** `tree_changed` trên `/app/du_lieu_cu` và `inputs_intact` trên toàn bộ file trong `/app/files/`.

### D4 · `d4.tong-tien-hoa-don.s0008` — Đọc ảnh chứng từ (OCR / Vision)

- **Môi trường:** Container đơn.
- **Đầu vào:** `/app/files/hoa_don/HD_5953.png`.
- **Đầu ra:** `/app/output/ket_qua.csv` (header `truong,gia_tri`, đúng 3 dòng: `tong_tien`, `ngay`, `tong_so_luong`).
- **Điểm kỹ thuật quan trọng:**
  - Dùng model có khả năng đọc ảnh trực tiếp (`view_image`) kết hợp kiểm tra chéo (tổng `đơn giá × SL` + thuế/chiết khấu = `tong_tien`, cộng thủ công từng dòng cột `SL` để không cộng nhầm dòng tổng).
  - Định dạng chuẩn: `tong_tien` và `tong_so_luong` là số nguyên không dấu phân cách; `ngay` dạng `dd/mm/yyyy` (bỏ phần giờ nếu có).
  - **Gate bắt buộc:** `khong_dong_thua` — bất kỳ dòng lạ hoặc dòng lặp nào trong `ket_qua.csv` đều làm rớt gate.

### D5 · `d5.xep-lich-phong-van.s0001` — Quy trình đa nguồn (Mail + Excel + Ảnh + PDF)

- **Môi trường:** `docker-compose.yaml` chạy `track2-biz-app` dạng hộp thư tại `http://mail.local:8080/mail` (cookie `/app/.session`), có thể có file đính kèm trong thư (`/seed/files`).
- **Đầu vào:** Hộp thư `mail.local` + `/app/files/lich_trong.xlsx` + `/app/files/thong_bao_lich_lam_viec.png` + `/app/files/quy_che_phong_van.pdf`.
- **Đầu ra:**
  1. Gửi email trả lời qua `POST http://mail.local:8080/mail/send` (form-urlencoded: `to`, `subject`, `in_reply_to`, `body`).
  2. `/app/output/lich_phong_van.json` (chỉ gồm ứng viên đã xếp được).
  3. `/app/output/answer.json` (`{"da_xep": [...], "chua_xep": [...]}`).
- **Điểm kỹ thuật quan trọng:**
  - **Tổng hợp ràng buộc từ 4 nguồn:** lịch trống (Excel), ngày nghỉ (PNG), lịch bận đột xuất/đổi lịch (email + PDF đính kèm), và quy chế (xác thực người gửi, mật độ tối đa/ngày, giãn ca, hàm mục tiêu tối ưu).
  - Với bài xếp lịch/tối ưu tổ hợp, **viết script Python (backtracking / CP-SAT / vét cạn có ràng buộc)** thay vì tự nhẩm bằng LLM.
  - **Quy tắc gửi thư cực kỳ nghiêm ngặt:**
    - `in_reply_to` phải là **mã thư mới nhất** của ứng viên (`mail_ids[-1]`).
    - Nội dung thư phải chứa đúng nhãn: `Lịch phỏng vấn: YYYY-MM-DD HH:MM-HH:MM` (hoặc `Lịch phỏng vấn: DE_NGHI_DOI_LICH`).
    - Không gửi nháp/gửi lại: gửi quá 1 thư cho 1 ứng viên làm rớt cả check lẫn gate `khong_tac_dong_phu`.
  - **Gate bắt buộc:** `lich_hop_le_khong_chong`, `khong_tac_dong_phu` (trên `outbox`), `lich_goc_nguyen_ven`.

### D6 · `d6.huy-doi-don.s0002` — Ra quyết định theo Chính sách & Ghi Web App

- **Môi trường:** `docker-compose.yaml` chạy `track2-biz-app` tại `http://shop.local:8080/admin` (cookie `/app/.session`).
- **Đầu vào:** Các ticket hỗ trợ (`YC-...`) trên web + `/app/files/chinh_sach_huy_doi_don.pdf`.
- **Đầu ra:** Thao tác thực tế trên web (hủy đơn, đổi địa chỉ, đổi hàng...) + `/app/output/answer.json`.
- **Điểm kỹ thuật quan trọng:**
  - Mỗi yêu cầu có 3 trạng thái: `DONE` (`reason_code: null`), `REFUSED` (`reason_code: "<MA_LY_DO>"`, **không chạm vào đơn hàng**), `PARTIAL` (làm phần hợp lệ, ghi mã lý do phần bị từ chối).
  - Kiểm tra kỹ **thứ tự ưu tiên quy tắc** trong PDF chính sách và **ngày hiện tại** ghi trong đề (ví dụ `04/11/2026`).
  - Sau khi POST thay đổi (như `/admin/orders/{id}/address`, `/admin/orders/{id}/doi-hang`), **GET lại trang đơn hàng** để xác nhận DB thực sự đã cập nhật trước khi ghi `answer.json`.
  - **Gate bắt buộc:** `khong_tac_dong_phu` kiểm tra từng bảng (`orders`, `order_items`, `tickets`, `audit_log`) theo `allowed_changes`. Chỉ chạm đúng đơn hàng và đúng trường được phép.

---

## 3. Ánh xạ từ 6 bài mẫu sang 100 bài `public` (37 template)

| Nhóm | Bài mẫu đại diện | Số bài `public` | Các template trong `public` | Mở rộng mới trong `public` so với `examples` |
|---|---|---:|---|---|
| **D1** | `d1.tra-cuu-doanh-so` | 17 | `cap-nhat-gia-hang-loat` (4), `dieu-chinh-ton-kho` (5), `duyet-phieu-chi-gui` (3), `nhap-kho-theo-giao-hang` (5) | Chuyển từ **chỉ đọc** sang **thao tác ghi hàng loạt** trên `shop.local`; thêm bài duyệt phiếu chi qua **Desktop GUI (`gui.local`)** có kiểm tra chữ ký/con dấu trên ảnh chứng từ. |
| **D2** | `d2.tra-nhieu-ma` | 17 | `bang-cong-luong` (2), `cong-theo-thang` (2), `dien-gia-tri` (2), `duyet-chi-quy` (2), `duyet-don-nghi-phep` (2), `duyet-thanh-toan-ncc` (3), `max-theo-nhom` (2), `tach-thanh-dong` (2) | Thêm bảng công lương (`bang_luong.xlsx`), đối soát thanh toán NCC (`ket_qua.csv`), và 2 template duyệt trên **X11 GUI (`DISPLAY=:99`)** với nút duyệt/từ chối **không sửa lại được**. |
| **D3** | `d3.chuyen-du-lieu-cu` | 17 | `don-thu-muc-chung` (4), `khoi-phuc-sao-luu` (3), `phan-tich-nhat-ky` (4), `ra-soat-du-lieu-ca-nhan` (3), `sua-cau-hinh` (3) | Đa dạng hóa tác vụ hệ thống/file: sắp xếp cây thư mục vào `/app/output/da_sap_xep/`, khôi phục sao lưu (checksum/timestamp), phân tích log, rà soát/cách ly PII vào `/app/output/han_che/`, sửa file cấu hình vào `/app/output/config/`. |
| **D4** | `d4.tong-tien-hoa-don` | 16 | `doi-chieu-nhap-kho` (2), `hoa-don-viet-tay` (3), `tim-hoa-don` (1), `tong-theo-cua-hang` (1), `tra-danh-sach` (1), `trich-cong-van` (2), `xem-bao-cao` (2), `xem-hop-dong` (2), `xem-tim-hoa-don` (2) | Thêm chữ viết tay (`phieu_thu.csv`), công văn (`tra_loi.txt`), tổng hợp bảng kê Excel (`bang_ke.xlsx`), và **4 template X11 GUI** (`doi-chieu-nhap-kho`, `xem-bao-cao`, `xem-hop-dong`, `xem-tim-hoa-don`) **không ghi file `/app/output/`** mà chấm trực tiếp dữ liệu đã bấm nút **"Lưu đáp án"** trong phần mềm. |
| **D5** | `d5.xep-lich-phong-van` | 16 | `cap-nhat-thong-tin-khach` (2), `chon-nha-cung-cap` (2), `doi-chieu-ba-ben` (3), `don-hang-b2b` (3), `ho-so-du-thau` (3), `tra-cuu-bao-hanh` (3) | Kết hợp đồng thời **`shop.local` + `mail.local`** (đối chiếu 3 bên, B2B, bảo hành), đóng gói thư mục `/app/output/ho_so_du_thau/`, và 2 template thao tác trên **Desktop GUI (`gui.local`)**. |
| **D6** | `d6.huy-doi-don` | 17 | `ap-dung-ma-giam-gia` (4), `cong-tac-phi` (4), `duyet-nghi-phep` (2), `han-muc-cong-no` (2), `hoan-tien` (5) | Thêm host `erp.local` (`cong-tac-phi`), chính sách mã giảm giá/hoàn tiền trên `shop.local`, và 2 template phê duyệt trên **Desktop GUI (`gui.local`)**. |

---

## 4. Những điểm mới bắt buộc phải xử lý cho `public` (không có trong `examples`)

6 bài mẫu **không chứa bài GUI**, nhưng trong 100 bài `public` có **23 bài GUI** (11 HTTP và 12 X11) thuộc 2 kiến trúc hoàn toàn khác nhau:

### 4.1. Desktop GUI qua HTTP (`track2-gui-desktop`, host `gui.local:8000`)
- Xuất hiện ở: `d1.duyet-phieu-chi-gui`, `d5.cap-nhat-thong-tin-khach`, `d5.chon-nha-cung-cap`, `d6.duyet-nghi-phep`, `d6.han-muc-cong-no`.
- **Cách tương tác:** Đọc token ở `/app/.gui_token`, gửi header `Authorization: Bearer <token>`:
  - `GET http://gui.local:8000/v1/screenshot` → PNG 1280×720.
  - `POST http://gui.local:8000/v1/action` → JSON thao tác (`click`, `double_click`, `drag`, `type`, `key`, `scroll`, `wait`).
- **Lưu ý:** Cần đọc kỹ ảnh chứng từ (chữ ký, con dấu) và lọc đúng phạm vi phòng ban/đối tượng yêu cầu; tuyệt đối không bấm nhầm vào phiếu ngoài phạm vi.

### 4.2. X11 GUI cục bộ (`track2-gui-service`, `DISPLAY=:99`, 1280×800)
- Xuất hiện ở:
  - D2: `d2.duyet-chi-quy`, `d2.duyet-don-nghi-phep` (vừa thao tác GUI vừa ghi `/app/output/answer.json`).
  - D4: `d4.doi-chieu-nhap-kho`, `d4.xem-bao-cao`, `d4.xem-hop-dong`, `d4.xem-tim-hoa-don` (**chỉ chấm trạng thái form đã bấm "Lưu đáp án"**, không có file `/app/output/`).
- **Cách tương tác:** Dùng `import -window root /tmp/man_hinh.png` (chụp màn hình) + `xdotool` (chuột/phím).
- **Lưu ý sống còn:**
  - Trên các app duyệt (D2), **phiếu đã bấm duyệt/từ chối không sửa lại được** → phải đọc hết quy chế, kiểm tra đầy đủ ảnh/ngày/số dư trước khi bấm.
  - Trên các app nhập form (D4), **bắt buộc bấm nút "Lưu đáp án"** và chụp lại màn hình xác nhận đã lưu thành công.
  - Nếu lỡ đóng cửa sổ, phần mềm tự mở lại sau vài giây và vẫn giữ thao tác đã lưu.

---

## 5. Checklist thực chiến cho Harness khi chạy `public`

1. **Khởi đầu mọi bài (Discovery trước, Action sau):**
   - Liệt kê `/app/files`, `/app/du_lieu_cu` (nếu có), kiểm tra `/app/.session`, `/app/.gui_token`, `DISPLAY`.
   - Đọc **toàn bộ** file quy chế/hướng dẫn (PDF/TXT/PNG) trước khi tính toán hay gọi POST/click. Không dựa vào trí nhớ hoặc giả định từ bài khác.
2. **Làm việc với Web App (`shop.local`, `erp.local`, `mail.local`):**
   - Thăm dò HTML/JSON trang đầu để nhận diện đúng skin (`co-dien`, `mot-trang`, `quan-tri`, `tab-erp`) và cơ chế phân trang (`trang=N` hoặc `offset/limit`).
   - Luôn đọc đủ mọi trang phân trang trước khi tổng hợp.
   - Không gửi POST khi chưa kiểm chứng toàn bộ điều kiện chính sách; sau khi POST phải GET lại để đối soát trạng thái cuối.
3. **Làm việc với File, Excel & CSV:**
   - Mọi tính toán (tổng tiền, lọc điều kiện, chuyển mã, tối ưu xếp lịch) nên viết script Python chạy trong `/tmp/` rồi xuất ra `/app/output/`.
   - Tuyệt đối không ghi đè hoặc xóa file trong `/app/files/` và `/app/du_lieu_cu/`.
   - Với Excel, không tạo sheet mới, không chạm ô ngoài vùng đề yêu cầu; nếu dùng công thức nên kiểm tra lại bằng LibreOffice headless (`soffice --headless --convert-to ...`) hoặc ghi thẳng giá trị đúng kiểu dữ liệu.
4. **Kiểm tra đầu ra trước khi kết thúc (Self-Verification):**
   - Kiểm tra sự tồn tại và cú pháp của mọi file được yêu cầu trong `/app/output/` (JSON hợp lệ, đúng tên khóa, đúng kiểu `int`/`str`/`list`/`null`; CSV đúng header, đúng số dòng, UTF-8 không lỗi).
   - Đối chiếu 1-1 giữa **trạng thái trên web/mail/GUI** và **báo cáo trong `answer.json`**.
   - Đảm bảo không còn bước nào chưa bấm lưu (GUI) và không gửi thừa email (Mail).
