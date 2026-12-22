import unittest
from threading import Event
from time import monotonic, sleep

from lab.catalog import catalog
from lab.runner import Runner


class LabTests(unittest.TestCase):
    def wait(self, runner):
        end = monotonic() + 30
        while runner.snapshot()["running"]:
            self.assertLess(monotonic(), end)
            sleep(.02)
        return runner.snapshot()["results"]

    def test_examples(self):
        tasks = catalog()
        self.assertEqual(len(tasks), 106)
        runner = Runner(tasks)
        names = [n for n, t in tasks.items() if t.split == "examples"]
        self.assertEqual(len(names), 6)
        runner.start(names)
        for result in self.wait(runner).values():
            self.assertEqual(result["status"], "passed", result)

    def test_invalid(self):
        runner = Runner({"x": None})
        for names in ([], ["../"], ["x", "x"], [1], "x"):
            with self.assertRaises(ValueError):
                runner.start(names)

    def test_busy_and_failure_isolation(self):
        gate = Event()

        def check(task):
            gate.wait(2)
            if not task:
                raise ValueError("bad")

        runner = Runner({"a": False, "b": True}, {"test": check})
        runner.start(["a", "b"])
        with self.assertRaises(RuntimeError):
            runner.start(["b"])
        gate.set()
        result = self.wait(runner)
        self.assertEqual(result["a"]["status"], "failed")
        self.assertEqual(result["b"]["status"], "passed")

