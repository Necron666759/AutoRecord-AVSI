#!/usr/bin/env python3
"""
auto_record_youtube.py

Аналог auto_record_suno.py для YouTube: та же схема запуска второго
изолированного Firefox через geckodriver и та же изоляция звука
(FirefoxAudioIsolator), но добавлена запись ВИДЕО через захват экрана
(x11grab под X11, wf-recorder под Wayland — см. screen_capture.py),
синхронно с звуком, и кодирование в выбранный пользователем
видео-контейнер (mp4/mkv/webm/avi/mov/flv/3gp) или, если выбран
audio-контейнер — запись только звука (без видео вообще), как в Suno.

Специально НЕ дублирует код запуска Firefox/изоляции звука — импортирует
эти функции и классы напрямую из auto_record_suno.py (файл должен
лежать рядом). Это гарантирует, что оба бэкенда используют одну и ту же
проверенную логику для этой части.

--------------------------------------------------------------------
ВАЖНОЕ ОГРАНИЧЕНИЕ (прочитайте перед использованием):
--------------------------------------------------------------------
Запись видео сделана через захват экрана (x11grab под X11, wf-recorder
под Wayland), а не через перехват самого видеопотока YouTube. Это
значит: скрипт записывает то, что
ФИЗИЧЕСКИ ОТОБРАЖАЕТСЯ на экране в области плеера — в тех же пикселях,
в которых показывает Firefox. Если окно/плеер маленький, а YouTube отдаёт
видео в 1080p/4K — на экране оно всё равно отрисовывается в размер
плеера, и захват экрана физически не может "восстановить" пиксели,
которых на экране никогда не было.

Поэтому для реально максимального качества:
  - Скрипт САМ по возможности разворачивает окно Firefox на весь экран
    (WebDriver "maximize window") и пытается перевести видео в
    полноэкранный режим плеера перед записью.
  - Если это не удалось (нет прав на fullscreen без жеста пользователя
    и т.п.) — скрипт печатает ПРЕДУПРЕЖДЕНИЕ с фактическим разрешением
    захвата против нативного разрешения видео (videoWidth/videoHeight),
    чтобы вы это увидели и могли вручную развернуть плеер на весь экран
    перед записью.

Поддерживает и X11, и Wayland: под X11 (в т.ч. XWayland) захват идёт как
раньше через ffmpeg x11grab; под Wayland — через 'wf-recorder' (работает
без диалога портала на wlroots-композиторах: Sway, Hyprland, River,
Wayfire и т.п.; нужно установить его отдельно, см. screen_capture.py).
Бэкенд выбирается автоматически (по XDG_SESSION_TYPE/WAYLAND_DISPLAY) или
явно флагом --display-server {auto,x11,wayland}. На GNOME/KDE Wayland
(без wlroots) wf-recorder не работает — там либо запускайте с
--display-server x11 (обычно работает через XWayland), либо пишите
только звук.

Пауза/продолжение (как это физически бесшовно сделано для Suno в
RecordingGate) для видео сознательно НЕ реализована: гейтинг видео на
уровне отдельных кадров экрана намного сложнее и рискует рассинхроном
звука с видео, что хуже, чем просто включить в запись короткие паузы.
Для youtube запись идёт от начала воспроизведения до события 'ended'
целиком, без вырезания пауз.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import struct
import sys
import threading
import time
import wave
from pathlib import Path

# --- переиспользуем проверенную логику запуска Firefox/изоляции звука ---
from auto_record_suno import (
    ensure_geckodriver,           # noqa: F401 (used indirectly via GeckoSession)
    resolve_firefox_launch_plan,
    clear_firefox_cache,
    cleanup_autorecord_firefox_profiles,
    GeckoSession,
    FirefoxAudioIsolator,
    get_descendant_pids,
    ensure_parec,
    get_default_sink_name,
    list_audio_devices,
    navigate_with_retry,
    wait_for_internet,
    _looks_like_network_error,
    sanitize_filename,
    start_silence_keepalive,
    resolve_ffmpeg_bin as resolve_ffmpeg_bin_audio,
    resolve_ffmpeg_bin_for_encoder,
    _ffmpeg_has_encoder,
    ensure_ffmpeg_with_mp3,
)
from format_options import (
    RAW_CAPTURE_RATE,
    RAW_CAPTURE_WAV_CODEC,
    RAW_CAPTURE_CANDIDATES,
    FFMPEG_MUXER_NAME,
    compatible_audio_choices,
    get_container,
)
from encode_helpers import (
    parec_raw_capture_args,
    ffmpeg_raw_wav_args,
    encode_final_audio,
    output_suffix_for_container,
    resolve_video_mux_audio_args,
    select_capture_profile,
)
from screen_capture import start_video_capture
from playback_sync import (
    AudioClock, audio_delay_seconds, cut_lead_in, hold_at_start, is_ad_showing, relay_with_clock, restore_player_ui,
    apply_fullscreen_prefs, arm_playback_gate, wait_for_new_playback, wait_for_player_layout,
    start_playback, trim_audio_start, video_start_time, wait_for_video_capture,
    wait_until_ready,
)
from pipewire_diagnostics import collect_pipewire_snapshot


# --------------------------------------------------------------------------
# Видео-кодек: доступность libx264 / libvpx-vp9 / libopus в системном ffmpeg
# --------------------------------------------------------------------------

_VIDEO_CONTAINER_REQUIRED_ENCODER = {
    "mp4": "libx264", "mkv": "libx264", "avi": "libx264",
    "mov": "libx264", "flv": "libx264", "3gp": "libx264",
    "webm": "libvpx-vp9",
}

# Энкодер, дополнительно требуемый для ЗВУКА внутри видео (помимо
# видеокодека из _VIDEO_CONTAINER_REQUIRED_ENCODER выше) — в зависимости
# от того, выбрал ли пользователь явный audio-контейнер для видео или нет
# (см. format_options.video_default_audio_args / VIDEO_AUDIO_COMPAT).
# None означает "кодек встроен в ffmpeg (aac/flac) или это сырой PCM —
# отдельно проверять наличие библиотеки не нужно".
_AUDIO_CONTAINER_REQUIRED_ENCODER = {
    "mp3": "libmp3lame", "aac": None, "ogg": "libvorbis", "flac": None,
}
_VIDEO_DEFAULT_AUDIO_REQUIRED_ENCODER = {
    # mp4/mkv/avi/mov по умолчанию пишут сырой PCM (pcm_s24le, встроен в
    # ffmpeg) — для них здесь намеренно нет записи (требования нет).
    "webm": "libopus", "flv": None, "3gp": None,
}


def _required_audio_encoder(video_container_id: str, audio_container_id: str | None) -> str | None:
    if audio_container_id:
        return _AUDIO_CONTAINER_REQUIRED_ENCODER.get(audio_container_id)
    return _VIDEO_DEFAULT_AUDIO_REQUIRED_ENCODER.get(video_container_id)


def resolve_ffmpeg_bin_for_container(
    container_id: str | None,
    audio_container_id: str | None = None,
    auto_download: bool = True,
) -> str:
    """Подбирает ffmpeg с нужными кодеками для выбранного видео-контейнера
    И для звука внутри него (либо явно выбранного audio_container_id,
    либо того, что понадобится по умолчанию — см. _required_audio_encoder).

    Раньше для видео-контейнеров здесь проверялся ТОЛЬКО системный ffmpeg
    (через shutil.which) — в отличие от аудио-контейнеров, которые уже
    умели переиспользовать закешированную/автоскачанную статическую
    сборку ffmpeg (см. resolve_ffmpeg_bin_audio /
    resolve_ffmpeg_bin_for_encoder в auto_record_suno.py). Из-за этого,
    если у системного ffmpeg не было, например, libx264 (частая ситуация
    в некоторых дистрибутивах/сборках), скрипт сразу падал с ошибкой,
    даже если в кэше (~/.cache/auto_record_suno/ffmpeg/ffmpeg) уже лежала
    полная сборка с libx264/libvpx-vp9 — она просто никогда не
    проверялась и не использовалась для видео.

    Теперь видео-контейнеры используют ту же самую общую логику
    подбора/автозагрузки ffmpeg, что и аудио: сначала системный ffmpeg,
    затем (если разрешено auto_download) закешированная или заново
    скачанная статическая GPL-сборка ffmpeg с johnvansickle.com — она
    включает libx264/libvpx-vp9 наравне с libmp3lame/aac/vorbis/flac/
    libopus. strict=True сохраняет прежнее поведение: явная понятная
    ошибка, если ни системный, ни автоскачанный ffmpeg не подходят,
    вместо тихого отката на заведомо нерабочий кодек.
    """
    container = get_container(container_id)
    if container is None or container.kind == "audio":
        # Чисто аудио-запись (или дефолтный wav) — переиспользуем ту же
        # логику подбора ffmpeg, что и Suno-бэкенд.
        return resolve_ffmpeg_bin_audio(container_id, auto_download=auto_download)

    required_video = _VIDEO_CONTAINER_REQUIRED_ENCODER[container_id]
    ffmpeg_bin = resolve_ffmpeg_bin_for_encoder(required_video, auto_download=auto_download, strict=True)

    required_audio = _required_audio_encoder(container_id, audio_container_id)
    if required_audio is not None and not _ffmpeg_has_encoder(ffmpeg_bin, required_audio):
        # У ffmpeg, подобранного под видеокодек, нет нужного аудиокодека
        # (частая ситуация: системный ffmpeg собран с libx264, но без
        # libopus/libmp3lame/libvorbis). Пробуем автоскачанную сборку —
        # она содержит все кодеки разом; если и там нет/автозагрузка
        # отключена — явная ошибка вместо того, чтобы дать ffmpeg упасть
        # без объяснений уже посреди записи.
        if auto_download and platform.system() == "Linux":
            try:
                downloaded = ensure_ffmpeg_with_mp3()
                if _ffmpeg_has_encoder(downloaded, required_audio):
                    return downloaded
            except Exception as exc:
                raise RuntimeError(
                    f"Для звука в этом контейнере нужен кодек '{required_audio}', "
                    f"которого нет в {ffmpeg_bin}, а автозагрузка полной сборки "
                    f"ffmpeg не удалась ({exc})."
                ) from exc
        raise RuntimeError(
            f"Для звука в этом контейнере нужен кодек '{required_audio}', "
            f"которого нет в {ffmpeg_bin} (автозагрузка отключена или не на Linux)."
        )
    return ffmpeg_bin


# --------------------------------------------------------------------------
# Определение геометрии видео-элемента на экране (для x11grab)
# --------------------------------------------------------------------------

_ELEMENT_GEOMETRY_SCRIPT = """
const el = document.querySelector('video');
if (!el) return null;
const rect = el.getBoundingClientRect();

