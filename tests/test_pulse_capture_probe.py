import unittest

from pulse_capture_probe import (
    FRAME_SIZE,
    PA_SAMPLE_S24LE,
    SAMPLE_RATE,
    build_timing_record,
)


class PulseCaptureProbeTests(unittest.TestCase):
    def test_probe_format_matches_the_recorder_pcm_contract(self):
        self.assertEqual((SAMPLE_RATE, FRAME_SIZE), (96000, 6))
        self.assertEqual(PA_SAMPLE_S24LE, 9)

    def test_timing_record_tracks_block_frames_and_clock_brackets(self):
        record = build_timing_record(
            sequence=3,
            first_frame=28800,
            frame_count=9600,
            read_started_ns=1_000_000,
            read_completed_ns=2_000_000,
            latency_started_ns=2_100_000,
            latency_completed_ns=2_200_000,
            latency_usec=43000,
        )
        self.assertEqual(record["first_frame"], 28800)
        self.assertEqual(record["frame_count"], 9600)
        self.assertEqual(record["read_duration_ns"], 1_000_000)
        self.assertEqual(record["pulse_latency_usec"], 43000)
        self.assertEqual(record["block_audio_duration_ns"], 100_000_000)
        self.assertFalse(record["sample_timestamp_inferred"])

    def test_timing_record_reports_read_cadence_and_wall_audio_delta(self):
        record = build_timing_record(
            sequence=1,
            first_frame=9600,
            frame_count=9600,
            read_started_ns=120_000_000,
            read_completed_ns=220_000_000,
            latency_started_ns=220_100_000,
            latency_completed_ns=220_200_000,
            latency_usec=1750000,
            capture_started_ns=0,
            previous_read_started_ns=10_000_000,
            previous_read_completed_ns=110_000_000,
            wav_write_started_ns=220_300_000,
            wav_write_completed_ns=221_000_000,
        )
        self.assertEqual(record["read_start_interval_ns"], 110_000_000)
        self.assertEqual(record["read_start_interval_minus_audio_ns"], 10_000_000)
        self.assertEqual(record["between_read_gap_ns"], 10_000_000)
        self.assertEqual(record["capture_wall_elapsed_ns"], 220_000_000)
        self.assertEqual(record["captured_audio_elapsed_ns"], 200_000_000)
        self.assertEqual(record["wall_elapsed_minus_audio_elapsed_ns"], 20_000_000)
        self.assertEqual(record["wav_write_duration_ns"], 700_000)

    def test_timing_record_rejects_inconsistent_clock_brackets(self):
        with self.assertRaises(ValueError):
            build_timing_record(0, 0, 9600, 20, 10, 30, 40, 1000)

    def test_timing_record_rejects_invalid_frame_ranges_and_latency(self):
        for args in (
            (0, -1, 9600, 1, 2, 3, 4, 5),
            (0, 0, 0, 1, 2, 3, 4, 5),
            (0, 0, 9600, 1, 2, 3, 4, -1),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                build_timing_record(*args)

    def test_timing_record_rejects_invalid_optional_timing(self):
        with self.assertRaises(ValueError):
            build_timing_record(
                0, 0, 9600, 100, 200, 210, 220, 1000,
                capture_started_ns=101,
            )
        with self.assertRaises(ValueError):
            build_timing_record(
                1, 9600, 9600, 100, 200, 210, 220, 1000,
                previous_read_started_ns=101,
            )
        with self.assertRaises(ValueError):
            build_timing_record(
                0, 0, 9600, 100, 200, 210, 220, 1000,
                wav_write_started_ns=230,
            )


if __name__ == "__main__":
    unittest.main()
