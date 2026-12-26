#!/usr/bin/env python3
"""
i18n.py (Windows редакция)

Интерфейсные строки на русском/английском. Никакой магии: словарь "ключ ->
текст" на каждый язык плюс функция tr(lang, key, **kwargs) с подстановкой через
str.format. Заголовок окна (app_title) — это название программы, поэтому оно не
переводится и одинаково на обоих языках.

Набор строк совпадает с Linux-версией (сервисы Suno и YouTube, блоки «Аудио» и
«Видео», «Звук внутри видео»), кроме:
  - убраны строки «Захват экрана: Авто/X11/Wayland» — на Windows нет выбора
    сервера отображения (захват экрана всегда через gdigrab);
  - добавлена строка чекбокса аварийного режима захвата звука без изоляции по
    процессу (capture_fallback_label);
  - тексты про firefox.exe / диагностику звука — под Windows.
"""

from __future__ import annotations

LANGUAGES: dict[str, str] = {"ru": "Русский", "en": "English"}
DEFAULT_LANGUAGE = "en"

APP_TITLE = "Auto Record - Audio/Video Stream Interceptor"

_TRANSLATIONS: dict[str, dict[str, str]] = {
    "ru": {
        "app_title": APP_TITLE,
        "language_label": "Язык:",

        "service_group": "Сервис",
        "service_suno": "Suno (аудио)",
        "service_youtube": "YouTube (видео/аудио)",

        "profile_group": "Профиль настроек",
        "profile_placeholder": "(без профиля)",
        "profile_save_btn": "Сохранить",
        "profile_update_btn": "Обновить",
        "profile_delete_btn": "Удалить",
        "profile_save_title": "Сохранить профиль",
        "profile_save_prompt": "Имя профиля:",
        "profile_saved_log": "Профиль «{name}» сохранён.\n",
        "profile_updated_log": "Профиль «{name}» обновлён.\n",
        "profile_deleted_log": "Профиль «{name}» удалён.\n",
        "profile_loaded_log": "Загружен профиль «{name}».\n",
        "default_profile_loaded_log": "Загружен профиль по умолчанию.\n",
        "profile_delete_confirm_title": "Удалить профиль",
        "profile_delete_confirm": "Удалить профиль «{name}»?",
        "profile_none_selected": "Сначала выберите профиль в списке.",
        "profile_empty_name": "Введите имя профиля.",

        "containers_group": "Во что конвертировать после записи "
                             "(ничего не выбрано = WAV 96 kHz по умолчанию)",
        "group_audio": "Аудио",
        "group_video": "Видео",
        "container_default": "(не выбрано) -> WAV 96 kHz",

        "url_label": "URL (необязательно):",
        "dest_label": "Папка сохранения:",
        "choose_btn": "Выбрать...",
        "capture_fallback_label": "Аварийный режим: писать весь звук системы (без изоляции по Firefox)",
        "video_audio_label": "Звук внутри видео:",
        "audio_container_default": "(не выбрано) -> WAV",

        "start_btn": "▶ Запустить запись",
        "stop_btn": "■ Остановить",
        "check_audio_btn": "Проверить звуковые устройства",
        "reset_firefox_cache_btn": "Сбросить кэш профиля Firefox",
        "reset_firefox_cache_confirm_title": "Сбросить кэш профиля Firefox",
        "reset_firefox_cache_confirm": "Сохранённая копия профиля Firefox и путь к firefox.exe "
                                        "будут удалены. При следующем запуске они будут определены заново. Продолжить?",
        "reset_firefox_cache_done_log": "\n[кэш профиля Firefox сброшен]\n",
        "reset_firefox_cache_error": "Не удалось сбросить кэш профиля Firefox: {exc}\n",

        "logs_group": "Логи",

        "already_running_title": "Уже запущено",
        "already_running_msg": "Запись уже идёт.",
        "error_title": "Ошибка",
        "start_failed_title": "Не удалось запустить",
        "stopping_log": "\n[останавливаю — сигнал остановки процессу]\n",
        "process_ended_log": "\n[процесс завершился, код {code}]\n",
        "script_not_found": "Не найден {name} рядом с recorder_gui.py ({path}).",
        "audio_check_error": "Ошибка проверки звуковых устройств: {exc}\n",
        "audio_check_timeout": "\n[проверка звука не уложилась в {sec} с и была прервана]\n",
        "source_firefox_detect_error": "WARNING: не удалось определить исходный Firefox ({exc}).\\n",
        "source_firefox_closing": "Аккуратно закрываю исходный Firefox (pid {pid}) после копирования профиля...\\n",
        "source_firefox_profile_copy": "Копирую профиль во временную папку...\\n",
        "source_firefox_force_close": "Исходный Firefox не закрылся штатно; завершаю оставшееся дерево процессов.\\n",
        "source_firefox_closed": "Исходный Firefox закрыт.\\n",
        "worker_no_output": "\n[процесс не вывел ни одной строки — если это неожиданно, "
                             "посмотрите файл журнала: {path}]\n",
        "youtube_stop_finalize_error": "\nОстановка запрошена пользователем; прекращаю сессию после ошибки завершения записи: {exc}\n",
    },
    "en": {
        "app_title": APP_TITLE,
        "language_label": "Language:",

        "service_group": "Service",
        "service_suno": "Suno (audio)",
        "service_youtube": "YouTube (video/audio)",

        "profile_group": "Settings profile",
        "profile_placeholder": "(no profile)",
        "profile_save_btn": "Save",
        "profile_update_btn": "Update",
        "profile_delete_btn": "Delete",
        "profile_save_title": "Save profile",
        "profile_save_prompt": "Profile name:",
        "profile_saved_log": "Profile \"{name}\" saved.\n",
        "profile_updated_log": "Profile \"{name}\" updated.\n",
        "profile_deleted_log": "Profile \"{name}\" deleted.\n",
        "profile_loaded_log": "Loaded profile \"{name}\".\n",
        "default_profile_loaded_log": "Default profile loaded.\n",
        "profile_delete_confirm_title": "Delete profile",
        "profile_delete_confirm": "Delete profile \"{name}\"?",
        "profile_none_selected": "Select a profile from the list first.",
        "profile_empty_name": "Enter a profile name.",

        "containers_group": "Convert to after recording "
                             "(nothing selected = WAV 96 kHz by default)",
        "group_audio": "Audio",
        "group_video": "Video",
        "container_default": "(not selected) -> WAV 96 kHz",

        "url_label": "URL (optional):",
        "dest_label": "Save folder:",
        "choose_btn": "Browse...",
        "capture_fallback_label": "Fallback mode: record all system audio (no Firefox isolation)",
        "video_audio_label": "Audio inside video:",
        "audio_container_default": "(not selected) -> WAV",

        "start_btn": "▶ Start recording",
        "stop_btn": "■ Stop",
        "check_audio_btn": "Check audio devices",
        "reset_firefox_cache_btn": "Reset Firefox profile cache",
        "reset_firefox_cache_confirm_title": "Reset Firefox profile cache",
        "reset_firefox_cache_confirm": "The saved Firefox profile copy and the remembered "
                                        "firefox.exe path will be deleted. They will be "
                                        "re-detected on the next run. Continue?",
        "reset_firefox_cache_done_log": "\n[Firefox profile cache reset]\n",
        "reset_firefox_cache_error": "Failed to reset the Firefox profile cache: {exc}\n",

        "logs_group": "Logs",

        "already_running_title": "Already running",
        "already_running_msg": "Recording is already in progress.",
        "error_title": "Error",
        "start_failed_title": "Failed to start",
        "stopping_log": "\n[stopping - sending stop signal to the process]\n",
        "process_ended_log": "\n[process ended, exit code {code}]\n",
        "script_not_found": "{name} not found next to recorder_gui.py ({path}).",
        "audio_check_error": "Audio device check failed: {exc}\n",
        "audio_check_timeout": "\n[the audio check did not finish within {sec} s and was aborted]\n",
        "source_firefox_detect_error": "WARNING: could not identify the source Firefox ({exc}).\\n",
        "source_firefox_closing": "Gracefully closing source Firefox (pid {pid}) after profile copy...\\n",
        "source_firefox_profile_copy": "Copying profile to a temporary directory...\\n",
        "source_firefox_force_close": "Source Firefox did not exit gracefully; terminating the remaining process tree.\\n",
        "source_firefox_closed": "Source Firefox closed.\\n",
        "worker_no_output": "\n[the process printed nothing - if that is unexpected, "
                             "see the log file: {path}]\n",
        "youtube_stop_finalize_error": "\nStop requested; ending the session after a recording finalization error: {exc}\n",
    },
}

