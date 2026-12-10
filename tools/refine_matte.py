"""Estimate an antialiased foreground from a local image and a trimap."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt


def estimate_rgba(rgb: np.ndarray, trimap: np.ndarray) -> np.ndarray:
    """Use 0 for background, 128 for the unknown band, and 255 for foreground."""
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.shape[:2] != trimap.shape:
        raise ValueError("An RGB image and a same-size gray trimap are required.")
    if not np.isin(trimap, [0, 128, 255]).all():
        raise ValueError("The trimap must contain only 0, 128 and 255.")
    foreground = trimap == 255
    background = trimap == 0
    unknown = trimap == 128
    if not foreground.any() or not background.any():
        raise ValueError("The trimap needs definite foreground and background pixels.")

    result = np.zeros((*trimap.shape, 4), dtype=np.uint8)
    result[foreground, :3] = rgb[foreground]
    result[foreground, 3] = 255
    if not unknown.any():
        return result

    fg_distance, fg_indices = distance_transform_edt(~foreground, return_indices=True)
    bg_distance, bg_indices = distance_transform_edt(~background, return_indices=True)
    foreground_samples = rgb[tuple(fg_indices[:, unknown])].astype(float)
    background_samples = rgb[tuple(bg_indices[:, unknown])].astype(float)
    observed = rgb[unknown].astype(float)
    direction = foreground_samples - background_samples
    contrast = np.sum(direction**2, axis=1)

    # Use geometric proximity where color gives too little separation.
    proximity = bg_distance[unknown] / (fg_distance[unknown] + bg_distance[unknown])
    projected = np.sum((observed - background_samples) * direction, axis=1)
    alpha = np.clip(np.divide(projected, contrast, out=proximity, where=contrast > 16**2), 0, 1)
    alpha_bytes = np.rint(alpha * 255).astype(np.uint8)
    result[unknown, 3] = alpha_bytes
    result[unknown, :3] = np.where((alpha_bytes > 0)[:, None], foreground_samples, 0)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("trimap", type=Path, help="0 = background, 128 = unknown, 255 = foreground")
    parser.add_argument("output", type=Path, help="new RGBA PNG file")
    args = parser.parse_args()
    try:
        with Image.open(args.image) as source, Image.open(args.trimap) as mask:
            if mask.mode not in ("1", "L"):
                raise ValueError("Use a grayscale trimap.")
            rgba = estimate_rgba(np.asarray(source.convert("RGB")), np.asarray(mask.convert("L")))
            profile = source.info.get("icc_profile")
        if args.output.suffix.lower() != ".png":
            raise ValueError("Use a .png output path.")
        with args.output.open("xb") as output:
            Image.fromarray(rgba).save(output, format="PNG", icc_profile=profile)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()

