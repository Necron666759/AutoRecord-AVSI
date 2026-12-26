from pathlib import Path
import importlib.util
import sys
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SilenceAlignmentTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform != "win32", "module is loaded without WinAPI")
    def test_first_packet_after_silence_keeps_wall_clock_position(self):
        spec = importlib.util.spec_from_file_location(
            "avsi_loopback", ROOT / "WinPort" / "win_audio_loopback.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        self.addCleanup(sys.modules.pop, spec.name)
        spec.loader.exec_module(module)

        now = [0.0]
        stop = threading.Event()
        out = bytearray()
        sent = []

        def next_packet():
            if now[0] >= 1.0 and not sent:
                sent.append(now[0])
                return b"\x01" * 10  # 10 кадров по 1 байту = 10 мс
            return None

        def wait(_):
            now[0] += 0.1
            if sent:
                stop.set()

        module.pump_packets(next_packet, wait, out.extend, stop, 1000, 1,
                            clock=lambda: now[0])
        # Пакет должен заканчиваться в момент получения, а не на 0.1-0.25 с раньше.
        self.assertAlmostEqual(out.index(1) + 10, sent[0] * 1000, delta=25)


if __name__ == "__main__":
    unittest.main()
