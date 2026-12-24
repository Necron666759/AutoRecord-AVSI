#!/usr/bin/env python3
"""Measure PulseAudio monitor readiness before and after sink-input routing."""
from __future__ import annotations

import math
import os
import re
import select
import signal
import struct
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path


def run(command, env, *, timeout=10, check=True):
    return subprocess.run(
        command, env=env, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, timeout=timeout, check=check,
    )


def wait_for_server(env, daemon, log_path, timeout=10.0):
    deadline = time.monotonic() + timeout
    last_error = ""
    while time.monotonic() < deadline:
        if daemon.poll() is not None:
            raise RuntimeError(
                f"PulseAudio exited with {daemon.returncode}: "
                f"{log_path.read_text(errors='replace')}"
            )
        result = run(["pactl", "info"], env, check=False)
        if result.returncode == 0:
            return
        last_error = result.stderr.strip()
        time.sleep(0.1)
    raise RuntimeError(
        f"PulseAudio server did not become ready: {last_error}\n"
        f"Daemon log:\n{log_path.read_text(errors='replace')}"
    )


def make_tone(path: Path, duration=2.5, rate=48000):
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        frames = bytearray()
        for index in range(int(duration * rate)):
            sample = int(6000 * math.sin(2 * math.pi * 440 * index / rate))
            frames.extend(struct.pack("<hh", sample, sample))
        wav.writeframes(frames)


def read_until_nonzero(stream, timeout):
    fd = stream.fileno()
    deadline = time.monotonic() + timeout
    first_data_seconds = None
    total_bytes = 0
    while time.monotonic() < deadline:
        ready, _, _ = select.select([fd], [], [], max(0.0, deadline - time.monotonic()))
        if not ready:
            break
        chunk = os.read(fd, 65536)
        if not chunk:
            break
        if first_data_seconds is None:
            first_data_seconds = time.monotonic()
        total_bytes += len(chunk)
        if any(chunk):
            return first_data_seconds, time.monotonic(), total_bytes
    return first_data_seconds, None, total_bytes


def find_paplay_sink_input(env, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        listing = run(["pactl", "list", "sink-inputs"], env).stdout
        for block in re.split(r"(?=Sink Input #)", listing):
            if (
                "application.process.binary = \"paplay\"" in block
                or "application.name = \"paplay\"" in block
            ):
                match = re.search(r"Sink Input #(\d+)", block)
                if match:
                    return match.group(1)
        time.sleep(0.01)
    raise RuntimeError("Could not find paplay sink-input in PulseAudio")


def stop_process(process):
    if process is not None and process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)


