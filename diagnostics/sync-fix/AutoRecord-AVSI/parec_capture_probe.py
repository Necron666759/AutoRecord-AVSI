#!/usr/bin/env python3
"""Measure the AVSI-style parec -> Python relay -> FFmpeg PCM path.

Linux/PulseAudio or PipeWire-Pulse only. Pass the isolated AutoRecord null-sink
monitor as --device. This probe does not create or modify audio routing.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import select
import shutil
import subprocess
import sys
import time
from pathlib import Path

SAMPLE_RATE = 96000
CHANNELS = 2
SAMPLE_WIDTH = 3
FRAME_SIZE = CHANNELS * SAMPLE_WIDTH
DEFAULT_CHUNK_SIZE = 4096
NS_PER_SECOND = 1_000_000_000


class ProbeError(RuntimeError):
    pass


def split_complete_frames(data: bytes, remainder: bytes = b"") -> tuple[bytes, bytes]:
    combined = remainder + data
    usable_length = len(combined) - len(combined) % FRAME_SIZE
    return combined[:usable_length], combined[usable_length:]


def write_all(stream, data: bytes) -> int:
    view = memoryview(data)
    written = 0
    while written < len(view):
        count = stream.write(view[written:])
        if count is None or count <= 0:
            raise BrokenPipeError("FFmpeg stdin accepted no PCM bytes")
        written += count
    return written


def make_ffmpeg_command(ffmpeg: str, output: Path) -> list[str]:
    return [
        ffmpeg, "-hide_banner", "-loglevel", "warning", "-y",
        "-f", "s24le", "-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS),
        "-i", "pipe:0", "-c:a", "pcm_s24le", str(output),
    ]


def capture(device: str, output: Path, seconds: float,
            chunk_size: int = DEFAULT_CHUNK_SIZE,
            parec: str = "parec", ffmpeg: str = "ffmpeg") -> tuple[Path, Path]:
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("seconds must be a positive finite number")
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size < FRAME_SIZE:
        raise ValueError(f"chunk_size must be an integer of at least {FRAME_SIZE}")
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {output}")
    timing_path = output.with_suffix(output.suffix + ".timing.jsonl")
    if timing_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {timing_path}")
    parec_path = shutil.which(parec) if os.path.sep not in parec else parec
    ffmpeg_path = shutil.which(ffmpeg) if os.path.sep not in ffmpeg else ffmpeg
    if not parec_path or not ffmpeg_path:
        raise ProbeError("parec and FFmpeg must both be installed and executable")

    output.parent.mkdir(parents=True, exist_ok=True)
    source_args = [parec_path, f"--device={device}", "--format=s24le",
                   f"--rate={SAMPLE_RATE}", f"--channels={CHANNELS}"]
    encoder_args = make_ffmpeg_command(ffmpeg_path, output)
    source_proc = encoder_proc = None
    source_spawn_start = time.monotonic_ns()
    source_spawn_end = encoder_spawn_end = capture_start = None
    first_data = last_data = None
    previous_read_start = previous_read_end = None
    total_in = total_out = total_frames = chunks = 0
    remainder = b""
    stop_reason = "duration_reached"

    try:
        source_proc = subprocess.Popen(source_args, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, bufsize=0)
        source_spawn_end = time.monotonic_ns()
        encoder_proc = subprocess.Popen(encoder_args, stdin=subprocess.PIPE,
                                        stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, bufsize=0)
        encoder_spawn_end = time.monotonic_ns()
        if source_proc.stdout is None or encoder_proc.stdin is None:
            raise ProbeError("Could not create subprocess pipes")

        capture_start = time.monotonic_ns()
        deadline = capture_start + round(seconds * NS_PER_SECOND)
        fd = source_proc.stdout.fileno()
        with timing_path.open("x", encoding="utf-8") as log:
            def emit(item: dict) -> None:
                log.write(json.dumps(item, separators=(",", ":")) + "\n")
                log.flush()

            emit({
                "type": "header", "device": device, "sample_format": "s24le",
                "sample_rate": SAMPLE_RATE, "channels": CHANNELS,
                "frame_size_bytes": FRAME_SIZE, "chunk_size_bytes": chunk_size,
                "requested_seconds": seconds, "source_command": source_args,
                "encoder_command": encoder_args,
                "note": "Measures parec pipe read cadence and FFmpeg stdin write cost; no sample timestamps inferred."
            })

            while time.monotonic_ns() < deadline:
                if source_proc.poll() is not None:
                    stop_reason = "parec_exited"
                    break
                wait_start = time.monotonic_ns()
                timeout = min((deadline - wait_start) / NS_PER_SECOND, 0.25)
                readable, _, _ = select.select([fd], [], [], max(0, timeout))
                if not readable:
                    continue

                read_start = time.monotonic_ns()
                chunk = source_proc.stdout.read(chunk_size)
                read_end = time.monotonic_ns()
                if not chunk:
                    stop_reason = "parec_eof"
                    break
                if first_data is None:
                    first_data = read_start
                last_data = read_end
                total_in += len(chunk)
                usable, remainder = split_complete_frames(chunk, remainder)

                write_start = time.monotonic_ns()
                written = write_all(encoder_proc.stdin, usable) if usable else 0
                write_end = time.monotonic_ns()
                frames = written // FRAME_SIZE
                total_out += written
                total_frames += frames

                emit({
                    "type": "chunk", "sequence": chunks,
                    "input_bytes": len(chunk), "output_bytes": written,
                    "frame_count": frames, "remainder_bytes": len(remainder),
                    "read_started_monotonic_ns": read_start,
                    "read_completed_monotonic_ns": read_end,
                    "read_duration_ns": read_end - read_start,
                    "read_start_interval_ns": read_start - previous_read_start if previous_read_start is not None else None,
                    "between_read_gap_ns": read_start - previous_read_end if previous_read_end is not None else None,
                    "ffmpeg_write_started_monotonic_ns": write_start,
                    "ffmpeg_write_completed_monotonic_ns": write_end,
                    "ffmpeg_write_duration_ns": write_end - write_start,
                    "capture_elapsed_ns": read_end - capture_start,
                    "first_data_delay_ns": read_start - capture_start if chunks == 0 else None,
                })
                previous_read_start, previous_read_end = read_start, read_end
                chunks += 1

            capture_end = time.monotonic_ns()
            audio_ns = round(total_frames * NS_PER_SECOND / SAMPLE_RATE)
            emit({
                "type": "summary", "chunks": chunks,
                "total_input_bytes": total_in, "total_output_bytes": total_out,
                "total_frames": total_frames, "captured_audio_duration_ns": audio_ns,
                "capture_wall_duration_ns": capture_end - capture_start,
                "wall_duration_minus_audio_duration_ns": capture_end - capture_start - audio_ns,
                "source_spawn_duration_ns": source_spawn_end - source_spawn_start,
                "encoder_spawn_duration_ns": encoder_spawn_end - source_spawn_end,
                "first_data_delay_ns": first_data - capture_start if first_data is not None else None,
                "last_data_elapsed_ns": last_data - capture_start if last_data is not None else None,
                "trailing_incomplete_frame_bytes": len(remainder),
                "stop_reason": stop_reason, "sample_timestamp_inferred": False,
            })
        return output, timing_path
    finally:
        if source_proc is not None:
            if source_proc.poll() is None:
                source_proc.terminate()
                try:
                    source_proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    source_proc.kill()
                    source_proc.wait()
            if source_proc.stdout is not None:
                source_proc.stdout.close()
        if encoder_proc is not None:
            if encoder_proc.stdin is not None and not encoder_proc.stdin.closed:
                encoder_proc.stdin.close()
            try:
                status = encoder_proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                encoder_proc.kill()
                encoder_proc.wait()
                raise ProbeError("FFmpeg did not finish after stdin was closed")
            if status:
                raise ProbeError(f"FFmpeg exited with status {status}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure parec -> Python -> FFmpeg PCM capture timing.")
    parser.add_argument("--device", required=True, help="PulseAudio source; preferably AVSI's isolated null-sink monitor")
    parser.add_argument("--output", required=True, type=Path, help="New WAV output path")
    parser.add_argument("--seconds", type=float, default=40.0)
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE, help="Pipe read size in bytes (AVSI: 4096)")
    parser.add_argument("--parec", default="parec")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args(argv)
    try:
        wav_path, timing_path = capture(args.device, args.output, args.seconds,
                                        args.chunk_size, args.parec, args.ffmpeg)
    except (OSError, ValueError, ProbeError) as exc:
        print(f"parec pipeline probe failed: {exc}", file=sys.stderr)
        return 2
    print(f"PCM capture: {wav_path}")
    print(f"Timing log: {timing_path}")
    print("Path tested: parec -> frame-aligned Python relay -> FFmpeg PCM WAV")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