# Локализованные подписи для блоков-контейнеров из format_options.py.
# Технические (формат-нейтральные) подписи вроде "WAV -> MP3" одинаковы на
# обоих языках и не нуждаются в переопределении — только "Запись -> ..."
# для видео-контейнеров переведено отдельно.
_CONTAINER_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "mp4": "Recording -> MP4",
        "mkv": "Recording -> MKV",
        "webm": "Recording -> WebM",
        "avi": "Recording -> AVI",
        "mov": "Recording -> MOV",
        "flv": "Recording -> FLV",
        "3gp": "Recording -> 3GP",
    },
}


def tr(lang: str, key: str, **kwargs) -> str:
    table = _TRANSLATIONS.get(lang, _TRANSLATIONS[DEFAULT_LANGUAGE])
    text = table.get(key, _TRANSLATIONS[DEFAULT_LANGUAGE].get(key, key))
    return text.format(**kwargs) if kwargs else text


def container_label(lang: str, container_id: str, default_label: str) -> str:
    return _CONTAINER_LABELS.get(lang, {}).get(container_id, default_label)


# ---------------------------------------------------------------------------
# Console log localization
# ---------------------------------------------------------------------------

import builtins as _builtins
import os as _os
import re as _re

_CONSOLE_EN_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("Удалён осиротевший временный профиль Firefox:", "Removed orphaned temporary Firefox profile:"),
    ("не удалось удалить временный профиль", "failed to remove temporary profile"),
    ("geckodriver не найден — скачиваю автоматически с GitHub Releases...", "geckodriver not found — downloading automatically from GitHub Releases..."),
    ("Версия:", "Version:"),
    ("источник:", "source:"),
    ("geckodriver готов:", "geckodriver ready:"),
    ("процесс(ов)", "process(es)"),
    ("процессов firefox-bin не найдено.", "no firefox-bin processes found."),
    ("нет прав на завершение процесса pid", "no permission to terminate process pid"),
    ("оставляю как есть.", "leaving it as is."),
    ("Процесс(ы) pid", "Process(es) pid"),
    ("не завершились за", "did not exit within"),
    ("принудительно (SIGKILL)...", "forcing termination (SIGKILL)..."),
    ("Обнаружены осиротевшие процессы firefox-bin", "Orphaned firefox-bin processes detected"),
    ("без живого родителя", "with no living parent"),
    ("похоже на не до конца закрытый предыдущий запуск.", "possibly left over from a previous run."),
    ("Завершаю их перед повторным поиском...", "Terminating them before searching again..."),
    ("Использую сохранённую копию профиля Firefox:", "Using saved Firefox profile copy:"),
    ("Использую сохранённый путь к firefox-bin:", "Using saved firefox-bin path:"),
    ("Использую сохранённый путь к firefox.exe:", "Using saved firefox.exe path:"),
    ("Использую профиль Firefox:", "Using Firefox profile:"),
    ("Ожидаю появления процесса firefox-bin", "Waiting for the firefox-bin process to appear"),
    ("Повторно жду появления главного процесса firefox-bin", "Waiting again for the main firefox-bin process"),
    ("Найден процесс firefox-bin", "Found firefox-bin process"),
    ("Использую бинарник Firefox:", "Using Firefox binary:"),
    ("Копирую профиль во временную папку (чтобы не закрывать основной Firefox)...", "Copying the profile to a temporary directory (so the main Firefox instance can stay open)..."),
    ("Аккуратно завершаю найденный процесс firefox-bin", "Gracefully terminating the detected firefox-bin process"),
    ("Процесс firefox-bin закрыт.", "The firefox-bin process has exited."),
    ("Жду, пока реально поднимется процесс firefox-bin...", "Waiting for the firefox-bin process to actually start..."),
    ("firefox-bin запущен", "firefox-bin started"),
    ("Исходный процесс firefox-bin", "Original firefox-bin process"),
    ("закрыт.", "has exited."),
    ("не удалось закрыть WebDriver-сессию", "failed to close the WebDriver session"),
    ("не удалось остановить geckodriver", "failed to stop geckodriver"),
    ("Плеер найден, ускорение выставлено. Жду нажатия play (можно нажать самому в браузере)...", "Player detected and playback rate set. Waiting for Play (you can press it manually in the browser)..."),
    ("Воспроизведение поставлено на паузу — запись в wav физически остановлена...", "Playback paused — WAV capture physically stopped..."),
    ("Воспроизведение продолжено — запись в wav физически возобновлена...", "Playback resumed — WAV capture physically resumed..."),
    ("таймаут ожидания окончания/смены трека — останавливаю запись по расчётному времени.", "timeout while waiting for the track to end/change — stopping capture at the estimated time."),
    ("Не удалось определить длительность трека заранее.", "Could not determine the track duration in advance."),
    ("Длительность оригинала:", "Original duration:"),
    ("Удаляю старый временный файл записи:", "Removing previous temporary recording file:"),
    ("Событие окончания записи:", "Recording end event:"),
    ("Останавливаю запись...", "Stopping recording..."),
    ("WASAPI итог:", "WASAPI summary:"),
    ("WASAPI не выдал ни одного аудиопакета;", "WASAPI did not deliver any audio packets;"),
    ("синтетическая тишина", "synthetic silence"),
    ("для сохранения тайминга не считается успешным захватом.", "used to preserve timing does not count as a successful capture."),
    ("событийный WASAPI не выдал PCM-пакетов за", "event-driven WASAPI produced no PCM packets for"),
    ("переключаюсь на опрос", "switching to polling"),
    ("ожидание WASAPI event завершилось кодом", "WASAPI event wait failed with code"),
    ("Длительность записанного файла:", "Recorded file duration:"),
    ("ожидалось", "expected"),
    ("запись могла пройти некорректно (проверьте итоговый файл).", "the recording may be incomplete or incorrect (check the output file)."),
    ("Записано:", "Recorded:"),
    ("Замедляю обратно", "Restoring the original speed"),
    ("Кодирую в", "Encoding to"),
    ("Контейнер не выбран — оставляю как WAV", "No container selected — keeping WAV"),
    ("Готово (только звук):", "Done (audio only):"),
    ("Готово:", "Done:"),
    ("Кэш профиля/бинарника Firefox очищен.", "Firefox profile/binary cache cleared."),
    ("Использую ffmpeg:", "Using ffmpeg:"),
    ("Контейнер:", "Container:"),
    ("не выбран", "not selected"),
    ("по умолчанию", "by default"),
    ("Запускаю geckodriver + firefox-bin...", "Starting geckodriver + firefox-bin..."),
    ("Запускаю geckodriver + firefox.exe...", "Starting geckodriver + firefox.exe..."),
    ("Настраиваю изоляцию звука (запись только из этого Firefox)...", "Configuring audio isolation (capturing audio from this Firefox instance only)..."),
    ("Настраиваю изоляцию звука (запись только из этого Firefox, pid=", "Configuring audio isolation (capturing audio from this Firefox instance only, pid="),
    ("Захват изолирован:", "Audio capture isolated:"),
    ("Захват звука изолирован:", "Audio capture isolated:"),
    ("Держу виртуальный sink активным во время пауз (sink:", "Keeping the virtual sink active during pauses (sink:"),
    ("Открыл", "Opened"),
    ("Жду следующий трек (нажмите play в Suno)...", "Waiting for the next track (press Play in Suno)..."),
    ("Жду следующее видео (откройте и нажмите play)...", "Waiting for the next video (open it and press Play)..."),
    ("Соединение с интернетом восстановлено, продолжаю работу.", "Internet connection restored; resuming."),
    ("Соединение восстановлено, продолжаю ждать треки...", "Connection restored; continuing to wait for tracks..."),
    ("Похоже, пропал интернет", "The internet connection appears to be unavailable"),
    ("Похоже, во время работы с треком пропал интернет", "The internet connection appears to have been lost while processing the track"),
    ("Проверяю доступность интернета...", "Checking internet connectivity..."),
    ("Повторяю попытку перехода по ссылке", "Retrying navigation to the URL"),
    ("Не удалось открыть страницу", "Could not open the page"),
    ("Автообнаружение трека и выставление playbackRate=", "Auto-detecting the track and setting playbackRate="),
    ("Автообнаружение видео (ждите начала воспроизведения)...", "Auto-detecting video (waiting for playback to start)..."),
    ("Обнаружен играющий трек:", "Detected playing track:"),
    ("Обнаружено видео:", "Detected video:"),
    ("Длительность:", "Duration:"),
    ("не удалось определить длительность видео заранее.", "Could not determine the video duration in advance."),
    ("Ожидание названия заняло", "Title detection took"),
    ("Область захвата экрана:", "Screen capture area:"),
    ("Запись идёт — жду события окончания видео (Ctrl+C для отмены)...", "Recording is in progress — waiting for the video to end (Ctrl+C to cancel)..."),
    ("Событие окончания:", "End event:"),
    ("Останавливаю захват...", "Stopping capture..."),
    ("Получено аудио:", "Audio received:"),
    ("WARNING: в записи только тишина — Firefox не отдал звук выбранному захвату.", "WARNING: the recording contains only silence — Firefox did not send audio to the selected capture source."),
    ("Готово (только звук):", "Done (audio only):"),
    ("Кодирую звук", "Encoding audio"),
    ("Использую ffmpeg:", "Using ffmpeg:"),
    ("Нажмите play на нужном видео. Скрипт работает непрерывно — Ctrl+C для остановки.", "Press Play on the desired video. The script runs continuously — Ctrl+C to stop."),
    ("Остановлено пользователем — запись сохранена, завершаю сессию.", "Stopped by user — recording saved; ending the session."),
    ("Остановлено пользователем (Ctrl+C).", "Stopped by user (Ctrl+C)."),
    ("Скрипт не завершает работу — жду следующий трек...", "The script will keep running and wait for the next track..."),
    ("Продолжаю ждать треки...", "Continuing to wait for tracks..."),
    ("ERROR при обработке трека:", "ERROR while processing track:"),
    ("ERROR при обработке видео:", "ERROR while processing video:"),
    ("ERROR: не удалось сохранить ни одного трека.", "ERROR: no tracks could be saved."),
    ("ERROR: не удалось сохранить ни одного файла.", "ERROR: no files could be saved."),
    ("Всего сохранено треков за сессию:", "Total tracks saved in this session:"),
    ("Всего сохранено:", "Total saved:"),
    ("ERROR: видео-запись несовместима с --headless", "ERROR: video recording is incompatible with --headless"),
    ("WARNING: не удалось определить длительность видео заранее.", "WARNING: Could not determine the video duration in advance."),
    ("WARNING: не удалось развернуть окно Firefox на весь экран", "WARNING: could not maximize the Firefox window"),
    ("WARNING: название ролика не найдено в метаданных; использую идентификатор видео.", "WARNING: video title not found in metadata; using the video ID."),
    ("WARNING: захват звука прервался с ошибкой:", "WARNING: audio capture stopped with an error:"),
    ("WARNING: не удалось штатно остановить захват звука", "WARNING: could not stop audio capture cleanly"),
    ("ERROR: не удалось запустить захват звука", "ERROR: failed to start audio capture"),
    ("ВНИМАНИЕ: браузер недоступен", "WARNING: browser is unavailable"),
    ("Перезапускаю браузер (попытка", "Restarting browser (attempt"),
    ("Плеер найден", "Player detected"),
    ("Нужна Windows 10 версии 2004 (сборка 19041) или новее / Windows 11.", "Windows 10 version 2004 (build 19041) or later / Windows 11 is required."),
    ("Аварийный вариант без изоляции (пишет ВЕСЬ звук системы):", "Fallback mode without isolation (records ALL system audio):"),
    ("Воспроизведение так и не началось — продолжаю ждать (нажмите play в Suno)...", "Playback has not started yet — continuing to wait (press Play in Suno)..."),
    ("Получена команда остановки от интерфейса.", "Stop command received from the interface."),
    ("Канал управления закрыт (интерфейс завершился) — останавливаюсь.", "Control channel closed (the interface has exited) — stopping."),
    ("WARNING: стандартный вывод недоступен, лог дублируется в файл:", "WARNING: standard output is unavailable; log is also written to:"),
    ("WARNING: канал управления (stdin) недоступен — остановка из интерфейса", "WARNING: control channel (stdin) is unavailable — stopping from the interface"),
    ("Скачиваю статическую сборку ffmpeg (с поддержкой mp3) для", "Downloading a static ffmpeg build (with MP3 support) for"),
    ("ffmpeg (mp3) готов:", "ffmpeg (MP3) ready:"),
    ("WARNING: не удалось получить ffmpeg с нужным кодеком автоматически", "WARNING: could not automatically obtain an ffmpeg build with the required codec"),
    ("WARNING: не удалось получить ffmpeg с нужным кодеком автоматически", "WARNING: could not automatically obtain an ffmpeg build with the required codec"),
    ("Default sink (используется для захвата):", "Default sink (used for capture):"),
    ("Все доступные sink'и (устройства вывода звука):", "All available sinks (audio output devices):"),
    ("Не удалось получить список sink'ов:", "Could not retrieve the list of sinks:"),
    ("WARNING: 'pactl get-default-sink' не сработал", "WARNING: 'pactl get-default-sink' failed"),
    ("пробую резервный способ...", "trying the fallback method..."),
    ("не удалось создать module-loopback обратно на основное устройство вывода", "could not recreate module-loopback on the primary output device"),
    ("не удалось определить sink по умолчанию — пропускаю loopback", "could not determine the default sink — skipping loopback"),
    ("не будете слышать звук из Suno через колонки", "you will not hear Suno audio through the speakers"),
    ("во время записи вы не будете слышать звук из Suno через колонки", "you will not hear Suno audio through the speakers while recording"),
    ("не могу держать звуковое устройство активным во время пауз.", "cannot keep the audio device active during pauses."),
    ("После долгих пауз возможна короткая пустота в начале записи из-за 'пробуждения' аудио-устройства.", "After long pauses, a brief silence may occur at the beginning of the recording while the audio device wakes up."),
    ("Не дождался начала воспроизведения трека.", "Timed out waiting for track playback to start."),
    ("не удалось сохранить профиль/бинарник в кэш", "failed to save the profile/binary to the cache"),
    ("Профиль сохранён в кэш", "Profile saved to cache"),
    ("при следующем запуске это ускорит старт.", "this will speed up the next launch."),
    ("при следующем запуске открытый основной Firefox уже не потребуется.", "the main Firefox instance will not need to be open on the next launch."),
    ("попробую всё равно", "will try anyway"),
    ("таймаут ожидания окончания исходного видео — останавливаю запись.", "timed out waiting for the source video to end — stopping the recording."),
    ("похоже, отсутствует подключение к интернету.", "Internet connection appears to be unavailable."),
    ("Жду восстановления соединения", "Waiting for the connection to be restored"),
    ("Соединение с интернетом восстановлено", "Internet connection restored"),
    ("Использую профиль Firefox:", "Using Firefox profile:"),
    ("не удалось запустить ни одного файла.", "no files could be saved."),
    ("Формат:", "Format:"),
)


