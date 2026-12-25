import ast
import os
import sys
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



class WindowsProcessApiPrototypeTests(unittest.TestCase):
    def _module(self):
        source = (ROOT / "WinPort" / "win_process.py").read_text(encoding="utf-8")
        return source, ast.parse(source)

    def test_handle_returning_and_handle_consuming_apis_have_explicit_prototypes(self):
        _source, tree = self._module()
        setup = next(
            node for node in tree.body
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Compare)
            and ast.unparse(node.test) == "_k32 is not None"
        )
        assignments = {}
        for node in ast.walk(setup):
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target = node.targets[0]
                if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Attribute):
                    if isinstance(target.value.value, ast.Name) and target.value.value.id == "_k32":
                        assignments[f"{target.value.attr}.{target.attr}"] = ast.unparse(node.value)

        expected = {
            "CreateToolhelp32Snapshot.restype": "wintypes.HANDLE",
            "Process32First.restype": "wintypes.BOOL",
            "Process32Next.restype": "wintypes.BOOL",
            "OpenProcess.restype": "wintypes.HANDLE",
            "QueryFullProcessImageNameW.restype": "wintypes.BOOL",
            "GetExitCodeProcess.restype": "wintypes.BOOL",
            "CloseHandle.restype": "wintypes.BOOL",
        }
        for key, value in expected.items():
            with self.subTest(api=key):
                self.assertEqual(assignments.get(key), value)

    def test_process_enumeration_and_image_lookup_use_typed_api_instance(self):
        _source, tree = self._module()
        functions = {
            node.name: node for node in tree.body
            if isinstance(node, ast.FunctionDef)
        }
        for function_name, expected_calls in {
            "list_processes": {
                "_k32.CreateToolhelp32Snapshot", "_k32.Process32First",
                "_k32.Process32Next", "_k32.CloseHandle",
            },
            "get_process_exe_path": {
                "_k32.OpenProcess", "_k32.QueryFullProcessImageNameW",
                "_k32.CloseHandle",
            },
        }.items():
            actual = {
                ast.unparse(node.func) for node in ast.walk(functions[function_name])
                if isinstance(node, ast.Call)
            }
            with self.subTest(function=function_name):
                self.assertTrue(expected_calls.issubset(actual))

    def test_process_entry_heap_field_uses_pointer_sized_integer(self):
        _source, tree = self._module()
        entry = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "PROCESSENTRY32"
        )
        fields = next(
            node.value for node in entry.body
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "_fields_" for target in node.targets)
        )
        heap_field = next(item for item in fields.elts if ast.literal_eval(item.elts[0]) == "th32DefaultHeapID")
        self.assertEqual(ast.unparse(heap_field.elts[1]), "ctypes.c_size_t")



class WindowsProcessApiRuntimeTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "requires native Windows WinAPI")
    def test_process_snapshot_and_executable_lookup_on_current_process(self):
        win_port = str(ROOT / "WinPort")
        if win_port not in sys.path:
            sys.path.insert(0, win_port)
        import win_process

        pid = os.getpid()
        processes = win_process.list_processes()
        self.assertTrue(any(process.pid == pid for process in processes))
        self.assertTrue(win_process.is_pid_alive(pid))
        self.assertTrue(win_process.get_process_exe_path(pid))


if __name__ == "__main__":
    unittest.main()
