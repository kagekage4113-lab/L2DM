# GPTへの引き継ぎ：BaseMatch（顔と脚の原型の自動選別）と、スカートと脚の接触

GitHub: kagekage4113-lab/L2DM のブランチ **claude/basematch**（最新 fa88d24）。
**main には入っていない。** main に入れるかどうかは、Unity で確かめた後にユーザーが決める。

いちばん先にやること: **霊夢1体だけ** Unity に入れて、見た目と動きを確かめる（3章）。

## 1. 何をしたか（コミット順）

| コミット | 中身 |
|---|---|
| 6888335 | 顔と脚の「原型（Base）」を比べて選ぶ土台。`ld/basematch/`、`ld/bases/face/`、組み立てへの差し込み（既定は比べるだけ） |
| 2eccb6b | ユーザーが描いた脚の原本 L01〜L10 を原型に取り込み（`ld/bases/leg/`、左右反転 4 種、`tools/legbase_import.py`） |
| ec53a1e | 脚：スカートの裾に切られた縁を見分けて、縁ごとにつなぐ。曲げすぎ・隠れた脚の色が今と違う候補は使わない |
| 5b8fd10 | スカートと脚の接触（試作、**既定オフ**）。Python と C# の両方 |
| 3b01d99 | A4：全身の部品ごとの一致で確かめてから採用する（悪くなる部品が1つでもあれば今まで通り）。見えている脚の線は今の絵のまま残す |
| a049d59 | A5：全キャラを写しで一括評価する道具と、1体ずつ入れる・戻す道具 |
| fa88d24 | 採用になった **9体** の組み立て結果（`chars/<名前>/out`）を入れた |

### 1-1. 原型の選び方（キャラの spec.json）

```json
"basematch": {"face": "compare", "leg": "compare"}
```

- `compare`（書かない時もこれ）：比べて記録するだけ。結果は今まで通り。
- `auto`：悪くなる所が無く、はっきり良くなった時だけ採用。
- `current`：比べもしない。
- 原型の ID（例 `leg_L09_v1`）：その原型を使う。合わない時は警告を出す。
- `legPose`：脚の向き。既定 `front`。L10（斜め）は正面のキャラには使わない。
- 記録は `out/basematch/face.json`・`leg.json`・`全身の判定.json`。
- キャラ専用の処理は無い。画像の大きさと Gemini の部品の種類だけで決める。

### 1-2. 9体の中身（fa88d24）

| キャラ | 顔 | 脚 |
|---|---|---|
| 霊夢 Reimu | face_sharp_test_v1 | leg_L09_v1 |
| 魔理沙 Marisa | 今まで通り | leg_standard_front_v1 |
| 早苗 Sanae | 今まで通り | leg_L04_v1 |
| アリス Alice | 今まで通り（首と眉が下がるので） | leg_L04_v1 |
| 橙 Chen | 今まで通り | leg_standard_front_v1 |
| チルノ Cirno | 今まで通り | leg_L07_v1 |
| こいし Koishi | 今まで通り | leg_L07_mirror_v1 |
| レミリア Remilia | 今まで通り | leg_L02_v1 |
| 萃香 Suika | 今まで通り | leg_slim_front_v1 |

- 自動採用したものは、全身の部品ごとの一致で悪くなった部品がゼロ。
- **霊夢の顔の原型 face_sharp_test_v1 は試験用の形**（本物の顔の原本ではない）。数字では良くなったが、見た目は Unity で確かめてほしい。
- 入れなかったキャラ（フラン・こころ・美鈴・パチュリー・咲夜・鈴仙・妹紅・オペねこ・文・妖夢など）は何も変えていない。
- 判定の一覧：`LD_claude/BaseMatch_Duet/結果_6回目/集計.md`。

## 2. 変わったファイル

Python（組み立て）
- `ld/basematch/`（新規）… `registry.py`（原型の一覧）、`observe.py`、`score.py`、`select.py`、`face.py`、`legs.py`（脚のつなぎ、`keep_visible` で見えている脚の線を残す）、`report.py`。
- `ld/bases/face/`、`ld/bases/leg/`（新規）… 原型の絵と base.json。
- `ld/ld.py` … 551 行あたり：脚の原型を比べる差し込み。
- `ld/ldformat.py` … 1631 行あたり：顔の原型を比べる差し込み（R03 を渡していない・orig.json と目 R07 がある時だけ動く）。
- `ld/autorig/build.py`・`export.py`・`meshcloth.py` … スカートの布データに脚の形（`legSource`・`legCounts`・`legPoints`）を書く。接触の計算。

