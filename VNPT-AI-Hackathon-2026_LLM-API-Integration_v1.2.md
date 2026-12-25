# TÀI LIỆU MÔ TẢ TÍCH HỢP LLM API — Track 2 - The Builder (v1.2)

> **Tập đoàn Bưu chính Viễn thông Việt Nam — Công ty Công nghệ Thông tin VNPT**  
> **LLM API Compatible**  
> VNPT AI Hackathon - Sovereign Intelligence, NOW! | **Phiên bản 1.2, ngày 24/12/2026**

---

## 1. GIỚI THIỆU

### 1.1. Mục đích

Tài liệu mô tả cách tích hợp LLM API của Track 2 - The Builder.

### 1.2. Phạm vi

Tài liệu áp dụng cho ba mô hình **V Flash**, **V Swift** và **V Pro** do BTC cung cấp. API tương thích chuẩn **OpenAI Chat Completions**, do đó đội có thể dùng SDK `openai` hoặc gửi yêu cầu HTTP trực tiếp.

### 1.3. Đối tượng sử dụng

Các đội thi Track 2 - The Builder, cuộc thi VNPT AI Hackathon - Sovereign Intelligence, NOW!

---

## 2. QUY TRÌNH

1. Đăng nhập cổng thông tin cuộc thi và tải API key của đội tại mục **Download API Keys**.
2. Tạo tệp `.env.team` tại thư mục gốc của starter kit, gồm ba dòng:
   ```env
   VNPTAI_API_KEY=<API key của đội>
   VNPTAI_BASE_URL=https://api.genai.vnpt.vn/llm/v1
   VNPTAI_MODELS=vnptai-hackathon-2026/v-swift,vnptai-hackathon-2026/v-flash,vnptai-hackathon-2026/v-pro
   ```
3. Chạy lệnh `track2 doctor` để kiểm tra API key, địa chỉ gateway và tên mô hình.
4. Gọi API từ harness theo **mục 3** và **mục 4.1**.

Harness quyết định dùng mô hình nào ở từng bước. Mỗi yêu cầu ghi tên mô hình trong trường `model` (mục 4.1).

> **Quy định:** mọi yêu cầu gọi mô hình phải đi qua gateway của BTC bằng API key của đội. Đội được chọn và kết hợp ba mô hình do BTC cung cấp. Sử dụng mô hình ngoài danh sách là hành vi dẫn đến bị loại.

---

## 3. GIAO TIẾP API

### 3.1. Danh sách mô hình

| Mô hình | Tên mô hình (`model`) | Phù hợp với | Ngữ cảnh | Suy luận |
|---|---|---|---|---|
| V Flash | `vnptai-hackathon-2026/v-flash` | Lập trình, tác vụ đơn giản | 128K token | Bật hoặc tắt |
| V Swift | `vnptai-hackathon-2026/v-swift` | Phần lớn tác vụ | 64K token | Bật hoặc tắt |
| V Pro | `vnptai-hackathon-2026/v-pro` | Tác vụ phức tạp, chuỗi thao tác dài | 64K token | Ba mức |

Cả ba mô hình đều nhận **văn bản và ảnh**, đều gọi được công cụ. Suy luận **mặc định tắt**.

Giới hạn ngữ cảnh tính trên toàn bộ tin nhắn, ảnh, khai báo công cụ, phần suy luận và câu trả lời. Với nhiệm vụ nhiều bước, harness cần rút gọn lịch sử hội thoại trước khi chạm giới hạn này.

### 3.2. Sinh câu trả lời từ LLM

- **Endpoint:** `https://api.genai.vnpt.vn/llm/v1/chat/completions`
- **Chức năng:** Sinh câu trả lời từ lịch sử hội thoại. Ba mô hình dùng chung endpoint này, chọn mô hình bằng trường `model`.
- **Quota:** **200.000 token/phút** và **20 yêu cầu/phút** cho API key của đội (mục 3.8). Khi vượt hạn mức, gateway trả về mã `429`.
- **Method:** `POST`

#### Request HEADER

| Tên trường | Giá trị | Bắt buộc | Mô tả |
|---|---|---|---|
| `Content-Type` | `application/json` | x | Định dạng dữ liệu, mã hóa UTF-8. |
| `Authorization` | `Bearer ${VNPTAI_API_KEY}` | x | API key của đội. |

