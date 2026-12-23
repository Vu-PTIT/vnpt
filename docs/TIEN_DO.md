# Tiến độ

## TeamAgent 0.3 · 23/12/2026

Xem [báo cáo b0003 và cách chạy kiểm tra](B0003_REVIEW.md). Đây là mốc hiện hành. Các ghi chú bên dưới mô tả những giai đoạn trước.

- Hoàn thành phân tích giao dịch và trace, bộ kiểm tra từng nhóm, helper Excel và web, ghi nhớ dữ liệu ảnh, công cụ GUI và giới hạn thời gian theo tiến độ.
- 63 test Python, 5 bài tích hợp Docker biệt lập, build frontend và Chrome smoke đều qua. 106 đề khớp checksum. Kiểm tra lại đầu ra b0003 chỉ đọc các bản đã lưu.
- Không dùng token VNPT. Chưa đo lại điểm, độ trễ API, 429 hoặc mức tăng điểm. Chưa đóng gói hay nộp batch mới.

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

## Rà soát phiên b0003

Dữ liệu lấy từ result.json và agent/trajectory.json của 100 bài public. Có 61 bài kết thúc không báo ngoại lệ, trong đó 6 bài dừng ở giới hạn bước với tệp hợp lệ về cấu trúc. Không có điểm verifier trong phiên này. 39 bài lỗi gồm 33 hết bước, 5 AgentTimeoutError và 1 lệnh hết 45 giây. Không thấy sự kiện 429 trong log agent. Số lỗi D1–D6 lần lượt là 8, 4, 2, 9, 10 và 6.

Harbor ghi mặc định v-swift cả 100 bài. Trong 2.316 lượt có phản hồi, agent yêu cầu v-pro 1.228 lần, v-swift 874 lần và v-flash 214 lần. 33 bài chỉ gọi Pro, 1 bài chỉ gọi Swift. Log cũ không lưu model trả về từ gateway.

21/23 bài GUI gặp lỗi. Cả 77 lời gọi screen mang tham số khác {}, trong đó 54 lần gửi command dù hàm cũ không nhận tham số. Một bài hóa đơn gọi view_image 27 lần trên 3 ảnh. Các dấu hiệu này giải thích một phần số lượt bị lãng phí. Log cũ thiếu kết quả tool nên chưa quy được từng lỗi cho một nguyên nhân duy nhất.

Đã bổ sung tham số capture cho screen, hướng dẫn sửa lỗi tham số, giới hạn đọc thành công hai lần mỗi ảnh hoặc trang nguồn trong /app/files, kiểm tra đầu ra sớm và cảnh báo sau 410 giây. Đã sửa phân tuyến theo HARNESS.md và hiển thị số lượt yêu cầu theo model. Trajectory mới thêm response_model, elapsed_s, finish và trạng thái công cụ. Giữ nguyên trần 28 lượt và hạn mức thời gian.

Chưa chạy test, build hoặc gọi API theo yêu cầu. Khi được phép, ưu tiên kiểm tra screen và timeout bằng mock, sau đó chạy nhóm nhỏ gồm GUI, hóa đơn, web nhiều trang và đối chiếu số lượt, lỗi, đầu ra và điểm nếu có verifier.

## Sau khi nhận điểm 26,4/100

Mục tiêu lần kế tiếp là 90/100. Chỉ có điểm tổng do người dùng cung cấp. Bộ public không có verifier cục bộ. Không quy 61 bài không có ngoại lệ thành điểm và không dùng kết quả mock để dự báo bảng xếp hạng.

- Kiểm tra lại b0003 thấy báo cáo giá rỗng kèm nhật ký thay đổi bằng 0 và một bài dự thầu báo thư đang chờ xác nhận. Cần theo dõi cả kết quả thực thi lẫn trạng thái ứng dụng.
- Hai bài có thể gọi API đồng thời trong cùng event loop. Giữ khoảng cách giữa thời điểm bắt đầu, tôn trọng thời gian chờ chung sau 429. Đo queue_s, api_s và duration_s của tool. Cần theo dõi khả năng 429 tăng khi chuyển từ nối tiếp sang đồng thời.
- Thêm gui_step chạy lệnh rồi chụp ảnh, note giữ dữ kiện khi rút gọn lịch sử và một lượt rà soát bằng Pro nếu còn thời gian và số bước. Kiểm tra thêm mã SP và lý do, số tệp và báo cáo D3/D5, trạng thái và tiền D6. Không tự gửi lại giao dịch khi chưa rõ trạng thái.
- Đã viết thêm ca kiểm thử nhưng chưa chạy theo yêu cầu. Sau khi được phép, chạy mock trước, sau đó chấm đủ 6 ví dụ và so với baseline, kiểm tra riêng GUI, xác nhận thư, D3 nhiều tệp và 429 khi chạy song song. Chỉ đánh giá mốc 90 bằng điểm chấm chính thức.

Phương pháp tham khảo gồm [đánh giá trạng thái cuối](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) và [ghi chú khi thu gọn ngữ cảnh](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents).

## Sau b0004 — 0.5.0

[Xem phân tích và kế hoạch](B0004_REVIEW.md) cùng [bảng 100 bài](B0004_AUDIT.csv). Đã bật streaming, phát hiện lặp theo trạng thái, điều chỉnh nhịp sau 429 và bổ sung kiểm tra ERP. Đã qua 72 test offline và build frontend. Chưa đo điểm mới.
