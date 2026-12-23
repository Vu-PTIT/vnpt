import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mimetypes import guess_type
from urllib.parse import parse_qs, urlsplit

from .catalog import ROOT, catalog
from .runner import Runner
from .api import invoke
from . import submission
from .tasks import adapter

PORT = int(os.environ.get("LAB_PORT", "8765"))
DIST = ROOT / "fontend/dist"
tasks = catalog()
runner = Runner(tasks)


class Handler(BaseHTTPRequestHandler):
    def send(self, content, status=200, mime="application/json"):
        if not isinstance(content, bytes):
            content = json.dumps(content, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        parsed = urlsplit(self.path)
        path = parsed.path
        if path == '/api/submission':
            return self.send(submission.snapshot())
        if path == '/api/submission/job':
            name = (parse_qs(parsed.query).get("name") or [""])[0]
            return self.send(*submission.job_detail(name))
        if path == '/api/tasks':
            return self.send([dict(t.describe(), sample=bool(adapter(t))) for t in tasks.values()])
        if path == "/api/run":
            return self.send(runner.snapshot())
        file = (DIST / (path.lstrip("/") or "index.html")).resolve()
        if file.is_relative_to(DIST) and file.is_file():
            return self.send(file.read_bytes(), mime=guess_type(file)[0] or "application/octet-stream")
        self.send_error(404)

    def do_POST(self):
        if self.path not in ("/api/run", "/api/vnpt", "/api/submission", "/api/submission/stop"):
            return self.send_error(404)
        if self.headers.get("Content-Type") != "application/json" or self.headers.get("Host") != f"127.0.0.1:{PORT}":
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 16384:
                raise ValueError
            payload = json.loads(self.rfile.read(size))
            if self.path in ("/api/vnpt", "/api/submission", "/api/submission/stop"):
                if self.headers.get("Origin") not in (None, f"http://127.0.0.1:{PORT}",
                                                       "http://localhost:5173", "http://127.0.0.1:5173"):
                    return self.send_error(403)
                if self.path == '/api/submission/stop':
                    return self.send(*submission.stop(payload))
                if self.path == '/api/submission':
                    return self.send(*submission.start(payload))
                return self.send(*invoke(payload, tasks))
            runner.start(payload)
        except ValueError:
            return self.send({"error": "Danh sách tác vụ không hợp lệ"}, 400)
        except RuntimeError:
            return self.send({"error": "Đã có lượt đang chạy"}, 409)
        self.send(runner.snapshot(), 202)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", PORT), Handler) as server:
        print(f"Track 2 Lab  http://127.0.0.1:{PORT}", flush=True)
        server.serve_forever()



