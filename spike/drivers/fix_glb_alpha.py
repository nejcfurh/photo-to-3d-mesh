"""Set every material in a GLB to opaque, in place.

TRELLIS.2's bake exports materials with alphaMode BLEND, which web viewers
render as semi-transparent geometry. The baked textures carry no meaningful
alpha, so OPAQUE is always correct for these meshes.

Usage: python fix_glb_alpha.py model1.glb [model2.glb ...]
"""

import sys

from pygltflib import GLTF2

for path in sys.argv[1:]:
    g = GLTF2().load(path)
    changed = False
    for m in g.materials:
        if m.alphaMode != "OPAQUE":
            m.alphaMode = "OPAQUE"
            changed = True
    if changed:
        g.save(path)
    print(f"{'fixed' if changed else 'already opaque'}: {path}")
