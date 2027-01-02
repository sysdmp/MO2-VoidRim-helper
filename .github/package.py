"""Build the two release assets after the tag version check."""
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

tag = os.environ["GITHUB_REF_NAME"]
version = tag.removeprefix("v")
repo = os.environ["GITHUB_REPOSITORY"]
archive = Path("dist") / f"MO2-VoidRim-helper-{version}.zip"
archive.parent.mkdir(exist_ok=True)
members = {
    "plugins/voidrim_helper.py": Path("voidrim_helper.py").read_bytes(),
    "plugins/data/voidrim-cache.example.txt": Path("voidrim-cache.txt").read_bytes(),
}

# Keep the same ZIP hash on rebuilds of the same source.
with ZipFile(archive, "w") as package:
    for name, data in members.items():
        package.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
with ZipFile(archive) as package:
    if package.namelist() != list(members) or any(
        package.read(name) != data for name, data in members.items()
    ):
        raise SystemExit("Unexpected plugin archive contents")

archive.with_suffix(".zip.meta").write_text(
    f"""[General]
directURL=https://github.com/{repo}/releases/download/{tag}/{archive.name}
version={version}
modName=VoidRim helper
removed=false
installed=false
uninstalled=false
""",
    encoding="utf-8",
    newline="\n",
)
