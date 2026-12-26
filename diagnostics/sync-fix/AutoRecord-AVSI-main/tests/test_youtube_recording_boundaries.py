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
DIAGNOSTIC_SCRIPTS = (ROOT / "auto_record_youtube.py",)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def monotonic_ns(self):
        return round(self.now * 1_000_000_000)

    def sleep(self, seconds):
        self.now += seconds


class FakeSession:
    def __init__(self, snapshots):
        self.snapshots = iter(snapshots)
        self.last_snapshot = None
        self.scripts = []

    def execute_script(self, script, args=None):
        self.scripts.append(script)
        if "__autorecordCaptureToken" in script and args:
            return None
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
        "_video_snapshot_matches",
        "wait_for_video_end",
        "_drain_audio_output_after_end",
        "_wav_audio_frame_count",
        "_wav_audio_duration",
    }
    optional = {"_wav_audio_metadata", "_pulse_monitor_latency_seconds", "_parse_pulse_monitor_latency", "_stop_parec_capture", "_audio_timing_event", "_relay_parec_to_ffmpeg", "_wait_for_parec_pulse_stream", "_watch_parec_stdout_readable", "_parse_parec_pulse_snapshot", "_watch_parec_pulse_state"}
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
        "Path": Path,
        "sys": sys,
        "GeckoSession": object,
        "_ELEMENT_GEOMETRY_SCRIPT": "metadata-script",
        "subprocess": __import__("subprocess"),
        "signal": __import__("signal"),
        "wave": __import__("wave"),
        "struct": __import__("struct"),
        "json": __import__("json"),
        "re": __import__("re"),
        "os": __import__("os"),
        "threading": __import__("threading"),
        "_AUDIO_TIMING_PREFIX": "[AVSI_AUDIO_TIMING]",
        "_AUDIO_TIMING_LOG_LOCK": __import__("threading").Lock(),
        "_AUDIO_SAMPLE_RATE": 96000,
        "_AUDIO_CHANNELS": 2,
        "_AUDIO_SAMPLE_WIDTH": 3,
        "_AUDIO_FRAME_SIZE": 6,
        "_AUDIO_RELAY_BLOCK_BYTES": 144000,
    }
    exec(compile(module, str(path), "exec"), namespace)
    return source, namespace, clock


