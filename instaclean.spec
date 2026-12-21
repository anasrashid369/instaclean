# PyInstaller spec — build with:  pyinstaller --noconfirm instaclean.spec
# Produces dist/InstaClean/InstaClean.exe (one-folder build; starts faster than one-file).
# Browsers are NOT bundled: InstaClean drives the installed Microsoft Edge/Chrome by default.
from PyInstaller.utils.hooks import collect_data_files

datas = collect_data_files("playwright", includes=["driver/**/*"])

a = Analysis(
    ["run_instaclean.py"],
    pathex=["."],
    datas=datas,
    hiddenimports=["sqlalchemy.dialects.sqlite"],
    excludes=[
        "tkinter", "pytest", "pytestqt", "ruff",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
        "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtCharts",
        "PySide6.QtDataVisualization", "PySide6.QtPdf",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="InstaClean",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="InstaClean", upx=False)
