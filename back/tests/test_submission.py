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
                         ["batch", "run", "--batch-id", "b01", "--agent-import-path", "agent:TeamAgent", "-n", "1"])
        self.assertEqual(sub.arguments(dict(action="resume", batch="b01")), ["batch", "resume", "b01"])
        self.assertEqual(sub.arguments(dict(action="pack", batch="b01")), ["submit", "pack", "b01"])
        self.assertEqual(sub.arguments(dict(action="oracle")), ["run", "-p", "tasks/examples", "-a", "oracle"])

    def test_filtered_example(self):
        args = sub.arguments(dict(action="agent", domain="d4"))
        self.assertEqual(args[-4:], ["-n", "1", "-i", "d4.*"])
        with self.assertRaises(ValueError):
            sub.arguments(dict(action="agent", domain="*"))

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

    def test_job_detail_and_security(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sub, "KIT", Path(tmp)):
            root = Path(tmp)
            # Create 4 expected tasks across D1, D2
            for tname in ("d1.a", "d1.b", "d2.c", "d2.d"):
                tdir = root / "tasks/public" / tname
                tdir.mkdir(parents=True)
                (tdir / "task.toml").touch()

            job = root / "jobs/b99"
            job.mkdir(parents=True)
            (job / "config.json").write_text(json.dumps({
                "n_concurrent_trials": 2,
                "datasets": [{"path": str(root / "tasks/public")}],
            }))

            # 1. Completed OK with reward + trajectory
            ok_dir = job / "d1.a__111"
            (ok_dir / "agent").mkdir(parents=True)
            (ok_dir / "agent/trajectory.json").write_text(json.dumps([{"step": 1}, {"step": 2}]))
            (ok_dir / "result.json").write_text(json.dumps({
                "task_name": "btc/d1.a",
                "started_at": "2026-12-22T08:00:00Z",
                "finished_at": "2026-12-22T08:00:12.5Z",
                "verifier_result": {"rewards": {"reward": 1.0, "f": 1, "g": 1, "p": 1.0}},
                "agent_info": {"name": "vnpt-team", "model_info": {"name": "vnptai-hackathon-2026/v-swift"}},
                "exception_info": None,
            }))

            # 2. Failed with secret-like token in error message
            err_dir = job / "d1.b__222"
            err_dir.mkdir(parents=True)
            (err_dir / "result.json").write_text(json.dumps({
                "task_name": "btc/d1.b",
                "exception_info": {
                    "exception_type": "RateLimitError",
                    "exception_message": "429 Bearer sk-secret1234567890 failed",
                },
            }))

            (err_dir / "verifier").mkdir()
            (err_dir / "verifier/checks.json").write_text(json.dumps({
                "gates": [{"name": "scope", "ok": False}],
                "checks": [{"name": "output", "score": 0.5, "required": True}]
            }))
            # 3. Running (directory exists, no result.json)
            (job / "d2.c__333").mkdir(parents=True)

            # 4. d2.d has no dir -> pending

            # Security: invalid / traversal names rejected
            for bad in ("../etc", "a/b", "", "-bad"):
                self.assertEqual(sub.job_detail(bad)[1], 400)
            self.assertEqual(sub.job_detail("nonexistent")[1], 404)

            detail, status = sub.job_detail("b99")
            self.assertEqual(status, 200)
            self.assertEqual(detail["counts"], {"total": 4, "ok": 1, "error": 1, "running": 1, "pending": 1})
            self.assertEqual(detail["avg_reward"], 1.0)
            self.assertEqual(detail["exceptions"], {"RateLimitError": 1})
            self.assertEqual(detail["groups"]["D1"]["ok"], 1)
            self.assertEqual(detail["groups"]["D1"]["error"], 1)
            self.assertEqual(detail["groups"]["D2"]["running"], 1)
            self.assertEqual(detail["groups"]["D2"]["pending"], 1)

            by_task = {t["task"]: t for t in detail["trials"]}
            self.assertEqual(by_task["d1.b"]["failed_checks"], ["output"])
            self.assertEqual(by_task["d1.b"]["failed_gates"], ["scope"])
            self.assertEqual(by_task["d1.a"]["steps"], 2)
            self.assertEqual(by_task["d1.a"]["duration_s"], 12.5)
            self.assertEqual(by_task["d1.a"]["model"], "v-swift")
            self.assertNotIn("sk-secret1234567890", by_task["d1.b"]["error_message"])
            self.assertIn("[REDACTED]", by_task["d1.b"]["error_message"])
            self.assertEqual(by_task["d2.c"]["status"], "running")
            self.assertEqual(by_task["d2.d"]["status"], "pending")

            snap = sub.snapshot()
            self.assertEqual(len(snap["job_summaries"]), 1)
            self.assertEqual(snap["job_summaries"][0]["name"], "b99")

    def test_stop_when_idle_and_active(self):
        with patch.object(sub, "_stop_wsl_batch", return_value=False):
            self.assertEqual(sub.stop()[1], 409)
        with patch.object(sub, "_stop_wsl_batch", return_value=True):
            data, status = sub.stop({"batch": "b01"})
            self.assertEqual(status, 202)
        with patch.dict(sub.state, {"active": True, "stopping": False, "batch": "b01", "lines": []}):
            data, status = sub.stop()
            self.assertEqual(status, 202)
            self.assertTrue(data["stopping"])
            self.assertTrue(any("dừng" in line.lower() for line in data["lines"]))
