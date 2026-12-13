# Construction : python installer/build.py
from pathlib import Path

from PyInstaller.utils.hooks import collect_delvewheel_libs_directory, collect_submodules

ROOT = Path(SPECPATH).parent
datas = [(str(ROOT / "assets"), "assets"),
         (str(ROOT / "integrations/fusion360/addin"), "integrations/fusion360/addin"),
         # Sources recopiées dans le module Fusion au moment de son installation.
         *((str(ROOT / name), str(Path(name).parent)) for name in
           ("models/component.py", "services/search.py", "services/text.py"))]
datas, binaries = collect_delvewheel_libs_directory("cadquery_ocp", datas=datas, binaries=[])

analysis = Analysis([str(ROOT / "main.py")], pathex=[str(ROOT)], datas=datas, binaries=binaries,
                    # OpenCascade charge ses modules les uns par les autres, sans import visible.
                    hiddenimports=collect_submodules("OCP") + ["vtkmodules.util.numpy_support"],
                    excludes=["matplotlib", "tkinter", "pytest", "PIL", "IPython", "pandas", "scipy"])
pyz = PYZ(analysis.pure)
exe = EXE(pyz, analysis.scripts, exclude_binaries=True, name="FusionComponentManager", console=False, upx=False,
          icon=str(ROOT / "build/app.ico"), version=str(ROOT / "build/version.txt"))
COLLECT(exe, analysis.binaries, analysis.datas, upx=False, name="FusionComponentManager")
