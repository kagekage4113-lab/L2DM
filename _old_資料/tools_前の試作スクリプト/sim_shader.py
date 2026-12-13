# LDFaceLayer.shader と LDFace.cs の計算を、書き出したデータ(ld_face.json + PNG)だけで再現して確かめる
import numpy as np, json, cv2
from PIL import Image
D = '/tmp/ldface'; J = json.load(open(D + '/ld_face.json', encoding='utf-8'))
ld = lambda n: np.array(Image.open(f'{D}/{n}.png').convert('RGBA')).astype(np.float32) / 255
THIN, TRIM0, TRIM1 = .45, 5., 11.
def curves(e, t, smile, rs):           # LDFace.cs と同じ式
    up0 = np.array(e['up']); lo0 = np.array(e['lo']); xa, xb = e['xa'], e['xb']
    lo = lo0 - rs * .35 * (lo0 - up0)
    X = np.arange(len(up0)); chord = lo[xa] + (lo[xb] - lo[xa]) * np.clip((X - xa) / (xb - xa), 0, 1)
    closed = chord + (lo - chord) * (1 - 2 * smile) - smile * .15 * (lo0 - up0)
    u = up0 + t * (closed - up0); lo = lo + t * smile * (closed - lo)
    return u, np.maximum(lo, u), up0, lo0
def sample(tex, sx, sy):
    h, w = tex.shape[:2]
    out = cv2.remap(tex, sx.astype(np.float32), sy.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    return out
def frag(e, mode, tex, t, smile, rs, off=(0, 0)):   # LDFaceLayer.shader と同じ処理
    h, w = e['h'], e['w']; u, lo, up0, lo0 = curves(e, t, smile, rs)
    px = np.tile(np.arange(w, dtype=np.float32), (h, 1)); py = np.arange(h, dtype=np.float32)[:, None] * np.ones((1, w))
    U, L, UP, LO = [np.tile(v[None, :], (h, 1)) for v in (u, lo, up0, lo0)]
    sx, sy, a = px.copy(), py.copy(), np.ones((h, w), np.float32)
    if mode in (0, 1): a = np.clip(py - U + .5, 0, 1) * np.clip(L - py + .5, 0, 1)
    if mode == 1: sx, sy = px - off[0], py - off[1]
    if mode == 2: sy = UP + (py - U) / (1 - THIN * t); a = 1 - t * np.clip(((U - py) - TRIM0) / (TRIM1 - TRIM0), 0, 1)
    if mode == 3: sy = py - (L - LO); a = np.full((h, w), 1 - smile * t)
    if mode == 4: sy = py - .5 * (U - UP); a = np.full((h, w), 1 - t)
    c = sample(tex, sx, sy); c[..., 3] *= a; return c
def eye_canvas(e, t, smile, rs, off=(0, 0)):
    out = np.zeros((e['h'], e['w'], 4), np.float32)
    for mode, k in enumerate(['white', 'iris', 'lash', 'lower', 'crease']):
        if k not in e['layers']: continue
        c = frag(e, mode, ld(f'eye_{k}_{e["name"]}'), t, smile, rs, off)
        if mode == 2: lash = c; continue        # まつ毛は一番上(描画順)
        a = c[..., 3:]; out[..., :3] = c[..., :3] * a + out[..., :3] * (1 - a); out[..., 3:] = a + out[..., 3:] * (1 - a)
    a = lash[..., 3:]; out[..., :3] = lash[..., :3] * a + out[..., :3] * (1 - a); out[..., 3:] = a + out[..., 3:] * (1 - a)
    return out
tiles = []
for t, sm, rs in [(0, 0, 0), (.5, 0, 0), (1, 0, 0), (1, 1, .3)]:
    row = []
    for e in J['eyes']:
        c = eye_canvas(e, t, sm, rs)
        bg = np.ones((e['h'], e['w'], 3), np.float32) * np.array([.98, .9, .85])
        img = c[..., :3] * c[..., 3:] + bg * (1 - c[..., 3:])
        row.append(cv2.resize((img * 255).astype(np.uint8), (e['w'] * 3, e['h'] * 3), interpolation=cv2.INTER_NEAREST)[:261, :321])
    tiles.append(np.concatenate([np.pad(r, ((0, 261 - r.shape[0]), (0, 321 - r.shape[1]), (0, 0)), constant_values=255) for r in row], 1))
Image.fromarray(np.concatenate(tiles, 0)).save('/tmp/sim.png'); print('ok')