// YouTube is a single-page app: the page title can remain stale after
// navigation. Prefer metadata belonging to the active player.
// Prefer data from the live player instance. ytInitialPlayerResponse can
// remain stale while YouTube's SPA is switching to the next video.
let playerResponse = null;
let playerData = {};
try {
    const player = document.querySelector('ytd-player');
    if (player && player.player_) {
        playerData = player.player_.getVideoData() || {};
        playerResponse = player.player_.getPlayerResponse() || null;
    }
} catch (_) {}
playerResponse = playerResponse || window.ytInitialPlayerResponse || null;
const details = (playerResponse && playerResponse.videoDetails) || {};
const urlVideoId = new URLSearchParams(window.location.search).get('v') || '';
// The watch URL is updated by YouTube's SPA navigation; playerData and
// playerResponse can briefly describe the previous item during that transition.
const videoId = urlVideoId || playerData.video_id || details.videoId || '';
const cleanTitle = value => (typeof value === 'string' ? value : '')
    .replace(/\\s*-\\s*YouTube\\s*$/, '').replace(/\\s+/g, ' ').trim();
const isGenericTitle = value => !value || /^(youtube|home|)$/.test(value.toLowerCase());
const domTitle = document.querySelector(
    'ytd-watch-metadata h1 yt-formatted-string, ' +
    'h1.ytd-watch-metadata yt-formatted-string, ' +
    'h1.title yt-formatted-string, ' +
    'meta[name="title"]'
);
const jsonLdTitles = Array.from(document.querySelectorAll('script[type="application/ld+json"]'))
    .map(node => { try { const data = JSON.parse(node.textContent); return data.name || data.headline || ''; } catch (_) { return ''; } });
let title = '';
// First prefer title fields tied to the exact video ID. During YouTube SPA
// navigation, player metadata can lag behind the URL or temporarily be empty.
const titleCandidates = [
    playerData.video_id === videoId ? playerData.title : '',
    details.videoId === videoId ? details.title : ''
];
// The active watch renderer is a useful fallback when the player API omits
// its title. Avoid the page-level title property because it can remain stale across SPA changes.
const watchTitle = document.querySelector(
    'ytd-watch-metadata h1 yt-formatted-string, ' +
    'h1.ytd-watch-metadata yt-formatted-string, ' +
    'h1.title yt-formatted-string'
);
if (watchTitle) titleCandidates.push(watchTitle.textContent || '');
for (const selector of ['meta[name="title"]', 'meta[property="og:title"]']) {
    const meta = document.querySelector(selector);
    if (meta) titleCandidates.push(meta.getAttribute('content') || '');
}
// Some YouTube layouts expose the current title in their VideoObject JSON-LD.
for (const node of document.querySelectorAll('script[type="application/ld+json"]')) {
    try {
        const data = JSON.parse(node.textContent || '{}');
        if (data && typeof data === 'object') {
            titleCandidates.push(data.name || data.headline || '');
        }
    } catch (_) {}
}
for (const candidate of titleCandidates) {
    const cleaned = cleanTitle(candidate);
    if (!isGenericTitle(cleaned)) { title = cleaned; break; }
}
const playerDuration = details.videoId === videoId ? Number(details.lengthSeconds) : NaN;
const duration = Number.isFinite(playerDuration) && playerDuration > 0
    ? playerDuration : (Number.isFinite(el.duration) ? el.duration : -1);
return {
    duration: duration,
    readyState: el.readyState,
    paused: !!el.paused,
    ended: !!el.ended,
    currentTime: Number(el.currentTime) || 0,
    src: el.currentSrc || el.src || '',
    title: title,
    videoId: videoId,
    videoWidth: el.videoWidth,
    videoHeight: el.videoHeight,
    rectLeft: rect.left,
    rectTop: rect.top,
    rectWidth: rect.width,
    rectHeight: rect.height,
    innerScreenX: window.mozInnerScreenX || 0,
    innerScreenY: window.mozInnerScreenY || 0,
    devicePixelRatio: window.devicePixelRatio || 1,
    browserPerfNowMs: performance.now(),
};
"""


def _video_identity(info):
    """Identity combines YouTube ID with the active media source."""
    if not info:
        return ""
    video_id = (info.get("videoId") or "").strip()
    src = (info.get("src") or "").strip()
    if video_id and src:
        return f"{video_id}::{src}"
    return video_id or src


def _is_new_video(info, previous_identity):
    identity = _video_identity(info)
    if not identity or identity == previous_identity:
        return False

    video_id = (info.get("videoId") or "").strip()
    src = (info.get("src") or "").strip()
    previous_id, separator, previous_src = (previous_identity or "").partition("::")

    # A reused/stale YouTube ID is not enough to identify an item. Accept a
    # changed media source as a new item only at the start of playback; this
    # avoids treating a mid-stream source refresh as a new video.
    if separator and video_id and video_id == previous_id:
        try:
            current_time = float(info.get("currentTime") or 0.0)
        except (TypeError, ValueError):
            current_time = 0.0
        return bool(src and previous_src and src != previous_src and current_time <= 5.0)

    return identity != previous_identity


def _parse_pulse_monitor_latency(
    monitor_source, sinks_output, sink_inputs_output,
    sources_output, source_outputs_output,
):
    """Parse measured playback and capture-buffer latency for the isolated Firefox sink."""
    suffix = ".monitor"
    if not monitor_source or not monitor_source.endswith(suffix):
        return None
    sink_name = monitor_source[:-len(suffix)]

    def find_index(output, header_prefix, name_prefix, target_name):
        for block in output.split("\n" + header_prefix):
            lines = block.splitlines()
            header = lines[0].strip() if lines else ""
            if header.startswith(header_prefix):
                header = header.partition("#")[2].strip()
            header = header.split()[0] if header else ""
            index = int(header) if header.isdigit() else None
            name = None
            for line in lines:
                stripped = line.strip()
                if stripped.startswith(name_prefix):
                    name = stripped.partition(":")[2].strip()
                    break
            if name == target_name:
                return index
        return None

    def latency_usec(line):
        value = line.partition(":")[2].strip().split()
        if len(value) < 2 or not value[1].lower().startswith("usec"):
            return None
        try:
            return max(0.0, float(value[0]) / 1_000_000.0)
        except ValueError:
            return None

    sink_index = find_index(sinks_output, "Sink #", "Name:", sink_name)
    source_index = find_index(sources_output, "Source #", "Name:", monitor_source)
    if sink_index is None or source_index is None:
        return None

    playback_latencies = []
    for block in sink_inputs_output.split("\nSink Input #"):
        target_sink = None
        buffer_latency = None
        sink_latency = None
        for line in block.splitlines():
            stripped = line.strip()
            if stripped.startswith("Sink:"):
                try:
                    target_sink = int(stripped.partition(":")[2].strip())
                except ValueError:
                    target_sink = None
            elif stripped.startswith("Buffer Latency:"):
                buffer_latency = latency_usec(stripped)
            elif stripped.startswith("Sink Latency:"):
                sink_latency = latency_usec(stripped)
        if target_sink == sink_index:
            playback_latencies.append((buffer_latency or 0.0) + (sink_latency or 0.0))

    capture_latencies = []
    for block in source_outputs_output.split("\nSource Output #"):
        target_source = None
        buffer_latency = None
        source_latency = None
        for line in block.splitlines():
            stripped = line.strip()
            if stripped.startswith("Source:"):
                try:
                    target_source = int(stripped.partition(":")[2].strip())
                except ValueError:
                    target_source = None
            elif stripped.startswith("Buffer Latency:"):
                buffer_latency = latency_usec(stripped)
            elif stripped.startswith("Source Latency:"):
                source_latency = latency_usec(stripped)
        if target_source == source_index:
            capture_latencies.append((buffer_latency or 0.0) + (source_latency or 0.0))

    # Source-output buffer latency is the backlog waiting to be read by parec;
    # source latency is the monitor's own timing contribution. Sink-input
    # latency covers Firefox samples still queued on the isolated sink.
    return max(
        max(playback_latencies, default=0.0),
        max(capture_latencies, default=0.0),
    )


def _pulse_monitor_latency_seconds(monitor_source):
    """Query live Firefox playback and parec capture latency from PulseAudio."""
    try:
        outputs = {}
        for kind in ("sinks", "sink-inputs", "sources", "source-outputs"):
            outputs[kind] = subprocess.run(
                ["pactl", "list", kind],
                capture_output=True,
                text=True,
                check=True,
                timeout=2,
            ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return _parse_pulse_monitor_latency(
        monitor_source,
        outputs["sinks"],
        outputs["sink-inputs"],
        outputs["sources"],
        outputs["source-outputs"],
    )


def _drain_audio_output_after_end(session, monitor_source):
    """Wait for measured queued-audio latency without touching the ended player."""
    # The browser has already emitted the authoritative ended event. Do not
    # call pause()/pauseVideo() here: changing player state at this boundary
    # can flush or truncate audio that is still queued for the capture stream.
    # Let the PulseAudio monitor/capture latency elapse before stopping parec.
    latency = _pulse_monitor_latency_seconds(monitor_source)
    _audio_timing_event(
        "pulse_audio_tail_latency", monitor_source=monitor_source,
        latency_seconds=latency,
    )

    if latency is None:
        print(
            "WARNING: не удалось получить фактическую задержку PulseAudio; "
            "завершаю захват без произвольной фиксированной паузы.",
            file=sys.stderr,
        )
        return
    if latency > 0:
        print(f"Ожидаю опустошения аудиобуфера PulseAudio: {latency:.3f}s")
        time.sleep(latency)


def _stop_parec_capture(parec_proc, timeout=10):
    """Ask parec to stop cleanly so EOF can drain through FFmpeg's stdin."""
    if parec_proc is None or parec_proc.poll() is not None:
        return
    try:
        parec_proc.send_signal(signal.SIGINT)
    except OSError:
        pass
    try:
        parec_proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        # Last-resort cleanup only; normal shutdown is SIGINT -> pipe EOF.
        parec_proc.terminate()
        try:
            parec_proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            parec_proc.kill()
            parec_proc.wait()


def _video_snapshot_matches(session, expected_info):
    """Return whether the active player still matches the video detected for capture."""
    current = session.execute_script(_ELEMENT_GEOMETRY_SCRIPT)
    if current is None:
        return False, None
    expected_id = (expected_info.get("videoId") or "").strip()
    current_id = (current.get("videoId") or "").strip()
    expected_src = (expected_info.get("src") or "").strip()
    current_src = (current.get("src") or "").strip()
    try:
        current_time = float(current.get("currentTime") or 0.0)
    except (TypeError, ValueError):
        current_time = 0.0
    changed = bool(
        (expected_id and current_id and expected_id != current_id)
        or (
            expected_src and current_src and expected_src != current_src
            and current_time <= 5.0
        )
    )
    return not changed, current


