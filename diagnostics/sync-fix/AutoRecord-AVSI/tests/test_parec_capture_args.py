import unittest

from encode_helpers import PAREC_CAPTURE_LATENCY_MS, parec_raw_capture_args


class ParecCaptureArgsTests(unittest.TestCase):
    def test_capture_requests_bounded_latency_and_avsi_pcm_format(self):
        args = parec_raw_capture_args("avsi_capture.monitor")
        self.assertEqual(args[0], "parec")
        self.assertIn("--device=avsi_capture.monitor", args)
        self.assertIn("--format=s24le", args)
        self.assertIn("--rate=96000", args)
        self.assertIn("--channels=2", args)
        self.assertEqual(PAREC_CAPTURE_LATENCY_MS, 50)
        self.assertIn("--latency-msec=50", args)


if __name__ == "__main__":
    unittest.main()
