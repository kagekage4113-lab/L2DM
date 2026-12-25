# F01固定17枠からUnityの白目・まばたきまで

このブランチは `main` の `3094fdb` を基点に、Windows版LDで使っているF01の処理を切り出したものです。`claude/split-sheet-ui` の採用処理や補正画面は統合していません。1つ目のコミットはコードとテスト、2つ目は実際の返却シート4枚と各シートの座標表です。既存の `out` やUnityシーンは再生成してコミットしていません。

## 試す手順

ブランチのルートから、検証用コピーで実行します。ビルドは対象キャラの `out` と `gemini/_sheet` を更新します。

```sh
python ld/tools/regress_splitface.py
python ld/ld.py build chars/Cirno
```

ほかの実例は `Sanae`、`Remilia`、`Suika` です。4人とも `chars/<名前>/gemini/F01.png` は1120×896の返却画像です。早苗の手元のファイル名は F01b.png で、リポジトリでは同じバイト列を F01.png に置いています。前のF01は親コミットから取得できます。参照先はルートの `ld/` と `chars/` です。

1. `out/report.md` で「固定17枠」「閉じ線」「元絵の両眼軸」を確認します。検出結果と実際に使用した閉じ線の本数を区別してください。
2. `out/quality.json` の `white_L/R` は白目の形の推定値、`gaze_L/R` は横移動時の欠け率です。可動幅も合わせて比較します。
3. `out/unity/Layout/ld_face.json` の両眼に `up`、`lo`、`closed` があり、各配列の長さが `w` と一致し、値がすべて有限であることを確認します。`closed` は目のローカル座標で、画像の下が正です。
4. Unityで確認するときは検証用プロジェクトに `python ld/ld.py install chars/Cirno unity_test` で出力を入れます。インストール先の `Assets/OpenekoLD/Scripts/LDFace.cs` もこの版にしてください。新規なら対象フォルダーを選び「LD → 0 シーンを作る」、次に「LD → 1〜11 一括セットアップ」。開眼、半閉じ、閉眼、左右視線を確認します。旧データで `closed` がなければ従来の補間になります。

## 形式の対応

画面から見た左右です。F01は横5対縦4のシートで、2000×1600のひな形を基準に実際のPNGの大きさへ換算します。行内は左から読んでください。

| 段 | F01の位置とDuetの部品ID |
|---|---|
| 1 | 01 lash_L / 02 iris_L / 03 iris_R / 04 lash_R |
| 2 | 05 white_L / 06 brow_L / 07 brow_R / 08 white_R |
| 3 | 09 fold_L / 10 closed_L / 11 closed_R / 12 fold_R |
| 4 | 13 mouth_a / 14 mouth_i / 15 mouth_u / 16 mouth_o / 17 mouth_smile |

`source/F01_grid.json` は `version=1`、元のR00ファイルのバイト列のSHA-256、`size=[幅,高さ]`、`boxes.L/R/M=[左上x,左上y,幅,高さ]` を持ちます。Duetの `[x0,y0,x1,y1]` と座標の意味が異なります。Duet版の参照画像とハッシュの計算対象・アルゴリズムも異なるため、そのまま比較できません。既存の実例ではこの表を再作成せず、返りと対で使ってください。

## 統合するときに残すもの

- `ld/ldformat.py` の `virtualize` は両ブランチで同じ箇所を変更しています。`1c08ea6` の採用判定・参照元の照合・採用解除時の古い出力の掃除を残し、採用中の候補がないときの従来F01読み込み箇所に `ldsplitface.unpack` を組み込みます。座標表がない場合や縦横比が従来型の場合は既存の `L.face_sheet` へ戻します。
- Duetの `F17-v1` は6・4・2・5配置です。F01の4・4・4・5配置へ画像を引き伸ばさず、採用候補の `parts.json` の部品IDで対応付けます。候補のR00座標へ復元済みの画像に対し、再び位置を推定し直す必要はありません。
- `ld/ldsplitface.py` の `unpack` は白目に混ざったまつ毛と二重線に混ざった眉を分離します。`R07`〜`R10` のほかに白目と二重線を左右別に扱う情報、閉じ線の中心と反り、元絵の両眼軸を渡します。F01では `grid_white.png`、`grid_fold.png`、`log['顔シート']` を経由します。`grid_closed.png` を置くだけでは動きません。
- `ld/ld.py` の `grid17` 分岐で `white_curve` と `fit_blink` を使用し、Unity用の出力時に `gaze_bounds` と `closed` を書き出します。Duetのログキーは「顔シート(枠割り)」なので、共通のデータへ変換してからこの経路へ接続してください。白目や瞳の手補正をしたときは補正後のマスクで曲線・視線範囲を更新する必要があります。
- `ld/unity/Scripts/LDFace.cs` と `unity_test/Assets/OpenekoLD/Scripts/LDFace.cs` は同じ内容です。`EyeData.closed` を `WriteEyeCurve` が読みます。配列の長さが違うときも旧方式を使用します。
- `ld/ldquality.py` と `ld/ui/index.html` には白目の検査と表示を含めています。Duet側の「範囲と補正」へのリンクは残してください。目や髪以外のローカル作業、SDK、音声ファイルはこの差分の対象外です。
