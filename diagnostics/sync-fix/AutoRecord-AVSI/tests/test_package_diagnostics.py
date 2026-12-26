"""Guard distributable Python runtimes against temporary audio diagnostics."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_DIRS = (
    ROOT / "AppDir" / "usr" / "bin",
    ROOT / "WinPort",
)
FORBIDDEN_DIAGNOSTIC_MARKERS = (
    "AVSI_AUDIO_TIMING",
    "_audio_timing_event",
    "isolation_setup_started",
    "null_sink_module_loaded",
    "null_sink_ready",
    "loopback_setup_completed",
    "router_first_pass_completed",
    "parec_first_pcm_block",
    "parec_first_nonzero_pcm_block",
    "ffmpeg_first_write_started",
    "ffmpeg_first_write_completed",
    "ffmpeg_write_failed",
    "audio_relay_summary",
)


class PackageDiagnosticsTests(unittest.TestCase):
    def test_distributable_python_files_do_not_contain_audio_diagnostics(self):
        violations = []
        for package_dir in PACKAGE_DIRS:
            self.assertTrue(package_dir.is_dir(), f"Missing package directory: {package_dir}")
            for path in package_dir.rglob("*.py"):
                source = path.read_text(encoding="utf-8")
                for marker in FORBIDDEN_DIAGNOSTIC_MARKERS:
                    if marker in source:
                        violations.append(f"{path.relative_to(ROOT)}: {marker}")

        self.assertEqual(
            violations,
            [],
            "Temporary audio diagnostics must stay out of distributable packages:\n"
            + "\n".join(violations),
        )

    def test_repository_level_audio_diagnostics_are_preserved(self):
        source = (ROOT / "auto_record_suno.py").read_text(encoding="utf-8")
        self.assertIn("_audio_timing_event", source)
        self.assertIn("AVSI_AUDIO_TIMING", source)


if __name__ == "__main__":
    unittest.main()
