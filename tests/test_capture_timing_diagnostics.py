import contextlib
import importlib.util
import io
import json
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class VideoFirstFrameProgressTests(unittest.TestCase):
    def test_linux_ffmpeg_progress_records_first_encoded_frame(self):
        module = load_module("avsi_screen_capture_linux_test", ROOT / "screen_capture.py")
        fake = SimpleNamespace(stdout=io.BytesIO(
            b"frame=0\nout_time_us=0\nprogress=continue\n"
            b"frame=1\nout_time_us=50000\nprogress=continue\n"
        ))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            module._watch_ffmpeg_first_frame(fake, "x11grab")
        records = [line for line in output.getvalue().splitlines()
                   if line.startswith("[AVSI_CAPTURE_TIMING] ")]
        self.assertEqual(len(records), 1)
        event = json.loads(records[0].split(" ", 1)[1])
        self.assertEqual(event["event"], "video_first_encoded_frame")
        self.assertEqual(event["backend"], "x11grab")
        self.assertEqual(event["frame"], 1)
        self.assertGreater(event["monotonic_ns"], 0)

    def test_windows_ffmpeg_progress_records_first_encoded_frame(self):
        module = load_module("avsi_screen_capture_windows_test", ROOT / "WinPort" / "screen_capture.py")
        fake = SimpleNamespace(stdout=io.BytesIO(
            b"frame=1\nout_time_us=33333\nprogress=continue\n"
        ))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            module._watch_ffmpeg_first_frame(fake, "gdigrab")
        records = [line for line in output.getvalue().splitlines()
                   if line.startswith("[AVSI_CAPTURE_TIMING] ")]
        self.assertEqual(len(records), 1)
        event = json.loads(records[0].split(" ", 1)[1])
        self.assertEqual(event["event"], "video_first_encoded_frame")
        self.assertEqual(event["backend"], "gdigrab")

    def test_progress_without_a_video_frame_does_not_emit_false_event(self):
        module = load_module("avsi_screen_capture_linux_empty_test", ROOT / "screen_capture.py")
        fake = SimpleNamespace(stdout=io.BytesIO(
            b"frame=0\nout_time_us=0\nprogress=continue\n"
        ))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            module._watch_ffmpeg_first_frame(fake, "x11grab")
        self.assertNotIn("video_first_encoded_frame", output.getvalue())


    def test_wayland_logs_process_start_without_claiming_first_frame(self):
        module = load_module("avsi_screen_capture_linux_wayland_test", ROOT / "screen_capture.py")
        module.detect_session_type = lambda _override=None: "wayland"
        module.wayland_recorder_available = lambda: True
        module.video_codec_args = lambda _container_id: []
        output = io.StringIO()
        with patch.object(module.subprocess, "Popen", return_value=SimpleNamespace(pid=123)):
            with contextlib.redirect_stdout(output):
                proc = module.start_video_capture(
                    "ffmpeg", "mkv",
                    {"capture_x": 0, "capture_y": 0, "capture_width": 640, "capture_height": 360},
                    30, Path("diagnostic-video.mkv"), "wayland",
                )
        self.assertEqual(proc.pid, 123)
        records = [line for line in output.getvalue().splitlines()
                   if line.startswith("[AVSI_CAPTURE_TIMING] ")]
        self.assertEqual(len(records), 1)
        event = json.loads(records[0].split(" ", 1)[1])
        self.assertEqual(event["event"], "video_capture_process_started")
        self.assertEqual(event["backend"], "wf-recorder")
        self.assertFalse(event["first_frame_timestamp_available"])


if __name__ == "__main__":
    unittest.main()
