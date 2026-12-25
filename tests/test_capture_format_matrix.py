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
                {"s24le", "float32le", "s32le", "s16le"},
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

    @staticmethod
    def _source_list():
        return "4\\tmonitor.test\\tmodule-null-sink.c\\ts16le 2ch 44100Hz\\tRUNNING\\n"

    @staticmethod
    def _source_output(pid, profile):
        return (
            "Source Output #7\\n"
            "    Source: 4\\n"
            f"    Sample Specification: {profile.parec_format} {profile.channels}ch {profile.rate}Hz\\n"
            "    Properties:\\n"
            f'        application.process.id = "{pid}"\\n'
        )

    def test_preflight_selects_profile_after_exact_server_stream_registration(self):
        class FakeProcess:
            pid = 4321
            returncode = None

            def poll(self):
                return self.returncode

            def terminate(self):
                self.returncode = -15

            def wait(self, timeout=None):
                return self.returncode

        first = RAW_CAPTURE_CANDIDATES[0]
        process = FakeProcess()
        run_results = [
            mock.Mock(stdout=self._source_list()),
            mock.Mock(stdout=self._source_output(process.pid, first)),
        ]
        with (
            mock.patch("encode_helpers.subprocess.Popen", return_value=process) as popen,
            mock.patch("encode_helpers.subprocess.run", side_effect=run_results),
        ):
            selected = select_capture_profile("monitor.test")
        self.assertEqual(selected, first)
        popen.assert_called_once()

    def test_preflight_falls_back_when_candidate_process_exits(self):
        class FakeProcess:
            def __init__(self, pid, returncode):
                self.pid = pid
                self.returncode = returncode

            def poll(self):
                return self.returncode

            def terminate(self):
                self.returncode = -15

            def wait(self, timeout=None):
                return self.returncode

            def communicate(self, timeout=None):
                return None, b"unsupported format"

        second = RAW_CAPTURE_CANDIDATES[1]
        failed = FakeProcess(4321, 1)
        active = FakeProcess(4322, None)
        run_results = [
            mock.Mock(stdout=self._source_list()),
            mock.Mock(stdout=self._source_output(active.pid, second)),
        ]
        with (
            mock.patch("encode_helpers.subprocess.Popen", side_effect=[failed, active]),
            mock.patch("encode_helpers.subprocess.run", side_effect=run_results),
        ):
            selected = select_capture_profile("monitor.test")
        self.assertEqual(selected, second)

    def test_preflight_fails_instead_of_guessing_when_no_candidate_attaches(self):
        class FakeProcess:
            pid = 4321
            returncode = 1

            def poll(self):
                return self.returncode

            def communicate(self, timeout=None):
                return None, b"unsupported format"

            def terminate(self):
                self.returncode = -15

            def wait(self, timeout=None):
                return self.returncode

        with (
            mock.patch("encode_helpers.subprocess.Popen", side_effect=lambda *a, **k: FakeProcess()) as popen,
            mock.patch("encode_helpers.subprocess.run", return_value=mock.Mock(stdout=self._source_list())),
        ):
            with self.assertRaisesRegex(RuntimeError, "ни один формат"):
                select_capture_profile("monitor.test")
        self.assertEqual(popen.call_count, len(RAW_CAPTURE_CANDIDATES))

    def test_video_pcm_mux_uses_container_safe_pcm24_at_selected_rate(self):
        float_profile = next(p for p in RAW_CAPTURE_CANDIDATES if p.rate == 48000 and p.parec_format == "float32le")
        args = video_default_audio_args("mp4", float_profile)
        self.assertEqual(args[args.index("-c:a") + 1], "pcm_s24le")
        self.assertEqual(args[args.index("-ar") + 1], "48000")


if __name__ == "__main__":
    unittest.main()
