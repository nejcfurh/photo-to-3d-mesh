from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
SPIKE_DIR = REPO_DIR / "spike"
TRELLIS_DIR = SPIKE_DIR / "vendor" / "trellis-mac"

# The single model environment (Python 3.x venv with torch/Metal + rembg + pymeshfix).
TRELLIS_PY = TRELLIS_DIR / ".venv" / "bin" / "python"
TRELLIS_GEN = TRELLIS_DIR / "generate.py"
DRIVERS_DIR = SPIKE_DIR / "drivers"

# Per-job artifacts (input.*, cutout.png, model.glb). Gitignored.
OUTPUT_DIR = BACKEND_DIR / "outputs"

PORT = 8137

# Nominal generation duration (gen + bake) used to animate the progress ring
# while generate.py runs. From the spike: 71–258s, ~120s typical. This only
# drives the visible ramp; real completion is driven by the subprocess exiting.
GEN_ESTIMATE_S = 130.0
