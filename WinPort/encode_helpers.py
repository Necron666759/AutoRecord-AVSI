#!/usr/bin/env python3
"""
encode_helpers.py (Windows редакция)

Функции кодирования, не завязанные на конкретный сервис:
  - определение лучшего доступного AAC-энкодера в данном ffmpeg
  - кодирование сырого WAV в выбранный пользователем аудио-контейнер
    (или "оставить как есть", если контейнер не выбран)
  - аргументы ffmpeg для приёма сырого PCM-потока (из WASAPI-захвата,
    см. win_audio_loopback.py) на stdin и записи его как WAV

Отличия от исходной (Linux) версии:
  - функция resolve_video_mux_audio_args() (звук внутри видео) — как в Linux;
  - вместо parec_raw_capture_args()/ffmpeg_raw_wav_args() —
    ffmpeg_raw_wav_args_dynamic(): вход описывается реальным форматом
    захвата WASAPI, выход ВСЕГДА WAV в фактическом формате захвата (pcm_s24le), как в Linux.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from format_options import (
    ContainerOption, get_container,
    RAW_CAPTURE_RATE, RAW_CAPTURE_WAV_CODEC,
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
    ffmpeg по умолчанию не включают libfdk_aac по лицензионным причинам,
    поэтому всегда есть fallback на встроенный 'aac'."""
    try:
        encoders = _ffmpeg_encoders(ffmpeg_bin)
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return "aac"
    if re.search(r"\blibfdk_aac\b", encoders):
        return "libfdk_aac"
    return "aac"


def _resolve_aac_placeholder(ffmpeg_bin: str, args: list[str]) -> list[str]:
    """Подставляет реальный AAC-энкодер вместо AAC_ENCODER_PLACEHOLDER (см.
    format_options._aac_args). Если в аргументах плейсхолдера нет —
    возвращает список как есть (no-op)."""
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
    AAC-энкодер вместо плейсхолдера (см. format_options._aac_args)."""
    return _resolve_aac_placeholder(ffmpeg_bin, list(container.audio_args_fn()))


def resolve_video_mux_audio_args(
    ffmpeg_bin: str,
    video_container_id: str,
    audio_container_id: str | None,
    capture_sample_rate: int | None = None,
    capture_channels: int = 2,
) -> tuple[list[str], str | None]:
    """Аргументы ffmpeg для звуковой дорожки при сшивании видео+звука в
    один файл video_container_id, и опциональная пояснительная заметка
    (не None, только когда пришлось отступить от WAV в фактическом формате захвата по
    причинам, продиктованным самим форматом контейнера — см.
    format_options.video_default_audio_reason).

    - audio_container_id задан явно (mp3/aac/ogg/flac) -> используется он,
      если совместим с video_container_id (format_options.VIDEO_AUDIO_COMPAT);
      иначе ValueError с понятным списком совместимых вариантов.
    - audio_container_id не задан -> WAV в фактическом формате захвата там, где контейнер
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
                f"выбирать ничего -> WAV в фактическом формате захвата, если контейнер это "
                f"поддерживает)."
            )
        container = get_container(audio_container_id)
        return _resolve_aac_placeholder(ffmpeg_bin, list(container.audio_args_fn())), None

    args = video_default_audio_args(
        video_container_id, capture_sample_rate or RAW_CAPTURE_RATE, capture_channels,
    )
    note = video_default_audio_reason(video_container_id)
    return _resolve_aac_placeholder(ffmpeg_bin, args), note


def wav_codec_for_sample_fmt(sample_fmt: str) -> str:
    """Return a WAV codec that preserves the WASAPI sample representation."""
    codecs = {
        "f32le": "pcm_f32le",
        "s24le": "pcm_s24le",
        "s32le": "pcm_s32le",
        "s16le": "pcm_s16le",
    }
    try:
        return codecs[sample_fmt]
    except KeyError as exc:
        raise ValueError(f"Unsupported WASAPI sample format for WAV: {sample_fmt}") from exc


def ffmpeg_raw_wav_args_dynamic(
    ffmpeg_bin: str,
    raw_wav_path: Path,
    sample_rate: int,
    channels: int,
    sample_fmt: str,
    wav_codec: str | None = None,
) -> list[str]:
    """Write WAV using the exact rate, channel count and sample format delivered by WASAPI.

    No implicit resampling or bit-depth conversion is performed. A codec override
    is available only for callers that explicitly request a different WAV encoding.
    """
    codec = wav_codec or wav_codec_for_sample_fmt(sample_fmt)
    return [
        ffmpeg_bin, "-hide_banner", "-loglevel", "warning", "-y",
        "-f", sample_fmt, "-ar", str(sample_rate), "-ac", str(channels),
        "-i", "-",
        "-ar", str(sample_rate), "-ac", str(channels),
        "-c:a", codec,
        str(raw_wav_path),
    ]


def encode_final_audio(
    ffmpeg_bin: str,
    raw_wav: Path,
    final_out: Path,
    container_id: str | None,
    extra_filter_args: list[str] | None = None,
) -> Path:
    """Кодирует сырой WAV в выбранный пользователем контейнер.

    Поведение по умолчанию: если container_id не задан (пользователь не
    выбрал ни один блок в меню) — НИКАКОГО перекодирования не делаем,
    итоговый файл это и есть raw_wav, просто переименованный/скопированный
    в final_out.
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
