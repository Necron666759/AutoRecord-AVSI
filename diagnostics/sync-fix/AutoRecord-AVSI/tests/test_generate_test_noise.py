import math
import tempfile
import unittest
import wave
from pathlib import Path

from generate_test_noise import (
    DEFAULT_LEVELS,
    generate_test_noise,
    parse_levels,
)


def decode_s24le(data):
    samples = []
    for offset in range(0, len(data), 3):
        value = int.from_bytes(data[offset:offset + 3], "little", signed=True)
        samples.append(value)
    return samples


def rms(values):
    return math.sqrt(sum(value * value for value in values) / len(values)) if values else 0.0


class TestNoiseGeneratorTests(unittest.TestCase):
    def test_default_profile_contains_multiple_levels_and_fades(self):
        self.assertEqual(DEFAULT_LEVELS, (0.02, 0.08, 0.25, 0.50, 0.15))

    def test_generates_stereo_24_bit_wav_with_expected_duration(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = generate_test_noise(
                Path(tmp) / "noise.wav",
                duration=2.0,
                sample_rate=1000,
                channels=2,
                levels=(0.1, 0.4),
                fade_in=0.2,
                fade_out=0.3,
                seed=7,
            )
            with wave.open(str(path), "rb") as wav:
                self.assertEqual(
                    (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()),
                    (2, 3, 1000),
                )
                self.assertEqual(wav.getnframes(), 2000)
                self.assertEqual(len(wav.readframes(2000)), 2000 * 2 * 3)

    def test_levels_are_audibly_distinct_and_fades_reduce_level(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = generate_test_noise(
                Path(tmp) / "levels.wav",
                duration=3.0,
                sample_rate=1000,
                channels=2,
                levels=(0.05, 0.5),
                fade_in=0.5,
                fade_out=0.5,
                seed=1234,
            )
            with wave.open(str(path), "rb") as wav:
                raw = wav.readframes(wav.getnframes())

            samples = decode_s24le(raw)
            # Use the left channel only (interleaved stereo, 3 bytes per sample).
            left = samples[0::2]
            quiet_rms = rms(left[600:1400])
            loud_rms = rms(left[1600:2400])
            tail_rms = rms(left[2700:3000])

            self.assertGreater(loud_rms, quiet_rms * 5)
            self.assertLess(tail_rms, loud_rms * 0.5)
            self.assertEqual(left[0], 0)
            self.assertLess(max(abs(value) for value in samples), 1 << 23)

    def test_same_seed_produces_identical_pcm(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = generate_test_noise(
                Path(tmp) / "first.wav", duration=0.2, sample_rate=1000,
                levels=(0.2, 0.4), fade_in=0.02, fade_out=0.02, seed=99,
            )
            second = generate_test_noise(
                Path(tmp) / "second.wav", duration=0.2, sample_rate=1000,
                levels=(0.2, 0.4), fade_in=0.02, fade_out=0.02, seed=99,
            )
            with wave.open(str(first), "rb") as wav:
                first_pcm = wav.readframes(wav.getnframes())
            with wave.open(str(second), "rb") as wav:
                second_pcm = wav.readframes(wav.getnframes())
            self.assertEqual(first_pcm, second_pcm)

    def test_existing_output_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "existing.wav"
            path.write_bytes(b"keep this")
            with self.assertRaises(FileExistsError):
                generate_test_noise(
                    path, duration=0.2, sample_rate=1000,
                    levels=(0.2,), fade_in=0.02, fade_out=0.02,
                )
            self.assertEqual(path.read_bytes(), b"keep this")

    def test_invalid_levels_and_fade_durations_are_rejected(self):
        for value in ("", "abc", "-0.1", "1.1", "nan", "inf"):
            with self.subTest(value=value), self.assertRaises(Exception):
                parse_levels(value)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.wav"
            for fade_in, fade_out in ((-1, 0.1), (0.1, -1), (1, 1)):
                with self.subTest(fade_in=fade_in, fade_out=fade_out):
                    with self.assertRaises(ValueError):
                        generate_test_noise(
                            path, duration=2.0, sample_rate=1000,
                            levels=(0.2,), fade_in=fade_in, fade_out=fade_out,
                        )
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