def _wait_for_video_title(session, info, timeout=3.0, poll_interval=0.25):
    """Wait for a stable title belonging to the newly detected YouTube item."""
    deadline = time.monotonic() + timeout
    expected_id = (info.get("videoId") or "").strip()
    expected_src = (info.get("src") or "").strip()
    info["title"] = ""
    last_title = ""
    stable_samples = 0
    while time.monotonic() < deadline:
        time.sleep(poll_interval)
        try:
            refreshed = session.execute_script(_ELEMENT_GEOMETRY_SCRIPT)
            if refreshed is None:
                continue
            refreshed_id = (refreshed.get("videoId") or "").strip()
            refreshed_src = (refreshed.get("src") or "").strip()
            if expected_id and refreshed_id and refreshed_id != expected_id:
                break
            try:
                refreshed_time = float(refreshed.get("currentTime") or 0.0)
            except (TypeError, ValueError):
                refreshed_time = 0.0
            if expected_src and refreshed_src and refreshed_src != expected_src and refreshed_time <= 5.0:
                break
            if refreshed_id and not expected_id:
                info["videoId"] = refreshed_id
            candidate_title = (refreshed.get("title") or "").strip()
            if not candidate_title:
                last_title = ""
                stable_samples = 0
                continue
            if candidate_title == last_title:
                stable_samples += 1
            else:
                last_title = candidate_title
                stable_samples = 1
            # Require repeated identical snapshots: the first DOM update
            # after SPA navigation can still briefly show the previous title.
            if stable_samples >= 3:
                info["title"] = candidate_title
                return candidate_title
        except Exception:
            # A transient WebDriver error must not abort recording.
            continue
    return (info.get("title") or "").strip()


def try_maximize_and_fullscreen(session: GeckoSession) -> None:
    """Наилучшее усилие: разворачиваем окно Firefox на весь экран и
    пытаемся перевести video-элемент в fullscreen (может не сработать без
    настоящего пользовательского жеста — тогда просто печатаем предупреждение
    позже, когда сравним rect-размер с videoWidth/videoHeight)."""
    # Команда "развернуть окно" сначала выводит Firefox из полного экрана,
    # поэтому в уже развёрнутом плеере не делаем ничего.
    try:
        if session.execute_script("return !!document.fullscreenElement;") is True:
            wait_for_player_layout(session)
            return
    except Exception:
        pass

    try:
        session_id = session.session_id
        import urllib.request as _u  # локальный импорт, чтобы не тянуть лишнее в основной код
        req_body = json.dumps({}).encode()
        req = _u.Request(f"{session.base_url}/session/{session_id}/window/maximize",
                          data=req_body, method="POST", headers={"Content-Type": "application/json"})
        _u.urlopen(req, timeout=10)
    except Exception as exc:
        print(f"WARNING: не удалось развернуть окно Firefox на весь экран ({exc}).", file=sys.stderr)

    try:
        session.execute_script("""
            // На весь экран должен уходить весь плеер: если развернуть только
            // <video>, меню проигрывателя в этом режиме не отрисовывается.
            if (document.fullscreenElement) return;
            const player = document.querySelector('#movie_player');
            const button = player && player.querySelector('.ytp-fullscreen-button');
            const fallback = () => {
                if (document.fullscreenElement) return;
                const target = player || document.querySelector('video');
                if (target && target.requestFullscreen) target.requestFullscreen().catch(() => {});
            };
            if (button) {
                button.click();
                setTimeout(fallback, 100);
            } else {
                fallback();
            }
        """)
    except Exception:
        pass
    wait_for_player_layout(session)


def get_video_screen_geometry(session: GeckoSession) -> dict:
    info = session.execute_script(_ELEMENT_GEOMETRY_SCRIPT)
    if info is None:
        raise RuntimeError("Не найден <video> элемент на странице.")

    dpr = info["devicePixelRatio"] or 1
    abs_x = round((info["innerScreenX"] + info["rectLeft"]) * dpr)
    abs_y = round((info["innerScreenY"] + info["rectTop"]) * dpr)
    width = round(info["rectWidth"] * dpr)
    height = round(info["rectHeight"] * dpr)
    # ffmpeg x11grab требует чётные размеры для большинства видеокодеков
    width -= width % 2
    height -= height % 2

    info.update(capture_x=abs_x, capture_y=abs_y, capture_width=width, capture_height=height)

    native_w, native_h = info.get("videoWidth") or 0, info.get("videoHeight") or 0
    if native_w and native_h and (width < native_w * 0.95 or height < native_h * 0.95):
        print(
            f"WARNING: захватываемая область плеера ({width}x{height}) заметно "
            f"меньше нативного разрешения видео ({native_w}x{native_h}). Экранный "
            f"захват физически не может дать пикселей больше, чем реально "
            f"отрисовано на экране — разверните плеер на весь экран/окно для "
            f"максимального качества записи.",
            file=sys.stderr,
        )
    return info


# --------------------------------------------------------------------------
# Ожидание конца видео (без гейтинга пауз — см. пояснение в шапке файла)
# --------------------------------------------------------------------------

def wait_for_video_end(
    session: GeckoSession,
    timeout: float,
    video_id: str | None = None,
    expected_src: str | None = None,
    poll_interval: float = 0.25,
) -> str:
    """Останавливает захват на конце исходного ролика или при смене YouTube videoId."""
    capture_token = f"{time.monotonic():.9f}"
    session.execute_script("""
        const el = document.querySelector('video');
        if (el && el.__autorecordEndedListener) {
            el.removeEventListener('ended', el.__autorecordEndedListener);
            el.__autorecordEndedListener = null;
            el.__autorecordEndedCaptureToken = '';
        }
        window.__autorecordCaptureToken = arguments[0];
        window.__autorecordEndedCaptureToken = '';
        window.__autorecordEndedVideoId = '';
        window.__autorecordEndedPerfMs = null;
    """, [capture_token])
    script = """
    const el = document.querySelector('video');
    if (!el) return null;
    let playerData = {};
    let playerResponse = null;
    try {
        const player = document.querySelector('ytd-player');
        if (player && player.player_) {
            playerData = player.player_.getVideoData() || {};
            playerResponse = player.player_.getPlayerResponse() || null;
        }
    } catch (_) {}
    playerResponse = playerResponse || window.ytInitialPlayerResponse || null;
    const details = (playerResponse && playerResponse.videoDetails) || {};
    const urlVideoId = new URLSearchParams(window.location.search).get('v') || '';
    const videoId = urlVideoId || playerData.video_id || details.videoId || '';
    // A capture-specific token prevents an ended event from a previous
    // recording from terminating this one, even when YouTube reuses the
    // same <video> element and temporarily exposes the same videoId.
    const captureToken = window.__autorecordCaptureToken || '';
    if (el.__autorecordEndedCaptureToken !== captureToken) {
        if (el.__autorecordEndedListener) {
            el.removeEventListener('ended', el.__autorecordEndedListener);
        }
        const listener = () => {
            if (window.__autorecordCaptureToken === captureToken) {
                let endedVideoId = new URLSearchParams(window.location.search).get('v') || '';
                try {
                    const currentPlayer = document.querySelector('ytd-player');
                    const currentData = currentPlayer && currentPlayer.player_
                        ? (currentPlayer.player_.getVideoData() || {}) : {};
                    endedVideoId = endedVideoId || currentData.video_id || '';
                } catch (_) {}
                window.__autorecordEndedCaptureToken = captureToken;
                window.__autorecordEndedVideoId = endedVideoId || videoId;
                window.__autorecordEndedPerfMs = performance.now();
            }
        };
        el.__autorecordEndedListener = listener;
        el.__autorecordEndedCaptureToken = captureToken;
        el.addEventListener('ended', listener, { once: true });
    }
    return {
        videoId: videoId,
        endedCaptureToken: window.__autorecordEndedCaptureToken || '',
        endedVideoId: window.__autorecordEndedVideoId || '',
        endedPerfMs: window.__autorecordEndedPerfMs,
        src: el.currentSrc || el.src || '',
        ended: !!el.ended,
        currentTime: Number(el.currentTime) || 0,
        duration: Number.isFinite(el.duration) && el.duration > 0
            ? el.duration
            : (details.videoId === videoId ? Number(details.lengthSeconds) : 0),
        paused: !!el.paused,
        readyState: el.readyState,
        networkState: el.networkState,
        playbackRate: el.playbackRate,
        bufferedEnd: el.buffered.length ? el.buffered.end(el.buffered.length - 1) : null,
        seekableEnd: el.seekable.length ? el.seekable.end(el.seekable.length - 1) : null,
        browserPerfNowMs: performance.now(),
    };
    """
    state = session.execute_script(script)
    if state is None:
        return "player_missing"
    session._autorecord_last_state = state
    _audio_timing_event(
        "player_state_initial", video_id=state.get("videoId"),
        current_time=state.get("currentTime"), duration=state.get("duration"),
        paused=state.get("paused"), ended=state.get("ended"),
        ready_state=state.get("readyState"), network_state=state.get("networkState"),
        playback_rate=state.get("playbackRate"), buffered_end=state.get("bufferedEnd"),
        seekable_end=state.get("seekableEnd"), browser_perf_ms=state.get("browserPerfNowMs"),
    )

    # Таймер рассчитывается по оставшейся части ролика на момент старта
    # захвата, а не по полной длительности плюс произвольные 10 секунд.
    current_time = max(0.0, float(state.get("currentTime") or 0.0))
    duration = state.get("duration")
    try:
        duration = float(duration)
    except (TypeError, ValueError):
        duration = 0.0
    remaining = max(0.0, duration - current_time) if duration > 0 else max(0.0, timeout)
    deadline = time.monotonic() + remaining + 2.0
    last_progress_log = time.monotonic()
    last_progress_media_time = current_time

    while True:
        state_id = (state.get("videoId") or "").strip()
        ended_video_id = (state.get("endedVideoId") or "").strip()
        ended_capture_token = (state.get("endedCaptureToken") or "").strip()
        # Only an event observed by this recording's listener is authoritative.
        # A stale marker left by a previous capture must never stop this one.
        state_src = (state.get("src") or "").strip()
        try:
            state_time = float(state.get("currentTime") or 0.0)
        except (TypeError, ValueError):
            state_time = 0.0
        if ended_capture_token == capture_token and video_id and ended_video_id == video_id:
            return "ended"
        if video_id and state_id and state_id != video_id:
            return "video_changed"
        if (
            expected_src and state_src and state_src != expected_src
            and state_time <= 5.0
        ):
            return "video_changed"
        if (
            state.get("ended")
            and (not video_id or not state_id or state_id == video_id)
            and (not expected_src or not state_src or state_src == expected_src)
        ):
            return "ended"
        if time.monotonic() >= deadline:
            break
        time.sleep(poll_interval)
        state = session.execute_script(script)
        if state is None:
            return "player_missing"
        session._autorecord_last_state = state
        progress_now = time.monotonic()
        if progress_now - last_progress_log >= 5.0:
            progress_media_time = float(state.get("currentTime") or 0.0)
            _audio_timing_event(
                "player_progress",
                host_interval_ns=round((progress_now-last_progress_log)*1_000_000_000),
                current_time=progress_media_time, media_delta_seconds=progress_media_time-last_progress_media_time,
                duration=state.get("duration"), paused=state.get("paused"),
                ended=state.get("ended"), ready_state=state.get("readyState"),
                network_state=state.get("networkState"), playback_rate=state.get("playbackRate"),
                buffered_end=state.get("bufferedEnd"), seekable_end=state.get("seekableEnd"),
                browser_perf_ms=state.get("browserPerfNowMs"),
            )
            last_progress_log = progress_now
            last_progress_media_time = progress_media_time

    print(
        "WARNING: таймаут ожидания окончания исходного видео — останавливаю запись.",
        file=sys.stderr,
    )
    return "timeout"


