import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import playback_sync


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is required")
class LeadInCutTests(unittest.TestCase):
    def test_cut_never_passes_playback_start_with_epoch_timestamps(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "v.mkv"
            subprocess.run(
                ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                 "color=black:s=64x64:r=20:d=3", "-c:v", "libx264",
                 "-preset", "ultrafast", "-g", "10",
                 "-output_ts_offset", "1798251498", str(video)],
                check=True,
            )
            cut = playback_sync.cut_lead_in("ffmpeg", video, 1.3)
            self.assertAlmostEqual(cut, 1.0, delta=0.06)


if __name__ == "__main__":
    unittest.main()
