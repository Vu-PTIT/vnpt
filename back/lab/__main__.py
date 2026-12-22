import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mimetypes import guess_type
from urllib.parse import urlsplit

from .catalog import ROOT, catalog
from .runner import Runner
from .api import invoke
from . import submission
from .tasks import adapter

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
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/api/submission':
            return self.send(submission.snapshot())
        if path == '/api/tasks':
            return self.send([dict(t.describe(), sample=bool(adapter(t))) for t in tasks.values()])
        if path == "/api/run":
            return self.send(runner.snapshot())
        file = (DIST / (path.lstrip("/") or "index.html")).resolve()
        if file.is_relative_to(DIST) and file.is_file():
            return self.send(file.read_bytes(), mime=guess_type(file)[0] or "application/octet-stream")
        self.send_error(404)

    def do_POST(self):
        if self.path not in ("/api/run", "/api/vnpt", "/api/submission"):
            return self.send_error(404)
        if self.headers.get("Content-Type") != "application/json" or self.headers.get("Host") != "127.0.0.1:8765":
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 16384:
                raise ValueError
            payload = json.loads(self.rfile.read(size))
            if self.path in ("/api/vnpt", "/api/submission"):
                if self.headers.get("Origin") not in (None, "http://127.0.0.1:8765",
                                                       "http://localhost:5173", "http://127.0.0.1:5173"):
                    return self.send_error(403)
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
    with ThreadingHTTPServer(("127.0.0.1", 8765), Handler) as server:
        print("Track 2 Lab  http://127.0.0.1:8765", flush=True)
        server.serve_forever()



