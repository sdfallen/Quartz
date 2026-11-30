"""Dilim D regression tests (30 Nov 2026): parallel resume ownership, close() liveness receipt, crash limit pause."""
from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import core.long_job as long_job
from core.agent_chat import AgentChatService
from core.long_job import JobError, JobLedger, MAX_CRASHES


def _make_ledger(jobs_root: Path, project: Path, cid: str, *, status: str = "paused", m1_status: str = "pending", crashes: int = 0) -> JobLedger:
    ledger = JobLedger.create({
        "goal": "Dilim D testi",
        "kind": "data",
        "conversation_id": cid,
        "project_path": str(project),
        "hours": 1.0,
        "auto_resume": False,
        "milestones": [{"title": "Adım 1", "acceptance": "tamam"}],
    }, root=jobs_root)
    with ledger._lock:
        ledger.data["status"] = status
        ledger.data["milestones"][0]["status"] = m1_status
        ledger.data["milestones"][0]["crashes"] = crashes
        ledger.save()
    return ledger


class LongJobLifecycleSafetyTests(unittest.TestCase):
    def test_d1_parallel_resume_starts_exactly_once_and_refuses_when_closing(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            project = base / "proj"; project.mkdir()
            jobs_root = base / "jobs"; jobs_root.mkdir()
            chat = AgentChatService(MagicMock(), base / "chats.json")
            self.addCleanup(chat._diagnostics.close)
            cid = chat.store.create("D1", space="work")["id"]
            ledger = _make_ledger(jobs_root, project, cid, status="paused")
            job_id = ledger.data["id"]

            starts = 0
            starts_lock = threading.Lock()
            hold = threading.Event()
            barrier = threading.Barrier(2)

            orig_make = chat._make_job

            def counting_make(l):
                job = orig_make(l)
                def fake_start():
                    nonlocal starts
                    with starts_lock:
                        starts += 1
                    job.thread = threading.Thread(target=hold.wait, args=(5.0,), daemon=True)
                    job.thread.start()
                job.start = fake_start
                return job

            chat._make_job = counting_make
            errors = []

            def worker():
                try:
                    barrier.wait(timeout=5)
                    chat.job_control(job_id, "resume")
                except Exception as exc:
                    errors.append(exc)

            with patch.object(long_job, "jobs_root", return_value=jobs_root):
                t1 = threading.Thread(target=worker)
                t2 = threading.Thread(target=worker)
                t1.start(); t2.start()
                t1.join(5); t2.join(5)
                hold.set()
                for j in chat._jobs().values():
                    if j.thread:
                        j.thread.join(5)
                self.assertEqual(errors, [])
                self.assertEqual(starts, 1)
                self.assertEqual(len(chat._jobs()), 1)

                # Once closing, resuming a disk job is refused
                chat._closed = True
                with self.assertRaises(JobError):
                    chat.job_control(job_id, "resume")

    def test_d2_close_receipt_is_pending_while_long_job_thread_is_alive(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            project = base / "proj"; project.mkdir()
            jobs_root = base / "jobs"; jobs_root.mkdir()
            chat = AgentChatService(MagicMock(), base / "chats.json")
            cid = chat.store.create("D2", space="work")["id"]
            ledger = _make_ledger(jobs_root, project, cid, status="running")
            job_id = ledger.data["id"]

            started = threading.Event()
            release = threading.Event()
            job = chat._make_job(ledger)
            job.run_milestone = lambda *_a, **_kw: (started.set(), release.wait(5.0), {"status": "completed"})[2]
            job.accept = lambda *_a, **_kw: {"ok": True, "by": "codex"}
            job.launch = None
            chat._jobs()[job_id] = job
            job.start()
            self.assertTrue(started.wait(5.0))

            try:
                receipt = chat.close(job_join_timeout=0.15)
                self.assertEqual(receipt["status"], "pending")
                self.assertEqual(receipt["components"]["long_jobs"]["status"], "pending")
                self.assertIn(job_id, receipt["components"]["long_jobs"]["alive_jobs"])
            finally:
                release.set()
                if job.thread:
                    job.thread.join(timeout=5.0)
            self.assertFalse(job.thread.is_alive())

    def test_d3_crash_limit_pauses_instead_of_starting_and_second_explicit_resume_starts(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            project = base / "proj"; project.mkdir()
            jobs_root = base / "jobs"; jobs_root.mkdir()
            chat = AgentChatService(MagicMock(), base / "chats.json")
            self.addCleanup(chat._diagnostics.close)
            cid = chat.store.create("D3", space="work")["id"]
            ledger = _make_ledger(jobs_root, project, cid, status="running", m1_status="running", crashes=MAX_CRASHES - 1)
            job_id = ledger.data["id"]

            starts = 0
            orig_make = chat._make_job

            def counting_make(l):
                job = orig_make(l)
                def fake_start():
                    nonlocal starts
                    starts += 1
                    l.data["status"] = "running"
                job.start = fake_start
                return job

            chat._make_job = counting_make

            with patch.object(long_job, "jobs_root", return_value=jobs_root):
                first = chat.job_control(job_id, "resume")
                self.assertTrue(first.get("crash_paused"))
                self.assertEqual(first["status"], "paused")
                self.assertEqual(starts, 0)  # paused at crash limit, NOT auto-started!

                # Explicit second user resume now starts cleanly
                second = chat.job_control(job_id, "resume")
                self.assertEqual(second["status"], "running")
                self.assertEqual(starts, 1)


if __name__ == "__main__":
    unittest.main()
