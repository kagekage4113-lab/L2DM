# InnerWear 4回目の報告: ドロワーズの裾をスカートの中に収める

わたなべさんの決定「短くして隠す」(2026-12-14)を、キャラ専用の値なしで入れました。ブランチ claude/innerwear、main と claude/basematch は変えていません。

## 何をしたか
- `ld/basematch/innerwear.py`
  - `has_leg_tubes(g)`: 股(crotchBottom)から裾までが衣装の高さの 15%(`TUBE_MIN`)より長い衣装を「脚の筒がある衣装」とみなす。今の4種類では P02(ドロワーズ)だけが当たる。
  - `shorten(g, f)`: 股より下の行を、股へ向けて縦に f 倍に縮める。股より上(腰に沿う所)は1画素も変えない。フリルは切らずに縮めて残す。裾の印も動かす。
  - `run_char`: 脚の筒がある衣装で、止まった絵でスカートなどの外に見える画素が `VIS_OK`(20px)を超える時だけ、`SHORTEN_STEPS`(0.9, 0.8 … 0.4)をゆるい順に試し、見えなくなる一番ゆるい率を使う。肌の見え・突出・穴の合計が前より `OK_PX` 以上増える率は使わない。0.4 でも隠れない時は縮めず、今まで通り要確認。
  - spec の `innerWear.hemShorten` を false にすると縮めない(既定は true)。
  - 報告(out/basematch/innerwear.json)のキャラの欄に `裾を縮めた率` と `裾を縮めた試し`(率ごとの見える画素・肌・突出・穴)を書く。
- `ld/tools/innerwear_char_table.py`: 縮めた時は「判定と理由」に「裾を 0.8 倍に縮めた」と書く。
- `ld/tools/innerwear_test.py`: 縮める試験2件(股から下が半分になり股より上は同じ / 脚の筒がある衣装だけが対象)。

## 結果(一覧は 結果_4回目/キャラ_一覧.csv)
| キャラ | P02 の判定 | 理由 |
|---|---|---|
| 早苗(脚 L04 採用) | 合格(前は要確認) | 0.8 倍で裾がスカートの中に入り、見える画素 3397→0。肌・突出・穴は 0 のまま |
| 早苗(脚は現行) | 合格 | 同じく 0.8 倍。穴 0 |
| 霊夢(脚 L09 採用) | 要確認のまま | 見えているのは裾ではなく、上着とスカートのすき間から出る腰のゴム(2127px)。縮めても変わらない。腰の肌のぞき 1911px・突出 739px もあり、P02 の腰の形が霊夢の腰に合っていない |
| 魔理沙・咲夜 | 要確認のまま | 試験形状の脚で大きすぎる(2回目と同じ)。本物の脚の原型待ち |
| 美鈴 | 要確認のまま | 脚が現行のままで、スリットから見える・すき間がある(2回目と同じ) |

P01・P03・P04 はどのキャラでも縮める対象にならず、判定と数字は3回目と同じです。

絵: 結果_4回目/ドロワーズ_早苗.jpg(左から 体+衣装 / スカート半透明 / 組み立てた絵)、ドロワーズ_霊夢.jpg。

## 確かめたこと
- 早苗(脚 auto)に `innerWear: {mode: auto, id: P02}`: 採用。out/unity は脚 auto だけの時と比べて Parts/innerwear.png・Layout/innerwear_color.json・rough_layout の1件だけが増え、check_合成.png と check_全体.png の差は 0px。
- 早苗(脚は現行、innerWear compare): out/unity は innerWear なしと完全に同じ。
- `tools/innerwear_test.py`・`tools/basematch_test.py` 全部合格。
- 未確認: Unity・Windows での見た目、スカートが揺れた時に縮めた裾が見えるか(止まった絵だけで判定)。

## 再現
```
cd ld
python3 tools/innerwear_test.py
python3 ld.py build ../chars/<キャラ>      # spec.json の basematch.leg を auto、innerWear を {"mode":"compare"} か {"mode":"auto","id":"P02"}
python3 tools/innerwear_char_table.py 一覧.csv ../chars/<キャラ> ...
```
元に戻す: spec の `innerWear.hemShorten` を false、またはこのコミットを revert。

## 次
- 霊夢の P02: 腰のゴムが上着とスカートのすき間から見える。腰の上端を上の層の下まで下げるかどうかは、見た目が変わるので相談したい。
- C4: 残りのキャラ。魔理沙・咲夜は本物の脚の原型(太ももつきの標準の脚・細めの脚)待ち。
