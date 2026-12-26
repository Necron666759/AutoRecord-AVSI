#!/usr/bin/env python3
"""Diagnostic PulseAudio monitor capture with per-block timing observations.

This tool deliberately does NOT infer sample timestamps from read completion.
It records the PCM plus monotonic read brackets and pa_simple_get_latency()
observations so the capture/transport delay can be measured on the target host.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import json
import math
import sys
import time
import wave
from pathlib import Path


SAMPLE_RATE = 96000
CHANNELS = 2
SAMPLE_WIDTH = 3
FRAME_SIZE = CHANNELS * SAMPLE_WIDTH
PA_SAMPLE_S24LE = 9
PA_STREAM_RECORD = 2
PA_USEC_INVALID = (1 << 64) - 1


class PaSampleSpec(ctypes.Structure):
    _fields_ = [
        ("format", ctypes.c_int),
        ("rate", ctypes.c_uint32),
        ("channels", ctypes.c_uint8),
    ]


class PulseCaptureError(RuntimeError):
    pass


def build_timing_record(
    sequence: int,
    first_frame: int,
    frame_count: int,
    read_started_ns: int,
    read_completed_ns: int,
    latency_started_ns: int,
    latency_completed_ns: int,
    latency_usec: int | None,
) -> dict:
    """Create a diagnostic record; deliberately does not claim sample timestamps."""
    if sequence < 0 or first_frame < 0 or frame_count <= 0:
        raise ValueError("invalid sequence or PCM frame range")
    if not (
        0 <= read_started_ns <= read_completed_ns
        and read_completed_ns <= latency_started_ns <= latency_completed_ns
    ):
        raise ValueError("monotonic timing brackets are inconsistent")
    if latency_usec is not None and (
        isinstance(latency_usec, bool) or latency_usec < 0
    ):
        raise ValueError("latency_usec must be a non-negative integer or None")
    return {
        "sequence": sequence,
        "first_frame": first_frame,
        "frame_count": frame_count,
        "read_started_monotonic_ns": read_started_ns,
        "read_completed_monotonic_ns": read_completed_ns,
        "read_duration_ns": read_completed_ns - read_started_ns,
        "latency_query_started_monotonic_ns": latency_started_ns,
        "latency_query_completed_monotonic_ns": latency_completed_ns,
        "latency_query_duration_ns": latency_completed_ns - latency_started_ns,
        "pulse_latency_usec": latency_usec,
        "sample_timestamp_inferred": False,
    }


class PulseSimpleCapture:
    """Small ctypes wrapper around libpulse-simple's blocking record API."""

    def __init__(self, device: str):
        library_name = ctypes.util.find_library("pulse-simple")
        if not library_name:
            raise PulseCaptureError(
                "libpulse-simple was not found (install the PulseAudio client library)."
            )
        self.lib = ctypes.CDLL(library_name)
        self.lib.pa_simple_new.argtypes = [
            ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p,
            ctypes.c_char_p, ctypes.POINTER(PaSampleSpec), ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
        ]
        self.lib.pa_simple_new.restype = ctypes.c_void_p
        self.lib.pa_simple_read.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_int),
        ]
        self.lib.pa_simple_read.restype = ctypes.c_int
        self.lib.pa_simple_get_latency.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
        ]
        self.lib.pa_simple_get_latency.restype = ctypes.c_uint64
        self.lib.pa_simple_free.argtypes = [ctypes.c_void_p]
        self.lib.pa_simple_free.restype = None

        spec = PaSampleSpec(PA_SAMPLE_S24LE, SAMPLE_RATE, CHANNELS)
        error = ctypes.c_int(0)
        self.handle = self.lib.pa_simple_new(
            None,
            b"AutoRecord AVSI Pulse timing probe",
            PA_STREAM_RECORD,
            device.encode("utf-8"),
            b"96kHz 24-bit stereo timing diagnostic",
            ctypes.byref(spec),
            None, None, None,
            ctypes.byref(error),
        )
        if not self.handle:
            raise PulseCaptureError(
                f"pa_simple_new failed (PulseAudio error {error.value}). "
                f"Check that the monitor source exists: {device}"
            )

    def read(self, byte_count: int) -> bytes:
        buffer = ctypes.create_string_buffer(byte_count)
        error = ctypes.c_int(0)
        result = self.lib.pa_simple_read(
            self.handle, ctypes.cast(buffer, ctypes.c_void_p),
            byte_count, ctypes.byref(error),
        )
        if result < 0:
            raise PulseCaptureError(
                f"pa_simple_read failed (PulseAudio error {error.value})."
            )
        return buffer.raw

    def get_latency_usec(self) -> int | None:
        error = ctypes.c_int(0)
        value = int(self.lib.pa_simple_get_latency(self.handle, ctypes.byref(error)))
        if value == PA_USEC_INVALID:
            return None
        if error.value:
            return None
        return value

    def close(self) -> None:
        if self.handle:
            self.lib.pa_simple_free(self.handle)
            self.handle = None


