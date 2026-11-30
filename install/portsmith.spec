# Collect the data alongside the modules that read it with __file__.
import os
from pathlib import Path
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

sys.path.insert(0, SPECPATH)
from build_bundle import PACKAGE, ROOT, resource_files

data = [(str(PACKAGE / name), str(Path("mission_control_next") / Path(name).parent)) for name in resource_files()]
data += collect_data_files("reportlab") + copy_metadata("keyring")
hidden = collect_submodules("uvicorn") + collect_submodules("keyring.backends")
hidden += [
    "mission_control_next.__main__",
    "mission_control_next.workflow.repairs.repair_delivery",
    "mission_control_next.llvm_clang.symbol_probe",
]
if sys.platform == "linux":
    hidden.append("mission_control_next.llvm_clang.object_probe")
analysis = Analysis(
    [str(ROOT / "install/bundle_entry.py")],
    pathex=[str(ROOT / "src")],
    datas=data,
    hiddenimports=hidden,
)
packed = PYZ(analysis.pure)
mac = sys.platform == "darwin"
icon = os.environ["PORTSMITH_BUNDLE_ICON"]
exe = EXE(
    packed,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="Portsmith-runtime" if mac else "Portsmith",
    upx=False,
    console=sys.platform == "linux",
    icon=icon if sys.platform == "win32" else None,
    target_arch=os.environ["PORTSMITH_BUNDLE_ARCH"] if mac else None,
)
folder = COLLECT(exe, analysis.binaries, analysis.datas, name="Portsmith", upx=False)
if mac:
    app = BUNDLE(folder, name="Portsmith.app", icon=icon, bundle_identifier="local.portsmith.launcher")