_CONSOLE_EN_EXTRA_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("[диагностика:", "[diagnostics:"),
    ("] найдено ", "] found "),
    (" процесс(ов) firefox-bin:", " firefox-bin process(es):"),
    ("процессов firefox-bin не найдено.", "no firefox-bin processes found."),
    ("ДОЧЕРНИЙ", "CHILD"),
    ("главный", "main"),
    ("ОСИРОТЕВШИЙ", "ORPHANED"),
    ("тип=", "type="),
    ("явный_profile=", "explicit_profile="),
    ("аргументы=", "arguments="),
    ("WARNING: в системном ffmpeg не найден кодек", "WARNING: the system ffmpeg build does not include the codec"),
    ("попробую всё равно, ffmpeg сам выдаст ошибку, если это критично.", "will try anyway; ffmpeg will report an error if this is critical."),
    ("WARNING: не удалось запустить keepalive-проигрывание тишины через", "WARNING: could not start silence keepalive playback via"),
    ("WARNING: не удалось получить фактическую задержку PulseAudio;", "WARNING: could not determine the actual PulseAudio latency;"),
    ("завершаю захват без произвольной фиксированной паузы.", "finishing capture without an arbitrary fixed delay."),
    ("WARNING: захват видео долго не пишет файл; продолжаю.", "WARNING: video capture is slow to write the file; continuing."),
    ("Синхронизация: отрезаю", "Sync: trimming"),
    ("в начале аудио.", "from the start of the audio."),
    ("Ожидаю опустошения аудиобуфера PulseAudio:", "Waiting for the PulseAudio audio buffer to drain:"),
    ("WARNING: захватываемая область плеера", "WARNING: the captured player area"),
    ("заметно меньше нативного разрешения видео", "is significantly smaller than the video's native resolution"),
    ("Экранный захват физически не может дать пикселей больше, чем реально отрисовано на экране —", "Screen capture cannot produce more pixels than are actually rendered on screen —"),
    ("разверните плеер на весь экран/окно для максимального качества.", "maximize the player/window for the best quality."),
    ("Аудиозахват запущен через", "Audio capture started"),
    ("после обнаружения (currentTime=", "after detection (currentTime="),
    ("YouTube currentTime при обнаружении:", "YouTube currentTime at detection:"),
    ("Область захвата экрана:", "Screen capture area:"),
    ("нативное разрешение видео:", "native video resolution:"),
    ("Ожидание названия заняло", "Title lookup took"),
    ("currentTime после ожидания:", "currentTime after waiting:"),
    ("WARNING: YouTube не предоставил название видео;", "WARNING: YouTube did not provide a video title;"),
    ("использую идентификатор видео.", "using the video ID."),
    ("WARNING: название ролика не найдено в метаданных;", "WARNING: video title not found in metadata;"),
    ("Получено аудио:", "Audio received:"),
    ("PCM-кадров,", "PCM frames,"),
    ("(WAV до кодирования).", "(WAV before encoding)."),
    ("Проверьте, что видео действительно играет и не заглушено в микшере громкости;", "Make sure the video is actually playing and is not muted in the volume mixer;"),
    ("если повторяется — попробуйте аварийный режим", "if this keeps happening, try fallback mode"),
    ("Аудио внутри видео:", "Audio inside video:"),
    ("Запись идёт — жду события окончания видео", "Recording is in progress — waiting for the video to end"),
    ("WARNING: захват звука прервался с ошибкой:", "WARNING: audio capture stopped with an error:"),
    ("WARNING: не удалось штатно остановить захват звука", "WARNING: could not stop audio capture cleanly"),
    ("WARNING: в записи только тишина — Firefox не отдал звук выбранному захвату.", "WARNING: the recording contains only silence — Firefox did not send audio to the selected capture source."),
    ("WARNING: --capture-mode device пишет ВЕСЬ звук системы, а не только", "WARNING: --capture-mode device records ALL system audio, not just"),
    ("Firefox — используйте только как аварийный вариант.", "Firefox — use this only as a fallback."),
    ("ERROR: --audio-container имеет смысл только вместе с видео-", "ERROR: --audio-container is only valid together with a video"),
    ("контейнером (--container mp4/mkv/webm/avi/mov/flv/3gp) — для", "container (--container mp4/mkv/webm/avi/mov/flv/3gp) — for"),
    ("чисто аудио-записи используйте сам --container", "audio-only recording, use --container itself"),
    ("ERROR: audio-контейнер", "ERROR: audio container"),
    ("несовместим с видео-контейнером", "is incompatible with video container"),
    ("Совместимые варианты для", "Compatible options for"),
    ("Нажмите play на нужном видео.", "Press Play on the desired video."),
    ("Скрипт работает непрерывно — Ctrl+C для остановки.", "The script runs continuously — Ctrl+C to stop."),
    ("Скрипт теперь работает непрерывно: после сохранения трека он", "The script now runs continuously: after saving a track it"),
    ("не завершится, а будет ждать следующего нажатия play.", "will not exit; it will wait for the next Play action."),
    ("Воспроизведение так и не началось — продолжаю ждать", "Playback has not started yet — continuing to wait"),
    ("Firefox закрывается", "Firefox has closed"),
    ("раз подряд без единого сохранённого файла — дальнейшие перезапуски бессмысленны.", "times in a row without saving a single file — further restarts are pointless."),
    ("Проверьте отчёт выше (код выхода / отчёт о падении) и лог geckodriver.", "Check the report above (exit code / crash report) and the geckodriver log."),
    ("Похоже, во время работы с треком пропал интернет", "The internet connection appears to have been lost while processing the track"),
    ("Похоже, пропал интернет", "The internet connection appears to have been lost"),
    ("Продолжаю ждать треки...", "Continuing to wait for tracks..."),
    ("Запускаю запись звука", "Starting audio recording"),
    ("Захват звука изолирован: только звук firefox.exe", "Audio capture is isolated: firefox.exe audio only"),
    ("и его дочерних процессов (WASAPI Process Loopback Capture).", "and its child processes (WASAPI Process Loopback Capture)."),
    ("Захват изолирован: только звук firefox.exe", "Capture isolated: firefox.exe audio only"),
    ("и его дочерних процессов", "and its child processes"),
    ("Захват видео запущен (gdigrab / Windows,", "Video capture started (gdigrab / Windows,"),
    ("ВНИМАНИЕ: браузер недоступен", "WARNING: browser is unavailable"),
    ("ВНИМАНИЕ: похоже, отсутствует подключение к интернету.", "WARNING: Internet connection appears to be unavailable."),
    ("Жду восстановления соединения", "Waiting for the connection to be restored"),
    ("Не удалось открыть страницу", "Could not open the page"),
    ("Проверяю доступность интернета...", "Checking internet connectivity..."),
    ("Повторяю попытку перехода по ссылке через", "Retrying navigation to the URL in"),
    ("(попытка", "(attempt"),
    ("Профиль сохранён в кэш", "Profile saved to cache"),
    ("WARNING: не удалось удалить временные данные Firefox:", "WARNING: failed to remove temporary Firefox data:"),
    ("WARNING: не удалось опросить плеер", "WARNING: failed to poll the player"),
    ("повторяю...", "retrying..."),
    ("не удалось развернуть окно Firefox на весь экран", "could not maximize the Firefox window"),
    ("Не удалось получить список sink'ов:", "Could not retrieve the list of sinks:"),
    ("Формат:", "Format:"),
    ("Запись звука", "Audio recording"),
    ("Аварийный вариант без изоляции", "Fallback mode without isolation"),
    ("будет принудительной.", "will be forced."),
    ("Журнал попыток:", "Attempt log:"),
    ("ЗАХВАТ НЕ ЗАПУСТИЛСЯ:", "CAPTURE DID NOT START:"),

    ("Неизвестная платформа для автозагрузки geckodriver:", "Unsupported platform for automatic geckodriver download:"),
    ("Не найден подходящий файл релиза geckodriver:", "No suitable geckodriver release asset found:"),
    ("После распаковки не найден бинарник по ожидаемому пути:", "Binary not found at the expected path after extraction:"),
    ("Не удалось автоматически найти firefox.exe", "Could not automatically locate firefox.exe"),
    ("Не удалось найти или получить ffmpeg с кодеком", "Could not find or obtain an ffmpeg build with codec"),
    ("Не удалось определить звуковое устройство вывода ни через", "Could not determine the audio output device using either"),
    ("Проверьте, что PulseAudio/PipeWire запущены", "Make sure PulseAudio/PipeWire are running"),
    ("Вместо firefox-bin запустился процесс", "A different process started instead of firefox-bin"),
    ("Похоже, что бинарник по умолчанию ведёт на другую сборку Firefox.", "The default binary appears to point to a different Firefox build."),
    ("Укажите нужный бинарник явно:", "Specify the required binary explicitly:"),
    ("Не дождался запуска процесса firefox-bin для профиля за", "Timed out waiting for the firefox-bin process for the profile within"),
    ("Не найден <video> элемент на странице.", "No <video> element found on the page."),
    ("Не дождался начала нового видео.", "Timed out waiting for the next video to start."),
    ("YouTube сменил видео во время запуска записи; фрагмент отброшен.", "YouTube changed the video while recording was starting; the segment was discarded."),
    ("WARNING: YouTube не предоставил название ролика после повторных попыток;", "WARNING: YouTube did not provide the video title after repeated attempts;"),
    ("Аудиофайл записи пуст или не создан.", "The recorded audio file is empty or was not created."),
    ("Захват звука не содержит ни одного PCM-кадра;", "Audio capture did not produce any PCM frames;"),
    ("пустой MP3/видеофайл не будет создан и не будет засчитан как сохранённая запись.", "an empty MP3/video file will not be created or counted as a saved recording."),
    ("Видеофайл записи пуст или не создан.", "The recorded video file is empty or was not created."),
    ("Не удалось сшить звук и видео в", "Could not mux audio and video into"),
    ("Исходники сохранены отдельно и НЕ удалены:", "Source files were saved separately and were NOT deleted:"),
    ("почему-то сохранилось в mkv вместо выбранного контейнера", "the output was unexpectedly saved as MKV instead of the selected container"),
    ("ffmpeg завершился с ошибкой при захвате звука", "ffmpeg failed while capturing audio"),
    ("— запись не удалась, см. вывод ffmpeg выше.", "— recording failed; see the ffmpeg output above."),
    ("Не удалось открыть страницу", "Could not open the page"),
    ("Процессы живы, но geckodriver не ответил на команду вовремя.", "Processes are still running, but geckodriver did not respond to the command in time."),
    ("За отведённое время никто не нажал play — это не ошибка, просто ждём дальше.", "No one pressed Play within the allotted time — this is not an error; continuing to wait."),
    ("мы не можем подключиться", "we cannot connect"),
    ("ERROR: эта редакция auto_record_suno.py рассчитана только на Windows 10/11", "ERROR: this auto_record_suno.py edition is designed for Windows 10/11 only"),
    ("использует WASAPI/WinAPI через ctypes", "it uses WASAPI/WinAPI through ctypes"),
    ("WARNING: не удалось использовать папку", "WARNING: could not use the directory"),
    ("использую вместо неё", "using instead"),
    ("Обычно это означает, что программа установлена в защищённое место", "This usually means the application is installed in a protected location"),
    ("без прав администратора.", "without administrator privileges."),
    ("Скачиваю", "Downloading"),
    ("КБ)", "KB)"),
    ("(готово)", "(done)"),
    ("Переменная окружения %APPDATA% не задана — не могу найти профиль Firefox.", "The %APPDATA% environment variable is not set — cannot locate the Firefox profile."),
    ("Убедитесь, что Firefox хотя бы раз запускался на этом компьютере,", "Make sure Firefox has been launched at least once on this computer,"),
    ("или укажите профиль явно через --profile.", "or specify the profile explicitly with --profile."),
    ("сборку ffmpeg для Windows (с поддержкой mp3/aac/vorbis/flac)", "an ffmpeg build for Windows (with mp3/aac/vorbis/flac support)"),
    ("После распаковки не найдена папка со сборкой ffmpeg.", "No ffmpeg build directory found after extraction."),
    ("В распакованном архиве не найден ffmpeg.exe:", "ffmpeg.exe not found in the extracted archive:"),
    ("В PATH не найден ffmpeg, и автозагрузка не удалась/отключена", "ffmpeg was not found in PATH, and automatic download failed/is disabled"),
    ("в системном ffmpeg", "in the system ffmpeg build"),
    ("он отсутствует", "it is missing"),
    ("системный ffmpeg не найден в PATH", "system ffmpeg was not found in PATH"),
    ("в автоматически загруженной сборке", "in the automatically downloaded build"),
    ("автозагрузка сборки ffmpeg не удалась", "automatic ffmpeg download failed"),
    ("автозагрузка отключена флагом", "automatic download is disabled by the flag"),
    ("Аудиозахват запущен через", "Audio capture started"),
    ("для звука в этом контейнере нужен кодек", "this container requires the audio codec"),
    ("которого нет в", "which is not available in"),
    ("а автозагрузка полной сборки ffmpeg не удалась", "and automatic download of a full ffmpeg build failed"),
    ("fallback (см. предупреждение выше)", "fallback (see warning above)"),
    ("Encoding audio", "Encoding audio"),
    ("и сшиваю с видео в", "and muxing with video into"),
    ("вместо выбранного контейнера", "instead of the selected container"),
    ("(x, y, width, height) виртуального экрана в физических пикселях или None.", "(x, y, width, height) of the virtual screen in physical pixels, or None."),
    ("Область видео", "Video area"),
    ("лежит вне экрана — нечего захватывать.", "is outside the screen — nothing to capture."),
    ("Разверните окно Firefox на экран и повторите.", "Move the Firefox window onto the screen and try again."),
    ("Команда ffmpeg для захвата прямоугольника экрана в целевой видеокодек.", "ffmpeg command for capturing a screen rectangle into the target video codec."),
    ("Ждёт завершения процесса захвата; если не уложился — принудительно убивает.", "Waits for the capture process to exit; force-terminates it if it times out."),
    ("WARNING: в ffmpeg нет libfdk_aac — используется встроенный 'aac' энкодер без гарантии настоящего постоянного битрейта (это ограничение конкретной сборки ffmpeg, не скрипта). Для истинного CBR AAC нужна сборка ffmpeg с libfdk_aac.", "WARNING: ffmpeg does not include libfdk_aac — the built-in 'aac' encoder is used without a guarantee of true constant bitrate (this is a limitation of this particular ffmpeg build, not the script). True CBR AAC requires an ffmpeg build with libfdk_aac."),
    ("Audio-контейнер", "Audio container"),
    ("несовместим с видео-контейнером", "is incompatible with video container"),
    ("Совместимые варианты для", "Compatible options for"),
    ("(или не выбирать ничего -> WAV в фактическом формате аудио, если контейнер это поддерживает).", "(or select nothing -> WAV in the actual audio format, if supported by the container)."),
    ("Контейнер", "Container"),
    ("не является аудио-контейнером", "is not an audio container"),
    ("WASAPI-захват доступен только на Windows.", "WASAPI capture is available on Windows only."),
    ("захват звука WASAPI не запустился за", "WASAPI audio capture did not start within"),
    ("не удалось инициализировать захват ни в одном формате:", "could not initialize capture in any format:"),
    ("Звук ТОЛЬКО заданного процесса (+ его дерева потомков).", "Audio from the selected process ONLY (and its descendants)."),
    ("Аварийный вариант: ВЕСЬ звук default render-устройства.", "Fallback: ALL audio from the default render device."),

    ("до 15с", "for up to 15s"),
    ("(без живого", "(with no living"),
    ("родителя) — possibly left over from a previous run.", "parent) — possibly left over from a previous run."),
    ("WARNING: не удалось создать module-loopback обратно на", "WARNING: could not recreate module-loopback on"),
    ("основное устройство вывода — во время записи вы не", "the primary output device — while recording, you will not"),
    ("будете слышать звук из Suno через колонки (на саму", "hear Suno audio through the speakers (the recording itself"),
    ("запись это не влияет).", "is not affected)."),
    ("WARNING: не удалось определить sink by default —", "WARNING: could not determine the default sink —"),
    ("WARNING: не удалось определить sink по умолчанию —", "WARNING: could not determine the default sink —"),
    ("пропускаю loopback (звук из Suno не будет слышен через", "skipping loopback (Suno audio will not be audible through"),
    ("колонки во время записи, запись при этом не пострадает).", "the speakers during recording; the recording itself is unaffected)."),
    ("ffmpeg сам выдаст ошибку, если это критично.", "ffmpeg will report an error if this is critical."),
    ("при следующем запуске", "on the next launch"),
    ("проверка каждые", "checking every"),
    ("не дольше", "for no more than"),
    ("дальше будет запущен собственный экземпляр Firefox с временным", "a separate Firefox instance will be launched with a temporary"),
    ("профилем, основной профиль пользователя при этом не", "profile; the user's main profile will not be"),
    ("затрагивается.", "affected."),
    ("Обнаружен всё ещё работающий исходный процесс firefox-bin", "The original firefox-bin process is still running"),
    ("с основным профилем пользователя —", "with the user's main profile —"),
    ("этого быть не должно. Жду 10с и аккуратно завершаю его...", "this should not happen. Waiting 10s, then terminating it gracefully..."),
    ("libpulse-simple — не могу держать звуковое устройство активным во", "libpulse-simple — cannot keep the audio device active during"),
    ("время пауз. После долгих пауз возможна короткая пустота в начале", "pauses. After long pauses, a brief silence may occur at the beginning"),
    ("записи из-за 'пробуждения' аудио-устройства.", "of the recording while the audio device wakes up."),
    ("трек заранее.", "the track in advance."),
    ("ожидаемое время записи:", "expected recording time:"),
    ("WARNING: длительность записи заметно отличается от ожидаемой —", "WARNING: the recording duration differs significantly from the expected duration —"),
    ("из 96kHz/24bit источника", "from a 96kHz/24bit source"),
    ("без перекодирования).", "without re-encoding)."),
    ("только firefox-bin pid=", "firefox-bin pid="),
    ("и его потомки)", "and its descendants)"),
    ("Чтобы остановить скрипт — Ctrl+C.", "To stop the script, press Ctrl+C."),
    ("заметно меньше нативного разрешения видео", "is significantly smaller than the video's native resolution"),
    ("Экранный захват физически не может дать пикселей больше, чем реально отрисовано на экране —", "Screen capture cannot produce more pixels than are actually rendered on screen —"),
    ("разверните плеер на весь экран/окно для максимального качества записи.", "maximize the player/window for the best recording quality."),
    ("попыток; using the video ID.", "attempts; using the video ID."),
    ("нечего захватывать", "nothing to capture"),
    ("захватом экрана — ни x11grab, ни wf-recorder", "with screen capture — neither x11grab nor wf-recorder"),
    ("захватом экрана — gdigrab", "with screen capture — gdigrab"),
    ("'{args.audio_container}' несовместим с", "'{args.audio_container}' is incompatible with"),
    ("видео-контейнером '{args.container}'.", "video container '{args.container}'."),
    ("без видео", "without video"),
    ("где это поддерживает контейнер", "where supported by the container"),
    ("звука (WASAPI", "audio (WASAPI"),
    ("для этого не требуется", "is not required for this"),
    ("используйте --no-firefox-cache, если нужно принудительно", "use --no-firefox-cache if you want to force"),
    ("определить профиль/бинарник заново.)", "profile/binary detection again.)"),
    ("Обычно это означает, что программа", "This usually means that the application"),
    ("установлена в защищённое место (например, Program Files) без прав", "is installed in a protected location (such as Program Files) without"),
    ("администратора.", "administrator privileges."),
    ("(возможно, доступ идёт через VPN/прокси, который эта проверка не видит).", "(access may be through a VPN/proxy that this check cannot detect)."),
    ("Жду, пока реально поднимется процесс firefox.exe...", "Waiting for the firefox.exe process to actually start..."),
    ("firefox.exe запущен (pid {self.firefox_pid}, по данным Marionette).", "firefox.exe started (pid {self.firefox_pid}, according to Marionette)."),
    ("firefox.exe запущен (pid {self.firefox_pid}).", "firefox.exe started (pid {self.firefox_pid})."),
    ("WARNING: Firefox закрылся во время записи ({exc}) —", "WARNING: Firefox closed during recording ({exc}) —"),
    ("сохраняю то, что успело записаться.", "saving whatever was captured."),
    ("Проверьте, что трек действительно играет и не заглушён в микшере громкости;", "Make sure the track is actually playing and is not muted in the volume mixer;"),
    ("из WAV {RAW_CAPTURE_RATE}Hz/{RAW_CAPTURE_BIT_DEPTH}bit", "from WAV {RAW_CAPTURE_RATE}Hz/{RAW_CAPTURE_BIT_DEPTH}bit"),
    ("только звук firefox.exe (pid={session.firefox_pid})", "firefox.exe audio only (pid={session.firefox_pid})"),
    ("WARNING: браузер недоступен ({reason}).", "WARNING: browser is unavailable ({reason})."),
    ("раз подряд без единого", "times in a row without a single"),
    ("сохранённого трека — дальнейшие перезапуски бессмысленны. Проверьте отчёт выше", "saved track — further restarts are pointless. Check the report above"),
    ("(код выхода / отчёт о падении) и лог geckodriver.", "(exit code / crash report) and the geckodriver log."),
    ("— дальнейшие повторы бессмысленны.", "— further retries are pointless."),
    ("(в GUI — чекбокс «Аварийный режим»).", "(in the GUI, enable the “Fallback mode” checkbox)."),
    ("Starting recording звука", "Starting audio recording"),
    ("Windows build {build} (Process Loopback нужен >= 19041)", "Windows build {build} (Process Loopback requires >= 19041)"),
    ("Format: {cap.description}. Запись {seconds:.0f} с — включите звук в целевом приложении...", "Format: {cap.description}. Recording for {seconds:.0f}s — play audio in the target application..."),
    ("байт: {total}, ошибка: {cap.error}", "bytes: {total}, error: {cap.error}"),

    ("WARNING: не удалось определить длительность трека заранее.", "WARNING: Could not determine the track duration in advance."),
    ("ERROR: захват звука Firefox не запускается", "ERROR: Firefox audio capture cannot be started"),
    ("Получено кадров:", "Frames received:"),
    ("со звуком:", "with audio:"),
    ("байт:", "bytes:"),
    ("Windows build {build} (Process Loopback нужен >= 19041)", "Windows build {build} (Process Loopback requires >= 19041)"),
    ("Windows build", "Windows build"),
    ("Формат:", "Format:"),
    ("Самодиагностика работает только на Windows.", "Self-diagnostics are only available on Windows."),
    ("Получено кадров:", "Frames received:"),
    ("со звуком:", "with audio:"),

    ("Запускаю запись (", "Starting recording ("),
    ("Запущенный основной firefox-bin для этого не требуется", "The main firefox-bin instance does not need to be running for this"),
    ("используйте --no-firefox-cache, если нужно принудительно", "use --no-firefox-cache if you want to force"),
    ("определить профиль/бинарник заново", "profile/binary detection again"),
    ("во время записи вы", "while recording, you"),
    ("на саму", "the recording itself"),
    ("ffmpeg готов:", "ffmpeg ready:"),
    ("ВНИМАНИЕ: проверка не подтвердила интернет, но продолжаю попытки", "WARNING: the connectivity check did not confirm internet access, but retries will continue"),
    ("возможно, доступ идёт через VPN/прокси, который эта проверка не видит", "access may be through a VPN/proxy that this check cannot detect"),
    ("только звук firefox.exe", "firefox.exe audio only"),
    ("firefox.exe запущен", "firefox.exe started"),
    ("по данным Marionette", "according to Marionette"),
    ("Process Loopback нужен >=", "Process Loopback requires >="),
    ("включите звук в целевом приложении", "play audio in the target application"),
    ("ошибка:", "error:"),
    ("из WAV", "from WAV"),
    ("WARNING: Firefox закрылся", "WARNING: Firefox closed"),
    ("сохраняю то, что успело записаться.", "saving whatever was captured."),
    ("для этого не требуется", "is not required for this"),
    ("использую вместо неё", "using instead"),
    ("Обычно это означает, что программа", "This usually means that the application"),
    ("установлена в защищённое место", "is installed in a protected location"),
    ("без прав администратора.", "without administrator privileges."),
    ("раз подряд без единого", "times in a row without a single"),
    ("сохранённого трека", "saved track"),
    ("дальнейшие перезапуски бессмысленны.", "further restarts are pointless."),
    ("Проверьте отчёт выше", "Check the report above"),
    ("код выхода / отчёт о падении", "exit code / crash report"),
    ("и лог geckodriver.", "and the geckodriver log."),
    ("Нужна Windows 10 версии 2004 (сборка 19041) или новее / Windows 11.", "Windows 10 version 2004 (build 19041) or later / Windows 11 is required."),
    ("Аварийный вариант без изоляции (пишет ВЕСЬ звук системы):", "Fallback mode without isolation (records ALL system audio):"),
    ("(в GUI — чекбокс «Аварийный режим»).", "(in the GUI, enable the “Fallback mode” checkbox)."),
    ("Получено кадров:", "Frames received:"),
    ("со звуком:", "with audio:"),
    ("байт:", "bytes:"),
    ("ошибка:", "error:"),
    ("Запущенный основной firefox-bin", "The main firefox-bin"),
    ("например, Program Files", "for example, Program Files"),

    ("запись только из этого Firefox", "capturing audio from this Firefox instance only"),
    ("чтобы не закрывать основной Firefox", "so the main Firefox instance can stay open"),
    ("с временным профилем", "with a temporary profile"),
    ("профилем, основной профиль пользователя при этом не затрагивается.", "profile; the user's main profile will not be affected."),
    ("оставляю как WAV", "keeping WAV"),
    ("возможна короткая пустота в начале записи", "a brief silence may occur at the beginning of the recording"),
    ("проверка каждые", "checking every"),
    ("после обнаружения", "after detection"),
)




