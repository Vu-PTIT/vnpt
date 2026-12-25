# HƯỚNG DẪN NỘP BÀI VÒNG 2 (PRIVATE TEST) — Track 2 - The Builder

> **Tập đoàn Bưu chính Viễn thông Việt Nam — Công ty Công nghệ Thông tin VNPT**  
> **SUBMISSION GUIDELINE — VNPT AI Hackathon – Sovereign Intelligence, Now! - Track 2 The Builder**  
> Vòng 2 (Private Test) | **Phiên bản 1.0 — 12/2026**

---

## 1. Giới thiệu

Tài liệu này quy định cách đóng gói, nộp harness và môi trường chạy harness ở **vòng 2 (Private Test)** của cuộc thi **VNPT AI Hackathon – Sovereign Intelligence, Now! - Track 2 The Builder**.

- Mỗi đội nộp **hai file** trên Google Drive: mã nguồn `code.zip` và image Docker `image.tar.gz`.
- Trên portal, đội điền **đường liên kết** và **mã `sha256`** của từng file.
- Chỉ nhận bài trong ngày **31/12/2026**, từ **00:00 đến 23:59**; mỗi đội nộp **tối đa 3 lần**; **chỉ lần nộp cuối được tính**.
- Sau **23:59 ngày 31/12** không sửa hay nộp bổ sung được.
- BTC chạy chính image đội nộp trên bộ task private, gọi harness giống cách lệnh `track2` gọi ở vòng 1; mã nguồn trong ZIP dùng để BTC kiểm tra.

---

## 2. Nội dung `code.zip`

| Thành phần | Bắt buộc | Ghi chú |
|---|---|---|
| `submission.json` ở gốc ZIP | Có | Xem mục 3 |
| Mã nguồn harness | Có | Khớp từng file với mã trong image, xem dưới bảng |
| `Dockerfile` | Có | Dockerfile đã dùng để dựng image nộp; BTC không dựng lại image để so |
| Danh sách thư viện (`requirements.txt` hoặc `pyproject.toml`) | Có | Cần có dòng `harbor==0.27.0` |
| `README.md` | Có | Cách dựng image từ mã nguồn |
| Báo cáo kỹ thuật `bao_cao_ky_thuat.pdf` ở gốc ZIP | Có | Xem mục 4 |

- **Mã nguồn harness trong `code.zip` phải khớp từng file với mã trong image.** BTC so mọi file trong thư mục gói harness (gói ghi trong `agent_import_path`): đường dẫn trong ZIP tính từ chỗ đặt `submission.json`, đường dẫn trong image tính từ `WORKDIR`.
  - Ví dụ: `agent_import_path` là `goi_cua_doi.agent:LopAgent` thì `goi_cua_doi/` nằm cạnh `submission.json` trong ZIP và nằm ngay trong `WORKDIR` của image, cùng nội dung.
- `code.zip` tối đa **1 GB**.
- **Không đưa key, file `.env.team` hay bất kỳ thông tin bí mật nào** vào `code.zip` hay vào image.

---

## 3. File `submission.json`

Đặt ở gốc ZIP, nội dung:

```json
{"agent_import_path": "goi_cua_doi.agent:LopAgent"}
```

- Giá trị là chuỗi `module:Lớp`, giống chuỗi đội dùng với `--agent-import-path` ở vòng 1.
- Lớp này phải import được từ thư mục `WORKDIR` của image.
- Thiếu file, sai định dạng hoặc không import được thì **bài không được chấm**.

---

## 4. Báo cáo kỹ thuật

Báo cáo kỹ thuật **tối đa 5 trang**, đặt ở gốc `code.zip` (`bao_cao_ky_thuat.pdf`), gồm:

| Phần | Nội dung |
|---|---|
| **Thông tin đội** | Email tài khoản đăng ký, tên đội, thành viên |
| **Tổng quan harness** | Kiến trúc và luồng xử lý một task; cách harness dùng các mô hình; cách làm việc với môi trường task (dòng lệnh, file, màn hình) |
| **Thành phần bên ngoài** | Mã nguồn mở, harness hay framework có sẵn đã dùng hoặc mở rộng (tên, phiên bản, giấy phép, phần đội tự phát triển) |
| **Kết quả vòng 1** | Điểm vòng public |
| **Cam kết** | Chỉ dùng 3 mô hình BTC cung cấp qua gateway của BTC; không dùng dịch vụ hay mô hình AI nào khác; không ghi sẵn đáp án |

