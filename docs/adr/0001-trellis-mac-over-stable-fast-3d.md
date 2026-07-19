# 0001 — trellis-mac over Stable Fast 3D for image-to-3D inference

Date: 2026-07-19
Status: accepted

## Context

The original plan was built around Stability AI's Stable Fast 3D (SF3D). Panel review (2026-07-19) surfaced:

- SF3D is effectively abandoned — last upstream commits January 2025, no maintainer response to build-failure issues. Its `uv_unwrapper` and `texture_baker` are source-built C++/Metal extensions written against 2024-era PyTorch; compiling them against a 2026 toolchain is unsupported.
- SF3D weights are gated behind a Hugging Face acceptance form and the Stability Community License requires attribution and a revenue cap — friction for the planned "friends/colleagues later" distribution.
- The target machine is an Apple M5 with 32GB unified memory (not the M1 Pro/16GB the plan assumed), which puts trellis-mac (24GB minimum, ~15GB weights) in reach.

## Decision

The v0 spike tests **trellis-mac** (MIT-licensed Apple Silicon port of Microsoft TRELLIS.2, PBR-textured GLB output) as the primary model and **TripoSR** (MIT code and weights, ungated, lighter but lower-fidelity vertex-color output) as the control, side by side on the same test photos. SF3D is dropped and only reconsidered if both fail the spike's kill criterion.

## Consequences

- No Stability license obligations; both candidates' code is MIT. **Correction (found during setup):** trellis-mac is not gating-free — it depends on two gated HF uploads: facebook/dinov3-vitl16-pretrain-lvd1689m (Meta custom license) and briaai/RMBG-2.0 (CC BY-NC 4.0, non-commercial). Acceptable for personal use; distribution or commercial use requires revisiting (RMBG could potentially be replaced by rembg in our own pipeline). TripoSR remains fully ungated.
- ~15GB weight download and a 24GB+ memory floor for the primary model — acceptable for the author's machine; revisit if distribution targets smaller Macs (TripoSR becomes the low-memory fallback).
- Output format expectations (PBR GLB from TRELLIS vs vertex colors from TripoSR) differ; the viewer and export pipeline must be validated against whichever model wins the spike.
