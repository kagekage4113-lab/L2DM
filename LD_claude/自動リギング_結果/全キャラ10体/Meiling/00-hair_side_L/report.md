# ID 00 座標検証 Meiling / hair_side_L

判定: **合格**

## 再現コマンド(L2DM のルートで)

```
python ld/tools/check_rig_coords.py --char Meiling --part hair_side_L --out /root/work/out3/Meiling/00-hair_side_L
```

## 入力
| 種類 | 場所 | SHA-256 |
|---|---|---|
| part_png | chars/Meiling/out/unity/Parts/hair_side_L.png | eb1dbca1fc2d190b… |
| layer_png | chars/Meiling/out/layers/hair_side_L.png | 2a7cb7d6e79332f0… |
| rough_layout | chars/Meiling/out/unity/Layout/rough_layout.json | 350efd99c2a25b11… |
| ld_rig | chars/Meiling/out/unity/Layout/ld_rig.json | 08632aacecdd6b49… |

## 画像と配置
- 全体 864×1152、layers の画像 864×1152、切り抜き 53×222
- 切り抜きの中の絵がある範囲(閾値 0.1): (2, 3, 51, 219)、透明な割合 0.5519
- 切り抜きの余白(左・上・右・下、切り抜き時の閾値 0.004): [2, 2, 2, 2] px
- 配置: x=338 y=251 scale=1.0 flip=False order=180 parent=head
- 親子: BuildAvatar: HeadPivot の子(item.parent=head)。LD メニュー4で <名前>_Pivot(ld_rig の pivot の位置)を間にはさむ
- 体の支点(全体画像 px): {'body': [433.5, 645.4], 'neck': [433.5, 337.48], 'head': [433.5, 318.76], 'face': [433.5, 222.0]}
- ld_rig の髪の設定: {"name": "hair_side_L", "pivot": [359.890365448505, 254.0], "amb": 2.0, "grav": 0.45, "inertia": 0.05, "phase": 1.3}

## 座標の決まり(実ファイルで確認)
- 切り抜き: `ld/ld.py` export_unity の crop_save。絵の外接枠を2px広げた **左上** を item.x / item.y に書く(中心ではない)。
- Unity の位置: `OpenekoBuildAvatar.cs` の Px(x, y) = ((x − W/2)/100, (H/2 − y)/100)。GameObject は Px(item.x + w·scale/2, item.y + h·scale/2) に置く。**上下の反転はここ一回だけ**。
- Sprite: `OpenekoSpriteImport.cs` で pivot = 中央、PPU = 100、FullRect。画像ローカル (u, v) → Sprite ローカル ((u − w/2)/100, (h/2 − v)/100)。flip は X の符号、scale は localScale。
- 親につなぐ時は SetParent(parent, true)(見た目の位置を保つ)ので、親の拡縮は二重にかからない。

## 根元の候補
| 出どころ | 全体画像 px | 画像ローカル px | 画像の中 | 絵の上 | メモ |
|---|---|---|---|---|---|
| ld_rig.json hair.pivot | [359.89, 254.0] | [21.89, 3.0] | ○ | ○ |  |
| マスクの上端(切り口)の中央 | [358.788, 254.0] | [20.788, 3.0] | ○ | ○ |  |
| LDSwayBend の anchor 未設定時(絵の上端の中央) | [364.5, 251.0] | [26.5, 0.0] | ○ | × | 透明な所(最寄りの絵まで 3.5 px) |

## 往復誤差(全体画像の px)
| 点 | 画像ローカル | 全体画像 | Unity ワールド | 画像→全体→画像 | 画像→Unity→全体→画像 | 2つの式の差 |
|---|---|---|---|---|---|---|
| 左上の画素中心 | [0.5, 0.5] | [338.5, 251.5] | [-0.935, 3.245] | 0.0e+00 | 0.0e+00 | 0.0e+00 |
| 右上の画素中心 | [52.5, 0.5] | [390.5, 251.5] | [-0.415, 3.245] | 0.0e+00 | 7.1e-15 | 0.0e+00 |
| 左下の画素中心 | [0.5, 221.5] | [338.5, 472.5] | [-0.935, 1.035] | 0.0e+00 | 0.0e+00 | 0.0e+00 |
| 右下の画素中心 | [52.5, 221.5] | [390.5, 472.5] | [-0.415, 1.035] | 0.0e+00 | 7.1e-15 | 0.0e+00 |
| 中央 | [26.5, 111.0] | [364.5, 362.0] | [-0.675, 2.14] | 0.0e+00 | 0.0e+00 | 0.0e+00 |
| 根元: ld_rig.json hair.pivot | [21.89, 3.0] | [359.89, 254.0] | [-0.7211, 3.22] | 1.4e-14 | 1.4e-14 | 0.0e+00 |
| 根元: マスクの上端(切り口)の中央 | [20.788, 3.0] | [358.788, 254.0] | [-0.73212, 3.22] | 1.1e-14 | 1.8e-14 | 0.0e+00 |
| 根元: LDSwayBend の anchor 未設定時(絵の上端の中央) | [26.5, 0.0] | [364.5, 251.0] | [-0.675, 3.25] | 0.0e+00 | 1.4e-14 | 0.0e+00 |

最大 1.78e-14 px(目標 0.5 px 以下)

## マスクの重なり(全体画像のアルファ と 切り抜きを戻したアルファ)
| 比べ方 | IoU | 一致 | 全体だけ | 切り抜きだけ | 不一致 |
|---|---|---|---|---|---|
| 閾値 0.1 | 1.0 | 5272 | 0 | 0 | 0 |
| 閾値 0.004(切り抜き時) | 1.0 | 5424 | 0 | 0 | 0 |
| 閾値 0.1・X を +1px ずらす(メモリ上) | 0.915002 | 5038 | 234 | 234 | 468 |

- アルファの値そのもの: 差の最大 0、違う画素 0
- 切り抜きの枠の外にある絵(全体画像側): 0 画素
- 1px ずらしを検出: できた

## 合成した配置での試験(実素材の確認とは別)
レイアウトで scale・flip を使っているパーツ: なし。式だけを、拡大・反転を numpy で直接作った正解と比べた。

| scale | flip | 不一致画素 | 往復誤差の最大 px |
|---|---|---|---|
| 1.0 | True | 0 | 0.0e+00 |
| 2.0 | False | 0 | 2.9e-14 |
| 2.0 | True | 0 | 2.9e-14 |
| 3.0 | True | 0 | 0.0e+00 |

## 欠損・空画像のとき
| 場合 | 期待どおり | 出たメッセージ |
|---|---|---|
| 画像なし | ○ | Test/hair_side_X: 画像がありません: /nonexistent/hair_side_X.png |
| 空画像 | ○ | Test/empty: 画像が空です(不透明な画素がありません): <一時フォルダ>/empty.png |
| キャラなし | ○ | NoSuchChar/hair_side_L: キャラの出力フォルダがありません: <L2DM>/chars/NoSuchChar/out |
| パーツなし | ○ | Reimu/no_such_part (Parts): 画像がありません: <L2DM>/chars/Reimu/out/unity/Parts/no_such_part.png |

## 確認図
- overlay.png … 重ね図(灰=一致、赤=全体画像だけ、青=切り抜きだけ、黄=切り抜きの枠、十字=根元候補)
- overlay_zoom.png … 根元まわりの拡大
- placement.png … 立ち絵の上に、戻した切り抜きの輪郭

## 既存データ
- chars/ の画像・JSON には書き込んでいない(出力先が chars/ の中だとエラーで止まる)。

