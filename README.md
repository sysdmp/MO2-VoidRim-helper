# Voidrim helper

A small Python plugin for Mod Organizer 2.5.2.

Copy only `voidrim_helper.py` into MO2's `plugins` directory and restart MO2.
By default, Unlock and Sort are hidden and automatic version correction is
always on. To expose all three toggles and the manual Tools command, create
an empty `plugins/data/voidrim-dev.txt` and restart MO2.

## Hide Unlock

To restore Unlock
on the next launch of a tool, turn off `hide_unlock_button` under **Settings → Plugins
→ Voidrim helper**.

While MO2 waits for a process, the helper hides the manual Unlock button.
MO2 still unlocks normally when the process finishes. If a process hangs,
you may need to close it outside MO2. Exit Now and Cancel are unchanged.

## Hide Sort

`hide_sort_button` hides the Plugins tab's Sort button whenever MO2 shows
it, including when Bethesda Plugin Manager replaces the panel. It leaves
LOOT warnings and other sorting controls alone. To restore the button,
turn this option off and restart MO2. If BPM is installed, its own
`enable_sort_button` must also be on.

MO2 [builds the lock panel dynamically](https://github.com/ModOrganizer2/modorganizer/blob/v2.5.2/src/uilocker.cpp#L220-L353).
The helper checks the translated button caption and surrounding layout when
Qt shows a button. Recheck both after upgrading MO2.

## Fix installed versions

Based on the behavior of Souvik Hazra's MO2 Version Fixer 1.0.1.
With `fix_version_on_install` enabled, the helper checks the installed version
after each install. If it differs from MO2's newest reported version, the
helper reads `[General]` → `version` in the archive's `.meta` file. This can
replace an incorrect FOMOD version with the version of the downloaded file,
even when that file is older. Missing or empty metadata and equivalent versions
are skipped. The archive and download metadata stay unchanged.

**Tools → Voidrim helper - Fix installed versions** runs the same check across
existing mods, including disabled mods. It asks before writing changes and
remains available when automatic correction is off. It can replace manually
edited versions. Running the original Version Fixer alongside this helper
would duplicate the install callback.

## Tests

Run `python -B -m unittest test_helper` in a matching Python 3.12 environment
with MO2's PyQt6 and mobase bindings, DLLs and Qt platform plugin on their
respective search paths. Tests use offscreen widgets and a stand-in organizer.
For a live check, launch a tool, confirm Unlock stays hidden and close the
tool to confirm MO2 unlocks. Repeat with the setting off.
