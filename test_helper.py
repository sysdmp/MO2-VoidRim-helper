"""Exercise the MO2 2.5.2 button layouts and version fixes with real Qt widgets and a minimal host."""
import json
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
            normal, = helper.createPlugins()
            self.assertIsInstance(normal, mobase.IPlugin)
            self.assertNotIsInstance(normal, mobase.IPluginTool)
            self.assertEqual(normal.settings(), [])
            self.assertFalse(hasattr(normal, "display"))

            marker.parent.mkdir(parents=True)
            marker.touch()
            dev, release = helper.createPlugins()
            self.assertEqual(release.master(), dev.name())
            self.assertEqual(release.displayName(), "Set VoidRim version")
            self.assertEqual(release.version(), dev.version())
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
            self.assertEqual(helper.createPlugins()[0].settings(), [])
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

    def onAboutToRun(self, callback):
        return True

    def onFinishedRun(self, callback):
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


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.marker = self.root / "plugins/data/voidrim-dev.txt"
        self.marker.parent.mkdir(parents=True)
        self.marker.touch()
        self.compiler = self.root / helper.COMPILER
        self.compiler.write_bytes(b'\xef\xbb\xbf{\r\n "ModListName": "VoidRim", "Profile":"VoidRim",'
                                  b' "Version": "0.0.1", "ModlistVersion":"0.0.1.0", "Keep":true\r\n}')
        base = self.root / "mods"
        self.configs = base / helper.CONFIGS / "SKSE/Plugins"
        self.configs.mkdir(parents=True)
        self.checker = self.configs / "ModlistUpdateChecker.ini"
        self.checker.write_bytes(b"\xef\xbb\xbf[General]\r\nName = VoidRim\r\nVersion = 0.0.1 ; keep\r\n"
                                 b"[Other]\r\nVersion=unrelated\r\n")
        self.maintenance = self.configs / "ModlistMaintenance.ini"
        self.stock = base / "Utility/SKSE/Plugins" / self.maintenance.name
        self.stock.parent.mkdir(parents=True)
        self.stock.write_bytes(b"[General]\nsModlistName=\nsCurrentVersion=1.0.0\n"
                               b"sLastSaveSafeVersion=1.0.0\n[ConsoleCommands]\n; keep this")
        self.settings = dict(list_name="VoidRim", list_version="0.0.1", version_auto_parsing=False)
        self.host = host = Mock(spec=mobase.IOrganizer)
        host.profileName.return_value = "VoidRim"
        host.isPluginEnabled.return_value = True
        host.pluginSetting.side_effect = lambda plugin, key: self.settings[key]
        host.setPluginSetting.side_effect = lambda plugin, key, value: self.settings.update({key: value})
        host.resolvePath.side_effect = lambda rel: str(self.configs / Path(rel).name
            if (self.configs / Path(rel).name).exists() else self.stock)
        host.onNextRefresh.side_effect = lambda fn: fn()
        host.onUserInterfaceInitialized.return_value = True
        mods = host.modList()
        self.separator = "VoidRim 0.0.1_separator"
        self.priorities = {self.separator: 0, "Utility": 1, helper.CONFIGS: 2}
        mods.priority.side_effect = lambda name: self.priorities.get(name, -1)
        mods.allMods.side_effect = lambda: list(self.priorities)
        def get_mod(name):
            if name in self.priorities:
                mod = Mock(spec=mobase.IModInterface)
                mod.absolutePath.return_value = str(base / name)
                mod.isSeparator.return_value = name.endswith("_separator")
                mod.name.return_value = name
                return mod
        def rename(mod, new):
            self.priorities[new] = self.priorities.pop(mod.name())
            return get_mod(new)
        mods.getMod.side_effect = get_mod
        mods.renameMod.side_effect = rename
        mods.state.return_value = mobase.ModState.ACTIVE
        with patch.object(helper.QCoreApplication, "applicationDirPath", return_value=str(self.root)):
            self.tool = helper.createPlugins()[1]
            self.assertTrue(self.tool.init(host))

    def plan(self, version=None):
        return helper._plan(self.root, self.host, version)

    def test_startup_read_only_then_repair_and_bump(self):
        startup = self.host.onUserInterfaceInitialized.call_args.args[0]
        with patch.object(helper.QMessageBox, "warning") as warning:
            startup(None)
            self.app.processEvents()
            self.assertIn("sCurrentVersion", warning.call_args.args[-1])
            self.assertFalse(self.maintenance.exists())
            self.host.setPluginSetting.assert_not_called()
            stock = self.stock.read_bytes()
            helper._apply(self.root, self.host, self.plan())
            self.assertEqual(self.stock.read_bytes(), stock)
            self.assertEqual(self.maintenance.read_bytes(), stock.replace(
                b"sModlistName=", b"sModlistName=VoidRim").replace(b"sCurrentVersion=1.0.0", b"sCurrentVersion=0.0.1"))
            self.assertEqual(self.plan().changes, [])
            startup(None)
            self.app.processEvents()
            warning.assert_called_once()
        before = self.checker.read_bytes()
        compiler = self.compiler.read_bytes()
        self.settings["list_name"] = "Old"
        helper._apply(self.root, self.host, self.plan("12.10.2"))
        self.assertEqual(self.compiler.read_bytes(), compiler.replace(b"0.0.1", b"12.10.2"))
        self.assertEqual(self.checker.read_bytes(), before.replace(b"0.0.1", b"12.10.2"))
        self.assertIn(b"sCurrentVersion=12.10.2\nsLastSaveSafeVersion=1.0.0", self.maintenance.read_bytes())
        self.assertEqual(self.priorities["VoidRim 12.10.2_separator"], 0)
        self.assertEqual(self.settings, dict(list_name="VoidRim", list_version="12.10.2", version_auto_parsing=False))
        self.assertEqual(self.plan().changes, [])

    def test_prompt_cancel_and_confirm(self):
        buttons = helper.QMessageBox.StandardButton
        with (patch.object(helper.QInputDialog, "getText", side_effect=[
                  ("", False), ("0.1.0", True), ("0.1.0", True)]) as entry,
              patch.object(helper.QMessageBox, "question", side_effect=[buttons.No, buttons.Yes]) as confirm,
              patch.object(helper.QMessageBox, "information") as success,
              patch.object(helper.QMessageBox, "warning") as warning):
            self.tool.display()
            confirm.assert_not_called()
            self.tool.display()
            self.assertFalse(self.maintenance.exists())
            self.assertEqual(entry.call_args.kwargs["text"], "0.0.1")
            self.assertIn("sLastSaveSafeVersion", confirm.call_args.args[2])
            self.tool.display()
            self.app.processEvents()
            warning.assert_not_called()
            success.assert_called_once()
            self.host.refresh.assert_called_once()
            self.assertEqual(self.plan().changes, [])

    def test_block_unsafe_inputs(self):
        for version in ("", "1.2", "0.1.2.3", "v1.2.3", "1.02.3", "1.2.3-beta", "../file"):
            with self.assertRaises(ValueError):
                self.plan(version)
        self.host.profileName.return_value = "Other"
        with self.assertRaisesRegex(ValueError, "profile"):
            self.plan()
        self.host.profileName.return_value = "VoidRim"
        self.settings["version_auto_parsing"] = True
        with self.assertRaisesRegex(ValueError, "version_auto_parsing"):
            self.plan()
        self.settings["version_auto_parsing"] = False
        self.priorities["VoidRim 0.0.9_separator"] = 3
        with self.assertRaisesRegex(ValueError, "separator"):
            self.plan()
        self.priorities.pop("VoidRim 0.0.9_separator")
        self.priorities["Utility"] = 3
        with self.assertRaisesRegex(ValueError, "priority"):
            self.plan()
        self.marker.unlink()
        with self.assertRaisesRegex(ValueError, "Developer"):
            self.plan()
        self.assertFalse(self.maintenance.exists())

    def test_legacy_field_is_optional(self):
        data = json.loads(self.compiler.read_bytes())
        del data["ModlistVersion"]
        self.compiler.write_text(json.dumps(data))
        helper._apply(self.root, self.host, self.plan("0.2.0"))
        self.assertNotIn("ModlistVersion", json.loads(self.compiler.read_bytes()))
        self.assertEqual(self.plan().changes, [])

    def test_stale_preview_and_failed_rename(self):
        preview = self.plan("0.2.0")
        self.checker.write_bytes(self.checker.read_bytes() + b"\n; external change\n")
        with self.assertRaisesRegex(ValueError, "preview"):
            helper._apply(self.root, self.host, preview)
        before = self.checker.read_bytes()
        self.host.modList().renameMod.side_effect = lambda mod, new: None
        with self.assertRaisesRegex(ValueError, "rename"):
            helper._apply(self.root, self.host, self.plan("0.2.0"))
        self.assertEqual(self.checker.read_bytes(), before)
        self.assertFalse(self.maintenance.exists())
        self.assertEqual(self.settings["list_version"], "0.0.1")
        self.assertEqual(self.plan().version, "0.0.1")


class CacheTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.rules = root / helper.CACHE_RULES
        self.rules.parent.mkdir(parents=True)
        self.rules.write_bytes(Path(__file__).with_name("voidrim-cache.txt").read_bytes())
        self.overwrite = root / "overwrite"
        self.cache = root / helper.CACHE_MOD
        self.cache.mkdir()
        rel = Path("textures/water/flowmaps/Tamriel-Flowmap.91.53.43.26.000142146D107970.dds")
        self.source = self.overwrite / rel
        self.target = self.cache / rel
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(b"test dds")
        self.host = Mock()
        self.host.overwritePath.return_value = str(self.overwrite)
        self.mods = self.host.modList()
        self.mods.state.return_value = mobase.ModState.ACTIVE
        self.mods.getMod.return_value.absolutePath.return_value = str(self.cache)
        self.plugin = helper.DeveloperHelper()
        self.plugin._organizer = self.host
        app = patch.object(helper.QCoreApplication, "applicationDirPath", return_value=str(root))
        app.start()
        self.addCleanup(app.stop)

    def run_game(self):
        self.assertTrue(self.plugin._starting("mods/Script Extender/root/skse64_loader.exe"))
        self.assertTrue(self.plugin._starting("root/SKSE64_loader.exe", "", ""))
        self.plugin._finished("", 0)

    def test_root_builder_and_blank_finish(self):
        self.run_game()
        self.assertEqual(self.target.read_bytes(), b"test dds")
        self.assertFalse(self.source.exists())
        self.assertEqual(list(self.overwrite.iterdir()), [])
        self.host.refresh.assert_called_once()

    def test_other_files_and_tools(self):
        others = [self.source.with_name(name) for name in (
            "Tamriel-Flowmap.91.53.43.26.invalid.dds", "other.dds", self.source.name + ".tmp"
        )] + [self.overwrite / self.source.name]
        for f in others:
            f.touch()
        self.plugin._starting("vrgit.exe")
        self.plugin._finished("", 0)
        self.plugin._starting("SkyrimSE.exe")
        self.plugin._finished("", 1)
        self.assertTrue(self.source.exists())
        self.run_game()
        self.assertTrue(self.target.exists())
        self.assertTrue(all(f.exists() for f in others))

    def test_collision(self):
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(b"keep")
        self.run_game()
        self.assertEqual(self.target.read_bytes(), b"keep")
        self.assertTrue(self.source.exists())
        self.host.refresh.assert_not_called()

    def test_missing_or_disabled(self):
        self.mods.state.return_value = 0
        self.run_game()
        self.mods.state.return_value = mobase.ModState.ACTIVE
        self.rules.unlink()
        self.run_game()
        self.assertTrue(self.source.exists())
        self.host.refresh.assert_not_called()

    def test_bad_rule_does_not_partially_apply(self):
        original = self.rules.read_text()
        for invalid in ("../escape | .*", "C:/outside | .*", "textures | [",
                        "** | .*", "a/**/../b | .*", "a/foo* | .*", "a/**/** | .*"):
            self.rules.write_text(original + "\n" + invalid)
            self.run_game()
            self.assertTrue(self.source.exists())

    def test_cache_directory_depth_and_settings(self):
        cs = "SKSE/Plugins/CommunityShaders/"
        collect = [
            "CellOffsets/_Requiem + USSEP.esp/Tamriel_0000003C.fco",
            "ShaderCache/Info.ini", "ShaderCache/Manifest.json", "ShaderCache/root.VSO",
            "ShaderCache/ContentStore/4b/test.bin", "ShaderCache/Particles/Core/test.cso",
            "ShaderCache/Weather/test.pso", cs + "UnifiedWaterCache/Tamriel_cache.wc",
            cs + "UWFlowmap.json", cs + "UWLoadOrder.hash", cs + "SettingsDefault.json",
            cs + "SettingsUser.json", cs + "OpenShadersPresetState.json",
            "SKSE/Plugins/CommunityShaders_ImGui.ini",
        ]
        keep = [
            "CellOffsets/root.fco", "CellOffsets/mod.esp/sub/test.fco",
            "ShaderCache/sub/Info.ini", "ShaderCache/other.json", "Other/file.bin",
            cs + "SettingsUser.json.bak", cs + "OtherPresetState.json",
            cs + "UnifiedWaterCache/other.wc", "SKSE/Plugins/Other_ImGui.ini",
        ]
        for rel in collect + keep:
            file = self.overwrite / rel
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(rel)
        self.run_game()
        for rel in collect:
            self.assertEqual((self.cache / rel).read_text(), rel)
            self.assertFalse((self.overwrite / rel).exists())
        for rel in keep:
            self.assertEqual((self.overwrite / rel).read_text(), rel)
            self.assertFalse((self.cache / rel).exists())
        self.host.refresh.assert_called_once()

    def test_recursive_wildcard_with_literal_suffix_skips_junctions(self):
        self.rules.write_text("ShaderCache/**/Core | .+[.]bin")
        real = self.overwrite / "ShaderCache/sub/Core/test.bin"
        real.parent.mkdir(parents=True)
        real.touch()
        with patch.object(Path, "is_junction", lambda p: p.name == "sub"):
            self.run_game()
        self.assertTrue(real.exists())
        self.run_game()
        self.assertTrue((self.cache / "ShaderCache/sub/Core/test.bin").exists())


if __name__ == "__main__":
    unittest.main()
