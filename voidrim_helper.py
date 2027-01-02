import json
import re
from contextlib import ExitStack
from pathlib import Path
from typing import NamedTuple

import mobase
from PyQt6.QtCore import qInfo, qWarning
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QInputDialog, QMessageBox
from PyQt6.QtCore import QCoreApplication, QEvent, QIODevice, QObject, QSaveFile, QSettings, QTimer
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

FIX_VERSION = "fix_version_on_install"
NAME = "VoidRim helper"
HELPER_VERSION = (0, 6, 0)
HIDE_SORT = "hide_sort_button"
HIDE_UNLOCK = "hide_unlock_button"
CACHE_MOD = "VoidRim - Cache"
CACHE_RULES = "plugins/data/voidrim-cache.txt"
GAME_EXECUTABLES = ("skse64_loader.exe", "skyrimse.exe")


def _cache_rules(path):
    """A Data directory pattern and a case-insensitive filename regex per line."""
    rules = {}
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        directory, sep, pattern = line.partition("|")
        parts = directory.strip().split("/")
        if (not sep or not pattern.strip() or parts[0] in ("*", "**") or
                parts.count("**") > 1 or
                any(not re.fullmatch(r"[\w .-]+", p) or p != p.strip() or
                    p.endswith(".") or Path(p).is_reserved()
                    for p in parts if p not in ("*", "**"))):
            raise ValueError(f"Invalid cache rule on line {number}")
        rules.setdefault(tuple(parts), []).append(re.compile(pattern.strip(), re.I))
    return rules


def _plain_dir(path):
    return path.is_dir() and not path.is_symlink() and not path.is_junction()


def _source_dirs(root, parts):
    """Expand wildcard segments without crossing links or junctions."""
    if not parts:
        yield root
        return
    first, *rest = parts
    if first not in ("*", "**"):
        child = root / first
        if _plain_dir(child):
            yield from _source_dirs(child, rest)
        return
    if first == "**":
        yield from _source_dirs(root, rest)
    try:
        for child in root.iterdir():
            if _plain_dir(child):
                yield from _source_dirs(child, parts if first == "**" else rest)
    except OSError as error:
        qWarning(f"{NAME}: cannot scan {root}: {error}")


def _cache_dir(root, parts):
    for part in parts:
        root /= part
        root.mkdir(exist_ok=True)
        if not _plain_dir(root):
            return None
    return root


def _collect_cache(overwrite, cache, rules):
    moved = 0
    if not _plain_dir(overwrite) or not _plain_dir(cache):
        return 0
    # Expand before moving anything. Several rules can select the same folder.
    folders = {}
    for parts, patterns in rules.items():
        for folder in _source_dirs(overwrite, parts):
            folders.setdefault(folder, []).extend(patterns)
    for source, patterns in folders.items():
        parts = source.relative_to(overwrite).parts
        before = moved
        try:
            for file in list(source.iterdir()):
                if not any(p.fullmatch(file.name) for p in patterns):
                    continue
                if file.is_symlink() or not file.is_file():
                    continue
                target = _cache_dir(cache, parts)
                if target is None:
                    raise OSError(f"Unsafe cache directory: {cache.joinpath(*parts)}")
                dest = target / file.name
                try:
                    # Windows rename fails on an existing target or another volume.
                    if dest.exists() or dest.is_symlink():
                        raise FileExistsError(str(dest))
                    file.rename(dest)
                    moved += 1
                except OSError as error:
                    qWarning(f"{NAME}: left {file} in Overwrite: {error}")
        except OSError as error:
            qWarning(f"{NAME}: cannot collect {source}: {error}")
        if moved > before:
            while source != overwrite:
                try:
                    source.rmdir()  # Only empty directories on the matched path.
                except OSError:
                    break
                source = source.parent
    return moved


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
        return mobase.VersionInfo(*HELPER_VERSION)

    def enabledByDefault(self):
        return True

    def _enabled(self, key):
        return self._organizer.isPluginEnabled(NAME)

    def init(self, organizer):
        self._organizer = organizer
        if not organizer.modList().onModInstalled(self._installed):
            return False
        self._game_running = False
        if not organizer.onAboutToRun(self._starting) or not organizer.onFinishedRun(self._finished):
            return False
        self._filter = _ButtonFilter(self._enabled)
        QApplication.instance().installEventFilter(self._filter)
        return True

    def _starting(self, application, *_args):
        # Root Builder may report SKSE twice and MO2 may finish with no name.
        self._game_running = Path(application).name.casefold() in GAME_EXECUTABLES
        return True

    def _finished(self, application, exit_code):
        game, self._game_running = self._game_running, False
        host = self._organizer
        if not game or exit_code or not host.isPluginEnabled(NAME):
            return
        if application and Path(application).name.casefold() not in GAME_EXECUTABLES:
            return
        config = Path(QCoreApplication.applicationDirPath()) / CACHE_RULES
        try:
            mods = host.modList()
            mod = mods.getMod(CACHE_MOD)
            if not config.is_file() or not mod or not (mods.state(CACHE_MOD) & mobase.ModState.ACTIVE):
                return
            moved = _collect_cache(Path(host.overwritePath()), Path(mod.absolutePath()), _cache_rules(config))
            if moved:
                qInfo(f"{NAME}: moved {moved} file(s) from Overwrite to {CACHE_MOD}")
                host.refresh()
        except (OSError, ValueError, re.error) as error:
            qWarning(f"{NAME}: cache collection skipped: {error}")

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