# --------------------------------------------------------------------------
# Запись одного ролика
# --------------------------------------------------------------------------

_AUDIO_TIMING_PREFIX = "[AVSI_AUDIO_TIMING]"
_AUDIO_SAMPLE_RATE = 96000
_AUDIO_CHANNELS = 2
_AUDIO_SAMPLE_WIDTH = 3
_AUDIO_FRAME_SIZE = _AUDIO_CHANNELS * _AUDIO_SAMPLE_WIDTH
_AUDIO_RELAY_BLOCK_MS = 250
_AUDIO_RELAY_BLOCK_BYTES = _AUDIO_SAMPLE_RATE * _AUDIO_RELAY_BLOCK_MS // 1000 * _AUDIO_FRAME_SIZE
_AUDIO_TIMING_LOG_LOCK = threading.Lock()


def _audio_timing_event(event: str, **fields) -> dict:
    record = {"event": event, "monotonic_ns": time.monotonic_ns(), **fields}
    with _AUDIO_TIMING_LOG_LOCK:
        print(_AUDIO_TIMING_PREFIX + " " + json.dumps(
            record, ensure_ascii=False, separators=(",", ":"), default=str,
        ), flush=True)
    return record


def _wait_for_parec_pulse_stream(parec_pid, monitor_source, spawned_ns, timeout=5.0, poll_interval=0.05):
    """Log when PulseAudio registers parec on the requested monitor source."""
    started = time.monotonic()
    _audio_timing_event("parec_pulse_attach_probe_started", pid=parec_pid, monitor_source=monitor_source, elapsed_since_spawn_ns=time.monotonic_ns()-spawned_ns)
    try:
        sources = subprocess.run(["pactl", "list", "sources"], capture_output=True, text=True, check=True, timeout=2).stdout
        target_source_index = None
        for block in sources.split("Source #")[1:]:
            lines = block.splitlines()
            try: source_index = int(lines[0].strip().split()[0])
            except (IndexError, ValueError): continue
            source_name = next((line.strip().partition(":")[2].strip() for line in lines if line.strip().startswith("Name:")), None)
            if source_name == monitor_source:
                target_source_index = source_index
                break
        if target_source_index is None:
            _audio_timing_event("parec_pulse_attach_probe_error", pid=parec_pid, monitor_source=monitor_source, error="monitor_source_not_found")
            return
        while time.monotonic() - started < timeout:
            output = subprocess.run(["pactl", "list", "source-outputs"], capture_output=True, text=True, check=True, timeout=2).stdout
            for block in output.split("Source Output #")[1:]:
                lines = block.splitlines()
                try: output_index = int(lines[0].strip().split()[0])
                except (IndexError, ValueError): continue
                source_index = process_id = None
                for line in lines:
                    stripped = line.strip()
                    if stripped.startswith("Source:"):
                        try: source_index = int(stripped.partition(":")[2].strip().split()[0])
                        except ValueError: pass
                    elif stripped.startswith("application.process.id"):
                        try: process_id = int(stripped.partition("=")[2].strip().strip(chr(34)))
                        except ValueError: pass
                if process_id == int(parec_pid) and source_index == target_source_index:
                    _audio_timing_event("parec_pulse_stream_attached", pid=parec_pid, monitor_source=monitor_source, source_index=source_index, source_output_index=output_index, elapsed_since_spawn_ns=time.monotonic_ns()-spawned_ns, probe_elapsed_ns=round((time.monotonic()-started)*1000000000))
                    return
            time.sleep(poll_interval)
        _audio_timing_event("parec_pulse_stream_attach_timeout", pid=parec_pid, monitor_source=monitor_source, expected_source_index=target_source_index, timeout_seconds=timeout, elapsed_since_spawn_ns=time.monotonic_ns()-spawned_ns)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        _audio_timing_event("parec_pulse_attach_probe_error", pid=parec_pid, monitor_source=monitor_source, error="{}: {}".format(type(exc).__name__, exc), elapsed_since_spawn_ns=time.monotonic_ns()-spawned_ns)


def _parse_parec_pulse_snapshot(output, parec_pid, monitor_source, firefox_pids=None):
    """Extract the capture stream and Firefox sink-inputs across every sink."""
    def blocks(header):
        matches = list(re.finditer(
            r"(?m)^" + re.escape(header) + r"(\d+)\s*$", output,
        ))
        result = []
        for position, match in enumerate(matches):
            end = matches[position + 1].start() if position + 1 < len(matches) else len(output)
            result.append((int(match.group(1)), output[match.end():end].splitlines()))
        return result

    def fields(lines):
        prefixes = (
            "Name:", "State:", "Corked:", "Buffer Latency:", "Sink Latency:",
            "Source Latency:", "Latency:", "Configured Latency:",
            "Sample Specification:", "Requested Latency:", "Mute:",
            "application.name", "application.process.id", "media.name",
            "device.description:",
        )
        return [
            line.strip() for line in lines
            if line.strip().startswith(prefixes)
        ]

    def value(lines, prefix):
        for line in lines:
            stripped = line.strip()
            if stripped.startswith(prefix):
                return stripped.partition(":")[2].strip()
        return None

    sink_name = monitor_source[:-len(".monitor")] if monitor_source.endswith(".monitor") else ""
    sink_blocks = blocks("Sink #")
    sink_names = {index: value(lines, "Name:") for index, lines in sink_blocks}
    source_index = next(
        (index for index, lines in blocks("Source #") if value(lines, "Name:") == monitor_source),
        None,
    )
    sink_index = next(
        (index for index, lines in sink_blocks if value(lines, "Name:") == sink_name),
        None,
    )

    source_output = None
    for index, lines in blocks("Source Output #"):
        source_value = value(lines, "Source:")
        pid_value = next(
            (line.strip().partition("=")[2].strip().strip('"')
             for line in lines if line.strip().startswith("application.process.id")),
            None,
        )
        try:
            matches_pid = int(pid_value) == int(parec_pid)
            matches_source = int(source_value) == source_index
        except (TypeError, ValueError):
            matches_pid = matches_source = False
        if matches_pid and matches_source:
            source_output = {"index": index, "fields": fields(lines)}
            break

    firefox_pid_set = None
    if firefox_pids is not None:
        firefox_pid_set = {int(pid) for pid in firefox_pids}
    sink_inputs = []
    for index, lines in blocks("Sink Input #"):
        try:
            input_sink = int(value(lines, "Sink:"))
        except (TypeError, ValueError):
            continue
        pid_value = next(
            (line.strip().partition("=")[2].strip().strip('"')
             for line in lines if line.strip().startswith("application.process.id")),
            None,
        )
        if firefox_pid_set is None:
            matches_firefox = input_sink == sink_index
        else:
            try:
                matches_firefox = int(pid_value) in firefox_pid_set
            except (TypeError, ValueError):
                matches_firefox = False
        if matches_firefox:
            sink_inputs.append({
                "index": index,
                "sink": input_sink,
                "sink_name": sink_names.get(input_sink),
                "fields": fields(lines),
            })

    source_lines = next(
        (lines for index, lines in blocks("Source #") if index == source_index),
        [],
    )
    sink_lines = next(
        (lines for index, lines in sink_blocks if index == sink_index),
        [],
    )
    return {
        "monitor_source_index": source_index,
        "capture_sink_index": sink_index,
        "monitor_source": fields(source_lines),
        "capture_sink": fields(sink_lines),
        "parec_source_output": source_output,
        "firefox_sink_inputs": sink_inputs,
    }

def _watch_parec_pulse_state(
    parec_pid, monitor_source, started_ns, first_data_event,
    timeout=3.0, poll_interval=0.25, firefox_root_pid=None,
):
    """Sample PulseAudio and PipeWire independently until first PCM or timeout."""
    deadline = time.monotonic() + timeout
    sample_index = 0
    if sys.platform.startswith("linux"):
        _audio_timing_event(
            "pipewire_diagnostics_started",
            pw_dump_path=shutil.which("pw-dump"),
            firefox_root_pid=firefox_root_pid,
            monitor_source=monitor_source,
            timeout_seconds=timeout,
            poll_interval_seconds=poll_interval,
        )
    while True:
        firefox_pids = None
        try:
            if firefox_root_pid is not None:
                firefox_pids = get_descendant_pids(firefox_root_pid)
        except Exception as exc:
            _audio_timing_event(
                "firefox_pid_snapshot_error",
                sample_index=sample_index,
                error="{}: {}".format(type(exc).__name__, exc),
            )

        # Keep the two diagnostics independent: pactl failures must not
        # suppress the PipeWire graph snapshot.
        try:
            result = subprocess.run(
                ["pactl", "list"], capture_output=True, text=True,
                check=True, timeout=1.5,
            )
            snapshot = _parse_parec_pulse_snapshot(
                result.stdout, parec_pid, monitor_source,
                firefox_pids=firefox_pids,
            )
            _audio_timing_event(
                "parec_pulse_state_sample",
                sample_index=sample_index,
                elapsed_since_capture_start_ns=time.monotonic_ns() - started_ns,
                first_pcm_seen=first_data_event.is_set(),
                firefox_root_pid=firefox_root_pid,
                **snapshot,
            )
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            _audio_timing_event(
                "parec_pulse_state_sample_error",
                sample_index=sample_index,
                elapsed_since_capture_start_ns=time.monotonic_ns() - started_ns,
                error="{}: {}".format(type(exc).__name__, exc),
            )

        if sys.platform.startswith("linux"):
            graph_started_ns = time.monotonic_ns()
            try:
                pipewire_snapshot = collect_pipewire_snapshot(
                    firefox_pids=firefox_pids,
                    monitor_source=monitor_source,
                    timeout=0.5,
                )
                _audio_timing_event(
                    "pipewire_graph_sample",
                    sample_index=sample_index,
                    elapsed_since_capture_start_ns=time.monotonic_ns() - started_ns,
                    collection_duration_ns=time.monotonic_ns() - graph_started_ns,
                    first_pcm_seen=first_data_event.is_set(),
                    **pipewire_snapshot,
                )
            except Exception as exc:
                _audio_timing_event(
                    "pipewire_graph_sample_error",
                    sample_index=sample_index,
                    elapsed_since_capture_start_ns=time.monotonic_ns() - started_ns,
                    collection_duration_ns=time.monotonic_ns() - graph_started_ns,
                    error="{}: {}".format(type(exc).__name__, exc),
                )

        sample_index += 1
        if first_data_event.is_set():
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            _audio_timing_event(
                "parec_pulse_state_sampling_timeout",
                timeout_seconds=timeout,
                sample_count=sample_index,
                elapsed_since_capture_start_ns=time.monotonic_ns() - started_ns,
            )
            return
        first_data_event.wait(min(poll_interval, remaining))

