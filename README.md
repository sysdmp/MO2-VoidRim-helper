# VoidRim helper

A small Python plugin for Mod Organizer 2.5.2.

Extract the [release ZIP](https://github.com/sysdmp/MO2-VoidRim-helper/releases/latest) into the MO2 directory and
restart MO2. The ZIP includes the helper and an optional cache rules example. For MO2
download tracking, place the matching `.zip.meta` beside the ZIP in downloads.

By default, Unlock and Sort are hidden and automatic version correction is
always on. To expose all three toggles and both Tools commands, create
an empty `plugins/data/voidrim-dev.txt` and restart MO2.

## Collect generated caches

Enable a mod named `VoidRim - Cache`. For first-time setup, copy the
[example](voidrim-cache.txt) from `plugins/data/voidrim-cache.example.txt`
to `plugins/data/voidrim-cache.txt`. Upgrades leave your rules intact.
The example includes Open Shaders user preferences. Clearing the cache
mod also clears those preferences unless you omit those rules. Both
developer and regular installations read it after a successful SKSE or
Skyrim SE run. Remove the file or disable the mod to stop collection.

Each UTF-8 line gives a Data-relative folder pattern, a pipe and a
case-insensitive Python regular expression matching the entire filename.
Start with a literal folder and separate names with forward slashes.
Use a whole segment `*` for one directory or `**` for zero or more
levels (at most one recursive segment per rule). For example,
`CellOffsets/* | .+\.fco` matches files directly in each plugin folder.
Blank lines and lines starting
with `#` are ignored. Only list generated files. Matches include files
already in Overwrite before launch. The helper preserves relative paths,
skips linked directories and leaves collisions in Overwrite. Keep both
locations on the same volume. Review MO2's log for skipped moves.

## Hide Unlock

To restore Unlock on the next launch of a tool, turn off `hide_unlock_button` under **Settings → Plugins
→ VoidRim helper**.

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

**Tools → VoidRim helper - Fix installed versions** runs the same check across
existing mods, including disabled mods. It asks before writing changes and
remains available when automatic correction is off. It can replace manually
edited versions. Running the original Version Fixer alongside this helper
would duplicate the install callback.

## Set VoidRim version

In developer mode, startup reports differences against the active profile's
release in `VoidRim.compiler_settings` without writing changes. Close
Wabbajack and choose **Tools → Tool Plugins → Set VoidRim version**. Enter
a three-part version or keep the current one to repair differences.

Review the preview and confirm to update the compiler settings, version
separator, Load Order Library uploader and both modlist INIs in
**VoidRim - Configs**. Leave the uploader's `version_auto_parsing` off.
The helper preserves `sLastSaveSafeVersion`. Upload and compile separately.

## Tests

Run `uv run --no-project --isolated --python 3.12 python -B run_tests.py "C:\path\to\MO2"`
on Windows with MO2 2.5.2. Tests use offscreen widgets and a stand-in organizer.
For a live check, launch a tool, confirm Unlock stays hidden and close the
tool to confirm MO2 unlocks. Repeat with the setting off.
