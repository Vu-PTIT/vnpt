# TeamAgent 0.3 · Đối chiếu b0003 và kiểm thử cục bộ

**Điểm người dùng cung cấp là 26,4/100. Mục tiêu tiếp theo là 90/100. Chưa có điểm mới.** Bài public thiếu bộ chấm cục bộ. Một tiến trình kết thúc bình thường vẫn có thể để lại sai số tiền, sai nội dung hoặc thiếu giao dịch.

![Bộ lọc chẩn đoán và tỷ lệ lượt theo model](assets/b0003-signals.png)

## Đọc kết quả

[Tải bảng Excel 100 bài](B0003_AUDIT.xlsx) · [Dữ liệu CSV](B0003_AUDIT.csv). Sheet Tổng quan phân tách sáu nhóm. Trong Chi tiết, lọc cột M để xem 11 cảnh báo giao dịch, cột J để xem cấu trúc và cột L để tìm tình trạng hết bước. Thời gian trên bảng là thời gian cả lượt do Harbor ghi, có thể dài hơn thời gian agent. Một ô cảnh báo trống không xác nhận bài đúng.

Vào **Nộp bài Track 2 → Theo dõi tiến độ → b0003**. Bấm một dấu hiệu để lọc bài. Mở **Xem từng bước** trên dòng cần xem, chọn số thứ tự để biết model và công cụ. Log mới có thêm pha thực hiện, thời gian chờ hàng đợi, thời gian API, thời gian công cụ và kết quả kiểm tra. Bảng cũ chỉ hiển thị dữ liệu đã có. Các dấu hiệu có thể trùng nhau.

| Quan sát | Kết quả trên bản cũ | Cách diễn giải |
|---|---:|---|
| Không có ngoại lệ | 61 | Gồm 6 lượt hết bước có tệp được bộ kiểm tra cũ chấp nhận |
| Lỗi do hết bước | 33 | Cộng với 6 lượt trên thành 39 bài chạm giới hạn |
| Lỗi thời gian | 6 | 5 agent và 1 lệnh shell |
| Cần đối chiếu giao dịch | 11 | 10 bài kết thúc bình thường và 1 bài lỗi |
| Phản hồi có model yêu cầu | 2.316 | 1.228 Pro, 874 Swift, 214 Flash |

Trong 61 bài kết thúc bình thường, khi áp dụng bộ kiểm tra mới lên đầu ra cũ, 55 qua kiểm tra cấu trúc, 3 cần xem lại khác biệt LF/CRLF, 3 không qua. Ba lỗi là báo cáo đổi giá rỗng, ô tiêu đề E1 của bảng doanh thu bị sửa và dấu chấm thừa ở cuối nơi nhận công văn. **Không cộng các nhóm này để suy ra điểm.** Đối với 39 bài lỗi, 30 thiếu tệp, 8 bài GUI không yêu cầu tệp, 1 có đầu ra qua kiểm tra cấu trúc.

## Dấu hiệu cần ưu tiên

| Nhóm | Bằng chứng trong b0003 | Can thiệp của bản 0.3 |
|---|---|---|
| D1 | Một báo cáo giá rỗng, hai báo cáo tồn cần đối chiếu | Kiểm tra mã SP và danh sách giá. So lượng tồn sau trừ trước với báo cáo trong công cụ phân tích |
| D2 | Đổi nhầm E1, nhiều lượt khảo sát bảng | Cung cấp trước tên sheet và mẫu ô. Viết giá trị tĩnh bằng sheetkit, phát hiện sửa ngoài vùng khai báo |
| D3 | Tệp đã lưu trong Git có CRLF khi checkout trên Windows | Đối chiếu byte nghiêm ngặt khi chạy. Khi xem lại, báo riêng nếu chỉ khác xuống dòng. giu_lai là tệp niêm phong, không được sao chép |
| D4 | 27 cuộc gọi mở 3 ảnh, nhiều lần báo hoàn tất mà chưa được chấp nhận | Nạp trước nhóm 3 ảnh, lưu ghi chú, điền form và chụp kết quả ngay sau thao tác. Không tự suy đoán trạng thái đã lưu |
| D5 | Hai bài dự thầu không có thư đi, một đơn mới thiếu thư, một bài đối chiếu có 0/3 thư | Đọc form và liên kết, dùng khóa ổn định cho thư trả lời. So outbox và số thư dự kiến khi xem lại |
| D6 | Một yêu cầu từ chối vẫn có hai phiếu hoàn 0 đồng. Một báo cáo ghi 4.490.000 đồng nhưng 5 phiếu có tổng 6.640.000 đồng | Chặn payload hoàn tiền không dương nhận diện được, chống thử lại cùng đơn và SKU. Đọc lại dữ liệu sau thao tác |

