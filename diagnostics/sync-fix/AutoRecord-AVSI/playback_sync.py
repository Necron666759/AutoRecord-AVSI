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

# Поправка синхронизации: на сколько мс задержать звук в готовом видео.
# Меняется переменной окружения AVSI_AV_OFFSET_MS (плюс — звук позже).
DEFAULT_AUDIO_DELAY_MS = 35
MAX_AUDIO_DELAY_MS = 500

_AD_SCRIPT = "return !!document.querySelector('.html5-video-player.ad-showing');"

# Единый владелец паузы. От обнаружения нового ролика до команды старта
# (g.held) любой play() гасится здесь же, и только _PLAY_SCRIPT (старт) или
# _RELEASE_SCRIPT (это оказался не тот ролик) снимают удержание.
# Пауза ставится через API плеера YouTube: пауза одного только <video> плееру
# неизвестна, и он возобновляет ролик сам.
_GUARD_JS = """
let g = window.__avsiGate;
if (!g) {
    g = window.__avsiGate = {previous: '', armedUntil: 0, held: false, starting: false,
                             heldAt: 0, skip: '', blocked: 0};
    g.isNew = el => {
        let data = {};
        try { data = document.querySelector('ytd-player').player_.getVideoData() || {}; }
        catch (_) {}
        const id = new URLSearchParams(location.search).get('v') || data.video_id || '';
        const src = el.currentSrc || el.src || '';
        const identity = id && src ? id + '::' + src : id || src;
        if (!identity || identity === g.previous) return false;
        const cut = g.previous.indexOf('::');
        if (cut >= 0 && id && id === g.previous.slice(0, cut)) {
            const oldSrc = g.previous.slice(cut + 2);
            return !!(src && oldSrc && src !== oldSrc && el.currentTime <= 5);
        }
        return true;
    };
    g.isAd = () => !!document.querySelector('.html5-video-player.ad-showing');
    // Вызывает метод плеера YouTube; false, если он недоступен.
    g.player = (el, name) => {
        try {
            const node = el.closest('.html5-video-player');
            const api = node.wrappedJSObject || node;
            if (typeof api[name] !== 'function') return false;
            api[name]();
            return true;
        } catch (_) { return false; }
    };
    g.pause = el => { g.player(el, 'pauseVideo'); el.pause(); };
    g.hold = () => {
        if (!g.held) { g.held = true; g.heldAt = Date.now(); g.blocked = 0; }
    };
    document.addEventListener('play', event => {
        const el = event.target;
        if (Date.now() > g.armedUntil || el !== document.querySelector('video') || g.isAd()) return;
        if (g.held) {
            g.blocked++;
        } else {
            // Только страницы ролика: превью на главной не трогаем.
            if (!/^\\/(watch|shorts\\/)/.test(location.pathname)) return;
            if ((el.currentSrc && el.currentSrc === g.skip) || !g.isNew(el)) return;
            g.hold();
        }
        g.pause(el);
    }, true);
}
"""

_HOLD_SCRIPT = _GUARD_JS + """
const el = document.querySelector('video');
if (!el) return false;
// Срок удержания - страховка: при сбое программы ролик не останется запертым.
g.hold();
g.starting = true;
g.armedUntil = Date.now() + 30000;
g.pause(el);
// Убираем элементы управления, видимые на паузе: иначе они попадут в кадр.
if (!document.getElementById('avsi-hide-ui')) {
    const style = document.createElement('style');
    style.id = 'avsi-hide-ui';
    style.textContent = '.ytp-chrome-top,.ytp-chrome-bottom,.ytp-gradient-top,'
        + '.ytp-gradient-bottom,.ytp-bezel,.ytp-pause-overlay,'
        + '.ytp-large-play-button{display:none!important}';
    document.head.appendChild(style);
}
// Лишняя перемотка на 0 с нуля стоит повторной буферизации.
if (Number.isFinite(el.duration) && el.currentTime > 0.05
        && el.currentTime <= arguments[0]) {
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
const g = window.__avsiGate;
const el = document.querySelector('video');
let blocked = 0, api = false;
if (g) { blocked = g.blocked; g.held = g.starting = false; g.armedUntil = 0; }
if (el) {
    api = !!g && g.player(el, 'playVideo');
    el.play().catch(() => {});
}
// Меню плеера скрыто только на время старта. Через секунду первое движение
// мыши или выход из полноэкранного режима (Esc) возвращает его.
if (window.__avsiRestoreUi) window.__avsiRestoreUi();
let armed = false;
const restore = () => {
    clearTimeout(timer);
    document.removeEventListener('mousemove', onMove, true);
    document.removeEventListener('fullscreenchange', onFullscreen, true);
    window.__avsiRestoreUi = null;
    const style = document.getElementById('avsi-hide-ui');
    if (style) style.remove();
};
const onMove = () => { if (armed) restore(); };
const onFullscreen = () => { if (!document.fullscreenElement) restore(); };
const timer = setTimeout(() => { armed = true; }, 1000);
document.addEventListener('mousemove', onMove, true);
document.addEventListener('fullscreenchange', onFullscreen, true);
window.__avsiRestoreUi = restore;
return {blocked: blocked, api: api};
"""

