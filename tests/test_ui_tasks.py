from __future__ import annotations

import importlib.util
import os
import shutil
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HAS_PYSIDE = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(HAS_PYSIDE, "PySide6 is not installed")
class UiTaskLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from vemu.ui import configure_webengine_environment

        configure_webengine_environment()
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QApplication

        cls._settings_dir = tempfile.mkdtemp(prefix="vemu-ui-tasks-")
        QSettings.setPath(
            QSettings.Format.NativeFormat,
            QSettings.Scope.UserScope,
            cls._settings_dir,
        )
        cls.addClassCleanup(shutil.rmtree, cls._settings_dir, True)
        cls.app = QApplication.instance() or QApplication([])

    def _drain_until(self, predicate, timeout_ms: int = 3000) -> None:
        from PySide6.QtTest import QTest

        for _ in range(timeout_ms // 10):
            self.app.processEvents()
            if predicate():
                return
            QTest.qWait(10)
        self.app.processEvents()

    def _main_window(self):
        from vemu.ui.app import MainWindow

        class FakeBackend:
            def list_domains(self):
                return []

            def vm_seamless_rollback(self, *_args, **_kwargs) -> dict:
                return {}

            def close(self) -> None:
                return None

        return MainWindow(FakeBackend(), dark=False)

    def test_boot_task_stays_referenced_until_finished(self) -> None:
        window = self._main_window()
        try:
            seen: list[tuple[str, bool]] = []
            window._refresh_and_select = lambda name: seen.append(
                (name, window._boot_task is not None)
            )
            window._run_boot_task(
                "vm1",
                lambda: {"ok": True},
                "Boot menu",
                "Done",
            )
            task = window._boot_task
            self.assertIsNotNone(task)
            self.assertTrue(task.wait(3000))
            self._drain_until(lambda: window._boot_task is None)
            self.assertIsNone(window._boot_task)
            self.assertEqual(seen, [("vm1", True)])
        finally:
            window.close()

    def test_rollback_task_is_cleared_after_finished(self) -> None:
        window = self._main_window()
        try:
            window._refresh_and_select = lambda _name: None
            with mock.patch("vemu.ui.app.QMessageBox.information"):
                window._remove_seamless_mode(
                    "vm1", forget_password=False
                )
                task = window._rollback_task
                self.assertIsNotNone(task)
                self.assertTrue(task.wait(3000))
                self._drain_until(
                    lambda: window._rollback_task is None
                )
            self.assertIsNone(window._rollback_task)
        finally:
            window.close()

    def test_storage_add_accepts_only_after_thread_finished(self) -> None:
        from PySide6.QtWidgets import QDialog

        from vemu.ui.storage_page import StorageAddDialog

        class FakeBackend:
            def storage_add(
                self, path: str, role: str, *, dry_run: bool
            ) -> dict:
                return {
                    "location": {
                        "path": path,
                        "role": role,
                        "selinux": {},
                        "qemu_access": {},
                    },
                    "actions": [],
                }

        dialog = StorageAddDialog(FakeBackend())
        try:
            dialog.path_edit.setText("/tmp/vemu-storage")
            accepted_with_task: list[bool] = []
            rejected: list[bool] = []
            original_accept = dialog.accept

            def accept() -> None:
                accepted_with_task.append(dialog._task is not None)
                original_accept()

            dialog.accept = accept  # type: ignore[method-assign]
            dialog.rejected.connect(lambda: rejected.append(True))
            dialog._apply()
            task = dialog._task
            self.assertIsNotNone(task)
            dialog.reject()
            self.assertEqual(rejected, [])
            self.assertTrue(task.wait(3000))
            self._drain_until(lambda: dialog._task is None)
            self.assertEqual(
                dialog.result(), int(QDialog.DialogCode.Accepted)
            )
            self.assertEqual(accepted_with_task, [False])
            self.assertEqual(rejected, [])
        finally:
            dialog.close()


if __name__ == "__main__":
    unittest.main()
