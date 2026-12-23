from pathlib import Path

import mobase
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtCore import QCoreApplication, QEvent, QObject, QSettings
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

FIX_VERSION = "fix_version_on_install"
NAME = "VoidRim helper"
HIDE_SORT = "hide_sort_button"
HIDE_UNLOCK = "hide_unlock_button"


def _is_unlock(button):
    # MO2 2.5.2 UILockerInterface creates unnamed widgets. Both the overlay
    # and standalone dialog use a message, process label and button row.
    if button.text() != QCoreApplication.translate("QObject", "Unlock"):
        return False
    row = button.parentWidget()
    if row is None or not isinstance(row.layout(), QHBoxLayout):
        return False
    frame = row.parentWidget()
    if not isinstance(frame, QFrame):
        return False
    layout = frame.layout()
    return (
        isinstance(layout, QVBoxLayout)
        and layout.count() == 3
        and isinstance(layout.itemAt(0).widget(), QLabel)
        and isinstance(layout.itemAt(1).widget(), QLabel)
        and layout.itemAt(2).widget() is row
    )


class _ButtonFilter(QObject):
    def __init__(self, enabled):
        super().__init__()
        self.enabled = enabled

    def eventFilter(self, obj, event):
        if event.type() != QEvent.Type.Show or not isinstance(obj, QPushButton):
            return False

        # Stock MO2 and BPM both name the Plugins panel button sortButton.
        if obj.objectName() == "sortButton" and obj.window().objectName() == "MainWindow":
            setting = HIDE_SORT
        elif _is_unlock(obj):
            setting = HIDE_UNLOCK
        else:
            return False

        if self.enabled(setting):
            obj.hide()
        return False


def _download_version(downloads, mod):
    archive = mod.installationFile()
    if not archive:
        return None
    current = mod.version().canonicalString()
    if current == mod.newestVersion().canonicalString():
        return None

    path = Path(downloads) / (archive + ".meta")
    if not path.is_file():
        return None
    # Qt exposes [General] keys at the root of an INI file.
    meta = QSettings(str(path), QSettings.Format.IniFormat)
    meta.setFallbacksEnabled(False)
    value = meta.value("version")
    if meta.status() != QSettings.Status.NoError or not isinstance(value, str):
        return None
    version = mobase.VersionInfo(value.strip())
    if version.isValid() and version.canonicalString() != current:
        return version
    return None


class _Helper:
    def name(self):
        return NAME

    def author(self):
        return "sysdmp"

    def description(self):
        return "Customize Mod Organizer for VoidRim."

    def version(self):
        return mobase.VersionInfo(0, 4, 1)

    def enabledByDefault(self):
        return True

    def _enabled(self, key):
        return self._organizer.isPluginEnabled(NAME)

    def init(self, organizer):
        self._organizer = organizer
        if not organizer.modList().onModInstalled(self._installed):
            return False
        self._filter = _ButtonFilter(self._enabled)
        QApplication.instance().installEventFilter(self._filter)
        return True

    def _installed(self, mod):
        host = self._organizer
        if self._enabled(FIX_VERSION):
            version = _download_version(host.downloadsPath(), mod)
            if version is not None:
                mod.setVersion(version)


class VoidRimHelper(_Helper, mobase.IPlugin):
    def settings(self):
        return []


class DeveloperHelper(_Helper, mobase.IPluginTool):
    def _enabled(self, key):
        return super()._enabled(key) and self._organizer.pluginSetting(NAME, key)

    def localizedName(self):
        # MO2 otherwise uses the Tools command as the settings page title.
        return NAME

    def displayName(self):
        return f"{NAME} - Fix installed versions"

    def tooltip(self):
        return "Review the number of installed versions that differ from download metadata."

    def icon(self):
        return QIcon()

    def display(self):
        mods = self._organizer.modList()
        downloads = self._organizer.downloadsPath()
        changes = []
        for name in mods.allMods():
            mod = mods.getMod(name)
            if mod is not None:
                version = _download_version(downloads, mod)
                if version is not None:
                    changes.append((mod, version))

        parent = self._parentWidget()
        if not changes:
            QMessageBox.information(parent, NAME, "No eligible versions to change.")
            return
        yes = QMessageBox.StandardButton.Yes
        no = QMessageBox.StandardButton.No
        prompt = f"Replace versions for {len(changes)} installed mods with download versions?"
        if QMessageBox.question(parent, NAME, prompt, yes | no, no) == yes:
            for mod, version in changes:
                mod.setVersion(version)

    def settings(self):
        return [
            mobase.PluginSetting(
                HIDE_UNLOCK, "Hide Unlock while MO2 is waiting for an application.", True
            ),
            mobase.PluginSetting(
                HIDE_SORT, "Hide the Sort button in the Plugins tab.", True
            ),
            mobase.PluginSetting(
                FIX_VERSION, "Use the download metadata version on installation.", True
            ),
        ]


def createPlugin():
    # MO2 registers Tools commands by interface, so choose the interface at load time.
    root = Path(QCoreApplication.applicationDirPath())
    if (root / "plugins" / "data" / "voidrim-dev.txt").is_file():
        return DeveloperHelper()
    return VoidRimHelper()
