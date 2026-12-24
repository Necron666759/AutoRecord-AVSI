from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
APP_BIN = ROOT / "AppDir" / "usr" / "bin"


class AppImageRuntimeSyncTests(unittest.TestCase):
    def test_youtube_recorder_matches_source_runtime(self):
        source = ROOT / "auto_record_youtube.py"
        packaged = APP_BIN / "auto_record_youtube.py"
        self.assertTrue(packaged.is_file(), "AppImage YouTube recorder is missing")
        self.assertEqual(
            source.read_bytes(),
            packaged.read_bytes(),
            "AppImage YouTube recorder is stale; sync it from repository root",
        )

    def test_encode_helpers_are_packaged_and_in_sync(self):
        source = ROOT / "encode_helpers.py"
        packaged = APP_BIN / "encode_helpers.py"
        self.assertTrue(packaged.is_file(), "AppImage runtime is missing encode_helpers.py")
        self.assertEqual(
            source.read_bytes(),
            packaged.read_bytes(),
            "AppImage encode_helpers.py is stale",
        )

    def test_pipewire_diagnostics_module_is_packaged_and_in_sync(self):
        source = ROOT / "pipewire_diagnostics.py"
        packaged = APP_BIN / "pipewire_diagnostics.py"
        self.assertTrue(
            packaged.is_file(),
            "AppImage runtime is missing pipewire_diagnostics.py",
        )
        self.assertEqual(
            source.read_bytes(),
            packaged.read_bytes(),
            "AppImage PipeWire diagnostics module is stale",
        )

    def test_packaged_youtube_recorder_emits_pipewire_diagnostic_events(self):
        packaged = (APP_BIN / "auto_record_youtube.py").read_text(encoding="utf-8")
        self.assertIn("pipewire_diagnostics_started", packaged)
        self.assertIn("pipewire_graph_sample", packaged)
        self.assertIn("pipewire_graph_sample_error", packaged)


if __name__ == "__main__":
    unittest.main()
