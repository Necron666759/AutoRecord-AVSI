#!/usr/bin/env python3
"""Diagnostic PulseAudio monitor capture with per-block timing observations.

The probe records PCM, monotonic read cadence, file-write overhead, and
pa_simple_get_latency() observations. It deliberately does not infer
per-sample timestamps or treat the reported PulseAudio latency as an exact
sample-to-clock mapping.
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
NANOSECONDS_PER_SECOND = 1_000_000_000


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
    *,
    capture_started_ns: int | None = None,
    previous_read_started_ns: int | None = None,
    previous_read_completed_ns: int | None = None,
    wav_write_started_ns: int | None = None,
    wav_write_completed_ns: int | None = None,
) -> dict:
    """Build one block record without assigning timestamps to PCM samples."""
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
    if capture_started_ns is not None and capture_started_ns > read_started_ns:
        raise ValueError("capture start cannot be later than read start")
    if previous_read_started_ns is not None and previous_read_started_ns > read_started_ns:
        raise ValueError("previous read start cannot be later than current read start")
    if previous_read_completed_ns is not None and previous_read_completed_ns > read_started_ns:
        raise ValueError("previous read completion cannot be later than current read start")
    if (wav_write_started_ns is None) != (wav_write_completed_ns is None):
        raise ValueError("both WAV write timestamps must be supplied together")
    if wav_write_started_ns is not None and not (
        read_completed_ns <= wav_write_started_ns <= wav_write_completed_ns
    ):
        raise ValueError("WAV write timing brackets are inconsistent")

    audio_duration_ns = round(frame_count * NANOSECONDS_PER_SECOND / SAMPLE_RATE)
    record = {
        "sequence": sequence,
        "first_frame": first_frame,
        "frame_count": frame_count,
        "block_audio_duration_ns": audio_duration_ns,
        "read_started_monotonic_ns": read_started_ns,
        "read_completed_monotonic_ns": read_completed_ns,
        "read_duration_ns": read_completed_ns - read_started_ns,
        "latency_query_started_monotonic_ns": latency_started_ns,
        "latency_query_completed_monotonic_ns": latency_completed_ns,
        "latency_query_duration_ns": latency_completed_ns - latency_started_ns,
        "pulse_latency_usec": latency_usec,
        "sample_timestamp_inferred": False,
    }

    if previous_read_started_ns is not None:
        interval = read_started_ns - previous_read_started_ns
        record["read_start_interval_ns"] = interval
        record["read_start_interval_minus_audio_ns"] = interval - audio_duration_ns
    if previous_read_completed_ns is not None:
        record["between_read_gap_ns"] = read_started_ns - previous_read_completed_ns
    if capture_started_ns is not None:
        wall_elapsed = read_completed_ns - capture_started_ns
        audio_elapsed = round(
            (first_frame + frame_count) * NANOSECONDS_PER_SECOND / SAMPLE_RATE
        )
        record["capture_wall_elapsed_ns"] = wall_elapsed
        record["captured_audio_elapsed_ns"] = audio_elapsed
        record["wall_elapsed_minus_audio_elapsed_ns"] = wall_elapsed - audio_elapsed
    if wav_write_started_ns is not None:
        record["wav_write_duration_ns"] = wav_write_completed_ns - wav_write_started_ns
    return record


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
        if value == PA_USEC_INVALID or error.value:
            return None
        return value

    def close(self) -> None:
        if self.handle:
            self.lib.pa_simple_free(self.handle)
            self.handle = None


def capture_probe(
    device: str, output: Path, seconds: float, block_ms: int
) -> tuple[Path, Path]:
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("seconds must be a positive finite number")
    if isinstance(block_ms, bool) or not isinstance(block_ms, int) or block_ms <= 0:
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
    previous_read_started_ns = None
    previous_read_completed_ns = None
    capture_started_ns = None
    capture_finished_ns = None
    deadline_ns = None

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
                "block_audio_duration_ns": round(
                    frames_per_block * NANOSECONDS_PER_SECOND / SAMPLE_RATE
                ),
                "requested_capture_seconds": seconds,
                "requested_block_ms": block_ms,
                "note": (
                    "Read cadence, file-write cost and PulseAudio latency observations. "
                    "PulseAudio latency is not an exact per-sample timestamp mapping."
                ),
            }, ensure_ascii=False) + "\n")
            timing_file.flush()

            capture_started_ns = time.monotonic_ns()
            deadline_ns = capture_started_ns + round(seconds * NANOSECONDS_PER_SECOND)
            while time.monotonic_ns() < deadline_ns:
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

                wav_write_started_ns = time.monotonic_ns()
                wav_file.writeframesraw(pcm)
                wav_write_completed_ns = time.monotonic_ns()

                record = build_timing_record(
                    sequence, total_frames, frames_per_block,
                    read_started_ns, read_completed_ns,
                    latency_started_ns, latency_completed_ns, latency_usec,
                    capture_started_ns=capture_started_ns,
                    previous_read_started_ns=previous_read_started_ns,
                    previous_read_completed_ns=previous_read_completed_ns,
                    wav_write_started_ns=wav_write_started_ns,
                    wav_write_completed_ns=wav_write_completed_ns,
                )
                timing_file.write(json.dumps(record) + "\n")
                timing_file.flush()

                total_frames += frames_per_block
                sequence += 1
                previous_read_started_ns = read_started_ns
                previous_read_completed_ns = read_completed_ns

            capture_finished_ns = time.monotonic_ns()
            capture_elapsed_ns = capture_finished_ns - capture_started_ns
            audio_duration_ns = round(
                total_frames * NANOSECONDS_PER_SECOND / SAMPLE_RATE
            )
            timing_file.write(json.dumps({
                "type": "summary",
                "blocks": sequence,
                "total_frames": total_frames,
                "captured_audio_duration_ns": audio_duration_ns,
                "capture_wall_duration_ns": capture_elapsed_ns,
                "wall_duration_minus_audio_duration_ns": (
                    capture_elapsed_ns - audio_duration_ns
                ),
                "capture_deadline_overshoot_ns": capture_finished_ns - deadline_ns,
                "sample_timestamp_inferred": False,
            }) + "\n")
            timing_file.flush()
    finally:
        capture.close()

    return output, timing_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Capture a PulseAudio monitor as 96kHz/24-bit stereo WAV and record "
            "per-block read cadence, write cost and latency observations."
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
        "Timing includes read cadence, WAV write cost and capture-vs-audio duration. "
        "No per-sample timestamps are inferred."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
