#!/usr/bin/env python3
"""Read-only PipeWire graph diagnostics for AVSI's initial audio capture."""
from __future__ import annotations

import json
import subprocess
from typing import Any


def _properties(obj: dict[str, Any]) -> dict[str, Any]:
    info = obj.get("info")
    if isinstance(info, dict) and isinstance(info.get("props"), dict):
        return info["props"]
    props = obj.get("props")
    return props if isinstance(props, dict) else {}


def parse_pw_dump(payload: str, firefox_pids=None, monitor_source: str | None = None) -> dict:
    """Return the complete node/link neighbourhood around Firefox and capture."""
    try:
        objects = json.loads(payload)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid pw-dump JSON: {exc}") from exc
    if isinstance(objects, dict):
        objects = objects.get("objects", objects.get("data", []))
    if not isinstance(objects, list):
        raise ValueError("pw-dump root must be a JSON array or object containing objects")

    pid_set = {str(pid) for pid in (firefox_pids or [])}
    monitor_name = monitor_source[:-len(".monitor")] if (
        monitor_source and monitor_source.endswith(".monitor")
    ) else monitor_source
    all_nodes = {}
    for obj in objects:
        if not isinstance(obj, dict) or obj.get("type") not in (
            "PipeWire:Interface:Node", "PipeWire:Interface:Node/3"
        ):
            continue
        node_id = obj.get("id")
        if not isinstance(node_id, int):
            continue
        props = _properties(obj)
        info = obj.get("info") if isinstance(obj.get("info"), dict) else {}
        pid = props.get("application.process.id")
        name = props.get("node.name")
        is_firefox = pid is not None and str(pid) in pid_set
        is_capture = bool(
            monitor_name and (
                name == monitor_name or name == monitor_source
                or (str(name or "").endswith(".monitor")
                    and str(name).startswith(str(monitor_name)))
            )
        )
        all_nodes[node_id] = {
            "id": node_id,
            "state": info.get("state", obj.get("state")),
            "name": name,
            "description": props.get("node.description"),
            "media_class": props.get("media.class"),
            "media_role": props.get("media.role"),
            "process_id": pid,
            "application_name": props.get("application.name"),
            "audio_rate": props.get("audio.rate"),
            "audio_channels": props.get("audio.channels"),
            "clock_quantum": props.get("clock.quantum"),
            "clock_rate": props.get("clock.rate"),
            "node_latency": props.get("node.latency"),
            "is_firefox_process": is_firefox,
            "is_capture_monitor": is_capture,
        }

    all_links = []
    for obj in objects:
        if not isinstance(obj, dict) or obj.get("type") not in (
            "PipeWire:Interface:Link", "PipeWire:Interface:Link/3"
        ):
            continue
        info = obj.get("info") if isinstance(obj.get("info"), dict) else {}
        props = _properties(obj)
        output_node = info.get("output-node-id", props.get("link.output.node"))
        input_node = info.get("input-node-id", props.get("link.input.node"))
        try:
            output_id, input_id = int(output_node), int(input_node)
        except (TypeError, ValueError):
            continue
        all_links.append({
            "id": obj.get("id"),
            "state": info.get("state", obj.get("state")),
            "output_node_id": output_id,
            "output_port_id": info.get("output-port-id", props.get("link.output.port")),
            "input_node_id": input_id,
            "input_port_id": info.get("input-port-id", props.get("link.input.port")),
        })

    # Walk the graph from Firefox and the capture node. Include every connected
    # node, not just the endpoints, so intermediate adapters/mixers are visible.
    selected = {
        node_id for node_id, node in all_nodes.items()
        if node["is_firefox_process"] or node["is_capture_monitor"]
    }
    changed = True
    while changed:
        changed = False
        for link in all_links:
            if link["output_node_id"] in selected or link["input_node_id"] in selected:
                for endpoint in (link["output_node_id"], link["input_node_id"]):
                    if endpoint in all_nodes and endpoint not in selected:
                        selected.add(endpoint)
                        changed = True

    nodes = [all_nodes[node_id] for node_id in sorted(selected)]
    links = [
        link for link in all_links
        if link["output_node_id"] in selected or link["input_node_id"] in selected
    ]
    return {
        "node_count": len(nodes),
        "nodes": nodes,
        "links": links,
        "graph_complete_for_connected_nodes": True,
    }


def collect_pipewire_snapshot(
    firefox_pids=None, monitor_source: str | None = None, timeout: float = 1.0
) -> dict:
    """Run pw-dump once; failures remain non-fatal to recording."""
    try:
        result = subprocess.run(
            ["pw-dump"], capture_output=True, text=True, check=True, timeout=timeout
        )
        snapshot = parse_pw_dump(result.stdout, firefox_pids, monitor_source)
        snapshot["available"] = True
        snapshot["returncode"] = result.returncode
        return snapshot
    except FileNotFoundError:
        return {"available": False, "error": "pw-dump_not_found", "nodes": [], "links": []}
    except subprocess.TimeoutExpired:
        return {"available": False, "error": "pw-dump_timeout", "nodes": [], "links": []}
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return {
            "available": False,
            "error": f"{type(exc).__name__}: {exc}",
            "nodes": [],
            "links": [],
        }
