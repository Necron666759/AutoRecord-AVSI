import ast
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
YOUTUBE_SCRIPTS = (
    ROOT / "auto_record_youtube.py",
    ROOT / "AppDir/usr/bin/auto_record_youtube.py",
    ROOT / "WinPort/auto_record_youtube.py",
)


class FakeSession:
    def __init__(self, snapshots):
        self.snapshots = iter(snapshots)
        self.last_snapshot = None

    def execute_script(self, _script):
        try:
            self.last_snapshot = next(self.snapshots)
        except StopIteration:
            pass
        return self.last_snapshot


def load_title_waiter(path):
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_wait_for_video_title"
    )
    module = ast.Module(body=[function], type_ignores=[])
    namespace = {"time": time, "_ELEMENT_GEOMETRY_SCRIPT": "metadata-script"}
    exec(compile(module, str(path), "exec"), namespace)
    return source, namespace["_wait_for_video_title"]


class YouTubeMetadataScriptTests(unittest.TestCase):
    def test_all_platform_entry_points_use_player_metadata_and_retry(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                source, waiter = load_title_waiter(path)
                self.assertIn("window.ytInitialPlayerResponse", source)
                self.assertIn("playerResponse.videoDetails", source)
                self.assertIn("playerData.video_id === videoId", source)
                self.assertIn("details.videoId === videoId", source)
                script_start = source.index("_ELEMENT_GEOMETRY_SCRIPT =")
                script_body_start = source.index('"""', script_start) + 3
                script_body_end = source.index('"""', script_body_start)
                metadata_script = source[script_body_start:script_body_end]
                self.assertNotIn("document.title", metadata_script)
                self.assertIn("details.lengthSeconds", source)
                self.assertIn("videoId: videoId", source)
                self.assertIn("isGenericTitle(cleaned)", source)

                session = FakeSession([
                    {"title": "", "videoId": "_5jPscpSD5s"},
                    {"title": "Реальное название ролика", "videoId": "_5jPscpSD5s"},
                    {"title": "Реальное название ролика", "videoId": "_5jPscpSD5s"},
                ])
                info = {"title": "Старое название предыдущего ролика", "videoId": "_5jPscpSD5s"}
                title = waiter(session, info, timeout=0.2, poll_interval=0.001)
                self.assertEqual(title, "Реальное название ролика")
                self.assertNotEqual(title, "YouTube__5jPscpSD5s")

    def test_video_id_fallback_is_preserved_after_timeout(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, waiter = load_title_waiter(path)
                session = FakeSession([{"title": "", "videoId": "_5jPscpSD5s"}])
                info = {"title": "", "videoId": "_5jPscpSD5s"}
                title = waiter(session, info, timeout=0.01, poll_interval=0.001)
                self.assertEqual(title, "")
                self.assertEqual(f"YouTube_{info['videoId']}", "YouTube__5jPscpSD5s")


if __name__ == "__main__":
    unittest.main()
