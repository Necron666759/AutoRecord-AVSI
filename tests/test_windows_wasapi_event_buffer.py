import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WIN_PORT = str(ROOT / "WinPort")
if WIN_PORT not in sys.path:
    sys.path.insert(0, WIN_PORT)

import win_audio_loopback as wal


class AdaptiveEventWaitTests(unittest.TestCase):
    def test_event_wait_switches_to_polling_after_packet_starvation(self):
        now = [0.0]
        waits = []
        sleeps = []
        fallbacks = []
        waiter = wal.AdaptiveEventWait(
            object(),
            wait_for_event=lambda handle, timeout_ms: waits.append(timeout_ms) or wal.WAIT_TIMEOUT,
            get_last_error=lambda: 5,
            on_fallback=fallbacks.append,
            clock=lambda: now[0],
            sleep=sleeps.append,
            starvation_timeout=1.5,
            poll_interval=0.005,
        )

        waiter(0.1)
        self.assertEqual(len(waits), 1)
        self.assertFalse(waiter.polling)
        self.assertEqual(fallbacks, [])

        now[0] = 1.6
        waiter(0.1)
        self.assertTrue(waiter.polling)
        self.assertEqual(len(fallbacks), 1)
        self.assertIn("1.5s", fallbacks[0])
        self.assertEqual(sleeps, [0.005])

        waiter(0.1)
        self.assertEqual(len(waits), 1)
        self.assertEqual(sleeps, [0.005, 0.005])

    def test_packet_resets_starvation_deadline(self):
        now = [0.0]
        fallbacks = []
        waiter = wal.AdaptiveEventWait(
            object(),
            wait_for_event=lambda handle, timeout_ms: wal.WAIT_TIMEOUT,
            get_last_error=lambda: 5,
            on_fallback=fallbacks.append,
            clock=lambda: now[0],
            sleep=lambda _seconds: None,
            starvation_timeout=1.5,
        )
        now[0] = 1.0
        waiter.note_packet()
        now[0] = 2.0
        waiter(0.1)
        self.assertFalse(waiter.polling)
        self.assertEqual(fallbacks, [])

    def test_failed_event_wait_switches_to_polling(self):
        fallbacks = []
        waiter = wal.AdaptiveEventWait(
            object(),
            wait_for_event=lambda handle, timeout_ms: wal.WAIT_FAILED,
            get_last_error=lambda: 6,
            on_fallback=fallbacks.append,
            clock=lambda: 0.0,
            sleep=lambda _seconds: None,
        )
        waiter(0.1)
        self.assertTrue(waiter.polling)
        self.assertIn("0x00000006", fallbacks[0])


class WasapiEventBufferTests(unittest.TestCase):
    def test_microsoft_reference_process_loopback_format_is_tried_first(self):
        attempts = wal.build_attempts()
        first = attempts[0]
        self.assertEqual(first.fmt.rate, 44100)
        self.assertEqual(first.fmt.bits, 16)
        self.assertFalse(first.fmt.is_float)
        self.assertTrue(first.event_driven)
        self.assertTrue(first.autoconvert)
        self.assertFalse(first.src_default_quality)
        self.assertTrue(first.flags() & wal.AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM)
        self.assertFalse(first.flags() & wal.AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY)

    def test_polling_fallback_includes_microsoft_reference_format(self):
        attempts = wal.build_attempts()
        reference = next(
            attempt for attempt in attempts
            if attempt.fmt.rate == 44100 and attempt.fmt.bits == 16
            and attempt.autoconvert and not attempt.event_driven
        )
        self.assertEqual(reference.buffer_hns, 200 * 10_000)
        self.assertFalse(reference.src_default_quality)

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
