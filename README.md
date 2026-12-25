# Track 2 Lab

**TeamAgent 1.5.0** · [So sánh API v1.2, Vòng 2 & Code](docs/SO_SANH_V12_VONG2_VA_CODE.md) · [Kiểm tra harness 1.3.0](docs/HARNESS_130.md) · [Phân tích 6 bài mẫu & 100 bài public](docs/EXAMPLES_TO_PUBLIC.md)

[Thử API VNPT và giải bài mẫu](docs/VNPT.md) · [Hướng dẫn nộp Vòng 1](HUONG_DAN_NOP_BAI_TRACK2.md) · [Hướng dẫn nộp Vòng 2](HUONG_DAN_NOP_BAI_VONG_2.md)

Quy định gốc nằm ở [README của kit](kit/README.md) và [tài liệu LLM API v1.2](VNPT-AI-Hackathon-2026_LLM-API-Integration_v1.2.md). Đóng gói Vòng 2 xem [back/round2/README.md](back/round2/README.md).

## Chạy trên máy đã thiết lập

Từ thư mục gốc của repo, chạy PowerShell sau nếu dịch vụ chưa bật.

```powershell
Set-Location back
.\.venv\Scripts\python.exe -m lab
```

Mở [Track 2 Lab](http://127.0.0.1:8765). Chọn nhóm D1–D6, bộ đề hoặc môi trường rồi bấm **Chạy kiểm tra**. Bấm một dòng để đọc đề, xem từng bước hoặc chạy riêng bài đó. Mỗi vạch tương ứng một bài trong bộ lọc. Mỗi lần chạy thay thế kết quả trước trong RAM. Dừng máy chủ bằng Ctrl+C.

## Cài lại trên Windows

Cần uv, Node.js 24 và npm. Chạy tại gốc repo. Dùng đường dẫn tương đối tới kit từ đây.

```powershell
uv venv back/.venv --python 3.12
uv pip install --python back/.venv/Scripts/python.exe -r back/requirements.txt
npm.cmd --prefix fontend ci
npm.cmd --prefix fontend run build
Set-Location back
.\.venv\Scripts\python.exe -m lab
```

Khi phát triển giao diện, chạy thêm `npm.cmd --prefix fontend run dev` từ gốc repo. Vite chuyển tiếp /api tới Python. Build lại sau khi sửa TSX để cập nhật giao diện cổng 8765.

## Kiểm thử

Từ gốc repo, giữ máy chủ đang chạy cho bài test Chrome. Bài test giao diện sẽ thay kết quả mới nhất trong RAM.

```powershell
Push-Location back
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Pop-Location
npm.cmd --prefix fontend test
```

## Mở rộng

- `back/lab/catalog.py` đọc danh mục chính thức. Thêm hàm nhận Task vào CHECKS, phát sinh ValueError với lý do ngắn khi thất bại. Thêm test trong back/tests.
- `back/lab/runner.py` quản lý hàng đợi và kết quả. `back/lab/__main__.py` phục vụ HTTP cục bộ. GET /api/tasks trả danh mục, POST /api/run nhận mảng tên bài, GET /api/run trả trạng thái mới nhất.
- `back/agent.py` là điểm vào Harbor. `back/harness/loop.py` quản lý hội thoại và trajectory. Đăng ký schema và hàm async trong TOOLS của `tools.py`. Mọi thao tác của agent phải ở trong container qua environment. Giữ mã kiểm tra trên máy riêng trong lab.
- `fontend/src/main.tsx` hiển thị trạng thái từ Python. Nhãn File, Web, GUI và X11 được suy ra từ đề, có thể cần điều chỉnh khi bộ đề thay đổi.

## Chạy agent thật trong WSL

Dùng môi trường Linux riêng có Docker, uv và Python 3.12. Tạo kit/.env.team theo tài liệu BTC trước khi chạy doctor hoặc gọi model. Các lệnh dưới đây có thể tải image và tiêu token khi chạy TeamAgent. Chạy từ gốc repo trong WSL.

```bash
uv venv --python 3.12 ~/.venvs/vnpt-track2
source ~/.venvs/vnpt-track2/bin/activate
uv pip install -r back/requirements.txt
export PYTHONPATH="$PWD/back${PYTHONPATH:+:$PYTHONPATH}"
cd kit
track2 doctor
track2 run -p tasks/examples/d2.tra-nhieu-ma.s0004 -a oracle
track2 run -p tasks/examples/d2.tra-nhieu-ma.s0004 --agent-import-path agent:TeamAgent
```

Kỳ vọng oracle đạt 1.0. Kiểm tra result.json và agent/trajectory.json trong jobs. Giữ nguyên dữ liệu kit, job và file nộp. Không đưa khóa vào log hoặc Git.


[Xem hướng dẫn nộp bài trên dashboard](docs/NOP_BAI.md) · [So sánh API v1.2, Vòng 2 và mã nguồn](docs/SO_SANH_V12_VONG2_VA_CODE.md)
