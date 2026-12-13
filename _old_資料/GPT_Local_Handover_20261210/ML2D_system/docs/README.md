# Openeko_2D

AI VTuber「オペねこ」の 2D Unity アバター(ML2D = MiniLive2D)。立ち絵のパーツを動かして、まばたき・口パク・感情・視線・しぐさを付ける。
Python 側(アマデウス)から、声・感情・視線・字幕を受け取る。

- Unity 2022.3 / Built-in RP / 2D(正投影)
- 口パク: uLipSync
- 通信: TCP 50007(ヘッダ JSON + WAV)

## 読む順番
00. `ML2D_新キャラ作成ガイド.md` … 次のキャラ(魔理沙など)を頼まれたときの、全体の流れ・共通部品・落とし穴の1枚まとめ
00. `STS2実況の仕組み.md` … ゲーム(STS2)をプレイして実況する見せ方(出来事→声・体の反応)
0. `ML2D_立ち絵フォーマット.md` … 元の立ち絵が満たす形(画像生成AIに頼むときの基準)
1. `作り方メモ.md` … メニューを押す順番、各機能の説明、失敗と学び
2. `命名と階層の規約.md` … 別キャラ用の名前と階層
3. `整理メモ.md` … 不要なもの・足りないものの精査
4. `GPT渡し用_霊夢/` … 別キャラ(霊夢)のパーツを GPT に頼む手順書(パーツごと)。通した記録は `作り方メモ.md` の 12 章

## フォルダ
- `Assets/Openeko/Scripts` … 実行時のスクリプト(Blink / Emotion / Gaze / Idle / Motion / Ears / VoiceReceiver など)
- `Assets/Editor` … メニュー(Openeko > …)と日本語 Inspector
- `Assets/Openeko/Parts` … パーツ画像 / `Weights` … 重み / `LidWarp` … まぶたのデータ / `Layout` … 配置
- `Tools/send_test.py` … Python 側の送信テスト
- `Tools/make_lid_frames.py` … まぶたの間のコマとワープデータの生成
- `Tools/check_visible.py` / `check_inplace.py` … GPT のパーツを、立ち絵と画素で照合
- `Tools/cut_face_sheets.py` / `make_eye_layers.py` / `make_lid_keyframes.py` … 顔のシートを切り出して、目の層とまぶたのコマを作る
- `Tools/assemble_preview.py` … パーツを立ち絵の位置に並べて確認画像と配置ファイルを作る
- `Tools/despill_parts.py` … 緑の縁を消す
- `Tools/new_character.py` … 新キャラ用のまとめ役(init / status / cut / eyes / faces / chunks / spec / install)。使い方は `ML2D_新キャラ作成ガイド.md`
- `Tools/make_chunks.py` … 前髪・リボンを揺らす塊に割る / `Tools/locate_parts.py` … 切り抜き済みパーツの元の位置を画素で探す(予備)
- `Assets/Reimu` … 霊夢(Parts / Layout / LidWarp / scene.unity)

## ライセンス
未定(公開・配布するときに決める)。立ち絵は作者の素材。uLipSync は別ライセンス(`Assets/uLipSync` 内を参照)。