def _watch_parec_stdout_readable(parec_stdout, started_ns, timeout=10.0, poll_interval=0.05):
    """Observe pipe readability without consuming bytes or delaying the relay."""
    import select

    probe_started_ns = time.monotonic_ns()
    _audio_timing_event(
        "parec_stdout_readiness_probe_started",
        elapsed_since_relay_start_ns=probe_started_ns-started_ns,
    )
    try:
        fd = parec_stdout.fileno()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            remaining = max(0.0, deadline - time.monotonic())
            readable, _, _ = select.select([fd], [], [], min(poll_interval, remaining))
            if readable:
                ready_ns = time.monotonic_ns()
                _audio_timing_event(
                    "parec_stdout_pipe_readable",
                    elapsed_since_relay_start_ns=ready_ns-started_ns,
                    elapsed_since_probe_start_ns=ready_ns-probe_started_ns,
                )
                return
        _audio_timing_event(
            "parec_stdout_readiness_timeout",
            timeout_seconds=timeout,
            elapsed_since_relay_start_ns=time.monotonic_ns()-started_ns,
        )
    except (OSError, ValueError, TypeError) as exc:
        _audio_timing_event(
            "parec_stdout_readiness_probe_error",
            error="{}: {}".format(type(exc).__name__, exc),
            elapsed_since_relay_start_ns=time.monotonic_ns()-started_ns,
        )


def _relay_parec_to_ffmpeg(parec_stdout, ffmpeg_stdin, summary: dict, errors: list,
                           block_bytes: int = _AUDIO_RELAY_BLOCK_BYTES,
                           first_data_event=None, capture_profile=None,
                           audio_clock=None) -> None:
    """Relay PCM without waiting for a full block in Python's buffered pipe reader."""
    profile = capture_profile
    sample_rate = profile.rate if profile is not None else _AUDIO_SAMPLE_RATE
    channels = profile.channels if profile is not None else _AUDIO_CHANNELS
    sample_width = profile.bytes_per_sample if profile is not None else _AUDIO_SAMPLE_WIDTH
    frame_size = profile.frame_size if profile is not None else _AUDIO_FRAME_SIZE
    started_ns = time.monotonic_ns()
    previous_read_started_ns = previous_read_completed_ns = None
    total_frames = total_bytes = blocks = zero_blocks = nonzero_blocks = 0
    zero_block_streak = max_zero_block_streak = 0
    first_pcm_ns = first_nonzero_ns = first_write_ns = None
    first_stdout_ns = None
    max_read_ns = max_write_ns = max_interval_ns = max_gap_ns = 0
    read_error = None
    pending = bytearray()
    pending_started_ns = None
    first_read = True
    try:
        try:
            stdout_fd = parec_stdout.fileno()
        except (AttributeError, OSError, ValueError):
            stdout_fd = None

        while True:
            read_started_ns = time.monotonic_ns()
            if not pending:
                pending_started_ns = read_started_ns
            if first_read:
                _audio_timing_event(
                    "parec_stdout_first_read_started",
                    elapsed_ns=read_started_ns-started_ns,
                    read_method="os.read" if stdout_fd is not None else "stream.read",
                )
                first_read = False

            if stdout_fd is not None:
                chunk = os.read(stdout_fd, max(1, block_bytes-len(pending)))
            else:
                chunk = parec_stdout.read(max(1, block_bytes-len(pending)))
            read_completed_ns = time.monotonic_ns()

            if chunk:
                if audio_clock is not None:
                    audio_clock.feed(len(chunk))
                if first_stdout_ns is None:
                    first_stdout_ns = read_completed_ns
                    if first_data_event is not None:
                        first_data_event.set()
                    _audio_timing_event(
                        "parec_first_stdout_data",
                        elapsed_ns=first_stdout_ns-started_ns,
                        read_duration_ns=read_completed_ns-read_started_ns,
                        bytes=len(chunk),
                        read_method="os.read" if stdout_fd is not None else "stream.read",
                    )
                pending.extend(chunk)
            elif not pending:
                break

            while len(pending) >= block_bytes or (not chunk and pending):
                take = block_bytes if len(pending) >= block_bytes else len(pending)
                pcm = bytes(pending[:take])
                del pending[:take]
                if len(pcm) % frame_size:
                    raise RuntimeError(
                        "PCM byte count is not frame-aligned: {}".format(len(pcm))
                    )
                block_completed_ns = time.monotonic_ns()
                block_started_ns = pending_started_ns or read_started_ns
                frames = len(pcm) // frame_size
                nonzero_bytes = len(pcm) - pcm.count(0)
                zero_block = nonzero_bytes == 0
                if zero_block:
                    zero_block_streak += 1
                    max_zero_block_streak = max(max_zero_block_streak, zero_block_streak)
                    zero_blocks += 1
                else:
                    zero_block_streak = 0
                    nonzero_blocks += 1
                    if first_nonzero_ns is None:
                        first_nonzero_ns = block_completed_ns
                        _audio_timing_event(
                            "parec_first_nonzero_pcm_block",
                            elapsed_ns=first_nonzero_ns-started_ns,
                            sequence=blocks, frames=frames,
                        )

                read_interval_ns = (
                    block_started_ns-previous_read_started_ns
                    if previous_read_started_ns is not None else None
                )
                between_read_gap_ns = (
                    block_started_ns-previous_read_completed_ns
                    if previous_read_completed_ns is not None else None
                )
                if first_pcm_ns is None:
                    first_pcm_ns = block_completed_ns
                    _audio_timing_event(
                        "parec_first_pcm_block",
                        elapsed_ns=first_pcm_ns-started_ns,
                        bytes=len(pcm), frames=frames,
                    )

                write_started_ns = time.monotonic_ns()
                written = ffmpeg_stdin.write(pcm)
                ffmpeg_stdin.flush()
                write_completed_ns = time.monotonic_ns()
                write_ns = write_completed_ns-write_started_ns
                if written != len(pcm):
                    raise RuntimeError(
                        "Short FFmpeg stdin write: {} of {} bytes".format(written, len(pcm))
                    )
                if first_write_ns is None:
                    first_write_ns = write_completed_ns
                    _audio_timing_event(
                        "ffmpeg_first_write_completed",
                        elapsed_ns=first_write_ns-started_ns,
                        bytes=written, frames=frames,
                    )
                _audio_timing_event(
                    "pcm_block", sequence=blocks, first_frame=total_frames,
                    frame_count=frames, bytes=len(pcm),
                    read_duration_ns=block_completed_ns-block_started_ns,
                    read_start_interval_ns=read_interval_ns,
                    between_read_gap_ns=between_read_gap_ns,
                    ffmpeg_write_duration_ns=write_ns, zero_pcm_block=zero_block,
                    nonzero_bytes=nonzero_bytes, zero_bytes=len(pcm)-nonzero_bytes,
                    cumulative_frames=total_frames+frames,
                )
                blocks += 1
                total_frames += frames
                total_bytes += len(pcm)
                max_read_ns = max(max_read_ns, block_completed_ns-block_started_ns)
                max_write_ns = max(max_write_ns, write_ns)
                if read_interval_ns is not None:
                    max_interval_ns = max(max_interval_ns, read_interval_ns)
                if between_read_gap_ns is not None:
                    max_gap_ns = max(max_gap_ns, between_read_gap_ns)
                previous_read_started_ns = block_started_ns
                previous_read_completed_ns = block_completed_ns
                pending_started_ns = block_completed_ns if pending else None

            if not chunk:
                break
    except Exception as exc:
        read_error = "{}: {}".format(type(exc).__name__, exc)
        errors.append(exc)
        _audio_timing_event("audio_relay_error", error=read_error)
    finally:
        try:
            ffmpeg_stdin.close()
        except (BrokenPipeError, OSError):
            pass
        finished_ns = time.monotonic_ns()
        audio_ns = round(total_frames * 1_000_000_000 / sample_rate)
        summary.update({
            "blocks": blocks, "total_bytes": total_bytes, "total_frames": total_frames,
            "sample_rate": sample_rate, "channels": channels,
            "sample_width_bytes": sample_width, "frame_size_bytes": frame_size,
            "captured_audio_duration_ns": audio_ns, "relay_wall_duration_ns": finished_ns-started_ns,
            "wall_minus_audio_duration_ns": finished_ns-started_ns-audio_ns,
            "zero_pcm_blocks": zero_blocks, "nonzero_pcm_blocks": nonzero_blocks,
            "max_consecutive_zero_blocks": max_zero_block_streak,
            "first_stdout_data_elapsed_ns": first_stdout_ns-started_ns if first_stdout_ns is not None else None,
            "first_pcm_elapsed_ns": first_pcm_ns-started_ns if first_pcm_ns is not None else None,
            "first_nonzero_pcm_elapsed_ns": first_nonzero_ns-started_ns if first_nonzero_ns is not None else None,
            "first_ffmpeg_write_elapsed_ns": first_write_ns-started_ns if first_write_ns is not None else None,
            "max_read_duration_ns": max_read_ns, "max_ffmpeg_write_duration_ns": max_write_ns,
            "max_read_start_interval_ns": max_interval_ns, "max_between_read_gap_ns": max_gap_ns,
            "read_error": read_error,
        })
        _audio_timing_event("audio_relay_summary", **summary)



