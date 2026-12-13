# STS2 実況の仕組み(オペねこがプレイして実況する見せ方)

2026-11-15 に入れたもの。実機(Unity・実プレイ)での確認はまだ。確認できた範囲は、末尾の「確認状況」。

## 流れ
```
sts2_ai(--stream) ──出来事(events.jsonl)──▶ game_events.py ──喋る/記録のみ──▶ LLM ──▶ 声・字幕
        │ turn_plan(ターンの作戦)                       └─体の反応(react)──▶ Unity: OpenekoPlayReact
        └─ 喋り終わるまで待つ(既存の hold)
```
- 喋るかどうかは、重要度とクールダウンで決まる(既存)。**体の反応は、喋らない出来事でも出る**(視聴者には、黙っていても反応しているように見える)。
- 手と腕は無いので、「画面を見る・体で反応する」で遊んでいる感じを出す。人格ファイルに「手の動作は話さない」を足した。

## 足したもの
| 場所 | 内容 |
|---|---|
| `sts2_ai/amadeus_events.py` | `turn_plan()`: ターンの最初の1手の前に、作戦を出来事として流す。ボス・エリートは毎ターン、普通の戦闘は1ターン目だけ(半分)で喋る出来事にして、喋り終わるまで待つ。それ以外は記録のみで、待たない |
| `sts2_ai/sts2_agent.py` | 1行: `aev("turn_plan", s, st, command)`(カードを出す直前) |
| `amadeus/sts2_commentary.json` | **実況の指示**。出来事の種類ごとの「何から話すか」と、共通の注意。保存すれば次の出来事から反映(再起動不要) |
| `amadeus/game_events.py` | 指示を JSON から読む。出来事→反応の対応表(`REACT`)。反応を Unity へ送る |
| `amadeus/tts_unity.py` | `send_react(名前)`: 声なし・字幕なしで、体の反応だけを送る(既存の「ジェスチャーだけ」index -200) |
| `amadeus/Openeko_character.json` | 【体の見え方】: 手の動作は話さない |
| `Assets/Openeko/Scripts/OpenekoPlayReact.cs` | 体と視線の反応。Inspector は日本語 |
| `Assets/Editor/OpenekoSetupPlayReact.cs` | メニュー `Openeko > Add Play React (プレイ中の反応)`。ALL メニューにも入れた(14番目) |
| `Assets/Openeko/Scripts/OpenekoVoiceReceiver.cs` | 受け取った名前を OpenekoPlayReact へ渡す |

## 出来事と反応
| 出来事 | 反応 |
|---|---|
| ボス戦・エリート戦の開始、(喋る)ターンの作戦 | `lean_in` 前のめり |
| 大ダメージ | `flinch` びくっ(体が跳ねて少し傾く) |
| 瀕死 | `worry` はらはら |
| 戦闘に勝つ | `relief` ほっと(頷き) |
| エリート・ボス撃破、ランのクリア | `cheer` 喜んで2回跳ねる + 笑顔 |
| ランに負ける | `slump` しょんぼり(沈む + 首をかしげる + 悲しい表情) |
| AI が迷っている | `think` 首をかしげて視線を上に |
| 最初の出来事 / ラン終了 | `play_on` / `play_off`(プレイ中は、ゲーム画面を見て、ときどきカメラを見る) |

## 調整するところ
- 実況の言い方・長さ: `amadeus/sts2_commentary.json`
- 喋る頻度: `game_events.py` の `COOLDOWN_SEC*`、`turn_plan` は `amadeus_events.py` の `important`(ボス・エリート毎ターン / 普通は1ターン目の半分)
- 体の動きの大きさ・視線: Unity の Openeko Play React の Inspector(`ゲーム画面の向き` は、ゲーム画面が **アバターのどちら側にあるか** に合わせる。初期値は左)
- 反応が出すぎるとき: `game_events.py` の `REACT_MIN_GAP`(秒)

## Unity で試す
1. `Openeko > Add Play React (プレイ中の反応)` を押す(受信側があるシーンで)。
2. Play して、キー 1〜6 で、前のめり / びくっ / 喜ぶ / しょんぼり / 考える / プレイ中の視線、を確認。
3. 見た目が合わないときは、Inspector の数字を直す。

## 戻し方
- Python 側: 各ファイルの `.bak_20261115a`(同じフォルダ)に戻す。`sts2_agent.py` は1行(`aev("turn_plan"...`)を消すだけでよい。
- Unity 側: Openeko Play React のチェックを外す(体は元の動きに戻る)。受信側は、`_退避/バックアップ/PlayReact_20261115/OpenekoVoiceReceiver.cs.txt`。

## 確認状況
- ○ Python の構文、sts2_ai の既存テスト 1173 件、実況の指示の組み立て、`turn_plan` の出力、Unity への送信の形式(擬似の受け手で確認)、出来事から反応が出る流れ(擬似)
- △ C# は、この環境にコンパイラが無く、Unity での確認がまだ。**最初に Unity を開いて、コンソールのエラーを見る**
- △ 実プレイでの、待ち時間の体感・喋りの内容・反応の大きさ
