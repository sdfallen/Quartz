"""Regression tests for Fides Dilim F (30 Nov 2026):
- F1a: launch_interact.load_scenario bounds read to MAX_BYTES + 1 before parsing.
- F1b: launch_check._read_tail_bytes seeks from EOF instead of reading full log.
- F2:  SafeRotatingFileHandler applies exponential backoff and overflow cap while locked,
       and recovers rotation cleanly once the lock clears.
"""
from __future__ import annotations

import hashlib
import json
import logging
import tempfile
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

from core import launch_check, launch_interact
from logger import SafeRotatingFileHandler


class DilimFBoundsTests(unittest.TestCase):
    def test_f1a_load_scenario_bounds_read_before_rejecting_large_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            scenario = project / launch_interact.SCENARIO_NAME
            # 1 MiB file — far above MAX_BYTES
            scenario.write_bytes(b" " * (1024 * 1024))

            tracemalloc.start()
            try:
                loaded, reason = launch_interact.load_scenario(project)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()

            self.assertIsNone(loaded)
            self.assertIn("çok büyük", reason)
            # Peak allocation must stay well below 1 MiB (bounded to MAX_BYTES + 1 + small overhead).
            self.assertLess(peak, 256 * 1024, f"Expected bounded read, got peak={peak} bytes")

    def test_f1a_load_scenario_valid_file_preserves_sha256(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            raw = json.dumps({"surum": 1, "adimlar": [{"bekle": 0.1}]}).encode("utf-8")
            (project / launch_interact.SCENARIO_NAME).write_bytes(raw)
            loaded, reason = launch_interact.load_scenario(project)
            self.assertEqual(reason, "")
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["sha256"], hashlib.sha256(raw).hexdigest())

    def test_f1b_read_tail_bytes_seeks_from_eof_without_reading_whole_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "run.log"
            tail_marker = b"TAIL-END-" + (b"Z" * 3991)
            self.assertEqual(len(tail_marker), 4000)
            with log_path.open("wb") as fh:
                fh.write(b"A" * (2 * 1024 * 1024))
                fh.write(tail_marker)

            tracemalloc.start()
            try:
                got = launch_check._read_tail_bytes(log_path, 4000)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()

            self.assertEqual(got, tail_marker)
            self.assertLess(peak, 128 * 1024, f"Expected seek-from-EOF read, got peak={peak} bytes")

    def test_f1b_read_tail_bytes_handles_small_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "small.log"
            log_path.write_bytes(b"hello")
            self.assertEqual(launch_check._read_tail_bytes(log_path, 4000), b"hello")


class DilimFSafeRotatingHandlerTests(unittest.TestCase):
    def test_f2_backoff_overflow_cap_and_recovery_when_lock_clears(self):
        now = [100.0]

        def fake_clock() -> float:
            return now[0]

        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "spes.log"
            handler = SafeRotatingFileHandler(
                str(log_path),
                maxBytes=8,
                backupCount=2,
                encoding="utf-8",
                rollover_retry_base_s=0.5,
                rollover_retry_max_s=4.0,
                transient_retry_s=0.0,
                clock=fake_clock,
            )
            handler.setFormatter(logging.Formatter("%(message)s"))
            try:
                locked = [True]
                rollover_calls = [0]
                real_super_rollover = logging.handlers.RotatingFileHandler.doRollover

                def guarded_rollover(self_handler):
                    rollover_calls[0] += 1
                    if locked[0]:
                        raise PermissionError(13, "WinError 32 simulated lock")
                    return real_super_rollover(self_handler)

                def make_record(msg: str) -> logging.LogRecord:
                    return logging.LogRecord(
                        name="test",
                        level=logging.INFO,
                        pathname=__file__,
                        lineno=1,
                        msg=msg,
                        args=(),
                        exc_info=None,
                    )

                with mock.patch.object(
                    logging.handlers.RotatingFileHandler,
                    "doRollover",
                    autospec=True,
                    side_effect=guarded_rollover,
                ):
                    # 1st record (11 bytes + newline = 12 bytes) on an empty file: stdlib
                    # RotatingFileHandler never rolls over an empty file, so it writes 12 bytes.
                    handler.emit(make_record("0123456789A"))
                    self.assertEqual(rollover_calls[0], 0)
                    self.assertFalse(handler._rollover_locked)

                    # 2nd record exceeds maxBytes=8 -> triggers rollover, fails once with
                    # PermissionError, enters locked backoff (0.5s), and is dropped by overflow cap (16 B).
                    handler.emit(make_record("0123456789B"))
                    self.assertEqual(rollover_calls[0], 1)
                    self.assertTrue(handler._rollover_locked)
                    self.assertEqual(handler._rollover_failures, 1)
                    self.assertAlmostEqual(handler._next_rollover_attempt, 100.5)
                    self.assertEqual(handler.dropped_records, 1)
                    self.assertLessEqual(log_path.stat().st_size, 16)

                    # 3rd and 4th records during backoff: NO extra rollover attempts, dropped by cap!
                    now[0] = 100.1
                    handler.emit(make_record("0123456789C"))
                    now[0] = 100.2
                    handler.emit(make_record("0123456789D"))
                    self.assertEqual(rollover_calls[0], 1, "Must not retry rollover during backoff")
                    self.assertEqual(handler.dropped_records, 3)
                    self.assertLessEqual(log_path.stat().st_size, 16)

                    # Backoff elapses while STILL locked -> single retry, backoff doubles to 1.0s!
                    now[0] = 100.6
                    handler.emit(make_record("0123456789E"))
                    self.assertEqual(rollover_calls[0], 2)
                    self.assertEqual(handler._rollover_failures, 2)
                    self.assertAlmostEqual(handler._next_rollover_attempt, 101.6)
                    self.assertEqual(handler.dropped_records, 4)
                    self.assertLessEqual(log_path.stat().st_size, 16)

                    # Lock clears and backoff elapses -> rotation recovers cleanly!
                    locked[0] = False
                    now[0] = 101.7
                    handler.emit(make_record("ok!"))
                    self.assertEqual(rollover_calls[0], 3)
                    self.assertFalse(handler._rollover_locked)
                    self.assertEqual(handler._rollover_failures, 0)
                    self.assertEqual(handler.dropped_records, 0)

                backup = Path(f"{log_path}.1")
                self.assertTrue(backup.is_file(), "Rotated backup .1 must exist after lock clears")
                self.assertIn("0123456789A", backup.read_text(encoding="utf-8"))
                self.assertIn("ok!", log_path.read_text(encoding="utf-8"))
            finally:
                handler.close()


if __name__ == "__main__":
    unittest.main()