#### Request BODY

| Tên trường | Kiểu dữ liệu | Bắt buộc | Mô tả |
|---|---|---|---|
| `model` | `string` | x | Tên mô hình (mục 3.1). |
| `messages` | `array` | x | Lịch sử hội thoại. Mỗi tin nhắn gồm `role` (`system`, `user`, `assistant` hoặc `tool`) và `content`. Chỉ dùng **một** tin nhắn `system`, đặt ở đầu. Khi thiếu `system`, mô hình thường mở đầu bằng lời chào và tự giới thiệu. |
| `max_tokens` | `integer` | | Số token tối đa mô hình được sinh, gồm cả phần suy luận. |
| `temperature` | `number` | | Độ ngẫu nhiên của câu trả lời, từ `0` đến `2`. Giá trị tham khảo: `1.0` khi bật suy luận, `0.7` khi tắt. |
| `top_p` | `number` | | Chỉ chọn trong nhóm từ có tổng xác suất đạt ngưỡng này, lớn hơn `0` và không quá `1`. Giá trị tham khảo: `0.95` khi bật suy luận, `0.8` khi tắt. |
| `top_k` | `integer` | | Chỉ chọn trong K từ có xác suất cao nhất. |
| `frequency_penalty`, `presence_penalty` | `number` | | Từ `-2` đến `2`. Giá trị dương hạn chế lặp từ. |
| `repetition_penalty` | `number` | | Giá trị lớn hơn `1` hạn chế lặp từ. |
| `stop` | `string`, `array` | | Mô hình dừng khi gặp chuỗi này. Câu trả lời không chứa chuỗi dừng. |
| `n` | `integer` | | Số câu trả lời cho một yêu cầu. Mặc định `1`. |
| `response_format` | `object` | | `{"type": "json_object"}`: câu trả lời là JSON hợp lệ. `{"type": "json_schema", ...}`: câu trả lời theo đúng cấu trúc đã khai báo. |
| `tools` | `array` | | Danh sách công cụ mô hình được phép gọi (mục 3.5). |
| `tool_choice` | `string`, `object` | | `auto` (mặc định): mô hình tự quyết định. `required`: bắt buộc gọi công cụ. Có thể chỉ định tên một công cụ. |
| `parallel_tool_calls` | `boolean` | | `false`: mỗi lượt gọi tối đa một công cụ. Mặc định `true`. |
| `chat_template_kwargs` | `object` | | Bật hoặc tắt suy luận của V Flash và V Swift (mục 3.3). |
| `reasoning_effort` | `string` | | Mức suy luận của V Pro (mục 3.3). |
| `stream` | `boolean` | | `true`: nhận kết quả theo luồng (mục 3.6). Mặc định `false`. |
| `logprobs`, `top_logprobs` | `boolean`, `integer` | | Trả về xác suất của từng token. `top_logprobs` là số token có xác suất cao nhất ở mỗi vị trí, từ `0` đến `20`. |

> **Lưu ý:** `top_k`, `repetition_penalty` và `chat_template_kwargs` không thuộc chuẩn OpenAI. Với SDK `openai`, đặt các tham số này trong `extra_body`.

#### Response

| Tên trường | Kiểu dữ liệu | Mô tả |
|---|---|---|
| `id` | `string` | Mã của phản hồi. Harness ghi mã này vào `trajectory.json` cùng nội dung mô hình trả lời. |
| `choices[0].message.content` | `string` | Nội dung trả lời. Có giá trị `null` khi mô hình chỉ yêu cầu gọi công cụ. |
| `choices[0].message.reasoning_content` | `string` | Phần suy luận. Trường này chỉ có khi mô hình suy luận. |
| `choices[0].message.tool_calls` | `array` | Các công cụ mô hình yêu cầu gọi (mục 3.5). |
| `choices[0].finish_reason` | `string` | `stop`: mô hình đã trả lời xong. `length`: đã dùng hết `max_tokens`, câu trả lời bị cắt. `tool_calls`: mô hình đang chờ kết quả của công cụ. |
| `usage` | `object` | Số token đầu vào, đầu ra và tổng số token. |

