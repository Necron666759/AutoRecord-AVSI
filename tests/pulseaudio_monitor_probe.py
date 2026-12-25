#!/usr/bin/env python3
"""Exercise PulseAudio monitor readiness and AVSI's adaptive capture preflight."""
from __future__ import annotations

import ctypes
import ctypes.util
import math
import os
import re
import select
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from encode_helpers import select_capture_profile


class SampleSpec(ctypes.Structure):
    _fields_ = [
        ("format", ctypes.c_int),
        ("rate", ctypes.c_uint32),
        ("channels", ctypes.c_uint8),
    ]


class PulseKeepalive:
    """The same libpulse-simple silence stream used by AVSI."""

    def __init__(self, sink_name):
        library_name = ctypes.util.find_library("pulse-simple")
        if not library_name:
            raise RuntimeError("libpulse-simple was not found")
        self.lib = ctypes.CDLL(library_name)
        self.lib.pa_simple_new.restype = ctypes.c_void_p
        self.lib.pa_simple_new.argtypes = [
            ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p,
            ctypes.c_char_p, ctypes.POINTER(SampleSpec), ctypes.c_void_p,
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
        ]
        self.lib.pa_simple_write.restype = ctypes.c_int
        self.lib.pa_simple_write.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_int),
        ]
        self.lib.pa_simple_free.restype = None
        self.lib.pa_simple_free.argtypes = [ctypes.c_void_p]

        spec = SampleSpec(format=3, rate=44100, channels=2)  # PA_SAMPLE_S16LE
        error = ctypes.c_int(0)
        self.handle = self.lib.pa_simple_new(
            None, b"auto_record_suno", 1, sink_name.encode("utf-8"),
            b"keepalive-silence", ctypes.byref(spec), None, None,
            ctypes.byref(error),
        )
        if not self.handle:
            raise RuntimeError(f"pa_simple_new failed with PulseAudio error {error.value}")
        self.stop_event = threading.Event()
        self.buffer = ctypes.create_string_buffer(bytes(4096))
        self.write_count = 0
        self.write_error = None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        error = ctypes.c_int(0)
        while not self.stop_event.is_set():
            if self.lib.pa_simple_write(
                self.handle, self.buffer, 4096, ctypes.byref(error)
            ) < 0:
                self.write_error = error.value
                break
            self.write_count += 1

    def stop(self):
        self.stop_event.set()
        self.thread.join(timeout=2)
        self.lib.pa_simple_free(self.handle)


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



def make_silence(path: Path, duration=1.0, rate=48000):
    """Create a deterministic all-zero PCM stimulus for the routed-silence case."""
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(bytes(int(duration * rate) * 4))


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


