"""Read-only, same-origin table extraction in the task container."""
import shlex
from urllib.parse import urlsplit

WEB = {"type": "function", "function": {
    "name": "read_tables",
    "description": "GET bảng HTML hoặc API JSON items theo URL nội bộ từ đề. Tự đọc trang/nextOffset. Lưu toàn bộ hàng JSON trong /tmp, trả đường dẫn và mẫu. Không ghi web.",
    "parameters": {"type": "object", "properties": {"url": {"type": "string"}},
                   "required": ["url"], "additionalProperties": False}
}}

SCRIPT = r"""
import json, re, sys, tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl, urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.cell = self.row = None
        self.selected = True

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.head = None
        elif tag == "tr":
            self.row = []
        elif tag in ("td","th"):
            self.cell = []
        elif tag == "option":
            self.selected = "selected" in dict(attrs)

    def handle_data(self, text):
        if self.cell is not None and self.selected:
            self.cell.append(text)

    def handle_endtag(self, tag):
        if tag == "select":
            self.selected = True
        elif tag in ("td","th") and self.row is not None and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row:
            if not getattr(self, "head", None):
                self.head = self.row
            elif len(self.row) == len(self.head):
                self.rows.append(dict(zip(self.head, self.row)))
            self.row = None

def collect(url, fetch, parser_factory=None):
    parts = urlsplit(url)
    params = dict(parse_qsl(parts.query, keep_blank_values=True))
    page_key = "page" if "page" in params and "trang" not in params else "trang"
    current = int(params.get(page_key, 1))
    last = current
    rows, seen = [], set()
    for _ in range(400):
        if url in seen:
            raise ValueError("Phân trang lặp")
        seen.add(url)
        text = fetch(url)
        if text.lstrip().startswith(("{","[")):
            data = json.loads(text)
            if isinstance(data, list):
                return rows + data
            if "items" not in data:
                return rows + [data]
            rows.extend(data["items"])
            if data.get("nextOffset") is None:
                return rows
            params["offset"] = str(int(data["nextOffset"]))
        else:
            parser = parser_factory(url) if parser_factory else Tables()
            parser.feed(text)
            rows.extend(parser.rows)
            found = [int(n) for n in re.findall(r"(?:[?&]|&amp;)trang=(\d+)",text)]
            if found:
                page_key = "trang"
            else:
                found = [int(n) for n in re.findall(r"(?:[?&]|&amp;)page=(\d+)",text)]
                if found:
                    page_key = "page"
            last = max([last] + found)
            if current >= last:
                return rows
            current += 1
            params[page_key] = str(current)
        url = parts._replace(query=urlencode(params)).geturl()
    raise ValueError("Quá 400 trang, hãy chia truy vấn")

def fetch(url):
    client = build_opener(NoRedirect)
    cookie = Path("/app/.session").read_text().strip()

    with client.open(Request(url, headers={"Cookie": cookie}), timeout=6) as response:
        return response.read().decode("utf-8-sig")
"""
READ = SCRIPT + r"""
if __name__ == "__main__":
    rows = collect(sys.argv[1], fetch)
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(rows, f, ensure_ascii=False)
        print(f.name, len(rows), "dòng")
    print(json.dumps(rows[:2], ensure_ascii=False)[:1200])
"""


async def read_tables(environment, url, *, origin=""):
    if isinstance(url, str) and url.startswith("/") and not url.startswith("//") and origin:
        url = origin.rstrip("/") + url
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.netloc not in {
            "shop.local:8080", "erp.local:8080", "mail.local:8080"}:
        raise ValueError
    result = await environment.exec(command=shlex.join(["python3", "-c", READ, url]), timeout_sec=40)
    if result.return_code:
        return "Không đọc được bảng. Kiểm tra URL, phiên và phân trang bằng shell."
    return "exit=0\n" + result.stdout
