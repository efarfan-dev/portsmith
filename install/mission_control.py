"""install, start or stop the local Portsmith app.

python3 install/mission_control.py install   set up Portsmith's own Python environment (once, and after updates)
python3 install/mission_control.py           start the installed copy at http://127.0.0.1:8765/
python3 install/mission_control.py dev       run THIS folder's files at http://127.0.0.1:8766/ (for editing)
python3 install/mission_control.py test      run every self-test in tests/
python3 install/mission_control.py stop      stop the installed copy
"""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import venv

ROOT = Path(__file__).resolve().parents[1]
# the bootstrap only uses standard-library code from the source launcher.
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "src"))
from mission_control_next.launcher import default_home


def install(environment, python):
    """set up the local Python environment the checkout launcher uses."""
    environment.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not (environment / "pyvenv.cfg").is_file():
        venv.EnvBuilder(with_pip=True).create(environment)
    with tempfile.TemporaryDirectory(prefix="mission-control-install-") as directory:
        # build from a throwaway copy so installing leaves the unpacked app clean.
        staging = Path(directory) / "source"
        shutil.copytree(ROOT / "src", staging / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
        shutil.copy2(ROOT / "pyproject.toml", staging / "pyproject.toml")
        wheels = Path(directory) / "wheels"
        pip = [str(python), "-I", "-m", "pip", "--disable-pip-version-check"]
        subprocess.run([*pip, "wheel", "--no-deps", "--wheel-dir", str(wheels), str(staging)], check=True)
        (wheel,) = wheels.glob("mission_control_next-*.whl")
        subprocess.run([*pip, "install", str(wheel)], check=True)
        # source updates can have the same version as the installed wheel.
        subprocess.run([*pip, "install", "--no-deps", "--force-reinstall", str(wheel)], check=True)
    print("Portsmith installed. Run this script without arguments to start.")


def main():
    """start Portsmith from the checkout, or handle its setup command."""
    if sys.version_info < (3, 9):
        raise SystemExit("Portsmith requires Python 3.9 or newer.")
    environment = default_home() / "environment"
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    args = sys.argv[1:]
    if args == ["install"]:
        install(environment, python)
        return
    if not python.is_file():
        raise SystemExit("Install first: " + Path(sys.executable).name + " mission_control.py install")
    if args[:1] == ["test"]:
        # every self-test, run against this folder's files with Portsmith's own Python environment (so the
        # server tests have the packages they need).
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1")
        raise SystemExit(
            subprocess.call(
                [str(python), "-m", "unittest", "discover", "-s", str(ROOT / "tests"), *args[1:]],
                env=env,
                cwd=str(ROOT),
            )
        )
    if args[:1] == ["dev"]:
        # run THIS folder's files, not the installed copy, so an edit to a page or style shows on the next
        # browser refresh (Python changes need a restart). it stays in this terminal; Ctrl+C stops it.
        # projects are saved where the installed app saves them unless --workspace says otherwise.
        rest = args[1:]
        if "--port" not in rest:
            rest += ["--port", "8766"]
        port = rest[rest.index("--port") + 1]
        print("Portsmith (this folder's files) at http://127.0.0.1:" + port + "/  ·  Ctrl+C to stop", flush=True)
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1")
        try:
            raise SystemExit(
                subprocess.call([str(python), "-m", "mission_control_next.launcher", "_serve", *rest], env=env)
            )
        except KeyboardInterrupt:
            raise SystemExit(0) from None
    raise SystemExit(subprocess.call([str(python), "-I", "-m", "mission_control_next.launcher", *args]))


if __name__ == "__main__":
    main()
