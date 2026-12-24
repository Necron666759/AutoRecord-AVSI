#!/usr/bin/env python3
"""Measure PulseAudio null-sink monitor readiness before and during playback."""
from __future__ import annotations

import math
import os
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


def make_tone(path: Path, duration=1.5, rate=48000):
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

        parec = None
        paplay = None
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

            # Attach before playback: this models a prestarted AVSI capture.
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
                "Idle monitor readiness:",
                f"first_data_s={idle_elapsed!r}",
                f"nonzero_before_playback={idle_nonzero is not None}",
                f"bytes={idle_bytes}",
                flush=True,
            )

            tone = root / "stimulus.wav"
            make_tone(tone)
            paplay_started = time.monotonic()
            paplay = subprocess.Popen([
                "paplay", f"--device={capture_sink}", str(tone),
            ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            first_data, first_nonzero, captured_bytes = read_until_nonzero(
                parec.stdout, timeout=4.0,
            )
            _, paplay_error = paplay.communicate(timeout=5)
            if paplay.returncode != 0:
                raise RuntimeError(
                    f"paplay failed ({paplay.returncode}): "
                    f"{paplay_error.decode(errors='replace')}"
                )
            first_data_after_play = (
                first_data - paplay_started if first_data is not None else None
            )
            first_nonzero_after_play = (
                first_nonzero - paplay_started if first_nonzero is not None else None
            )
            print(
                "Prestarted parec stimulus response:",
                f"first_data_after_paplay_s={first_data_after_play!r}",
                f"first_nonzero_after_paplay_s={first_nonzero_after_play!r}",
                f"captured_bytes={captured_bytes}",
                flush=True,
            )
            if first_nonzero_after_play is None:
                raise AssertionError(
                    "parec did not capture nonzero PCM from synthetic playback "
                    "within 4 seconds"
                )
            print("RESULT: PASS — synthetic PCM reached the prestarted monitor capture")
        finally:
            for process in (paplay, parec):
                if process is not None and process.poll() is None:
                    process.send_signal(signal.SIGINT)
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=2)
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
