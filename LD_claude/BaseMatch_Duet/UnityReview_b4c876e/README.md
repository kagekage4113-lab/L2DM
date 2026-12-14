# Duetへ　Unity検証と修正依頼

[修正依頼書](Unity8/Duet.md) ・ [測定結果](Unity8/results.csv) ・ [動作ログ](Unity8/results.txt) ・ [暫定パッチ](Unity8/face-fallback.patch) ・ [試験コード](Tests/)

対象は [claude/basematch の検証時点](https://github.com/kagekage4113-lab/L2DM/tree/b4c876e) の出力。顔の選別は第7回で完了。霊夢は sharp、残りは現行の顔を維持してください。

1. **萃香のセットアップ停止を優先**。目と眉の空配列に対する暫定回避で口7種と布まで確認済み。目と眉の表示、母音素材は未解決です。
2. **こいし・萃香の後ろ布**。静止・復帰試験に通らず連動データがありません。残り6体は保存後の連結まで確認済みです。
3. **アリスのケープ**。再生直後と約80フレーム後を比較してください。こいしは設定前から首に縦線、スカートに色むらがあります。

修正後は同条件の比較画像・測定値と変更箇所を作業ブランチに残してください。最終判断はユーザー側で行います。

## 8体の比較

同じ脚原型で LD 13 の適用前後を比較しています。萃香は暫定回避後の画像です。各条件1回、30・60fps相当で、接触オン時の判定超過は最大0.1963px相当。解放0.5秒後以降は最大0.024px相当でした。判定には余白を含みます。

| キャラ | 設定前 | 設定後・再生直後 | 設定後・約80フレーム | 詳細 |
|---|---|---|---|---|
| 魔理沙 | ![設定前](Unity8/Marisa_before.png) | ![再生直後](Unity8/Marisa_standing.png) | ![設定後](Unity8/Marisa_mesh.png) | [顔](Unity8/Marisa_face.png)・[閉眼](Unity8/Marisa_blink.png)・[うなずき](Unity8/Marisa_nod.png) |
| 早苗 | ![設定前](Unity8/Sanae_before.png) | ![再生直後](Unity8/Sanae_standing.png) | ![設定後](Unity8/Sanae_mesh.png) | [顔](Unity8/Sanae_face.png)・[閉眼](Unity8/Sanae_blink.png)・[うなずき](Unity8/Sanae_nod.png) |
| アリス | ![設定前](Unity8/Alice_before.png) | ![再生直後](Unity8/Alice_standing.png) | ![設定後](Unity8/Alice_mesh.png) | [顔](Unity8/Alice_face.png)・[閉眼](Unity8/Alice_blink.png)・[うなずき](Unity8/Alice_nod.png) |
| 橙 | ![設定前](Unity8/Chen_before.png) | ![再生直後](Unity8/Chen_standing.png) | ![設定後](Unity8/Chen_mesh.png) | [顔](Unity8/Chen_face.png)・[閉眼](Unity8/Chen_blink.png)・[うなずき](Unity8/Chen_nod.png) |
| チルノ | ![設定前](Unity8/Cirno_before.png) | ![再生直後](Unity8/Cirno_standing.png) | ![設定後](Unity8/Cirno_mesh.png) | [顔](Unity8/Cirno_face.png)・[閉眼](Unity8/Cirno_blink.png)・[うなずき](Unity8/Cirno_nod.png) |
| こいし | ![設定前](Unity8/Koishi_before.png) | ![再生直後](Unity8/Koishi_standing.png) | ![設定後](Unity8/Koishi_mesh.png) | [顔](Unity8/Koishi_face.png)・[閉眼](Unity8/Koishi_blink.png)・[うなずき](Unity8/Koishi_nod.png) |
| レミリア | ![設定前](Unity8/Remilia_before.png) | ![再生直後](Unity8/Remilia_standing.png) | ![設定後](Unity8/Remilia_mesh.png) | [顔](Unity8/Remilia_face.png)・[閉眼](Unity8/Remilia_blink.png)・[うなずき](Unity8/Remilia_nod.png) |
| 萃香 | ![設定前](Unity8/Suika_before.png) | ![再生直後](Unity8/Suika_standing.png) | ![設定後](Unity8/Suika_mesh.png) | [顔](Unity8/Suika_face.png)・目なし・[うなずき](Unity8/Suika_nod.png) |

## 霊夢の先行試験

[霊夢の報告](Reimu_BaseMatch/README.md) ・ [ログ](Reimu_BaseMatch/results.txt) ・ [立ち姿](Reimu_BaseMatch/standing.png) ・ [口13種と表情](Reimu_BaseMatch/)

先行試験と8体の試験では掴む点の選び方が違います。数値は各試験内で比較してください。各フォルダの index.html は画像と一緒に取得するとオフラインで開けます。