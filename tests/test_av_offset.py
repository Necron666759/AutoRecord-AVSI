import os
import unittest
from unittest import mock

import playback_sync


class AudioDelayTests(unittest.TestCase):
    def delay(self, value):
        with mock.patch.dict(os.environ, {"AVSI_AV_OFFSET_MS": value}):
            return playback_sync.audio_delay_seconds()

    def test_default_and_override(self):
        self.assertEqual(self.delay(""), 0.035)
        self.assertEqual(self.delay("-30"), -0.03)
        self.assertEqual(self.delay("0"), 0.0)

    def test_invalid_value_falls_back_to_default(self):
        for value in ("abc", "9000"):
            self.assertEqual(self.delay(value), 0.035)


if __name__ == "__main__":
    unittest.main()
