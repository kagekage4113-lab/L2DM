# ID 00 座標検証 Reisen / hair_side_L

判定: **合格**

## 再現コマンド(L2DM のルートで)

```
python ld/tools/check_rig_coords.py --char Reisen --part hair_side_L --out /root/work/out3/Reisen/00-hair_side_L
```

## 入力
| 種類 | 場所 | SHA-256 |
|---|---|---|
| part_png | chars/Reisen/out/unity/Parts/hair_side_L.png | 99ad703b0e2aa325… |
| layer_png | chars/Reisen/out/layers/hair_side_L.png | 9e07dd5c70d2aeb3… |
| rough_layout | chars/Reisen/out/unity/Layout/rough_layout.json | 902ed0d50ca6c010… |
| ld_rig | chars/Reisen/out/unity/Layout/ld_rig.json | 6bcfc491187f3b8f… |

## 画像と配置
- 全体 864×1152、layers の画像 864×1152、切り抜き 69×272
- 切り抜きの中の絵がある範囲(閾値 0.1): (16, 3, 65, 269)、透明な割合 0.6318
- 切り抜きの余白(左・上・右・下、切り抜き時の閾値 0.004): [2, 2, 2, 2] px
- 配置: x=309 y=389 scale=1.0 flip=False order=180 parent=head
- 親子: BuildAvatar: HeadPivot の子(item.parent=head)。LD メニュー4で <名前>_Pivot(ld_rig の pivot の位置)を間にはさむ
- 体の支点(全体画像 px): {'body': [432.5, 834.8], 'neck': [432.5, 490.84], 'head': [432.5, 476.08], 'face': [432.5, 400.0]}
- ld_rig の髪の設定: {"name": "hair_side_L", "pivot": [345.5, 396.0], "amb": 2.0, "grav": 0.45, "inertia": 0.05, "phase": 1.3}

## 座標の決まり(実ファイルで確認)
- 切り抜き: `ld/ld.py` export_unity の crop_save。絵の外接枠を2px広げた **左上** を item.x / item.y に書く(中心ではない)。
- Unity の位置: `OpenekoBuildAvatar.cs` の Px(x, y) = ((x − W/2)/100, (H/2 − y)/100)。GameObject は Px(item.x + w·scale/2, item.y + h·scale/2) に置く。**上下の反転はここ一回だけ**。
- Sprite: `OpenekoSpriteImport.cs` で pivot = 中央、PPU = 100、FullRect。画像ローカル (u, v) → Sprite ローカル ((u − w/2)/100, (h/2 − v)/100)。flip は X の符号、scale は localScale。
- 親につなぐ時は SetParent(parent, true)(見た目の位置を保つ)ので、親の拡縮は二重にかからない。

## 根元の候補
| 出どころ | 全体画像 px | 画像ローカル px | 画像の中 | 絵の上 | メモ |
|---|---|---|---|---|---|
| ld_rig.json hair.pivot | [345.5, 396.0] | [36.5, 7.0] | ○ | ○ |  |
| マスクの上端(切り口)の中央 | [343.17, 392.0] | [34.17, 3.0] | ○ | ○ |  |
| LDSwayBend の anchor 未設定時(絵の上端の中央) | [343.5, 389.0] | [34.5, 0.0] | ○ | × | 透明な所(最寄りの絵まで 3.5 px) |

## 往復誤差(全体画像の px)
| 点 | 画像ローカル | 全体画像 | Unity ワールド | 画像→全体→画像 | 画像→Unity→全体→画像 | 2つの式の差 |
|---|---|---|---|---|---|---|
| 左上の画素中心 | [0.5, 0.5] | [309.5, 389.5] | [-1.225, 1.865] | 0.0e+00 | 7.1e-15 | 0.0e+00 |
| 右上の画素中心 | [68.5, 0.5] | [377.5, 389.5] | [-0.545, 1.865] | 0.0e+00 | 0.0e+00 | 0.0e+00 |
| 左下の画素中心 | [0.5, 271.5] | [309.5, 660.5] | [-1.225, -0.845] | 0.0e+00 | 7.1e-15 | 0.0e+00 |
| 右下の画素中心 | [68.5, 271.5] | [377.5, 660.5] | [-0.545, -0.845] | 0.0e+00 | 0.0e+00 | 0.0e+00 |
| 中央 | [34.5, 136.0] | [343.5, 525.0] | [-0.885, 0.51] | 0.0e+00 | 0.0e+00 | 0.0e+00 |
| 根元: ld_rig.json hair.pivot | [36.5, 7.0] | [345.5, 396.0] | [-0.865, 1.8] | 0.0e+00 | 0.0e+00 | 0.0e+00 |
| 根元: マスクの上端(切り口)の中央 | [34.17, 3.0] | [343.17, 392.0] | [-0.8883, 1.84] | 1.4e-14 | 1.4e-14 | 0.0e+00 |
| 根元: LDSwayBend の anchor 未設定時(絵の上端の中央) | [34.5, 0.0] | [343.5, 389.0] | [-0.885, 1.87] | 0.0e+00 | 0.0e+00 | 0.0e+00 |

最大 1.42e-14 px(目標 0.5 px 以下)

## マスクの重なり(全体画像のアルファ と 切り抜きを戻したアルファ)
| 比べ方 | IoU | 一致 | 全体だけ | 切り抜きだけ | 不一致 |
|---|---|---|---|---|---|
| 閾値 0.1 | 1.0 | 6910 | 0 | 0 | 0 |
| 閾値 0.004(切り抜き時) | 1.0 | 7088 | 0 | 0 | 0 |
| 閾値 0.1・X を +1px ずらす(メモリ上) | 0.909895 | 6584 | 326 | 326 | 652 |

- アルファの値そのもの: 差の最大 0、違う画素 0
- 切り抜きの枠の外にある絵(全体画像側): 0 画素
- 1px ずらしを検出: できた

## 合成した配置での試験(実素材の確認とは別)
レイアウトで scale・flip を使っているパーツ: なし。式だけを、拡大・反転を numpy で直接作った正解と比べた。

| scale | flip | 不一致画素 | 往復誤差の最大 px |
|---|---|---|---|
| 1.0 | True | 0 | 0.0e+00 |
| 2.0 | False | 0 | 1.4e-14 |
| 2.0 | True | 0 | 1.4e-14 |
| 3.0 | True | 0 | 8.5e-14 |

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

