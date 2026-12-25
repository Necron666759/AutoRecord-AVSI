import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WIN_PORT = str(ROOT / "WinPort")
if WIN_PORT not in sys.path:
    sys.path.insert(0, WIN_PORT)

import win_audio_loopback as wal


class WasapiEventBufferTests(unittest.TestCase):
    def test_event_driven_shared_streams_use_zero_buffer_duration(self):
        attempts = wal.build_attempts()
        event_attempts = [attempt for attempt in attempts if attempt.event_driven]
        self.assertTrue(event_attempts)
        for attempt in event_attempts:
            with self.subTest(format=attempt.fmt.label(), autoconvert=attempt.autoconvert):
                self.assertEqual(attempt.buffer_hns, 0)
                self.assertTrue(attempt.flags() & wal.AUDCLNT_STREAMFLAGS_EVENTCALLBACK)

    def test_polling_streams_keep_explicit_buffer_duration(self):
        attempts = wal.build_attempts()
        polling_attempts = [attempt for attempt in attempts if not attempt.event_driven]
        self.assertTrue(polling_attempts)
        for attempt in polling_attempts:
            with self.subTest(format=attempt.fmt.label(), autoconvert=attempt.autoconvert):
                self.assertGreater(attempt.buffer_hns, 0)
                self.assertFalse(attempt.flags() & wal.AUDCLNT_STREAMFLAGS_EVENTCALLBACK)

    def test_event_driven_attempt_is_tried_before_polling_fallback(self):
        attempts = wal.build_attempts()
        self.assertTrue(attempts[0].event_driven)
        self.assertEqual(attempts[0].buffer_hns, 0)
        first_polling = next(i for i, attempt in enumerate(attempts) if not attempt.event_driven)
        self.assertGreater(first_polling, 0)


if __name__ == "__main__":
    unittest.main()
