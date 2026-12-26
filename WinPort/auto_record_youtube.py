"""
auto_record_youtube.py (Windows редакция)

Аналог auto_record_suno.py для YouTube: та же схема запуска отдельного
изолированного Firefox через geckodriver и та же изоляция звука (WASAPI
Process Loopback — только звук этого firefox.exe и его дочерних процессов, либо
аварийный режим --capture-mode device), но добавлена запись ВИДЕО через захват
экрана (ffmpeg gdigrab, см. screen_capture.py), синхронно со звуком, и
кодирование в выбранный пользователем видео-контейнер (mp4/mkv/webm/avi/mov/
flv/3gp) или, если выбран audio-контейнер — запись только звука (без видео
вообще), как в Suno.

Специально НЕ дублирует код запуска Firefox/изоляции звука — импортирует эти
функции и классы напрямую из auto_record_suno.py (файл должен лежать рядом).
Это гарантирует, что оба бэкенда используют одну и ту же проверенную логику
для этой части.

Портировано из Linux-версии без изменения логики. Отличия — только там, где
этого требует платформа:
  - звук: вместо parec/PulseAudio — WASAPI-захват (win_audio_loopback.py) ->
    ffmpeg (stdin) -> WAV в фактическом формате захвата, как в Windows-версии Suno;
  - видео: вместо x11grab / wf-recorder — ffmpeg gdigrab (screen_capture.py);
    выбора «сервера отображения» (--display-server) на Windows нет;
  - остановка захвата видео — командой 'q' ffmpeg (а не SIGTERM);
  - управление из GUI — строкой STOP в stdin (--control-stdin), см. win_stdio.py;
  - поддержан --capture-mode device (аварийный режим захвата звука без
    изоляции по процессу — та же функция, что и у Suno);
  - при закрытии/падении Firefox браузер перезапускается (как в Windows-Suno).

--------------------------------------------------------------------
ВАЖНОЕ ОГРАНИЧЕНИЕ (прочитайте перед использованием):
--------------------------------------------------------------------
Запись видео сделана через захват экрана (gdigrab), а не через перехват самого
видеопотока YouTube. Это значит: скрипт записывает то, что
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
import subprocess
import struct
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
import time
import wave
from pathlib import Path

# --- переиспользуем проверенную логику запуска Firefox/изоляции звука ---
from auto_record_suno import (
    ensure_geckodriver,           # noqa: F401 (used indirectly via GeckoSession)
    resolve_firefox_launch_plan,
    clear_firefox_cache,
    cleanup_autorecord_firefox_profiles,
    _autorecord_pid_is_alive,
    GeckoSession,
    BrowserGoneError,
    LoopbackCaptureError,
    ProcessLoopbackCapture,
    DefaultDeviceLoopbackCapture,
    RecordingGate,
    _relay_audio_to_encoder,
    list_audio_devices,
    navigate_with_retry,
    wait_for_internet,
    _looks_like_network_error,
    sanitize_filename,
    setup_control_channel,
    resolve_ffmpeg_bin as resolve_ffmpeg_bin_audio,
    resolve_ffmpeg_bin_for_encoder,
    _ffmpeg_has_encoder,
    ensure_ffmpeg_with_mp3,
)
from i18n import tr
from format_options import (
    FFMPEG_MUXER_NAME,
    compatible_audio_choices,
    get_container,
)
from encode_helpers import (
    ffmpeg_raw_wav_args_dynamic,
    encode_final_audio,
    output_suffix_for_container,
    resolve_video_mux_audio_args,
)
from playback_sync import (
    audio_delay_seconds, cut_lead_in, hold_at_start, is_ad_showing, restore_player_ui,
    apply_fullscreen_prefs, arm_playback_gate, wait_for_new_playback, wait_for_player_layout, start_playback,
    trim_audio_start, video_start_time, wait_for_video_capture,
    wait_until_ready,
)
from screen_capture import (
    start_video_capture,
    request_video_stop,
    wait_video_capture,
    ensure_dpi_aware,
)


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
    даже если в кэше (папка кэша auto_record_suno, ffmpeg.exe) уже лежала
    полная сборка с libx264/libvpx-vp9 — она просто никогда не
    проверялась и не использовалась для видео.

    Теперь видео-контейнеры используют ту же самую общую логику
    подбора/автозагрузки ffmpeg, что и аудио: сначала системный ffmpeg,
    затем (если разрешено auto_download) закешированная или заново
    скачанная Windows-сборка ffmpeg (gyan.dev essentials) — она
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
        if auto_download:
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
            f"которого нет в {ffmpeg_bin} (автозагрузка отключена флагом --no-auto-ffmpeg)."
        )
    return ffmpeg_bin


# --------------------------------------------------------------------------
# Определение геометрии видео-элемента на экране (для gdigrab)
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
const cleanTitle = value => (value || '').replace(/\\s*-\\s*YouTube\\s*$/, '').trim();
const isGenericTitle = value => !value || /^(youtube|home|)$/.test(value.toLowerCase());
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


def _drain_audio_output_after_end(session):
    """Leave the naturally ended player untouched; WASAPI capture.stop() shuts down capture."""
    # The ended event already marks the playback boundary. Do not issue a
    # second pause command before WASAPI capture is stopped; this can disturb
    # the final audio buffers still being delivered by the browser.
    return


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
        # через session._call (а не голый urllib): локальный HTTP-клиент воркера
        # не ходит через системный прокси и переводит сбои в BrowserGoneError
        session._call("POST", "/window/maximize", {}, timeout=10.0)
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
    # gdigrab/x264 требуют чётные размеры для большинства видеокодеков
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
        src: el.currentSrc || el.src || '',
        ended: !!el.ended,
        currentTime: Number(el.currentTime) || 0,
        duration: Number.isFinite(el.duration) && el.duration > 0
            ? el.duration
            : (details.videoId === videoId ? Number(details.lengthSeconds) : 0),
    };
    """
    state = session.execute_script(script)
    if state is None:
        return "player_missing"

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

    print(
        "WARNING: таймаут ожидания окончания исходного видео — останавливаю запись.",
        file=sys.stderr,
    )
    return "timeout"


