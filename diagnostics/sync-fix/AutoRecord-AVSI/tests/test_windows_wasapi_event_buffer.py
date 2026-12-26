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
    def test_original_quality_priority_is_preserved(self):
        attempts = wal.build_attempts()
        expected = [
            (96000, 32, True, True, True),
            (96000, 32, True, False, True),
            (96000, 32, False, True, True),
            (96000, 24, True, True, False),
            (48000, 32, True, True, True),
            (48000, 32, False, True, True),
        ]
        actual = [
            (a.fmt.rate, a.fmt.bits, a.event_driven, a.autoconvert, a.fmt.is_float)
            for a in attempts[:len(expected)]
        ]
        self.assertEqual(actual, expected)

    def test_expanded_matrix_contains_48khz_pcm24_in_both_capture_modes(self):
        attempts = wal.build_attempts()
        pcm24_48 = [a for a in attempts if a.fmt.rate == 48000 and a.fmt.bits == 24]
        self.assertEqual(len(pcm24_48), 4)
        self.assertEqual(
            {(a.event_driven, a.autoconvert) for a in pcm24_48},
            {(True, True), (True, False), (False, True), (False, False)},
        )

    def test_matrix_covers_float32_and_pcm24_before_pcm16(self):
        attempts = wal.build_attempts()
        first_pcm16 = next(i for i, a in enumerate(attempts) if a.fmt.bits == 16)
        self.assertTrue(all(a.fmt.bits in (24, 32) for a in attempts[:first_pcm16]))
        self.assertTrue(any(a.fmt.rate == 96000 and a.fmt.bits == 24 for a in attempts))
        self.assertTrue(any(a.fmt.rate == 48000 and a.fmt.bits == 24 for a in attempts))
        self.assertTrue(any(a.fmt.rate == 44100 and a.fmt.bits == 24 for a in attempts))

    def test_expanded_matrix_is_exactly_36_format_mode_combinations(self):
        attempts = wal.build_attempts()
        expected = {
            (rate, bits, is_float, event_driven, autoconvert)
            for rate in (96000, 48000, 44100)
            for bits, is_float in ((32, True), (24, False), (16, False))
            for event_driven in (True, False)
            for autoconvert in (True, False)
        }
        actual = {
            (a.fmt.rate, a.fmt.bits, a.fmt.is_float, a.event_driven, a.autoconvert)
            for a in attempts
        }
        self.assertEqual(len(attempts), 36)
        self.assertEqual(actual, expected)

    def test_expanded_matrix_has_no_duplicate_attempts(self):
        attempts = wal.build_attempts()
        self.assertEqual(len(attempts), len(set(attempts)))

    def test_polling_fallbacks_cover_each_high_quality_format(self):
        attempts = wal.build_attempts()
        polling = [a for a in attempts if not a.event_driven]
        formats = {(a.fmt.rate, a.fmt.bits, a.fmt.is_float) for a in polling}
        self.assertTrue({(96000, 32, True), (96000, 24, False),
                         (48000, 32, True), (48000, 24, False),
                         (44100, 32, True), (44100, 24, False)}.issubset(formats))
        self.assertTrue(all(a.buffer_hns == 200 * 10_000 for a in polling))
        self.assertTrue(all(not a.src_default_quality for a in polling
                            if a.fmt.bits == 16 and a.autoconvert))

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
