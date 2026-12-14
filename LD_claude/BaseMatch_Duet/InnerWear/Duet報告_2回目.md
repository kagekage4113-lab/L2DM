# InnerWear 2回目の報告(C2: 実キャラの脚に衣装を置く)

ブランチ `claude/innerwear`(main と claude/basematch は変えていない)。Windows・Unity・Gemini は未確認。

## 結果

- **比べるモード(`innerWear.mode: compare`)は Unity の出力を変えない**: 早苗で、指定なしの組み立てと `out/unity`(52ファイル)と `out/layers` が全部同じ(ハッシュ一致)。比べた衣装は `out/basematch/innerwear_<ID>.png` と `innerwear.json` にだけ出る。
- **自動モード(`mode: auto`, `id: P01`)で早苗に P01 が付いた**(脚は `basematch.leg: auto` で L04 を採用)。
  - Unity の出力で増えるのは `Parts/innerwear.png` と、`Layout/rough_layout.json` の1件(order 102 = 体 100 と肩掛け・スカート 105〜110 の間、親 body)だけ。他の部品は変わらない。
  - 組み立てた絵(`check_合成.png`・`check_全体.png`)は衣装なしと 0px 差(止まった絵ではスカートに隠れて見えない)。
  - 絵: `結果_2回目/自動_Sanae_P01.jpg`(左: スカートなし / 中: スカート半透明 / 右: 組み立てた絵)
- **5キャラ × 4衣装 = 20組**(`結果_2回目/キャラ_一覧.csv`、各キャラの比べの絵 `比べ_<キャラ>.jpg`):

| キャラ | 体の脚 | P01 | P02 | P03 | P04 |
|---|---|---|---|---|---|
| 早苗 | L04(採用) | 合格 | 要確認 | 合格 | 合格 |
| 霊夢 | L09(採用) | 合格 | 要確認 | 合格 | 合格 |
| 魔理沙 | 試験形状 standard(採用) | 要確認 | 要確認 | 要確認 | 要確認 |
| 咲夜 | 試験形状 standard(採用) | 要確認 | 要確認 | 要確認 | 要確認 |
| 美鈴 | 現行のまま | 要確認 | 要確認 | 要確認 | 要確認 |

## 要確認の理由

- **P02(ドロワーズ)**: 早苗・霊夢とも、裾のフリルがスカートの下から見える(2261〜3397px)。元の絵に無いものを足すので自動では使わない。ふくらみは残している。使うなら「スカートの下から見えてよい」か「丈を短くする」の決めが要る。
- **魔理沙・咲夜**: 脚が輪郭だけの試験形状で採用されている。試験形状の腰の幅と高さが本物の脚と違うので、衣装が大きくなりすぎて(拡大 1.2〜1.7)、スカートやエプロンの外へ出る。本物の脚の原型(太ももが付いた標準の脚など)が届けば測り直す。
- **美鈴**: 脚は現行のまま(脚の比べで現行維持)。体の層にスカートの中の腰が無いので、衣装と脚の間にすき間が出る(1352〜2263px)。チャイナ服の切れ込みから衣装が見える(52〜10657px)。裏地は触っていない。

## 今回足した判定(キャラの上で、汎用)

- **体の縁に沿わせ直し**: 採用した脚は原型を少し曲げてあるので、原型に合わせた衣装の横の縁を、行ごとに実際の体の縁へ沿わせ直す(原型への合わせと同じ方法、縦は動かさない)。はみ出し・肌の見え・すき間が減る時だけ使う。早苗の P01 ではみ出しが 314px → 0px。
- **すき間(穴px)**: 原型の脚の形の少し内側で、衣装の上端から股の少し下までに、体も衣装も無い太い所。スカートが上がると見える。体の脚が現行のままだと大きくなる(早苗で脚を採用しない時 7230〜12953px)。縁に沿った細いずれは数えない。
- **止まった絵で見える画素**: スカート・肩掛け・体の手前の層に隠れない衣装。20px を超えたら自動では使わない。
- 体の脚が「現行のまま」か「採用した原型」かを、判定の理由と一覧に書く(推薦と採用を取り違えない)。
- 輪郭だけの試験形状でも、輪郭を塗った脚で位置を測れる(対象外にせず、判定で要確認にする)。

## 使い方(再現)

```
cd ld
# 比べる(既定の出力は変わらない)
#   spec.json: {"basematch": {"leg": "auto"}, "innerWear": {"mode": "compare"}}
python ld.py build ../LD_claude/chars/Sanae
python tools/innerwear_char_view.py ../LD_claude/chars/Sanae 比べ.png
python tools/innerwear_char_table.py 一覧.csv ../LD_claude/chars/Sanae ../LD_claude/chars/Reimu
# 自動(合格の時だけ innerwear の層が増える。合わなければ今まで通り)
#   spec.json: {"basematch": {"leg": "auto"}, "innerWear": {"mode": "auto", "id": "P01"}}
python tools/innerwear_test.py
python tools/basematch_test.py
```

- 既定は `off`(spec に innerWear が無ければ何もしない)。`compare` と `auto` は `basematch.leg` が `current` 以外の時だけ動く。
- `auto` で id が無い時は、合う順の提案(`推奨`)だけで、採用はしない。

## 変えたファイル

- `ld/basematch/innerwear.py`: キャラの上の置き方と判定(`run_char`、`_char_metrics`、`_body_edges`、`leg_rgba`)
- `ld/ld.py`: 描く順に innerwear(10.2)、spec の innerWear の受け口、古い層の掃除、親 body
- `ld/tools/innerwear_char_view.py`・`innerwear_char_table.py`: 点検の絵と一覧
- `ld/tools/innerwear_test.py`: キャラの上の判定の試験を6件追加(全部合格)

戻し方: `git revert` でこのコミットを戻す。spec に innerWear を書かなければ、このコミットがあっても出力は今まで通り。

## 次

- C3: 色の変更(布の色ひとつ、元の色に戻す、保存と読み込み)と Unity の Inspector。
- C4: 残りのキャラ。魔理沙・咲夜は本物の脚の原型が届いてから。
- Unity での見え方(スカートを上げた時)は未確認。
