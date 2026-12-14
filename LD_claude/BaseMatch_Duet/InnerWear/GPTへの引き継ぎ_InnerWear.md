# GPTへの引き継ぎ：InnerWear（衣装の自動適応と色変更）

GitHub: kagekage4113-lab/L2DM のブランチ **claude/innerwear**（この文書を足したコミットが最新。中身の最後の変更は 3e2d8e5）。
**main にも claude/basematch にも入っていない。** main に入れるかどうかは、Unity で確かめた後にユーザーが決める。
依頼書: main の `LD_claude/BaseMatch_Duet/InnerWear/README.md`。

いちばん先にやること: **早苗1体だけ** Unity に入れて、衣装の位置・色・スカートを上げた時の見え方を確かめる（5章）。

## 0. 土台について（大事）
- claude/innerwear は claude/basematch の **5b8fd10（B：スカートと脚の接触まで）から分けた**。そのあとの basematch のコミット（A4 3b01d99・A5 a049d59・9体の out fa88d24・引き継ぎ b4c876e・顔 7回目・霊夢の spec be3988a）は入っていない。
- basematch の最新（be3988a）を innerwear に merge すると、文字の上では衝突しない（Claude が試した。コミットはしていない）。ただし、merge した後の組み立ては試していない。merge するなら、早苗・レミリアで組み立て直して 6回目の結果と比べてほしい。
- `LD_claude/chars/` の spec と out は何も変えていない。衣装を使うキャラは、写しか spec の書き足しで試す。

## 1. 何をしたか（コミット順）

| コミット | 中身 |
|---|---|
| 5d5f975 | C1：衣装の原本 P01〜P04 の取り込み（緑抜き、本体と飾りを分ける、点）。脚の原型への合わせの式。40組の形の試験 |
| c8c5d62 | C2：実キャラの脚に衣装を置く（比べる・自動）。穴・体の縁の判定、点検の絵と一覧 |
| f7800c6 | C3：生地の色を変える（線・陰影・透明度を残す）。Unity の LDInnerWear・シェーダー LD/InnerWear・メニュー「LD/12 衣装の色」 |
| bb124f1 | ドロワーズなど脚の筒がある衣装は、裾がスカートの外に見える時だけ股から下を縮めて中に収める（ユーザーの「短くして隠す」） |
| 67abb2d | C4：残り13体で衣装4種を比べる（18体×4）。股より下の太ももの間を穴と数えない |
| 3e2d8e5 | ドロワーズのはみ出し対策：体（おしり・太もも）が衣装の外に出る所を数え、腰の帯は腰に当てたまま横に広げて覆う |

衣装の原型（`ld/bases/innerwear/`）
- iw_P01_v1 レギュラー（brief）、iw_P02_v1 ドロワーズ（shorts）、iw_P03_v1 紐なしレース（brief）、iw_P04_v1 フリルとリボン（brief）。
- 各フォルダに garment.png（透過の絵）・body.png（本体の白黒）・base.json（腰の左右・腰の中心・股の下端・裾の角の点）。
- フォルダを足すだけで次の組み立てから候補になる（`ld/basematch/registry.py`）。

## 2. 使い方（キャラの spec.json）

```json
"basematch": {"leg": "auto"},
"innerWear": {"mode": "auto", "id": "P01", "color": "#D02030"}
```

- `mode`
  - `off`（書かない時もこれ）：今まで通り。何もしない。
  - `compare`：4種（または id の1種）を置いて比べるだけ。`out/basematch/innerwear_*.png` と `innerwear.json` を書く。**層は足さない**ので out/unity は変わらない。
  - `auto`：id の衣装が**合格の時だけ** `innerwear` の層を足す（描く順 10.2：体の上、肩掛け・スカート・体の手前の下）。合格しない時は今まで通り（層を足さない）。id が無い時は合う順の提案だけ。
- `id`：`P01`〜`P04`（`iw_P01_v1` と書いても良い）。
- `color`：Unity で最初の色。書かない時と、元の色とほぼ同じ時は元の絵の色。絵には焼き込まない（Unity の LDInnerWear が色を持つ）。
- `hemShorten`（既定 true）：裾がスカートの外に見える時に股から下を縮める。false で止まる。
- `widen`（既定 true）：体がはみ出す時に横に広げる。false で止まる。
- 衣装は脚の原型の位置を元に置くので、**`basematch.leg` が `current` だと動かない**（ログに「対象外」と出る）。
- キャラ専用の処理は無い。衣装の形（brief か、脚の筒があるか）と、体の絵の形だけで決める。