---

## 5. Yêu cầu với image

| Yêu cầu | Chi tiết |
|---|---|
| **Số image** | Đúng 1 image trong `image.tar.gz` |
| **Kiến trúc** | `linux/amd64` |
| **Python** | `3.12` |
| **Harbor** | `harbor==0.27.0` cài sẵn trong image |
| **Mã harness** | Nằm trong `WORKDIR` của image (bắt buộc đặt `WORKDIR`), đọc được với người dùng không phải root (`uid 65534`) |
| **Thư viện** | Cài sẵn đầy đủ trong image; lúc chạy không có mạng để cài thêm |
| **Tên image** | Đội tự đặt, ví dụ `harness:v1`; không bắt đầu bằng `btc-` hoặc `doi/`, không dùng tên image có sẵn như `python` hay `ubuntu` |
| **VOLUME** | Không dùng |
| **ENTRYPOINT, CMD** | Không cần; BTC bỏ qua và gọi harness theo `submission.json` |
| **Dung lượng** | `image.tar.gz` tối đa **2 GB** |

### Dockerfile tối thiểu tham khảo (chỉ phần đóng gói)

```dockerfile
FROM --platform=linux/amd64 python:3.12-slim-bookworm
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
WORKDIR /harness
COPY goi_cua_doi /harness/goi_cua_doi
```

- `requirements.txt` cần có dòng `harbor==0.27.0`.
- Chỉ `COPY` đúng thư mục mã harness, **không `COPY` cả thư mục `kit`** (trong đó có `.env.team` chứa key).

---

## 6. Môi trường chạy ở vòng 2

### 6.1. Harness của đội

- Chạy trong **container riêng cho mỗi task**, không có mạng ngoài.
- Hệ thống file **chỉ đọc**, trừ `/tmp` (1 GB), `/work` (1 GB, cũng là `HOME`) và `self.logs_dir`.
- Chạy bằng người dùng không phải root (**`uid 65534`**).
- Container harness được tối đa **2 vCPU** và **4 GB RAM**; dữ liệu ghi vào `/tmp` và `/work` tính vào 4 GB RAM này.
- Thời gian tối đa mỗi task như ghi trong `task.toml`, giống vòng public.
- Vẫn phải ghi `trajectory.json` vào `self.logs_dir` như vòng 1.
- Gọi mô hình như vòng 1: dùng `self.model_connection` và biến môi trường `VNPTAI_MODELS`; không tự ghi địa chỉ gateway hay key vào mã.
- Kết nối mô hình **chỉ nhận `POST /v1/chat/completions` và `GET /v1/models`**; đường khác bị từ chối.
- `VNPTAI_MODELS` gồm 3 tên mô hình, theo **đúng thứ tự**:
  1. `vnptai-hackathon-2026/v-flash`
  2. `vnptai-hackathon-2026/v-swift`
  3. `vnptai-hackathon-2026/v-pro`
- `model_connection.model_id` là tên đầu tiên: `vnptai-hackathon-2026/v-flash`.

> **Lưu ý về thứ tự mô hình ở vòng 2:**
> - Thứ tự trên có thể khác thứ tự trong file `.env.team` đội dùng ở vòng 1.
> - BTC chạy harness theo đúng thứ tự trên, không theo file của đội.
> - Harness chỉ dùng `model_connection.model_id` sẽ gọi `vnptai-hackathon-2026/v-flash`.
> - Đội tự kiểm tra harness gọi đúng mô hình mong muốn với thứ tự này.

### 6.2. Môi trường task

- Harness làm việc với môi trường task qua `environment.exec`, `environment.upload_file`, `environment.upload_dir`, `environment.download_file`, `environment.download_dir` như vòng 1.
- `exec` chạy bằng người dùng mặc định của container task là `root`; tham số `user` dùng như vòng 1.
- Môi trường task ở vòng 2 **không truy cập được mạng ngoài**, kể cả PyPI và Debian; công cụ cần thêm có thể đóng sẵn trong image harness và đưa vào môi trường task qua `upload_file` hoặc `upload_dir`.
- **Task GUI chỉ được làm qua màn hình** (ảnh chụp màn hình và thao tác chuột, bàn phím).