_RESTORE_SCRIPT = """
// Снимаем только незавершённый старт: ожидание следующего ролика не трогаем.
const g = window.__avsiGate;
if (g && g.starting) { g.held = g.starting = false; g.armedUntil = 0; }
if (window.__avsiRestoreUi) window.__avsiRestoreUi();
const style = document.getElementById('avsi-hide-ui');
if (style) style.remove();
"""


def is_ad_showing(session) -> bool:
    return session.execute_script(_AD_SCRIPT) is True


def hold_at_start(session) -> float:
    """Ставит ролик на паузу в начале, не дожидаясь буферизации.

    Захваты запускаются, пока плеер догружает данные. Возвращает позицию.
    """
    if not session.execute_script(_HOLD_SCRIPT, [REWIND_LIMIT_SECONDS]):
        raise RuntimeError("Не найден <video> элемент на странице.")
    state = session.execute_script(_STATE_SCRIPT)
    return float(state["currentTime"]) if state else 0.0


# --------------------------------------------------------------------------
# Быстрый старт: перехват play() прямо в странице
# --------------------------------------------------------------------------

_GATE_POLL_SECONDS = 0.02

# Обработчик ставится в фазе перехвата и ставит новый ролик на паузу в тот же
# момент, когда тот начинает играть, не дожидаясь опроса из Python.
_GATE_SCRIPT = _GUARD_JS + """
g.previous = arguments[0];
g.armedUntil = Date.now() + arguments[1];
const el = document.querySelector('video');
return {
    held: g.held,
    heldAt: g.heldAt,
    playing: !!el && !el.paused && !g.isAd() && g.isNew(el),
};
"""

_RELEASE_SCRIPT = """
const g = window.__avsiGate;
const el = document.querySelector('video');
if (g) { g.held = false; g.skip = el ? el.currentSrc : ''; }
if (el) { if (g) g.player(el, 'playVideo'); el.play().catch(() => {}); }
"""

_DISARM_SCRIPT = """
const g = window.__avsiGate;
if (g) { g.armedUntil = 0; g.held = false; }
"""


def arm_playback_gate(session, previous_identity, seconds: float = 2.0):
    return session.execute_script(
        _GATE_SCRIPT, [previous_identity or "", int(seconds * 1000)])


def wait_for_new_playback(session, previous_identity, geometry_script, is_new,
                          timeout: float = 600.0):
    """Ждёт новый ролик. Возвращает (info, host_before, host_after) или
    (None, 0.0, 0.0) по таймауту. info["_held_at"] - время перехвата."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        signal_state = arm_playback_gate(session, previous_identity) or {}
        held = bool(signal_state.get("held"))
        if held or signal_state.get("playing"):
            before = time.monotonic()
            candidate = session.execute_script(geometry_script)
            after = time.monotonic()
            if candidate is not None and candidate.get("readyState", 0) >= 1:
                fresh = is_new(candidate, previous_identity) and not is_ad_showing(session)
                if fresh and (held or not candidate.get("paused", True)):
                    if not held:
                        session.execute_script(_DISARM_SCRIPT)
                    if held:
                        candidate["_held_at"] = signal_state["heldAt"] / 1000.0
                    return candidate, before, after
                if held:
                    # Это реклама или не новый ролик: не держим его на паузе.
                    session.execute_script(_RELEASE_SCRIPT)
        time.sleep(_GATE_POLL_SECONDS)
    return None, 0.0, 0.0


_LAYOUT_SCRIPT = """
const el = document.querySelector('video');
if (!el) return null;
const r = el.getBoundingClientRect();
const full = document.fullscreenElement;
const f = full && full.getBoundingClientRect();
// true: полный экран уже действует и занимает весь монитор.
const filled = !!f && Math.abs(f.width - screen.width) <= 2
    && Math.abs(f.height - screen.height) <= 2;
return [r.left, r.top, r.width, r.height, window.mozInnerScreenX || 0,
        window.mozInnerScreenY || 0, filled];
