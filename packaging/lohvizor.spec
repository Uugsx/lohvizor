# Сборка приложения: pyinstaller packaging/lohvizor.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "src"))
from lohvizor import __version__, icon  # noqa: E402

BUILD = ROOT / "build"
BUILD.mkdir(exist_ok=True)
picture = BUILD / ("lohvizor.icns" if sys.platform == "darwin" else "lohvizor.ico")
picture.write_bytes(icon.icns() if sys.platform == "darwin" else icon.ico())

datas, binaries, hidden = collect_all("curl_cffi")
datas += [(str(ROOT / "src/lohvizor/web"), "lohvizor/web"), (str(ROOT / "config.example.yaml"), "lohvizor")]
hidden += collect_submodules("lohvizor") + collect_submodules("uvicorn")

a = Analysis([str(ROOT / "packaging/entry.py")], pathex=[str(ROOT / "src")], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=["tkinter", "pytest", "IPython", "numpy"])
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Lohvizor", console=False, icon=str(picture), upx=False)
tree = COLLECT(exe, a.binaries, a.datas, name="Lohvizor", upx=False)
if sys.platform == "darwin":
    BUNDLE(tree, name="Lot(h)vizor.app", icon=str(picture), bundle_identifier="com.lohvizor.desktop", version=__version__,
           info_plist={"LSUIElement": True, "LSMinimumSystemVersion": "11.0", "NSHighResolutionCapable": True})
