"""自動リギングの結果を JSON にする(Unity の LDAutoRigData.cs が読む形)。

ファイル名は autorig_<部品名>.json。Layout フォルダに平らに置く
(ld.py の install は Layout の中のファイルを1段だけコピーするので、サブフォルダにしない)。

点の列は [x0, y0, x1, y1, ...] の平らな配列(Unity の JsonUtility が入れ子の配列を読めないため)。
座標はすべて「画像ローカル」: その部品の PNG(Parts/<部品名>.png)の左上が原点、右が +X、下が +Y、単位 px。
画素 (i, j) の中心は (i + 0.5, j + 0.5)。

同じ画像かどうかの確認:
  width / height と alphaHash(アルファ値だけを、左上から行ごとに並べたバイト列の FNV-1a 32bit)。
  Unity 側も同じ計算をして、違えば今まで通りの動き(直線の毛束)に戻す。
"""
import json

import numpy as np

SCHEMA_VERSION = 1


def alpha_hash(alpha_u8):
    """FNV-1a 32bit。alpha_u8: (H, W) uint8、行 0 が画像の上端。"""
    a = np.ascontiguousarray(np.asarray(alpha_u8, np.uint8)).ravel()
    h = 0x811C9DC5
    # numpy で速く: 1バイトずつの式 h = (h ^ b) * 16777619 mod 2^32 をそのまま回す(4万画素程度なら十分速い)
    for b in a.tobytes():
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


def _r(v, n=3):
    return round(float(v), n)


def _flat(pts):
    """[[x, y], ...] → [x0, y0, x1, y1, ...](Unity の JsonUtility は入れ子の配列を読めないので平らにする)。"""
    return [_r(v) for p in pts for v in p]


def strand_to_dict(part, kind, res, sha256, alpha_u8, settings=None):
    w, h = res.width, res.height
    d = dict(
        schemaVersion=SCHEMA_VERSION,
        part=part,
        kind=kind,
        image=dict(width=int(w), height=int(h), sha256=sha256, alphaHash=int(alpha_hash(alpha_u8)), alphaThreshold=_r(res.threshold, 4)),
        coordinate='image_local_px_top_left',
        status=res.status,
        warnings=list(res.warnings),
        length=_r(res.length),
        fixedLength=_r(res.fixed_length),
        fixedSource=res.fixed_source,
        root=[_r(v) for v in res.root],
        tip=[_r(v) for v in res.tip],
        nodes=_flat(res.nodes),
        nodeS=[_r(v) for v in res.node_s],
        centerline=_flat(res.centerline),
        centerS=[_r(v) for v in res.s],
        halfLeft=[_r(v, 2) for v in res.half_left],
        halfRight=[_r(v, 2) for v in res.half_right],
    )
    if settings:
        d['settings'] = settings
    return d


def write(path, d):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, separators=(',', ':'))


def validate(d, width=None, height=None, ahash=None):
    """読み込み側と同じ確認を Python でも行う。問題が無ければ None、あれば理由の文字列。"""
    if not isinstance(d, dict):
        return 'JSON の形が違います'
    if d.get('schemaVersion') != SCHEMA_VERSION:
        return f"知らない版です(schemaVersion={d.get('schemaVersion')})"
    if d.get('status') == 'fallback':
        return '解析が「使わない」と判定しています(status=fallback)'
    img = d.get('image') or {}
    if width is not None and (img.get('width') != width or img.get('height') != height):
        return f"画像の大きさが違います(データ {img.get('width')}×{img.get('height')} / 絵 {width}×{height})"
    if ahash is not None and img.get('alphaHash') != ahash:
        return '絵が書き換わっています(透明度のハッシュが違う)'
    cl = d.get('centerline') or []
    if len(cl) < 4 or len(cl) % 2:
        return '中心線の点が足りません'
    a = np.asarray(cl, float).reshape(-1, 2)
    if not np.isfinite(a).all():
        return '中心線に数でない値があります'
    if np.hypot(*np.diff(a, axis=0).T).sum() < 1.0:
        return '中心線が短すぎます'
    return None


# ---------------------------------------------------------------- 奥行きのある布(LDMeshCloth.cs が読む)
CLOTH_SCHEMA_VERSION = 1


def cloth_to_dict(part, kind, alpha_u8, center_x, fixed_lines, status='ready', warnings=None, sha256='', threshold=0.1):
    """autocloth_<部品名>.json の中身。fixed_lines: 画像ローカル px の折れ線のリスト(線より上は固定)。
    点は平らな配列 fixedPoints と、線ごとの点の数 fixedCounts で渡す(JsonUtility が入れ子の配列を読めないため)。"""
    h, w = np.asarray(alpha_u8).shape
    lines = [np.asarray(L, float) for L in fixed_lines]
    return dict(
        schemaVersion=CLOTH_SCHEMA_VERSION,
        part=part,
        kind=kind,
        image=dict(width=int(w), height=int(h), sha256=sha256, alphaHash=int(alpha_hash(alpha_u8)), alphaThreshold=_r(threshold, 4)),
        coordinate='image_local_px_top_left',
        status=status,
        warnings=list(warnings or []),
        centerX=_r(center_x),
        fixedCounts=[int(len(L)) for L in lines],
        fixedPoints=[_r(v) for L in lines for p in L for v in p],
    )


def legs_to_dict(legs, source):
    """脚との接触に使う脚の縁(autocloth の任意の項目。無くても今まで通り読める)。
    legs: 脚ごとの dict(y[], left[], right[])。この部品の画像ローカル px。画面左の脚から。
    平らな配列 legPoints(行ごとに y, 左の縁, 右の縁)と、脚ごとの行の数 legCounts。"""
    return dict(legSource=source,
                legCounts=[int(len(L['y'])) for L in legs],
                legPoints=[_r(v) for L in legs for t in zip(L['y'], L['left'], L['right']) for v in t])


def legs_from_dict(d):
    cnt = d.get('legCounts') or []; pts = d.get('legPoints') or []
    if len(cnt) != 2 or any(c < 2 for c in cnt) or sum(cnt) * 3 != len(pts):
        return None
    out, i = [], 0
    for c in cnt:
        a = np.asarray(pts[i * 3:(i + c) * 3], float).reshape(c, 3); i += c
        out.append(dict(y=a[:, 0], left=a[:, 1], right=a[:, 2]))
    return out


def validate_cloth(d, width=None, height=None, ahash=None):
    if not isinstance(d, dict):
        return 'JSON の形が違います'
    if d.get('schemaVersion') != CLOTH_SCHEMA_VERSION:
        return f"知らない版です(schemaVersion={d.get('schemaVersion')})"
    if d.get('status') == 'fallback':
        return '解析が「使わない」と判定しています(status=fallback)'
    img = d.get('image') or {}
    if width is not None and (img.get('width') != width or img.get('height') != height):
        return f"画像の大きさが違います(JSON {img.get('width')}×{img.get('height')} / 今 {width}×{height})"
    if ahash is not None and img.get('alphaHash') != ahash:
        return '画像の透明度が JSON を作った時と違います(絵が描き直された?)'
    cnt = d.get('fixedCounts') or []; pts = d.get('fixedPoints') or []
    if any(c < 2 for c in cnt) or sum(cnt) * 2 != len(pts):
        return '固定線の点の数が合いません'
    lc = d.get('legCounts') or []; lp = d.get('legPoints') or []
    if (lc or lp) and (len(lc) != 2 or any(c < 2 for c in lc) or sum(lc) * 3 != len(lp)):
        return '脚の縁の点の数が合いません'
    return None