道具（ld/tools、Windows で使わなくても良い）
- `basematch_test.py`（試験）、`basematch_report.py`（比較画像）、`legbase_import.py`（脚の原本の取り込み）
- `basematch_auto.py`（1体を全身で確かめて選ぶ）、`basematch_a4.py`（比較画像と測定）
- `basematch_all.py`（全キャラを写しで評価、chars は変えない）、`basematch_apply.py`（1体ずつ入れる・戻す）
- `skirt_leg_contact.py`、`unity_check/contact_check.sh` ほか（接触の試験。Linux 用）

Unity（`ld/unity/` と同じ物を `unity_test/Assets/Openeko/` にも入れてある）
- `Sway/Runtime/LDMeshCloth.cs` だけ。Editor のメニューは変えていない。
- Inspector に見出し「脚との接触(試作。スカートの横の端が、脚の外側の縁より内へ入らないようにする)」を追加（「後ろの布」の下）:
  - 脚との接触(オフ = 今まで通りの計算) … 初期オフ
  - 強さ 0.7 / 余白 0.03 / 摩擦 0.15 / 押し戻す速さの上限 6 / 伸びでゆるめる境目 0.05
  - つまみ中の緩和 0.9 / 離した後、接触を元の強さへ戻す時間 0.3 秒
  - 判定を表示（シーンビューに脚の外側の縁と接触する点。赤 = 入り込んでいる）
- 状態の行に「脚との接触: データあり(…)。今はオフ」と出る。
- オフの時は計算が今までと同じ（8体で main と完全一致を確認）。

その他
- `.gitignore` … `chars/*/out_basematch前/`、`chars/*/out_basematch後/`（入れる・戻す時の手元の控え）。
- `chars/` の9体の `out/`。

説明
- `LD_claude/BaseMatch_Duet/` の `Duet報告_1回目.md`〜`Duet報告_6回目.md`、`原型の足し方.md`、`結果_5回目/`、`結果_6回目/`。

## 3. ローカル（Windows）での入れ方：まず霊夢1体

1. ブランチを取ってくる（リポジトリのフォルダで）。
   ```
   git fetch origin
   git switch claude/basematch
   ```
   - 手元で直しているファイルがあると切り替えられない。その時は先に `git stash` で退けるか、別のフォルダに clone する。
   - main に戻る時は `git switch main`。
2. **霊夢は組み立て直さなくてよい。** `chars/Reimu/out` にもう採用した結果が入っている。
   - 7回目の後（12-14）、わたなべさんの「霊夢だけ替える」で、霊夢の spec.json に `"basematch": {"face": "face_sharp_test_v1", "leg": "leg_L09_v1"}` を書いた。組み立て直しても同じ顔と脚になる（写しで組み直し、layers と unity の中身がすべて同じことを確かめた。違ったのは記録の face.json と report.md だけ）。
   - ほかの8体の spec にはまだ basematch が無い。8体を `python ld.py build` すると「比べるだけ」になり、**今まで通りの顔と脚に戻ってしまう**。
3. Unity へ入れる（ld フォルダで）。2つ目は Unity プロジェクトのフォルダ。
   ```
   cd ld
   python ld.py install ../chars/Reimu ../unity_test
   ```
   - `unity_test/Assets/LD/Reimu/Parts` と `Layout` にコピーされる。
   - 前のように `../unity_test/Assets/LD/Reimu` を渡すと入れ子の Assets ができる。その時はいつも通り中身を1つ上へ。
   - 前の霊夢が入っている場合は、`Assets/LD/Reimu` を消してから入れて、新しいシーンで作るのが確実。
4. Unity のスクリプト：`unity_test` を使っているなら、ブランチを切り替えた時点で `LDMeshCloth.cs` は新しくなっている。別のプロジェクトなら `ld/unity/Sway/Runtime/LDMeshCloth.cs` をそのプロジェクトの同じ場所へ上書きする。
5. Unity で順に押す。
   - LD > 0 シーンを作る → LD > 1〜11 一括セットアップ → LD > 13（スカート・ケープを網目の布にする）。
   - 再生して、LD/9 のつまむテストで裾を持ち上げる。
   - 元に戻すのは LD > 13b。

