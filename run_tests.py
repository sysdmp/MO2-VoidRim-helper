"""Run the offscreen test suite against a local MO2 2.5.2 installation."""
import os
from pathlib import Path
import sys
import unittest
from contextlib import ExitStack


def main():
    root = Path(sys.argv[1]).resolve(strict=True)
    plugin = root / "plugins" / "plugin_python"
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(root / "platforms")
    sys.path.insert(0, str(plugin / "libs"))
    with ExitStack() as stack:
        for folder in (root / "dlls", root, plugin / "dlls"):
            stack.enter_context(os.add_dll_directory(str(folder)))

        import test_helper
        import voidrim_helper

        ref = os.environ.get("GITHUB_REF", "")
        if ref.startswith("refs/tags/"):
            version = voidrim_helper.createPlugins()[0].version().canonicalString()
            expected = "refs/tags/v" + version.removesuffix(".0")
            if ref != expected:
                raise SystemExit(f"Expected {expected}, got {ref}")
        unittest.main(module=test_helper, argv=[sys.argv[0]], verbosity=2)


if __name__ == "__main__":
    main()
