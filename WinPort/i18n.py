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
DEFAULT_LANGUAGE = "ru"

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
        "profile_delete_confirm_title": "Удалить профиль",
        "profile_delete_confirm": "Удалить профиль «{name}»?",
        "profile_none_selected": "Сначала выберите профиль в списке.",
        "profile_empty_name": "Введите имя профиля.",

        "containers_group": "Во что конвертировать после записи "
                             "(ничего не выбрано = WAV 96kHz/24bit по умолчанию)",
        "group_audio": "Аудио",
        "group_video": "Видео",
        "container_default": "(не выбрано) -> WAV 96kHz/24bit",

        "url_label": "URL (необязательно):",
        "dest_label": "Папка сохранения:",
        "choose_btn": "Выбрать...",
        "capture_fallback_label": "Аварийный режим: писать весь звук системы (без изоляции по Firefox)",
        "video_audio_label": "Звук внутри видео:",
        "audio_container_default": "(не выбрано) -> WAV 96kHz/24bit, где контейнер это поддерживает",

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
        "worker_no_output": "\n[процесс не вывел ни одной строки — если это неожиданно, "
                             "посмотрите файл журнала: {path}]\n",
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
        "profile_delete_confirm_title": "Delete profile",
        "profile_delete_confirm": "Delete profile \"{name}\"?",
        "profile_none_selected": "Select a profile from the list first.",
        "profile_empty_name": "Enter a profile name.",

        "containers_group": "Convert to after recording "
                             "(nothing selected = WAV 96kHz/24bit by default)",
        "group_audio": "Audio",
        "group_video": "Video",
        "container_default": "(not selected) -> WAV 96kHz/24bit",

        "url_label": "URL (optional):",
        "dest_label": "Save folder:",
        "choose_btn": "Browse...",
        "capture_fallback_label": "Fallback mode: record all system audio (no Firefox isolation)",
        "video_audio_label": "Audio inside video:",
        "audio_container_default": "(not selected) -> WAV 96kHz/24bit where the container supports it",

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
        "worker_no_output": "\n[the process printed nothing - if that is unexpected, "
                             "see the log file: {path}]\n",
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
    ("найдено", "found"),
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
    ("Запускаю запись", "Starting recording"),
    ("Событие окончания записи:", "Recording end event:"),
    ("Останавливаю запись...", "Stopping recording..."),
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
    ("ВНИМАНИЕ:", "WARNING:"),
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
    ("WARNING: не удалось определить длительность", "WARNING: could not determine the duration"),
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
    ("Самодиагностика работает только на Windows.", "Self-diagnostics are only available on Windows."),
    ("Получено кадров:", "Frames received:"),
    ("со звуком:", "with audio:"),
)


def console_language() -> str:
    """Return the language selected in the GUI for child-process console output."""
    return "en" if _os.environ.get("AVSI_LANGUAGE", "").strip().lower() == "en" else "ru"


def translate_console_text(value: object, lang: str | None = None) -> str:
    text = str(value)
    if (lang or console_language()) != "en":
        return text
    for source, target in (*_CONSOLE_EN_REPLACEMENTS, *_CONSOLE_EN_EXTRA_REPLACEMENTS):
        text = text.replace(source, target)
    text = _re.sub(r" через (\\d+(?:\\.\\d+)?)с", r" in \\1s", text)
    text = _re.sub(r" до (\\d+(?:\\.\\d+)?)с", r" for up to \\1s", text)
    text = _re.sub(r" за (\\d+(?:\\.\\d+)?)с", r" within \\1s", text)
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
