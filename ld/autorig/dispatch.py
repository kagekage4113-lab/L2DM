"""揺れ物の部品を、性質(Gemini が画像と一緒に付ける説明)と形だけから、どの処理に回すか決める。

キャラ名では分けない。初めて見るキャラ・初めて見る部品名でも、次の順で決める:
  1. spec.json の sway[].part(決まった語: tie / skirt / cape など)が分かれば、それで決める
  2. 分からなければ、label と desc(Gemini の説明文)に、動き方を表す語があるかで決める
  3. それも無ければ、形で決める。顔の枠が分かるときは、まず大きさ(顔の幅を 1 とした部品の幅)と
     高さ(顔の下端から部品の上端までを、顔の高さを 1 として測る)を使う。分からないときや、
     大きさだけでは決まらないときは、縦横の比と、上の端の幅と下の端の幅の比で決める
動き方は品目ではなく「垂れる細いもの(先が自由に揺れる)」「広がる布(上の線で留まり、裾が揺れる)」
「肩で留まる布」の三つに分ける。品目が増えても、この三つのどれかに入れれば同じ処理が使える。
"""
from dataclasses import dataclass, field

import numpy as np

from .mask import components

# 動き方の種類
HANGING = 'hanging'          # 垂れる細いもの: ネクタイ、リボンの端、紐、房など → parts/tie.py
FLARED = 'flared_cloth'      # 広がる布: スカート、すそ、エプロンなど → parts/skirt.py
SHOULDER = 'shoulder_cloth'  # 肩で留まる布: ケープ、マント、肩掛けなど → parts/shoulder.py(ロードマップ ID 16)

# 1. spec.json の part の決まった語
PART_WORDS = {
    'tie': HANGING, 'ribbon': HANGING, 'string': HANGING, 'tassel': HANGING,
    'skirt': FLARED, 'apron': FLARED, 'hem': FLARED,
    'cape': SHOULDER, 'cloak': SHOULDER, 'mantle': SHOULDER,
}
# 2. 説明文の語(動き方を表す語。先に見つかった方ではなく、数の多い方を取る)
DESC_WORDS = {
    HANGING: ('ネクタイ', 'タイ', 'リボン', '紐', 'ひも', '房', '垂れ', '帯の端', 'tie', 'ribbon'),
    FLARED: ('スカート', '裾', 'すそ', 'エプロン', 'フリル', 'プリーツ', 'skirt'),
    SHOULDER: ('ケープ', 'マント', '肩掛け', 'ショール', 'cape', 'cloak'),
}


@dataclass
class Choice:
    kind: str
    by: str                      # 'part' / 'desc' / 'shape'
    status: str = 'ready'
    reasons: list = field(default_factory=list)
    shape: dict = field(default_factory=dict)


# 顔の大きさを物差しにした形の決まり(画像の大きさが違っても同じ答えになるように、顔に対する比で決める)
WIDE_CLOTH_FACE = 1.3      # 部品の幅が顔の幅のこれ以上 → 布(広がる布か、肩で留まる布)
THIN_FACE = 1.0            # 部品の幅が顔の幅のこれ以下 → 垂れる細いもの
SHOULDER_TOP_FACE = 0.6    # 布の上端が、顔の下端から顔の高さのこれ未満の所にある → 肩で留まる布


def shape_facts(alpha, threshold=0.1, face_box=None):
    a = np.asarray(alpha).astype(np.float32) / 255.0 > threshold
    if not a.any():
        return None
    ys, xs = np.nonzero(a)
    h = ys.max() - ys.min() + 1; w = xs.max() - xs.min() + 1
    rows = np.flatnonzero(a.any(1))
    band = max(1, int(round(0.15 * len(rows))))
    width_of = lambda r: float(np.mean([np.count_nonzero(a[y]) for y in r]))
    top_w = width_of(rows[:band]); bot_w = width_of(rows[-band:])
    # 下の 4 割が、離れた幾つかの帯に分かれているか(リボンの両端・房など。スカートの裾は 1 枚でつながっている)
    low = a.copy(); low[:rows[0] + int(0.6 * len(rows))] = False
    lab, sizes = components(low) if low.any() else (None, [])
    tails = sum(1 for n in sizes if n >= 0.08 * max(1, sum(sizes)))
    f = dict(height=int(h), width=int(w), aspect=round(h / w, 3), top_width=round(top_w, 1),
             bottom_width=round(bot_w, 1), spread=round(bot_w / max(1.0, top_w), 3), lower_bands=int(tails))
    if face_box is not None:
        fx0, fy0, fx1, fy1 = [float(v) for v in face_box]
        fw = max(1.0, fx1 - fx0 + 1); fh = max(1.0, fy1 - fy0 + 1)
        f['width_face'] = round(w / fw, 3)
        f['top_below_face'] = round((ys.min() - fy1) / fh, 3)
    return f


def _finish(c):
    return c


def choose(entry, alpha=None, face_box=None):
    return _finish(_choose(entry, alpha, face_box))


def _choose(entry, alpha=None, face_box=None):
    """entry: spec.json の sway の一件(part / label / desc)。alpha: 部品のアルファ(形で決めるときに使う)。
    face_box: 同じ座標の顔の枠 (x0, y0, x1, y1)。部品のアルファがキャンバス全体のときだけ渡す。"""
    entry = entry or {}
    part = str(entry.get('part') or '').strip().lower()
    sf = shape_facts(alpha, face_box=face_box) if alpha is not None else None
    if part in PART_WORDS:
        return Choice(PART_WORDS[part], 'part', reasons=[f"part の語 '{part}'"], shape=sf or {})
    text = f"{entry.get('label', '')} {entry.get('desc', '')}".lower()
    counts = {k: sum(text.count(w.lower()) for w in ws) for k, ws in DESC_WORDS.items()}
    best = max(counts.values())
    if best > 0:
        tops = [k for k, v in counts.items() if v == best]
        if len(tops) == 1:
            return Choice(tops[0], 'desc', reasons=[f'説明文の語の数 {counts}'], shape=sf or {})
    if sf is None:
        return Choice(FLARED, 'shape', 'review', ['part も説明文も分からず、形も見られません'])
    # 3a. 大きさ: 顔の幅に比べて広い部品は布、細い部品は垂れ物。布は、上端が首の近くなら肩で留まる布
    if 'width_face' in sf:
        wf, tb = sf['width_face'], sf['top_below_face']
        if wf >= WIDE_CLOTH_FACE:
            kind = SHOULDER if tb < SHOULDER_TOP_FACE else FLARED
            return Choice(kind, 'shape', 'ready', [f"大きさ: 幅が顔の {wf} 倍、上端が顔の下端から顔の高さの {tb} 倍の所"], sf)
        if wf <= THIN_FACE:
            return Choice(HANGING, 'shape', 'ready', [f"大きさ: 幅が顔の {wf} 倍(細い)"], sf)
    # 3b. 形: 縦に長く、下へあまり広がらない → 垂れる細いもの。下へ広がる → 広がる布
    if sf['lower_bands'] >= 2:
        return Choice(HANGING, 'shape', 'ready', [f"形: 下の方が {sf['lower_bands']} 本の帯に分かれている(尾のある垂れ物)"], sf)
    if sf['aspect'] >= 1.2 and sf['spread'] < 1.8:
        kind = HANGING
    else:
        kind = FLARED
    status = 'review' if 0.9 <= sf['aspect'] <= 1.5 and 1.3 <= sf['spread'] <= 2.2 else 'ready'
    return Choice(kind, 'shape', status, [f"形: 縦横比 {sf['aspect']}、上下の幅の比 {sf['spread']}"], sf)