### 6.3. Hạn mức gọi mô hình

- Mỗi task: tối đa **30 request/phút**, **300.000 token/phút** và **5 request đồng thời**, dùng chung cho cả 3 mô hình.
- **Mỗi task có hạn mức riêng**, không dùng chung với task khác.
- Vượt hạn mức, kể cả số request đồng thời, gateway trả lỗi `429`.
- **BTC không chạy lại task vì lỗi gateway (`429`, `5xx`, mất kết nối) hay vì hết giờ**; thời gian chờ và gọi lại tính vào thời gian tối đa của task.
- **Token tính cho đội** (dùng cho **điểm hiệu quả token**) lấy từ phản hồi thành công của gateway; request bị lỗi `429`, `5xx` hay mất kết nối không bị tính token.

---

## 7. Đóng gói và tự kiểm trước khi nộp

> Trên Windows, chạy mọi lệnh trong mục này trong **terminal WSL (Ubuntu)**, không chạy trong PowerShell hay CMD.

1. **Dựng image:**
   ```bash
   docker build --platform linux/amd64 -t harness:v1 .
   ```

2. **Tự kiểm image import được lớp agent** với các giới hạn như vòng 2 (không mạng, hệ thống file chỉ đọc, `uid 65534`, 2 vCPU, 4 GB RAM — thay `goi_cua_doi.agent:LopAgent` bằng chuỗi trong `submission.json`):
   ```bash
   docker run --rm --network none --read-only --user 65534:65534 \
     --tmpfs /tmp:size=1g --tmpfs /work:size=1g -e HOME=/work \
     --cap-drop ALL --security-opt no-new-privileges --memory 4g --cpus 2 \
     -e LITELLM_LOCAL_MODEL_COST_MAP=True --entrypoint python harness:v1 -c "
   import importlib, importlib.metadata, platform
   from harbor.agents.base import BaseAgent
   m, c = 'goi_cua_doi.agent:LopAgent'.split(':')
   cls = getattr(importlib.import_module(m), c)
   assert issubclass(cls, BaseAgent), 'lớp agent phải là lớp con BaseAgent'
   print('OK', platform.python_version(), 'harbor',
         importlib.metadata.version('harbor'))
   "
   docker image inspect -f '{{.Architecture}} {{.Config.WorkingDir}}' harness:v1
   ```
   Kết quả đúng: dòng `OK 3.12.x harbor 0.27.0`, và `amd64` kèm đường dẫn `WORKDIR`.

3. **Xuất image và tính `sha256`:**
   ```bash
   docker save harness:v1 | gzip > image.tar.gz
   sha256sum image.tar.gz code.zip
   ```

---

## 8. Đưa lên Drive và nộp qua portal

1. Tải `code.zip` và `image.tar.gz` lên Google Drive.
2. Chia sẻ từng file ở chế độ **"Bất kỳ ai có đường liên kết"**, quyền xem.
3. Trên portal, điền đường liên kết tới từng file (dạng `https://drive.google.com/file/d/...`, không phải đường liên kết thư mục) và mã `sha256` của từng file.
4. Không xóa, không thay file trên Drive sau khi nộp; file khác mã `sha256` đã nộp thì bài không được chấm.

---

## 9. Các trường hợp bài không được chấm

- Không tải được file từ đường liên kết (chưa mở chia sẻ, đã xóa).
- Mã `sha256` không khớp file trên Drive.
- Thiếu `submission.json`, hoặc lớp khai báo không import được trong image.
- Image không đúng yêu cầu ở mục 5.
- Mã nguồn trong `code.zip` không khớp mã trong image (mục 2): BTC xem xét và có thể không chấm.
- **Vi phạm thể lệ:** dùng mô hình hay dịch vụ AI khác, ghi sẵn đáp án, làm task GUI không qua màn hình. Vi phạm phát hiện sau khi chạy thì đội bị gỡ khỏi bảng kết quả.