#### Ví dụ (Output đã rút gọn)

**Input:**

```bash
set -a; source .env.team; set +a
curl "$VNPTAI_BASE_URL/chat/completions" \
  -H "Authorization: Bearer $VNPTAI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "vnptai-hackathon-2026/v-swift",
    "messages": [
      {"role": "system", "content": "Trả lời ngắn gọn, không chào hỏi."},
      {"role": "user", "content": "Thủ đô của Việt Nam là gì?"}
    ],
    "max_tokens": 1024
  }'
```

**Output:**

```json
{
  "id": "chatcmpl-64448089-7c0f-...",
  "object": "chat.completion",
  "created": 1797863091,
  "model": "vnptai-hackathon-2026/v-swift",
  "choices": [{
    "index": 0,
    "message": {
      "role": "assistant",
      "content": "Thủ đô của Việt Nam là Hà Nội.",
      "tool_calls": null
    },
    "finish_reason": "stop"
  }],
  "usage": {
    "prompt_tokens": 109,
    "completion_tokens": 11,
    "total_tokens": 120
  }
}
```

#### Giao tiếp bằng mã nguồn Python

Đoạn mã dùng SDK `openai`, đã có trong starter kit. Các ví dụ ở những mục sau dùng lại `client`, `messages` và tên mô hình của đoạn mã này.

```python
import os
from openai import OpenAI

FLASH = "vnptai-hackathon-2026/v-flash"
SWIFT = "vnptai-hackathon-2026/v-swift"
PRO = "vnptai-hackathon-2026/v-pro"

client = OpenAI(
    base_url=os.environ["VNPTAI_BASE_URL"],
    api_key=os.environ["VNPTAI_API_KEY"],
    timeout=120,  # giây
    max_retries=2,
)

messages = [
    {"role": "system", "content": "Trả lời ngắn gọn, không chào hỏi."},
    {"role": "user", "content": "Đổi ngày 22/12/2026 sang dạng YYYY-MM-DD."},
]

response = client.chat.completions.create(
    model=SWIFT,
    messages=messages,
    max_tokens=1024,
)

print(response.choices[0].message.content)
print("Số token:", response.usage.total_tokens)
```

---

### 3.3. Điều khiển suy luận

Khi bật suy luận, mô hình phân tích vấn đề trước khi trả lời. Kết quả thường tốt hơn với yêu cầu khó, đổi lại tốn thêm thời gian và token. Cách bật khác nhau theo mô hình:

| Mô hình | Tham số | Giá trị |
|---|---|---|
| V Flash, V Swift | `enable_thinking`, đặt trong `chat_template_kwargs` | `true`: bật suy luận. `false`: tắt suy luận (mặc định). |
| V Pro | `reasoning_effort` | Không hỗ trợ giá trị `minimal`, `high` và `max`. `low`: mức thấp. `medium`: mức trung bình. `xhigh`: mức cao nhất. Bỏ trống: tắt suy luận. |

**Ví dụ bật suy luận với V Flash:**

```python
response = client.chat.completions.create(
    model=FLASH,
    messages=messages,
    max_tokens=8192,
    extra_body={"chat_template_kwargs": {"enable_thinking": True}},
)
```

**Ví dụ chọn mức suy luận với V Pro:**

```python
response = client.chat.completions.create(
    model=PRO,
    messages=messages,
    max_tokens=8192,
    reasoning_effort="medium",
)
```

**Khi gửi HTTP trực tiếp**, đặt `chat_template_kwargs` ở cấp ngoài cùng của JSON:

```json
{
  "model": "vnptai-hackathon-2026/v-flash",
  "messages": [{"role": "user", "content": "Thủ đô của Việt Nam là gì?"}],
  "max_tokens": 8192,
  "chat_template_kwargs": {"enable_thinking": true}
}
```

> **Lưu ý:** khi bật suy luận, nên đặt `max_tokens` từ `8192` trở lên vì phần suy luận cũng tính vào giới hạn này. Nếu `content` rỗng và `finish_reason` là `length`, phần suy luận đã dùng hết `max_tokens`: cần tăng `max_tokens`, giảm mức suy luận hoặc tắt suy luận.

---

### 3.4. Gửi ảnh

