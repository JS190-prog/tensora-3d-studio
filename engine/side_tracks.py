"""Offline GNM Head GLR inference in the original profile image coordinates."""
from functools import lru_cache
import json
from pathlib import Path

import numpy as np


if __package__:
    from .runtime import MODELS as _ROOT
else:
    from runtime import MODELS as _ROOT

_CHECKPOINT = _ROOT / "prediction/v4_0/landmarks/head/edge_xxs"


def _precise():
    # The large checkpoint places the outline, skull and neck of a profile far
    # better, but takes about half a minute per photo on the CPU. It is used once
    # per job, so it is not kept: it holds more than a gigabyte.
    from gnm.prediction.predictors import landmarks
    return landmarks.LandmarkModel.from_custom_dir(str(_CHECKPOINT.parent / "vit_large"), accelerator="cpu")


@lru_cache(maxsize=1)
def _load():
    # A directory-only loader avoids invoking model discovery or download code.
    from gnm.prediction.predictors import landmarks
    from gnm.prediction.predictors.detectors import iterative_detector

    metadata = json.loads((_CHECKPOINT / "metadata.json").read_text(encoding="utf8"))
    task = metadata["signatures"][0]["tasks"][0]["landmarks"]
    ids = np.asarray(task["landmark_indices"], dtype=np.int64)
    if ids.shape != (729,) or len(np.unique(ids)) != 729:
        raise ValueError("Unexpected GNM Head correspondence")
    with np.load(_ROOT / "v4_0/gnm_head.npz", allow_pickle=False) as ref:
        template = ref["template_vertex_positions"][ids].astype(float) * 1000.
        groups = dict(zip(ref["vertex_group_names"], ref["vertex_groups"][:, ids] > .5))
    model = landmarks.LandmarkModel.from_custom_dir(str(_CHECKPOINT), accelerator="cpu")
    detector = iterative_detector.IterativeDetector(model=model)
    return model, detector, template, groups


def _check(slot, shape, points, sigma, template, groups, info):
    # Fit two weak-perspective axes to the near side only for validation.
    # The returned points are direct GLR observations, never this projection.
    sign = 1 if slot == 2 else -1
    near = template[:, 0] * sign >= -3.
    visible = near & (groups["skin_exterior"] | groups["eyes"])
    xyz = template[visible] - template[visible].mean(0)
    uv = points[visible] - points[visible].mean(0)
    basis = np.linalg.lstsq(xyz, uv, rcond=None)[0]
    u, scales, vt = np.linalg.svd(basis, full_matrices=False)
    scale = float(scales.mean())
    if scale < .55 or scales[1] < .7 * scales[0]:
        return "unstable_scale"
    axes = u @ vt
    yaw = float(np.degrees(np.arctan2(-axes[2, 0], axes[0, 0])))
    tilt = float(np.degrees(np.arctan2(axes[1, 0], -axes[1, 1])))
    error = np.linalg.norm(xyz @ axes * scale - uv, axis=1) / scale
    info.update(yawDeg=yaw, tiltDeg=tilt, scalePxPerMm=scale,
                alignmentMedianMm=float(np.median(error)))
    if not 60. <= yaw * sign <= 112.:
        return "wrong_view"
    if abs(tilt) > 15. or abs(axes[0, 1]) > .32 or np.median(error) > 10.:
        return "uncertain_pose"

    eye = "left_orbital_region" if slot == 2 else "right_orbital_region"
    regions = {"eye": groups[eye], "nose": groups["nose_region"] & near,
               "upperLip": groups["upper_lip"] & near, "lowerLip": groups["lower_lip"] & near,
               "chin": groups["chin_region"] & near}
    h, w = shape[:2]
    inside = (points >= 0.).all(1) & (points < [w, h]).all(1)
    info["regions"] = {}
    for name, selected in regions.items():
        middle = float(np.median(sigma[selected]))
        coverage = float(inside[selected].mean())
        info["regions"][name] = dict(count=int(selected.sum()), medianSigmaPx=middle,
                                      inFrameFraction=coverage)
        if coverage < .9:
            return "cropped_features"
        if middle / scale > (3.8 if name == "chin" else 2.8):
            return "uncertain_features"
    return None


def detect(slot, rgb, uncertainty=None, precise=False):
    """Return 729 source-pixel xy estimates or None, plus JSON-safe diagnostics."""
    info = dict(model="GNM Head v4 GLR edge_xxs", detected=False)

    def skip(reason):
        info["reason"] = reason
        return None, info

    if (slot not in (2, 6) or not isinstance(rgb, np.ndarray) or rgb.ndim != 3
            or rgb.shape[2] != 3 or rgb.dtype != np.uint8 or min(rgb.shape[:2]) < 100):
        return skip("invalid_input")
    try:
        model, detector, template, groups = _load()
        image = np.ascontiguousarray(rgb)
        boxes = detector.predict_from_image(image)
        if not boxes:
            return skip("not_found")
        box = boxes[0]
        if not np.isfinite(box.confidence) or box.confidence < .955:
            return skip("low_confidence")
        info["confidence"] = float(box.confidence)
        if precise:
            model = _precise()
            info["model"] = "GNM Head v4 GLR vit_large"
        prediction = model.predict_from_image(image, roi=model.roi_from_box(box), refinement_steps=0)
        points = np.asarray(prediction.image_coordinates[0], dtype=float)
        sigma = np.asarray(prediction.image_sigmas[0], dtype=float).reshape(len(points), -1).max(1)
        if (points.shape != (729, 2) or not np.isfinite(points).all()
                or not np.isfinite(sigma).all() or np.any(sigma < 0.)):
            return skip("invalid_estimates")
        reason = _check(slot, image.shape, points, sigma, template, groups, info)
        if reason:
            return skip(reason)
        if uncertainty is not None:
            uncertainty[slot]=sigma.copy()
        info.update(detected=True, count=len(points))
        return points, info
    except (ImportError, OSError, RuntimeError, ValueError, IndexError, KeyError, np.linalg.LinAlgError):
        # Profiles are supplementary. Never substitute template landmarks.
        return skip("local_inference_unavailable")