def main():
    with tempfile.TemporaryDirectory(prefix="avsi-pulse-probe-") as temp:
        root = Path(temp)
        runtime = root / "runtime"
        pulse_runtime = runtime / "pulse"
        pulse_runtime.mkdir(parents=True)
        runtime.chmod(0o700)

        env = os.environ.copy()
        env["XDG_RUNTIME_DIR"] = str(runtime)
        env["PULSE_RUNTIME_PATH"] = str(pulse_runtime)
        env["PULSE_SERVER"] = f"unix:{pulse_runtime / 'native'}"

        log_path = root / "pulseaudio.log"
        daemon_log = log_path.open("w", encoding="utf-8")
        daemon = subprocess.Popen([
            "pulseaudio", "--daemonize=no", "--exit-idle-time=-1",
            "--use-pid-file=no", "--log-target=stderr",
        ], env=env, stdout=daemon_log, stderr=subprocess.STDOUT, start_new_session=True)

        parec = paplay = None
        module_ids = []
        try:
            wait_for_server(env, daemon, log_path)
            capture_sink = "avsi_probe_capture"
            output_sink = "avsi_probe_output"
            module_ids.append(run([
                "pactl", "load-module", "module-null-sink",
                f"sink_name={capture_sink}",
                "sink_properties=device.description=AVSIProbeCapture",
            ], env).stdout.strip())
            module_ids.append(run([
                "pactl", "load-module", "module-null-sink",
                f"sink_name={output_sink}",
                "sink_properties=device.description=AVSIProbeOutput",
            ], env).stdout.strip())
            module_ids.append(run([
                "pactl", "load-module", "module-loopback",
                f"source={capture_sink}.monitor",
                f"sink={output_sink}",
                "latency_msec=20",
            ], env).stdout.strip())

            source = f"{capture_sink}.monitor"
            print("PulseAudio:", run(["pactl", "info"], env).stdout.splitlines()[0])
            print("Capture source:", source)
            print("Loopback: capture monitor -> independent null output sink")

            tone = root / "stimulus.wav"
            make_tone(tone)

            # Experiment 1: parec attaches while monitor has no sink-input.
            parec = subprocess.Popen([
                "parec", "--device", source, "--raw",
                "--format=s16le", "--rate=48000", "--channels=2",
            ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
            idle_started = time.monotonic()
            idle_first, idle_nonzero, idle_bytes = read_until_nonzero(
                parec.stdout, timeout=1.5,
            )
            idle_elapsed = idle_first - idle_started if idle_first is not None else None
            print(
                "Idle monitor:",
                f"first_data_s={idle_elapsed!r}",
                f"nonzero_before_playback={idle_nonzero is not None}",
                f"bytes={idle_bytes}",
                flush=True,
            )

            # Direct route baseline: playback is created on the capture sink.
            direct_started = time.monotonic()
            paplay = subprocess.Popen([
                "paplay", f"--device={capture_sink}", str(tone),
            ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            direct_first, direct_nonzero, direct_bytes = read_until_nonzero(
                parec.stdout, timeout=4.0,
            )
            _, paplay_error = paplay.communicate(timeout=5)
            if paplay.returncode != 0:
                raise RuntimeError(
                    f"direct paplay failed ({paplay.returncode}): "
                    f"{paplay_error.decode(errors='replace')}"
                )
            direct_latency = (
                direct_nonzero - direct_started if direct_nonzero is not None else None
            )
            print(
                "Direct route:",
                f"first_nonzero_after_paplay_s={direct_latency!r}",
                f"bytes={direct_bytes}",
                flush=True,
            )
            if direct_nonzero is None:
                raise AssertionError("Direct playback produced no nonzero monitor PCM")
            stop_process(parec)
            parec = None

            # Experiment 2: mimic Firefox initially playing on the ordinary sink,
            # then being moved by AVSI's router to its isolated capture sink.
            parec = subprocess.Popen([
                "parec", "--device", source, "--raw",
                "--format=s16le", "--rate=48000", "--channels=2",
            ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
            paplay_started = time.monotonic()
            paplay = subprocess.Popen([
                "paplay", f"--device={output_sink}", str(tone),
            ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            sink_input = find_paplay_sink_input(env)
            # Simulate the periodic router discovering the new Firefox stream.
            time.sleep(0.5)
            move_started = time.monotonic()
            run(["pactl", "move-sink-input", sink_input, capture_sink], env)
            move_completed = time.monotonic()
            moved_first, moved_nonzero, moved_bytes = read_until_nonzero(
                parec.stdout, timeout=3.0,
            )
            _, moved_paplay_error = paplay.communicate(timeout=5)
            if paplay.returncode != 0:
                raise RuntimeError(
                    f"routed paplay failed ({paplay.returncode}): "
                    f"{moved_paplay_error.decode(errors='replace')}"
                )
            after_move = (
                moved_nonzero - move_completed if moved_nonzero is not None else None
            )
            print(
                "Delayed sink-input move:",
                f"paplay_to_move_s={move_started - paplay_started:.6f}",
                f"move_command_s={move_completed - move_started:.6f}",
                f"first_nonzero_after_move_s={after_move!r}",
                f"bytes={moved_bytes}",
                flush=True,
            )
            if after_move is None:
                raise AssertionError("Moved paplay stream produced no monitor PCM")
            print("RESULT: PASS — direct and delayed-routing paths both captured synthetic PCM")
        finally:
            stop_process(paplay)
            stop_process(parec)
            for module_id in reversed(module_ids):
                if module_id:
                    run(["pactl", "unload-module", module_id], env, check=False)
            run(["pulseaudio", "-k"], env, check=False)
            if daemon.poll() is None:
                daemon.terminate()
                try:
                    daemon.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    daemon.kill()
                    daemon.wait(timeout=2)
            daemon_log.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"PulseAudio integration probe failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
