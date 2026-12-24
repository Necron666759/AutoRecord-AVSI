#!/usr/bin/env python3
"""Sample-frame-accurate WAV boundary helpers for captured PCM audio."""
from __future__ import annotations

import math
import os
import tempfile
import wave
from pathlib import Path


def timestamp_to_frame_index(timestamp: float, stream_start_timestamp: float, sample_rate: int) -> int:
    """Map a monotonic timestamp to the nearest PCM frame from stream start.

    Timestamps must share the same monotonic clock domain. Half-frame ties are
    rounded forward (rather than Python's bankers' rounding), making the rule
    deterministic across platforms.
    """
    if not math.isfinite(timestamp) or not math.isfinite(stream_start_timestamp):
        raise ValueError("timestamps must be finite")
    if isinstance(sample_rate, bool) or not isinstance(sample_rate, int) or sample_rate <= 0:
        raise ValueError("sample_rate must be a positive integer")
    offset_frames = (timestamp - stream_start_timestamp) * sample_rate
    if offset_frames <= 0:
        return 0
    return math.floor(offset_frames + 0.5)


def trim_wav_frames(path: str | Path, start_frame: int, end_frame: int | None = None) -> int:
    """Trim a PCM WAV in-place to [start_frame, end_frame), returning frames kept.

    Whole interleaved frames are preserved, so channel/sample boundaries cannot
    be split. The rewrite is streamed to a temporary sibling and atomically
    replaces the original only after a complete, valid WAV has been written.
    """
    wav_path = Path(path)
    if isinstance(start_frame, bool) or not isinstance(start_frame, int) or start_frame < 0:
        raise ValueError("start_frame must be a non-negative integer")
    if end_frame is not None and (
        isinstance(end_frame, bool) or not isinstance(end_frame, int) or end_frame < 0
    ):
        raise ValueError("end_frame must be a non-negative integer or None")

    temp_name = None
    try:
        with wave.open(str(wav_path), "rb") as source:
            params = source.getparams()
            if params.comptype != "NONE":
                raise ValueError("only uncompressed PCM WAV is supported")
            total_frames = params.nframes
            stop = total_frames if end_frame is None else min(end_frame, total_frames)
            start = min(start_frame, total_frames)
            if stop < start:
                raise ValueError("end_frame must not precede start_frame")
            kept = stop - start
            fd, temp_name = tempfile.mkstemp(
                prefix=f".{wav_path.name}.", suffix=".tmp", dir=str(wav_path.parent)
            )
            os.close(fd)
            frame_size = params.nchannels * params.sampwidth
            with wave.open(temp_name, "wb") as target:
                target.setparams(params._replace(nframes=0))
                source.setpos(start)
                remaining = kept
                chunk_frames = max(1, min(65536, 1_048_576 // max(1, frame_size)))
                while remaining:
                    count = min(remaining, chunk_frames)
                    data = source.readframes(count)
                    expected = count * frame_size
                    if len(data) != expected:
                        raise wave.Error("truncated PCM data while trimming WAV")
                    target.writeframesraw(data)
                    remaining -= count
                target.writeframes(b"")
        os.replace(temp_name, wav_path)
        temp_name = None
        return kept
    finally:
        if temp_name is not None:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
