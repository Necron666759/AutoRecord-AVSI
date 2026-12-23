import ast
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
YOUTUBE_SCRIPTS = (
    ROOT / "auto_record_youtube.py",
    ROOT / "AppDir/usr/bin/auto_record_youtube.py",
    ROOT / "WinPort/auto_record_youtube.py",
)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeSession:
    def __init__(self, snapshots):
        self.snapshots = iter(snapshots)
        self.last_snapshot = None
        self.scripts = []

    def execute_script(self, script):
        self.scripts.append(script)
        try:
            self.last_snapshot = next(self.snapshots)
        except StopIteration:
            pass
        return self.last_snapshot


def load_helpers(path):
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    required = {
        "_video_identity",
        "_is_new_video",
        "_wait_for_video_title",
        "wait_for_video_end",
        "_drain_audio_output_after_end",
    }
    optional = {"_pulse_monitor_latency_seconds", "_stop_parec_capture"}
    functions = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in required | optional
    ]
    found = {node.name for node in functions}
    if not required <= found:
        raise AssertionError(f"Missing recording-boundary helpers in {path}")
    module = ast.Module(body=functions, type_ignores=[])
    clock = FakeClock()
    namespace = {
        "time": clock,
        "sys": sys,
        "GeckoSession": object,
        "_ELEMENT_GEOMETRY_SCRIPT": "metadata-script",
        "subprocess": __import__("subprocess"),
        "signal": __import__("signal"),
    }
    exec(compile(module, str(path), "exec"), namespace)
    return source, namespace, clock


