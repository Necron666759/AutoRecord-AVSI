#!/usr/bin/env python3
"""Синхронный старт записи YouTube.

Ролик удерживается на паузе, пока не запустятся оба захвата, и только потом
воспроизводится. Начало аудиодорожки затем обрезается так, чтобы её нулевая
точка совпала с первым кадром видео.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

# Если пользователь сам перемотал дальше этого места, позицию не трогаем.
REWIND_LIMIT_SECONDS = 15.0

_AD_SCRIPT = "return !!document.querySelector('.html5-video-player.ad-showing');"

_HOLD_SCRIPT = """
const el = document.querySelector('video');
if (!el) return false;
el.pause();
// Убираем элементы управления, видимые на паузе: иначе они попадут в кадр.
if (!document.getElementById('avsi-hide-ui')) {
    const style = document.createElement('style');
    style.id = 'avsi-hide-ui';
    style.textContent = '.ytp-chrome-top,.ytp-chrome-bottom,.ytp-gradient-top,'
        + '.ytp-gradient-bottom,.ytp-bezel,.ytp-pause-overlay,'
        + '.ytp-large-play-button{display:none!important}';
    document.head.appendChild(style);
}
if (Number.isFinite(el.duration) && el.currentTime <= arguments[0]) {
    el.currentTime = 0;
}
return true;
"""

_STATE_SCRIPT = """
const el = document.querySelector('video');
if (!el) return null;
return {paused: !!el.paused, seeking: !!el.seeking,
        readyState: el.readyState, currentTime: Number(el.currentTime) || 0};
"""

_PLAY_SCRIPT = """
const el = document.querySelector('video');
if (el) { el.play().catch(() => {}); }
"""

_RESTORE_SCRIPT = """
const style = document.getElementById('avsi-hide-ui');
if (style) style.remove();
"""


def is_ad_showing(session) -> bool:
    return session.execute_script(_AD_SCRIPT) is True


def hold_at_start(session, timeout: float = 15.0) -> float:
    """Ставит ролик на паузу в начале и ждёт буферизации. Возвращает позицию."""
    if not session.execute_script(_HOLD_SCRIPT, [REWIND_LIMIT_SECONDS]):
        raise RuntimeError("Не найден <video> элемент на странице.")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = session.execute_script(_STATE_SCRIPT)
        if (state and state["paused"] and not state["seeking"]
                and state["readyState"] >= 3):
            return float(state["currentTime"])
        time.sleep(0.05)
    raise RuntimeError("YouTube не успел подготовить ролик к воспроизведению.")


def start_playback(session, timeout: float = 10.0) -> float:
    """Запускает воспроизведение. Возвращает time.time() момента команды."""
    started = time.time()
    session.execute_script(_PLAY_SCRIPT)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = session.execute_script(_STATE_SCRIPT)
        if state and not state["paused"]:
            return started
        time.sleep(0.05)
    raise RuntimeError("Не удалось запустить воспроизведение после паузы.")


def restore_player_ui(session) -> None:
    try:
        session.execute_script(_RESTORE_SCRIPT)
    except Exception as exc:  # очистка не должна ломать запись
        print(f"WARNING: не удалось вернуть элементы плеера ({exc}).", file=sys.stderr)


class AudioClock:
    """Оценивает, в какой момент (time.time()) был снят первый PCM-кадр."""

    def __init__(self, bytes_per_second: int):
        self.bytes_per_second = bytes_per_second
        self.total = 0
        self.t0 = None
        self.ready = threading.Event()
        self._first = None

    def feed(self, size: int, now: float | None = None) -> None:
        now = time.time() if now is None else now
        self._first = now if self._first is None else self._first
        self.total += size
        # Задержки чтения только завышают оценку, поэтому берём минимум.
        # Лишь первые секунды: дальше накапливается дрейф часов звуковой карты.
        if now - self._first <= 3.0:
            estimate = now - self.total / self.bytes_per_second
            self.t0 = estimate if self.t0 is None else min(self.t0, estimate)
        self.ready.set()


def relay_with_clock(source, sink, clock: AudioClock) -> None:
    """Перекачивает PCM parec -> ffmpeg, отмечая время поступления."""
    try:
        fd = source.fileno()
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            clock.feed(len(chunk))
            sink.write(chunk)
            sink.flush()
    except (OSError, ValueError) as exc:
        print(f"WARNING: ошибка передачи звука: {exc}", file=sys.stderr)
    finally:
        try:
            sink.close()
        except OSError:
            pass


def wait_for_video_capture(proc, path: Path, timeout: float = 8.0) -> None:
    """Ждёт, пока захват экрана действительно начнёт писать файл."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("Захват видео завершился сразу после запуска.")
        if path.exists() and path.stat().st_size > 0:
            time.sleep(0.2)
            return
        time.sleep(0.05)
    print("WARNING: захват видео долго не пишет файл; продолжаю.", file=sys.stderr)


def video_start_time(ffmpeg_bin: str, path: Path, spawned_at: float) -> float:
    """Время первого кадра. x11grab с -copyts сохраняет системное время в файле;
    если его нет (wf-recorder), используется момент запуска процесса."""
    result = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-i", str(path)],
        capture_output=True, text=True, errors="replace",
    )
    match = re.search(r"start:\s*([0-9]+\.[0-9]+)", result.stderr)
    if match and abs(float(match.group(1)) - spawned_at) < 60:
        return float(match.group(1))
    print("WARNING: время первого кадра неизвестно; синхронизация приблизительная.",
          file=sys.stderr)
    return spawned_at


def trim_audio_start(ffmpeg_bin: str, wav: Path, seconds: float) -> None:
    """Отрезает начало WAV без перекодирования."""
    if seconds <= 0.001:
        return
    trimmed = wav.with_name(wav.stem + ".sync.wav")
    subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y",
         "-ss", f"{seconds:.6f}", "-i", str(wav),
         "-c:a", "copy", "-rf64", "auto", str(trimmed)],
        check=True,
    )
    trimmed.replace(wav)
