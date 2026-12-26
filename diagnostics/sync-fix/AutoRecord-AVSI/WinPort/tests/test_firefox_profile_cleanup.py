import ctypes
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import firefox_profile_cleanup as cleanup


class FakeFunction:
    def __init__(self, callback):
        self.callback = callback
        self.argtypes = None
        self.restype = None

    def __call__(self, *args):
        return self.callback(*args)


class FakeKernel32:
    def __init__(self, create_handle=123, lock_result=1):
        self.create_handle = create_handle
        self.lock_result = lock_result
        self.unlocked = False
        self.closed = False
        self.CreateFileW = FakeFunction(lambda *args: self.create_handle)
        self.LockFileEx = FakeFunction(lambda *args: self.lock_result)
        self.UnlockFileEx = FakeFunction(self._unlock)
        self.CloseHandle = FakeFunction(self._close)

    def _unlock(self, *args):
        self.unlocked = True
        return 1

    def _close(self, *args):
        self.closed = True
        return 1


class LockCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.profile = Path(self.temp.name)
        (self.profile / "parent.lock").touch()

    def tearDown(self):
        self.temp.cleanup()

    def run_check(self, api, error=0):
        with mock.patch.object(cleanup.ctypes, "WinDLL", return_value=api, create=True), \
             mock.patch.object(cleanup.ctypes, "get_last_error", return_value=error, create=True):
            return cleanup._windows_profile_lock_is_held(self.profile)

    def test_missing_lock_is_free_without_calling_winapi(self):
        (self.profile / "parent.lock").unlink()
        self.assertIs(cleanup._windows_profile_lock_is_held(self.profile), False)

    def test_symlink_lock_is_indeterminate(self):
        lock = self.profile / "parent.lock"
        lock.unlink()
        target = self.profile / "target"
        target.touch()
        try:
            lock.symlink_to(target)
        except OSError:
            self.skipTest("symlinks are unavailable")
        self.assertIs(cleanup._windows_profile_lock_is_held(self.profile), None)

    def test_successful_lock_means_free_and_releases_resources(self):
        api = FakeKernel32(lock_result=1)
        self.assertIs(self.run_check(api), False)
        self.assertTrue(api.unlocked)
        self.assertTrue(api.closed)

    def test_lock_violation_means_in_use(self):
        api = FakeKernel32(lock_result=0)
        self.assertIs(self.run_check(api, error=33), True)
        self.assertTrue(api.closed)

    def test_unexpected_lock_error_is_indeterminate(self):
        self.assertIs(self.run_check(FakeKernel32(lock_result=0), error=5), None)

    def test_sharing_violation_means_in_use(self):
        invalid = ctypes.c_void_p(-1).value
        self.assertIs(self.run_check(FakeKernel32(create_handle=invalid), error=32), True)

    def test_unexpected_open_error_is_indeterminate(self):
        invalid = ctypes.c_void_p(-1).value
        self.assertIs(self.run_check(FakeKernel32(create_handle=invalid), error=5), None)

    def test_api_exception_is_indeterminate(self):
        with mock.patch.object(cleanup, "_windows_profile_lock_is_held",
                               side_effect=OSError("API failure")):
            self.assertIs(cleanup._autorecord_profile_is_running(self.profile), None)


class YoutubeCleanupIntegrationTests(unittest.TestCase):
    def test_youtube_cleanup_calls_supply_pid_liveness_callback(self):
        import ast

        source_path = Path(__file__).resolve().parents[1] / "auto_record_youtube.py"
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "cleanup_autorecord_firefox_profiles"
        ]
        self.assertEqual(len(calls), 2)
        for call in calls:
            self.assertEqual(len(call.args), 1)
            self.assertIsInstance(call.args[0], ast.Name)
            self.assertEqual(call.args[0].id, "_autorecord_pid_is_alive")


class CleanupDecisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.gettempdir = mock.patch.object(cleanup.tempfile, "gettempdir",
                                             return_value=str(self.root))
        self.gettempdir.start()
        self.addCleanup(self.gettempdir.stop)
        self.lock_result = False
        self.lock_patch = mock.patch.object(
            cleanup, "_autorecord_profile_is_running",
            side_effect=lambda _path: self.lock_result,
        )
        self.lock_patch.start()
        self.addCleanup(self.lock_patch.stop)

    def tearDown(self):
        self.temp.cleanup()

    def make_profile(self, name="auto_record_suno_profile_case", owner=None,
                     with_profile=True, age_seconds=0):
        folder = self.root / name
        folder.mkdir()
        if owner is not None:
            (folder / ".autorecord-owner").write_text(str(owner), encoding="ascii")
        if with_profile:
            (folder / "profile").mkdir()
            (folder / "profile" / "parent.lock").touch()
        old = time.time() - age_seconds
        os.utime(folder, (old, old))
        return folder

    def run_cleanup(self, alive=lambda _pid: False):
        cleanup.cleanup_autorecord_firefox_profiles(alive)

    def test_live_owner_is_preserved(self):
        folder = self.make_profile(owner=101)
        self.run_cleanup(lambda pid: pid == 101)
        self.assertTrue(folder.exists())

    def test_dead_owner_and_free_lock_are_removed(self):
        folder = self.make_profile(owner=101)
        self.run_cleanup()
        self.assertFalse(folder.exists())

    def test_dead_owner_and_held_lock_are_preserved(self):
        folder = self.make_profile(owner=101)
        self.lock_result = True
        self.run_cleanup()
        self.assertTrue(folder.exists())

    def test_dead_owner_and_unknown_lock_are_preserved(self):
        folder = self.make_profile(owner=101)
        self.lock_result = None
        self.run_cleanup()
        self.assertTrue(folder.exists())

    def test_recent_legacy_directory_is_preserved(self):
        folder = self.make_profile(age_seconds=60)
        self.run_cleanup()
        self.assertTrue(folder.exists())

    def test_old_legacy_directory_with_free_lock_is_removed(self):
        folder = self.make_profile(age_seconds=25 * 60 * 60)
        self.run_cleanup()
        self.assertFalse(folder.exists())

    def test_old_legacy_directory_with_held_lock_is_preserved(self):
        folder = self.make_profile(age_seconds=25 * 60 * 60)
        self.lock_result = True
        self.run_cleanup()
        self.assertTrue(folder.exists())

    def test_missing_profile_subdirectory_removes_temp_folder(self):
        folder = self.make_profile(with_profile=False, owner=101)
        self.run_cleanup()
        self.assertFalse(folder.exists())

    def test_malformed_owner_marker_is_preserved(self):
        folder = self.make_profile()
        (folder / ".autorecord-owner").write_text("not-a-pid", encoding="ascii")
        self.run_cleanup()
        self.assertTrue(folder.exists())

    def test_unrelated_and_persistent_cache_paths_are_untouched(self):
        unrelated = self.root / "ordinary_firefox_profile"
        unrelated.mkdir()
        persistent = self.root / "auto_record_suno" / "firefox_profile"
        persistent.mkdir(parents=True)
        self.make_profile(owner=7)
        self.run_cleanup()
        self.assertTrue(unrelated.exists())
        self.assertTrue(persistent.exists())


if __name__ == "__main__":
    unittest.main()
