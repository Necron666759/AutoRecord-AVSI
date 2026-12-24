import json
import unittest
from unittest.mock import patch

from pipewire_diagnostics import collect_pipewire_snapshot, parse_pw_dump


def node(node_id, name, pid=None, state="running", media_class="Stream/Output/Audio"):
    return {
        "id": node_id,
        "type": "PipeWire:Interface:Node",
        "info": {
            "state": state,
            "props": {
                "node.name": name,
                "node.description": name,
                "media.class": media_class,
                "application.process.id": str(pid) if pid is not None else None,
                "application.name": "Firefox" if pid is not None else "PipeWire",
                "audio.rate": "96000",
                "clock.quantum": "1024",
            },
        },
    }


def link(link_id, output_node, input_node, output_port, input_port, state="active"):
    return {
        "id": link_id,
        "type": "PipeWire:Interface:Link",
        "info": {
            "state": state,
            "output-node-id": output_node,
            "input-node-id": input_node,
            "output-port-id": output_port,
            "input-port-id": input_port,
        },
    }


class PipeWireDiagnosticsTests(unittest.TestCase):
    def test_parser_selects_firefox_capture_and_direct_link(self):
        payload = json.dumps([
            node(10, "firefox-output", 4242),
            node(11, "avsi_capture", 9000, media_class="Audio/Sink"),
            node(12, "unrelated-player", 7777),
            link(20, 10, 11, 100, 110),
        ])
        result = parse_pw_dump(payload, firefox_pids={4242}, monitor_source="avsi_capture.monitor")
        self.assertEqual(result["node_count"], 2)
        self.assertEqual({item["id"] for item in result["nodes"]}, {10, 11})
        self.assertEqual(result["links"][0]["state"], "active")
        firefox = next(item for item in result["nodes"] if item["id"] == 10)
        self.assertTrue(firefox["is_firefox_process"])
        self.assertEqual(firefox["clock_quantum"], "1024")

    def test_parser_walks_intermediate_nodes_and_keeps_port_topology(self):
        payload = json.dumps([
            node(10, "firefox-output", 4242),
            node(11, "capture-adapter", media_class="Audio/Filter"),
            node(12, "avsi_capture", 9000, media_class="Audio/Sink"),
            node(13, "unrelated-player", 7777),
            link(20, 10, 11, 100, 110),
            link(21, 11, 12, 111, 120),
        ])
        result = parse_pw_dump(payload, firefox_pids={4242}, monitor_source="avsi_capture.monitor")
        self.assertEqual({item["id"] for item in result["nodes"]}, {10, 11, 12})
        self.assertEqual({item["id"] for item in result["links"]}, {20, 21})
        self.assertEqual(result["links"][1]["output_port_id"], 111)
        self.assertTrue(result["graph_complete_for_connected_nodes"])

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