class YouTubeRecordingBoundaryTests(unittest.TestCase):
    def test_float32_wav_metadata_is_counted_even_when_wave_module_rejects_it(self):
        import struct
        import tempfile

        for path in (
            ROOT / "auto_record_youtube.py",
            ROOT / "AppDir/usr/bin/auto_record_youtube.py",
            ROOT / "WinPort/auto_record_youtube.py",
        ):
            with self.subTest(path=path.relative_to(ROOT)), tempfile.TemporaryDirectory() as tmp:
                fmt = struct.pack("<HHIIHH", 3, 2, 48000, 384000, 8, 32)
                payload = bytes(8 * 480)
                chunks = b"fmt " + struct.pack("<I", len(fmt)) + fmt
                chunks += b"data" + struct.pack("<I", len(payload)) + payload
                wav_bytes = b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks
                wav_path = Path(tmp) / "float.wav"
                wav_path.write_bytes(wav_bytes)
                _, helpers, _ = load_helpers(path)
                metadata = helpers["_wav_audio_metadata"](wav_path)
                self.assertEqual(metadata, (480, 48000, 2, 4, 3))
                self.assertEqual(helpers["_wav_audio_frame_count"](wav_path), 480)
                self.assertAlmostEqual(helpers["_wav_audio_duration"](wav_path), 0.01)

    def test_linux_pulse_snapshot_helpers_have_regex_dependency_imported(self):
        for path in DIAGNOSTIC_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
                imported_names = {
                    alias.name
                    for node in tree.body
                    if isinstance(node, ast.Import)
                    for alias in node.names
                }
                self.assertIn("re", imported_names)

    def test_parec_pulse_attach_probe_matches_pid_and_monitor_source(self):
        import types
        import unittest.mock

        for path in DIAGNOSTIC_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, clock = load_helpers(path)
                helpers["time"].monotonic_ns = lambda: round(clock.monotonic() * 1_000_000_000)
                outputs = iter([
                    "Source #4\n    Name: auto_record_suno_capture.monitor\n",
                    "Source Output #12\n    Source: 4\n    application.process.id = \"4321\"\n",
                ])
                with unittest.mock.patch.object(helpers["subprocess"], "run", side_effect=lambda *a, **k: types.SimpleNamespace(stdout=next(outputs))), unittest.mock.patch("builtins.print") as printed:
                    helpers["_wait_for_parec_pulse_stream"](4321, "auto_record_suno_capture.monitor", 0)
                emitted = " ".join(str(call) for call in printed.call_args_list)
                self.assertIn("parec_pulse_attach_probe_started", emitted)
                self.assertIn("parec_pulse_stream_attached", emitted)
                self.assertIn("source_output_index", emitted)

    def test_parec_pulse_snapshot_identifies_firefox_and_capture_streams(self):
        path = ROOT / "auto_record_youtube.py"
        _, helpers, _ = load_helpers(path)
        output = (
            'Sink #7\n    Name: auto_record_suno_capture.monitor_parent\n'
            'Sink #8\n    Name: auto_record_suno_capture\n    State: RUNNING\n'
            '    Sample Specification: s24le 2ch 96kHz\n'
            'Sink Input #42\n    Sink: 8\n    State: RUNNING\n'
            '    Corked: no\n    Buffer Latency: 12000 usec\n'
            '    application.process.id = "9876"\n'
            'Source #4\n    Name: auto_record_suno_capture.monitor\n'
            '    State: RUNNING\n    Latency: 500 usec\n'
            'Source Output #10\n    Source: 4\n    State: RUNNING\n'
            '    Corked: no\n    Buffer Latency: 25000 usec\n'
            '    application.process.id = "4321"\n'
        )
        snapshot = helpers["_parse_parec_pulse_snapshot"](
            output, 4321, "auto_record_suno_capture.monitor",
        )
        self.assertEqual(snapshot["monitor_source_index"], 4)
        self.assertEqual(snapshot["capture_sink_index"], 8)
        self.assertIn("State: RUNNING", snapshot["monitor_source"])
        self.assertEqual(snapshot["parec_source_output"]["index"], 10)
        self.assertIn("Buffer Latency: 25000 usec", snapshot["parec_source_output"]["fields"])
        self.assertEqual(snapshot["firefox_sink_inputs"][0]["index"], 42)
        self.assertIn("Corked: no", snapshot["firefox_sink_inputs"][0]["fields"])

    def test_parec_pulse_snapshot_finds_firefox_streams_on_other_sinks(self):
        path = ROOT / "auto_record_youtube.py"
        _, helpers, _ = load_helpers(path)
        output = (
            'Sink #2\n    Name: system_default\n    State: RUNNING\n'
            'Sink #8\n    Name: auto_record_suno_capture\n    State: RUNNING\n'
            'Source #4\n    Name: auto_record_suno_capture.monitor\n    State: RUNNING\n'
            'Source Output #10\n    Source: 4\n    State: RUNNING\n'
            '    application.process.id = "4321"\n'
            'Sink Input #77\n    Sink: 2\n    State: RUNNING\n'
            '    Corked: no\n    Buffer Latency: 18000 usec\n'
            '    application.name = "Firefox"\n'
            '    application.process.id = "9876"\n'
            '    media.name = "YouTube audio"\n'
        )
        snapshot = helpers["_parse_parec_pulse_snapshot"](
            output, 4321, "auto_record_suno_capture.monitor",
            firefox_pids={9876},
        )
        self.assertEqual(len(snapshot["firefox_sink_inputs"]), 1)
        self.assertEqual(snapshot["firefox_sink_inputs"][0]["index"], 77)
        self.assertEqual(snapshot["firefox_sink_inputs"][0]["sink"], 2)
        self.assertEqual(snapshot["firefox_sink_inputs"][0]["sink_name"], "system_default")
        self.assertTrue(any("YouTube audio" in field for field in snapshot["firefox_sink_inputs"][0]["fields"]))

    def test_linux_parec_stdout_readiness_probe_observes_without_consuming(self):
        import unittest.mock

        for path in DIAGNOSTIC_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                source, helpers, clock = load_helpers(path)
                helpers["time"].monotonic_ns = lambda: round(clock.monotonic() * 1_000_000_000)

                class FakePipe:
                    def fileno(self):
                        return 42

                with unittest.mock.patch("select.select", return_value=([42], [], [])) as selected, unittest.mock.patch("builtins.print") as printed:
                    helpers["_watch_parec_stdout_readable"](FakePipe(), 0)
                selected.assert_called_once()
                emitted = " ".join(str(call) for call in printed.call_args_list)
                self.assertIn("parec_stdout_readiness_probe_started", emitted)
                self.assertIn("parec_stdout_pipe_readable", emitted)
                self.assertIn("_watch_parec_stdout_readable", source)
                self.assertIn("readiness_thread.start()", source)

    def test_linux_relay_marks_first_stdout_read_and_first_data(self):
        import io
        import unittest.mock

        _, helpers, clock = load_helpers(ROOT / "auto_record_youtube.py")
        helpers["time"].monotonic_ns = lambda: round(clock.monotonic() * 1_000_000_000)
        writer = type("Writer", (), {"write": lambda self, data: len(data), "flush": lambda self: None, "close": lambda self: None})()
        with unittest.mock.patch("builtins.print") as printed:
            helpers["_relay_parec_to_ffmpeg"](io.BytesIO(bytes(144000)), writer, {}, [])
        emitted = " ".join(str(call) for call in printed.call_args_list)
        self.assertIn("parec_stdout_first_read_started", emitted)
        self.assertIn("parec_first_stdout_data", emitted)
    def test_linux_relay_reads_available_pipe_bytes_without_waiting_for_full_block(self):
        import unittest.mock

        _, helpers, clock = load_helpers(ROOT / "auto_record_youtube.py")
        helpers["time"].monotonic_ns = lambda: round(clock.monotonic() * 1_000_000_000)
        payload = bytes([1, 0, 0, 0, 0, 0]) * 960
        chunks = iter([payload[:1200], payload[1200:]])
        class FakePipe:
            def fileno(self):
                return 77
        class Writer:
            def __init__(self):
                self.data = bytearray()
                self.closed = False
            def write(self, data):
                self.data.extend(data)
                return len(data)
            def flush(self):
                pass
            def close(self):
                self.closed = True
        writer = Writer()
        summary = {}
        errors = []
        with unittest.mock.patch.object(helpers["os"], "read", side_effect=lambda _fd, _size: next(chunks, b"")), unittest.mock.patch("builtins.print") as printed:
            helpers["_relay_parec_to_ffmpeg"](FakePipe(), writer, summary, errors, block_bytes=5760)
        emitted = " ".join(str(call) for call in printed.call_args_list)
        self.assertIn('"read_method":"os.read"', emitted)
        self.assertIn("parec_first_stdout_data", emitted)
        self.assertEqual(bytes(writer.data), payload)
        self.assertEqual(summary["total_frames"], 960)
        self.assertEqual(summary["first_stdout_data_elapsed_ns"], 0)
        self.assertFalse(errors)
        self.assertTrue(writer.closed)

    def test_linux_audio_relay_accounts_for_pcm_blocks_and_ffmpeg_writes(self):
        import io
        import unittest.mock

        path = ROOT / "auto_record_youtube.py"
        _, helpers, clock = load_helpers(path)
        helpers["time"].monotonic_ns = lambda: round(clock.monotonic() * 1_000_000_000)

        class FakeWriter:
            def __init__(self):
                self.data = bytearray()
                self.closed = False
            def write(self, data):
                self.data.extend(data)
                return len(data)
            def flush(self):
                pass
            def close(self):
                self.closed = True

        pcm = bytes([1, 0, 0, 0, 0, 0]) * 960 + bytes(6 * 960)
        writer = FakeWriter()
        summary = {}
        errors = []
        with unittest.mock.patch("builtins.print"):
            helpers["_relay_parec_to_ffmpeg"](
                io.BytesIO(pcm), writer, summary, errors, block_bytes=6 * 960,
            )
        self.assertFalse(errors)
        self.assertTrue(writer.closed)
        self.assertEqual(bytes(writer.data), pcm)
        self.assertEqual(summary["blocks"], 2)
        self.assertEqual(summary["total_frames"], 1920)
        self.assertEqual(summary["total_bytes"], len(pcm))
        self.assertEqual(summary["nonzero_pcm_blocks"], 1)
        self.assertEqual(summary["zero_pcm_blocks"], 1)
        self.assertEqual(summary["sample_rate"], 96000)
        self.assertEqual(summary["channels"], 2)
        self.assertEqual(summary["first_pcm_elapsed_ns"], 0)
        self.assertEqual(summary["first_nonzero_pcm_elapsed_ns"], 0)
        self.assertEqual(summary["first_ffmpeg_write_elapsed_ns"], 0)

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
                    "endedCaptureToken": "0.000000000",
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

    def test_stale_ended_marker_from_previous_capture_is_ignored(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, _ = load_helpers(path)
                session = FakeSession([{
                    "videoId": "second",
                    "endedVideoId": "first",
                    "endedCaptureToken": "old-capture-token",
                    "src": "https://media/second",
                    "currentTime": 0.1,
                    "duration": 1.0,
                    "ended": False,
                }])
                self.assertEqual(
                    helpers["wait_for_video_end"](
                        session, 1.0, video_id="second",
                        expected_src="https://media/second",
                    ),
                    "timeout",
                )

    def test_all_platforms_prefer_live_player_metadata_over_stale_page_url(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                source = path.read_text(encoding="utf-8")
                self.assertIn(
                    "const videoId = urlVideoId || playerData.video_id || details.videoId || '';",
                    source,
                )
                self.assertIn("player.player_.getPlayerResponse()", source)
                self.assertIn("window.__autorecordEndedVideoId", source)
                self.assertIn("playerData.video_id === videoId", source)
                self.assertIn("window.__autorecordCaptureToken", source)
                self.assertIn("endedCaptureToken", source)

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

    def test_audio_tail_boundary_does_not_pause_ended_player(self):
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
                self.assertEqual(session.scripts, [])
                self.assertNotIn("AUDIO_OUTPUT_DRAIN_SECONDS", source)

    def test_linux_drain_uses_playback_and_parec_capture_latency(self):
        path = ROOT / "auto_record_youtube.py"
        _, helpers, _ = load_helpers(path)
        sinks = "Sink #7\n    Name: auto_record_suno_capture_123\n"
        sink_inputs = (
            "Sink Input #42\n    Sink: 7\n"
            "    Buffer Latency: 125000 usec\n"
            "    Sink Latency: 20000 usec\n"
            "Sink Input #43\n    Sink: 2\n"
            "    Latency: 900000 usec, configured 900000 usec\n"
        )
        sources = "Source #4\n    Name: auto_record_suno_capture_123.monitor\n"
        source_outputs = (
            "Source Output #10\n    Source: 4\n"
            "    Buffer Latency: 400000 usec\n"
            "    Source Latency: 10000 usec\n"
            "Source Output #11\n    Source: 2\n"
            "    Buffer Latency: 900000 usec\n"
            "    Source Latency: 10000 usec\n"
        )
        parse = helpers["_parse_pulse_monitor_latency"]
        self.assertAlmostEqual(
            parse(
                "auto_record_suno_capture_123.monitor",
                sinks, sink_inputs, sources, source_outputs,
            ),
            0.410,
        )
        self.assertIsNone(
            parse("missing.monitor", sinks, sink_inputs, sources, source_outputs)
        )
        self.assertEqual(
            parse(
                "auto_record_suno_capture_123.monitor",
                sinks, "", sources, "",
            ),
            0.0,
        )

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

    def test_linux_scripts_capture_browser_event_clock_and_translate_it(self):
        for path in DIAGNOSTIC_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                source = path.read_text(encoding="utf-8")
                self.assertIn("browserPerfNowMs: performance.now()", source)
                self.assertIn("window.__autorecordEndedPerfMs = performance.now()", source)
                self.assertIn("endedPerfMs: window.__autorecordEndedPerfMs", source)
                self.assertIn("_autorecord_ended_host_monotonic", source)
                self.assertIn("_autorecord_ended_clock_uncertainty", source)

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

    def test_wav_header_without_pcm_frames_is_rejected(self):
        import tempfile
        import wave
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, _ = load_helpers(path)
                with tempfile.TemporaryDirectory() as tmp:
                    empty = Path(tmp) / "empty.wav"
                    with wave.open(str(empty), "wb") as wav_file:
                        wav_file.setnchannels(1)
                        wav_file.setsampwidth(3)
                        wav_file.setframerate(96000)
                    self.assertEqual(helpers["_wav_audio_frame_count"](empty), 0)
                    with wave.open(str(empty), "wb") as wav_file:
                        wav_file.setnchannels(1)
                        wav_file.setsampwidth(3)
                        wav_file.setframerate(96000)
                        wav_file.writeframes(bytes(3 * 960))
                    self.assertEqual(helpers["_wav_audio_frame_count"](empty), 960)
                    self.assertAlmostEqual(helpers["_wav_audio_duration"](empty), 0.01)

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
                self.assertIn("YouTube сменил видео во время запуска записи", source)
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


    def test_capture_starts_before_title_wait_on_all_platforms(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                source = path.read_text(encoding="utf-8")
                start = source.index("def record_and_save_video(")
                end = source.index("\ndef _build_paths(", start)
                function = source[start:end]
                title_wait = function.index("_wait_for_video_title(session, info)")
                if path == ROOT / "WinPort/auto_record_youtube.py":
                    capture_start = function.index("relay_thread.start()")
                else:
                    capture_start = function.index("parec_proc = subprocess.Popen")
                self.assertLess(capture_start, title_wait)
                self.assertLess(
                    title_wait,
                    function.index("_video_snapshot_matches(session, info)"),
                )
                self.assertLess(
                    function.index("_video_snapshot_matches(session, info)"),
                    function.index("session._autorecord_last_video_identity ="),
                )
                self.assertIn("currentTime при обнаружении", function)
                self.assertIn("currentTime после ожидания", function)

    def test_video_snapshot_validation_rejects_a_spa_switch(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, _ = load_helpers(path)
                session = FakeSession([{
                    "videoId": "next",
                    "src": "new-source",
                    "currentTime": 0.2,
                }])
                matches, current = helpers["_video_snapshot_matches"](
                    session,
                    {"videoId": "first", "src": "old-source"},
                )
                self.assertFalse(matches)
                self.assertEqual(current["videoId"], "next")

    def test_video_snapshot_validation_accepts_the_same_video(self):
        for path in YOUTUBE_SCRIPTS:
            with self.subTest(path=path.relative_to(ROOT)):
                _, helpers, _ = load_helpers(path)
                session = FakeSession([{
                    "videoId": "first",
                    "src": "same-source",
                    "currentTime": 3.5,
                }])
                matches, current = helpers["_video_snapshot_matches"](
                    session,
                    {"videoId": "first", "src": "same-source"},
                )
                self.assertTrue(matches)
                self.assertEqual(current["currentTime"], 3.5)

if __name__ == "__main__":
    unittest.main()