Cả ba mô hình đều nhận ảnh. Mã hóa ảnh dạng base64 và đặt trong phần tử `image_url` của tin nhắn `user` hoặc `tool`:

```python
import base64

with open("hoa-don.png", "rb") as f:
    data = base64.b64encode(f.read()).decode()

response = client.chat.completions.create(
    model=SWIFT,
    messages=[
        {"role": "system", "content": "Trả lời ngắn gọn, không chào hỏi."},
        {"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}},
            {"type": "text", "text": "Đọc số hóa đơn trong ảnh."},
        ]},
    ],
    max_tokens=1024,
)

print(response.choices[0].message.content)
```

- Khai báo đúng định dạng ảnh ở đầu chuỗi, ví dụ `image/png` hoặc `image/jpeg`.
- Ảnh dùng khoảng **1 token cho mỗi 1.024 điểm ảnh**, ví dụ ảnh `1920 x 1080` dùng khoảng `2.000` token. Nên cắt lấy vùng cần đọc hoặc giảm kích thước trước khi gửi.
- **Không đặt ảnh trong tin nhắn `system`** vì mô hình không đọc được.

---

### 3.5. Gọi công cụ

Tính năng gọi công cụ (`tool calling`) cho phép mô hình yêu cầu harness thực hiện một thao tác, sau đó dùng kết quả để quyết định bước tiếp theo. Mỗi vòng gồm ba bước:

1. Harness gửi lịch sử hội thoại và danh sách `tools`.
2. Mô hình trả về `tool_calls`. Harness chạy công cụ tương ứng.
3. Harness gửi kết quả bằng tin nhắn `tool` kèm `tool_call_id`, rồi gọi lại mô hình.

**Ví dụ khai báo công cụ chạy lệnh shell:**

```python
tools = [{
    "type": "function",
    "function": {
        "name": "run_shell",
        "description": "Chạy một lệnh shell trong container của nhiệm vụ.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
}]
```

**Vòng lặp gọi công cụ**, kết thúc khi phản hồi không còn `tool_calls`:

```python
import json

messages = [
    {"role": "system", "content": "Dùng công cụ để hoàn thành nhiệm vụ."},
    {"role": "user", "content": "Đếm số tệp trong /app/data."},
]

for step in range(20):  # giới hạn số bước
    response = client.chat.completions.create(
        model=PRO,
        messages=messages,
        tools=tools,
        max_tokens=8192,
        reasoning_effort="medium",
    )
    message = response.choices[0].message
    messages.append(message.model_dump(exclude_none=True))
    if not message.tool_calls:
        print(message.content)
        break
    for call in message.tool_calls:
        args = json.loads(call.function.arguments)
        messages.append({
            "role": "tool",
            "tool_call_id": call.id,
            "content": run_shell(args["command"]),  # hàm do đội viết
        })
```

- Ở chế độ `auto`, mô hình có thể trả lệnh dạng văn bản thay vì `tool_calls`, nhất là V Flash. Nếu bước đó bắt buộc gọi công cụ, đặt `tool_choice` là `required`.
- `arguments` là chuỗi JSON do mô hình sinh, có thể sai định dạng hoặc sai tên tham số. Harness cần kiểm tra trước khi thực thi.
- Giữ nguyên tin nhắn `assistant` có `tool_calls` trong lịch sử. Mỗi `tool_call_id` cần đúng một tin nhắn `tool` trả lời.

---

### 3.6. Nhận kết quả theo luồng

Với `stream=True`, câu trả lời được gửi thành nhiều phần nhỏ ngay khi mô hình sinh ra:

```python
stream = client.chat.completions.create(
    model=SWIFT,
    messages=messages,
    max_tokens=1024,
    stream=True,
    stream_options={"include_usage": True},
)

usage = None
for chunk in stream:
    if chunk.choices and chunk.choices[0].delta.content:
        print(chunk.choices[0].delta.content, end="", flush=True)
    usage = chunk.usage or usage

print("\nSố token:", usage.total_tokens)
```

Khi gửi HTTP trực tiếp, mỗi phần dữ liệu bắt đầu bằng `data: ` và luồng kết thúc bằng dòng `data: [DONE]`. Phần suy luận, nếu có, nằm ở `delta.reasoning_content`.

