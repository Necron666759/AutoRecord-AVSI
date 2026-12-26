import importlib.util
import json
import shutil
import subprocess
import unittest
from pathlib import Path

import playback_sync as ps


_WIN_SYNC_PATH = Path(__file__).resolve().parents[1] / "WinPort" / "playback_sync.py"
_WIN_SPEC = importlib.util.spec_from_file_location("win_playback_sync", _WIN_SYNC_PATH)
win_ps = importlib.util.module_from_spec(_WIN_SPEC)
_WIN_SPEC.loader.exec_module(win_ps)

# Минимальная имитация страницы YouTube для проверки перехватчика play().
HARNESS = """
const [gate, path, id, ad, previous] = JSON.parse(process.argv[1]);
let listener, paused = 0;
const video = {currentSrc: 'blob:new', currentTime: 0, paused: false,
               pause() { this.paused = true; paused++; }};
global.window = {};
global.location = {pathname: path, search: '?v=' + id};
global.document = {
    querySelector: s => s === 'video' ? video : (s.includes('ad-showing') && ad ? {} : null),
    addEventListener: (_, f) => { listener = f; },
};
const run = new Function(gate);
video.paused = true;
run(previous, 2000);
video.paused = false;
listener({target: video});
const state = run(previous, 2000);
console.log(JSON.stringify({paused, held: state.held}));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class GateScriptTests(unittest.TestCase):
    def run_gate(self, path="/watch", video_id="b", ad=False, previous="a::blob:old"):
        args = json.dumps([ps._GATE_SCRIPT, path, video_id, ad, previous])
        out = subprocess.run(["node", "-e", HARNESS, args], capture_output=True,
                             text=True, check=True).stdout
        return json.loads(out)

    def test_new_video_is_paused_immediately(self):
        self.assertEqual(self.run_gate(), {"paused": 1, "held": True})

    def test_ads_previews_and_current_video_are_not_paused(self):
        for case in ({"ad": True}, {"path": "/"}, {"previous": "b::blob:new"}):
            with self.subTest(case=case):
                self.assertEqual(self.run_gate(**case), {"paused": 0, "held": False})


class FakeSession:
    def __init__(self, states, candidate, ad=False):
        self.states, self.candidate, self.ad = iter(states), candidate, ad
        self.released = 0

    def execute_script(self, script, args=None):
        if script == ps._GATE_SCRIPT:
            return next(self.states, {"held": False, "playing": False})
        if script == ps._RELEASE_SCRIPT:
            self.released += 1
        if script == ps._AD_SCRIPT:
            return self.ad
        if script == "geometry":
            return dict(self.candidate)
        return None


class WaitForPlaybackTests(unittest.TestCase):
    held = {"held": True, "heldAt": 5000, "playing": False}
    video = {"readyState": 4, "paused": True}

    def test_held_video_is_accepted_on_first_poll(self):
        session = FakeSession([self.held], self.video)
        info, _, _ = ps.wait_for_new_playback(session, None, "geometry", lambda *_: True)
        self.assertEqual(info["_held_at"], 5.0)
        self.assertEqual(session.released, 0)

    def test_held_ad_is_released(self):
        session = FakeSession([self.held], self.video, ad=True)
        info, _, _ = ps.wait_for_new_playback(
            session, None, "geometry", lambda *_: True, timeout=0.1)
        self.assertIsNone(info)
        self.assertEqual(session.released, 1)

    def test_resumed_player_is_paused_without_rewinding_on_both_platforms(self):
        for module in (ps, win_ps):
            with self.subTest(module=module.__name__):
                states = iter([
                    {"paused": False, "seeking": False, "readyState": 4, "currentTime": 1.4},
                    {"paused": True, "seeking": False, "readyState": 4, "currentTime": 1.4},
                ])
                pause_calls = []
                hold_calls = []
                last_state = {}

                class Session:
                    def execute_script(self, script, args=None):
                        if script == module._PAUSE_SCRIPT:
                            pause_calls.append(script)
                            return True
                        if script == module._HOLD_SCRIPT:
                            hold_calls.append(script)
                            return True
                        if script == module._STATE_SCRIPT:
                            last_state.update(next(states))
                            return last_state
                        return None

                module.wait_until_ready(Session(), timeout=1)
                self.assertEqual(pause_calls, [module._PAUSE_SCRIPT])
                self.assertEqual(hold_calls, [])
                self.assertEqual(last_state["currentTime"], 1.4)


if __name__ == "__main__":
    unittest.main()
