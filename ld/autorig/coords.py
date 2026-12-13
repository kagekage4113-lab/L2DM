"""座標変換(パーツ画像 ⇔ 全体画像 ⇔ Unity)。キャラ名では分岐しない。

決まり(企画書「データの受け渡し」2):
- 画像ローカル: 切り抜きPNGの左上が原点、右 +X、下 +Y、単位 px。画素 (i, j) の中心は (i+0.5, j+0.5)。
- 全体画像(canvas): 元の立ち絵の左上が原点。rough_layout.json の item.x / item.y は切り抜きの左上(ld.py export_unity の crop_save)。
- Unity ワールド: OpenekoBuildAvatar.Px と同じ。X = (cx - W/2) / PPU、Y = (H/2 - cy) / PPU。上下反転はここ一回だけ。
- Unity ローカル(Sprite): pivot は中央(OpenekoSpriteImport の SpriteAlignment.Center)、PPU 100。
  Sprite の px は左下原点なので、画像ローカル (u, v) → Sprite px (u, h - v) → ローカル ((u - w/2)/PPU, (h/2 - v)/PPU)。
  flip(SpriteRenderer.flipX)はローカル X の符号を反転。scale は GameObject の localScale(親の拡縮はここに含めない)。
"""
from dataclasses import dataclass

PPU_DEFAULT = 100.0


@dataclass(frozen=True)
class Placement:
    """1つのパーツの置き方。rough_layout.json の item と画像の大きさから作る。"""
    name: str
    x: float          # 切り抜きの左上(全体画像 px)
    y: float
    w: int            # 切り抜きの幅・高さ(px)
    h: int
    canvas_w: float
    canvas_h: float
    scale: float = 1.0
    flip: bool = False
    ppu: float = PPU_DEFAULT

    # ---- 画像ローカル ⇔ 全体画像 ----
    def img_to_canvas(self, u, v):
        uu = (self.w - u) if self.flip else u
        return self.x + self.scale * uu, self.y + self.scale * v

    def canvas_to_img(self, cx, cy):
        uu = (cx - self.x) / self.scale
        v = (cy - self.y) / self.scale
        return ((self.w - uu) if self.flip else uu), v

    # ---- 全体画像 ⇔ Unity ワールド(Avatar の root が原点・回転なしのとき) ----
    def canvas_to_world(self, cx, cy):
        return (cx - self.canvas_w / 2.0) / self.ppu, (self.canvas_h / 2.0 - cy) / self.ppu

    def world_to_canvas(self, wx, wy):
        return wx * self.ppu + self.canvas_w / 2.0, self.canvas_h / 2.0 - wy * self.ppu

    # ---- 画像ローカル ⇔ Unity の Sprite ローカル(localScale を掛ける前) ----
    def img_to_local(self, u, v):
        lx = (u - self.w / 2.0) / self.ppu
        ly = (self.h / 2.0 - v) / self.ppu
        return (-lx if self.flip else lx), ly

    def local_to_img(self, lx, ly):
        lx = -lx if self.flip else lx
        return lx * self.ppu + self.w / 2.0, self.h / 2.0 - ly * self.ppu

    # ---- Unity: GameObject の位置(OpenekoBuildAvatar と同じ式) ----
    def object_world_position(self):
        return self.canvas_to_world(self.x + self.w * self.scale / 2.0, self.y + self.h * self.scale / 2.0)

    def local_to_world(self, lx, ly):
        ox, oy = self.object_world_position()
        return ox + self.scale * lx, oy + self.scale * ly

    def world_to_local(self, wx, wy):
        ox, oy = self.object_world_position()
        return (wx - ox) / self.scale, (wy - oy) / self.scale


def placement_from_layout(layout, part_name, w, h, ppu=PPU_DEFAULT):
    """rough_layout.json(dict)から、指定パーツの Placement を作る。無ければ KeyError(理由つき)。"""
    items = [it for it in layout.get('items', []) if it.get('name') == part_name or it.get('png') == part_name]
    if not items:
        raise KeyError(f'{part_name}: rough_layout.json の items にありません')
    it = items[0]
    sc = float(it.get('scale', 1.0) or 1.0)
    if sc <= 0:
        raise ValueError(f'{part_name}: scale が 0 以下です ({sc})')
    return Placement(name=part_name, x=float(it['x']), y=float(it['y']), w=int(w), h=int(h),
                     canvas_w=float(layout['canvasW']), canvas_h=float(layout['canvasH']),
                     scale=sc, flip=bool(it.get('flip', False)), ppu=ppu), it
