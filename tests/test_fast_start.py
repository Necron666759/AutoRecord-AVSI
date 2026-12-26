import json
import shutil
import subprocess
import unittest

import playback_sync as ps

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


# Один документ на весь старт: удержание, самовольный play(), команда старта.
CYCLE = """
const [gate, hold, play, restore] = JSON.parse(process.argv[1]);
let listener;
const calls = [];
const player = {pauseVideo() { calls.push('pauseVideo'); },
                playVideo() { calls.push('playVideo'); }};
const video = {currentSrc: 'blob:new', currentTime: 0, duration: 100, paused: true,
               closest: () => player,
               pause() { this.paused = true; },
               play() { this.paused = false; listener({target: this}); return Promise.resolve(); }};
global.window = {};
global.location = {pathname: '/watch', search: '?v=b'};
global.document = {
    querySelector: s => s === 'video' ? video : null,
    getElementById: () => null, createElement: () => ({}), head: {appendChild() {}},
    addEventListener: (type, f) => { if (type === 'play') listener = f; },
    removeEventListener() {},
};
global.setTimeout = () => 0; global.clearTimeout = () => {};
const run = (code, ...args) => new Function(code)(...args);
run(gate, 'a', 2000);
video.play();
const first = video.paused;
run(hold, 15);
video.play();
const second = video.paused;
const result = run(play);
const started = !video.paused;
// Возврат интерфейса после записи не снимает ожидание следующего ролика.
run(gate, 'a', 600000);
run(restore);
video.pause(); video.play();
console.log(JSON.stringify({first, second, started, blocked: result.blocked,
    api: result.api, next: video.paused, calls: calls.includes('pauseVideo')}));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class HoldCycleTests(unittest.TestCase):
    def test_hold_lasts_from_detection_to_start(self):
        args = json.dumps([ps._GATE_SCRIPT, ps._HOLD_SCRIPT,
                           ps._PLAY_SCRIPT, ps._RESTORE_SCRIPT])
        out = subprocess.run(["node", "-e", CYCLE, args], capture_output=True,
                             text=True, check=True).stdout
        self.assertEqual(json.loads(out), {
            "first": True, "second": True, "started": True, "blocked": 1,
            "api": True, "next": True, "calls": True})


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

    def test_resumed_player_is_paused_again(self):
        states = iter([{"paused": False, "seeking": False, "readyState": 4},
                       {"paused": True, "seeking": False, "readyState": 4, "currentTime": 0}])
        holds = []

        class Session:
            def execute_script(self, script, args=None):
                if script == ps._HOLD_SCRIPT:
                    holds.append(1)
                    return True
                return next(states, {"paused": True, "seeking": False,
                                     "readyState": 4, "currentTime": 0})

        ps.wait_until_ready(Session(), timeout=1)
        self.assertTrue(holds)


if __name__ == "__main__":
    unittest.main()
