"""Assemble the portable Windows x64 app from official upstream wheels."""

import argparse
import hashlib
import runpy
import shutil
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = runpy.run_path(str(ROOT / "sats_testbed" / "__init__.py"))["VERSION"]
PYTHON_VERSION = "3.13.12"
QT_VERSION = "6.8.3"


def extract_members(archive, root, selected):
    with zipfile.ZipFile(archive) as package:
        for member in package.infolist():
            if not member.is_dir() and selected(member.filename):
                package.extract(member, root)


def install_qt(wheel, target):
    modules = {
        "QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd",
        "Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "pyside6.abi3.dll",
        "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_codecvt_ids.dll",
        "vcruntime140.dll", "vcruntime140_1.dll", "concrt140.dll", "opengl32sw.dll",
        "plugins/platforms/qwindows.dll", "translations/qtbase_pt_BR.qm",
    }

    def included(name):
        prefix, _, path = name.partition("/")
        return prefix.startswith("PySide6_Essentials-") or (
            prefix == "PySide6" and (path in modules or path.endswith(".py") and path.count("/") == 0)
        )
    extract_members(wheel, target, included)


def build(launcher, wheels, sources, build_dir, destination):
    root = build_dir / f"SATS_Testbed_v{VERSION}"
    runtime = root / "runtime"
    bindings = runtime / "site-packages"
    runtime.mkdir(parents=True)
    python = wheels / f"python-{PYTHON_VERSION}-embed-amd64.zip"
    extract_members(python, runtime, lambda _: True)
    marker = runtime / "python313._pth"
    marker.write_text("python313.zip\n.\nsite-packages\n..\n", encoding="ascii")
    install_qt(next(wheels.glob(f"PySide6_Essentials-{QT_VERSION}-*-win_amd64.whl")), bindings)
    extract_members(next(wheels.glob(f"shiboken6-{QT_VERSION}-*-win_amd64.whl")), bindings, lambda _: True)
    extract_members(next(wheels.glob("pyserial-3.5-*.whl")), bindings, lambda _: True)
    (runtime / "qt.conf").write_text(
        "[Paths]\nPrefix = site-packages/PySide6\nPlugins = plugins\nTranslations = translations\n",
        encoding="ascii",
    )

    shutil.copyfile(launcher, root / "SATS_Testbed.exe")
    shutil.copyfile(ROOT / "packaging/sats_start.pyw", root / "sats_start.pyw")
    shutil.copytree(ROOT / "sats_testbed", root / "sats_testbed", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "demo", root / "demo")
    shutil.copyfile(ROOT / "README.md", root / "LEIA-ME.md")
    shutil.copyfile(ROOT / "packaging/LEIA-ME.txt", root / "LEIA-ME.txt")
    shutil.copyfile(ROOT / "packaging/AVISOS.txt", root / "LICENCAS-E-FONTES.txt")

    notices = root / "licencas"
    notices.mkdir()
    shutil.copyfile(runtime / "LICENSE.txt", notices / "Python.txt")
    shutil.copyfile(sources / "pyserial-LICENSE.txt", notices / "pyserial.txt")
    for name in ("LGPL-3.0.txt", "GPL-3.0.txt"):
        shutil.copyfile(sources / name, notices / name)
    for module, name in (
        ("QtBase", "qtbase-everywhere-src-6.8.3.tar.xz"),
        ("PySide6", "pyside-setup-everywhere-src-6.8.3.tar.xz"),
        ("QtTranslations", "qttranslations-everywhere-src-6.8.3.tar.xz"),
    ):
        directory = notices / module
        directory.mkdir()
        with tarfile.open(sources / name, "r:xz") as archive:
            for entry in archive:
                parts = Path(entry.name).parts
                if entry.isfile() and len(parts) == 3 and parts[1] == "LICENSES" and parts[2].endswith(".txt"):
                    with archive.extractfile(entry) as origin, (directory / parts[2]).open("wb") as target:
                        shutil.copyfileobj(origin, target)
    critical = [
        "SATS_Testbed.exe", "runtime/pythonw.exe", "runtime/python313.dll", "runtime/python3.dll",
        "runtime/site-packages/PySide6/QtCore.pyd", "runtime/site-packages/PySide6/QtGui.pyd",
        "runtime/site-packages/PySide6/QtWidgets.pyd",
        "runtime/site-packages/PySide6/plugins/platforms/qwindows.dll",
        "runtime/site-packages/shiboken6/shiboken6.abi3.dll",
    ]
    sums = []
    for name in critical:
        sums.append(f"{hashlib.sha256((root / name).read_bytes()).hexdigest()}  {name}")
    (root / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="ascii")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=8) as out:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                out.write(path, path.relative_to(build_dir))
    with zipfile.ZipFile(destination) as out:
        if failure := out.testzip():
            raise ValueError(f"Arquivo ZIP inválido: {failure}")
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zig", default="zig")
    parser.add_argument("--wheels", type=Path, required=True)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="sats-build-") as directory:
        temp = Path(directory)
        launcher = temp / "SATS_Testbed.exe"
        resource = temp / "windows.res"
        subprocess.run([args.zig, "rc", "/fo", str(resource), "windows.rc"], check=True, cwd=ROOT / "packaging")
        subprocess.run([args.zig, "cc", "-target", "x86_64-windows-gnu", "-Os", "-s", "-municode",
                        "-Wl,--subsystem,windows", "launcher.c", str(resource), "-luser32",
                        "-o", str(launcher)], check=True, cwd=ROOT / "packaging")
        print(build(launcher, args.wheels.resolve(), args.sources.resolve(), temp, args.output.resolve()))
