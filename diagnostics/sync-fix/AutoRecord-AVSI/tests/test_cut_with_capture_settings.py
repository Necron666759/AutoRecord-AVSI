import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import playback_sync


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is required")
class CutAccuracyTests(unittest.TestCase):
    def test_first_frame_after_cut_is_the_one_reported(self):
        # Яркость кадра кодирует его номер; настройки GOP — как при захвате.
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "v.mkv"
            subprocess.run(
                ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                 "color=black:s=64x64:r=60:d=4,format=yuv420p,"
                 "geq=lum='16+mod(N,200)':cb=128:cr=128",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "10",
                 "-g", "30", "-bf", "0", "-force_key_frames",
                 "expr:lt(n,360)*not(mod(n,6))", "-forced-idr", "1",
                 "-output_ts_offset", "1798251498", str(video)],
                check=True,
            )
            cut = playback_sync.cut_lead_in("ffmpeg", video, 1.31)
            out = subprocess.run(
                ["ffmpeg", "-loglevel", "error", "-i", str(video), "-frames:v", "1",
                 "-vf", "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-",
                 "-f", "null", "-"],
                capture_output=True, text=True, check=True,
            ).stdout
            frame = float(re.search(r"YAVG=([0-9.]+)", out)[1]) - 16
            self.assertAlmostEqual(frame, cut * 60, delta=1.5)


if __name__ == "__main__":
    unittest.main()