---

### 3.7. Mã lỗi

Khi yêu cầu không thành công, gateway trả về đối tượng `error`:

```json
{
  "error": {
    "code": "IDG-00000418",
    "message": "Virtual key not found or has been deleted",
    "stage": "vnpt",
    "type": "PolicyViolationError"
  }
}
```

| Mã HTTP và `error.code` | Nguyên nhân | Cách xử lý |
|---|---|---|
| `400` / `policy_service_error` | Yêu cầu thiếu API key. | Kiểm tra header `Authorization`. |
| `400` / `IDG-00000418` | API key hoặc tên mô hình không tồn tại. | Đọc `error.message`: `Virtual key`: API key sai hoặc đã bị thu hồi. `Proxy model`: tên mô hình sai. |
| `400` / `bad_request` | Đầu vào vượt giới hạn ngữ cảnh. | Rút gọn lịch sử hội thoại hoặc giảm kích thước ảnh. |
| `400` / `invalid_request` | Yêu cầu thiếu trường bắt buộc. | Bổ sung trường nêu trong `error.message`. |
| `403` / `IDG-00000403` | API key không có quyền dùng mô hình này. | Đối chiếu tên mô hình với mục 3.1. |
| `404` | Sai đường dẫn. Khi chạy `track2 doctor`, cũng có thể do sai API key. | Đối chiếu địa chỉ gateway và endpoint với mục 3.2, kiểm tra lại API key. |
| `429` | Vượt hạn mức số token hoặc số yêu cầu (mục 3.8). | Chờ sang phút kế tiếp rồi gửi lại. Giảm số yêu cầu đồng thời hoặc số token của mỗi yêu cầu. |
| `500` / `http_500` / `internal_error` | Tham số hoặc định dạng không hợp lệ, hoặc lỗi của mô hình. | Đọc `error.message`. Nếu nêu lỗi của yêu cầu thì sửa yêu cầu, nếu không thì gửi lại. |
| `503` | Dịch vụ tạm thời gián đoạn. | Chờ rồi gửi lại. |

> **Lưu ý:** mã `500` chưa chắc là lỗi hệ thống. Tham số sai cũng trả về `500`, vì vậy cần đọc `error.message` trước khi gửi lại.

Với SDK `openai`, mã `400` là ngoại lệ `BadRequestError`, mã `403` là `PermissionDeniedError`, mã `500` là `InternalServerError`. SDK tự gửi lại khi gặp mã `429` và `5xx`.

---

### 3.8. Hạn mức sử dụng *(Mới ở v1.2)*

Mỗi API key được dùng tối đa **200.000 token/phút** và **20 yêu cầu/phút**, tính chung cả ba mô hình. Hạn mức này được đặt lại sau mỗi phút. Khi đội dùng cả ba mô hình, số token được phân bổ cho **V Flash**, **V Swift** và **V Pro** theo tỉ lệ **6:5:4**, tương ứng với các mức sau:

| Hạn mức | V Flash | V Swift | V Pro | Tổng |
|---|---:|---:|---:|---:|
| **Token mỗi phút** | 80.000 | 66.700 | 53.300 | 200.000 |
| **Token mỗi ngày** | 60 triệu | 50 triệu | 40 triệu | 150 triệu |

- Mọi nhiệm vụ chạy song song dùng chung hạn mức của đội. Nếu thường xuyên gặp mã `429`, giảm số nhiệm vụ chạy song song (tham số `-n` của lệnh `track2 batch run`) hoặc rút gọn ngữ cảnh.
- Khi gặp mã `429`, SDK `openai` thường chỉ chờ vài giây rồi gửi lại, có thể vẫn nằm trong phút đã hết hạn mức. Harness nên bắt ngoại lệ `openai.RateLimitError` và chờ sang phút kế tiếp.

---

## 4. NHỮNG VẤN ĐỀ KHÁC

### 4.1. Gọi API trong harness

Khi chạy bằng lệnh `track2`, harness nhận địa chỉ gateway và API key qua `self.model_connection`, nhận danh sách mô hình qua biến môi trường `VNPTAI_MODELS`:

```python
import os
from openai import AsyncOpenAI

async def run(self, instruction, environment, context):
    names = os.environ["VNPTAI_MODELS"].split(",")
    models = {name.split("/")[-1]: name for name in names}
    client = AsyncOpenAI(
        base_url=self.model_connection.resolved_base_url,
        api_key=self.model_connection.api_key,
        timeout=120,
        max_retries=2,
    )
```

Harness tự chọn mô hình cho từng bước. Ví dụ sau, vẫn trong hàm `run`, dùng V Pro để lập kế hoạch và V Flash để viết lệnh:

```python
    # bước lập kế hoạch
    plan = await client.chat.completions.create(
        model=models["v-pro"],
        messages=[
            {"role": "system", "content": "Lập kế hoạch từng bước."},
            {"role": "user", "content": instruction},
        ],
        max_tokens=8192,
        reasoning_effort="medium",
    )

    # bước viết lệnh
    command = await client.chat.completions.create(
        model=models["v-flash"],
        messages=[
            {"role": "system", "content": "Chỉ trả lời một lệnh shell."},
            {"role": "user", "content": plan.choices[0].message.content},
        ],
        max_tokens=1024,
    )
```

Harness cần dùng `AsyncOpenAI`. Các nhiệm vụ chạy song song trong cùng một tiến trình, vì vậy một lời gọi đồng bộ sẽ làm dừng các nhiệm vụ còn lại. Cách khai báo lớp harness được trình bày trong tệp `README.md` của starter kit.

### 4.2. Thời gian chờ và thử lại

- **Đặt `timeout` cho mỗi yêu cầu.** Thời gian phản hồi thay đổi theo tải của hệ thống. Mỗi nhiệm vụ chạy tối đa 10 phút, bằng thời gian chờ mặc định của SDK `openai`. Nếu không đặt `timeout`, một yêu cầu bị treo có thể chiếm hết thời gian của nhiệm vụ.
- **Tính cả thời gian thử lại.** SDK tự gửi lại khi hết thời gian chờ, mất kết nối, gặp mã `429` hoặc `5xx`. Với `timeout=120` và `max_retries=2`, một lời gọi có thể kéo dài tới **6 phút**.
- **Tự xử lý lỗi trong harness.** Nếu yêu cầu vẫn lỗi sau khi SDK đã thử lại, harness cần bắt ngoại lệ, sau đó chờ và gửi lại, rút gọn ngữ cảnh hoặc chuyển sang mô hình khác. Lớp `openai.APIError` bao gồm mọi lỗi gọi API của SDK. Nhiệm vụ có harness dừng vì lỗi nhận **0 điểm**.

### 4.3. Bảo mật API key

- Không chia sẻ API key. Không đưa API key vào mã nguồn, kho git, Docker image hoặc log.
- Harness đọc API key, địa chỉ gateway và tên mô hình từ cấu hình được truyền vào (mục 4.1), không ghi cố định trong mã nguồn. Ở vòng 2, BTC truyền các giá trị này khi chạy harness.
- Lệnh `track2 submit pack` từ chối đóng gói nếu phát hiện API key trong tệp kết quả.
- Nếu API key bị lộ, đội báo ngay cho BTC để thu hồi.

### 4.4. Hỗ trợ

- **Email:** `vnptai@vnpt.vn`
- **Hotline:** `088 956 1166`

Khi báo lỗi, đội gửi kèm thời điểm xảy ra, tên mô hình, mã HTTP, nội dung `error` và `id` của phản hồi nếu có. **Không gửi API key.**

---

## 5. TÀI LIỆU THAM KHẢO

### 5.1. Tài liệu của cuộc thi

| STT | Tên tài liệu | Vị trí lưu trữ |
|---|---|---|
| 1 | Hướng dẫn cài đặt và sử dụng starter kit | Tệp `README.md` tại thư mục gốc của starter kit |
| 2 | Thể lệ cuộc thi | `vnptai.io/sovereign-intelligence-now` |

### 5.2. Các tài liệu khác

| STT | Tên tài liệu | Vị trí lưu trữ |
|---|---|---|
| 1 | OpenAI API Reference, phần Chat Completions | `developers.openai.com/api/reference/resources/chat` |
| 2 | SDK `openai` cho Python | `github.com/openai/openai-python` |
