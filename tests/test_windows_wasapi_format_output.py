import importlib.util
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WINPORT = ROOT / "WinPort"


def load_winport_modules():
    """Load Windows helpers without colliding with the Linux top-level modules."""
    format_spec = importlib.util.spec_from_file_location(
        "_avsi_winport_format_options", WINPORT / "format_options.py",
    )
    format_module = importlib.util.module_from_spec(format_spec)
    sys.modules[format_spec.name] = format_module
    format_spec.loader.exec_module(format_module)

    previous = sys.modules.get("format_options")
    sys.modules["format_options"] = format_module
    try:
        helper_spec = importlib.util.spec_from_file_location(
            "_avsi_winport_encode_helpers", WINPORT / "encode_helpers.py",
        )
        helper_module = importlib.util.module_from_spec(helper_spec)
        sys.modules[helper_spec.name] = helper_module
        helper_spec.loader.exec_module(helper_module)
    finally:
        if previous is None:
            sys.modules.pop("format_options", None)
        else:
            sys.modules["format_options"] = previous
    return format_module, helper_module


FORMAT_OPTIONS, ENCODE_HELPERS = load_winport_modules()


class WindowsWasapiFormatOutputTests(unittest.TestCase):
    def test_raw_wav_keeps_actual_rate_channels_and_sample_representation(self):
        cases = (
            (96000, 2, "f32le", "pcm_f32le"),
            (48000, 2, "s24le", "pcm_s24le"),
            (44100, 2, "s16le", "pcm_s16le"),
        )
        for rate, channels, sample_fmt, codec in cases:
            with self.subTest(rate=rate, sample_fmt=sample_fmt):
                args = ENCODE_HELPERS.ffmpeg_raw_wav_args_dynamic(
                    "ffmpeg", Path("capture.wav"), rate, channels, sample_fmt,
                )
                rates = [args[i + 1] for i, value in enumerate(args) if value == "-ar"]
                channel_counts = [args[i + 1] for i, value in enumerate(args) if value == "-ac"]
                self.assertEqual(rates, [str(rate), str(rate)])
                self.assertEqual(channel_counts, [str(channels), str(channels)])
                self.assertEqual(args[args.index("-c:a") + 1], codec)

    def test_raw_wav_does_not_fall_back_to_fixed_96khz_pcm24(self):
        args = ENCODE_HELPERS.ffmpeg_raw_wav_args_dynamic(
            "ffmpeg", Path("capture.wav"), 48000, 2, "f32le",
        )
        self.assertNotIn("96000", args)
        self.assertEqual(args[args.index("-c:a") + 1], "pcm_f32le")

    def test_default_video_pcm24_uses_actual_capture_rate(self):
        args, note = ENCODE_HELPERS.resolve_video_mux_audio_args(
            "ffmpeg", "mp4", None, 48000, 2,
        )
        self.assertIsNone(note)
        self.assertEqual(args[args.index("-c:a") + 1], "pcm_s24le")
        self.assertEqual(args[args.index("-ar") + 1], "48000")
        self.assertEqual(args[args.index("-ac") + 1], "2")

    def test_flac_preserves_source_sample_rate(self):
        args = FORMAT_OPTIONS._flac_args()
        self.assertNotIn("-ar", args)
        self.assertNotIn("96000", args)


if __name__ == "__main__":
    unittest.main()
