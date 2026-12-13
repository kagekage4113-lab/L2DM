# ID 00 座標検証 Openeko / hair_side_R

判定: **合格**

## 再現コマンド(L2DM のルートで)

```
python ld/tools/check_rig_coords.py --char Openeko --part hair_side_R --out /root/work/out3/Openeko/00-hair_side_R
```

## 入力
| 種類 | 場所 | SHA-256 |
|---|---|---|
| part_png | chars/Openeko/out/unity/Parts/hair_side_R.png | 6c8f277b5a4831a9… |
| layer_png | chars/Openeko/out/layers/hair_side_R.png | ac81be303e76ac68… |
| rough_layout | chars/Openeko/out/unity/Layout/rough_layout.json | a570b42f57b78106… |
| ld_rig | chars/Openeko/out/unity/Layout/ld_rig.json | 40437084ede5a23f… |

## 画像と配置
- 全体 1369×1149、layers の画像 1369×1149、切り抜き 152×163
- 切り抜きの中の絵がある範囲(閾値 0.1): (3, 3, 149, 160)、透明な割合 0.5772
- 切り抜きの余白(左・上・右・下、切り抜き時の閾値 0.004): [2, 2, 2, 2] px
- 配置: x=770 y=332 scale=1.0 flip=False order=180 parent=head
- 親子: BuildAvatar: HeadPivot の子(item.parent=head)。LD メニュー4で <名前>_Pivot(ld_rig の pivot の位置)を間にはさむ
- 体の支点(全体画像 px): {'body': [684.0, 658.44], 'neck': [684.0, 496.44], 'head': [684.0, 467.28], 'face': [684.0, 316.0]}
- ld_rig の髪の設定: {"name": "hair_side_R", "pivot": [854.0519262981575, 339.0], "amb": 2.0, "grav": 0.45, "inertia": 0.05, "phase": 2.6}

## 座標の決まり(実ファイルで確認)
- 切り抜き: `ld/ld.py` export_unity の crop_save。絵の外接枠を2px広げた **左上** を item.x / item.y に書く(中心ではない)。
- Unity の位置: `OpenekoBuildAvatar.cs` の Px(x, y) = ((x − W/2)/100, (H/2 − y)/100)。GameObject は Px(item.x + w·scale/2, item.y + h·scale/2) に置く。**上下の反転はここ一回だけ**。
- Sprite: `OpenekoSpriteImport.cs` で pivot = 中央、PPU = 100、FullRect。画像ローカル (u, v) → Sprite ローカル ((u − w/2)/100, (h/2 − v)/100)。flip は X の符号、scale は localScale。
- 親につなぐ時は SetParent(parent, true)(見た目の位置を保つ)ので、親の拡縮は二重にかからない。

## 根元の候補
| 出どころ | 全体画像 px | 画像ローカル px | 画像の中 | 絵の上 | メモ |
|---|---|---|---|---|---|
| ld_rig.json hair.pivot | [854.052, 339.0] | [84.052, 7.0] | ○ | ○ |  |
| マスクの上端(切り口)の中央 | [856.033, 335.0] | [86.033, 3.0] | ○ | ○ |  |
| LDSwayBend の anchor 未設定時(絵の上端の中央) | [846.0, 332.0] | [76.0, 0.0] | ○ | × | 透明な所(最寄りの絵まで 3.5 px) |

## 往復誤差(全体画像の px)
| 点 | 画像ローカル | 全体画像 | Unity ワールド | 画像→全体→画像 | 画像→Unity→全体→画像 | 2つの式の差 |
|---|---|---|---|---|---|---|
| 左上の画素中心 | [0.5, 0.5] | [770.5, 332.5] | [0.86, 2.42] | 0.0e+00 | 1.4e-14 | 0.0e+00 |
| 右上の画素中心 | [151.5, 0.5] | [921.5, 332.5] | [2.37, 2.42] | 0.0e+00 | 1.4e-14 | 0.0e+00 |
| 左下の画素中心 | [0.5, 162.5] | [770.5, 494.5] | [0.86, 0.8] | 0.0e+00 | 0.0e+00 | 0.0e+00 |
| 右下の画素中心 | [151.5, 162.5] | [921.5, 494.5] | [2.37, 0.8] | 0.0e+00 | 0.0e+00 | 0.0e+00 |
| 中央 | [76.0, 81.5] | [846.0, 413.5] | [1.615, 1.61] | 0.0e+00 | 0.0e+00 | 0.0e+00 |
| 根元: ld_rig.json hair.pivot | [84.052, 7.0] | [854.052, 339.0] | [1.69552, 2.355] | 1.4e-14 | 2.0e-14 | 0.0e+00 |
| 根元: マスクの上端(切り口)の中央 | [86.033, 3.0] | [856.033, 335.0] | [1.71533, 2.395] | 1.4e-14 | 3.2e-14 | 0.0e+00 |
| 根元: LDSwayBend の anchor 未設定時(絵の上端の中央) | [76.0, 0.0] | [846.0, 332.0] | [1.615, 2.425] | 0.0e+00 | 2.8e-14 | 0.0e+00 |

最大 3.18e-14 px(目標 0.5 px 以下)

## マスクの重なり(全体画像のアルファ と 切り抜きを戻したアルファ)
| 比べ方 | IoU | 一致 | 全体だけ | 切り抜きだけ | 不一致 |
|---|---|---|---|---|---|
| 閾値 0.1 | 1.0 | 10475 | 0 | 0 | 0 |
| 閾値 0.004(切り抜き時) | 1.0 | 10980 | 0 | 0 | 0 |
| 閾値 0.1・X を +1px ずらす(メモリ上) | 0.933549 | 10115 | 360 | 360 | 720 |

- アルファの値そのもの: 差の最大 0、違う画素 0
- 切り抜きの枠の外にある絵(全体画像側): 0 画素
- 1px ずらしを検出: できた

## 合成した配置での試験(実素材の確認とは別)
レイアウトで scale・flip を使っているパーツ: なし。式だけを、拡大・反転を numpy で直接作った正解と比べた。

| scale | flip | 不一致画素 | 往復誤差の最大 px |
|---|---|---|---|
| 1.0 | True | 0 | 0.0e+00 |
| 2.0 | False | 0 | 2.8e-14 |
| 2.0 | True | 0 | 2.8e-14 |
| 3.0 | True | 0 | 4.3e-14 |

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

