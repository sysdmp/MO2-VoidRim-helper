"""Exercise the MO2 2.5.2 lock layout with real Qt widgets and a minimal host."""
import unittest

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

import voidrim_helper as helper


class LockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enabled = self.hide = True
        self.plugin = helper.createPlugin()
        self.assertTrue(self.plugin.init(self))
        self.addCleanup(self.app.removeEventFilter, self.plugin._filter)

    def isPluginEnabled(self, name):
        return self.enabled and name == "Voidrim helper"

    def pluginSetting(self, name, key):
        return self.hide and (name, key) == ("Voidrim helper", "hide_unlock_button")

    def panel(self, window_type=QWidget):
        self.window = window_type()
        self.window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.addCleanup(self.window.close)
        frame = QFrame(self.window)
        layout = QVBoxLayout(frame)
        layout.addWidget(QLabel("Message"))
        layout.addWidget(QLabel("Process"))
        row = QWidget()
        layout.addWidget(row)
        self.buttons = QHBoxLayout(row)
        self.window.show()

    def add(self, caption):
        button = QPushButton(caption)
        self.buttons.addWidget(button)
        self.app.processEvents()
        return button

    def test_defaults_and_recreation(self):
        self.assertTrue(self.plugin.enabledByDefault())
        setting = self.plugin.settings()[0]
        self.assertEqual(setting.key, "hide_unlock_button")
        self.assertIs(setting.default_value, True)
        for kind in (QWidget, QDialog):
            self.panel(kind)
            button = self.add("Unlock")
            self.assertTrue(button.isHidden())
            button.setParent(None)
            self.assertTrue(self.add("Unlock").isHidden())
            self.assertTrue(self.window.isVisible())

    def test_other_controls(self):
        self.panel()
        for caption in ("Exit Now", "Cancel", "Sort", "Unlock all", "Instances"):
            self.assertTrue(self.add(caption).isVisible())
        other = QPushButton("Unlock", self.window)
        other.show()
        self.assertTrue(other.isVisible())

    def test_opt_out(self):
        self.panel()
        self.hide = False
        self.assertTrue(self.add("Unlock").isVisible())
        self.hide, self.enabled = True, False
        self.assertTrue(self.add("Unlock").isVisible())


if __name__ == "__main__":
    unittest.main()
