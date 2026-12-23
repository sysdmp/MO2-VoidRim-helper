import mobase
from PyQt6.QtCore import QCoreApplication, QEvent, QObject
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

NAME = "Voidrim helper"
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


class _LockFilter(QObject):
    def __init__(self, organizer):
        super().__init__()
        self.organizer = organizer

    def eventFilter(self, obj, event):
        if (
            event.type() == QEvent.Type.Show
            and isinstance(obj, QPushButton)
            and _is_unlock(obj)
            and self.organizer.isPluginEnabled(NAME)
            and self.organizer.pluginSetting(NAME, HIDE_UNLOCK)
        ):
            obj.hide()
        return False


class VoidrimHelper(mobase.IPlugin):
    def init(self, organizer):
        self._filter = _LockFilter(organizer)
        QApplication.instance().installEventFilter(self._filter)
        return True

    def name(self):
        return NAME

    def author(self):
        return "sysdmp"

    def description(self):
        return "Customize Mod Organizer for VoidRim."

    def version(self):
        return mobase.VersionInfo(0, 1, 0)

    def enabledByDefault(self):
        return True

    def settings(self):
        return [
            mobase.PluginSetting(
                HIDE_UNLOCK, "Hide Unlock while MO2 is waiting for an application.", True
            )
        ]


def createPlugin():
    return VoidrimHelper()
