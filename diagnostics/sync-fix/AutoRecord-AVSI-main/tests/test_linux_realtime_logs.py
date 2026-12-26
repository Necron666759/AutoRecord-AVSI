import os
import queue
import subprocess
import sys
import threading
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LINUX_GUI_SCRIPTS = (
    ROOT / "recorder_gui.py",
    ROOT / "AppDir/usr/bin/recorder_gui.py",
)


class LinuxRealtimeLogTests(unittest.TestCase):
    def test_linux_gui_starts_worker_with_unbuffered_python_output(self):
        for path in LINUX_GUI_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                source = path.read_text(encoding="utf-8")
                self.assertIn('_WORKER_ENV = {**os.environ, "PYTHONUNBUFFERED": "1"}', source)
                self.assertIn('text=True, bufsize=1, env={**_WORKER_ENV, "AVSI_LANGUAGE": self.lang_var.get()},', source)

    def test_unbuffered_worker_emits_stdout_before_exit(self):
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        code = (
            "import time; "
            "print('AVSI_LOG_STREAM_PROBE', flush=False); "
            "time.sleep(2.0)"
        )
        proc = subprocess.Popen(
            [sys.executable, "-c", code],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=env,
        )
        lines = queue.Queue()

        def read_first_line():
            assert proc.stdout is not None
            lines.put(proc.stdout.readline())

        reader = threading.Thread(target=read_first_line, daemon=True)
        reader.start()
        try:
            line = lines.get(timeout=1.0)
            self.assertEqual(line.strip(), "AVSI_LOG_STREAM_PROBE")
            self.assertIsNone(proc.poll(), "worker exited before the live-output assertion")
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)
            if proc.stdout is not None:
                proc.stdout.close()


if __name__ == "__main__":
    unittest.main()
