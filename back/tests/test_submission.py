import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from lab import submission as sub


class SubmissionTests(unittest.TestCase):
    def test_arguments(self):
        self.assertEqual(sub.arguments(dict(action="run", batch="b01")),
                         ["batch", "run", "--batch-id", "b01", "--agent-import-path", "agent:TeamAgent", "-n", "2"])
        self.assertEqual(sub.arguments(dict(action="resume", batch="b01")), ["batch", "resume", "b01"])
        self.assertEqual(sub.arguments(dict(action="pack", batch="b01")), ["submit", "pack", "b01"])
        self.assertEqual(sub.arguments(dict(action="oracle")), ["run", "-p", "tasks/examples", "-a", "oracle"])

    def test_invalid(self):
        for batch in ("../escape", "-bad", "a"*41, "a;echo", ""):
            self.assertEqual(sub.start(dict(action="run", batch=batch))[1], 400)
        self.assertEqual(sub.start(dict(action="run", batch="b", parallel=0))[1], 400)
        self.assertEqual(sub.start(dict(action="other", batch="b"))[1], 400)

    def test_existing_job(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sub, "KIT", Path(tmp)):
            job = Path(tmp) / "jobs/b01"
            job.mkdir(parents=True)
            (job / "config.json").write_text("{}")
            (Path(tmp) / "batch_b01.zip").touch()
            self.assertEqual(sub.start(dict(action="run", batch="b01"))[1], 409)
            self.assertEqual(sub.start(dict(action="pack", batch="b01"))[1], 409)
            self.assertIn("b01", sub.snapshot()["jobs"])

    @patch("builtins.print")
    def test_official_pack_in_temporary_kit(self, _):
        from track2.cli import main
        import os
        cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root / "jobs/test"
            trial = job / "sample__1"
            (trial / "agent").mkdir(parents=True)
            task = root / "tasks/public/sample"
            task.mkdir(parents=True)
            (task / "task.toml").touch()
            (root / "track2.json").write_text("{}")
            (root / "RELEASE").write_text("fixture")
            (job / "config.json").write_text("{}")
            (job / "result.json").write_text('{"id":"j"}')
            (trial / "config.json").write_text('{"job_id":"j"}')
            (trial / "result.json").write_text('{"task_name":"sample"}')
            (trial / "agent/trajectory.json").write_text("[]")
            try:
                os.chdir(root)
                self.assertEqual(main(sub.arguments(dict(action="pack", batch="test"))), 0)
            finally:
                os.chdir(cwd)
            with ZipFile(root / "batch_test.zip") as archive:
                manifest = json.loads(archive.read("manifest.json"))
                self.assertIn("job/sample__1/agent/trajectory.json", manifest["files"])


