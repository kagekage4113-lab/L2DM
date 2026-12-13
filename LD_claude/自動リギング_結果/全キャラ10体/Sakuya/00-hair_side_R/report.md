# ID 00 座標検証 Sakuya / hair_side_R

判定: **合格**

## 再現コマンド(L2DM のルートで)

```
python ld/tools/check_rig_coords.py --char Sakuya --part hair_side_R --out /root/work/out3/Sakuya/00-hair_side_R
```

## 入力
| 種類 | 場所 | SHA-256 |
|---|---|---|
| part_png | chars/Sakuya/out/unity/Parts/hair_side_R.png | fcdf079d38247931… |
| layer_png | chars/Sakuya/out/layers/hair_side_R.png | e7561aed7cf05f17… |
| rough_layout | chars/Sakuya/out/unity/Layout/rough_layout.json | 64dddd0beda3a103… |
| ld_rig | chars/Sakuya/out/unity/Layout/ld_rig.json | beb0de52536a9b41… |

## 画像と配置
- 全体 864×1152、layers の画像 864×1152、切り抜き 108×216
- 切り抜きの中の絵がある範囲(閾値 0.1): (43, 3, 105, 214)、透明な割合 0.7418
- 切り抜きの余白(左・上・右・下、切り抜き時の閾値 0.004): [43, 2, 2, 2] px
- 配置: x=447 y=279 scale=1.0 flip=False order=180 parent=head
- 親子: BuildAvatar: HeadPivot の子(item.parent=head)。LD メニュー4で <名前>_Pivot(ld_rig の pivot の位置)を間にはさむ
- 体の支点(全体画像 px): {'body': [432.5, 736.9], 'neck': [432.5, 400.38], 'head': [432.5, 375.81], 'face': [432.5, 248.5]}
- ld_rig の髪の設定: {"name": "hair_side_R", "pivot": [526.515, 286.0], "amb": 2.0, "grav": 0.45, "inertia": 0.05, "phase": 2.6}

## 座標の決まり(実ファイルで確認)
- 切り抜き: `ld/ld.py` export_unity の crop_save。絵の外接枠を2px広げた **左上** を item.x / item.y に書く(中心ではない)。
- Unity の位置: `OpenekoBuildAvatar.cs` の Px(x, y) = ((x − W/2)/100, (H/2 − y)/100)。GameObject は Px(item.x + w·scale/2, item.y + h·scale/2) に置く。**上下の反転はここ一回だけ**。
- Sprite: `OpenekoSpriteImport.cs` で pivot = 中央、PPU = 100、FullRect。画像ローカル (u, v) → Sprite ローカル ((u − w/2)/100, (h/2 − v)/100)。flip は X の符号、scale は localScale。
- 親につなぐ時は SetParent(parent, true)(見た目の位置を保つ)ので、親の拡縮は二重にかからない。

## 根元の候補
| 出どころ | 全体画像 px | 画像ローカル px | 画像の中 | 絵の上 | メモ |
|---|---|---|---|---|---|
| ld_rig.json hair.pivot | [526.515, 286.0] | [79.515, 7.0] | ○ | ○ |  |
| マスクの上端(切り口)の中央 | [530.801, 282.0] | [83.801, 3.0] | ○ | ○ |  |
| LDSwayBend の anchor 未設定時(絵の上端の中央) | [501.0, 279.0] | [54.0, 0.0] | ○ | × | 透明な所(最寄りの絵まで 11.4 px) |

## 往復誤差(全体画像の px)
| 点 | 画像ローカル | 全体画像 | Unity ワールド | 画像→全体→画像 | 画像→Unity→全体→画像 | 2つの式の差 |
|---|---|---|---|---|---|---|
| 左上の画素中心 | [0.5, 0.5] | [447.5, 279.5] | [0.155, 2.965] | 0.0e+00 | 7.1e-15 | 0.0e+00 |
| 右上の画素中心 | [107.5, 0.5] | [554.5, 279.5] | [1.225, 2.965] | 0.0e+00 | 1.4e-14 | 0.0e+00 |
| 左下の画素中心 | [0.5, 215.5] | [447.5, 494.5] | [0.155, 0.815] | 0.0e+00 | 7.1e-15 | 0.0e+00 |
| 右下の画素中心 | [107.5, 215.5] | [554.5, 494.5] | [1.225, 0.815] | 0.0e+00 | 1.4e-14 | 0.0e+00 |
| 中央 | [54.0, 108.0] | [501.0, 387.0] | [0.69, 1.89] | 0.0e+00 | 0.0e+00 | 0.0e+00 |
| 根元: ld_rig.json hair.pivot | [79.515, 7.0] | [526.515, 286.0] | [0.94515, 2.9] | 1.4e-14 | 1.4e-14 | 0.0e+00 |
| 根元: マスクの上端(切り口)の中央 | [83.801, 3.0] | [530.801, 282.0] | [0.98801, 2.94] | 4.3e-14 | 5.7e-14 | 1.1e-13 |
| 根元: LDSwayBend の anchor 未設定時(絵の上端の中央) | [54.0, 0.0] | [501.0, 279.0] | [0.69, 2.97] | 0.0e+00 | 2.8e-14 | 0.0e+00 |

最大 1.14e-13 px(目標 0.5 px 以下)

## マスクの重なり(全体画像のアルファ と 切り抜きを戻したアルファ)
| 比べ方 | IoU | 一致 | 全体だけ | 切り抜きだけ | 不一致 |
|---|---|---|---|---|---|
| 閾値 0.1 | 1.0 | 6023 | 0 | 0 | 0 |
| 閾値 0.004(切り抜き時) | 1.0 | 6174 | 0 | 0 | 0 |
| 閾値 0.1・X を +1px ずらす(メモリ上) | 0.915712 | 5758 | 265 | 265 | 530 |

- アルファの値そのもの: 差の最大 0、違う画素 0
- 切り抜きの枠の外にある絵(全体画像側): 0 画素
- 1px ずらしを検出: できた

## 合成した配置での試験(実素材の確認とは別)
レイアウトで scale・flip を使っているパーツ: なし。式だけを、拡大・反転を numpy で直接作った正解と比べた。

| scale | flip | 不一致画素 | 往復誤差の最大 px |
|---|---|---|---|
| 1.0 | True | 0 | 7.1e-15 |
| 2.0 | False | 0 | 3.2e-14 |
| 2.0 | True | 0 | 3.2e-14 |
| 3.0 | True | 0 | 5.7e-14 |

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