# --------------------------------------------------------------------------
# Запись одного ролика
# --------------------------------------------------------------------------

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

    # wave.open() rejects IEEE-float WAV on supported Python versions.
    # Parse RIFF chunks so a valid float32 capture is not mistaken for empty.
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
    capture_factory,
    stop_event: threading.Event | None = None,
) -> Path:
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
    video_spawned_at = play_started_at = None

    capture = ffmpeg_audio_proc = ffmpeg_video_proc = relay_thread = None
    relay_stop_event = threading.Event()
    gate = RecordingGate(initially_open=True)   # без гейтинга пауз (см. шапку) — всегда открыт
    try:
        # --- аудио: WASAPI-захват -> ffmpeg -> сырой WAV в фактическом формате захвата, без гейтинга пауз (см. шапку) ---
        # Держим ролик на паузе в начале, пока не готовы оба захвата.
        info["currentTime"] = hold_at_start(session)
        # WASAPI инициализируется параллельно с разворачиванием окна: эти два
        # ожидания не зависят друг от друга.
        starter = ThreadPoolExecutor(max_workers=1)
        pending_capture = starter.submit(capture_factory)
        try:
            if is_video:
                try_maximize_and_fullscreen(session)
                geom = get_video_screen_geometry(session)
                print(f"Область захвата экрана: {geom['capture_width']}x{geom['capture_height']} "
                      f"@ ({geom['capture_x']},{geom['capture_y']})  "
                      f"(нативное разрешение видео: {geom.get('videoWidth')}x{geom.get('videoHeight')})")
        finally:
            # capture нужен и при ошибке выше, иначе захват нечем остановить.
            starter.shutdown(wait=True)
            if pending_capture.exception() is None:
                capture = pending_capture.result()
        capture = pending_capture.result()
        print(
            f"Запускаю запись звука (WASAPI [{capture.description}] -> ffmpeg -> "
            f"WAV {capture.sample_rate}Hz/{capture.channels}ch {capture.sample_fmt})..."
        )
        ffmpeg_audio_proc = subprocess.Popen(
            ffmpeg_raw_wav_args_dynamic(
                ffmpeg_bin, raw_wav, capture.sample_rate, capture.channels, capture.sample_fmt,
            ),
            stdin=subprocess.PIPE,
        )
        relay_thread = threading.Thread(
            target=_relay_audio_to_encoder,
            args=(capture.stdout, ffmpeg_audio_proc.stdin, gate, relay_stop_event, capture.bytes_per_frame),
            daemon=True,
        )
        relay_thread.start()

        detected_at = float(info.get("currentTime") or 0.0)
        print(f"YouTube currentTime при обнаружении: {detected_at:.3f}s")
        print(
            f"Аудиозахват запущен через {time.monotonic() - capture_detected_at:.3f}s "
            f"после обнаружения (currentTime={detected_at:.3f}s)."
        )
        # --- видео: захват экрана прямо в целевой видеокодек (если выбран
        # видео-контейнер) — ffmpeg gdigrab, см. screen_capture.py ---
        if is_video:
            video_spawned_at = time.time()
            ffmpeg_video_proc = start_video_capture(
                ffmpeg_bin, container_id, geom, args.fps, final_video_only,
            )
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
            detected_title = f"YouTube_{provisional_id}" if provisional_id else "YouTube_video"
            print("WARNING: название ролика не найдено в метаданных; использую идентификатор видео.", file=sys.stderr)
        out_name = args.out_name or sanitize_filename(detected_title)
        print(f"Обнаружено видео: \"{detected_title}\"")
        session._autorecord_last_video_identity = _video_identity(info)

        print("Запись идёт — жду события окончания видео (Ctrl+C для отмены)...")
        # ВАЖНО: Ctrl+C / "Стоп" из GUI (в Windows-версии — команда STOP через stdin,
        # которая тоже превращается в KeyboardInterrupt главного потока) прилетает
        # СЮДА, пока мы ждём естественного конца видео. Раньше KeyboardInterrupt
        # отсюда просто пролетал насквозь через этот try/finally (finally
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
            if reason == "ended":
                # Следующий ролик плейлиста подождёт на паузе, пока
                # кодируется этот.
                arm_playback_gate(
                    session, session._autorecord_last_video_identity, seconds=600)
        except KeyboardInterrupt:
            reason = "interrupted"
            if stop_event is not None:
                stop_event.set()
        print(f"Событие окончания: {reason}")
        if reason == "ended":
            _drain_audio_output_after_end(session)

    except Exception as exc:
        capture_error = exc
    finally:
        print("Останавливаю захват...")
        # Остановку видео (команда 'q' — ffmpeg дописывает контейнер) и звука
        # начинаем одновременно, затем ждём каждого.
        request_video_stop(ffmpeg_video_proc)
        restore_player_ui(session)
        relay_stop_event.set()
        if capture is not None:
            try:
                capture.stop(timeout=10)
            except Exception as exc:  # noqa: BLE001
                print(f"WARNING: не удалось штатно остановить захват звука ({exc}).", file=sys.stderr)
            if getattr(capture, "error", None) is not None:
                print(f"WARNING: захват звука прервался с ошибкой: {capture.error}", file=sys.stderr)
        if relay_thread is not None:
            relay_thread.join(timeout=10)
        if ffmpeg_audio_proc is not None:
            try:
                ffmpeg_audio_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                ffmpeg_audio_proc.terminate()
                try:
                    ffmpeg_audio_proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    ffmpeg_audio_proc.kill()
        wait_video_capture(ffmpeg_video_proc, timeout=15)

    if capture_error is not None:
        raw_wav.unlink(missing_ok=True)
        if final_video_only is not None:
            final_video_only.unlink(missing_ok=True)
        raise capture_error

    if ffmpeg_audio_proc is not None and ffmpeg_audio_proc.returncode not in (0, None):
        raise RuntimeError(
            f"ffmpeg завершился с ошибкой при захвате звука (код {ffmpeg_audio_proc.returncode}) "
            "— запись не удалась, см. вывод ffmpeg выше."
        )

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
    audio_started_at = getattr(capture, "started_at", None)
    if audio_started_at is not None:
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
            offset = cut + sync_point - delay - audio_started_at
            print(f"Синхронизация: отрезаю {offset:.3f}s в начале аудио.")
            trim_audio_start(ffmpeg_bin, raw_wav, offset)

    audio_frames = _wav_audio_frame_count(raw_wav)
    if audio_frames <= 0:
        raw_wav.unlink(missing_ok=True)
        raise RuntimeError(
            "Захват звука не содержит ни одного PCM-кадра; пустой MP3/видеофайл "
            "не будет создан и не будет засчитан как сохранённая запись."
        )
    if capture is not None and getattr(capture, "packet_count", 0) == 0:
        # pump_packets may insert timing silence while WASAPI itself delivers
        # no packets. Such padding must never turn a failed capture into a
        # seemingly valid silent recording.
        raw_wav.unlink(missing_ok=True)
        raise RuntimeError(
            "WASAPI не выдал ни одного аудиопакета; синтетическая тишина "
            "для сохранения тайминга не считается успешным захватом."
        )
    audio_duration = _wav_audio_duration(raw_wav)
    print(
        f"Получено аудио: {audio_frames} PCM-кадров, "
        f"{audio_duration:.3f}s (WAV до кодирования)."
    )

    if capture is not None and getattr(capture, "total_frames", 0) > 0 and getattr(capture, "audible_frames", 1) == 0:
        print(
            "WARNING: в записи только тишина — Firefox не отдал звук выбранному захвату. "
            "Проверьте, что видео действительно играет и не заглушено в микшере громкости; "
            "если повторяется — попробуйте аварийный режим (--capture-mode device).",
            file=sys.stderr,
        )

    if not is_video:
        # Чисто звук: тот же путь кодирования, что и в Suno-бэкенде.
        encode_final_audio(ffmpeg_bin, raw_wav, final_out, container_id)
        print(f"Готово (только звук): {final_out}")
        return final_out

    if not final_video_only.exists() or final_video_only.stat().st_size == 0:
        raise RuntimeError("Видеофайл записи пуст или не создан.")

    audio_container_id = getattr(args, "audio_container", None)
    audio_mux_args, audio_note = resolve_video_mux_audio_args(
        ffmpeg_bin, container_id, audio_container_id,
        capture.sample_rate, capture.channels,
    )
    if audio_note:
        print(f"WARNING: {audio_note}", file=sys.stderr)

    audio_desc = audio_container_id or (f"PCM24 {capture.sample_rate}Hz (video mux)" if not audio_note else "fallback (см. предупреждение выше)")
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
    ap.add_argument("--firefox-binary", default=None, help="Путь к firefox.exe (если не задан — определяется автоматически)")
    ap.add_argument("--headless", action="store_true",
                     help="ВНИМАНИЕ: с headless видео-захват экрана (gdigrab) не "
                          "работает (нечего захватывать без реального окна) — используйте "
                          "только для audio-контейнеров.")
    ap.add_argument("--no-profile-copy", action="store_true")
    ap.add_argument("--no-firefox-cache", action="store_true",
                     help="Не использовать сохранённую с прошлого запуска копию профиля/путь "
                          "к firefox.exe — определить их заново и обновить кэш результатом")
    ap.add_argument("--reset-firefox-cache", action="store_true",
                     help="Стереть сохранённую копию профиля и путь к firefox.exe, затем выйти")
    ap.add_argument("--fps", type=int, default=60, help="Частота кадров захвата экрана (по умолчанию 60)")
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
             "остаётся PCM24 на частоте фактического захвата там, где контейнер это физически поддерживает "
             "(mp4/mkv/avi/mov); для webm/flv/3gp, чья спецификация в принципе не "
             "допускает сырой WAV/PCM, используется лучший практически доступный "
             "вариант (см. предупреждение в выводе).",
    )
    ap.add_argument("--capture-mode", default="process", choices=["process", "device"],
                     help="'process' (по умолчанию) — изолированный захват только звука Firefox "
                          "(WASAPI Process Loopback, нужна Windows 10 2004+/11). 'device' — аварийный "
                          "fallback без изоляции: пишет ВЕСЬ звук системы (используйте, только если "
                          "'process' не работает на вашей машине).")
    ap.add_argument("--list-audio-devices", action="store_true",
                     help="Диагностика звука: устройства Windows + проверка запуска захвата, затем выйти")
    ap.add_argument("--no-auto-ffmpeg", action="store_true",
                     help="Не скачивать сборку ffmpeg автоматически, даже если у системного "
                          "ffmpeg нет кодека, нужного для выбранного --container (libx264/"
                          "libvpx-vp9 для видео, libmp3lame/libvorbis/flac для аудио)")
    ap.add_argument("--control-stdin", action="store_true",
                     help="Служебный флаг (его ставит GUI): слушать stdin — строка STOP или закрытие "
                          "канала останавливает запись штатно (вместо CTRL_BREAK, у GUI нет консоли)")
    args = ap.parse_args()

    if args.list_audio_devices:
        return list_audio_devices()

    if args.reset_firefox_cache:
        clear_firefox_cache()
        print("Кэш профиля/бинарника Firefox очищен.")
        return 0

    cleanup_autorecord_firefox_profiles(_autorecord_pid_is_alive)

    stop_event = threading.Event()
    setup_control_channel(args.control_stdin, on_stop=lambda _reason: stop_event.set())

    container = get_container(args.container)
    is_video = container is not None and container.kind == "video"
    if is_video and args.headless:
        print("ERROR: видео-запись несовместима с --headless (нечего захватывать "
              "захватом экрана — gdigrab).", file=sys.stderr)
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

    if is_video:
        # чтобы координаты страницы и размеры экрана мерились в одних физических пикселях
        ensure_dpi_aware()

    profile_path, firefox_binary, use_profile_copy = resolve_firefox_launch_plan(
        args.profile, args.firefox_binary, use_cache=not args.no_firefox_cache,
    )
    if args.no_profile_copy:
        use_profile_copy = False

    dest_dir = Path(args.destination).expanduser().resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg_bin = resolve_ffmpeg_bin_for_container(
        args.container, audio_container_id=args.audio_container,
        auto_download=not args.no_auto_ffmpeg,
    )
    print(f"Использую ffmpeg: {ffmpeg_bin}")
    print(f"Контейнер: {args.container or 'не выбран -> WAV в фактическом формате захвата, без видео'}")
    if is_video:
        print(f"Аудио внутри видео: {args.audio_container or 'не выбран -> WAV в фактическом формате захвата (где это поддерживает контейнер)'}")

    def launch_session() -> GeckoSession:
        return GeckoSession(
            profile_path, headless=args.headless, firefox_binary=firefox_binary,
            use_profile_copy=use_profile_copy,
        )

    if not use_profile_copy and not args.no_profile_copy:
        apply_fullscreen_prefs(profile_path)  # кэшированная копия профиля
    print("Запускаю geckodriver + firefox.exe...")
    session = launch_session()

    if args.capture_mode == "device":
        print(
            "WARNING: --capture-mode device пишет ВЕСЬ звук системы, а не только "
            "Firefox — используйте только как аварийный вариант.", file=sys.stderr,
        )

        def capture_factory():
            cap = DefaultDeviceLoopbackCapture()
            cap.start()
            return cap
    else:
        print(f"Настраиваю изоляцию звука (запись только из этого Firefox, pid={session.firefox_pid})...")
        print(
            f"Захват звука изолирован: только звук firefox.exe (pid={session.firefox_pid}) "
            "и его дочерних процессов (WASAPI Process Loopback Capture)."
        )

        def capture_factory():
            # session — переменная main(): после перезапуска браузера здесь
            # автоматически используется PID НОВОГО firefox.exe.
            cap = ProcessLoopbackCapture(session.firefox_pid, include_tree=True)
            cap.start()
            return cap

    saved: list[Path] = []
    capture_failures = 0        # подряд идущие сбои ЗАПУСКА захвата
    MAX_CAPTURE_FAILURES = 3
    fatal_capture_error = False

    MAX_BROWSER_RESTARTS = 5    # подряд перезапусков браузера без единого сохранённого видео
    restart_streak = 0
    MAX_CONSECUTIVE_ERRORS = 5  # подряд необъяснимых ошибок при живом браузере -> перезапуск
    consecutive_errors = 0
    fatal_browser_error = False
    session_broken: str | None = None   # причина, по которой браузер нужно перезапустить
    needs_open = True                   # нужно (заново) открыть стартовую страницу

    def restart_session(reason: str) -> bool:
        """Перезапускает Firefox после закрытия/падения (как в Windows-Suno). False — сдаёмся."""
        nonlocal session, restart_streak
        print(f"ВНИМАНИЕ: браузер недоступен ({reason}).", file=sys.stderr)
        print(session.describe_failure(), file=sys.stderr)
        if time.monotonic() - session.started_at > 600:
            restart_streak = 0   # прошлый запуск проработал долго — это не «цикл падений»
        restart_streak += 1
        if restart_streak > MAX_BROWSER_RESTARTS:
            print(
                f"ERROR: Firefox закрывается {MAX_BROWSER_RESTARTS} раз подряд без единого "
                "сохранённого файла — дальнейшие перезапуски бессмысленны. Проверьте отчёт выше "
                "(код выхода / отчёт о падении) и лог geckodriver.", file=sys.stderr,
            )
            return False
        delay = min(3 * restart_streak, 15)
        print(f"Перезапускаю браузер (попытка {restart_streak}/{MAX_BROWSER_RESTARTS}) через {delay}с...")
        session.quit()
        time.sleep(delay)
        session = launch_session()
        return True

    try:
        while True:
            try:
                if session_broken is not None:
                    reason = session_broken
                    session_broken = "не удалось перезапустить браузер"   # если запуск упадёт — останемся «сломанными»
                    if not restart_session(reason):
                        fatal_browser_error = True
                        break
                    session_broken = None
                    needs_open = True

                if needs_open:
                    navigate_with_retry(session, args.url)
                    print(f"Открыл {args.url}.")
                    print("Нажмите play на нужном видео. Скрипт работает непрерывно — Ctrl+C для остановки.")
                    needs_open = False

                final_out = record_and_save_video(
                    session, args, ffmpeg_bin, dest_dir, capture_factory, stop_event,
                )
                saved.append(final_out)
                capture_failures = 0
                consecutive_errors = 0
                restart_streak = 0
                if stop_event.is_set():
                    # Остановлено пользователем (Ctrl+C / кнопка "Стоп" в
                    # GUI) ВО ВРЕМЯ этой записи — она уже полностью
                    # доведена до конца (кодирование звука + сшивание с
                    # видео в выбранный контейнер выполнены как обычно,
                    # см. record_and_save_video), поэтому дальше просто
                    # завершаем сессию, а не ждём следующее видео.
                    print("\nОстановлено пользователем — запись сохранена, завершаю сессию.")
                    break
                if not session.is_alive():
                    session_broken = "Firefox закрылся во время записи"
                    continue
                print("Жду следующее видео (откройте и нажмите play)...")
            except KeyboardInterrupt:
                # Ctrl+C ДО начала воспроизведения (пока ждём автообнаружение
                # видео) — записывать ещё нечего, отменяем как раньше.
                raise
            except LoopbackCaptureError as exc:
                if not session.is_alive():
                    # Захват «не запустился» потому, что Firefox уже закрыт — это не
                    # проблема версии Windows, счётчик сбоев захвата не трогаем.
                    session_broken = f"Firefox закрыт ({exc})"
                    continue
                capture_failures += 1
                print(f"ERROR: не удалось запустить захват звука "
                      f"(попытка {capture_failures}/{MAX_CAPTURE_FAILURES}): {exc}", file=sys.stderr)
                if capture_failures >= MAX_CAPTURE_FAILURES:
                    print(
                        "ERROR: захват звука Firefox не запускается — дальнейшие повторы бессмысленны. "
                        "Нужна Windows 10 версии 2004 (сборка 19041) или новее / Windows 11. "
                        "Аварийный вариант без изоляции (пишет ВЕСЬ звук системы): --capture-mode device "
                        "(в GUI — чекбокс «Аварийный режим»).", file=sys.stderr,
                    )
                    fatal_capture_error = True
                    break
                time.sleep(3)
                continue
            except Exception as exc:
                # STOP мог прийти во время записи. Если финализация захвата
                # после прерывания завершилась ошибкой, не возвращаемся к ожиданию
                # следующего видео — закрываем браузер в общем finally.
                if stop_event.is_set():
                    print(
                        tr(
                            os.environ.get("AVSI_LANGUAGE", "ru"),
                            "youtube_stop_finalize_error",
                            exc=exc,
                        ),
                        file=sys.stderr,
                    )
                    break
                if isinstance(exc, BrowserGoneError) or not session.is_alive():
                    session_broken = str(exc) or "Firefox закрылся"
                    continue
                consecutive_errors += 1
                if _looks_like_network_error(exc):
                    print(f"Похоже, пропал интернет ({exc}).", file=sys.stderr)
                    wait_for_internet()
                else:
                    print(f"ERROR при обработке видео: {exc}", file=sys.stderr)
                    time.sleep(2)
                if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    consecutive_errors = 0
                    session_broken = f"{MAX_CONSECUTIVE_ERRORS} ошибок подряд, браузер не отвечает как надо"
                continue
    except KeyboardInterrupt:
        print("\nОстановлено пользователем (Ctrl+C).")
    finally:
        session.quit()
        cleanup_autorecord_firefox_profiles(_autorecord_pid_is_alive)

    if not saved:
        print("ERROR: не удалось сохранить ни одного файла.", file=sys.stderr)
        return 2 if fatal_capture_error else (3 if fatal_browser_error else 1)
    print(f"Всего сохранено: {len(saved)}")
    for p in saved:
        print(f"  - {p}")
    return 3 if fatal_browser_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
