import json
import subprocess
from pathlib import Path

from . import config


def prepare_print(glb: Path, stl: Path, *, height_mm: float, origin: str) -> dict:
    """Run the printing driver (trellis venv) to turn a GLB into a print-ready STL.

    Returns the printability report. Raises RuntimeError on failure.
    """
    proc = subprocess.run(
        [
            str(config.TRELLIS_PY),
            str(config.DRIVERS_DIR / "prepare_print.py"),
            str(glb),
            str(stl),
            "--height-mm",
            str(height_mm),
            "--origin",
            origin,
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not stl.exists():
        raise RuntimeError(f"Could not prepare the mesh for printing: {proc.stderr.strip()[-300:]}")
    return json.loads(proc.stdout)
