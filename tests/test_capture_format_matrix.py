import struct
import unittest
from pathlib import Path
from unittest import mock

from encode_helpers import (
    ffmpeg_raw_wav_args,
    parec_raw_capture_args,
    select_capture_profile,
)
from format_options import (
    RAW_CAPTURE_CANDIDATES,
    video_default_audio_args,
)


class CaptureFormatMatrixTests(unittest.TestCase):
    def test_matrix_covers_three_rates_and_four_sample_representations(self):
        self.assertEqual({p.rate for p in RAW_CAPTURE_CANDIDATES}, {96000, 48000, 44100})
        self.assertEqual(len(RAW_CAPTURE_CANDIDATES), 12)
        for rate in (96000, 48000, 44100):
            profiles = [p for p in RAW_CAPTURE_CANDIDATES if p.rate == rate]
            self.assertEqual(
                {p.parec_format for p in profiles},
                {"s24le", "float32le", "s24-32le", "s16le"},
            )
            for profile in profiles:
                self.assertEqual(profile.frame_size, profile.channels * profile.bytes_per_sample)

    def test_parec_and_ffmpeg_arguments_are_a_matching_pair(self):
        for profile in RAW_CAPTURE_CANDIDATES:
            with self.subTest(profile=profile):
                parec = parec_raw_capture_args("monitor.test", profile)
                ffmpeg = ffmpeg_raw_wav_args("ffmpeg", Path("capture.wav"), profile)
                self.assertIn(f"--format={profile.parec_format}", parec)
                self.assertIn(f"--rate={profile.rate}", parec)
                self.assertIn(f"--channels={profile.channels}", parec)
                self.assertEqual(ffmpeg[ffmpeg.index("-f") + 1], profile.ffmpeg_pcm_format)
                self.assertEqual(ffmpeg[ffmpeg.index("-ar") + 1], str(profile.rate))
                self.assertEqual(ffmpeg[ffmpeg.index("-ac") + 1], str(profile.channels))
                self.assertEqual(ffmpeg[ffmpeg.index("-c:a") + 1], profile.wav_codec)

    def test_preflight_selects_first_profile_that_returns_pcm(self):
        class FakeProcess:
            def __init__(self, payload):
                self.payload = payload
                self.returncode = -15

            def communicate(self, timeout=None):
                return self.payload, b""

            def poll(self):
                return self.returncode

        first = RAW_CAPTURE_CANDIDATES[0]
        with mock.patch("encode_helpers.subprocess.Popen", return_value=FakeProcess(bytes(first.frame_size))) as popen:
            selected = select_capture_profile("monitor.test")
        self.assertEqual(selected, first)
        popen.assert_called_once()

    def test_preflight_falls_back_when_candidate_produces_no_pcm(self):
        class FakeProcess:
            def __init__(self, payload):
                self.payload = payload
                self.returncode = -15

            def communicate(self, timeout=None):
                return self.payload, b"unsupported"

            def poll(self):
                return self.returncode

        second = RAW_CAPTURE_CANDIDATES[1]
        processes = [FakeProcess(b""), FakeProcess(bytes(second.frame_size))]
        with mock.patch("encode_helpers.subprocess.Popen", side_effect=processes):
            selected = select_capture_profile("monitor.test")
        self.assertEqual(selected, second)

    def test_preflight_fails_instead_of_guessing_when_all_formats_fail(self):
        class FakeProcess:
            returncode = -15

            def communicate(self, timeout=None):
                return b"", b"unsupported"

            def poll(self):
                return self.returncode

        with mock.patch("encode_helpers.subprocess.Popen", side_effect=lambda *a, **k: FakeProcess()):
            with self.assertRaisesRegex(RuntimeError, "ни один формат"):
                select_capture_profile("monitor.test")

    def test_video_pcm_mux_uses_container_safe_pcm24_at_selected_rate(self):
        float_profile = next(p for p in RAW_CAPTURE_CANDIDATES if p.rate == 48000 and p.parec_format == "float32le")
        args = video_default_audio_args("mp4", float_profile)
        self.assertEqual(args[args.index("-c:a") + 1], "pcm_s24le")
        self.assertEqual(args[args.index("-ar") + 1], "48000")


if __name__ == "__main__":
    unittest.main()
