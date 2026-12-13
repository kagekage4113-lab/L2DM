"""髪の束ごとの動きの値を、絵の性質(長さ・太さ・頭の中での横の位置)だけから決める。

キャラ名・部品の番号・並び順では決めない。同じ絵からは毎回同じ値になり(乱数を使わない)、
絵全体を拡大・縮小しても同じ値になる(長さは顔の高さ、位置は前髪の土台の幅で割ってから使う)。

決め方(数値はこのファイルの MotionRules にまとめてあり、Unity 側では Inspector で触れる値にする想定):
  ・固有の揺れの速さ f = 基準の速さ × √(基準の長さ / 束の長さ)  … 振り子と同じく、長い束ほどゆっくり
  ・揺れの大きさ       = 基準の大きさ × (束の長さ / 基準の長さ)    … 長い束ほど大きく
  ・止まりやすさ ζ     = 基準 + 太さの割合 × 係数                  … 太い束ほど早く止まる
  ・遅れ τ             = 最大の遅れ × (横の位置 + 1) / 2           … 頭の左から右へ、動きが少しずつ伝わる
  ・待機中の揺れの位相 = 2π × 位相の幅 × 横の位置                   … 隣の束と少しずつずれる
"""
from dataclasses import dataclass, asdict

import numpy as np


@dataclass
class MotionRules:
    ref_length: float = 0.25        # 基準の長さ(顔の高さに対する割合)
    ref_freq_hz: float = 1.8        # 基準の長さの束の揺れの速さ
    freq_min_hz: float = 0.8
    freq_max_hz: float = 3.5
    ref_gain: float = 1.0           # 基準の長さの束の揺れの大きさ(頭の動きに対する倍率)
    gain_max: float = 2.0
    damping_base: float = 0.28
    damping_per_width: float = 0.25  # 太さ / 長さ が 1 増えるごとに足す
    damping_max: float = 0.6
    delay_max_s: float = 0.06       # 頭の端から端までで、動きが伝わるのにかかる時間
    idle_phase_span: float = 0.35   # 待機中の揺れ: 端から端で位相がこれだけ(周期の割合)ずれる


@dataclass
class StrandFacts:
    """絵から測る値だけ。名前は記録用で、値の計算には使わない。"""
    name: str
    length_rel: float       # 動く部分の長さ / 顔の高さ
    width_ratio: float      # 動く部分の平均の太さ / 動く部分の長さ
    x_rel: float            # 束の中央の横の位置。前髪の土台の左端 -1、中央 0、右端 +1


@dataclass
class StrandMotion:
    name: str
    freq_hz: float
    gain: float
    damping: float
    delay_s: float
    idle_phase: float       # ラジアン


def facts_from_masks(name, strand_mask, junction, face_height, head_x0, head_x1):
    """strand_mask: 束(キャンバス座標の真偽の配列)。junction: front_hair.junction の結果。
    face_height: 顔の高さ px(大きさをそろえる基準)。head_x0 / x1: 前髪の土台の左右の端 px。"""
    cols = np.arange(junction.x0, junction.x1)
    strong = np.interp(cols + 0.5, cols + 0.5, junction.strong)
    free_len = max(1.0, junction.tip_y - float(np.median(strong)))
    below = np.zeros_like(strand_mask)
    for k, x in enumerate(cols):
        # 平滑化の足し算の順で 1e-13 ほどずれても、切り上げの結果が変わらないようにする(左右反転で同じ値にするため)
        y0 = int(np.ceil(strong[k] - 1e-6))
        below[y0:, x] = strand_mask[y0:, x]
    area = float(below.sum())
    width = area / free_len
    ys, xs = np.nonzero(strand_mask)
    cx = float(xs.mean()) + 0.5
    half = max(1.0, (head_x1 - head_x0) / 2.0)
    x_rel = float(np.clip((cx - (head_x0 + head_x1) / 2.0) / half, -1.0, 1.0))
    return StrandFacts(name=name, length_rel=free_len / max(1.0, face_height), width_ratio=width / free_len, x_rel=x_rel)


def motion_from_facts(f: StrandFacts, r: MotionRules = MotionRules()):
    lr = max(1e-3, f.length_rel)
    freq = float(np.clip(r.ref_freq_hz * np.sqrt(r.ref_length / lr), r.freq_min_hz, r.freq_max_hz))
    gain = float(np.clip(r.ref_gain * lr / r.ref_length, 0.0, r.gain_max))
    damp = float(np.clip(r.damping_base + r.damping_per_width * f.width_ratio, 0.0, r.damping_max))
    delay = float(r.delay_max_s * (f.x_rel + 1.0) / 2.0)
    phase = float(2 * np.pi * r.idle_phase_span * f.x_rel)
    return StrandMotion(f.name, freq, gain, damp, delay, phase)


def head_angle(t, amp_deg=10.0, t_on=0.2, t_off=1.4, ramp=0.15):
    """比べるための頭の動き: 0.2 秒で 10° 傾け、1.4 秒で戻す(なめらかな立ち上がり)。"""
    def ss(u):
        u = np.clip(u, 0, 1); return u * u * (3 - 2 * u)
    return amp_deg * (ss((t - t_on) / ramp) - ss((t - t_off) / ramp))


def simulate(m: StrandMotion, fps=60.0, seconds=3.0, idle_deg=0.6, idle_hz=0.5, head=head_angle):
    """束の先の角度(頭に対する、度)の時間変化。頭の角加速度に、遅れ τ をつけて揺らされる減衰振動。
    これは比べるための簡単な模型で、Unity の OpenekoHair そのものではない。"""
    dt = 1.0 / fps
    n = int(round(seconds * fps)) + 1
    t = np.arange(n) * dt
    hd = head(t - m.delay_s)
    acc = np.gradient(np.gradient(hd, dt), dt)
    w = 2 * np.pi * m.freq_hz; z = m.damping
    th = 0.0; v = 0.0; out = np.zeros(n)
    for i in range(n):
        drive = -m.gain * acc[i] / (w * w)            # 頭が急に動くと、束は逆向きに遅れる
        target = drive + idle_deg * np.sin(2 * np.pi * idle_hz * t[i] + m.idle_phase)
        a = -w * w * (th - target) - 2 * z * w * v
        v += a * dt; th += v * dt                       # 半陰的オイラー(Unity 側の更新と同じ形)
        out[i] = th
    return t, out


def as_dict(x):
    return asdict(x)