def _wav_audio_metadata(path):
    """Return frames/rate/channel metadata for PCM and IEEE-float WAV files."""
    try:
        with wave.open(str(path), "rb") as wav_file:
            return (
                wav_file.getnframes(), wav_file.getframerate(),
                wav_file.getnchannels(), wav_file.getsampwidth(), 1,
            )
    except (OSError, EOFError, wave.Error):
        pass

    # Python's wave module rejects IEEE-float WAV (format tag 3) on
    # supported Python versions. Parse the RIFF chunks so float32 capture
    # remains a valid, measurable recording instead of being mistaken for
    # an empty WAV.
    try:
        with Path(path).open("rb") as wav_file:
            header = wav_file.read(12)
            if len(header) != 12 or header[:4] not in (b"RIFF", b"RF64") or header[8:] != b"WAVE":
                return None
            fmt = None
            data_size = None
            while True:
                chunk_header = wav_file.read(8)
                if len(chunk_header) != 8:
                    break
                chunk_id, chunk_size = struct.unpack("<4sI", chunk_header)
                chunk_data = wav_file.read(chunk_size)
                if len(chunk_data) != chunk_size:
                    return None
                if chunk_id == b"fmt ":
                    fmt = chunk_data
                elif chunk_id == b"data":
                    data_size = chunk_size
                if chunk_size & 1:
                    wav_file.seek(1, 1)
                if fmt is not None and data_size is not None:
                    break
            if fmt is None or len(fmt) < 16 or data_size is None:
                return None
            format_tag, channels, rate, _byte_rate, block_align, bits = struct.unpack_from("<HHIIHH", fmt)
            if format_tag == 0xFFFE and len(fmt) >= 40:
                format_tag = struct.unpack_from("<H", fmt, 24)[0]
            if format_tag not in (1, 3) or block_align <= 0 or rate <= 0:
                return None
            return data_size // block_align, rate, channels, bits // 8, format_tag
    except (OSError, EOFError, struct.error):
        return None


def _wav_audio_frame_count(path):
    """Return decoded PCM/float frame count; a WAV header alone is not audio."""
    metadata = _wav_audio_metadata(path)
    return metadata[0] if metadata else 0


def _wav_audio_duration(path):
    """Return actual WAV duration using the sample rate stored in its header."""
    metadata = _wav_audio_metadata(path)
    if not metadata or metadata[1] <= 0:
        return 0.0
    return metadata[0] / metadata[1]