def console_language() -> str:
    """Return the language selected in the GUI for child-process console output."""
    value = _os.environ.get("AVSI_LANGUAGE", "").strip().lower()
    return value if value in LANGUAGES else DEFAULT_LANGUAGE


def translate_console_text(value: object, lang: str | None = None) -> str:
    text = str(value)
    if (lang or console_language()) != "en":
        return text

    # Keep quoted video titles and other explicitly quoted payloads intact.
    quoted: list[str] = []

    def protect_quoted(match):
        token = f"\x00AVSI_QUOTED_{len(quoted)}\x00"
        quoted.append(match.group(0))
        return token

    text = _re.sub(r'"[^"\r\n]*"', protect_quoted, text)
    if text.startswith("WARNING: не удалось использовать папку"):
        text = _re.sub(r"'[^'\r\n]*'", protect_quoted, text)

    for source, target in (*_CONSOLE_EN_REPLACEMENTS, *_CONSOLE_EN_EXTRA_REPLACEMENTS):
        text = text.replace(source, target)
    text = _re.sub(r"через (\d+(?:\.\d+)?)с", r"in \1s", text)
    text = _re.sub(r"до (\d+(?:\.\d+)?)с", r"for up to \1s", text)
    text = _re.sub(r"за (\d+(?:\.\d+)?)с", r"within \1s", text)
    text = _re.sub(r"(\d+(?:\.\d+)?)с", r"\1s", text)
    text = _re.sub(r"Запись (\d+(?:\.\d+)?) с —", r"Recording for \1s —", text)
    text = _re.sub(r"ВНИМАНИЕ:", "WARNING:", text)
    text = _re.sub(r"(WARNING: could not use the directory .*?) для (.*?) —", r"\1 for \\2 —", text)
    text = text.replace("WARNING: Firefox closed во время записи", "WARNING: Firefox closed during recording")
    for index, original in enumerate(quoted):
        text = text.replace(f"\x00AVSI_QUOTED_{index}\x00", original)
    return text


def install_console_translation() -> None:
    """Translate application-authored print() text without changing payload data."""
    if console_language() != "en" or getattr(_builtins.print, "_avsi_i18n", False):
        return
    original_print = _builtins.print

    def localized_print(*args, **kwargs):
        localized = tuple(translate_console_text(arg, "en") if isinstance(arg, str) else arg for arg in args)
        return original_print(*localized, **kwargs)

    localized_print._avsi_i18n = True
    _builtins.print = localized_print
