"""Unit tests for vmg.startup_profile.  Stdlib only, no Qt, no display."""

import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from vmg import log_buffer, startup_profile
import logging


class TestStartupProfile(unittest.TestCase):
    def setUp(self):
        startup_profile.reset_for_tests()
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for key in list(os.environ):
            if key.startswith("PIXELSPY_"):
                del os.environ[key]

    def tearDown(self):
        self.env.stop()
        startup_profile.reset_for_tests()

    def test_disabled_by_default(self):
        self.assertFalse(startup_profile.enabled())
        startup_profile.mark("should_not_record")
        result = startup_profile.report()
        self.assertEqual(result["waypoints"], [])

    def test_offsets_from_external_t0(self):
        t0_ms = time.time() * 1000.0 - 250.0
        os.environ["PIXELSPY_STARTUP_PROFILE"] = "1"
        os.environ["PIXELSPY_T0_EPOCH_MS"] = str(t0_ms)
        startup_profile.mark("python_entry")
        startup_profile.mark("window_shown")
        result = startup_profile.report()
        self.assertEqual(result["t0_source"], "launcher environment")
        names = [w["name"] for w in result["waypoints"]]
        self.assertEqual(names, ["python_entry", "window_shown"])
        # First mark is ~250 ms after the external t0.
        self.assertGreater(result["waypoints"][0]["offset_ms"], 200.0)
        self.assertLess(result["waypoints"][0]["offset_ms"], 5000.0)
        self.assertGreaterEqual(result["waypoints"][1]["delta_ms"], 0.0)

    def test_no_external_t0_uses_first_mark_and_says_so(self):
        os.environ["PIXELSPY_STARTUP_PROFILE"] = "1"
        startup_profile.mark("python_entry")
        result = startup_profile.report()
        self.assertIn("no external t0", result["t0_source"])
        self.assertEqual(result["waypoints"][0]["offset_ms"], 0.0)

    def test_mark_once(self):
        os.environ["PIXELSPY_STARTUP_PROFILE"] = "1"
        startup_profile.mark_once("first_paint_gl")
        startup_profile.mark_once("first_paint_gl")
        result = startup_profile.report()
        self.assertEqual(len(result["waypoints"]), 1)

    def test_t0_file_fresh_and_stale(self):
        os.environ["PIXELSPY_STARTUP_PROFILE"] = "1"
        with tempfile.TemporaryDirectory() as tmp:
            t0_path = os.path.join(tmp, "t0.txt")
            t0_ms = time.time() * 1000.0 - 100.0
            with open(t0_path, "w", encoding="utf-8") as fh:
                fh.write(str(t0_ms))
            os.environ["PIXELSPY_T0_FILE"] = t0_path
            startup_profile.mark("python_entry")
            result = startup_profile.report()
            self.assertEqual(result["t0_source"], "t0 file")

            # A stale t0 file from a previous run must be ignored.
            startup_profile.reset_for_tests()
            old = time.time() - 3600.0
            os.utime(t0_path, (old, old))
            startup_profile.mark("python_entry")
            result = startup_profile.report()
            self.assertIn("no external t0", result["t0_source"])

    def test_json_output(self):
        os.environ["PIXELSPY_STARTUP_PROFILE"] = "1"
        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, "profile.json")
            os.environ["PIXELSPY_PROFILE_OUT"] = out_path
            startup_profile.mark("python_entry")
            startup_profile.report()
            with open(out_path, encoding="utf-8") as fh:
                data = json.load(fh)
            self.assertEqual(data["waypoints"][0]["name"], "python_entry")

    def test_report_only_once(self):
        os.environ["PIXELSPY_STARTUP_PROFILE"] = "1"
        startup_profile.mark("python_entry")
        self.assertTrue(startup_profile.report())
        self.assertEqual(startup_profile.report(), {})


class TestLogBuffer(unittest.TestCase):
    def test_early_debug_reaches_late_handler(self):
        buffer = log_buffer.install()
        try:
            logging.getLogger("test.early").debug("launch debug")
            logging.getLogger("test.early").info("launch info")
            received = []

            class Collector(logging.Handler):
                def emit(self, record):
                    received.append(record.getMessage())

            count = log_buffer.drain_into(Collector())
            self.assertGreaterEqual(count, 2)
            self.assertIn("launch debug", received)
            self.assertIn("launch info", received)
            # Buffer removed itself; second drain is a no-op.
            self.assertEqual(log_buffer.drain_into(Collector()), 0)
        finally:
            if log_buffer._buffer_handler is not None:
                log_buffer.drain_into(logging.NullHandler())


class TestEnableFromCommandLine(unittest.TestCase):
    def setUp(self):
        startup_profile.reset_for_tests()
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for key in list(os.environ):
            if key.startswith("PIXELSPY_"):
                del os.environ[key]

    def tearDown(self):
        self.env.stop()
        startup_profile.reset_for_tests()

    def test_flag_consumed_and_enables(self):
        argv = ["pixelspy.py", "--startup-profile", "image.jpg"]
        self.assertTrue(startup_profile.enable_from_command_line(argv))
        self.assertEqual(argv, ["pixelspy.py", "image.jpg"])
        self.assertTrue(startup_profile.enabled())

    def test_harness_env_auto_enables(self):
        os.environ["PIXELSPY_T0_EPOCH_MS"] = "123"
        self.assertTrue(startup_profile.enabled())


if __name__ == "__main__":
    unittest.main()
