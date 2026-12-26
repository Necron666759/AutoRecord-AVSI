import unittest

from parec_capture_probe import FRAME_SIZE, SAMPLE_RATE, split_complete_frames, write_all


class FakeWriter:
    def __init__(self, limits):
        self.limits = iter(limits)
        self.data = bytearray()

    def write(self, view):
        count = min(len(view), next(self.limits))
        self.data.extend(view[:count])
        return count


class ParecCaptureProbeTests(unittest.TestCase):
    def test_pcm_contract_matches_avsi(self):
        self.assertEqual((SAMPLE_RATE, FRAME_SIZE), (96000, 6))

    def test_split_complete_frames_preserves_remainder(self):
        complete, tail = split_complete_frames(b"abcdefgh")
        self.assertEqual(complete, b"abcdef")
        self.assertEqual(tail, b"gh")
        complete, tail = split_complete_frames(b"ijkl", tail)
        self.assertEqual(complete, b"ghijkl")
        self.assertEqual(tail, b"")

    def test_split_complete_frames_with_prior_remainder(self):
        complete, tail = split_complete_frames(b"123456789", b"ab")
        self.assertEqual(complete, b"ab1234")
        self.assertEqual(tail, b"56789")

    def test_write_all_handles_short_writes(self):
        writer = FakeWriter([2, 1, 3])
        self.assertEqual(write_all(writer, b"abcdef"), 6)
        self.assertEqual(writer.data, b"abcdef")


if __name__ == "__main__":
    unittest.main()
