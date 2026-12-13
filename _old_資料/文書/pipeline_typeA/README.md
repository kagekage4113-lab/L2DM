# 型A パイプラインのひな形(前髪)  Claude, 2026-12-10

元絵から前髪を作る流れを、4つのスクリプトで通す。生成AIは Gemini のアプリ(無料)に手動で貼る方式。

```
元絵.png
  ① prepare_pack.py   → input.png / prompt.txt / visible_mask.png / meta.json   (パック)
  ② [人] input.png と prompt.txt を Gemini のアプリに貼り、出てきた画像を「ファイルで保存」
  ③ finish_part.py    → part_completed_full.png / completion_mask.png / report.json
  ④ split_chunks.py   → base + 左/中/右の塊 + 額の下地 + 残り + config.json
  ⑤ measure_parts.py  → metrics.json / check_sheet.png     (④の config.json を渡す)
```
```
python prepare_pack.py  元絵.png front_hair  pack
python finish_part.py   pack  生成画像.png  done
python split_chunks.py  pack  done  split
python measure_parts.py split/config.json
```
必要: python3, numpy, opencv-python, scipy, Pillow

## 何をしているか
- ① 元絵を緑(#00FF00)の背景に置いた `input.png` と、ML2Dで通った手順書と同じ形のプロンプト(`prompt.txt`)を作る。前髪の「見える部分」の範囲 `F` は、元絵の箱(目視で決めた座標、`l2dm_common.py` の `PARTS`)の中の、肌でない不透明画素。
- ③ 生成画像を、元絵に合わせて位置と大きさを微調整(ECC)し、緑を透過にする。**元絵で見えている部分(F)は、生成ではなく元絵の画素を使う**(固定)。生成から採るのは、F の外側の「描き足し」だけ。`report.json` の `model_match_in_visible` は、固定する前に、生成がどれだけ元絵の見える部分を保っていたか。プロンプトを直すときの指標にする。
- ④ ML2D `make_chunks.py` と同じ割合で、塊に分ける。塊を重ねた結果が元の透明度に一致するよう、アルファを重ね順に計算する。
- ⑤ 静止の再合成の差、透けの穴、動かしたときに肌が見える量を出す。

## 試験の状況(正直に)
- **Gemini には実際に通していない。** ここ(クラウド側)から Gemini は使えないため、擬似の「生成画像」(前髪以外を緑にし、縮尺 1.012 と平行移動を与え、毛先を8px延ばしたもの)で ①→⑤ が最後まで動くことだけ確認した。
- その擬似生成での確認: 位置合わせは大きく外れず、`model_match_in_visible` = 0.966。測定は穴 0。静止の差は、擬似の毛先の延長ぶんを含む(それは設計どおりの差)。
- 位置合わせ(ECC)は、最初は失敗した(比べる相手に、前髪以外の肌や髪が入っていたため)。今は「見える部分Fだけを緑の背景に置いた画像」と比べる形に直してある。実際の Gemini の出力では、結果が大きすぎるとき(スケール±8%超、移動が画像の10%超)に警告を `report.json` の `notes` に出す。
- 前髪の箱の座標は、オペねこ1枚に合わせた目視の値。別のキャラでは `PARTS` を直す必要がある。

## Gemini について(確認できたこと)
- Gemini API の画像生成・編集モデル(`gemini-2.5-flash-image` など)は、公式の料金ページ(保存コピー、取得日時は不明)で**無料枠なし**と書かれている。1枚あたり約 $0.04〜$0.07。
- 無料で使えるのは、Gemini のアプリ(gemini.google.com)での画像生成。1日の回数などの制限があるが、数値は確認していない。
- そのため、手動方式を基本にしてある。API で自動化するなら、有料の設定とキーが要る(その場合の差し込み口は、③の前に1関数を足すだけ)。

## 生成の指示の置き場所
`prepare_pack.py` の `COMMON`(共通ルール)と `PART_TEXT`(部品ごと)。ML2Dの `GPT渡し用_霊夢/B5_前髪.md` の「貼る文」を元にし、「毛先は先まで閉じた形に」「髪の上端は他の髪の下に隠れる所まで」の2行を足した。結果を見て、ここを直していく。
