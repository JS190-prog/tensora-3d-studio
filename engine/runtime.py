"""Portable, read-only model locations shared by Studio and its worker scripts."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GNM_HOME = Path(os.environ.get("GNM_HOME") or ROOT).expanduser().resolve()
MODELS = GNM_HOME / "models"
SHAPES = MODELS / "v4_0"
PREDICTION = MODELS / "prediction" / "v4_0"
BODY = SHAPES / "gnm_body.npz"
HEAD = SHAPES / "gnm_head.npz"
GLR = PREDICTION / "landmarks" / "head"
GMR = PREDICTION / "gmr" / "head" / "vit_large"
# Camera to face distance of the front photo in cm (community fork): the default
# and the range a job may ask for. A phone held at arm's length is about 50.
CAMERA_CM = 200
CAMERA_RANGE = (20, 1000)


def head_to_body(models=MODELS):
    """Recover v4.0's head indices by walking the same oriented quads in both meshes.

    The body has the eight head components before two final seam quads. Each
    component starts in the same row as in Head, but later faces can be
    permuted. Follow reverse edges across the paired faces on both meshes.
    No landmark, image, or approximate nearest-neighbour match is involved.
    """
    import numpy as np

    with np.load(models / "v4_0/gnm_body.npz", allow_pickle=False) as body, \
            np.load(models / "v4_0/gnm_head.npz", allow_pickle=False) as head:
        h = head["quads"]
        b = body["quads"][-len(h) - 2:-2]
        n = len(head["template_vertex_positions"])
    if h.shape != (17662, 4) or b.shape != h.shape or n != 17821:
        raise ValueError("Unsupported GNM v4.0 topology")

    def adjacency(quads):
        edges = {}
        for row, quad in enumerate(quads.tolist()):
            for i, start in enumerate(quad):
                edges[start, quad[(i + 1) % 4]] = row
        return edges

    heads, bodies = adjacency(h), adjacency(b)
    mapping = np.full(n, -1, dtype="<i8")
    visited = set()
    for seed in range(len(h)):
        if seed in visited:
            continue
        stack = [(seed, seed)]
        while stack:
            left, right = stack.pop()
            if left in visited:
                continue
            visited.add(left)
            src, dst = h[left].tolist(), b[right].tolist()
            for i, start in enumerate(src):
                if mapping[start] not in (-1, dst[i]):
                    raise ValueError("Inconsistent GNM vertex correspondence")
                mapping[start] = dst[i]
                j = (i + 1) % 4
                neighbor = heads.get((src[j], start))
                if neighbor is not None and neighbor not in visited:
                    stack.append((neighbor, bodies[dst[j], dst[i]]))
    expected = "2cef00dc9cf8e1e7d91cf1097be08d8c51fb2ff1d36b5bc7f10cd4ed2b2a1273"
    if hashlib.sha256(mapping.tobytes()).hexdigest() != expected:
        raise ValueError("GNM v4.0 vertex mapping mismatch")
    return mapping
