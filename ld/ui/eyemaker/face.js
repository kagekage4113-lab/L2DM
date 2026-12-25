// まばたき・視線・表情の見え方。Unity の LDFace.cs と LDFaceLayer.shader と同じ式を、画面の中で計算する。
// (Unity で撮った絵ではない。Unity での見た目は、入れてから確かめる)
(function (root) {
'use strict';
const F = {}, cl = (v, a, b) => v < a ? a : v > b ? b : v, sat = v => v < 0 ? 0 : v > 1 ? 1 : v, ss = (a, b, v) => { const t = sat((v - a) / (b - a)); return t * t * (3 - 2 * t); };
F.DEF = { thin: .45, trim: [5, 11], lowerRaiseRate: .35, smileLift: .15, follow: .5, gazeLimit: 7 };
// 表情(LDFace.Preset と同じ数)。lid 上まぶた, smile 笑い目, raise 下まぶた, 眉 [高さ, 内側, 曲がり], 視線, 黒目の大きさ
const P = (lid, smile, raise, h, i, a, gx, gy, iris) => ({ lid, rlid: lid, smile, rsmile: smile, raise, brow: [h, i, a], gx: gx || 0, gy: gy || 0, iris: iris || 1, squeeze: 0, calm: 0 });
F.EXPR = [
  ['ふつう', P(0, 0, 0, 0, 0, 0)], ['にこり', P(.05, 0, .28, 2, 2, 3)], ['笑い', P(1, 1, .3, 4, 0, 3)], ['困り', P(.2, 0, 0, 2, 7, -2, 0, -2)], ['怒り', P(.25, 0, .2, -2, -8, 1)],
  ['驚き', P(-.08, 0, 0, 8, 1, 3, 0, 2, .8)], ['ジト目', P(.42, 0, .15, -1, -2, -2)], ['眠い', P(.6, 0, .1, 0, 3, -1)], ['真面目', P(.06, 0, 0, 0, -4, 0)],
  ['ウィンク', Object.assign(P(0, 0, 0, 0, 0, 0), { lid: 1, smile: 1 })], ['閉じる', P(1, 0, 0, 0, 0, 0)], ['瞳小', P(-.08, 0, 0, 4, 0, 1, 0, 0, .3)], ['はぅ', Object.assign(P(1, 0, 0, 1, 2, 0), { squeeze: 1 })], ['なごみ', Object.assign(P(1, 0, 0, 0, 0, 0), { calm: 1 })],
];
F.curve = (e, lid, smile, raise, o) => {
  o = o || F.DEF; const w = e.w, up = e.up, lo = e.lo, xa = e.xa, xb = e.xb, ms = e.closed && e.closed.length === w, out = new Float32Array(w * 4), Lo = x => lo[x] - raise * o.lowerRaiseRate * (lo[x] - up[x]);
  let a = Lo(xa), b = Lo(xb); const arcH = Math.max(1, xb - xa) * o.smileLift; if (ms) { a = e.closed[xa]; b = e.closed[xb]; }
  for (let x = 0; x < w; x++) { let l = Lo(x); const k = sat((x - xa) / Math.max(1, xb - xa)), ch = a + (b - a) * k, arc = ch - arcH * 4 * k * (1 - k), c = (ms ? e.closed[x] : ch) * (1 - smile) + arc * smile, u = up[x] + lid * (c - up[x]), L = Math.max(0, lid);
    l += L * smile * (c - l); l += (u - l) * L * L * L; l = Math.max(l, u); out[x * 4] = u; out[x * 4 + 1] = l; out[x * 4 + 2] = up[x]; out[x * 4 + 3] = lo[x]; }
  return out;
};
const MODE = [['white', 0], ['iris', 1], ['lower', 3], ['crease', 4], ['lash', 2]]; F.MODE = MODE;
// e: core.js の renderSide の結果。st: {lid, smile, raise, gx, gy, iris, squeeze, calm}。S: 1画素を何倍で描くか。dst: {w,h,d} に重ねる
F.draw = (e, st, S, opt) => {
  opt = Object.assign({}, F.DEF, opt); const W = e.w, H = e.h, w = Math.round(W * S), h = Math.round(H * S), D = new Float32Array(w * h * 4), T = Math.max(0, st.lid), sm = sat(st.smile), cv = F.curve(e, st.lid, sm, sat(st.raise), opt), t4 = [0, 0, 0, 0];
  const C = (x, i) => { x = cl(x, 0, W - 1); const a = Math.floor(x), b = Math.min(W - 1, a + 1), f = x - a; return cv[a * 4 + i] * (1 - f) + cv[b * 4 + i] * f; };
  const zc = e.xa, wc = e.xb, hasTrim = wc > zc, th = 1 - opt.thin * T, shut = ss(.82, .99, T), closing = ss(.7, 1, T) * (1 - sm), s2 = sat(sm * T * 2), kI = Math.max(.2, st.iris || 1), wh = e.layers.white, smp = root.EM.sample;
  const gx = cl(st.gx || 0, e.gazeMin === undefined ? -99 : e.gazeMin, e.gazeMax === undefined ? 99 : e.gazeMax), gy = -(st.gy || 0), ix = e.irisX, iy = e.irisY;
  const corner = (xc, sgn) => { const xi = xc - sgn * 5, s0 = (C(xc, 2) - C(xi, 2)) / (xc - xi), s1 = (C(xc, 0) - C(xi, 0)) / (xc - xi), a = cl(Math.atan(s1) - Math.atan(s0), -1.047, 1.047); return { xc, sgn, cs: Math.cos(-a), sn: Math.sin(-a), r: C(xc, 0), b: C(xc, 2) }; };
  const ca = corner(zc, -1), cb = corner(wc, 1), span = wc - zc, mid = .5 * (zc + wc), fm = Math.floor(mid); let ink = [.21, .13, .10];
  const L = e.layers.lash; if (L) { smp(L, fm + .5, C(fm, 2) - 1.5, t4); if (t4[3] > .3) ink = [t4[0] / t4[3], t4[1] / t4[3], t4[2] / t4[3]]; }
  const cu = C(fm, 0), radius = Math.max(.6, span * .083 * (1 - opt.thin));
  // 何も描かれない所を飛ばすための、部品ごとの枠
  for (const [name, mode] of MODE) {
    const im = e.layers[name]; if (!im || (opt.only && opt.only !== name)) continue; const bb = im.box || (im.box = root.EM.alphaBox(im, .002)); if (!bb) continue;
    let y0 = 0, y1 = H, x0 = Math.max(0, bb[0] - 12), x1 = Math.min(W, bb[2] + 13); if (mode === 0 || mode === 1) { y0 = Math.max(0, bb[1] - 10); y1 = Math.min(H, bb[3] + 11); }
    for (let Y = Math.floor(y0 * S); Y < y1 * S && Y < h; Y++) for (let X = Math.floor(x0 * S); X < x1 * S && X < w; X++) {
      const px = (X + .5) / S, py = (Y + .5) / S, xi = px - .5, u = C(xi, 0), lo = C(xi, 1), up0 = C(xi, 2), lo0 = C(xi, 3); let sx = px, sy = py, a = 1;
      if (mode < 2) { a = sat(py - u + .5) * sat(lo - py + .5) * sat(lo - u); if (!a) continue; if (mode === 1) { sx = ix + (px - gx - ix) / kI; sy = iy + (py - gy - iy) / kI; if (wh) { smp(wh, px, py, t4); a *= t4[3]; } } }
      else if (mode === 2) {
        sy = up0 + (py - u) / th;
        if (hasTrim) { for (const c of [ca, cb]) { const t = sat((c.sgn * (px - c.xc) + 6) / 6); if (!t) continue; const dx = px - c.xc, dy = py - c.r, rx = c.xc + c.cs * dx - c.sn * dy, ry = c.b + (c.sn * dx + c.cs * dy) / th; sx += (rx - sx) * t; sy += (ry - sy) * t; } }
        a = 1 - closing * sat(((u - py) - opt.trim[0]) / (opt.trim[1] - opt.trim[0])); if (hasTrim) a *= 1 - s2 * sat((Math.max(zc - px, px - wc) + 3) / 3); a *= 1 - s2 * sat(((u - py) - 4) / 3);
      } else if (mode === 3) { sy = py - (lo - lo0); a = (1 - sm * T) * (1 - shut); }
      else { sy = py - opt.follow * (u - up0); a = 1 - T; }
      if (a <= 0 && !(mode === 2 && shut > 0)) continue;
      if (sx < 0 || sy < 0 || sx > W || sy > H) { t4[0] = t4[1] = t4[2] = t4[3] = 0; } else smp(im, sx, sy, t4);
      let r = t4[0] * a, g = t4[1] * a, b = t4[2] * a, A = t4[3] * a;
      if (mode === 2 && shut > 0 && hasTrim) {
        const t = (px - mid) / span, cap = sat(span * (.5 - Math.abs(t)) + .5), rr = radius * Math.sqrt(sat(1 - 4 * t * t)); let k = cap * sat(rr + .5 - Math.abs(py - u + .6));
        const dy = Math.abs(py - cu), v = sat(.5 - t * (e.dir < 0 ? 1 : -1)) * span * .31; k += (cap * sat(.5 + span * .065 - Math.abs(dy - v)) - k) * (st.squeeze || 0); k += (cap * sat(.5 + span * .12 - dy) - k) * (st.calm || 0);
        // Unity と同じく、色と不透明度を別々に寄せる
        const c0 = A > 1e-4 ? [r / A, g / A, b / A] : ink, A2 = A + (k - A) * shut; r = (c0[0] + (ink[0] - c0[0]) * shut) * A2; g = (c0[1] + (ink[1] - c0[1]) * shut) * A2; b = (c0[2] + (ink[2] - c0[2]) * shut) * A2; A = A2;
      }
      if (A <= .001) continue; const o = (Y * w + X) * 4, k = 1 - A; D[o] = D[o] * k + r; D[o + 1] = D[o + 1] * k + g; D[o + 2] = D[o + 2] * k + b; D[o + 3] = D[o + 3] * k + A;
    }
  }
  return { w, h, d: D };
};
// 黒目が横に動ける範囲と、黒目の中心。ld.py の書き出しと同じ決め方(両目でそろえる)
F.gaze = (pair, loss) => {
  for (const s of ['L', 'R']) { const e = pair[s], I = e.layers.iris, Wt = e.layers.white, W = e.w, H = e.h, pts = []; let sx = 0, sy = 0; for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (I.d[(y * W + x) * 4 + 3] > .5) { pts.push(x, y); sx += x; sy += y; }
    const n = pts.length / 2 || 1; e.irisX = sx / n; e.irisY = sy / n;
    const band = (x, y) => x >= 0 && x < W && y > e.up[x] && y < e.lo[x], vis = (x, y) => band(x, y) && x >= e.xa && x <= e.xb && (!Wt || Wt.d[(y * W + x) * 4 + 3] > .5);
    const seen = dx => { let c = 0; for (let i = 0; i < pts.length; i += 2) if (vis(pts[i] + dx, pts[i + 1])) c++; return c; }, cut = dx => { let c = 0; for (let i = 0; i < pts.length; i += 2) { const x = pts[i] + dx; if (band(x, pts[i + 1]) && !vis(x, pts[i + 1])) c++; } return c; };
    const b0 = seen(0), pl = e.closed ? 1 - loss / 100 : s === 'L' ? .8 : .95, mi = e.closed ? 1 - loss / 100 : s === 'L' ? .95 : .8; let g1 = 0, g0 = 0; for (let d = 1; d < 16; d++) { if (seen(d) >= pl * b0) g1 = d; else break; } for (let d = 1; d < 16; d++) { if (seen(-d) >= mi * b0) g0 = -d; else break; }
    const c0 = cut(0) + 3; while (g1 > 0 && cut(g1) > c0) g1--; while (g0 < 0 && cut(g0) > c0) g0++; e.gazeMin = g0; e.gazeMax = g1; }
  const L = pair.L, R = pair.R; if (L.closed && R.closed) { L.gazeMin = R.gazeMin = Math.max(L.gazeMin, R.gazeMin); L.gazeMax = R.gazeMax = Math.min(L.gazeMax, R.gazeMax); }
  else { const a = Math.min(L.gazeMax, -R.gazeMin), b = Math.min(-L.gazeMin, R.gazeMax); L.gazeMax = a; L.gazeMin = -b || 0; R.gazeMin = -a || 0; R.gazeMax = b; }
  return pair;
};
// まばたき(LDFace と同じ速さ: 閉じる .08 秒・開く .12 秒)
F.blink = t => { const c = .08, o = .12; if (t < 0 || t > c + o) return 0; const v = t < c ? t / c : 1 - sat((t - c) / o); return v * v * (3 - 2 * v); };
F.sideState = (x, s, blink) => { let lid = cl(s === 'L' ? x.lid : x.rlid, -.3, 1); lid += (blink || 0) * (1 - lid); return { lid, smile: s === 'L' ? x.smile : x.rsmile, raise: x.raise, gx: x.gx, gy: x.gy, iris: x.iris, squeeze: x.squeeze, calm: x.calm }; };
// 眉(LDFace の WriteBrowCurve とシェーダーの _Mode 5 と同じ: 列ごとに上下へずらす)。b: core.js の renderBrow の結果。q: [高さ, 内側, 曲がり]
F.browShift = (b, x, q) => { const s = sat((x - b.inner) / ((b.outer - b.inner) || 1)); return -(q[0] + q[1] * (1 - s) + q[2] * 4 * s * (1 - s)); };
F.drawBrow = (b, q, S) => { const w = Math.round(b.w * S), h = Math.round(b.h * S), D = new Float32Array(w * h * 4), t = [0, 0, 0, 0]; for (let X = 0; X < w; X++) { const px = (X + .5) / S, x = cl(px - .5, 0, b.w - 1), a = Math.floor(x), f = x - a, dy = F.browShift(b, a, q) * (1 - f) + F.browShift(b, Math.min(b.w - 1, a + 1), q) * f; for (let Y = 0; Y < h; Y++) { const sy = (Y + .5) / S - dy; if (sy < 0 || sy > b.h) continue; root.EM.sample(b.im, px, sy, t); const o = (Y * w + X) * 4; D[o] = t[0]; D[o + 1] = t[1]; D[o + 2] = t[2]; D[o + 3] = t[3]; } } return { w, h, d: D }; };
// 話していない時の口(LDFace.Rest と同じ割り当て)
F.REST = { '笑い': 'smile', 'にこり': 'smile', 'ウィンク': 'smile', '困り': 'frown', '怒り': 'flat', 'ジト目': 'flat', '驚き': 'o' };
root.FACE = F; if (typeof module !== 'undefined' && module.exports) module.exports = F;
})(typeof window !== 'undefined' ? window : globalThis);