"""


def wait_for_player_layout(session, grace: float = 0.15, timeout: float = 0.8) -> None:
    """Вместо фиксированной паузы после fullscreen: ждём, пока прямоугольник
    плеера перестанет меняться (три одинаковых замера, не раньше grace)."""
    started = time.monotonic()
    previous, same = None, 0
    while time.monotonic() - started < timeout:
        layout = session.execute_script(_LAYOUT_SCRIPT)
        same = same + 1 if layout == previous else 1
        previous = layout
        # Минимальная выдержка нужна, только пока полный экран не подтверждён
        # (запасной requestFullscreen срабатывает через 100 мс).
        confirmed = bool(layout) and layout[-1] is True
        if same >= 3 and (confirmed or time.monotonic() - started >= grace):
            return
        time.sleep(0.015 if confirmed else 0.03)


# Без анимации перехода и плашки "нажмите Esc", которая попадала бы в кадр.
FULLSCREEN_PREFS = """
user_pref("full-screen-api.transition-duration.enter", "0 0");
user_pref("full-screen-api.transition-duration.leave", "0 0");
user_pref("full-screen-api.warning.timeout", 0);
"""


def apply_fullscreen_prefs(profile_dir) -> None:
    """Дописывает настройки в user.js копии профиля (в том числе кэшированной)."""
    try:
        user_js = Path(profile_dir) / "user.js"
        current = user_js.read_text(encoding="utf-8", errors="replace") if user_js.exists() else ""
        if FULLSCREEN_PREFS not in current:
            with open(user_js, "a", encoding="utf-8") as stream:
                stream.write(FULLSCREEN_PREFS)
    except OSError as exc:
        print(f"WARNING: fullscreen prefs: {exc}", file=sys.stderr)


def wait_until_ready(session, timeout: float = 15.0) -> float:
    """Перед play(): ждёт буферизации. Возвращает, сколько секунд ждали."""
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        state = session.execute_script(_STATE_SCRIPT)
        if (state and state["paused"] and not state["seeking"]
                and state["readyState"] >= 3):
            return time.monotonic() - started
        if state and not state["paused"]:
            # YouTube может возобновить воспроизведение сам (например, при
            # переходе в полный экран): возвращаем паузу и позицию.
            hold_at_start(session)
        time.sleep(0.02)
    raise RuntimeError("YouTube не успел подготовить ролик к воспроизведению.")


def start_playback(session, timeout: float = 10.0) -> float:
    """Запускает воспроизведение. Возвращает time.time() момента команды."""
    started = time.time()
    result = session.execute_script(_PLAY_SCRIPT)
    if isinstance(result, dict):
        if not result.get("api"):
            print("WARNING: API плеера YouTube недоступен, пауза держится только на <video>.")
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
            return
        time.sleep(0.01)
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


def audio_delay_seconds() -> float:
    raw = os.environ.get("AVSI_AV_OFFSET_MS", "").strip()
    value = DEFAULT_AUDIO_DELAY_MS
    if raw:
        try:
            parsed = int(raw)
            if abs(parsed) > MAX_AUDIO_DELAY_MS:
                raise ValueError
            value = parsed
        except ValueError:
            print(f"WARNING: неверное значение AVSI_AV_OFFSET_MS: {raw}", file=sys.stderr)
    return value / 1000.0


def cut_lead_in(ffmpeg_bin: str, video: Path, play_offset: float) -> float:
    """Вырезает стоп-кадр до начала воспроизведения, без перекодирования.

    play_offset — момент команды play() на шкале видеофайла. Режем по последнему
    опорному кадру до него, поэтому содержимое ролика не теряется.
    Возвращает, сколько секунд вырезано.
    """
    result = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-t", f"{play_offset + 1:.3f}",
         "-skip_frame", "nokey", "-i", str(video),
         # setpts: в сыром файле метки равны системному времени
         "-an", "-vf", "setpts=PTS-STARTPTS,showinfo", "-f", "null", "-"],
        capture_output=True, text=True, errors="replace",
    )
    keys = [float(v) for v in re.findall(r"pts_time:\s*([0-9.]+)", result.stderr)]
    cut = max((k for k in keys if k <= play_offset), default=0.0)
    if cut <= 0:
        return 0.0
    trimmed = video.with_name(video.stem + ".cut" + video.suffix)
    subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y",
         "-ss", f"{cut + 0.001:.6f}", "-i", str(video), "-c", "copy", str(trimmed)],
        check=True,
    )
    trimmed.replace(video)
    return cut


def trim_audio_start(ffmpeg_bin: str, wav: Path, seconds: float) -> None:
    """Отрезает начало WAV; при отрицательном значении добавляет тишину."""
    if abs(seconds) <= 0.001:
        return
    adjusted = wav.with_name(wav.stem + ".sync.wav")
    command = [ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y"]
    if seconds > 0:
        command += ["-ss", f"{seconds:.6f}", "-i", str(wav), "-c:a", "copy"]
    else:
        # Тишина требует перезаписи сэмплов: сохраняем исходный PCM-формат.
        info = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-i", str(wav)],
            capture_output=True, text=True, errors="replace",
        ).stderr
        codec = re.search(r"Audio: (pcm_\w+)", info)
        if not codec:
            raise RuntimeError("Не удалось определить формат WAV.")
        command += ["-i", str(wav),
                    "-af", f"adelay={round(-seconds * 1000)}:all=1",
                    "-c:a", codec.group(1)]
    subprocess.run(command + ["-rf64", "auto", str(adjusted)], check=True)
    adjusted.replace(wav)