class YouTubeRecordingBoundaryTests(unittest.TestCase):
    def test_all_platforms_stop_when_the_video_id_changes(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, _ = load_helpers(path)
                session = FakeSession([
                    {
                        "videoId": "first",
                        "src": "https://media/first",
                        "currentTime": 198.0,
                        "duration": 200.0,
                        "ended": False,
                    },
                    {
                        "videoId": "second",
                        "src": "https://media/second",
                        "currentTime": 0.1,
                        "duration": 180.0,
                        "ended": False,
                    },
                ])
                result = helpers["wait_for_video_end"](
                    session, 200.0, video_id="first",
                    expected_src="https://media/first",
                )
                self.assertEqual(result, "video_changed")

    def test_all_platforms_stop_on_ended(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, _ = load_helpers(path)
                session = FakeSession([{
                    "videoId": "first",
                    "src": "https://media/first",
                    "currentTime": 200.0,
                    "duration": 200.0,
                    "ended": True,
                }])
                self.assertEqual(
                    helpers["wait_for_video_end"](session, 200.0, video_id="first"),
                    "ended",
                )

    def test_all_platforms_keep_ended_event_when_spa_already_changed_video_id(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, _ = load_helpers(path)
                session = FakeSession([{
                    "videoId": "second",
                    "endedVideoId": "first",
                    "src": "https://media/second",
                    "currentTime": 0.1,
                    "duration": 180.0,
                    "ended": False,
                }])
                self.assertEqual(
                    helpers["wait_for_video_end"](
                        session, 200.0, video_id="first",
                        expected_src="https://media/first",
                    ),
                    "ended",
                )

    def test_all_platforms_prefer_live_player_metadata_over_stale_page_url(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                source = path.read_text(encoding="utf-8")
                self.assertIn(
                    "const videoId = playerData.video_id || details.videoId || urlVideoId || '';",
                    source,
                )
                self.assertIn("player.player_.getPlayerResponse()", source)
                self.assertIn("window.__autorecordEndedVideoId", source)

    def test_src_change_is_fallback_when_video_id_is_unavailable_or_transient(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, _ = load_helpers(path)
                for expected_id, next_id in (("", ""), ("first", "")):
                    session = FakeSession([
                        {
                            "videoId": expected_id,
                            "src": "old-source",
                            "currentTime": 4,
                            "duration": 30,
                        },
                        {
                            "videoId": next_id,
                            "src": "new-source",
                            "currentTime": 0,
                            "duration": 20,
                        },
                    ])
                    self.assertEqual(
                        helpers["wait_for_video_end"](
                            session, 30, video_id=expected_id or None,
                            expected_src="old-source",
                        ),
                        "video_changed",
                    )

    def test_stale_video_id_with_new_source_is_detected_only_at_playback_start(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, _ = load_helpers(path)
                is_new = helpers["_is_new_video"]
                previous = "stale-id::old-source"
                self.assertTrue(is_new({
                    "videoId": "stale-id", "src": "new-source", "currentTime": 0.2,
                }, previous))
                self.assertFalse(is_new({
                    "videoId": "stale-id", "src": "refreshed-source", "currentTime": 42.0,
                }, previous))

    def test_wait_for_video_end_detects_source_transition_with_stale_id(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, _ = load_helpers(path)
                session = FakeSession([
                    {
                        "videoId": "stale-id", "src": "old-source",
                        "currentTime": 198.0, "duration": 200.0, "ended": False,
                    },
                    {
                        "videoId": "stale-id", "src": "new-source",
                        "currentTime": 0.1, "duration": 180.0, "ended": False,
                    },
                ])
                self.assertEqual(
                    helpers["wait_for_video_end"](
                        session, 200.0, video_id="stale-id", expected_src="old-source",
                    ),
                    "video_changed",
                )

    def test_audio_tail_boundary_pauses_player_without_fixed_delay(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                source, helpers, clock = load_helpers(path)
                session = FakeSession([])
                if path in (ROOT / "auto_record_youtube.py", ROOT / "AppDir/usr/bin/auto_record_youtube.py"):
                    helpers["_pulse_monitor_latency_seconds"] = lambda _source: None
                    helpers["_drain_audio_output_after_end"](session, "unavailable.monitor")
                else:
                    helpers["_drain_audio_output_after_end"](session)
                self.assertEqual(clock.now, 0.0)
                self.assertEqual(len(session.scripts), 1)
                self.assertIn("el.pause()", session.scripts[0])
                self.assertIn("pauseVideo()", session.scripts[0])
                self.assertNotIn("AUDIO_OUTPUT_DRAIN_SECONDS", source)

    def test_linux_drain_uses_measured_firefox_sink_input_latency(self):
        path = ROOT / "auto_record_youtube.py"
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        nodes = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_pulse_monitor_latency_seconds"
        ]
        namespace = {"subprocess": __import__("subprocess")}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
        subprocess_module = namespace["subprocess"]
        original_run = subprocess_module.run

        class Result:
            def __init__(self, stdout):
                self.stdout = stdout

        def fake_run(args, **kwargs):
            if args[-1] == "sinks":
                return Result("Sink #7\\n    Name: auto_record_suno_capture_123\\n")
            return Result(
                "Sink Input #42\\n    Sink: 7\\n"
                "    Latency: 125000 usec, configured 200000 usec\\n"
                "Sink Input #43\\n    Sink: 2\\n"
                "    Latency: 900000 usec, configured 900000 usec\\n"
            )

        try:
            subprocess_module.run = fake_run
            self.assertAlmostEqual(
                namespace["_pulse_monitor_latency_seconds"](
                    "auto_record_suno_capture_123.monitor"
                ),
                0.125,
            )
            self.assertIsNone(
                namespace["_pulse_monitor_latency_seconds"]("missing.monitor")
            )
        finally:
            subprocess_module.run = original_run

    def test_linux_parec_shutdown_requests_sigint_before_waiting(self):
        path = ROOT / "auto_record_youtube.py"
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        nodes = [
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_stop_parec_capture"
        ]

        class FakeProc:
            def __init__(self):
                self.sent = []
                self.waited = []
            def poll(self):
                return None
            def send_signal(self, value):
                self.sent.append(value)
            def wait(self, timeout=None):
                self.waited.append(timeout)

        import signal
        proc = FakeProc()
        namespace = {
            "signal": signal,
            "subprocess": __import__("subprocess"),
        }
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
        namespace["_stop_parec_capture"](proc)
        self.assertEqual(proc.sent, [signal.SIGINT])
        self.assertEqual(proc.waited, [10])

    def test_timeout_uses_remaining_duration_without_ten_second_extension(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, clock = load_helpers(path)
                state = {
                    "videoId": "same",
                    "src": "same-source",
                    "currentTime": 10.0,
                    "duration": 11.0,
                    "ended": False,
                }
                session = FakeSession([state])
                self.assertEqual(
                    helpers["wait_for_video_end"](session, 11.0, video_id="same"),
                    "timeout",
                )
                self.assertLessEqual(clock.now, 3.0)

    def test_same_video_is_not_accepted_as_the_next_recording(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, _ = load_helpers(path)
                is_new = helpers["_is_new_video"]
                self.assertFalse(is_new({"videoId": "same"}, "same"))
                self.assertTrue(is_new({"videoId": "next"}, "same"))
                self.assertTrue(is_new({"videoId": "next"}, None))

    def test_title_wait_does_not_adopt_metadata_from_a_new_video(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                source, helpers, _ = load_helpers(path)
                self.assertIn("YouTube сменил видео до начала записи", source)
                session = FakeSession([{
                    "videoId": "next",
                    "src": "new-source",
                    "title": "Title of the next video",
                }])
                info = {
                    "videoId": "first",
                    "src": "old-source",
                    "title": "",
                }
                title = helpers["_wait_for_video_title"](
                    session, info, timeout=1.0, poll_interval=0.1,
                )
                self.assertEqual(title, "")
                self.assertEqual(info["videoId"], "first")


if __name__ == "__main__":
    unittest.main()
