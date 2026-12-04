"""Ship the wheel-local DLL dependencies used by the frozen Windows picker."""
import importlib.util
from pathlib import Path
from PyInstaller.utils.hooks import collect_delvewheel_libs_directory

datas, binaries = collect_delvewheel_libs_directory("pikepdf")
package = Path(importlib.util.find_spec("pikepdf").origin).parent
runtime, = (package.parent / "pikepdf.libs").glob("msvcp140-*.dll")
# PyMuPDF imports Microsoft's original filename, whereas pikepdf uses a hashed name.
from shutil import copy2
from PyInstaller.config import CONF
output = Path(CONF["workpath"]) / "mprint-redist"
output.mkdir(parents=True, exist_ok=True)
copy2(runtime, output / "msvcp140.dll")
binaries.append((str(output / "msvcp140.dll"), "."))
