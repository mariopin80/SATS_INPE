"""Entry point for the portable Windows distribution."""

import ctypes
import os
import sys
import traceback
from pathlib import Path


def start():
    root = Path(__file__).resolve().parent
    bindings = root / "runtime" / "site-packages"
    qt = bindings / "PySide6"
    os.environ["QT_PLUGIN_PATH"] = str(qt / "plugins")
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(qt / "plugins" / "platforms")
    # Keep those directories registered for the lifetime of Qt and its plugins.
    with os.add_dll_directory(str(qt)), os.add_dll_directory(str(bindings / "shiboken6")):
        from sats_testbed.app import main
        return main()


if __name__ == "__main__":
    try:
        sys.exit(start())
    except Exception:
        data = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "SATS Testbed"
        try:
            data.mkdir(parents=True, exist_ok=True)
            (data / "erro-desktop.txt").write_text(traceback.format_exc(), encoding="utf-8")
        except OSError:
            pass
        ctypes.windll.user32.MessageBoxW(
            None, traceback.format_exc().splitlines()[-1], "SATS Testbed", 0x10)
        sys.exit(1)
