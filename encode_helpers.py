#!/usr/bin/env python3
"""
encode_helpers.py

Общие для suno- и youtube-бэкендов функции кодирования, не завязанные
на конкретный сервис:
  - определение лучшего доступного AAC-энкодера в данном ffmpeg
  - кодирование сырого WAV в формате захвата в выбранный пользователем
    audio-контейнер (или "оставить как есть", если контейнер не выбран)
  - запуск сырой записи через parec в согласованном профиле

Ничего не знает про Suno/YouTube/Firefox — только про ffmpeg/parec.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from format_options import (
    RAW_CAPTURE_PAREC_FORMAT,
    RAW_CAPTURE_FFMPEG_PCM_FMT,
    RAW_CAPTURE_RATE,
    RAW_CAPTURE_WAV_CODEC,
    RAW_CAPTURE_CHANNELS,
    RAW_CAPTURE_CANDIDATES,
    CaptureProfile,
    ContainerOption,
    get_container,
    compatible_audio_choices,
    video_default_audio_args,
    video_default_audio_reason,
)


def _ffmpeg_encoders(ffmpeg_bin: str) -> str:
    result = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-encoders"],
        capture_output=True, text=True, check=True,
    )
    return result.stdout


def best_aac_encoder(ffmpeg_bin: str) -> str:
    """libfdk_aac (если есть в сборке) даёт заметно более качественный
    AAC на том же битрейте, чем встроенный 'aac'. Большинство сборок
    ffmpeg из дистрибутивов не включают libfdk_aac по лицензионным
    причинам, поэтому всегда есть fallback на встроенный 'aac'."""
    try:
        encoders = _ffmpeg_encoders(ffmpeg_bin)
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return "aac"
    if re.search(r"\blibfdk_aac\b", encoders):
        return "libfdk_aac"
    return "aac"


def _resolve_aac_placeholder(ffmpeg_bin: str, args: list[str]) -> list[str]:
    """Подставляет реальный AAC-энкодер вместо AAC_ENCODER_PLACEHOLDER (см.
    format_options._aac_args и video-fallback функции для flv/3gp). Если в
    аргументах плейсхолдера нет — возвращает список как есть (no-op)."""
    if "AAC_ENCODER_PLACEHOLDER" not in args:
        return args
    aac_encoder = best_aac_encoder(ffmpeg_bin)
    resolved = [aac_encoder if a == "AAC_ENCODER_PLACEHOLDER" else a for a in args]
    if aac_encoder == "libfdk_aac":
        resolved += ["-cbr", "1"]
    else:
        print(
            "WARNING: в ffmpeg нет libfdk_aac — используется встроенный 'aac' "
            "энкодер без гарантии настоящего постоянного битрейта "
            "(это ограничение конкретной сборки ffmpeg, не скрипта). "
            "Для истинного CBR AAC нужна сборка ffmpeg с libfdk_aac.",
            file=sys.stderr,
        )
    return resolved


def resolve_audio_encode_args(ffmpeg_bin: str, container: ContainerOption) -> list[str]:
    """Разворачивает audio_args_fn контейнера, подставляя реальный
    AAC-энкодер вместо плейсхолдера (см. format_options._aac_args).

    Важная особенность встроенного в ffmpeg энкодера 'aac': в отличие от
    libmp3lame, у него нет режима настоящего постоянного битрейта (CBR) —
    -b:a там задаёт целевой/средний битрейт (по факту ближе к ABR), и на
    "простом" материале фактический битрейт может оказаться заметно ниже
    320k. Если в ffmpeg доступен libfdk_aac — используем его и добавляем
    '-cbr 1', что даёт настоящий постоянный битрейт, как и требовалось.
    Если доступен только встроенный 'aac' — используем его как лучший
    практически доступный вариант и сообщаем об этом ограничении."""
    return _resolve_aac_placeholder(ffmpeg_bin, list(container.audio_args_fn()))


def resolve_video_mux_audio_args(
    ffmpeg_bin: str,
    video_container_id: str,
    audio_container_id: str | None,
    capture_profile: CaptureProfile | None = None,
) -> tuple[list[str], str | None]:
    """Аргументы ffmpeg для звуковой дорожки при сшивании видео+звука в
    один файл video_container_id, и опциональная пояснительная заметка
    (не None, только когда пришлось отступить от WAV в формате захвата по
    причинам, продиктованным самим форматом контейнера — см.
    format_options.video_default_audio_reason).

    - audio_container_id задан явно (mp3/aac/ogg/flac) -> используется он,
      если совместим с video_container_id (format_options.VIDEO_AUDIO_COMPAT);
      иначе ValueError с понятным списком совместимых вариантов.
    - audio_container_id не задан -> WAV в формате захвата там, где контейнер
      это физически поддерживает, иначе — задокументированный fallback.
    """
    if audio_container_id:
        compat = compatible_audio_choices(video_container_id)
        if audio_container_id not in compat:
            readable = ", ".join(compat) if compat else "(нет совместимых audio-контейнеров)"
            raise ValueError(
                f"Audio-контейнер '{audio_container_id}' несовместим с "
                f"видео-контейнером '{video_container_id}'. Совместимые "
                f"варианты для {video_container_id}: {readable} (или не "
                f"выбирать ничего -> WAV в формате захвата, если контейнер это "
                f"поддерживает)."
            )
        container = get_container(audio_container_id)
        return _resolve_aac_placeholder(ffmpeg_bin, list(container.audio_args_fn())), None

    args = video_default_audio_args(video_container_id, capture_profile)
    note = video_default_audio_reason(video_container_id)
    return _resolve_aac_placeholder(ffmpeg_bin, args), note


PAREC_CAPTURE_LATENCY_MS = 50



def parec_raw_capture_args(
    monitor_source: str,
    capture_profile: CaptureProfile | None = None,
) -> list[str]:
    """Build parec arguments for the selected, preflighted PCM profile."""
    profile = capture_profile or RAW_CAPTURE_CANDIDATES[0]
    return [
        "parec",
        f"--device={monitor_source}",
        f"--format={profile.parec_format}",
        f"--rate={profile.rate}",
        f"--channels={profile.channels}",
        f"--latency-msec={PAREC_CAPTURE_LATENCY_MS}",
    ]


def ffmpeg_raw_wav_args(
    ffmpeg_bin: str,
    raw_wav_path: Path,
    capture_profile: CaptureProfile | None = None,
) -> list[str]:
    """Build matching FFmpeg raw-PCM input and native-format WAV output."""
    profile = capture_profile or RAW_CAPTURE_CANDIDATES[0]
    return [
        ffmpeg_bin, "-hide_banner", "-loglevel", "warning", "-y",
        "-f", profile.ffmpeg_pcm_format, "-ar", str(profile.rate),
        "-ac", str(profile.channels), "-i", "-",
        "-c:a", profile.wav_codec,
        str(raw_wav_path),
    ]


def select_capture_profile(
    monitor_source: str,
    timeout: float = 0.35,
) -> CaptureProfile:
    """Preflight candidate formats before playback; accept only real PCM output.

    Each candidate is opened briefly against the isolated monitor source.
    This avoids discovering an unsupported format after the player has
    already started, which would otherwise lose the beginning of a track.
    """
    failures: list[str] = []
    for profile in RAW_CAPTURE_CANDIDATES:
        proc = None
        try:
            proc = subprocess.Popen(
                parec_raw_capture_args(monitor_source, profile),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                stdout, stderr = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.terminate()
                stdout, stderr = proc.communicate(timeout=2)
            if stdout and len(stdout) >= profile.frame_size:
                print(
                    f"Формат захвата выбран: {profile.rate} Hz, "
                    f"{profile.label}, {profile.channels} ch "
                    f"({profile.frame_size} bytes/frame)."
                )
                return profile
            detail = (stderr or b"").decode("utf-8", "replace").strip()
            failures.append(
                f"{profile.rate}/{profile.label}: "
                f"{detail or 'parec не выдал PCM-данные'}"
            )
        except (OSError, subprocess.SubprocessError) as exc:
            failures.append(f"{profile.rate}/{profile.label}: {exc}")
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait()
    raise RuntimeError(
        "Не удалось согласовать ни один формат захвата PulseAudio/PipeWire. "
        "Проверены варианты: " + "; ".join(failures)
    )


def encode_final_audio(
    ffmpeg_bin: str,
    raw_wav: Path,
    final_out: Path,
    container_id: str | None,
    extra_filter_args: list[str] | None = None,
) -> Path:
    """Кодирует сырой WAV в выбранный пользователем контейнер.

    Поведение по умолчанию (пункт 3 требований): если container_id не
    задан (пользователь не выбрал ни один блок в меню) — НИКАКОГО
    перекодирования не делаем, итоговый файл это и есть raw_wav
    (с исходными параметрами), просто переименованный/скопированный в final_out.
    """
    container = get_container(container_id)
    extra_filter_args = extra_filter_args or []

    if container is None:
        if raw_wav != final_out:
            raw_wav.replace(final_out)
        return final_out

    if container.kind != "audio":
        raise ValueError(f"Контейнер {container_id!r} не является аудио-контейнером")

    encode_args = resolve_audio_encode_args(ffmpeg_bin, container)
    subprocess.run(
        [
            ffmpeg_bin, "-hide_banner", "-loglevel", "warning", "-y",
            "-i", str(raw_wav),
            *extra_filter_args,
            *encode_args,
            str(final_out),
        ],
        check=True,
    )
    # Сырой промежуточный wav больше не нужен, если кодировали в другой формат.
    try:
        if raw_wav.exists() and raw_wav != final_out:
            raw_wav.unlink()
    except OSError:
        pass
    return final_out


def output_suffix_for_container(container_id: str | None) -> str:
    container = get_container(container_id)
    if container is None:
        return ".wav"
    return container.extension