## 3. 合格の判定（自動で使う条件）
次の全部を満たした時だけ合格。1つでも外れたら要確認で、auto でも使わない。
- 原型の脚への合わせ：腰の縁のずれの平均 2px 以下、はみ出し・肌の見え 20px 以下、形が合う。
- 止まった絵で、スカートなどに隠れずに見える衣装が 20px 以下（元の絵に無いものを足さない）。
- 衣装と脚の間の、体の無い所（穴）が 20px 以下（太ももの間のすき間は数えない）。
- 腰の横から肌がのぞく・衣装が体の外へ出るのが、それぞれ 20px 以下。
- 体が衣装の外にはみ出すのが 20px 以下（3e2d8e5 から。脚の筒がある衣装だけ）。
- 片側で衣装の幅の 12% より広げた時は「ふくらみを増やした絵を勧める」として要確認。

## 4. 結果（18体×4衣装、合格 23）
一覧: `結果_6回目/キャラ_一覧.csv`（列は依頼書の形）。絵: `結果_6回目/比べ_<キャラ>.jpg`、`ドロワのはみ出し_前後.jpg`。

| キャラ | 脚 | 合格した衣装 |
|---|---|---|
| 早苗 | L04 | P01・P02（裾 0.8 倍）・P03・P04 |
| レミリア | L04 | P01・P02（横に 9% 広げた）・P03・P04 |
| 霊夢 | L09 | P01・P03・P04（P02 は腰ゴムが見える） |
| アリス | L04 | P01・P03・P04 |
| チルノ | L07 | P01・P03・P04 |
| こいし | L07 反転 | P01・P03・P04 |
| 文 | L07 | P01・P03 |
| オペねこ全身 | 現行（位置は L06） | P02（裾 0.4 倍、横に 12% 広げた） |

- 美鈴：なし（スリットから見える・腰が無い）。
- 魔理沙・咲夜・橙・鈴仙・萃香：なし（試験形状の脚。本物の脚の原型待ち）。
- フラン・こころ・パチュリー・妹紅：対象外（合う脚の原型が無い・スカートの層が無い）。
- 妖夢・霊夢30度：素材が足りず組み立てられない（衣装とは関係なし）。

## 5. Unity での確かめ方（Windows、まだ誰も確かめていない）
1. `cd ld` → 早苗の spec（写しでも良い）に `"basematch": {"leg": "auto"}, "innerWear": {"mode": "auto", "id": "P01"}` → `python ld.py build ..\LD_claude\chars\Sanae` → `python ld.py install ..\LD_claude\chars\Sanae ..\unity_test`
2. Unity を複製したプロジェクトで開く。Project で `Assets/LD/Sanae` を選び「LD > 0 シーンを作る」→「LD > 1〜11 一括セットアップ」。Console に「衣装 iw_P01_v1 に色の設定を付けました」が出るか。
3. Hierarchy の `innerwear` を選び、LDInnerWear の「色を変える」をオン、「色」を白・黒・赤・青にして、シワと線が残るか、レースの穴が透けるか。
4. 「LD > 13 スカート・ケープをつまめる網目の布にする」→ 再生してスカートを上げ、衣装が見えるか、スカートの影が衣装の上に1回だけ落ちるか、脚との間にすき間が無いか。脚の接触は OFF を基準に、ON でも見る。
5. 再生中に色を変える。止めた後に色がどうなるか（再生中の変更は Unity の決まりで戻る）。
6. シーンを保存して開き直し、色が残るか。もう一度「12 衣装の色」と一括セットアップ（配置を維持）を押して、LDInnerWear が2つにならないか、色が残るか。
7. 別のキャラ（衣装なし）を同じプロジェクトに入れて、色が移らないか。
8. spec を `"innerWear": {"mode": "off"}` に戻して build と install → 一括セットアップ（配置を維持）で、innerwear の層が外れるか。
9. 「LD > 13b 網目の布を外す」で元に戻るか。
10. ドロワーズ：レミリアで `"id": "P02"` にして同じように入れ、スカートを上げた時に太もも・おしりが衣装の外に出ていないか、広げた横の形が不自然でないか。

ビルドで使う時は、Project Settings > Graphics の Always Included Shaders に `LD/InnerWear` を入れる（LD/Shadow と同じ）。
依頼書にある「左右の動き・急停止・布の扱い」の画面は、Unity が無いので Claude は撮れていない。