Phần đối chiếu nhật ký chạy trong lab sau khi có kết quả. Agent trong Harbor không đọc thư mục jobs, dữ liệu chấm hoặc kết quả của lần chạy trước. Kiểm tra thay đổi chỉ có ý nghĩa khi hệ thống có xuất bản ghi đầy đủ. Ngoại lệ, nghiệp vụ hợp lệ không cần thay đổi và cách xuất bản ghi có thể ảnh hưởng đến cảnh báo. Không dùng kết quả kiểm tra để tự gửi lại thư hay giao dịch.

## Lặp lại không dùng VNPT

Chạy PowerShell từ gốc dự án với môi trường đã cài. Hai lệnh xem lại chỉ đọc đầu ra cũ và chạy mã kiểm tra của dự án. Không phát lại lệnh mà model đã viết.

~~~powershell
Set-Location back
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests
.\.venv\Scripts\python.exe -X utf8 -m lab.replay b0003
.\.venv\Scripts\python.exe -X utf8 -m lab.replay b0003 --json
wsl.exe -d Ubuntu --cd "$((Get-Location).Path)" --exec python3 tests/offline_container.py
Set-Location ..
npm.cmd --prefix fontend run build
~~~

Kiểm tra Docker cần image base đã có trên máy. Lệnh dùng chế độ không kéo image, không mạng ngoài, mount nguồn chỉ đọc, tạo dữ liệu trong tmpfs và dừng container riêng khi xong. Kiểm thử web dùng máy chủ loopback và phiên giả. Để thử giao diện, mở máy chủ lab như trong README rồi chạy ở cửa sổ khác:

~~~powershell
$env:LAB_JOB="b0003"
npm.cmd --prefix fontend test
~~~

## Kết quả kiểm chứng

- 63 test Python qua. Có kiểm thử điều phối với phản hồi giả trên 106 đề, bao gồm 23 GUI. Chỉ kiểm tra chọn công cụ, luồng xử lý và điều kiện kết thúc.
- 5 kiểm tra tích hợp ngay trong image base qua, gồm 3 ảnh trong một lượt, chuyển PDF, Excel không pip, nhập tiếng Việt trên X11 giả lập và chống gửi trùng sau HTTP 303.
- Frontend build thành công. Chrome kiểm tra bộ lọc, timeline, màn hình 390 px và kiểm tra cục bộ 106/106 đề. Checksum của 100 bài public và 6 ví dụ khớp bản phát hành.
- Không đo độ chính xác mô hình, giới hạn 429 thật, hành vi trên dịch vụ GUI thật hay hiệu quả chọn mức suy luận bằng các bài test này.

## Nghiên cứu đã áp dụng

- [OpenAI về harness engineering](https://openai.com/index/harness-engineering/) mô tả cách đưa phản hồi vào quy trình làm việc. Agent nhận lỗi cấu trúc cụ thể trước khi dừng và có một lượt rà soát nếu còn ngân sách.
- [Anthropic về thiết kế công cụ](https://www.anthropic.com/research/writing-tools-for-agents) đề xuất theo dõi thời gian, token và lỗi gọi công cụ. Dashboard tách dữ liệu quan sát được khỏi điểm chấm.
- [mini-SWE-agent trên GitHub](https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/agents/default.py) dùng ngân sách lời gọi và chi phí. Ở đây dùng thời gian còn lại và số lượt, với giới hạn riêng cho GUI.
- [OSWorld](https://github.com/xlang-ai/OSWorld) kết hợp thao tác desktop và quan sát ảnh. Bài smoke của dự án kiểm tra cả nội dung thật trong ba ô sau khi gõ, không chỉ sự có mặt của ảnh chụp.
- [τ-bench](https://arxiv.org/abs/2406.12045) đánh giá theo trạng thái dữ liệu cuối và độ ổn định qua nhiều lần. Dự án vận dụng một phần bằng đối chiếu giao dịch đã ghi và báo cáo. Không có trạng thái đáp án chuẩn của public nên chưa thể đo độ đúng hay độ ổn định chính thức.

## Lần đo có model tiếp theo

Khi được phép dùng token, chạy 6 ví dụ có verifier trước. So theo từng bài, không gộp với 100 bài public. Ưu tiên kiểm tra D1, D5 và D6 khi có thay đổi trạng thái. Xem lại các bài có dấu hiệu gửi lặp, thời gian chờ tăng hoặc kết thúc vì giới hạn. So sánh ít nhất hai lần trên cùng cấu hình nếu ngân sách cho phép. Chỉ một batch nộp chính thức mới xác nhận được điểm mới.
