"""Run reproducible alpha and hole-filling checks on a synthetic hair layer."""

from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_dilation, binary_erosion, convolve

from refine_matte import estimate_rgba


background_rgb = np.array([34, 37, 44])


def composite(rgba, background=background_rgb):
    alpha = rgba[..., 3:4] / 255
    return np.rint(rgba[..., :3] * alpha + background * (1-alpha)).astype(np.uint8)


def hard_cutout(rgb, mask):
    return np.dstack((rgb, mask.astype(np.uint8) * 255))


def matte_mask(foreground, background):
    return np.where(foreground, 255, np.where(background, 0, 128)).astype(np.uint8)


def error(a, b):
    return float(np.mean(np.abs(a.astype(float) - b.astype(float))))


def fill_with_neighbors(image, hidden):
    known = np.where(hidden[..., None], 0, image).astype(float)
    values = np.where(hidden[..., None], image[~hidden].mean(axis=0), known)
    kernel = np.array([[0, .25, 0], [.25, 0, .25], [0, .25, 0]])[...,None]
    # Relax only missing pixels. Known pixels stay byte-for-byte intact.
    for _ in range(500):
        relaxed = convolve(values, kernel, mode="nearest")
        values[hidden] = relaxed[hidden]
    return np.rint(values).astype(np.uint8)


def main() -> None:
    size = (180, 150)
    scale = 4
    shape = Image.new("L", (size[0]*scale, size[1]*scale))
    draw = ImageDraw.Draw(shape)
    draw.ellipse((32*scale, 10*scale, 141*scale, 110*scale), fill=255)
    draw.polygon([(x*scale, y*scale) for x, y in [(38,53),(17,115),(42,100),(53,137),(72,99),
                  (101,141),(111,104),(124,122),(131,101),(158,133),(144,56)]], fill=255)
    draw.line([(34*scale,64*scale),(23*scale,79*scale),(19*scale,100*scale)], fill=255, width=5*scale)
    draw.line([(137*scale,53*scale),(153*scale,75*scale),(155*scale,97*scale)], fill=255, width=4*scale)
    alpha = np.asarray(shape.resize(size, Image.Resampling.LANCZOS))
    yy, xx = np.indices(alpha.shape)
    light = 28*np.cos((xx + 0.22*yy)/6.7) + 44*np.exp(-((xx-70)/49)**2-((yy-50)/15)**2)
    rgb = np.clip(np.array([141,60,36]) + light[...,None]*np.array([1.2,0.72,0.48]),0,255).astype(np.uint8)
    synthetic = np.dstack((rgb,alpha))
    rendered = composite(synthetic, np.array([250,249,246]))
    coarse = alpha > 127
    unknown = binary_dilation(coarse,iterations=4) & ~binary_erosion(coarse,iterations=2)
    trimap = matte_mask(binary_erosion(coarse,iterations=2),~binary_dilation(coarse,iterations=4))
    baseline = hard_cutout(rendered, coarse)
    t = perf_counter()
    refined = estimate_rgba(rendered, trimap)
    print(f"fixture_alpha_ms={(perf_counter()-t)*1000:.1f}")
    print(f"fixture_edge_alpha_mae={error(baseline[...,3][unknown],alpha[unknown]):.2f}->{error(refined[...,3][unknown],alpha[unknown]):.2f}")
    golden = composite(synthetic)
    print(f"fixture_edge_dark_rgb_mae={error(composite(baseline)[unknown],golden[unknown]):.2f}->{error(composite(refined)[unknown],golden[unknown]):.2f}")
    assert np.all(refined[trimap == 255, 3] == 255)
    assert np.all(refined[trimap == 0, 3] == 0)
    assert np.array_equal(refined[trimap == 255, :3], rendered[trimap == 255])

    for name, hidden in [
        ("thin", (xx>=55)&(xx<120)&(yy>=52)&(yy<56)),
        ("wide", (xx>=49)&(xx<131)&(yy>=35)&(yy<63)),
    ]:
        assert np.all(alpha[hidden] == 255)
        t = perf_counter()
        filled = fill_with_neighbors(rendered, hidden)
        print(f"fixture_fill_{name}_mae={error(filled[hidden],rendered[hidden]):.2f} time_ms={(perf_counter()-t)*1000:.1f}")
        assert np.array_equal(filled[~hidden],rendered[~hidden])


if __name__ == "__main__":
    main()