## 6. 変わったファイル

Python（組み立て）
- `ld/basematch/innerwear.py`（新規）
  - 合わせ：`solve`（拡大と位置）、`hug`（腰の縁を脚の縁に沿わせる）、`fit`・`verdict`（原型への合わせの判定）。
  - キャラの上：`run_char`（置く・判定・自動採用）、`_char_metrics`（見える・穴・肌・突出）、`_body_edges`。
  - 裾を縮める：`has_leg_tubes`・`shorten`（`SHORTEN_STEPS` 0.9〜0.4）。
  - はみ出し：`overflow`（数える）、`widen`（横に広げる）。値は 367〜373 行の `OVER_TOP`・`OVER_REACH`・`OVER_TOL`・`PUFF`・`HILL`・`JUMP`・`WIDEN_WARN`。
  - 色：`color_params`・`recolor`・`unity_color_info`（Unity のシェーダーと同じ式）。
- `ld/basematch/registry.py`：原型の種類に `innerwear` を足した（必須の点：腰の左右・腰の中心・股の下端）。
- `ld/ld.py`
  - 571 行あたり：`innerWear` の差し込み（脚の原型を比べた後。エラーの時は今まで通りに戻る）。
  - 描く順 `ORDER` に `innerwear=10.2`、`parent_of` で体の子にする。
  - Unity の書き出しの後に `out/unity/Layout/innerwear_color.json`（色の数値）を書く／衣装が無い時は消す。
  - `install`：衣装を外した時に、前に入れた `innerwear.png` と `innerwear_color.json` を消す。
- `ld/bases/innerwear/`（新規）：衣装の原型4種。

Unity（`ld/unity/` と同じ物を `unity_test/Assets/` にも入れてある）
- `Scripts/LDInnerWear.cs`（新規）：Inspector は日本語。「衣装ID」「色を変える(オフ=元の絵の色)」「色」「元の色に戻す(チェックすると戻る)」、見出し「元の絵から測った値(ld.py が書く。ふつうは触らない)」の下に「元の色」「生地の明るさ」「線とみなす暗さ(下)・(上)」「影の深さ」「暗い色でも残す影の幅」「一番濃い影の明るさ」。
- `Shaders/LDInnerWear.shader`（新規）：`LD/InnerWear`。
- `Editor/LDInnerWearSetup.cs`（新規）：メニュー「LD/12 衣装の色 (InnerWear)」。
- `Editor/LDMotionSetup.cs`：一括セットアップに「12 衣装の色」を足した。組み直しても、同じ衣装なら色を残す（測った値は新しい ld.py の値）。

道具（`ld/tools`、Windows で使わなくても良い）
- `innerwear_test.py`（試験。全部合格）、`innerwear_import.py`（原本の取り込み）、`innerwear_fit.py`（合わせの測り直し）
- `innerwear_char_view.py`（点検の絵）、`innerwear_char_table.py`（一覧の CSV）、`innerwear_color_swatch.py`（色見本）

報告: `LD_claude/BaseMatch_Duet/InnerWear/Duet報告_1〜6回目.md`、結果は `結果_1〜6回目/`。

## 7. 元に戻す
- キャラごと：spec の `innerWear` を消すか `"mode": "off"` にして build と install（out/unity は衣装なしと同じになることを、早苗で確かめた）。
- はみ出し対策だけ：`"widen": false`。裾の縮めだけ：`"hemShorten": false`。
- 全部：claude/innerwear を main に入れない。入れた後なら、上の6つのコミットを revert。

## 8. 確かめたこと・まだのこと
- 確かめた（Linux）：`python3 tools/innerwear_test.py` と `python3 tools/basematch_test.py` が全部合格。18体を組み立て直して合格 23。compare は out/unity を変えない。チルノ（P01、#3060D0）で auto の採用を確かめ、check_全体 の差 0px、check_合成 の差 1px。
- まだ：Unity・Windows での見た目と色、C# のコンパイル、動いた時（スカートが上がった時）の見え方、basematch の最新との merge 後の組み立て。
- 待ち：本物の脚の原型（太ももつきの標準の脚、細めで膝下が長い脚）。届けば魔理沙・咲夜・橙・鈴仙・萃香を試せる。
- 霊夢の P02（腰ゴムが上着とスカートのすき間から見える）は、自動では選ばれない。他の合格した衣装は使える。
