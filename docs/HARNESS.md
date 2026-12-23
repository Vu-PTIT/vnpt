# TeamAgent 0.3 · Thiết kế và kiểm thử

## Bản 0.3

[Phân tích b0003, nguồn nghiên cứu và kiểm thử](B0003_REVIEW.md).

- prepare.py thu thập tài liệu từ đúng đường dẫn đề cho phép, có thể kèm ảnh đầu, mẫu workbook hoặc thông tin form. Lỗi đọc ban đầu không đồng nghĩa không có dữ liệu. Agent phải kiểm tra lại nếu thiếu.
- tools/workbook.py và xlsx_writer.py cung cấp sheetkit trong thư mục tạm. Dùng workbook để đọc, patch để sửa ô và create để tạo bảng một sheet. Giới hạn ở chuỗi, số, ô trống. Không dùng thay thư viện Excel đầy đủ khi cần macro, kiểu trình bày, ngày đặc biệt hoặc tính công thức.
- tools/site.py chỉ đọc trang khi chuẩn bị. post_once trong sitekit là lựa chọn khi đề cho phép ghi. Helper đánh dấu khóa trước lần gửi, kể cả khi mất kết nối. Nếu chưa rõ kết quả, đọc trạng thái bằng GET. Không tự đổi khóa để gửi lại. Cơ chế chỉ bảo vệ lệnh đi qua helper. RefundGuard kiểm tra thêm một số payload Python tường minh, không bao phủ mọi script tùy ý.
- gui_step gộp lệnh và ảnh. x11_fill hỗ trợ form X11 D4 có 3–4 ô dùng Tab, chưa bấm Lưu. Ảnh được gửi cho model kiểm tra. Không khẳng định lưu thành công chỉ vì chụp được ảnh.
- Khi báo cáo qua kiểm tra và còn đủ thời gian, agent có thể yêu cầu V Pro rà soát thêm một lần với reasoning_effort thấp. Đây là rà soát cùng lịch sử. Không lưu reasoning_content. Chưa đo tác động trên gateway.
- lab/replay.py và lab/outcomes.py chỉ chạy phía lab trên dữ liệu sau khi hoàn thành. Không được đưa dữ liệu từ các module này vào agent khi chạy nhiệm vụ.

## Tài liệu nghiên cứu và quyết định thiết kế