def capture_probe(device: str, output: Path, seconds: float, block_ms: int) -> tuple[Path, Path]:
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("seconds must be a positive finite number")
    if isinstance(block_ms, bool) or block_ms <= 0:
        raise ValueError("block_ms must be a positive integer")
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    timing_path = output.with_suffix(output.suffix + ".timing.jsonl")
    if timing_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {timing_path}")

    frames_per_block = max(1, SAMPLE_RATE * block_ms // 1000)
    bytes_per_block = frames_per_block * FRAME_SIZE
    capture = PulseSimpleCapture(device)
    total_frames = 0
    sequence = 0
    deadline = time.monotonic() + seconds
    try:
        with wave.open(str(output), "wb") as wav_file, timing_path.open(
            "w", encoding="utf-8"
        ) as timing_file:
            wav_file.setnchannels(CHANNELS)
            wav_file.setsampwidth(SAMPLE_WIDTH)
            wav_file.setframerate(SAMPLE_RATE)
            timing_file.write(json.dumps({
                "type": "header",
                "device": device,
                "sample_format": "s24le",
                "sample_rate": SAMPLE_RATE,
                "channels": CHANNELS,
                "frame_size_bytes": FRAME_SIZE,
                "block_frames": frames_per_block,
                "note": (
                    "Read and latency observations only; no per-sample timestamp "
                    "is inferred by this diagnostic."
                ),
            }, ensure_ascii=False) + "\n")
            timing_file.flush()

            while time.monotonic() < deadline:
                read_started_ns = time.monotonic_ns()
                pcm = capture.read(bytes_per_block)
                read_completed_ns = time.monotonic_ns()
                if len(pcm) != bytes_per_block:
                    raise PulseCaptureError(
                        f"Short PCM block: expected {bytes_per_block} bytes, got {len(pcm)}."
                    )
                latency_started_ns = time.monotonic_ns()
                latency_usec = capture.get_latency_usec()
                latency_completed_ns = time.monotonic_ns()

                wav_file.writeframesraw(pcm)
                record = build_timing_record(
                    sequence, total_frames, frames_per_block,
                    read_started_ns, read_completed_ns,
                    latency_started_ns, latency_completed_ns, latency_usec,
                )
                timing_file.write(json.dumps(record) + "\n")
                timing_file.flush()
                total_frames += frames_per_block
                sequence += 1
    finally:
        capture.close()

    return output, timing_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Capture a PulseAudio monitor as 96kHz/24-bit stereo WAV and record "
            "per-block monotonic read/latency observations. This is diagnostic only."
        )
    )
    parser.add_argument("--device", required=True, help="PulseAudio monitor source, e.g. sink_name.monitor")
    parser.add_argument("--output", required=True, type=Path, help="New WAV output path")
    parser.add_argument("--seconds", type=float, default=20.0, help="Capture duration (default: 20)")
    parser.add_argument("--block-ms", type=int, default=100, help="Read block duration (default: 100ms)")
    args = parser.parse_args(argv)

    try:
        wav_path, timing_path = capture_probe(
            args.device, args.output, args.seconds, args.block_ms
        )
    except (OSError, ValueError, PulseCaptureError) as exc:
        print(f"Pulse timing probe failed: {exc}", file=sys.stderr)
        return 2

    print(f"PCM capture: {wav_path}")
    print(f"Timing observations: {timing_path}")
    print(
        "No sample-to-monotonic mapping was applied. "
        "Inspect latency variation before designing the trim integration."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