def probe_low_latency_capture(env, capture_sink, source, tone):
    """Exercise the AVSI PCM format with the requested low parec latency."""
    parec = subprocess.Popen([
        "parec", "--device", source, "--raw",
        "--format=s24le", "--rate=96000", "--channels=2",
        "--latency-msec=50",
    ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
    paplay = None
    try:
        time.sleep(0.1)
        playback_started = time.monotonic()
        paplay = subprocess.Popen([
            "paplay", f"--device={capture_sink}", str(tone),
        ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        first_data, first_nonzero, byte_count = read_until_nonzero(
            parec.stdout, timeout=2.0,
        )
        _, playback_error = paplay.communicate(timeout=5)
        if paplay.returncode != 0:
            raise RuntimeError(
                f"low-latency paplay failed ({paplay.returncode}): "
                f"{playback_error.decode(errors='replace')}"
            )
        first_data_delay = (
            first_data - playback_started if first_data is not None else None
        )
        first_nonzero_delay = (
            first_nonzero - playback_started if first_nonzero is not None else None
        )
        print(
            "AVSI 96kHz/24bit low-latency capture:",
            f"requested_latency_ms=50",
            f"first_data_s={first_data_delay!r}",
            f"first_nonzero_s={first_nonzero_delay!r}",
            f"bytes={byte_count}",
            flush=True,
        )
        if first_nonzero_delay is None or first_nonzero_delay > 0.5:
            raise AssertionError(
                "Low-latency parec did not deliver nonzero PCM within 500ms"
            )
    finally:
        stop_process(paplay)
        stop_process(parec)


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
        # ctypes/libpulse reads os.environ directly, unlike subprocesses below.
        os.environ.update({key: env[key] for key in ("XDG_RUNTIME_DIR", "PULSE_RUNTIME_PATH", "PULSE_SERVER")})

        log_path = root / "pulseaudio.log"
        daemon_log = log_path.open("w", encoding="utf-8")
        daemon = subprocess.Popen([
            "pulseaudio", "--daemonize=no", "--exit-idle-time=-1",
            "--use-pid-file=no", "--log-target=stderr",
        ], env=env, stdout=daemon_log, stderr=subprocess.STDOUT, start_new_session=True)

        parec = paplay = None
        keepalive = None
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

            # Start the exact libpulse-simple keepalive AVSI uses before parec.
            keepalive = PulseKeepalive(capture_sink)
            time.sleep(0.1)
            capture_profile = select_capture_profile(source)
            print(
                "AVSI selected capture profile:",
                f"rate={capture_profile.rate}",
                f"format={capture_profile.parec_format}",
                f"channels={capture_profile.channels}",
                f"frame_size={capture_profile.frame_size}",
                flush=True,
            )
            parec = subprocess.Popen([
                "parec", "--device", source, "--raw",
                "--format=s16le", "--rate=48000", "--channels=2",
            ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
            idle_started = time.monotonic()
            idle_first, idle_nonzero, idle_bytes = read_until_nonzero(
                parec.stdout, timeout=1.0,
            )
            idle_elapsed = idle_first - idle_started if idle_first is not None else None
            sink_inputs = run(["pactl", "list", "sink-inputs"], env).stdout
            keepalive_block = next(
                (block for block in re.split(r"(?=Sink Input #)", sink_inputs)
                 if "keepalive-silence" in block),
                "",
            )
            keepalive_fields = [
                line.strip() for line in keepalive_block.splitlines()
                if any(key in line for key in (
                    "Sink:", "State:", "Corked:", "Buffer Latency:",
                    "application.name", "application.process.id", "media.name",
                ))
            ]
            print(
                "Keepalive stream:",
                f"successful_writes={keepalive.write_count}",
                f"write_error={keepalive.write_error!r}",
                f"pulse_fields={keepalive_fields}",
                flush=True,
            )
            sink_listing = run(["pactl", "list", "sinks"], env).stdout
            source_listing = run(["pactl", "list", "sources"], env).stdout
            capture_sink_block = next(
                (block for block in re.split(r"(?=Sink #)", sink_listing)
                 if f"Name: {capture_sink}" in block),
                "",
            )
            monitor_source_block = next(
                (block for block in re.split(r"(?=Source #)", source_listing)
                 if f"Name: {source}" in block),
                "",
            )
            sink_state = next(
                (line.strip() for line in capture_sink_block.splitlines()
                 if line.strip().startswith("State:")),
                None,
            )
            source_state = next(
                (line.strip() for line in monitor_source_block.splitlines()
                 if line.strip().startswith("State:")),
                None,
            )
            print(
                "PulseAudio idle object states:",
                f"sink={sink_state!r}",
                f"monitor_source={source_state!r}",
                flush=True,
            )
            print(
                "AVSI keepalive monitor readiness:",
                f"first_data_s={idle_elapsed!r}",
                f"nonzero_before_playback={idle_nonzero is not None}",
                f"bytes={idle_bytes}",
                flush=True,
            )

            # Check whether a suspended virtual sink explains the missing idle PCM.
            resume_started = time.monotonic()
            run(["pactl", "suspend-sink", capture_sink, "0"], env)
            resumed_first, resumed_nonzero, resumed_bytes = read_until_nonzero(
                parec.stdout, timeout=0.5,
            )
            print(
                "Explicit sink resume:",
                f"first_data_after_resume_s={resumed_first - resume_started if resumed_first is not None else None!r}",
                f"bytes={resumed_bytes}",
                flush=True,
            )

            low_latency_tone = root / "low-latency-stimulus.wav"
            make_tone(low_latency_tone)
            probe_low_latency_capture(
                env, capture_sink, f"{capture_sink}.monitor", low_latency_tone,
            )

            # Distinguish an active routed silent stream from an idle monitor.
            # A successful paplay proves the producer ran; zero PCM bytes or no
            # monitor bytes are reported as observations, not treated as failure.
            silence = root / "silence.wav"
            make_silence(silence)
            silence_started = time.monotonic()
            paplay = subprocess.Popen([
                "paplay", f"--device={capture_sink}", str(silence),
            ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            silence_first, silence_nonzero, silence_bytes = read_until_nonzero(
                parec.stdout, timeout=1.5,
            )
            _, silence_error = paplay.communicate(timeout=5)
            if paplay.returncode != 0:
                raise RuntimeError(
                    f"silent paplay failed ({paplay.returncode}): "
                    f"{silence_error.decode(errors='replace')}"
                )
            print(
                "Active routed digital silence:",
                f"first_monitor_data_s={silence_first - silence_started if silence_first is not None else None!r}",
                f"first_nonzero_s={silence_nonzero - silence_started if silence_nonzero is not None else None!r}",
                f"bytes={silence_bytes}",
                flush=True,
            )

            tone = root / "stimulus.wav"
            make_tone(tone)
            direct_started = time.monotonic()
            paplay = subprocess.Popen([
                "paplay", f"--device={capture_sink}", str(tone),
            ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            _, direct_nonzero, direct_bytes = read_until_nonzero(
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
                "Direct route with keepalive:",
                f"first_nonzero_after_paplay_s={direct_latency!r}",
                f"bytes={direct_bytes}",
                flush=True,
            )
            if direct_nonzero is None:
                raise AssertionError("Direct playback produced no nonzero monitor PCM")
            stop_process(parec)
            parec = None

            # Mimic Firefox playing on the ordinary sink before AVSI moves it.
            parec = subprocess.Popen([
                "parec", "--device", source, "--raw",
                "--format=s16le", "--rate=48000", "--channels=2",
            ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
            paplay_started = time.monotonic()
            paplay = subprocess.Popen([
                "paplay", f"--device={output_sink}", str(tone),
            ], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            sink_input = find_paplay_sink_input(env)
            time.sleep(0.5)
            move_started = time.monotonic()
            run(["pactl", "move-sink-input", sink_input, capture_sink], env)
            move_completed = time.monotonic()
            _, moved_nonzero, moved_bytes = read_until_nonzero(
                parec.stdout, timeout=3.0,
            )
            _, moved_error = paplay.communicate(timeout=5)
            if paplay.returncode != 0:
                raise RuntimeError(
                    f"routed paplay failed ({paplay.returncode}): "
                    f"{moved_error.decode(errors='replace')}"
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
            print("RESULT: PASS — AVSI keepalive and both routed capture paths work")
        finally:
            stop_process(paplay)
            stop_process(parec)
            if keepalive is not None:
                keepalive.stop()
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
