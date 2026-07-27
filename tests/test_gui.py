from __future__ import annotations

import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from ees_stay_verification.gui import MainWindow, ProfileDialog, apply_style


class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])
        apply_style(cls.application)

    def test_main_window_and_profile_dialog_can_be_created(self) -> None:
        with tempfile.TemporaryDirectory() as data_dir:
            previous_data_dir = os.environ.get("EES_STAY_VERIFICATION_DATA_DIR")
            os.environ["EES_STAY_VERIFICATION_DATA_DIR"] = data_dir
            try:
                window = MainWindow()
                dialog = ProfileDialog(window)
                self.assertEqual("EES Stay Verification", window.windowTitle())
                self.assertIsNotNone(window.profiles_page.list_widget)
                dialog.close()
                window.close()
            finally:
                if previous_data_dir is None:
                    os.environ.pop("EES_STAY_VERIFICATION_DATA_DIR", None)
                else:
                    os.environ["EES_STAY_VERIFICATION_DATA_DIR"] = previous_data_dir


if __name__ == "__main__":
    unittest.main()
