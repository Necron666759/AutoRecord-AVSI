import tempfile
import unittest
import wave
from pathlib import Path

from pcm_audio_boundaries import timestamp_to_frame_index, trim_wav_frames


class PcmAudioBoundaryTests(unittest.TestCase):
    def make_wav(self, path, channels=2, width=3, rate=96000, frames=100):
        frame_size = channels * width
        payload = b"".join(bytes([i % 251]) * frame_size for i in range(frames))
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(channels)
            wav.setsampwidth(width)
            wav.setframerate(rate)
            wav.writeframes(payload)
        return payload

    def test_timestamp_maps_to_nearest_frame_and_rounds_half_forward(self):
        self.assertEqual(timestamp_to_frame_index(10.0, 10.0, 96000), 0)
        self.assertEqual(timestamp_to_frame_index(10.0000104166667, 10.0, 96000), 1)
        self.assertEqual(timestamp_to_frame_index(9.0, 10.0, 96000), 0)
        self.assertEqual(timestamp_to_frame_index(10.5, 10.0, 2), 1)

    def test_timestamp_rejects_invalid_clock_values(self):
        for args in ((float("nan"), 0.0, 96000), (0.0, float("inf"), 96000), (0.0, 0.0, 0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                timestamp_to_frame_index(*args)

    def test_trim_preserves_exact_interleaved_24bit_stereo_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "capture.wav"
            original = self.make_wav(path, channels=2, width=3, frames=100)
            kept = trim_wav_frames(path, 17, 83)
            self.assertEqual(kept, 66)
            with wave.open(str(path), "rb") as wav:
                self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (2, 3, 96000))
                self.assertEqual(wav.getnframes(), 66)
                self.assertEqual(wav.readframes(66), original[17 * 6:83 * 6])

    def test_quiet_zero_samples_inside_boundaries_are_not_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "quiet.wav"
            with wave.open(str(path), "wb") as wav:
                wav.setnchannels(2)
                wav.setsampwidth(3)
                wav.setframerate(96000)
                wav.writeframes(bytes(6 * 40))
            self.assertEqual(trim_wav_frames(path, 5, 35), 30)
            with wave.open(str(path), "rb") as wav:
                self.assertEqual(wav.readframes(30), bytes(6 * 30))

    def test_start_or_end_outside_file_is_clamped_without_partial_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clamp.wav"
            self.make_wav(path, frames=10)
            self.assertEqual(trim_wav_frames(path, 8, 99), 2)
            self.assertEqual(trim_wav_frames(path, 99, None), 0)
            with wave.open(str(path), "rb") as wav:
                self.assertEqual(wav.getnframes(), 0)

    def test_reversed_or_invalid_boundaries_are_rejected_without_replacing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "valid.wav"
            original = self.make_wav(path, frames=10)
            for start, end in ((5, 4), (-1, 5), (0, -1), (True, 5)):
                with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                    trim_wav_frames(path, start, end)
                with wave.open(str(path), "rb") as wav:
                    self.assertEqual(wav.readframes(10), original)


if __name__ == "__main__":
    unittest.main()
