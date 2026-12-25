// 元絵(R00)との一致率と、元絵への自動合わせ。画面と試験の両方で使う
(function (root) {
'use strict';
const EM = root.EM, FACE = root.FACE, X = {};
const N = { lid: 0, smile: 0, raise: 0, gx: 0, gy: 0, iris: 1, squeeze: 0, calm: 0 };
const crop = (im, x, y, w, h) => { const o = EM.image(w, h); for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) { const X = x + i, Y = y + j; if (X < 0 || Y < 0 || X >= im.w || Y >= im.h) continue; for (let c = 0; c < 4; c++) o.d[(j * w + i) * 4 + c] = im.d[(Y * im.w + X) * 4 + c]; } return o; };
X.crop = crop;
// 目ごとの下ごしらえ: 測る範囲は、元の目の部品がある所のまわりだけ。髪で隠れている所は数えない
X.target = (B, box, under, brow, over, ref) => {
  if (!ref) return null; const x = B.x - box[0], y = B.y - box[1], u = crop(under, x, y, B.w, B.h), o = EM.overImage(crop(brow, x, y, B.w, B.h), crop(over, x, y, B.w, B.h)), r = crop(ref, x, y, B.w, B.h);
  let b = [1e9, 1e9, -1, -1]; for (const k in B.layers) { const q = EM.alphaBox(B.layers[k], .3); if (q) b = [Math.min(b[0], q[0]), Math.min(b[1], q[1]), Math.max(b[2], q[2]), Math.max(b[3], q[3])]; }
  const m = new Uint8Array(B.w * B.h); let n = 0; for (let Y = Math.max(0, b[1] - 3); Y <= Math.min(B.h - 1, b[3] + 3); Y++) for (let Z = Math.max(0, b[0] - 3); Z <= Math.min(B.w - 1, b[2] + 3); Z++) { const p = Y * B.w + Z; if (r.d[p * 4 + 3] > .9 && o.d[p * 4 + 3] < .3) { m[p] = 1; n++; } }
  return { u, o, r, m, n };
};
X.score = (e, T) => {                                     // e: renderSide の結果(黒目の中心を入れてから)
  const q = FACE.draw(e, N, 1), n = T.m.length; let ok = 0, sum = 0;
  for (let p = 0; p < n; p++) { if (!T.m[p]) continue; const i = p * 4, a = 1 - q.d[i + 3], b = 1 - T.o.d[i + 3], k = 1 / (T.r.d[i + 3] || 1); let d = 0, s = 0; for (let c = 0; c < 3; c++) { const v = Math.abs((T.u.d[i + c] * a + q.d[i + c]) * b + T.o.d[i + c] - T.r.d[i + c] * k); d = Math.max(d, v); s += v; } if (d <= .1) ok++; sum += Math.min(.5, .5 * d + s / 6); }
  return { rate: T.n ? ok / T.n : 0, loss: T.n ? sum / T.n : 1 };
};
const center = e => { e.irisX = e.iris.cx - .5; e.irisY = e.iris.cy - .5; return e; }; X.center = center;
// 位置と大きさのつまみだけを少しずつ動かし、元絵に近づく向きへ進める。色や型は変えない
const KNOBS = [['iris', 'x', 6, 60], ['iris', 'y', 6, 60], ['iris', 'w', 6, 25], ['iris', 'h', 6, 25], ['shape', 'x', 4, 40], ['shape', 'y', 4, 40], ['shape', 'w', 5, 20], ['shape', 'h', 6, 25], ['shape', 'angle', 6, 30], ['shape', 'upMid', 8, 40], ['shape', 'loMid', 8, 40], ['shape', 'outY', 8, 40], ['shape', 'inY', 8, 40], ['lash', 'thick', 10, 35]];
const ZERO = { w: 100, h: 100, thick: 100 };
X.fitSide = async (B, p, T, tick) => {
  p = EM.clone(p); p.iris.guard = true; const cost = q => { const e = center(EM.renderSide(B, q)), r = X.score(e, T); let pen = 25 * Math.max(0, EM.irisLoss(e) - .02); for (const [g, k, , lim] of KNOBS) pen += ((q[g][k] - (ZERO[k] || 0)) / lim) ** 2; return { v: r.loss + .0012 * pen, rate: r.rate }; };
  const first = cost(p); let best = first, n = 0; const total = KNOBS.length * 4;
  for (const f of [1, .5, .5, .25]) for (const [g, k, st, lim] of KNOBS) {
    for (const sg of [1, -1]) { let go = true, moved = false; while (go) { const q = EM.clone(p), v = q[g][k] + sg * st * f; if (Math.abs(v - (ZERO[k] || 0)) > lim) break; q[g][k] = Math.round(v * 100) / 100; const c = cost(q); if (c.v < best.v - 1e-6) { best = c; p = q; moved = true; } else go = false; } if (moved) break; }
    n++; if (tick) await tick(n / total);
  }
  if (best.rate < first.rate) return { p: null, before: first.rate, after: first.rate };   // 一致率が上がらない時は変えない
  return { p, before: first.rate, after: best.rate };
};
// おまかせ: 元絵から作れる物(Eye4 の白目・二重・閉じ目の線)に替え、位置と大きさを元絵に合わせる。左右それぞれ、一致率の高い方を取る
X.auto = async (bases, target, tick) => {
  const d = EM.design(); let k = 0;
  for (const s of ['L', 'R']) {
    const a = !!bases[s].auto; d[s].white.type = d[s].crease.type = d[s].close.type = a ? 'auto' : 'own'; if (!target || !target[s]) continue; let best = null;
    for (const w of a ? ['auto', 'own'] : ['own']) { const q = EM.clone(d[s]); q.white.type = w; const r = await X.fitSide(bases[s], q, target[s], async t => { if (tick) await tick((k + t) / 4); }), p = r.p || q, v = X.score(center(EM.renderSide(bases[s], p)), target[s]).rate; if (!best || v > best.v + .004) best = { v, p }; k++; }
    d[s] = best.p;
  }
  return d;
};
root.FIT = X; if (typeof module !== 'undefined' && module.exports) module.exports = X;
})(typeof window !== 'undefined' ? window : globalThis);