### 霊夢で見てほしい所

- 顔：あごの線、耳、首とのつなぎ。口 13 種すべて、まばたき、うなずき。（顔の原型は試験用の形）
- 脚：止まっている時の脚の形と線。裾を持ち上げた時の、太ももと腰の上のつなぎ（角ばらないか）。
- スカートの後ろの布：裾を上げた時、脚の後ろに暗い布が見えるか。
- 脚との接触：スカート（sway_skirt）の LDMeshCloth で「脚との接触」をオン・オフして比べる。
  - オンで、揺れた時にスカートの横の端が脚の中へ入り込まないか。
  - 「判定を表示」をオンにすると、シーンビューに脚の縁（赤い線）と点が出る。赤い点は入り込んでいる所。
  - 既知の弱い所：ななめ・強い引っぱりではまだ入り込む。大きく動かすと裾が少し伸び（3〜7%）、横の裾が角ばる。30fps では効きが弱い。
- Inspector の文字が日本語で出ているか。コンパイルエラーが無いか。

霊夢で問題が無ければ、残りの8体も同じ手順（2・3・5）で入れる。8体も組み立て直さない。

## 4. 1体だけ戻す方法

Git で（リポジトリのフォルダで。例は早苗）:
```
git rm -r -q chars/Sanae/out
git checkout a049d59 -- chars/Sanae/out
```
- a049d59 は 9体を入れる前のコミット。
- こいしと萃香は入れる前に out が無かったので、1行目だけ（`git rm -r -q chars/Koishi/out`）。
- 戻した後にコミットするかはユーザーに聞く。

手元の控えで（Linux でこの道具を使って入れた時。Windows で git から取った時は控えが無いので上の Git の方法で）:
```
python tools/basematch_apply.py revert ../chars/Sanae
```

Unity 側は、`Assets/LD/<名前>` を消して入れ直し、LD > 0 から作り直す。布だけ戻すなら LD > 13b。

## 5. 注意

- **9体の out には、今回の評価以外の変更も入っている。** リポジトリにあった out は古いコードで作られていた（例：早苗は 12/13）。入れた out は今のコードで作ったので、スカートの後ろの布（skirt_back）など、main に既にある変更もまとめて入っている。違いが出ても BaseMatch のせいとは限らない。
- Unity での見た目・動き・重さは**どれも確かめていない**。
- **main には入れていない。** 入れる時はユーザーの言葉を待つ。
- main はこのブランチの後に進んでいる（83c48d3「顔原本11種と輪郭比較」、daaf752 白目・閉じ目の依頼、3b8863e、a310b0f）。このブランチにはまだ入っていない。顔の本物の原本 11 種は main にあるので、顔の選び直しはそれを取り込んでから。
- claude/innerwear（衣装）は 5b8fd10 から分かれたので、A4・A5・9体の out は入っていない。
- 他にも main と別のブランチがある：claude/split-sheet-ui、claude/eye-white-iris-check、claude/additional-ten-match、claude/eye-base-4、claude/innerwear。どれも main には入っていない。

## 6. 確認できたこと（この環境で）

- `python tools/basematch_test.py` 全部通った。
- `sh tools/unity_check/check.sh`（Unity の型の代わりを作って C# をコンパイル）通った。本物の Unity ではない。
- 接触オフ：8キャラで main と完全一致。オン：ふつうの揺れの入り込み 15〜21px → 0（Python と C# の代わりで同じ）。
- 9体を入れた後、すべての層が評価した組み立てと一致。
- 入れる・戻す（basematch_apply）を早苗の写しで試し、元と同じに戻った。Git での戻し方（4章）も別の作業フォルダで試し、差 0。

## 7. 確認していないこと（GPT に見てほしい所）

- Unity 実機でのコンパイルと、LD/0・1〜11・13・13b の流れ。
- 霊夢の顔（試験用の原型）の見た目。
- 9体の脚とスカートの動き。腰の上端の角（橙・魔理沙など試験形状の脚）。
- 脚との接触をオンにした時の見た目と重さ。シーンを保存して開き直した後も設定が残るか。
- Windows での `python ld.py install`（パスの区切り）。