CONFIGS = "VoidRim - Configs"
UPLOADER = "Load Order Library Upload"
SET_VERSION = "Set VoidRim version"
COMPILER = "VoidRim.compiler_settings"


def _developer(root):
    return (root / "plugins/data/voidrim-dev.txt").is_file()


def _version(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", value):
        raise ValueError("Use a three-part version such as 0.1.0.")
    if any(int(part) > 2147483647 for part in value.split(".")):
        raise ValueError("Version component too large for Wabbajack.")
    return value


def _compiler(root, host):
    if not _developer(root):
        raise ValueError("Developer mode is off.")
    data = (root / COMPILER).read_bytes()
    settings = json.loads(data)
    if not isinstance(settings, dict) or settings.get("ModListName") != "VoidRim":
        raise ValueError(f"Expected ModListName VoidRim in {COMPILER}.")
    if settings.get("Profile") != host.profileName():
        raise ValueError(f"Switch to the profile selected in {COMPILER}.")
    version = settings.get("Version")
    if isinstance(version, str) and version.count(".") == 3 and version.endswith(".0"):
        version = version[:-2]
    return data, settings, _version(version)


class _Plan(NamedTuple):
    version: str
    separator: str
    priority: int
    settings: dict
    files: dict
    changes: list
    advisory: str


def _edit_ini(source, fields, changes):
    # Preserve comments, spacing, BOM, line endings and all unrelated settings.
    original = source.read_bytes()
    lines = original.splitlines(keepends=True)
    general = False
    seen = set()
    floor = ""
    for i, line in enumerate(lines):
        stripped = line.removeprefix(b"\xef\xbb\xbf").strip()
        if stripped.startswith(b"["):
            general = stripped.lower().startswith(b"[general]")
            continue
        if not general:
            continue
        key, eq, rest = line.partition(b"=")
        name = key.strip().decode("ascii", "replace")
        if not eq:
            continue
        if name == "sLastSaveSafeVersion":
            floor = rest.partition(b";")[0].strip().decode("ascii", "replace")
        if name not in fields:
            continue
        if name in seen:
            raise ValueError(f"Duplicate {name} in {source.name}.")
        seen.add(name)
        value = rest.partition(b";")[0].strip()
        if value != fields[name].encode():
            old = value.decode("utf-8", "replace") or "(blank)"
            changes.append(f"{source.stem} / {name}   {old} → {fields[name]}")
            start = len(key) + 1 + len(rest) - len(rest.lstrip(b" \t"))
            lines[i] = line[:start] + fields[name].encode() + line[start + len(value):]
    if seen != fields.keys():
        raise ValueError(f"Missing {', '.join(fields.keys() - seen)} in {source.name} [General].")
    return original, b"".join(lines), floor


def _plan(root, host, requested=None):
    raw, config, current = _compiler(root, host)
    version = current if requested is None else _version(requested)
    name = config["ModListName"]
    changes, settings, files = [], {}, {}
    # Wabbajack compiles Version. Keep the obsolete mirror aligned if present.
    updated = raw
    for key, target in (("Version", version), ("ModlistVersion", version + ".0")):
        if key not in config:
            continue
        pattern = rb'("' + key.encode() + rb'"\s*:\s*)"[^"]*"'
        if len(re.findall(pattern, raw)) != 1:
            raise ValueError(f"Expected one string field {key} in {COMPILER}.")
        if config[key] != target:
            changes.append(f"Wabbajack / {key}   {config[key]} → {target}")
            updated = re.sub(pattern, lambda m: m[1] + b'"' + target.encode() + b'"', updated)
    if updated != raw:
        files[root / COMPILER] = (raw, updated)

    mods = host.modList()
    separators = [n for n in mods.allMods() if re.fullmatch(r"VoidRim [0-9][0-9.]*_separator", n)
                  and mods.getMod(n).isSeparator()]
    if len(separators) != 1:
        raise ValueError(f"Expected one VoidRim version separator. Found {len(separators)}.")
    old = separators[0]
    priority = mods.priority(old)
    new = f"{name} {version}_separator"
    if old != new:
        if mods.getMod(new) is not None:
            raise ValueError(f"Mod name already taken by {new}.")
        changes.append(f"Separator   {old.removesuffix('_separator')} → {name} {version}")

    if not host.isPluginEnabled(UPLOADER):
        raise ValueError(f"Enable {UPLOADER} before syncing.")
    if host.pluginSetting(UPLOADER, "version_auto_parsing"):
        raise ValueError(f"Turn off version_auto_parsing in {UPLOADER} before syncing.")
    for key, wanted in (("list_name", name), ("list_version", version)):
        value = host.pluginSetting(UPLOADER, key)
        if not isinstance(value, str):
            raise ValueError(f"Cannot read {UPLOADER} / {key}.")
        if value != wanted:
            changes.append(f"Load Order Library / {key}   {value} → {wanted}")
            settings[key] = (value, wanted)

    if not mods.getMod(CONFIGS) or not (mods.state(CONFIGS) & mobase.ModState.ACTIVE):
        raise ValueError(f"Enable {CONFIGS} before syncing.")
    base = Path(mods.getMod(CONFIGS).absolutePath())
    advisory = ""
    for stem, fields in (
        ("ModlistUpdateChecker", {"Name": name, "Version": version}),
        ("ModlistMaintenance", {"sModlistName": name, "sCurrentVersion": version}),
    ):
        relative = f"SKSE/Plugins/{stem}.ini"
        source = Path(host.resolvePath(relative))
        target = base / relative
        if not source.is_file():
            raise ValueError(f"No active {relative}. Refresh MO2 and check your profile.")
        if source != target:
            origin = source.parents[2].name
            if (target.exists() or source.parents[2].parent != base.parent
                    or not 0 <= mods.priority(origin) < mods.priority(CONFIGS)):
                raise ValueError(f"{source} overrides {CONFIGS}. Check mod priority and refresh MO2.")
        before, after, floor = _edit_ini(source, fields, changes)
        if before != after:
            files[target] = (before if source == target else None, after)
            if source != target:
                changes.append(f"Create {stem}.ini in {CONFIGS}")
        if floor and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", floor):
            if tuple(map(int, floor.split("."))) > tuple(map(int, version.split("."))):
                advisory = f"Review sLastSaveSafeVersion ({floor}). It exceeds {version} and will stay unchanged."
    return _Plan(version, old, priority, settings, files, changes, advisory)


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    out = QSaveFile(str(path))
    if (not out.open(QIODevice.OpenModeFlag.WriteOnly) or
            out.write(data) != len(data) or not out.commit()):
        raise OSError(f"Could not save {path}. {out.errorString()}")


def _apply(root, host, plan):
    if _plan(root, host, plan.version) != plan:
        raise ValueError("Settings changed during preview. Reopen the tool and review again.")
    # Use atomic file replacement and unwind earlier writes if a later MO2
    # operation fails. Renaming through MO2 updates references in all profiles.
    with ExitStack() as undo:
        for path, (before, after) in plan.files.items():
            _write(path, after)
            if before is None:
                undo.callback(path.unlink)
            else:
                undo.callback(_write, path, before)
        for key, (before, after) in plan.settings.items():
            undo.callback(host.setPluginSetting, UPLOADER, key, before)
            host.setPluginSetting(UPLOADER, key, after)
            if host.pluginSetting(UPLOADER, key) != after:
                raise ValueError(f"MO2 did not save {key}.")
        mods = host.modList()
        new = f"VoidRim {plan.version}_separator"
        if new != plan.separator:
            if not mods.renameMod(mods.getMod(plan.separator), new):
                raise ValueError("MO2 could not rename the version separator.")
            undo.callback(mods.renameMod, mods.getMod(new), plan.separator)
            if mods.priority(new) != plan.priority:
                raise ValueError("MO2 changed separator priority.")
        undo.pop_all()


class ReleaseTool(mobase.IPluginTool):
    def name(self):
        return SET_VERSION

    def master(self):
        return NAME

    def author(self):
        return "sysdmp"

    def version(self):
        return mobase.VersionInfo(*HELPER_VERSION)

    def enabledByDefault(self):
        return True

    def settings(self):
        return []

    def displayName(self):
        return SET_VERSION

    def icon(self):
        return QIcon()

    def description(self):
        return "Preview and synchronize the VoidRim release version."

    tooltip = description

    def init(self, organizer):
        self.host = organizer
        self.root = Path(QCoreApplication.applicationDirPath())
        return organizer.onUserInterfaceInitialized(self._startup)

    def _startup(self, window):
        if self.host.isPluginEnabled(NAME) and _developer(self.root):
            self.host.onNextRefresh(lambda: QTimer.singleShot(0, lambda: self._check(window)))

    def _check(self, parent, expected=None):
        if not self.host.isPluginEnabled(NAME) or not _developer(self.root):
            return
        try:
            plan = _plan(self.root, self.host)
            if expected and (expected.version, expected.priority) != (plan.version, plan.priority):
                raise ValueError("Check the compiler version and separator priority after refresh.")
            if plan.changes:
                message = "\n".join(plan.changes)
                if plan.advisory:
                    message += "\n\n" + plan.advisory
                QMessageBox.warning(parent, SET_VERSION, message + "\n\nRun Set VoidRim version to review.")
            elif expected:
                QMessageBox.information(parent, SET_VERSION, f"VoidRim {plan.version} verified.\n{plan.advisory}".strip())
        except Exception as error:
            QMessageBox.warning(parent, SET_VERSION, str(error))

    def display(self):
        parent = self._parentWidget()
        try:
            current = _compiler(self.root, self.host)[2]
            text, ok = QInputDialog.getText(parent, SET_VERSION,
                "Release version (major.minor.patch)\nKeep the current version to repair differences.", text=current)
            if not ok:
                return
            plan = _plan(self.root, self.host, text.strip())
            if not plan.changes:
                QMessageBox.information(parent, SET_VERSION, f"Already in sync.\n{plan.advisory}".strip())
                return
            prompt = "\n".join(plan.changes)
            if plan.advisory:
                prompt += "\n\n" + plan.advisory
            prompt += "\n\nClose Wabbajack before continuing. Apply these local changes?"
            buttons = QMessageBox.StandardButton
            if QMessageBox.question(parent, SET_VERSION, prompt, buttons.Yes | buttons.No, buttons.No) != buttons.Yes:
                return
            _apply(self.root, self.host, plan)
            self.host.refresh()
            self.host.onNextRefresh(lambda: QTimer.singleShot(0, lambda: self._check(parent, plan)))
        except Exception as error:
            QMessageBox.warning(parent, SET_VERSION, str(error))


def createPlugins():
    if _developer(Path(QCoreApplication.applicationDirPath())):
        return [DeveloperHelper(), ReleaseTool()]
    return [VoidRimHelper()]
