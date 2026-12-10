"""Build a local hat ON/OFF preview from an image and a manual mask."""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


PREVIEW = """<!doctype html>
<html lang="ja">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>L2DM 帽子のプレビュー</title>
<style>
body { margin: 1rem; font: 16px system-ui, sans-serif; }
img { display: block; max-width: 100%; margin-top: 1rem; background: #ddd; }
</style>
<button id="toggle" type="button" aria-pressed="true">帽子 ON</button>
<img id="preview" src="hat_on.png" alt="キャラクターの再合成">
<script>
const toggle = document.getElementById("toggle");
const preview = document.getElementById("preview");
toggle.addEventListener("click", () => {
  const on = toggle.getAttribute("aria-pressed") !== "true";
  toggle.setAttribute("aria-pressed", String(on));
  toggle.textContent = on ? "帽子 ON" : "帽子 OFF";
  preview.src = on ? "hat_on.png" : "hat_off.png";
});
</script>
</html>
"""


def read_mask(path: Path, size: tuple[int, int]) -> Image.Image:
    """Read a binary PNG mask or an outline in original-image coordinates."""
    if path.suffix.lower() == ".json":
        points = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(points, list) or len(points) < 3:
            raise ValueError("A polygon must contain at least three [x, y] points.")
        width, height = size
        for point in points:
            if (
                not isinstance(point, list)
                or len(point) != 2
                or not all(type(coordinate) is int for coordinate in point)
                or not (0 <= point[0] < width and 0 <= point[1] < height)
            ):
                raise ValueError("Polygon coordinates must be integers inside the image.")
        mask = Image.new("L", size)
        ImageDraw.Draw(mask).polygon([tuple(point) for point in points], fill=255)
    else:
        with Image.open(path) as image:
            if image.format != "PNG" or image.mode not in ("1", "L"):
                raise ValueError("The mask must be a black-and-white grayscale PNG or a JSON polygon.")
            mask = image.convert("L")
        if mask.size != size:
            raise ValueError("The mask must have the same dimensions as the input image.")
        if any(mask.histogram()[1:255]):
            raise ValueError("Use a binary mask: 255 for the hat and 0 elsewhere.")
    if mask.getextrema() != (0, 255):
        raise ValueError("The mask must contain both hat and background pixels.")
    return mask


def build_preview(source_path: Path, mask_path: Path, output: Path, fill_path: Path | None) -> None:
    with Image.open(source_path) as image:
        if image.format != "PNG":
            raise ValueError("The input must be a PNG.")
        source = image.convert("RGBA")
        profile = image.info.get("icc_profile")
    mask = read_mask(mask_path, source.size)
    transparent = Image.new("RGBA", source.size)
    hat = Image.composite(source, transparent, mask)
    body = Image.composite(transparent, source, mask)
    hat_on = Image.composite(hat, body, mask)
    if hat_on.tobytes() != source.tobytes():
        raise ValueError("The reconstructed image differs from the input.")

    hat_off = body
    if fill_path is not None:
        with Image.open(fill_path) as image:
            if image.format != "PNG" or "A" not in image.getbands() or image.size != source.size:
                raise ValueError("The fill must be a PNG with alpha at the original image size.")
            fill = image.convert("RGBA")
        hat_off = Image.composite(fill, body, mask)

    output.mkdir(parents=True, exist_ok=False)
    for name, image in (
        ("hat.png", hat),
        ("base.png", body),
        ("hat_on.png", hat_on),
        ("hat_off.png", hat_off),
    ):
        image.save(output / name, icc_profile=profile)
    mask.save(output / "hat_mask.png")
    print("Hat ON matches the input RGBA pixels.")
    print(f"Hat mask: {mask.histogram()[255]} pixels")
    if fill_path is None:
        print("Hat OFF leaves the masked region transparent. Supply --fill to preview completed artwork.")
    (output / "preview.html").write_text(PREVIEW, encoding="utf-8")
    print(f"Preview: {output / 'preview.html'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="original PNG")
    parser.add_argument("mask", type=Path, help="binary hat mask PNG, or a JSON array of [x, y] points")
    parser.add_argument("output", type=Path, help="new directory for preview files")
    parser.add_argument("--fill", type=Path, help="optional full-size RGBA PNG with completed hair")
    args = parser.parse_args()

    try:
        build_preview(args.source, args.mask, args.output, args.fill)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()


