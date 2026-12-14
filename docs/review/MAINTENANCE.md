# 保守・統合メモ

## 作業の境界

- 基準は [main f9419a1](https://github.com/kagekage4113-lab/L2DM/tree/f9419a11667ab9a6befff0384188be52240f098e)。整理用の `codex/ld-audit-20261214` で履歴を残して作業。既存ブランチは削除・統合していません。
- [開発ブランチの一覧](branches.csv) は調査時の履歴比較です。mainにないコミットの数を数えたもので、同等の機能を別実装で取り込んだ可能性があります。自動リグ、影の追従、後ろの布の3本は先端までmainの履歴に含まれます。
- Duetは [claude/innerwear](https://github.com/kagekage4113-lab/L2DM/tree/claude/innerwear) で脚のベースと衣装を担当。確認時の先端は `06ce78c`。引き継ぎ文書の存在を確認しました。手元のLDへの取り込み、完成判定は未実施です。進行中のほかの担当はありません。
- [Duetの実装ファイル一覧](duet.csv) で変更が重なるのは `ld/ld.py` と `ld/ldformat.py`。同じファイルの変更が必ず競合するとは限りません。採用済み4枠の経路、既存C2列補正、影と裾、脚追加とUnity出力を分けて照合してください。
- 取り込み時は両方の最新先端を取り直し、別の統合作業で試します。脚なし、通常スカート、スリット、前後の布がある例を比較し、既存の4枠3名で顔も退行していないか確認します。差分確認の例は `git diff --name-status origin/main...origin/claude/innerwear` です。

## 何を保管したか

- 手元の本体とUnity配布用コードを反映。Python 3.10に合わせた部位比較ツールの修正、目4枠・固定17枠、衣装補正、Tキー用のスクリプト・設定を含みます。ローカルの単独の脚実験は対象外です。Unityの配布元37ファイルとプロジェクト内の写しは改行・末尾の空白を除いて照合しました。
- GitHubの整理用ブランチだけで `_old_資料/`、`_使わない/`、`unity_test/_使わない/` の過去データ2,671ファイルを管理対象から外しました。元は基準コミットから復元できます。履歴自体は小さくなりません。今回の変更でサンプル入力、過去の出力、Unityのシーン、`LD_claude` の研究データは変更しません。
- ローカルでは `_old_資料/整理_20261214/` に旧退避物をまとめ、以前の引き継ぎと手順は `docs/history/` に保管。キャラ個別の `gemini/_使わない` と過去の採用候補はそのまま保持。ローカル専用SDKと音声、UnityのLibrary、個人設定を公開対象から除外しました。
- `docs/PROGRESS.md` など初期資料は過去時点の記録です。基準は [現状](STATUS.md) です。ルートの `LD.bat` と `ld/` を使用してください。

## 再点検と復元

```powershell
python -B -X utf8 tools/audit_ld.py --output _audit
python -B -X utf8 ld/tools/regress_input.py
python -B -X utf8 ld/tools/regress_neck_shadow.py
python -B -X utf8 ld/tools/regress_splitface.py
python -B -X utf8 tools/test_eye_HD.py ld
```

監査CSVは出力がない設定も列挙します。処理上の例外は issues.csv で確認できます。合否や再生の保証には使えません。ソースと検査用出力の分離は今後の課題です。既存の `chars/*/out` を追跡から外す前に、再生成に必要な素材を確定し、再現できるものだけを順次移行してください。

過去のフォルダーを確認する場合は、作業中のファイルと混ぜず、次のようにZIPへ取り出せます。

```powershell
git archive --format=zip --output=ld-archive-f9419a1.zip f9419a1 -- _old_資料 _使わない unity_test/_使わない
```