def record_and_save_video(
    session: GeckoSession,
    args: argparse.Namespace,
    ffmpeg_bin: str,
    dest_dir: Path,
    monitor_source: str,
    stop_event: threading.Event | None = None,
    capture_profile=None,
) -> Path:
    capture_profile = capture_profile or RAW_CAPTURE_CANDIDATES[0]
    print("Автообнаружение видео (ждите начала воспроизведения)...")
    previous_identity = getattr(session, "_autorecord_last_video_identity", None)
    info, sample_host_before, sample_host_after = wait_for_new_playback(
        session, previous_identity, _ELEMENT_GEOMETRY_SCRIPT, _is_new_video,
    )
    if info is not None:
        browser_perf_ms = info.get("browserPerfNowMs")
        if isinstance(browser_perf_ms, (int, float)):
            info["_browser_clock_offset"] = (
                (sample_host_before + sample_host_after) / 2.0
                - float(browser_perf_ms) / 1000.0
            )
            info["_browser_clock_uncertainty"] = (
                sample_host_after - sample_host_before
            ) / 2.0
    if info is None:
        raise TimeoutError("Не дождался начала нового видео.")
    capture_detected_at = time.monotonic()
    _audio_timing_event(
        "player_playback_detected", video_id=info.get("videoId"),
        src=info.get("src"), current_time=info.get("currentTime"),
        duration=info.get("duration"), ready_state=info.get("readyState"),
        paused=info.get("paused"), browser_perf_ms=info.get("browserPerfNowMs"),
    )

    container_id = args.container
    container = get_container(container_id)
    is_video = container is not None and container.kind == "video"

    # Capture to a temporary video-ID-based name until the title is stable.
    provisional_id = (info.get("videoId") or "").strip()
    provisional_name = f"YouTube_{provisional_id}" if provisional_id else "YouTube_video"
    duration = info.get("duration", -1)
    expected_time = duration if duration and duration > 0 else 3600
    if duration and duration > 0:
        print(f"Длительность: {duration:.1f}s")
    else:
        print("WARNING: не удалось определить длительность видео заранее.", file=sys.stderr)

    raw_wav, final_video_only, _provisional_out = _build_paths(
        dest_dir, provisional_name, is_video, container_id,
    )
    capture_error = None
    audio_clock = AudioClock(capture_profile.rate * capture_profile.frame_size)
    video_spawned_at = play_started_at = None

    parec_proc = ffmpeg_audio_proc = ffmpeg_video_proc = None
    audio_relay_thread = None
    audio_relay_summary = {}
    audio_relay_errors = []
    recording_reason = "capture_error"
    try:
        audio_capture_start_ns = time.monotonic_ns()
        _audio_timing_event(
            "video_detected", video_id=info.get("videoId"), src=info.get("src"),
            current_time=info.get("currentTime"), duration=info.get("duration"),
            ready_state=info.get("readyState"), paused=info.get("paused"),
            browser_perf_ms=info.get("browserPerfNowMs"), monitor_source=monitor_source,
            audio_format=capture_profile.parec_format, sample_rate=capture_profile.rate, channels=capture_profile.channels,
        )
        # Держим ролик на паузе в начале, пока не готовы оба захвата.
        info["currentTime"] = hold_at_start(session)
        parec_command = parec_raw_capture_args(monitor_source, capture_profile)
        parec_spawned_ns = time.monotonic_ns()
        parec_proc = subprocess.Popen(parec_command, stdout=subprocess.PIPE)
        _audio_timing_event("parec_spawned", pid=parec_proc.pid,
            elapsed_since_detection_ns=time.monotonic_ns()-audio_capture_start_ns,
            monitor_source=monitor_source, command=parec_command)
        parec_attach_probe_thread = threading.Thread(
            target=_wait_for_parec_pulse_stream,
            args=(parec_proc.pid, monitor_source, parec_spawned_ns),
            name="avsi-parec-pulse-attach-probe", daemon=True,
        )
        parec_attach_probe_thread.start()
        parec_first_data_event = threading.Event()
        if sys.platform.startswith("linux"):
            pulse_state_thread = threading.Thread(
                target=_watch_parec_pulse_state,
                args=(parec_proc.pid, monitor_source, audio_capture_start_ns, parec_first_data_event),
                kwargs={"firefox_root_pid": session.firefox_pid},
                name="avsi-parec-pulse-state", daemon=True,
            )
            pulse_state_thread.start()
        ffmpeg_audio_proc = subprocess.Popen(
            ffmpeg_raw_wav_args(ffmpeg_bin, raw_wav, capture_profile), stdin=subprocess.PIPE,
        )
        _audio_timing_event("ffmpeg_spawned", pid=ffmpeg_audio_proc.pid,
            elapsed_since_detection_ns=time.monotonic_ns()-audio_capture_start_ns,
            output=str(raw_wav))
        if sys.platform.startswith("linux"):
            readiness_thread = threading.Thread(
                target=_watch_parec_stdout_readable,
                args=(parec_proc.stdout, time.monotonic_ns()),
                name="avsi-parec-stdout-readiness", daemon=True,
            )
            readiness_thread.start()
        audio_relay_thread = threading.Thread(
            target=_relay_parec_to_ffmpeg,
            args=(parec_proc.stdout, ffmpeg_audio_proc.stdin, audio_relay_summary, audio_relay_errors, capture_profile.rate * _AUDIO_RELAY_BLOCK_MS // 1000 * capture_profile.frame_size, parec_first_data_event, capture_profile, audio_clock),
            name="avsi-youtube-audio-relay", daemon=True,
        )
        audio_relay_thread.start()
        _audio_timing_event("audio_relay_started",
            elapsed_since_detection_ns=time.monotonic_ns()-audio_capture_start_ns,
            block_ms=_AUDIO_RELAY_BLOCK_MS)

        detected_at = float(info.get("currentTime") or 0.0)
        print(f"YouTube currentTime при обнаружении: {detected_at:.3f}s")
        print(
            f"Аудиозахват запущен через {time.monotonic() - capture_detected_at:.3f}s "
            f"после обнаружения (currentTime={detected_at:.3f}s)."
        )
        if is_video:
            try_maximize_and_fullscreen(session)
            geom = get_video_screen_geometry(session)
            print(f"Область захвата экрана: {geom['capture_width']}x{geom['capture_height']} "
                  f"@ ({geom['capture_x']},{geom['capture_y']})  "
                  f"(нативное разрешение видео: {geom.get('videoWidth')}x{geom.get('videoHeight')})")


        # --- видео: захват экрана прямо в целевой видеокодек (если выбран
        # видео-контейнер) — бэкенд (x11grab / wf-recorder под Wayland)
        # выбирается автоматически или явно флагом --display-server ---
        if is_video:
            video_spawned_at = time.time()
            ffmpeg_video_proc = start_video_capture(
                ffmpeg_bin, container_id, geom, args.fps, final_video_only,
                display_server=getattr(args, "display_server", "auto"),
            )
        # Оба захвата стартуют параллельно, ждём их уже после запуска.
        if not audio_clock.ready.wait(timeout=5):
            raise RuntimeError("Захват звука не начал передавать данные.")
        if is_video:
            wait_for_video_capture(ffmpeg_video_proc, final_video_only)

        buffering_wait = wait_until_ready(session)
        print(f"Ожидание буферизации плеера (с): {buffering_wait:.3f}")
        play_started_at = start_playback(session)
        if info.get("_held_at"):
            print(f"Задержка старта после нажатия play (с): {play_started_at - info['_held_at']:.3f}")

        # Название узнаём уже во время воспроизведения: пока ролик на паузе,
        # это ожидание было бы видно как задержка старта.
        title_wait_started = time.monotonic()
        detected_title = _wait_for_video_title(session, info)
        title_wait_elapsed = time.monotonic() - title_wait_started
        _audio_timing_event(
            "youtube_title_resolved", elapsed_ns=round(title_wait_elapsed * 1_000_000_000),
            title_available=bool(detected_title), title=detected_title,
            video_id=info.get("videoId"),
        )
        matches, current_info = _video_snapshot_matches(session, info)
        current_time_after_title = float((current_info or {}).get("currentTime") or 0.0)
        print(
            f"Ожидание названия заняло {title_wait_elapsed:.3f}s; "
            f"currentTime после ожидания: {current_time_after_title:.3f}s."
        )
        if not matches:
            raise RuntimeError(
                "YouTube сменил видео во время запуска записи; фрагмент отброшен."
            )
        if not detected_title:
            video_id = (info.get("videoId") or "").strip()
            detected_title = f"YouTube_{video_id}" if video_id else "YouTube_video"
            print(
                "WARNING: YouTube не предоставил название ролика после повторных "
                "попыток; использую идентификатор видео.",
                file=sys.stderr,
            )
        out_name = args.out_name or sanitize_filename(detected_title)
        print(f"Обнаружено видео: \"{detected_title}\"")
        session._autorecord_last_video_identity = _video_identity(info)

        print("Запись идёт — жду события окончания видео (Ctrl+C для отмены)...")
        # ВАЖНО: Ctrl+C / "Стоп" из GUI (SIGINT) прилетает СЮДА, пока мы
        # ждём естественного конца видео. Раньше KeyboardInterrupt отсюда
        # просто пролетал насквозь через этот try/finally (finally
        # корректно останавливал захват — сырые .mkv/.wav оставались на
        # диске, — но САМО ИСКЛЮЧЕНИЕ продолжало лететь дальше и выходило
        # из функции целиком, минуя ВЕСЬ код кодирования/сшивания звука
        # ниже). Именно поэтому ручная остановка через GUI никогда не
        # доходила до конвертации/запаковки: функция обрывалась раньше,
        # чем успевала до этого дойти. Ловим здесь и считаем это таким же
        # полноправным "концом записи", как естественное окончание видео,
        # — код кодирования/сшивания ниже выполняется в точности так же.
        try:
            reason = wait_for_video_end(
                session, expected_time,
                video_id=info.get("videoId"), expected_src=info.get("src"),
            )
            ended_perf_ms = getattr(session, "_autorecord_last_state", {}).get("endedPerfMs")
            if ended_perf_ms is not None and info.get("_browser_clock_offset") is not None:
                session._autorecord_ended_host_monotonic = (
                    float(ended_perf_ms) / 1000.0 + info["_browser_clock_offset"]
                )
                session._autorecord_ended_clock_uncertainty = info.get(
                    "_browser_clock_uncertainty", 0.0
                )
            if reason == "ended":
                # Следующий ролик плейлиста подождёт на паузе, пока
                # кодируется этот.
                arm_playback_gate(
                    session, session._autorecord_last_video_identity, seconds=600)
        except KeyboardInterrupt:
            reason = "interrupted"
            if stop_event is not None:
                stop_event.set()
        recording_reason = reason
        print(f"Событие окончания: {reason}")
        final_player_state = getattr(session, "_autorecord_last_state", None) or {}
        player_media_elapsed = max(
            0.0, float(final_player_state.get("currentTime") or 0.0)
            - float(info.get("currentTime") or 0.0),
        )
        _audio_timing_event(
            "player_recording_boundary", reason=reason, state=final_player_state,
            player_media_elapsed_seconds=player_media_elapsed,
            ended_host_monotonic=getattr(session, "_autorecord_ended_host_monotonic", None),
            ended_clock_uncertainty=getattr(session, "_autorecord_ended_clock_uncertainty", None),
        )
        if reason == "ended":
            _drain_audio_output_after_end(session, monitor_source)

    except Exception as exc:
        capture_error = exc
    finally:
        print("Останавливаю захват...")
        restore_player_ui(session)
        # SIGINT останавливает parec; relay дочитывает EOF и закрывает stdin FFmpeg.
        _stop_parec_capture(parec_proc)
        _audio_timing_event(
            "parec_process_exited",
            returncode=parec_proc.returncode if parec_proc is not None else None,
        )
        if audio_relay_thread is not None:
            audio_relay_thread.join(timeout=15)
            if audio_relay_thread.is_alive():
                _audio_timing_event("audio_relay_join_timeout", timeout_seconds=15)
                if ffmpeg_audio_proc is not None and ffmpeg_audio_proc.poll() is None:
                    ffmpeg_audio_proc.terminate()
                audio_relay_thread.join(timeout=5)
        if ffmpeg_video_proc is not None and ffmpeg_video_proc.poll() is None:
            ffmpeg_video_proc.terminate()
        if ffmpeg_audio_proc is not None:
            try:
                ffmpeg_audio_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                ffmpeg_audio_proc.terminate()
                ffmpeg_audio_proc.wait(timeout=10)
            _audio_timing_event(
                "ffmpeg_audio_process_exited", returncode=ffmpeg_audio_proc.returncode,
                wav_exists=raw_wav.exists(),
                wav_size_bytes=raw_wav.stat().st_size if raw_wav.exists() else 0,
            )
        if audio_relay_errors and capture_error is None:
            capture_error = audio_relay_errors[0]
        final_player_state = getattr(session, "_autorecord_last_state", None) or {}
        player_media_elapsed = max(
            0.0, float(final_player_state.get("currentTime") or 0.0)
            - float(info.get("currentTime") or 0.0),
        )
        pcm_elapsed = audio_relay_summary.get("captured_audio_duration_ns", 0) / 1_000_000_000
        first_pcm_elapsed = audio_relay_summary.get("first_pcm_elapsed_ns")
        _audio_timing_event(
            "audio_vs_player_duration",
            reason=recording_reason,
            player_media_elapsed_seconds=player_media_elapsed,
            pcm_audio_duration_seconds=pcm_elapsed,
            pcm_minus_player_elapsed_seconds=pcm_elapsed-player_media_elapsed,
            pcm_minus_player_elapsed_frames=round((pcm_elapsed-player_media_elapsed)*capture_profile.rate),
            first_pcm_after_relay_start_ns=first_pcm_elapsed,
            relay_summary=audio_relay_summary,
        )
        if ffmpeg_video_proc is not None:
            try:
                ffmpeg_video_proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                ffmpeg_video_proc.kill()

    if capture_error is not None:
        raw_wav.unlink(missing_ok=True)
        if final_video_only is not None:
            final_video_only.unlink(missing_ok=True)
        raise capture_error

    # Allocate the final user-facing name only after capture handles are closed.
    final_raw_wav, final_video_only_path, final_out = _build_paths(
        dest_dir, out_name, is_video, container_id,
    )
    if raw_wav != final_raw_wav:
        raw_wav.replace(final_raw_wav)
    if is_video and final_video_only != final_video_only_path:
        final_video_only.replace(final_video_only_path)
    raw_wav = final_raw_wav
    final_video_only = final_video_only_path

    if not raw_wav.exists() or raw_wav.stat().st_size == 0:
        raise RuntimeError("Аудиофайл записи пуст или не создан.")

    # Совмещаем начало звука с первым кадром видео (без видео — со стартом плеера).
    if audio_clock.t0 is not None:
        if is_video:
            sync_point = video_start_time(ffmpeg_bin, final_video_only, video_spawned_at)
        else:
            sync_point = play_started_at
        if sync_point is not None:
            delay = audio_delay_seconds() if is_video else 0.0
            if delay:
                print(f"Поправка синхронизации, задержка звука (мс): {delay * 1000:.0f}")
            cut = (cut_lead_in(ffmpeg_bin, final_video_only, play_started_at - sync_point)
                   if is_video else 0.0)
            offset = cut + sync_point - delay - audio_clock.t0
            print(f"Синхронизация: отрезаю {offset:.3f}s в начале аудио.")
            trim_audio_start(ffmpeg_bin, raw_wav, offset)

    audio_frames = _wav_audio_frame_count(raw_wav)
    if audio_frames <= 0:
        raw_wav.unlink(missing_ok=True)
        raise RuntimeError(
            "Захват звука не содержит ни одного PCM-кадра; пустой MP3/видеофайл "
            "не будет создан и не будет засчитан как сохранённая запись."
        )
    audio_duration = _wav_audio_duration(raw_wav)
    print(
        f"Получено аудио: {audio_frames} PCM-кадров, "
        f"{audio_duration:.3f}s (WAV до кодирования)."
    )

    if not is_video:
        # Чисто звук: тот же путь кодирования, что и в Suno-бэкенде.
        encode_final_audio(ffmpeg_bin, raw_wav, final_out, container_id)
        print(f"Готово (только звук): {final_out}")
        return final_out

    if not final_video_only.exists() or final_video_only.stat().st_size == 0:
        raise RuntimeError("Видеофайл записи пуст или не создан.")

    audio_container_id = getattr(args, "audio_container", None)
    audio_mux_args, audio_note = resolve_video_mux_audio_args(ffmpeg_bin, container_id, audio_container_id, capture_profile)
    if audio_note:
        print(f"WARNING: {audio_note}", file=sys.stderr)

    audio_desc = audio_container_id or (f"PCM24 {capture_profile.rate}Hz (video mux)" if not audio_note else "fallback (см. предупреждение выше)")
    print(f"Кодирую звук ({audio_desc}) и сшиваю с видео в {container_id} ({final_out.name})...")
    # H.264 (все видео-контейнеры, кроме webm, который использует VP9)
    # записан video-only захватом в length-prefixed (avcC) форме, как её
    # хранит промежуточный matroska-контейнер. AVI ожидает "сырую"
    # Annex-B форму (со стартовыми кодами) — без конвертации ffmpeg прямо
    # отказывается копировать поток корректно ("H.264 bitstream
    # malformed, no startcode found" — проверено эмпирически) и результат
    # получается ПОВРЕЖДЁННЫМ, даже когда какой-то файл всё же
    # записывается. h264_mp4toannexb — штатный ffmpeg-фильтр именно для
    # этого преобразования; он безопасен (no-op) и для контейнеров, где
    # эта конвертация не обязательна (mp4/mkv/mov/flv/3gp — проверено
    # эмпирически на каждом), поэтому применяется единообразно для всех
    # h264-контейнеров. Для webm (VP9) фильтр НЕ применяется — он
    # специфичен для H.264 и к VP9-потоку неприменим.
    video_copy_args = ["-c:v", "copy"]
    if _VIDEO_CONTAINER_REQUIRED_ENCODER[container_id] == "libx264":
        video_copy_args += ["-bsf:v", "h264_mp4toannexb"]
    try:
        subprocess.run(
            [
                ffmpeg_bin, "-hide_banner", "-loglevel", "warning", "-y",
                "-i", str(final_video_only),
                "-i", str(raw_wav),
                *video_copy_args,
                *audio_mux_args,
                "-shortest",
                "-f", FFMPEG_MUXER_NAME[container_id],
                str(final_out),
            ],
            check=True,
        )
    except subprocess.CalledProcessError as exc:
        # НЕ удаляем видео-только и wav-файлы при неудаче: если бы мы
        # молча стёрли их, пользователь остался бы вообще без записи.
        # Вместо этого явно сообщаем, что итоговый файл В ВЫБРАННОМ
        # КОНТЕЙНЕРЕ не был создан, и что сырые видео/звук всё ещё лежат
        # на диске — это как раз тот случай, который раньше выглядел как
        # "почему-то сохранилось в mkv вместо выбранного контейнера": на
        # самом деле сшивание в конечный контейнер просто не удавалось, а
        # промежуточный _video_only.mkv молча оставался единственным
        # файлом в папке назначения.
        raise RuntimeError(
            f"Не удалось сшить звук и видео в {container_id} ({exc}). "
            f"Исходники сохранены отдельно и НЕ удалены: видео без звука — "
            f"{final_video_only}, звук — {raw_wav}."
        ) from exc

    raw_wav.unlink(missing_ok=True)
    final_video_only.unlink(missing_ok=True)
    print(f"Готово: {final_out}")
    return final_out


def _build_paths(dest_dir: Path, out_name: str, is_video: bool, container_id: str | None):
    """Подбирает пути под ОДНИМ общим уникальным именем ('candidate'), так
    чтобы raw_wav / video_only / final_out для одной записи всегда
    совпадали по базовому имени (и не "разъезжались" на _01/_02, если,
    например, .wav с таким именем уже существует, а итоговый файл — ещё
    нет). Уникальность проверяется по ИТОГОВОМУ файлу — это то, что
    реально должно не перезаписаться."""
    base = sanitize_filename(out_name)
    final_suffix = get_container(container_id).extension if is_video else output_suffix_for_container(container_id)

    candidate = base
    counter = 0
    while (dest_dir / f"{candidate}{final_suffix}").exists():
        counter += 1
        candidate = f"{base}_{counter:02d}"

    raw_wav = dest_dir / f"{candidate}_capture.wav"
    final_out = dest_dir / f"{candidate}{final_suffix}"
    if is_video:
        video_only = dest_dir / f"{candidate}_video_only.mkv"
        return raw_wav, video_only, final_out
    return raw_wav, None, final_out


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url", nargs="?", default="https://www.youtube.com",
                     help="Ссылка на YouTube (видео или главная страница; конкретное видео "
                          "определяется автоматически по факту начала воспроизведения)")
    ap.add_argument("out_name", nargs="?", default=None,
                     help="Имя выходного файла. Если не указано — берётся из заголовка вкладки")
    ap.add_argument("-d", "--destination", default=".", help="Папка сохранения (по умолчанию текущая)")
    ap.add_argument("--profile", default=None, help="Путь к профилю Firefox")
    ap.add_argument("--firefox-binary", default=None, help="Путь к бинарнику firefox-bin")
    ap.add_argument("--firefox-wait-timeout", type=float, default=60.0)
    ap.add_argument("--headless", action="store_true",
                     help="ВНИМАНИЕ: с headless видео-захват экрана (x11grab/wf-recorder) не "
                          "работает (нечего захватывать без реального окна) — используйте "
                          "только для audio-контейнеров.")
    ap.add_argument("--no-profile-copy", action="store_true")
    ap.add_argument("--no-firefox-cache", action="store_true",
                     help="Не использовать сохранённую с прошлого запуска копию профиля/путь "
                          "к firefox-bin — определить их заново (нужен запущенный основной "
                          "firefox-bin), и обновить кэш результатом")
    ap.add_argument("--reset-firefox-cache", action="store_true",
                     help="Стереть сохранённую копию профиля и путь к firefox-bin, затем выйти")
    ap.add_argument("--fps", type=int, default=60, help="Частота кадров захвата экрана (по умолчанию 60)")
    ap.add_argument(
        "--display-server", default="auto", choices=["auto", "x11", "wayland"],
        help="Какой бэкенд захвата экрана использовать для видео: 'x11' "
             "(ffmpeg x11grab, в т.ч. через XWayland), 'wayland' "
             "(wf-recorder, нужен для wlroots-композиторов), или 'auto' "
             "(определить по XDG_SESSION_TYPE/WAYLAND_DISPLAY, по умолчанию).",
    )
    ap.add_argument(
        "--container", default=None,
        choices=["mp4", "mkv", "webm", "avi", "mov", "flv", "3gp", "mp3", "aac", "ogg", "flac"],
        help="Видео- или audio-контейнер (audio-контейнер = записать только звук, без видео). "
             "Если не задано — поведение как в Suno: WAV в фактическом формате захвата без видео.",
    )
    ap.add_argument(
        "--audio-container", default=None, choices=["mp3", "aac", "ogg", "flac"],
        help="Контейнер ЗВУКА ВНУТРИ видео (независимо от --container для видео). "
             "Имеет смысл только вместе с видео-контейнером (--container mp4/mkv/webm/"
             "avi/mov/flv/3gp) — не все видео-контейнеры поддерживают все audio-"
             "контейнеры (см. format_options.VIDEO_AUDIO_COMPAT), несовместимая пара "
             "будет отклонена с понятным сообщением. Если не задано — звук в видео "
             "остаётся несжатый PCM-звук там, где контейнер это физически поддерживает "
             "(mp4/mkv/avi/mov); для webm/flv/3gp, чья спецификация в принципе не "
             "допускает сырой WAV/PCM, используется лучший практически доступный "
             "вариант (см. предупреждение в выводе).",
    )
    ap.add_argument("--list-audio-devices", action="store_true")
    ap.add_argument("--no-auto-ffmpeg", action="store_true",
                     help="Не скачивать статическую сборку ffmpeg, даже если у системного "
                          "ffmpeg нет кодека, нужного для выбранного --container (libx264/"
                          "libvpx-vp9 для видео, libmp3lame/libvorbis/flac для аудио)")
    args = ap.parse_args()

    if args.list_audio_devices:
        list_audio_devices()
        return 0

    if args.reset_firefox_cache:
        clear_firefox_cache()
        print("Кэш профиля/бинарника Firefox очищен.")
        return 0

    cleanup_autorecord_firefox_profiles()

    container = get_container(args.container)
    is_video = container is not None and container.kind == "video"
    if is_video and args.headless:
        print("ERROR: видео-запись несовместима с --headless (нечего захватывать "
              "захватом экрана — ни x11grab, ни wf-recorder).", file=sys.stderr)
        return 1

    if args.audio_container and not is_video:
        print(
            "ERROR: --audio-container имеет смысл только вместе с видео-"
            "контейнером (--container mp4/mkv/webm/avi/mov/flv/3gp) — для "
            "чисто аудио-записи используйте сам --container "
            "(mp3/aac/ogg/flac).",
            file=sys.stderr,
        )
        return 1
    if args.audio_container and is_video:
        compat = compatible_audio_choices(args.container)
        if args.audio_container not in compat:
            readable = ", ".join(compat) if compat else "(нет совместимых audio-контейнеров)"
            print(
                f"ERROR: audio-контейнер '{args.audio_container}' несовместим с "
                f"видео-контейнером '{args.container}'. Совместимые варианты для "
                f"{args.container}: {readable}.",
                file=sys.stderr,
            )
            return 1

    profile_path, firefox_binary, pending_close_pid, use_profile_copy = resolve_firefox_launch_plan(
        args.profile, args.firefox_binary, wait_timeout=args.firefox_wait_timeout,
        use_cache=not args.no_firefox_cache,
    )
    if args.no_profile_copy:
        use_profile_copy = False

    dest_dir = Path(args.destination).expanduser().resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)

    ensure_parec()
    ffmpeg_bin = resolve_ffmpeg_bin_for_container(
        args.container, audio_container_id=args.audio_container,
        auto_download=not args.no_auto_ffmpeg,
    )
    print(f"Использую ffmpeg: {ffmpeg_bin}")
    print(f"Контейнер: {args.container or 'не выбран -> WAV 96kHz/24bit, без видео'}")
    if is_video:
        print(f"Аудио внутри видео: {args.audio_container or 'не выбран -> WAV 96kHz/24bit (где это поддерживает контейнер)'}")

    if not use_profile_copy and not args.no_profile_copy:
        apply_fullscreen_prefs(profile_path)  # кэшированная копия профиля
    print("Запускаю geckodriver + firefox-bin...")
    session = GeckoSession(
        profile_path, headless=args.headless, firefox_binary=firefox_binary,
        pending_close_pid=pending_close_pid, use_profile_copy=use_profile_copy,
    )

    print("Настраиваю изоляцию звука (запись только из этого Firefox)...")
    audio_isolator = FirefoxAudioIsolator(session.firefox_pid)
    try:
        monitor_source = audio_isolator.start()
    except Exception:
        session.quit()
        raise
    print(f"Захват звука изолирован: {monitor_source}")
    _audio_timing_event(
        "pulse_audio_isolation_ready", firefox_pid=session.firefox_pid,
        monitor_source=monitor_source,
        null_sink_name=getattr(audio_isolator, "null_sink_name", None),
    )

    keepalive_proc = start_silence_keepalive(audio_isolator.null_sink_name)
    try:
        capture_profile = select_capture_profile(monitor_source)
        print(f"Формат захвата выбран: {capture_profile.rate} Hz, {capture_profile.label}, {capture_profile.channels} ch ({capture_profile.frame_size} bytes/frame).")
    except Exception:
        if keepalive_proc is not None:
            keepalive_proc.stop()
        audio_isolator.stop()
        session.quit()
        raise

    saved: list[Path] = []
    stop_event = threading.Event()
    try:
        navigate_with_retry(session, args.url)
        print(f"Открыл {args.url}.")
        print("Нажмите play на нужном видео. Скрипт работает непрерывно — Ctrl+C для остановки.")
        while True:
            try:
                final_out = record_and_save_video(
                    session, args, ffmpeg_bin, dest_dir, monitor_source, stop_event, capture_profile=capture_profile,
                )
                saved.append(final_out)
                if stop_event.is_set():
                    # Остановлено пользователем (Ctrl+C / кнопка "Стоп" в
                    # GUI) ВО ВРЕМЯ этой записи — она уже полностью
                    # доведена до конца (кодирование звука + сшивание с
                    # видео в выбранный контейнер выполнены как обычно,
                    # см. record_and_save_video), поэтому дальше просто
                    # завершаем сессию, а не ждём следующее видео.
                    print("\nОстановлено пользователем — запись сохранена, завершаю сессию.")
                    break
                print("Жду следующее видео (откройте и нажмите play)...")
            except KeyboardInterrupt:
                # Ctrl+C ДО начала воспроизведения (пока ждём автообнаружение
                # видео) — записывать ещё нечего, отменяем как раньше.
                raise
            except Exception as exc:
                if _looks_like_network_error(exc):
                    print(f"Похоже, пропал интернет ({exc}).", file=sys.stderr)
                    wait_for_internet()
                else:
                    print(f"ERROR при обработке видео: {exc}", file=sys.stderr)
                    time.sleep(2)
                continue
    except KeyboardInterrupt:
        print("\nОстановлено пользователем (Ctrl+C).")
    finally:
        session.quit()
        cleanup_autorecord_firefox_profiles()
        if keepalive_proc is not None:
            keepalive_proc.stop()
        audio_isolator.stop()

    if not saved:
        print("ERROR: не удалось сохранить ни одного файла.", file=sys.stderr)
        return 1
    print(f"Всего сохранено: {len(saved)}")
    for p in saved:
        print(f"  - {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
