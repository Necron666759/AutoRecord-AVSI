#!/usr/bin/env python3
"""Best-effort PipeWire graph diagnostics for AVSI's initial audio capture.

The collector is observational only: it never changes routing or node state.
It records the PipeWire node/link metadata needed to distinguish a missing
Firefox playback node from a monitor/capture graph that is not ready.
"""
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
    """Return relevant nodes and links from pw-dump JSON without assuming IDs."""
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
    nodes: list[dict[str, Any]] = []
    node_ids: set[int] = set()

    for obj in objects:
        if not isinstance(obj, dict) or obj.get("type") not in (
            "PipeWire:Interface:Node", "PipeWire:Interface:Node/3"
        ):
            continue
        props = _properties(obj)
        node_name = props.get("node.name")
        media_class = props.get("media.class")
        pid = props.get("application.process.id")
        is_firefox = pid is not None and str(pid) in pid_set
        is_capture = bool(
            monitor_name and (
                node_name == monitor_name
                or node_name == monitor_source
                or str(node_name or "").endswith(".monitor")
                and str(node_name).startswith(str(monitor_name))
            )
        )
        if not (is_firefox or is_capture):
            continue
        info = obj.get("info") if isinstance(obj.get("info"), dict) else {}
        node_id = obj.get("id")
        if isinstance(node_id, int):
            node_ids.add(node_id)
        nodes.append({
            "id": node_id,
            "state": info.get("state", obj.get("state")),
            "name": node_name,
            "description": props.get("node.description"),
            "media_class": media_class,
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
        })

    links: list[dict[str, Any]] = []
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
            relevant = int(output_node) in node_ids or int(input_node) in node_ids
        except (TypeError, ValueError):
            relevant = False
        if relevant:
            links.append({
                "id": obj.get("id"),
                "state": info.get("state", obj.get("state")),
                "output_node_id": output_node,
                "output_port_id": info.get("output-port-id"),
                "input_node_id": input_node,
                "input_port_id": info.get("input-port-id"),
            })

    return {"node_count": len(nodes), "nodes": nodes, "links": links}


def collect_pipewire_snapshot(
    firefox_pids=None, monitor_source: str | None = None, timeout: float = 1.0
) -> dict:
    """Run pw-dump once and return compact matching graph state or an error."""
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