- [Anthropic · Building effective agents](https://www.anthropic.com/research/building-effective-agents) mô tả phân tuyến yêu cầu và đánh giá đầu ra. TeamAgent đọc nội dung đề, chọn quy trình và chỉ dẫn theo dạng việc. Không gọi thêm model chỉ để phân loại.
- [mini-SWE-agent](https://mini-swe-agent.com/latest/) cho thấy một vòng điều khiển đơn giản với shell có thể hỗ trợ nhiều công việc. Dự án dùng shell trong container cho tính toán, bổ sung xem ảnh và chụp màn hình vì đề có dữ liệu trực quan.
- [Anthropic · Context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) đề xuất thu gọn lịch sử và giữ ghi chú. Harness giữ đề, cặp gọi công cụ và phản hồi gần nhất, bỏ ảnh cũ, giới hạn đầu ra dài. Lịch sử trong trajectory không bị cắt theo cửa sổ hội thoại.
- [OpenAI · Harness engineering](https://openai.com/index/harness-engineering/) và [Anthropic · Demystifying evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) nhấn mạnh vòng phản hồi và đo trạng thái cuối. Bộ kiểm tra trong container phát hiện thiếu tệp và lỗi định dạng. Điểm chuẩn của ví dụ vẫn lấy từ Harbor.

## Luồng chạy

1. back/agent.py lấy thông tin kết nối từ Harbor và tên model từ VNPTAI_MODELS. Không dùng api-keys.json hoặc dữ liệu bài trên máy host trong agent.
2. back/harness/policy.py nhận dạng dạng bài bằng từ khóa. Thiếu dấu hiệu thì dùng hướng dẫn chung. Khi thay đổi đề, kiểm tra lại bằng test_all_instructions. Phân loại đúng bộ hiện tại không đảm bảo đúng đề ẩn.
3. Ưu tiên V Swift ngay sau ảnh. Với văn bản, chọn V Pro khi gặp lỗi, tại mốc rà soát và khi mở đầu D1/D3/D5/D6. Các lượt thường dùng V Flash cho D2 và cho D3 từ lượt thứ ba. D3 mở đầu bằng Pro, sau đó Swift đọc dữ liệu. Swift xử lý D1/D4 thông thường. D5/D6 dùng Swift ở lượt 2–3 để thu thập dữ liệu rồi trở về Pro. Dùng model đầu nếu model cần chọn vắng mặt. Đây là giả thuyết vận hành, chưa có thử nghiệm đối chứng từng model.
4. Model nhận bộ công cụ theo đề, gồm shell, view_image, view_pages, web_forms, read_tables, sales_summary, gui_step, x11_fill và screen. Chụp màn hình chỉ bật cho đề có GUI tương ứng. Chặn lệnh shell giống hệt liên tiếp. Ghi id và phản hồi sau mỗi lượt, cùng model, token, nhóm và dạng bài.
5. Khi model kết thúc, kiểm tra các đường dẫn tệp nêu rõ trong /app/output. JSON phải đọc được, CSV đều số cột, XLSX mở được dưới dạng gói có workbook. Khi sai, chuyển lỗi cho agent sửa. Một số nhóm còn đối chiếu số liệu chéo, thư mục đích hoặc phạm vi ô Excel. Điểm thật phụ thuộc cả dữ liệu nghiệp vụ, thư đã gửi và trạng thái form.

## Tiêu chí theo nhóm

| Nhóm | Cần đối chiếu | Tránh mất điểm |
|---|---|---|
| D1 | Chứng từ, phân trang, đơn vị, tồn và ngày chốt | Chỉ đọc khi tra cứu. Khi cập nhật phải kiểm tra trạng thái thật |
| D2 | Mã, kỳ, kiểu ô, vùng đích, thứ tự tính | Không đổi sheet hoặc ô ngoài phạm vi. Quy chế duyệt GUI có thể chỉ cho một lần |
| D3 | Encoding, quyền, checksum, thời điểm, bản trùng | Giữ nguồn, so khớp tệp và từng dòng bị loại |
| D4 | Ảnh, số tiền, ngày, số lượng, độ rõ | Đối chiếu đúng dòng và trường. GUI phải bấm lưu |
| D5 | Phiên bản, mã thư, người gửi, phụ lục | Đúng số thư và nhãn, dữ liệu ứng dụng khớp báo cáo |
| D6 | Thứ tự quy tắc, số tiền và lý do | Đọc lại trước khi ghi, đối chiếu từng quyết định với trạng thái cuối |

Đọc hướng dẫn từng dạng tại back/harness/prompts/d1.py đến d6.py. Không suy rộng trọng số bộ chấm mẫu sang bài public.

## Giới hạn và chẩn đoán

- Mặc định 28 lượt trong 560 giây. GUI có thể lên 36 lượt một lần nếu ở mốc 24 chưa quá 365 giây và có ít nhất hai lệnh khác nhau thành công trong sáu lượt gần nhất. Dành 18 giây cuối của thời gian đợi API để kiểm tra tệp. Không gọi ba model song song cho cùng một bước.
- back/harness/pacing.py điều phối các yêu cầu cùng vòng lặp asyncio. Cho phép hai yêu cầu đang chờ phản hồi. Giãn cách thời điểm bắt đầu theo tổng token của phản hồi trước từ 1 đến 12 giây. Đây là thông số thử nghiệm, không phải hạn mức VNPT công bố.
- HTTP 429 chờ tối thiểu 15 rồi 30 giây cộng độ trễ ngẫu nhiên và tôn trọng Retry-After. Tối đa ba lần gọi trong một bước. Nếu báo hết quota hoặc cần chờ trên 90 giây, chuyển ngoại lệ cho Harbor. CLI còn có cơ chế retry riêng. Timeout API, lỗi kết nối và 502/503/504 thử lại tối đa hai lần trong bước.
- Không có bộ điều phối toàn đội giữa nhiều tiến trình, máy hoặc yêu cầu thử trực tiếp trên dashboard. Tránh chạy nhiều job khi gateway đang giới hạn. Dashboard mặc định một lượt song song. Nếu 429 liên tục, kiểm tra hạn mức đội trước khi chạy tiếp.
- Dùng mục Nộp bài để chọn riêng D1–D6 và Thử TeamAgent. Xem chi tiết job để đối chiếu reward, số bước, model, tổng token các phản hồi thành công và số lần 429 đã ghi. Token không gồm các yêu cầu không nhận được usage. Giữ nguyên job sau khi chạy.


## Khi một lượt không đạt

Trong chi tiết job, đọc các điều kiện bắt buộc bị vi phạm trước, sau đó mở danh sách các mục chưa đạt. Một lượt có thể có reward dương nhưng vẫn ghi lỗi ở bước kết thúc. Phân biệt kết quả chấm với trạng thái tiến trình.

- Khi giới hạn bước đã hết nhưng tệp hợp lệ và thao tác cuối thành công, termination.json ghi lý do để rà soát. Không suy ra kết quả nghiệp vụ từ kiểm tra cấu trúc.
- documents.py giữ tối đa hai trích đoạn quy chế nêu đích danh trong đề. Agent cần đọc tiếp tài liệu khi phần trích không đầy đủ.
- legacy.py trích bảng mã trong PDF bằng pdftotext. Tác vụ chuyển đổi dữ liệu dùng bản ứng viên trong /tmp của container, ghép 2 byte trước, chuẩn hóa NFC. Nhiều bảng có thể cùng giải mã mà không báo lỗi, nên vẫn phải xét nghĩa văn bản.
- Công cụ shell lọc một số mẫu thông tin phiên. Không coi bộ lọc là bảo đảm loại hết mọi dữ liệu nhạy cảm. Không công khai trajectory hoặc log thô.

## Công cụ theo EXAMPLES_TO_PUBLIC

- Khi đề có `/app/.session`, agent có thể dùng `read_tables` cho URL HTTP nội bộ của shop, ERP hoặc mail trên cổng 8080. Công cụ đọc bảng HTML có hàng tiêu đề hoặc JSON items, theo trang hoặc nextOffset tối đa 400 trang. Mẫu hai dòng trả về kèm đường dẫn JSON tạm trong container. Nếu trang dùng JavaScript, form hoặc liên kết chi tiết, kiểm tra HTML/API bằng shell.
- D1 tra cứu doanh số có thêm `sales_summary`. Đọc quy chế trước, truyền skin, tháng YYYY-MM, close_day (0 nếu không khóa), appendix_from và channel nếu cần. Công cụ tính theo ngày giao, không cộng phí, chuyển khoản hoàn trễ sang tháng lập, lọc Lẻ/Sỉ cho tổng khách và bỏ quà giá 0 khi đếm SKU. Tự áp dụng tiêu chí đồng hạng theo đề. Tệp JSON lưu tổng hợp, không chứa từng giao dịch.
- Trước khi dừng, harness kiểm tra khóa câu hỏi D1, danh sách sheet bài tra nhiều mã D2, tiêu đề nhập liệu D3, cấu trúc hóa đơn và trùng phiếu D4, lịch và báo cáo phỏng vấn D5, mã yêu cầu và lý do hủy đổi D6. Lỗi trả về agent để sửa trong số bước còn lại. D4 GUI không xuất file cần ảnh screen hoặc ảnh do gui_step chụp sau thao tác lưu cuối.
- Kiểm tra cấu trúc không xác nhận thao tác web, email đã gửi hay nội dung ảnh. Agent vẫn phải đọc lại trạng thái sau khi ghi. Test cục bộ dùng dữ liệu mô phỏng cho bốn giao diện. Chưa đo lại điểm Docker/VNPT sau thay đổi này.
