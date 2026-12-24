from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
APP_BIN = ROOT / "AppDir" / "usr" / "bin"


class AppImageRuntimeSyncTests(unittest.TestCase):
    def test_packaged_youtube_recorder_excludes_diagnostics(self):
        packaged = APP_BIN / "auto_record_youtube.py"
        self.assertTrue(packaged.is_file(), "AppImage YouTube recorder is missing")
        content = packaged.read_text(encoding="utf-8")
        forbidden = (
            "pipewire_diagnostics",
            "_audio_timing_event",
            "_wait_for_parec_pulse_stream",
            "_parse_parec_pulse_snapshot",
            "_watch_parec_pulse_state",
            "_watch_parec_stdout_readable",
            "[AVSI_AUDIO_TIMING]",
        )
        for marker in forbidden:
            with self.subTest(marker=marker):
                self.assertNotIn(marker, content)

    def test_diagnostic_module_is_not_packaged_but_remains_in_source(self):
        self.assertFalse(
            (APP_BIN / "pipewire_diagnostics.py").exists(),
            "PipeWire diagnostics must not be shipped in AppImage",
        )
        self.assertTrue((ROOT / "pipewire_diagnostics.py").is_file())
        self.assertTrue((ROOT / "tests" / "pulseaudio_monitor_probe.py").is_file())

    def test_windows_package_sources_exclude_audio_diagnostics(self):
        windows_sources = (
            ROOT / "WinPort" / "auto_record_youtube.py",
            ROOT / "WinPort" / "auto_record_suno.py",
            ROOT / "WinPort" / "encode_helpers.py",
            ROOT / "WinPort" / "recorder_gui.py",
        )
        forbidden = (
            "pipewire_diagnostics",
            "_audio_timing_event",
            "_wait_for_parec_pulse_stream",
            "_watch_parec_pulse_state",
            "[AVSI_AUDIO_TIMING]",
        )
        for path in windows_sources:
            source = path.read_text(encoding="utf-8")
            for marker in forbidden:
                with self.subTest(path=path.relative_to(ROOT), marker=marker):
                    self.assertNotIn(marker, source)

        self.assertFalse((ROOT / "WinPort" / "pipewire_diagnostics.py").exists())

    def test_encode_helpers_are_packaged_and_in_sync(self):
        source = ROOT / "encode_helpers.py"
        packaged = APP_BIN / "encode_helpers.py"
        self.assertTrue(packaged.is_file(), "AppImage runtime is missing encode_helpers.py")
        self.assertEqual(
            source.read_bytes(),
            packaged.read_bytes(),
            "AppImage encode_helpers.py is stale",
        )
        self.assertIn("PAREC_CAPTURE_LATENCY_MS = 50", packaged.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
