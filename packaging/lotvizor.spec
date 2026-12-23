# Сборка приложения: pyinstaller packaging/lotvizor.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "src"))
from lotvizor import __version__, icon  # noqa: E402

BUILD = ROOT / "build"
BUILD.mkdir(exist_ok=True)
picture = BUILD / ("lotvizor.icns" if sys.platform == "darwin" else "lotvizor.ico")
picture.write_bytes(icon.icns() if sys.platform == "darwin" else icon.ico())

datas, binaries, hidden = collect_all("curl_cffi")
datas += [(str(ROOT / "src/lotvizor/web"), "lotvizor/web"), (str(ROOT / "config.example.yaml"), "lotvizor")]
hidden += collect_submodules("lotvizor") + collect_submodules("uvicorn")

a = Analysis([str(ROOT / "packaging/entry.py")], pathex=[str(ROOT / "src")], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=["tkinter", "pytest", "IPython", "numpy"])
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Lotvizor", console=False, icon=str(picture), upx=False)
tree = COLLECT(exe, a.binaries, a.datas, name="Lotvizor", upx=False)
if sys.platform == "darwin":
    BUNDLE(tree, name="Lotvizor.app", icon=str(picture), bundle_identifier="com.lotvizor.desktop", version=__version__,
           info_plist={"LSUIElement": True, "LSMinimumSystemVersion": "11.0", "NSHighResolutionCapable": True})
