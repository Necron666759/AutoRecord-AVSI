from pathlib import Path
import os
import unittest
from unittest.mock import patch

import i18n


ROOT = Path(__file__).resolve().parents[1]


class ConsoleLocalizationTests(unittest.TestCase):
    def test_english_console_messages_are_translated(self):
        examples = {
            "Использую профиль Firefox: /tmp/profile": "Using Firefox profile: /tmp/profile",
            "Запускаю geckodriver + firefox-bin...": "Starting geckodriver + firefox-bin...",
            "Останавливаю запись...": "Stopping recording...",
            "Кэш профиля/бинарника Firefox очищен.": "Firefox profile/binary cache cleared.",
            "WARNING: не удалось определить длительность видео заранее.":
                "WARNING: Could not determine the video duration in advance.",
        }
        for source, expected in examples.items():
            with self.subTest(source=source):
                self.assertEqual(i18n.translate_console_text(source, "en"), expected)

    def test_dynamic_time_values_are_translated(self):
        self.assertEqual(
            i18n.translate_console_text(
                "Ожидаю появления процесса firefox-bin (до 15с)...", "en"
            ),
            "Waiting for the firefox-bin process to appear (for up to 15s)...",
        )
        self.assertEqual(
            i18n.translate_console_text(
                "Перезапускаю браузер (попытка 2/5) через 3с...", "en"
            ),
            "Restarting browser (attempt 2/5) in 3s...",
        )

    def test_dynamic_titles_and_non_application_text_are_preserved(self):
        self.assertEqual(
            i18n.translate_console_text(
                'Использую профиль Firefox: "не удалось определить длительность"', "en"
            ),
            'Using Firefox profile: "не удалось определить длительность"',
        )
        source = "Название: не удалось определить длительность"
        self.assertEqual(i18n.translate_console_text(source, "en"), source)

    def test_russian_language_keeps_original_messages(self):
        source = "Использую профиль Firefox: /tmp/profile"
        self.assertEqual(i18n.translate_console_text(source, "ru"), source)

    def test_environment_selects_console_language(self):
        with patch.dict(os.environ, {"AVSI_LANGUAGE": "en"}):
            self.assertEqual(i18n.console_language(), "en")
        with patch.dict(os.environ, {"AVSI_LANGUAGE": "ru"}):
            self.assertEqual(i18n.console_language(), "ru")

    def test_recording_worker_print_literals_are_fully_localized(self):
        import ast
        import re

        def literal_parts(node):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                return node.value
            if isinstance(node, ast.JoinedStr):
                return "".join(
                    value.value if isinstance(value, ast.Constant) and isinstance(value.value, str)
                    else "1"
                    for value in node.values
                )
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
                return literal_parts(node.left) + literal_parts(node.right)
            return ""

        worker_paths = (
            ROOT / "auto_record_suno.py",
            ROOT / "auto_record_youtube.py",
            ROOT / "AppDir" / "usr" / "bin" / "auto_record_suno.py",
            ROOT / "AppDir" / "usr" / "bin" / "auto_record_youtube.py",
            ROOT / "WinPort" / "auto_record_suno.py",
            ROOT / "WinPort" / "auto_record_youtube.py",
            ROOT / "WinPort" / "screen_capture.py",
            ROOT / "WinPort" / "encode_helpers.py",
            ROOT / "WinPort" / "firefox_profile_cleanup.py",
            ROOT / "WinPort" / "win_audio_loopback.py",
        )
        for path in worker_paths:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                if not isinstance(node.func, ast.Name) or node.func.id != "print":
                    continue
                for arg in node.args:
                    literal = literal_parts(arg)
                    if re.search(r"[А-Яа-яЁё]", literal):
                        translated = i18n.translate_console_text(literal, "en")
                        with self.subTest(path=path.relative_to(ROOT), line=node.lineno,
                                          message=literal):
                            self.assertNotRegex(translated, r"[А-Яа-яЁё]")

    def test_appimage_i18n_is_in_sync_with_linux_source(self):
        source = (ROOT / "i18n.py").read_bytes()
        packaged = (ROOT / "AppDir" / "usr" / "bin" / "i18n.py").read_bytes()
        self.assertEqual(source, packaged)

    def test_recording_workers_install_console_localization(self):
        worker_paths = (
            ROOT / "auto_record_suno.py",
            ROOT / "AppDir" / "usr" / "bin" / "auto_record_suno.py",
            ROOT / "WinPort" / "auto_record_suno.py",
        )
        for path in worker_paths:
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8")
                self.assertIn("from i18n import install_console_translation", source)
                self.assertIn("install_console_translation()", source)

    def test_gui_passes_selected_language_to_workers(self):
        gui_paths = (
            ROOT / "recorder_gui.py",
            ROOT / "AppDir" / "usr" / "bin" / "recorder_gui.py",
            ROOT / "WinPort" / "recorder_gui.py",
        )
        for path in gui_paths:
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8")
                self.assertIn('"AVSI_LANGUAGE":', source)
                self.assertIn("self.lang_var.get()", source)


if __name__ == "__main__":
    unittest.main()
