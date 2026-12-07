from pathlib import Path
from sys import platform

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, get_package_paths

root = Path(SPECPATH)
pvlib_path = Path(get_package_paths("pvlib")[1])
data = collect_data_files("tzdata") + [
    (str(pvlib_path / "data" / "LinkeTurbidities.h5"), "pvlib/data"),
]
hidden = collect_submodules("tzdata") + ["h5py"]
analysis = Analysis(
    [str(root / "launcher.py")],
    pathex=[str(root)],
    datas=data,
    hiddenimports=hidden,
    excludes=["IPython", "matplotlib", "numba", "PyQt5", "PyQt6", "PySide2", "tkinter"],
)
archive = PYZ(analysis.pure)
executable = EXE(
    archive, analysis.scripts, [], exclude_binaries=True, name="SolarAngle",
    console=platform != "win32", upx=False,
)
distribution = COLLECT(
    executable, analysis.binaries, analysis.datas, name="SolarAngle", upx=False,
)
