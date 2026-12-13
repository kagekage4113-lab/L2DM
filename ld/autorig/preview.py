"""確認図の描画(Pillow だけ)。日本語のフォントが見つからない時は英数字の既定フォントで描く。"""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

_FONT_CANDIDATES = [
    r'C:\Windows\Fonts\meiryo.ttc', r'C:\Windows\Fonts\YuGothM.ttc', r'C:\Windows\Fonts\msgothic.ttc',
    '/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf', '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
    '/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc',
]


def font(size=14):
    for p in _FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def upscale(img, k):
    return img.resize((img.width * k, img.height * k), Image.NEAREST)


def mask_overlay(full, part, colors=None):
    """2つのマスクの重なりを色分けした RGB 画像。full だけ=赤、part だけ=青、両方=明るい灰。"""
    c = colors or dict(both=(210, 210, 210), full=(235, 60, 60), part=(60, 120, 255), none=(28, 28, 32))
    h, w = full.shape
    out = np.empty((h, w, 3), np.uint8); out[:] = c['none']
    out[full & part] = c['both']; out[full & ~part] = c['full']; out[~full & part] = c['part']
    return Image.fromarray(out)


def cross(draw, x, y, r, color, width=2):
    draw.line((x - r, y, x + r, y), fill=color, width=width)
    draw.line((x, y - r, x, y + r), fill=color, width=width)


def legend(img, rows, x=6, y=6, size=14, bg=(0, 0, 0)):
    """rows = [(色, 文字)]。左上に凡例を足した新しい画像を返す(絵の上には重ねない)。"""
    f = font(size); pad = 6; lh = size + 6
    wtxt = max(int(ImageDraw.Draw(img).textlength(t, font=f)) for _, t in rows) + 30
    hh = len(rows) * lh + 2 * pad
    out = Image.new('RGB', (max(img.width, wtxt + 2 * pad), img.height + hh), bg)
    out.paste(img, (0, hh))
    d = ImageDraw.Draw(out)
    for i, (col, t) in enumerate(rows):
        yy = pad + i * lh
        d.rectangle((pad, yy + 2, pad + 14, yy + 2 + size - 2), fill=col)
        d.text((pad + 22, yy), t, fill=(240, 240, 240), font=f)
    return out, hh


def side_by_side(images, gap=8, bg=(0, 0, 0), titles=None, size=14):
    f = font(size); th = (size + 8) if titles else 0
    H = max(im.height for im in images) + th; W = sum(im.width for im in images) + gap * (len(images) - 1)
    out = Image.new('RGB', (W, H), bg); d = ImageDraw.Draw(out); x = 0
    for i, im in enumerate(images):
        if titles:
            d.text((x + 4, 2), titles[i], fill=(240, 240, 240), font=f)
        out.paste(im, (x, th)); x += im.width + gap
    return out


def checker(w, h, cell=8, c0=(60, 60, 66), c1=(84, 84, 92)):
    yy, xx = np.mgrid[0:h, 0:w]
    m = ((xx // cell + yy // cell) % 2).astype(bool)
    out = np.empty((h, w, 3), np.uint8); out[:] = c0; out[m] = c1
    return out


def rgba_on_checker(rgba, k=4, dim=1.0):
    """RGBA(uint8)を市松模様の上に合成して k 倍にした RGB 画像。dim<1 で絵を暗くする(線を見やすく)。"""
    h, w = rgba.shape[:2]
    bg = checker(w * k, h * k, cell=4 * k).astype(np.float32)
    big = np.repeat(np.repeat(rgba, k, 0), k, 1).astype(np.float32)
    a = big[..., 3:4] / 255.0
    rgb = big[..., :3] * dim
    return Image.fromarray((rgb * a + bg * (1 - a)).clip(0, 255).astype(np.uint8))


def mask_edge(mask):
    m = mask
    inner = m.copy()
    inner[1:] &= m[:-1]; inner[:-1] &= m[1:]; inner[:, 1:] &= m[:, :-1]; inner[:, :-1] &= m[:, 1:]
    inner[0] = inner[-1] = False; inner[:, 0] = inner[:, -1] = False
    return m & ~inner


def draw_strand(rgba, res, k=4, extra_lines=None):
    """横髪の解析結果の確認図。extra_lines = [(点列(N,2), 色, 名前)]。"""
    img = rgba_on_checker(rgba, k, dim=0.55)
    a = np.asarray(img).copy()
    mask = rgba[..., 3].astype(np.float32) / 255.0 > res.threshold
    e = np.repeat(np.repeat(mask_edge(mask), k, 0), k, 1)
    a[e] = (235, 235, 235)
    img = Image.fromarray(a); d = ImageDraw.Draw(img)
    P = lambda p: (p[0] * k, p[1] * k)
    # 固定域(根元から fixed_length まで)の幅の線を黄色で塗る
    cl, s = res.centerline, res.s
    for i in range(0, len(cl), max(1, int(round(3 / max(1e-6, s[1] - s[0]))))):
        p, n = cl[i], res.normal[i]
        col = (255, 220, 0) if s[i] <= res.fixed_length else (110, 110, 60)
        d.line([P(p - n * res.half_left[i]), P(p + n * res.half_right[i])], fill=col, width=1)
    for pts, col, _ in (extra_lines or []):
        d.line([P(p) for p in pts], fill=col, width=2)
    # 中心線(外に出た所は赤)
    for i in range(len(cl) - 1):
        col = (60, 230, 90) if (res.inside[i] and res.inside[i + 1]) else (255, 40, 40)
        d.line([P(cl[i]), P(cl[i + 1])], fill=col, width=3)
    f = font(max(10, 3 * k))
    for j, p in enumerate(res.nodes):
        x, y = P(p); r = 2 + k
        d.ellipse((x - r, y - r, x + r, y + r), fill=(70, 140, 255), outline=(255, 255, 255))
        d.text((x + r + 2, y - r - 2), str(j), fill=(255, 255, 255), font=f)
    for p, col in ((res.root, (255, 0, 255)), (res.tip, (0, 255, 255))):
        x, y = P(p); cross(d, x, y, 3 * k, col, 3)
    rows = [((235, 235, 235), '輪郭(閾値 %.2f)' % res.threshold), ((60, 230, 90), '中心線(絵の中)'), ((255, 40, 40), '中心線(絵の外)'),
            ((70, 140, 255), '節(等弧長)'), ((255, 220, 0), '固定域(幅の線)'), ((110, 110, 60), '幅(法線方向)'),
            ((255, 0, 255), '根元'), ((0, 255, 255), '毛先')] + [(c, n) for _, c, n in (extra_lines or [])]
    return legend(img, rows, size=13)[0]
