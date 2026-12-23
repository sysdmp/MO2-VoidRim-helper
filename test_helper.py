"""Exercise the MO2 2.5.2 button layouts and version fixes with real Qt widgets and a minimal host."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import mobase

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

import voidrim_helper as helper


class MarkerTests(unittest.TestCase):
    def test_startup_modes(self):
        with TemporaryDirectory() as root, patch.object(
            helper.QCoreApplication, "applicationDirPath", return_value=root
        ):
            marker = Path(root) / "plugins" / "data" / "voidrim-dev.txt"
            normal = helper.createPlugin()
            self.assertIsInstance(normal, mobase.IPlugin)
            self.assertNotIsInstance(normal, mobase.IPluginTool)
            self.assertEqual(normal.settings(), [])
            self.assertFalse(hasattr(normal, "display"))

            marker.parent.mkdir(parents=True)
            marker.touch()
            dev = helper.createPlugin()
            self.assertIsInstance(dev, mobase.IPluginTool)
            self.assertEqual(dev.name(), normal.name())
            self.assertEqual(dev.localizedName(), "VoidRim helper")
            self.assertEqual(dev.displayName(), "VoidRim helper - Fix installed versions")
            self.assertEqual(dev.version(), normal.version())
            self.assertEqual({s.key: s.default_value for s in dev.settings()}, {
                "hide_sort_button": True,
                "hide_unlock_button": True,
                "fix_version_on_install": True,
            })

            marker.unlink()
            self.assertEqual(helper.createPlugin().settings(), [])
            self.assertEqual(len(dev.settings()), 3)


class LockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enabled = self.hide = True
        self.plugin = helper.DeveloperHelper()
        self.assertTrue(self.plugin.init(self))
        self.addCleanup(self.app.removeEventFilter, self.plugin._filter)

    def modList(self):
        return self

    def onModInstalled(self, callback):
        self.callback = callback
        return True

    def isPluginEnabled(self, name):
        return self.enabled and name == "VoidRim helper"

    def pluginSetting(self, name, key):
        if key == "hide_sort_button":
            return self.sort_hidden and name == "VoidRim helper"
        return self.hide and (name, key) == ("VoidRim helper", "hide_unlock_button")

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

    def test_forced_buttons_ignore_saved_opt_outs(self):
        self.hide = self.sort_hidden = False
        normal = helper.VoidRimHelper()
        self.assertTrue(normal.init(self))
        self.addCleanup(self.app.removeEventFilter, normal._filter)
        self.panel()
        self.window.setObjectName("MainWindow")
        self.assertTrue(self.add("Unlock").isHidden())
        button = QPushButton("Sort")
        button.setObjectName("sortButton")
        self.buttons.addWidget(button)
        self.app.processEvents()
        self.assertTrue(button.isHidden())

    def test_sort_button_and_replacement(self):
        settings = {s.key: s.default_value for s in self.plugin.settings()}
        self.sort_hidden = settings["hide_sort_button"]
        self.assertIs(self.sort_hidden, True)
        self.hide = False
        self.panel()
        self.window.setObjectName("MainWindow")
        for caption in ("Sort", "Localized caption"):
            button = QPushButton(caption)
            button.setObjectName("sortButton")
            self.buttons.addWidget(button)
            self.app.processEvents()
            self.assertTrue(button.isHidden())
            button.show()
            self.assertTrue(button.isHidden())
            button.setParent(None)
        self.assertTrue(self.add("Unlock").isVisible())
        self.assertTrue(self.add("Sort").isVisible())

    def test_sort_scope_and_opt_out(self):
        self.panel(QDialog)
        self.sort_hidden = True
        button = QPushButton("Sort", self.window)
        button.setObjectName("sortButton")
        button.show()
        self.assertTrue(button.isVisible())
        button.hide()
        self.window.setObjectName("MainWindow")
        self.sort_hidden = False
        button.show()
        self.assertTrue(button.isVisible())
        self.assertTrue(self.add("Unlock").isHidden())
        button.hide()
        self.sort_hidden = True
        self.enabled = False
        button.show()
        self.assertTrue(button.isVisible())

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


class VersionTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.meta = Path(temp.name) / "Example.zip.meta"
        self.meta.write_text("[General]\nversion=2.1\nnewestVersion=3.0\n")
        self.mod = Mock()
        self.mod.version.return_value = mobase.VersionInfo("1.0")
        self.mod.newestVersion.return_value = mobase.VersionInfo("3.0")
        self.mod.installationFile.return_value = "Example.zip"
        self.host = Mock()
        self.host.downloadsPath.return_value = temp.name
        self.plugin = helper.DeveloperHelper()
        self.assertTrue(self.plugin.init(self.host))
        self.addCleanup(self.app.removeEventFilter, self.plugin._filter)
        self.mods = self.host.modList()
        self.install = self.mods.onModInstalled.call_args.args[0]

    def test_forced_version_ignores_saved_opt_out(self):
        self.host.pluginSetting.return_value = False
        normal = helper.VoidRimHelper()
        self.assertTrue(normal.init(self.host))
        self.addCleanup(self.app.removeEventFilter, normal._filter)
        self.mods.onModInstalled.call_args.args[0](self.mod)
        self.mod.setVersion.assert_called_once_with(mobase.VersionInfo("2.1"))
        self.host.pluginSetting.assert_not_called()

    def test_install(self):
        settings = {s.key: s.default_value for s in self.plugin.settings()}
        self.assertIs(settings["fix_version_on_install"], True)
        self.install(self.mod)
        self.host.pluginSetting.assert_called_with("VoidRim helper", "fix_version_on_install")
        self.mod.setVersion.assert_called_once_with(mobase.VersionInfo("2.1"))

    def test_disabled(self):
        self.host.pluginSetting.return_value = False
        self.install(self.mod)
        self.host.pluginSetting.return_value = True
        self.host.isPluginEnabled.return_value = False
        self.install(self.mod)
        self.mod.setVersion.assert_not_called()

    def test_skip_current_or_equivalent(self):
        for value in ("3.0", "2.1.0.0"):
            self.mod.version.return_value = mobase.VersionInfo(value)
            self.install(self.mod)
        self.mod.setVersion.assert_not_called()

    def test_missing_or_empty_metadata(self):
        for text in ("[General]\nversion=\n", "[General]\nnewestVersion=3.0\n"):
            self.meta.write_text(text)
            self.install(self.mod)
        self.mod.installationFile.return_value = "missing.zip"
        self.install(self.mod)
        self.mod.installationFile.return_value = ""
        self.install(self.mod)
        self.mod.setVersion.assert_not_called()

    def test_manual_confirmation(self):
        self.mods.allMods.return_value = ["Example"]
        self.mods.getMod.return_value = self.mod
        buttons = helper.QMessageBox.StandardButton
        with patch.object(helper.QMessageBox, "question", side_effect=[buttons.No, buttons.Yes]):
            self.plugin.display()
            self.mod.setVersion.assert_not_called()
            self.plugin.display()
            self.mod.setVersion.assert_called_once_with(mobase.VersionInfo("2.1"))


if __name__ == "__main__":
    unittest.main()
