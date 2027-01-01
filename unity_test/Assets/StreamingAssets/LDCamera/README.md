# LD カメラの画面

Unity（`LDCameraLink`）が、このフォルダを `http://127.0.0.1:50110/` で配り、ブラウザがカメラの顔を読む。映像はブラウザの外へ出ない。Unity へ送るのは14個の数字だけ。

| 場所 | 中身 | 権利 |
|---|---|---|
| `index.html`・`ld-app.js`・`ld-map.js` | LD の画面 | LD |
| `web/` | 顔と体を読む部品。[live2d-add-motion-sample-web-ui](https://github.com/shinshin86/live2d-add-motion-sample-web-ui) の `55307c8` から写した | MIT License, Copyright (c) 2026 Yuki Shindo（[`web/LICENSE`](web/LICENSE)） |
| `vendor/mediapipe/vision_*` | MediaPipe Tasks Vision 0.10.21（npm の `@mediapipe/tasks-vision`、変更なし） | Apache License 2.0, The MediaPipe Authors（[`LICENSE`](vendor/mediapipe/LICENSE)） |
| `vendor/mediapipe/*.task` | 顔と体のモデル（float16、version 1、変更なし） | Apache License 2.0（[`LICENSE`](vendor/mediapipe/LICENSE)・[`POSE-LICENSE`](vendor/mediapipe/POSE-LICENSE)） |

- `web/` で変えたのは `tracking-worker.js` と `body-worker.js` だけ。MediaPipe を外の配布サイトではなく、`vendor/mediapipe` から読むようにした。
- 録画（`LDPerformance.cs`・`LDFaceValues.cs`）の点の間引き・くり返しのつなぎ方・口の形の決め方も、同じリポジトリの考え方をもとに C# で書いた。
- 録画のなめらかさ（11こまの平均）と、言葉で足した動き（`LDWordMotion.cs`・`ld/motion.py`）の点検と点のつなぎ方も、同じリポジトリをもとに LD 用に書き直した。
- MediaPipe は **0.10.21 のまま**にする。後の版は、使った様子を外のサービスへ送る。
- Live2D の SDK とモデルは入っていない。

SHA-256:

```
64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff  face_landmarker.task
59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a  pose_landmarker_lite.task
bf58c9b3f592304422947b51e1f7de360c67d4dfeaa900064352da0c5a7c9115  vision_bundle.cjs
4a97e2520ba506c680ecd6ba6acfb146888afa0e2746d57f205352bc6ebb82eb  vision_wasm_internal.js
f00ec4731faa23b3e714d00e88d4d10e2df5c0a427d3a2b4ae6e3526fdd14ef7  vision_wasm_internal.wasm
```
