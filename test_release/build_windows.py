"""Assemble the relocatable test installation from verified Windows archives."""

import hashlib
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import zipfile

from main import APP_VERSION

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_SHA = "d43c7fd5ee3382cc92cdc4f7de18d075f9d8354565a7d47b2ca8d83ae0750e0d"


def build(archive, wheels, output):
    with archive.open("rb") as handle:
        actual = hashlib.file_digest(handle, "sha256").hexdigest()
    if actual != RUNTIME_SHA:
        raise ValueError("Windows-Python-Digest stimmt nicht")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        with tarfile.open(archive) as tar:
            tar.extractall(base, filter="data")
        lib = base / "python/Lib/site-packages"
        for filename, digest in (
            line.split()
            for line in (ROOT / "test_release/wheels.sha256").read_text().splitlines()
        ):
            wheel = wheels / filename
            if hashlib.sha256(wheel.read_bytes()).hexdigest() != digest:
                raise ValueError(filename)
            with zipfile.ZipFile(wheel) as z:
                z.extractall(lib)
        # pikepdf ships the Microsoft runtime under a wheel-specific DLL name.
        # PyMuPDF imports the same exports using Microsoft's original filename.
        (runtime_dll,) = (lib / "pikepdf.libs").glob("msvcp140-*.dll")
        shutil.copyfile(runtime_dll, base / "python/msvcp140.dll")
        app = base / "app"
        for path in ("color_picker", "scripts", "data", "test_release", "tests"):
            (app / path).mkdir(parents=True)
        for file in (ROOT / "color_picker").glob("*.py"):
            shutil.copy(file, app / "color_picker")
        for path in (
            "main.py", "update_service.py", "color_mixer.py",
            "test_release/customer_trial.py", "tests/test_cp012.py",
            "scripts/prove_pdf_isolation.py",
            "test_release/sample.py",
            "test_release/gui_trial.py",
            "tests/test_testrelease.py",
            "tests/test_cp010.py",
            "tests/test_cp011.py",
            "data/reference_colors.json",
        ):
            shutil.copy(ROOT / path, app / path)
        shutil.copy(ROOT / "test_release/launch.py", app)
        shutil.copy(ROOT / "test_release/PRUEFUNG.txt", base)
        (base / "START.cmd").write_bytes(
            b'@echo off\r\ncd /d "%~dp0app"\r\nstart "" "..\\python\\pythonw.exe" -E -s -B launch.py\r\n'
        )
        (base / "TESTEN.cmd").write_bytes(
            b'@echo off\r\ncd /d "%~dp0app"\r\n"..\\python\\python.exe" -E -s -B main.py --color-picker-self-test "..\\Selbsttest.txt" && "..\\python\\python.exe" -E -s -B -m unittest discover -s tests -v\r\nif errorlevel 1 goto failed\r\necho SELBSTTEST BESTANDEN\r\npause\r\nexit /b 0\r\n:failed\r\necho SELBSTTEST FEHLGESCHLAGEN\r\npause\r\nexit /b 1\r\n'
        )
        with zipfile.ZipFile(
            output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=5
        ) as z:
            for file in sorted(base.rglob("*")):
                if file.is_file():
                    z.write(
                        file,
                        f"MPRINT-Helper-{APP_VERSION}-CP012/" + file.relative_to(base).as_posix(),
                    )


if __name__ == "__main__":
    build(*(Path(x) for x in sys.argv[1:]))
