# 検証用Editorコード

Windows、Unity 2022.3.62f3。採用済み出力を保持した b4c876e の隔離コピーを使います。既存の作業プロジェクトで実行すると同名の検証用シーンが上書きされる可能性があります。ld.py build は実行しません。

1. 検証用の空の Assets/LD を用意し、ld フォルダから `python ld.py install ../chars/Marisa ../unity_test` と同じ要領で Sanae、Alice、Chen、Cirno、Koishi、Remilia、Suika を入れます。
2. 元の萃香は LD 0 → 1〜11 で停止します。8体を通すときだけ [暫定パッチ](../Unity8/face-fallback.patch) を検証コピーのルートで適用します。これは目と眉の不足を解決するものではありません。
3. BMClothSetup.cs.txt と Eight.cs.txt を検証用 unity_test/Assets/Editor にコピーし、末尾の .txt を外します。BMClothSetup は LD 13 のダイアログを省いた検証用コピーです。
4. Unity のバッチモードで `-batchmode -projectPath <unity_testの絶対パス> -executeMethod Eight.Run -logFile <ログの絶対パス>` を使います。再生中の描画が必要です。終了はテスト側で行います。成果物は unity_test/eight に出ます。公開版ログでは後ろ布がない2体のリンク検査を対象外と明示しました。
5. 霊夢の先行試験だけを再現する場合は別の検証コピーで Reimu を install し、BMClothSetup と BMCheck を使って BMCheck.Run を実行してください。

配布資料だけをまとめる場合、mainを取得済みのリポジトリのルートで次を実行できます。

```
git archive --format=zip --output=UnityReview.zip main:LD_claude/BaseMatch_Duet/UnityReview_b4c876e
```