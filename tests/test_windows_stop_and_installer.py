import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WindowsStopRegressionTests(unittest.TestCase):
    def test_control_channel_callback_runs_before_interrupt(self):
        source = (ROOT / "WinPort" / "auto_record_suno.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "setup_control_channel"
        )
        callback_calls = [
            node for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "on_stop"
        ]
        interrupt_calls = [
            node for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "interrupt_main_thread"
        ]
        self.assertEqual(len(callback_calls), 1)
        self.assertEqual(len(interrupt_calls), 1)
        self.assertLess(callback_calls[0].lineno, interrupt_calls[0].lineno)

    def test_youtube_stop_event_is_set_by_control_channel(self):
        source = (ROOT / "WinPort" / "auto_record_youtube.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        main = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        event_assignment = next(
            node for node in ast.walk(main)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "stop_event"
                    for target in node.targets)
        )
        self.assertIsInstance(event_assignment.value, ast.Call)
        self.assertEqual(ast.unparse(event_assignment.value.func), "threading.Event")
        self.assertIn("on_stop=lambda _reason: stop_event.set()", source)

    def test_stop_related_capture_error_exits_instead_of_waiting_for_next_video(self):
        source = (ROOT / "WinPort" / "auto_record_youtube.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        main = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "main"
        )
        stop_checks = [
            node for node in ast.walk(main)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "is_set"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "stop_event"
        ]
        self.assertTrue(stop_checks)
        self.assertTrue(any(
            isinstance(child, ast.Break)
            for check in stop_checks
            for child in ast.walk(main)
            if isinstance(child, ast.Break) and child.lineno > check.lineno
        ))


class SourceFirefoxShutdownTests(unittest.TestCase):
    def test_source_browser_is_closed_only_after_profile_copy(self):
        source = (ROOT / "WinPort" / "auto_record_suno.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        session = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "GeckoSession"
        )
        init = next(node for node in session.body if isinstance(node, ast.FunctionDef) and node.name == "__init__")
        calls = [
            node for node in ast.walk(init)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"make_profile_copy", "_close_existing_firefox_after_copy"}
        ]
        copy_call = next(node for node in calls if node.func.id == "make_profile_copy")
        close_call = next(node for node in calls if node.func.id == "_close_existing_firefox_after_copy")
        self.assertLess(copy_call.lineno, close_call.lineno)
        self.assertIn("_find_single_existing_firefox_root_pid(firefox_binary)", source)

    def test_source_firefox_close_uses_graceful_taskkill_before_force_fallback(self):
        source = (ROOT / "WinPort" / "auto_record_suno.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        helper = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_close_existing_firefox_after_copy"
        )
        taskkill_calls = [
            node for node in ast.walk(helper)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "run"
        ]
        self.assertTrue(taskkill_calls)
        command = taskkill_calls[0].args[0]
        self.assertIsInstance(command, ast.List)
        self.assertEqual(
            [ast.literal_eval(item) for item in command.elts if isinstance(item, ast.Constant)],
            ["taskkill", "/PID", "/T"],
        )
        self.assertTrue(any(
            isinstance(item, ast.Call)
            and ast.unparse(item.func) == "win_process.kill_process_tree"
            for item in ast.walk(helper)
        ))


class PerUserInstallerTests(unittest.TestCase):
    def test_msi_targets_roaming_appdata_and_per_user_scope(self):
        source = (ROOT / "WinPort" / "build-windows.sh").read_text(encoding="utf-8")
        self.assertIn('InstallScope="perUser"', source)
        self.assertIn('<Directory Id="AppDataFolder">', source)
        self.assertNotIn('InstallScope="perMachine"', source)

    def test_nsis_targets_appdata_without_elevation(self):
        source = (ROOT / "WinPort" / "build-windows.sh").read_text(encoding="utf-8")
        self.assertIn('InstallDir "\\$APPDATA\\\\${APP_NAME}"', source)
        self.assertIn("RequestExecutionLevel user", source)
        self.assertNotIn("RequestExecutionLevel admin", source)

    def test_nsis_uninstall_registry_is_per_user(self):
        source = (ROOT / "WinPort" / "build-windows.sh").read_text(encoding="utf-8")
        self.assertIn('WriteRegStr HKCU "Software\\\\Microsoft\\\\Windows\\\\CurrentVersion\\\\Uninstall', source)
        self.assertNotIn('WriteRegStr HKLM "Software\\\\Microsoft\\\\Windows\\\\CurrentVersion\\\\Uninstall', source)
        self.assertIn('DeleteRegKey HKCU "Software\\\\Microsoft\\\\Windows\\\\CurrentVersion\\\\Uninstall', source)


if __name__ == "__main__":
    unittest.main()
