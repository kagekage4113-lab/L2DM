"""体の骨の形(LD_claude/Rig/設計.md の3章)。Unity の LDRigBones.cs と同じ中身(同じかは unity_check/rig_core_check.sh で比べる)。

座標は元絵の画素(y は下向き)。回転はラジアン、正は画面で時計回り。
可動域の「度」は人の動きの向き(腕・脚の付け根は外へが正、肘・膝は曲げるが正、手首は親指側が正、足首はつま先が外へが正、
首・頭・背骨は画面で時計回りが正)。画面の回転へ直すのは Skeleton.to_image。
"""
import math
from dataclasses import dataclass, field, replace
from typing import List, Optional

HINGE, ARC = 0, 1   # 突き合わせ、しなり


@dataclass(frozen=True)
class BendSetting:
    """曲げ方。長さは関節の太さの半分の倍。length は突き合わせなら片側、しなりなら円弧の全体"""
    bend: int = HINGE
    round: float = .5
    squeeze: float = 1.
    length: float = 2.
    child_on_top: bool = True
    full: float = 0.   # 突き合わせ: 深く曲げた時に外側の肉をふくらませる量(太さの半分の倍。0 で無し)


@dataclass(frozen=True)
class Kind:
    name: str
    parent: Optional[str]
    paired: bool
    rot: tuple       # 画面の中(方法A)の可動域(度)
    flex: tuple      # 奥・手前(方法B/C、素材がある時だけ)の可動域(度)
    outward: int     # 正の角度が、画面の左側の骨で時計回り(+1)か反時計回り(-1)か
    bend: BendSetting


def _k(name, parent, paired, r0, r1, f0, f1, outward, b, rnd, sq, ln, top, full=0.):
    return Kind(name, parent, paired, (r0, r1), (f0, f1), outward, BendSetting(b, rnd, sq, ln, top, full))


# 親が先に来る順。背骨の ±20 度は Spine と Chest で、首の ±30 度は Neck と Head で半分ずつ受け持つ
KINDS = [
    _k('Hips', None, False, 0, 0, 0, 0, 1, HINGE, 0, 1, 1, True),
    _k('Spine', 'Hips', False, -10, 10, 0, 15, 1, ARC, 0, 1, 2, True),
    _k('Chest', 'Spine', False, -10, 10, 0, 15, 1, ARC, 0, 1, 2, True),
    _k('UpperChest', 'Chest', False, 0, 0, 0, 0, 1, ARC, 0, 1, 2, True),
    _k('Neck', 'UpperChest', False, -15, 15, -12, 17, 1, ARC, 0, 1, 2, True),
    _k('Head', 'Neck', False, -15, 15, -13, 18, 1, ARC, 0, 1, 2, True),
    _k('Eye', 'Head', True, 0, 0, 0, 0, 1, HINGE, 0, 1, 1, True),
    _k('Shoulder', 'UpperChest', True, -5, 15, 0, 0, 1, HINGE, 1, 1, 2, True),
    _k('UpperArm', 'Shoulder', True, -40, 100, 0, 40, 1, HINGE, 1, 1, 2, True),
    _k('LowerArm', 'UpperArm', True, -5, 135, 0, 0, -1, HINGE, .5, 1, 3, True),
    _k('Hand', 'LowerArm', True, -35, 20, 0, 0, -1, HINGE, 0, 1, 1, True),
    _k('UpperLeg', 'Hips', True, -15, 45, 0, 90, 1, HINGE, 1, 1, 2, True),
    _k('LowerLeg', 'UpperLeg', True, 0, 140, 0, 130, 1, HINGE, 1.2, 1, 3, False, .5),
    _k('Foot', 'LowerLeg', True, -20, 20, -30, 30, 1, HINGE, .5, 1, 1, True),
    _k('Toes', 'Foot', True, 0, 0, 0, 0, 1, HINGE, 0, 1, 1, True),
]
_BY = {k.name: k for k in KINDS}


def all_names() -> List[str]:
    """HumanBodyBones の名前を、親が先に来る順で"""
    o = []
    for k in KINDS:
        o += ['Left' + k.name, 'Right' + k.name] if k.paired else [k.name]
    return o


