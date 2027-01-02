// @ts-check
// 手を上げた時に、体まで傾かないようにする部品。
//   カメラは両肩の高さの差から体の傾きを読む。片手を上げると肩も上がるので、手を振っただけでキャラの体が傾いていた。
//   上腕とひじの角度が、正面に登録した時から大きく変わっている間は、手が動く前の体の傾きのままにする。体ごと傾けた時は、腕も一緒に傾くので、止めない。
// 腕の角度の測り方と、止め始める角度は、mesh-avatar-studio(MIT、(c) 2026 Yuki Shindo)の src/live/body-tracking.ts(readArm・ArmPose・BodyPose)から。条文は LD_claude/Rig/mesh_avatar/LICENSES.txt。

/** @typedef {{ x: number, y: number, visibility?: number, presence?: number }} Point */
/** @param {number} v */ const clamp01 = (v) => Math.max(0, Math.min(1, Number.isFinite(v) ? v : 0));
/** @param {number} a @param {number} b @param {number} v */ const ease = (a, b, v) => { const t = clamp01((v - a) / (b - a)); return t * t * (3 - 2 * t); };
/** @param {number} v @param {number} from */ const turned = (v, from) => ((v - from + 540) % 360) - 180;
/** @param {Point | undefined} p @returns {p is Point} */ const seen = (p) => !!p && [p.x, p.y].every(Number.isFinite) && (p.visibility ?? 0) >= 0.55 && (p.presence ?? 1) >= 0.5;
const DEG = 180 / Math.PI;

/** 画面の上での、上腕の向き(度、体の傾きを引いた物)と、ひじの曲がり(度)。見えない所は null
 * @param {Point[] | undefined} points @param {number} aspect @param {0 | 1} side */
export function readArm(points, aspect, side) {
  const [s, e, w] = [11, 13, 15].map((i) => points?.[i + side]), a = points?.[11], b = points?.[12];
  if (!seen(s) || !seen(e) || !seen(a) || !seen(b)) return { upper: null, bend: null };
  const roll = Math.atan2(a.y - b.y, Math.abs(a.x - b.x) * aspect) * DEG;
  const ux = (e.x - s.x) * aspect, uy = e.y - s.y, long = Math.hypot(ux, uy); if (long < 0.02) return { upper: null, bend: null };
  const upper = Math.atan2(ux, uy) * DEG + roll; if (!seen(w)) return { upper, bend: null };
  const vx = (w.x - e.x) * aspect, vy = w.y - e.y, fore = Math.hypot(vx, vy); if (fore < 0.02) return { upper, bend: null };
  return { upper, bend: Math.acos(Math.max(-1, Math.min(1, (ux * vx + uy * vy) / (long * fore)))) * DEG };
}

export class ArmGuard {
  /** [左の上腕, 左のひじ, 右の上腕, 右のひじ] @type {{ value: number, rest: number | null, at: number }[]} */
  parts = this.fresh(); lean = 0; held = 0; then = 0;
  fresh() { return Array.from({ length: 4 }, () => ({ value: 0, rest: /** @type {number | null} */ (null), at: -Infinity })); }
  reset() { this.parts = this.fresh(); this.lean = this.held = 0; }
  /** 今の腕を、ふだんの腕として登録する @param {number} now */
  calibrate(now) { for (const p of this.parts) p.rest = now - p.at <= 500 ? p.value : null; this.lean = this.held = 0; }
  /** @param {{ landmarks: Point[][] }} result @param {number} now @param {number} [aspect] */
  update(result, now, aspect = 4 / 3) {
    for (const side of /** @type {const} */ ([0, 1])) { const r = readArm(result.landmarks[0], aspect, side); [r.upper, r.bend].forEach((v, i) => { if (v === null) return; const p = this.parts[side * 2 + i]; p.value = v; p.at = now; p.rest ??= v; }); }
  }
  /** 腕が動いている強さ(0〜1)。見えなくなったら、少し待ってから忘れる @param {number} now */
  activity(now) {
    return this.parts.reduce((most, p, i) => p.rest === null ? most : Math.max(most, Math.exp(-Math.max(0, now - p.at - 500) / 200) * (i % 2 ? ease(15, 45, Math.abs(p.value - p.rest)) : ease(10, 30, Math.abs(turned(p.value, p.rest))))), 0);
  }
  /** 体の傾きのうち、信じてよい分。手を下ろした後は、肩の値が落ち着くまで、少しずつ放す @param {number} lean @param {number} now */
  hold(lean, now) {
    const back = this.held * Math.exp(-Math.max(0, now - this.then) / 300); this.then = now; this.held = Math.max(this.activity(now), back < 0.01 ? 0 : back);
    if (this.held === 0) this.lean = lean; return lean + (this.lean - lean) * this.held;
  }
}
