// @ts-check
// 顔を読む部品(web/tracking.js・web/body-tracking.js)の値を、LD の14個の数字(Unity の LDFaceValues)へ直す。
// LD の向きは、すべて「画面で見た」左右。右を向く・上を向く・左へ傾くのが正。目は画面の左・右。
//
// 元の web/live2d-face.js とは、次の所が違う(標準の顔の形を描いた絵と、写真を回した物を本物の MediaPipe に読ませて測った):
//   視線の左右 … 元の gazeX は、顔の向きと逆の符号で出るので、反対にする
//   体の傾き   … 元の体の roll は、画面で時計回りが正。頭の roll は反時計回りが正なので、そろえる
//   目の開き   … 閉じた目でも eyeBlink は 0.45〜0.7 ほどで止まるので、「閉じたと見る所」を決めて、そこで全部閉じる

/** 並びは Unity の LDFaceValues と同じ */
export const NAMES = ["angleX", "angleY", "angleZ", "bodyX", "bodyY", "bodyZ", "eyeL", "eyeR", "gazeX", "gazeY", "mouthOpen", "mouthForm", "browY", "eyeSmile"];
export const LABELS = ["顔の左右", "顔の上下", "首の傾き", "", "", "体の傾き", "左の目", "右の目", "視線の左右", "視線の上下", "口の開き", "口の形", "眉", "笑った目"];
export const FULL = [30, 30, 30, 30, 30, 15, 1, 1, 1, 1, 1, 1, 1, 1];

/** @param {number} v @param {number} a @param {number} b */
const clamp = (v, a, b) => Math.max(a, Math.min(b, Number.isFinite(v) ? v : 0));

/** まばたきの値 → 目の開き(0〜1)。rest: 登録した正面の時の値、shut: 閉じたと見る値 @param {number} blink @param {number} rest @param {number} shut */
export function eyeOpen(blink, rest, shut) {
  const from = Math.min(rest + 0.06, 0.45), to = Math.max(from + 0.15, shut);
  const open = 1 - clamp((blink - from) / (to - from), 0, 1);
  return open < 0.2 ? 0 : open; // ほとんど閉じたら、閉じきる(薄目のまま止まって見えないように)
}

/** arms: 手を上げた時に、体の傾きを止める部品(使わなければ null) @typedef {{ mirror: boolean, shut: number, body: boolean, arms?: import("./ld-arms.js").ArmGuard | null, now?: number }} MapOptions */

export class LDMap {
  open = [1, 1]; // 画面の左・右
  /**
   * @param {import("./web/tracking.js").FacePose} pose
   * @param {Record<string, number>} p sample() の params
   * @param {{ params: Record<string, number>, weight: number } | null} body
   * @param {number} dt @param {MapOptions} o
   */
  values(pose, p, body, dt, o) {
    const face = pose.face, rest = pose.neutral;
    // 鏡: 自分の左目は、画面の左の目になる
    const sides = o.mirror ? ["eyeBlinkLeft", "eyeBlinkRight"] : ["eyeBlinkRight", "eyeBlinkLeft"];
    sides.forEach((key, i) => {
      const want = face ? eyeOpen(face.shapes[key] ?? 0, rest?.shapes[key] ?? 0.1, o.shut) : 1;
      this.open[i] = want < this.open[i] ? want : this.open[i] + (want - this.open[i]) * (1 - Math.exp(-dt / 0.03)); // 閉じるのはすぐ、開くのは少しだけなめらかに
    });
    let torso = o.body && body ? body.params.bodyAngleZ : 0; if (o.arms && body) torso = o.arms.hold(torso, o.now ?? 0);
    const lean = p.angleZ * 0.2 - (o.body && body ? torso * body.weight : 0);
    return [p.angleX, -p.angleY, p.angleZ, 0, 0, clamp(lean, -30, 30), this.open[0], this.open[1], -p.gazeX, p.gazeY, p.mouthOpen, p.mouthForm, p.browY, p.eyeSmile]
      .map((v) => Math.round(v * 1000) / 1000);
  }
}