def kind_name(bone):
    """左右を外した種類の名前と、左右(-1 = Left、+1 = Right、0 = 無し)"""
    if bone.startswith('Left'):
        return bone[4:], -1
    if bone.startswith('Right'):
        return bone[5:], 1
    return bone, 0


def kind(bone) -> Optional[Kind]:
    n, side = kind_name(bone)
    k = _BY.get(n)
    return k if k is not None and k.paired == (side != 0) else None


def parent(bone) -> Optional[str]:
    k = kind(bone)
    if k is None or k.parent is None:
        return None
    side = kind_name(bone)[1]
    return ('Left' if side < 0 else 'Right') + k.parent if _BY[k.parent].paired else k.parent


@dataclass
class Bone:
    """骨1本(rig.json の bones と同じ中身)。limits は人の動きの向きの度"""
    name: str
    head: tuple
    tail: tuple
    width: float
    parent: Optional[str] = None
    limits: Optional[tuple] = None
    estimated: bool = False
    confidence: float = 1.
    flip: bool = False
    params: list = field(default_factory=list)

    def __post_init__(self):
        if self.parent is None:
            self.parent = parent(self.name)
        if self.limits is None:
            k = kind(self.name)
            self.limits = k.rot if k else (0, 0)


class Skeleton:
    """骨の集まり。親が無い時は、その上の標準の親へつなぐ"""

    def __init__(self, bones):
        names = [b.name for b in bones]
        if len(set(names)) != len(names):
            raise ValueError('同じ名前の骨があります')
        par = {}
        for b in bones:
            p = b.parent or parent(b.name)
            while p is not None and p not in names:
                p = parent(p)
            par[b.name] = p
        order, done = [], set()
        while len(order) < len(bones):
            before = len(order)
            for b in bones:
                if b.name not in done and (par[b.name] is None or par[b.name] in done):
                    order.append(b)
                    done.add(b.name)
            if len(order) == before:
                raise ValueError('骨の親子が輪になっています')
        self.bones = order
        self.index = {b.name: i for i, b in enumerate(order)}
        self.parent = [self.index[par[b.name]] if par[b.name] else -1 for b in order]
        self.sign = [self._sign(b) for b in order]

    def __getitem__(self, name) -> Bone:
        return self.bones[self.index[name]]

    def _sign(self, b):
        k = kind(b.name)
        f = -1 if b.flip else 1
        if k is None or not k.paired:
            return f
        return -f * k.outward * self.image_side(b)

    def image_side(self, b):
        """骨が画面のどちら側にあるか(-1 = 左、+1 = 右、0 = 左右の無い骨)。対になる骨と比べ、無ければ名前で決める"""
        k = kind(b.name)
        if k is None or not k.paired:
            return 0
        side = kind_name(b.name)[1]
        o = self.index.get(('Right' if side < 0 else 'Left') + k.name)
        if o is not None and self.bones[o].head[0] != b.head[0]:
            return -1 if b.head[0] < self.bones[o].head[0] else 1
        return -side

    def to_image(self, name, degrees):
        """人の動きの向きの度を可動域で止めて、画面の回転(ラジアン)にする"""
        i = self.index[name]
        lo, hi = sorted(self.bones[i].limits)
        return math.radians(min(max(degrees, lo), hi) * self.sign[i])

    def pose(self, rot, dx=0., dy=0.):
        """rot: {骨の名前: 親に比べた回転(ラジアン、画面の時計回りが正)}。骨ごとの (今の関節の点, 先の点, 骨の向きの回転) を返す"""
        out = {}
        for i, b in enumerate(self.bones):
            p = self.parent[i]
            if p < 0:
                h, w = (b.head[0] + dx, b.head[1] + dy), 0.
            else:
                ph, _, w = out[self.bones[p].name]
                ox, oy = b.head[0] - self.bones[p].head[0], b.head[1] - self.bones[p].head[1]
                c, s = math.cos(w), math.sin(w)
                h = (ph[0] + c * ox - s * oy, ph[1] + s * ox + c * oy)
            w += rot.get(b.name, 0.)
            c, s = math.cos(w), math.sin(w)
            tx, ty = b.tail[0] - b.head[0], b.tail[1] - b.head[1]
            out[b.name] = (h, (h[0] + c * tx - s * ty, h[1] + s * tx + c * ty), w)
        return out
