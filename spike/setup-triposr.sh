#!/usr/bin/env bash
# Creates an isolated env for the TripoSR control model at spike/venvs/triposr.
set -euo pipefail
cd "$(dirname "$0")"

VENV="venvs/triposr"
TRIPOSR="vendor/TripoSR"

uv venv "$VENV" --python 3.11
source "$VENV/bin/activate"

# torch first: torchmcubes compiles against it and needs it importable at build time
uv pip install torch torchvision setuptools wheel cmake ninja scikit-build-core pybind11
uv pip install --no-build-isolation git+https://github.com/tatsy/torchmcubes.git

# TripoSR's pins minus: torchmcubes (installed above), gradio (web UI),
# xatlas + moderngl (texture-bake path only; spike uses vertex colors —
# xatlas 0.0.9 has no arm64 wheel and fails to build from source)
uv pip install omegaconf==2.3.0 'Pillow>=10.1.0' einops==0.7.0 'transformers==4.35.0' \
    'trimesh>=4.0.5' rembg huggingface-hub 'imageio[ffmpeg]' onnxruntime

uv pip freeze > triposr.lock.txt
echo "=== TripoSR env ready: $VENV ==="
