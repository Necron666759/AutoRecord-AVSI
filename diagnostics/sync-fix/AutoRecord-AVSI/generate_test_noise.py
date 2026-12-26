#!/usr/bin/env python3
"""Generate a deterministic 24-bit PCM white-noise track for capture testing.

The default track contains a quiet fade-in, several steady noise levels, and
a gradual fade-out. It is a standalone diagnostic utility and is not used by
the normal AutoRecord recording pipeline.
"""
from __future__ import annotations

import argparse
import math
import random
import sys
import wave
from pathlib import Path
from typing import Sequence


DEFAULT_LEVELS = (0.02, 0.08, 0.25, 0.50, 0.15)
DEFAULT_SAMPLE_RATE = 96_000
DEFAULT_CHANNELS = 2
SAMPLE_WIDTH = 3
MAX_SAMPLE = (1 << 23) - 1
MIN_CHANNELS = 1
MAX_CHANNELS = 8
WRITE_BLOCK_FRAMES = 4096


def parse_levels(value: str) -> tuple[float, ...]:
    """Parse comma-separated peak amplitudes expressed as fractions of full scale."""
    try:
        levels = tuple(float(part.strip()) for part in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("levels must be comma-separated numbers") from exc

    if not levels:
        raise argparse.ArgumentTypeError("at least one noise level is required")
    if any(not math.isfinite(level) or not 0.0 <= level <= 1.0 for level in levels):
        raise argparse.ArgumentTypeError("each noise level must be between 0.0 and 1.0")
    return levels


def _validate_settings(
    duration: float,
    sample_rate: int,
    channels: int,
    levels: Sequence[float],
    fade_in: float,
    fade_out: float,
) -> None:
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("duration must be a positive finite number")
    if isinstance(sample_rate, bool) or sample_rate <= 0:
        raise ValueError("sample_rate must be a positive integer")
    if isinstance(channels, bool) or not MIN_CHANNELS <= channels <= MAX_CHANNELS:
        raise ValueError(f"channels must be between {MIN_CHANNELS} and {MAX_CHANNELS}")
    if not levels:
        raise ValueError("at least one noise level is required")
    if any(not math.isfinite(level) or not 0.0 <= level <= 1.0 for level in levels):
        raise ValueError("each noise level must be between 0.0 and 1.0")
    if not math.isfinite(fade_in) or fade_in < 0:
        raise ValueError("fade_in must be a finite non-negative number")
    if not math.isfinite(fade_out) or fade_out < 0:
        raise ValueError("fade_out must be a finite non-negative number")
    if fade_in + fade_out >= duration:
        raise ValueError("fade_in and fade_out must leave time for the level sections")


def _level_at(
    elapsed: float,
    duration: float,
    levels: Sequence[float],
    fade_in: float,
    fade_out: float,
) -> float:
    """Return the linear amplitude envelope at one sample position."""
    if fade_in and elapsed < fade_in:
        return levels[0] * (elapsed / fade_in)

    fade_out_start = duration - fade_out
    if fade_out and elapsed >= fade_out_start:
        return levels[-1] * max(0.0, (duration - elapsed) / fade_out)

    section_duration = (duration - fade_in - fade_out) / len(levels)
    section = int((elapsed - fade_in) / section_duration)
    section = min(max(section, 0), len(levels) - 1)
    return levels[section]


def generate_test_noise(
    output: str | Path,
    *,
    duration: float = 30.0,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    channels: int = DEFAULT_CHANNELS,
    levels: Sequence[float] = DEFAULT_LEVELS,
    fade_in: float = 3.0,
    fade_out: float = 5.0,
    seed: int = 20261224,
) -> Path:
    """Write deterministic 24-bit PCM white noise and return the output path.

    Levels are peak amplitudes as fractions of full scale, not dBFS or LUFS.
    Each channel receives an independent white-noise sequence.
    Existing files are never overwritten.
    """
    _validate_settings(duration, sample_rate, channels, levels, fade_in, fade_out)

    output_path = Path(output)
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    frame_count = round(duration * sample_rate)
    actual_duration = frame_count / sample_rate
    rng = random.Random(seed)
    scale = float(MAX_SAMPLE)
    frame_size = channels * SAMPLE_WIDTH

    with wave.open(str(output_path), "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(SAMPLE_WIDTH)
        wav_file.setframerate(sample_rate)

        for first_frame in range(0, frame_count, WRITE_BLOCK_FRAMES):
            block_frames = min(WRITE_BLOCK_FRAMES, frame_count - first_frame)
            pcm = bytearray(block_frames * frame_size)
            offset = 0

            for frame_index in range(first_frame, first_frame + block_frames):
                elapsed = frame_index / sample_rate
                amplitude = _level_at(
                    elapsed, actual_duration, levels, fade_in, fade_out
                )
                if amplitude == 0.0:
                    pcm[offset:offset + frame_size] = bytes(frame_size)
                    offset += frame_size
                    continue

                peak = amplitude * scale
                for _ in range(channels):
                    noise = rng.random() * 2.0 - 1.0
                    sample = int(noise * peak)
                    pcm[offset:offset + SAMPLE_WIDTH] = sample.to_bytes(
                        SAMPLE_WIDTH, byteorder="little", signed=True
                    )
                    offset += SAMPLE_WIDTH

            wav_file.writeframesraw(pcm)

    return output_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Generate a deterministic 96kHz/24-bit stereo white-noise WAV "
            "with configurable levels, fade-in and fade-out."
        )
    )
    parser.add_argument(
        "--output", type=Path, default=Path("avsi-test-white-noise.wav"),
        help="new WAV output path (default: ./avsi-test-white-noise.wav)",
    )
    parser.add_argument("--seconds", type=float, default=30.0, help="track duration (default: 30)")
    parser.add_argument("--sample-rate", type=int, default=DEFAULT_SAMPLE_RATE)
    parser.add_argument("--channels", type=int, default=DEFAULT_CHANNELS)
    parser.add_argument(
        "--levels", type=parse_levels, default=DEFAULT_LEVELS,
        metavar="L1,L2,...",
        help="peak levels from 0.0 to 1.0; sections share the time between fades "
             "(default: 0.02,0.08,0.25,0.50,0.15)",
    )
    parser.add_argument("--fade-in", type=float, default=3.0, help="fade-in duration in seconds")
    parser.add_argument("--fade-out", type=float, default=5.0, help="fade-out duration in seconds")
    parser.add_argument("--seed", type=int, default=20261224, help="random seed (default: 20261224)")
    args = parser.parse_args(argv)

    try:
        output = generate_test_noise(
            args.output,
            duration=args.seconds,
            sample_rate=args.sample_rate,
            channels=args.channels,
            levels=args.levels,
            fade_in=args.fade_in,
            fade_out=args.fade_out,
            seed=args.seed,
        )
    except (OSError, ValueError) as exc:
        print(f"Test-noise generation failed: {exc}", file=sys.stderr)
        return 2

    frames = round(args.seconds * args.sample_rate)
    print(f"Test audio: {output}")
    print(f"Format: {args.sample_rate} Hz, 24-bit PCM, {args.channels} channel(s)")
    print(f"Duration: {frames / args.sample_rate:.3f} seconds ({frames} frames)")
    print("Peak levels (full-scale fractions): " + ", ".join(f"{level:g}" for level in args.levels))
    print(f"Fade-in: {args.fade_in:g} s; fade-out: {args.fade_out:g} s; seed: {args.seed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
