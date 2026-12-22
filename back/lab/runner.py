from copy import deepcopy
from threading import Lock, Thread
from time import perf_counter

from .catalog import CHECKS


class Runner:
    def __init__(self, tasks, checks=None):
        self.tasks = tasks
        self.checks = checks or CHECKS
        self.lock = Lock()
        self.running = False
        self.results = {}

    def snapshot(self):
        with self.lock:
            return dict(running=self.running, results=deepcopy(self.results))

    def start(self, names):
        if (not isinstance(names, list) or not names
                or any(not isinstance(n, str) or n not in self.tasks for n in names)
                or len(set(names)) != len(names)):
            raise ValueError("Danh sách không hợp lệ")
        with self.lock:
            if self.running:
                raise RuntimeError("Đang kiểm tra")
            self.running = True
            self.results = {n: dict(status="queued", steps=[]) for n in names}
        Thread(target=self._run, args=(names,), daemon=True).start()

    def _run(self, names):
        try:
            for name in names:
                begin = perf_counter()
                with self.lock:
                    result = self.results[name]
                    result["status"] = "running"
                success = True
                for title, check in self.checks.items():
                    error = ""
                    try:
                        check(self.tasks[name])
                    except Exception as exc:
                        error = str(exc) or type(exc).__name__
                        success = False
                    with self.lock:
                        result["steps"].append(dict(title=title, error=error))
                with self.lock:
                    result.update(status="passed" if success else "failed",
                                  ms=round((perf_counter() - begin) * 1000))
        finally:
            with self.lock:
                self.running = False

