import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
YOUTUBE_SCRIPTS = (
    ROOT / "auto_record_youtube.py",
    ROOT / "AppDir/usr/bin/auto_record_youtube.py",
    ROOT / "WinPort/auto_record_youtube.py",
)


class YouTubeMetadataScriptTests(unittest.TestCase):
    def test_all_platform_entry_points_use_player_metadata(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                source = path.read_text(encoding="utf-8")
                self.assertIn("window.ytInitialPlayerResponse", source)
                self.assertIn("playerResponse.videoDetails", source)
                self.assertIn('meta[property="og:title"]', source)
                self.assertIn("details.lengthSeconds", source)
                self.assertIn("videoId: videoId", source)

    def test_generic_page_title_is_not_used_as_recording_name(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                source = path.read_text(encoding="utf-8")
                self.assertIn("isGenericTitle(cleaned)", source)
                self.assertIn('detected_title = f"YouTube_{video_id}"', source)
                self.assertIn('detected_title = "YouTube_video"', source)


if __name__ == "__main__":
    unittest.main()
