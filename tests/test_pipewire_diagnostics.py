import json
import unittest
from unittest.mock import patch

from pipewire_diagnostics import collect_pipewire_snapshot, parse_pw_dump


def node(node_id, name, pid, state="running", media_class="Stream/Output/Audio"):
    return {
        "id": node_id,
        "type": "PipeWire:Interface:Node",
        "info": {
            "state": state,
            "props": {
                "node.name": name,
                "node.description": name,
                "media.class": media_class,
                "application.process.id": str(pid),
                "application.name": "Firefox",
                "audio.rate": "96000",
                "clock.quantum": "1024",
            },
        },
    }


class PipeWireDiagnosticsTests(unittest.TestCase):
    def test_parser_selects_firefox_and_capture_nodes_and_their_links(self):
        payload = json.dumps([
            node(10, "firefox-output", 4242),
            node(11, "avsi_capture", 9000, media_class="Audio/Sink"),
            node(12, "unrelated-player", 7777),
            {
                "id": 20,
                "type": "PipeWire:Interface:Link",
                "info": {
                    "state": "active",
                    "output-node-id": 10,
                    "input-node-id": 11,
                    "output-port-id": 100,
                    "input-port-id": 110,
                },
            },
        ])
        result = parse_pw_dump(payload, firefox_pids={4242}, monitor_source="avsi_capture.monitor")
        self.assertEqual(result["node_count"], 2)
        self.assertEqual({item["id"] for item in result["nodes"]}, {10, 11})
        self.assertEqual(result["links"][0]["state"], "active")
        firefox = next(item for item in result["nodes"] if item["id"] == 10)
        self.assertTrue(firefox["is_firefox_process"])
        self.assertEqual(firefox["clock_quantum"], "1024")

    def test_parser_accepts_empty_graph_and_rejects_invalid_json(self):
        self.assertEqual(parse_pw_dump("[]")["node_count"], 0)
        with self.assertRaises(ValueError):
            parse_pw_dump("not-json")

    @patch("pipewire_diagnostics.subprocess.run")
    def test_collector_reports_missing_pw_dump_without_breaking_recording(self, run):
        run.side_effect = FileNotFoundError()
        result = collect_pipewire_snapshot({4242}, "avsi_capture.monitor")
        self.assertFalse(result["available"])
        self.assertEqual(result["error"], "pw-dump_not_found")


if __name__ == "__main__":
    unittest.main()
