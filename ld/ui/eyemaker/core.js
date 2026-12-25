// キャラメイク: 絵を描く計算(画面の部品は使わない。node でも動く)。前半が目、後ろが眉・口・色
//
// 入力: 元の目の部品(白目・黒目・下まつ毛・二重・上まつ毛)と、上下のまぶたの線(up / lo)
// 出力: 同じ枠の、新しい部品と線。LDFace(Unity) がそのまま読める形
//
// ・長さはすべて「目の幅(目頭〜目尻)」に対する割合。色は元の絵から測った色が初期値。キャラ名では分けない
// ・元の絵は、目の形の点に合わせて網のようになめらかに曲げる(薄板スプライン)。描き足す線は輪郭を計算して塗る
// ・左右は「外(目尻)向き」を + にした同じ値を使う
(function (root) {
'use strict';
const EM = {};
const clamp = (v, a, b) => v < a ? a : v > b ? b : v, lerp = (a, b, t) => a + (b - a) * t;
const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a || 1e-9), 0, 1); return t * t * (3 - 2 * t); };
EM.clamp = clamp; EM.lerp = lerp; EM.smooth = smooth;

// ------------------------------------------------------------ つまみの初期値
EM.side = () => ({
  shape: { tpl: 'own', amt: 100, size: 100, w: 100, h: 100, angle: 0, x: 0, y: 0, inX: 0, inY: 0, outX: 0, outY: 0,
           upIn: 0, upMid: 0, upOut: 0, loIn: 0, loMid: 0, loOut: 0 },
  white: { type: 'own', color: '#ffffff', shade: 45, shadeColor: '#b7aec4' },
  iris: { type: 'own', size: 100, w: 100, h: 100, x: 0, y: 0, colA: null, colB: null, rimColor: null, rim: 45, pattern: 'soft', pat: 50,
          shadow: 55, light: 55, pupil: 'round', pupilSize: 38, pupilH: 120, pupilColor: null, keepHl: true, guard: true },
  hl: [],
  lash: { type: 'own', thick: 100, color: null, inner: 60, outer: 40, wing: 30, wingUp: 20, tufts: 0, tuftLen: 45, tuftLean: 40, tuftFrom: 45 },
  lower: { type: 'own', amount: 100, thick: 100, from: 45, tufts: 0, tuftLen: 35, bag: 0 },
  crease: { type: 'own', y: 0, thick: 100, amount: 100, from: 10, to: 92 },
  close: { type: 'own', depth: 42, arc: 30 },
  brow: { tpl: 'own', thick: 100, len: 100, angle: 0, arch: 0, inY: 0, outY: 0, inW: 100, outW: 100, x: 0, y: 0, amount: 100, color: null },
});
EM.mouth = () => ({ size: 100, w: 100, h: 100, open: 100, x: 0, y: 0, corner: 0, upper: 0, lower: 0, lipColor: null, lipAmount: 80, fang: 'none', fangSize: 50, fangRest: true, line: 100, lineColor: null, inColor: null });
EM.color = () => ({ hair: null, ears: false, brow: true, skin: null, cloth: {} });   // cloth: {もとの色: 替える色}
EM.EYES = ['shape', 'white', 'iris', 'hl', 'lash', 'lower', 'crease', 'close'];        // 目に関わるまとまり(眉は別)
EM.design = () => ({ format: 'ld-eyemaker-design', v: 2, link: true, hlMirror: false, L: EM.side(), R: EM.side(), mouth: EM.mouth(), color: EM.color() });
EM.clone = o => JSON.parse(JSON.stringify(o));
// 古い保存や、足りない項目のあるレシピを、今の形にそろえる(知らない項目は捨てる)
EM.normalize = d => {
  const out = EM.design(); if (!d || typeof d !== 'object') return out;
  const fill = (a, b) => {
    for (const k in a) {
      if (!b || !(k in b)) continue; const v = b[k];
      if (Array.isArray(a[k])) a[k] = (Array.isArray(v) ? v : []).slice(0, 5).map(h => ({ shape: String(h.shape || 'circle'), x: +h.x || 0, y: +h.y || 0,
        size: isFinite(h.size) ? clamp(+h.size, 2, 100) : 24, alpha: isFinite(h.alpha) ? clamp(+h.alpha, 0, 100) : 100, color: isColor(h.color) ? h.color : '#ffffff' }));
      else if (a[k] && typeof a[k] === 'object') fill(a[k], v);
      else if (/^col[AB]$|[cC]olor$|^hair$|^skin$/.test(k)) a[k] = isColor(v) ? v : a[k];
      else if (typeof a[k] === 'number') a[k] = isFinite(v) ? +v : a[k];
      else if (typeof a[k] === 'boolean') a[k] = !!v;
      else if (typeof v === 'string' && v.length < 24) a[k] = v;
    }
  };
  fill(out, { link: d.link, hlMirror: d.hlMirror, L: d.L, R: d.R, mouth: d.mouth, color: d.color }); if (d.link === undefined) out.link = true;
  const cl = d.color && d.color.cloth; if (cl && typeof cl === 'object') for (const k of Object.keys(cl).slice(0, 12)) if (isColor(k) && isColor(cl[k])) out.color.cloth[k] = cl[k];
  if (!d.R && d.L) out.R = EM.clone(out.L);
  return out;
};
const isColor = c => typeof c === 'string' && /^#[0-9a-f]{6}$/i.test(c); EM.isColor = isColor;

// ------------------------------------------------------------ 色
EM.hex = s => [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16) / 255);
EM.toHex = c => '#' + c.map(v => ('0' + Math.round(clamp(v, 0, 1) * 255).toString(16)).slice(-2)).join('');
const lin = v => v <= .04045 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4), gam = v => v <= .0031308 ? 12.92 * v : 1.055 * Math.pow(v, 1 / 2.4) - .055;
const lab = c => {                                      // OKLab(明るさと色みを分ける)
  const r = lin(c[0]), g = lin(c[1]), b = lin(c[2]);
  const l = Math.cbrt(.4122214708 * r + .5363325363 * g + .0514459929 * b), m = Math.cbrt(.2119034982 * r + .6806995451 * g + .1073969566 * b), s = Math.cbrt(.0883024619 * r + .2817188376 * g + .6299787005 * b);
  return [.2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .808675766 * s];
};
const rgb = c => {
  const l = Math.pow(c[0] + .3963377774 * c[1] + .2158037573 * c[2], 3), m = Math.pow(c[0] - .1055613458 * c[1] - .0638541728 * c[2], 3), s = Math.pow(c[0] - .0894841775 * c[1] - 1.291485548 * c[2], 3);
  return [gam(4.0767416621 * l - 3.3077115913 * m + .2309699292 * s), gam(-1.2684380046 * l + 2.6097574011 * m - .3413193965 * s), gam(-.0041960863 * l - .7034186147 * m + 1.707614701 * s)].map(v => clamp(v || 0, 0, 1));
};
EM.lab = lab; EM.rgb = rgb;
const mix = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
const shadeCol = (c, dl, ds) => { const q = lab(c); return rgb([clamp(q[0] + dl, 0, 1), q[1] * (ds || 1), q[2] * (ds || 1)]); };

// ------------------------------------------------------------ 絵(RGBA、不透明度を掛けた小数)
const image = (w, h) => ({ w, h, d: new Float32Array(w * h * 4) }); EM.image = image;
EM.fromU8 = (w, h, u) => { const o = image(w, h), d = o.d; for (let i = 0; i < d.length; i += 4) { const a = u[i + 3] / 255; d[i] = u[i] / 255 * a; d[i + 1] = u[i + 1] / 255 * a; d[i + 2] = u[i + 2] / 255 * a; d[i + 3] = a; } return o; };
EM.toU8 = im => {
  const d = im.d, u = new Uint8ClampedArray(d.length);
  for (let i = 0; i < d.length; i += 4) { const a = d[i + 3]; if (a <= .002) continue; u[i] = d[i] / a * 255; u[i + 1] = d[i + 1] / a * 255; u[i + 2] = d[i + 2] / a * 255; u[i + 3] = a * 255; }
  return u;
};
const over = (dst, i, c, a) => { const d = dst.d, k = 1 - a; d[i] = d[i] * k + c[0] * a; d[i + 1] = d[i + 1] * k + c[1] * a; d[i + 2] = d[i + 2] * k + c[2] * a; d[i + 3] = d[i + 3] * k + a; };
EM.overImage = (dst, src) => { for (let i = 0; i < dst.d.length; i += 4) { const k = 1 - src.d[i + 3]; for (let c = 0; c < 4; c++) dst.d[i + c] = dst.d[i + c] * k + src.d[i + c]; } return dst; };
function sample(im, x, y, o) {                           // 画素の中心が整数+0.5。外は透明
  x -= .5; y -= .5; const x0 = Math.floor(x), y0 = Math.floor(y), fx = x - x0, fy = y - y0, w = im.w, h = im.h, d = im.d;
  o[0] = o[1] = o[2] = o[3] = 0; if (x0 < -1 || y0 < -1 || x0 >= w || y0 >= h) return o;
  for (let j = 0; j < 2; j++) { const yy = y0 + j; if (yy < 0 || yy >= h) continue; const wy = j ? fy : 1 - fy;
    for (let i = 0; i < 2; i++) { const xx = x0 + i; if (xx < 0 || xx >= w) continue; const k = wy * (i ? fx : 1 - fx); if (!k) continue; const p = (yy * w + xx) * 4;
      o[0] += d[p] * k; o[1] += d[p + 1] * k; o[2] += d[p + 2] * k; o[3] += d[p + 3] * k; } }
  return o;
}
EM.sample = sample;
const at = (v, x) => { const n = v.length; x = clamp(x, 0, n - 1); const i = Math.min(n - 2, Math.floor(x)); return n < 2 ? v[0] : v[i] + (v[i + 1] - v[i]) * (x - i); };
EM.at = at;
const median = a => { if (!a.length) return NaN; const s = Array.from(a).sort((p, q) => p - q); return s[s.length >> 1]; };

// ------------------------------------------------------------ 元の目を測る
function alphaBox(im, th) { let a = 1e9, b = 1e9, c = -1, d = -1, n = 0; for (let y = 0; y < im.h; y++) for (let x = 0; x < im.w; x++) if (im.d[(y * im.w + x) * 4 + 3] > th) { n++; if (x < a) a = x; if (x > c) c = x; if (y < b) b = y; if (y > d) d = y; } return n ? [a, b, c, d, n] : null; }
EM.alphaBox = alphaBox;
// e: {name,w,h,xa,xb,up,lo,closed,layers:{white..}} 絵は fromU8 済み。under: 同じ枠の、目の奥の絵(肌の色を測る)
EM.prepare = (e, under) => {
  const B = { name: e.name, w: e.w, h: e.h, x: e.x, y: e.y, dir: e.name === 'L' ? -1 : 1, layers: e.layers, note: [] };
  let up = Float32Array.from(e.up), lo = Float32Array.from(e.lo), xa = e.xa, xb = e.xb;
  const L = e.layers.lash, I = e.layers.iris, lb = alphaBox(L, .5), ib = alphaBox(I, .5);
  if (!lb || !ib) throw new Error('上まつ毛か黒目の絵がありません');
  B.broken = (ib[1] + ib[3]) / 2 - (lb[1] + lb[3]) / 2 > .9 * (lb[2] - lb[0]) || (ib[1] + ib[3]) / 2 < lb[1] || ib[2] < lb[0] || ib[0] > lb[2];   // 黒目がまつ毛から離れた所にある(元の組み立てが崩れている)
  if (xb - xa < .5 * (lb[2] - lb[0]) || xb - xa < .9 * (ib[2] - ib[0])) {
    // 目頭・目尻を測れていない絵: まつ毛の下の縁と黒目の下端から、まぶたの線を作り直す
    B.note.push('目頭と目尻を測れない絵だったので、まつ毛の幅から決めました');
    xa = Math.round(lerp(lb[0], lb[2], .1)); xb = Math.round(lerp(lb[0], lb[2], .9)); const bot = new Float32Array(e.w).fill(NaN);
    for (let x = xa; x <= xb; x++) for (let y = e.h - 1; y >= 0; y--) if (L.d[(y * e.w + x) * 4 + 3] > .5 && y < ib[3]) { bot[x] = y + .5; break; }
    let last = NaN; for (let x = xa; x <= xb; x++) { if (isNaN(bot[x])) bot[x] = last; else last = bot[x]; } last = NaN; for (let x = xb; x >= xa; x--) { if (isNaN(bot[x])) bot[x] = last; else last = bot[x]; }
    const mid = (xa + xb) / 2, hw = (xb - xa) / 2; for (let x = 0; x < e.w; x++) { const q = clamp(x, xa, xb); up[x] = bot[q]; const t = (q - mid) / hw; lo[x] = Math.max(up[x] + 1, lerp(ib[3] + 1.5, (bot[xa] + bot[xb]) / 2 + 1, t * t)); }
    up = gauss(up, 1.5); e = Object.assign({}, e, { closed: null, up, lo, xa, xb });
  }
  Object.assign(B, { up, lo, xa, xb, closed: e.closed ? Float32Array.from(e.closed) : null });
  B.U = xb - xa; B.inX = B.dir < 0 ? xb : xa; B.outX = B.dir < 0 ? xa : xb;
  B.iris = { cx: (ib[0] + ib[2] + 1) / 2, cy: (ib[1] + ib[3] + 1) / 2, rx: (ib[2] - ib[0] + 1) / 2, ry: (ib[3] - ib[1] + 1) / 2 };
  // 上まつ毛の厚み: 目頭〜目尻の、線より上の不透明な縦の長さの中央値
  const th = []; for (let x = xa; x <= xb; x++) { let n = 0; for (let y = Math.round(up[x]); y >= 0 && L.d[(y * e.w + x) * 4 + 3] > .4; y--) n++; if (n) th.push(n); }
  B.thick = clamp(median(th) || B.U * .09, .04 * B.U, .2 * B.U);
  B.cols = measureColors(B, under);
  return B;
};
function measureColors(B, under) {
  const W = B.w, pick = (im, f) => { const a = []; for (let y = 0; y < B.h; y++) for (let x = 0; x < W; x++) { const p = (y * W + x) * 4, A = im.d[p + 3]; if (A < .9) continue; const c = [im.d[p] / A, im.d[p + 1] / A, im.d[p + 2] / A]; if (f(x, y, c)) a.push(c); } return a; };
  const med = (a, def) => a.length < 3 ? def : [0, 1, 2].map(i => median(a.map(c => c[i]))), I = B.iris, L = B.layers;
  const isHl = c => { const q = lab(c); return q[0] > .86 && Math.hypot(q[1], q[2]) < .06; };
  const uv = (x, y) => [(x + .5 - I.cx) / I.rx, (y + .5 - I.cy) / I.ry], R = (x, y) => Math.hypot(...uv(x, y));
  const body = med(pick(L.iris, (x, y, c) => R(x, y) < .85 && !isHl(c)), [.4, .25, .2]);
  const top = med(pick(L.iris, (x, y, c) => { const [u, v] = uv(x, y); return v < -.25 && Math.hypot(u, v) < .85 && Math.hypot(u, v) > .35 && !isHl(c); }), body);
  const bot = med(pick(L.iris, (x, y, c) => { const [u, v] = uv(x, y); return v > .3 && Math.hypot(u, v) < .85 && !isHl(c); }), body);
  const rim = med(pick(L.iris, (x, y) => R(x, y) > .9), shadeCol(top, -.1));
  const core = pick(L.iris, (x, y) => R(x, y) < .4).sort((a, b) => lab(a)[0] - lab(b)[0]);
  const lash = pick(L.lash, () => true).sort((a, b) => lab(a)[0] - lab(b)[0]);
  const wh = pick(L.white || L.iris, (x, y) => R(x, y) > 1.05 && y > B.up[clamp(x, 0, W - 1)] + 2).sort((a, b) => lab(b)[0] - lab(a)[0]);
  const skin = under ? med(pick(under, (x, y) => y > I.cy + I.ry && y < I.cy + 1.8 * I.ry && Math.abs(x - I.cx) < I.rx), [.99, .88, .8]) : [.99, .88, .8];
  return { top, bot, rim, body, pupil: med(core.slice(0, Math.max(4, core.length >> 2)), shadeCol(top, -.15)), line: med(lash.slice(0, Math.max(4, lash.length >> 1)), [.2, .13, .11]),
    white: med(wh.slice(0, Math.max(4, wh.length >> 1)), [1, 1, 1]), skin };
}
const gauss = (v, s) => { const r = Math.ceil(3 * s), n = v.length, o = new Float32Array(n), k = []; let t = 0; for (let i = -r; i <= r; i++) { const q = Math.exp(-i * i / (2 * s * s)); k.push(q); t += q; } for (let x = 0; x < n; x++) { let a = 0; for (let i = -r; i <= r; i++) a += v[clamp(x + i, 0, n - 1)] * k[i + r]; o[x] = a / t; } return o; };
EM.gauss = gauss;

// ------------------------------------------------------------ 目の形
// 点の並び: 目頭, 上3つ(1/4・まん中・3/4), 目尻, 下3つ。型は目の幅=1、目頭と目尻のまん中が原点、x は外向き、y は下向き
const KS = [.25, .5, .75];
EM.TEMPLATES = {
  own:     { label: 'もとの形' },
  normal:  { label: 'ふつう',     w: 1,    c: [.02, .0],    up: [-.28, -.36, -.32], lo: [.36, .41, .34] },
  round:   { label: 'まんまる',   w: 1,    c: [.02, .03],   up: [-.38, -.48, -.43], lo: [.40, .46, .41] },
  droop:   { label: 'たれ目',     w: 1.02, c: [-.07, .13],  up: [-.34, -.38, -.24], lo: [.28, .41, .42] },
  sharp:   { label: 'つり目',     w: 1.04, c: [.07, -.10],  up: [-.23, -.35, -.36], lo: [.36, .36, .25] },
  cat:     { label: 'ねこ目',     w: 1.02, c: [.08, -.13],  up: [-.29, -.45, -.44], lo: [.40, .42, .27] },
  almond:  { label: '切れ長',     w: 1.12, c: [.06, -.06],  up: [-.15, -.23, -.23], lo: [.25, .28, .19] },
  jito:    { label: 'ジト目',     w: 1,    c: [-.03, -.01], up: [-.09, -.10, -.10], lo: [.34, .39, .33] },
  soft:    { label: 'おっとり',   w: 1.02, c: [-.02, .07],  up: [-.24, -.30, -.23], lo: [.27, .34, .31] },
};
function basePoints(B) {
  const px = k => B.inX + (B.outX - B.inX) * k, y = (v, k) => at(v, px(k)), P = [], c = k => (y(B.up, k) + y(B.lo, k)) / 2;
  P.push([px(0), c(0)]); KS.forEach(k => P.push([px(k), y(B.up, k)])); P.push([px(1), c(1)]); KS.forEach(k => P.push([px(k), y(B.lo, k)]));
  return P;
}
function targetPoints(B, s) {
  const P = basePoints(B), U = B.U, d = B.dir, cx = (P[0][0] + P[4][0]) / 2, cy = (P[0][1] + P[4][1]) / 2, T = EM.TEMPLATES[s.tpl];
  let Q = P.map(p => [d * (p[0] - cx) / U, (p[1] - cy) / U]);
  if (T && T.up) {
    const a = s.amt / 100, w = T.w, tp = [[-.5 * w, T.c[0]], ...KS.map((k, i) => [(k - .5) * w, T.up[i]]), [.5 * w, T.c[1]], ...KS.map((k, i) => [(k - .5) * w, T.lo[i]])];
    // 型は、まぶたの間のまん中を元の目に合わせて置く(目の高さが上下に飛ばない)
    const m = (Q[2][1] + Q[6][1]) / 2 - (T.up[1] + T.lo[1]) / 2; Q = Q.map((q, i) => [lerp(q[0], tp[i][0], a), lerp(q[1], tp[i][1] + m, a)]);
  }
  const u = 1 / 100, add = [[s.inX * -.0025, s.inY * -.0025], [0, s.upIn * -.0025], [0, s.upMid * -.0025], [0, s.upOut * -.0025], [s.outX * .0025, s.outY * -.0025], [0, s.loIn * .0025], [0, s.loMid * .0025], [0, s.loOut * .0025]];
  Q = Q.map((q, i) => [q[0] + add[i][0], q[1] + add[i][1]]);
  const my = (Q[2][1] + Q[6][1]) / 2, sx = s.size * u * s.w * u, sy = s.size * u * s.h * u, th = -s.angle * .3 * Math.PI / 180, cs = Math.cos(th), sn = Math.sin(th);
  return { src: P, dst: Q.map(q => { const X = q[0] * sx, Y = (q[1] - my) * sy, a = X * cs - Y * sn, b = X * sn + Y * cs; return [cx + d * (a + s.x * .003) * U, cy + (b + my - s.y * .003) * U]; }) };
}
EM.shapePoints = (B, s) => targetPoints(B, s);

function solve(A, b) {                                    // 連立方程式(小さい物だけ)。b は列ごとの値の並び
  const n = A.length, m = b[0].length; for (let i = 0; i < n; i++) { let p = i; for (let r = i + 1; r < n; r++) if (Math.abs(A[r][i]) > Math.abs(A[p][i])) p = r; [A[i], A[p]] = [A[p], A[i]]; [b[i], b[p]] = [b[p], b[i]];
    const v = A[i][i] || 1e-12; for (let r = 0; r < n; r++) { if (r === i) continue; const f = A[r][i] / v; if (!f) continue; for (let c = i; c < n; c++) A[r][c] -= f * A[i][c]; for (let c = 0; c < m; c++) b[r][c] -= f * b[i][c]; } }
  return b.map((r, i) => r.map(v => v / (A[i][i] || 1e-12)));
}
const RB = r2 => r2 < 1e-12 ? 0 : .5 * r2 * Math.log(r2);
function tps(from, to, U) {                               // from の点を to へ運ぶ、なめらかな写像
  const n = from.length, o = from[0], F = from.map(p => [(p[0] - o[0]) / U, (p[1] - o[1]) / U]), A = [], b = [], reg = 2e-4;
  for (let i = 0; i < n; i++) { const r = []; for (let j = 0; j < n; j++) r.push(RB((F[i][0] - F[j][0]) ** 2 + (F[i][1] - F[j][1]) ** 2) + (i === j ? reg : 0)); A.push(r.concat([1, F[i][0], F[i][1]])); b.push([(to[i][0] - from[i][0]) / U, (to[i][1] - from[i][1]) / U]); }
  for (let k = 0; k < 3; k++) { const r = []; for (let j = 0; j < n; j++) r.push(k ? F[j][k - 1] : 1); A.push(r.concat([0, 0, 0])); b.push([0, 0]); }
  const w = solve(A, b);
  return (x, y) => { const X = (x - o[0]) / U, Y = (y - o[1]) / U; let a = w[n][0] + w[n + 1][0] * X + w[n + 2][0] * Y, c = w[n][1] + w[n + 1][1] * X + w[n + 2][1] * Y; for (let j = 0; j < n; j++) { const k = RB((X - F[j][0]) ** 2 + (Y - F[j][1]) ** 2); a += w[j][0] * k; c += w[j][1] * k; } return [x + a * U, y + c * U]; };
}
function warpMap(B, s) {
  const T = targetPoints(B, s); let moved = 0; T.src.forEach((p, i) => { moved = Math.max(moved, Math.hypot(p[0] - T.dst[i][0], p[1] - T.dst[i][1])); });
  const W = B.w, H = B.h; if (moved < .02) return { same: true, fwd: (x, y) => [x, y], dst: T.src, soft: 1 };
  const G = 4, gw = Math.ceil(W / G) + 2, gh = Math.ceil(H / G) + 2; let q = 1, dst, grid, f;
  for (let tr = 0; tr < 9; tr++, q *= .85) {              // 網が裏返る形は、裏返らない所まで弱める
    dst = T.dst.map((p, i) => [lerp(T.src[i][0], p[0], q), lerp(T.src[i][1], p[1], q)]); f = tps(dst, T.src, B.U); grid = new Float32Array(gw * gh * 2);
    for (let j = 0; j < gh; j++) for (let i = 0; i < gw; i++) { const r = f(i * G, j * G); grid[(j * gw + i) * 2] = r[0]; grid[(j * gw + i) * 2 + 1] = r[1]; }
    let bad = false; const bx = [Math.min(...dst.map(p => p[0])) - .3 * B.U, Math.min(...dst.map(p => p[1])) - .25 * B.U, Math.max(...dst.map(p => p[0])) + .3 * B.U, Math.max(...dst.map(p => p[1])) + .15 * B.U];
    for (let j = 0; j < gh - 1 && !bad; j++) for (let i = 0; i < gw - 1; i++) { const x = i * G, y = j * G; if (x < bx[0] || x > bx[2] || y < bx[1] || y > bx[3]) continue; const a = (j * gw + i) * 2, r = a + 2, d = a + gw * 2;
      const det = ((grid[r] - grid[a]) * (grid[d + 1] - grid[a + 1]) - (grid[r + 1] - grid[a + 1]) * (grid[d] - grid[a])) / (G * G); if (det < .12) { bad = true; break; } }
    if (!bad) break;
  }
  const mx = new Float32Array(W * H), my = new Float32Array(W * H);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const gx = (x + .5) / G, gy = (y + .5) / G, i = Math.floor(gx), j = Math.floor(gy), u = gx - i, v = gy - j, a = (j * gw + i) * 2, d = a + gw * 2, p = y * W + x;
    for (let c = 0; c < 2; c++) (c ? my : mx)[p] = (grid[a + c] * (1 - u) + grid[a + 2 + c] * u) * (1 - v) + (grid[d + c] * (1 - u) + grid[d + 2 + c] * u) * v; }
  return { same: false, mx, my, fwd: tps(T.src, dst, B.U), dst, soft: q };
}
function curveThrough(B, m, v) {                          // 元の線 v が、曲げた後にどの高さへ来るか(列ごと)
  if (m.same) return Float32Array.from(v); const o = new Float32Array(B.w), W = B.w;
  for (let x = 0; x < W; x++) { let prev = null, hit = null; for (let y = 0; y < B.h; y++) { const p = y * W + x, f = m.my[p] - .5 - (at(v, m.mx[p] - .5) - .5) - .5; if (prev !== null && prev < 0 && f >= 0) { hit = y + .5 - f / (f - prev || 1e-6); break; } prev = f; } o[x] = hit === null ? NaN : hit; }
  let l = NaN; for (let x = 0; x < W; x++) { if (isNaN(o[x])) o[x] = l; else l = o[x]; } l = NaN; for (let x = W - 1; x >= 0; x--) { if (isNaN(o[x])) o[x] = l; else l = o[x]; } return o;
}
function warp(im, m, W, H, ymap) {                        // ymap: 出力の画素の、見に行く高さを変える(まつ毛の太さなど)
  if (m.same && !ymap) return { w: im.w, h: im.h, d: Float32Array.from(im.d) };
  const o = image(W, H), t = [0, 0, 0, 0];
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { let X = x + .5, Y = y + .5; if (ymap) Y = ymap(x, Y);
    if (!m.same) { const q = Y - .5, j = clamp(Math.floor(q), 0, H - 2), f = clamp(q - j, 0, 1), p = j * W + x; X = lerp(m.mx[p], m.mx[p + W], f); Y = lerp(m.my[p], m.my[p + W], f); }
    sample(im, X, Y, t); const p = (y * W + x) * 4; o.d[p] = t[0]; o.d[p + 1] = t[1]; o.d[p + 2] = t[2]; o.d[p + 3] = t[3]; }
  return o;
}

// ------------------------------------------------------------ 塗りつぶし(縁はなめらか)
function fillPoly(M, W, H, pts, amount) {
  const SS = 4; let y0 = 1e9, y1 = -1e9; for (const p of pts) { y0 = Math.min(y0, p[1]); y1 = Math.max(y1, p[1]); } y0 = Math.max(0, Math.floor(y0)); y1 = Math.min(H - 1, Math.ceil(y1)); const row = new Float32Array(W), n = pts.length;
  for (let y = y0; y <= y1; y++) { row.fill(0); let any = false;
    for (let s = 0; s < SS; s++) { const sy = y + (s + .5) / SS, xs = []; for (let i = 0; i < n; i++) { const a = pts[i], b = pts[(i + 1) % n]; if ((a[1] <= sy) !== (b[1] <= sy)) xs.push([a[0] + (sy - a[1]) / (b[1] - a[1]) * (b[0] - a[0]), a[1] < b[1] ? 1 : -1]); }
      xs.sort((a, b) => a[0] - b[0]); let w = 0; for (let i = 0; i < xs.length - 1; i++) { w += xs[i][1]; if (!w) continue; const a = clamp(xs[i][0], 0, W), b = clamp(xs[i + 1][0], 0, W); if (b <= a) continue; any = true; const ia = Math.floor(a), ib = Math.min(W - 1, Math.floor(b)); if (ia === ib) row[ia] += (b - a) / SS; else { row[ia] += (ia + 1 - a) / SS; for (let x = ia + 1; x < ib; x++) row[x] += 1 / SS; row[ib] += (b - ib) / SS; } } }
    if (any) for (let x = 0; x < W; x++) if (row[x]) { const p = y * W + x, a = Math.min(1, row[x]) * (amount === undefined ? 1 : amount); M[p] = 1 - (1 - M[p]) * (1 - a); } }
}
const bez = (a, c, b, n) => { const o = []; for (let i = 0; i <= n; i++) { const t = i / n, k = 1 - t; o.push([k * k * a[0] + 2 * k * t * c[0] + t * t * b[0], k * k * a[1] + 2 * k * t * c[1] + t * t * b[1]]); } return o; };
function hairStroke(M, W, H, a, c, b, w0, amount) {       // 根元が太く先が細い、曲がった毛
  const P = bez(a, c, b, 12), l = [], r = []; P.forEach((p, i) => { const q = P[Math.min(12, i + 1)], o = P[Math.max(0, i - 1)]; let dx = q[0] - o[0], dy = q[1] - o[1]; const n = Math.hypot(dx, dy) || 1; dx /= n; dy /= n; const w = w0 * Math.pow(1 - i / 12, .8) / 2; l.push([p[0] - dy * w, p[1] + dx * w]); r.unshift([p[0] + dy * w, p[1] - dx * w]); });
  fillPoly(M, W, H, l.concat(r), amount);
}
const paint = (dst, M, c) => { const f = typeof c === 'function'; for (let p = 0; p < M.length; p++) if (M[p] > .003) over(dst, p * 4, f ? c(p % dst.w, Math.floor(p / dst.w)) : c, Math.min(1, M[p])); };

// 形の距離(中が負)。黒目の瞳孔とハイライトに使う。x,y は半径1の座標
EM.SHAPES = {
  circle: (x, y) => Math.hypot(x, y) - 1,
  oval: (x, y) => Math.hypot(x / .68, y) - 1,
  slit: (x, y) => Math.max(Math.hypot(x + 1.55, y) - 1.85, Math.hypot(x - 1.55, y) - 1.85) * 1.6,
  heart: (x, y) => { x = Math.abs(x) * .62; y = .54 - y * .62; if (y + x > 1) return (Math.hypot(x - .25, y - .75) - .3536) * 1.6; const m = Math.max(x + y, 0) / 2, a = Math.hypot(x, y - 1), b = Math.hypot(x - m, y - m); return Math.min(a, b) * Math.sign(x - y) * 1.6; },
  star: (x, y) => { const s = Math.PI / 5; let a = Math.abs(Math.atan2(x, -y)) % (2 * s); if (a > s) a = 2 * s - a; const q = .46, c = Math.cos(s) * q, n = Math.sin(s) * q, b = n / (n * Math.cos(a) + (1 - c) * Math.sin(a)); return (Math.hypot(x, y) - b) * .75; },
  spark: (x, y) => { x = Math.abs(x); y = Math.abs(y); return Math.pow(Math.pow(x, .55) + Math.pow(y, .55), 1 / .55) - 1; },
  diamond: (x, y) => (Math.abs(x) * 1.35 + Math.abs(y) - 1) * .75,
  flower: (x, y) => Math.hypot(x, y) - .72 - .26 * Math.cos(5 * Math.atan2(x, -y)),
  cross: (x, y) => { x = Math.abs(x); y = Math.abs(y); return Math.min(Math.max(x - .3, y - 1), Math.max(y - .3, x - 1)); },
  window: (x, y) => { const f = Math.max(Math.abs(x) - .8, Math.abs(y) - .95); return Math.max(f, .09 - Math.min(Math.abs(x), Math.abs(y))); },
  crescent: (x, y) => Math.max(Math.hypot(x, y) - 1, .92 - Math.hypot(x - .42, y + .3)),
};
function drawShape(dst, shape, cx, cy, rx, ry, col, alpha, clip) {
  const f = EM.SHAPES[shape] || EM.SHAPES.circle, r = Math.max(rx, ry) + 1.5, px = Math.min(rx, ry), S = 3;
  for (let y = Math.max(0, Math.floor(cy - r)); y <= Math.min(dst.h - 1, Math.ceil(cy + r)); y++) for (let x = Math.max(0, Math.floor(cx - r)); x <= Math.min(dst.w - 1, Math.ceil(cx + r)); x++) {
    let a = 0; for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) a += clamp(.5 - f((x + (i + .5) / S - cx) / rx, (y + (j + .5) / S - cy) / ry) * px * 1.5, 0, 1); a = a / (S * S) * alpha; const p = (y * dst.w + x) * 4; if (clip) a *= clip[p >> 2]; if (a > .003) over(dst, p, col, a); }
}

// ------------------------------------------------------------ 黒目
EM.PATTERNS = { soft: 'つや', rays: '放射', ring: '二重の輪', gem: '宝石', flat: 'ベタ塗り' };
function drawIris(W, H, c, p, cols, rot) {
  const o = image(W, H), A = p.colA ? EM.hex(p.colA) : cols.top, Bc = p.colB ? EM.hex(p.colB) : p.colA ? shadeCol(A, .17, 1.05) : cols.bot;
  const rim = p.rimColor ? EM.hex(p.rimColor) : p.colA ? shadeCol(A, -.18, .8) : mix(cols.rim, shadeCol(cols.top, -.14), .6), pc = p.pupilColor ? EM.hex(p.pupilColor) : p.colA ? shadeCol(A, -.24, .7) : shadeCol(cols.pupil, -.04);
  const la = lab(A), lb = lab(Bc), lr = lab(rim), lp = lab(pc), px = Math.min(c.rx, c.ry), rw = .05 + .17 * p.rim / 100, sh = p.shadow / 100, li = p.light / 100, pt = p.pat / 100, S = 3, ps = p.pupilSize / 100, pf = EM.SHAPES[p.pupil];
  const M = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
  for (let y = Math.max(0, Math.floor(c.cy - c.ry - 1)); y <= Math.min(H - 1, Math.ceil(c.cy + c.ry + 1)); y++) for (let x = Math.max(0, Math.floor(c.cx - c.rx - 1)); x <= Math.min(W - 1, Math.ceil(c.cx + c.rx + 1)); x++) {
    let r = 0, g = 0, b = 0, al = 0;
    for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) {
      const u = (x + (i + .5) / S - c.cx) / c.rx, v = (y + (j + .5) / S - c.cy) / c.ry, q = Math.hypot(u, v), a = clamp(.5 + (1 - q) * px * 1.5, 0, 1); if (!a) continue;
      let q0 = M(la, lb, p.pattern === 'flat' ? (v > .3 - .3 * u * u ? 1 : 0) : smooth(-.75, .8, v)), th = Math.atan2(v, u);
      if (p.pattern === 'rays') q0[0] += pt * .16 * (.5 + .5 * Math.cos(th * 18)) * smooth(.25, .6, q) * smooth(1, .7, q) * smooth(-.6, .4, v) - pt * .03;
      if (p.pattern === 'ring') { q0[0] += pt * .15 * smooth(.1, .0, Math.abs(q - .68)); q0[0] -= pt * .1 * smooth(.62, .3, q); }
      if (p.pattern === 'gem') { const s = Math.PI / 4, k = Math.floor((th + Math.PI) / s), e = ((th + Math.PI) / s - k); q0[0] += pt * .11 * (((k * 5) % 3) - 1) * smooth(.3, .42, q) + pt * .12 * smooth(.08, 0, Math.min(e, 1 - e)) * smooth(.35, .5, q); }
      q0[0] -= sh * .2 * smooth(.15, -.75, v);                                                         // まぶたの影
      const gl = Math.hypot(u, v + .18); q0[0] += li * .2 * smooth(.98, .8, q) * smooth(.62, .92, gl) * smooth(.05, .6, v);  // 下の照り返し
      if (li > 0 && p.pattern !== 'flat') q0[0] += li * .05 * smooth(-.2, .8, v);
      if (pf && ps > 0) { const pr = ps, ph = Math.min(.95, ps * p.pupilH / 100), t = clamp(.5 - pf(u / pr, v / ph) * px * Math.min(pr, ph) * 1.1, 0, 1); q0 = M(q0, lp, t * .94); }
      const rr = p.rim > 0 ? smooth(1 - rw * 1.7, 1 - rw * .55, q) : 0; q0 = M(q0, lr, rr * .95);
      const z = rgb([clamp(q0[0], 0, 1), q0[1], q0[2]]); r += z[0] * a; g += z[1] * a; b += z[2] * a; al += a;
    }
    if (al) { const p4 = (y * W + x) * 4, n = S * S; o.d[p4] = r / n; o.d[p4 + 1] = g / n; o.d[p4 + 2] = b / n; o.d[p4 + 3] = al / n; }
  }
  return o;
}
function eraseHighlights(im, I) {                         // 元の絵の光を消し、まわりの黒目の色で埋める
  const W = im.w, H = im.h, m = new Uint8Array(W * H), o = { w: W, h: H, d: Float32Array.from(im.d) };
  for (let p = 0; p < W * H; p++) { const a = im.d[p * 4 + 3]; if (a < .5) continue; const x = p % W, y = Math.floor(p / W); if (Math.hypot((x + .5 - I.cx) / I.rx, (y + .5 - I.cy) / I.ry) > .97) continue; const q = lab([im.d[p * 4] / a, im.d[p * 4 + 1] / a, im.d[p * 4 + 2] / a]); if (q[0] > .8 && Math.hypot(q[1], q[2]) < .075) m[p] = 1; }
  const g = Uint8Array.from(m); for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) { const p = y * W + x; if (!m[p]) for (const k of [-1, 1, -W, W, -W - 1, -W + 1, W - 1, W + 1]) if (m[p + k]) { g[p] = 1; break; } }
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const p = y * W + x; if (!g[p] || im.d[p * 4 + 3] < .5) continue; let s = [0, 0, 0], w = 0;
    for (const [dx, dy, k] of [[1, 0, 1], [-1, 0, 1], [0, 1, .5], [0, -1, .5]]) { for (let t = 1; t < 40; t++) { const X = x + dx * t, Y = y + dy * t; if (X < 0 || Y < 0 || X >= W || Y >= H) break; const q = Y * W + X; if (im.d[q * 4 + 3] < .9) break; if (!g[q]) { const z = k / t; for (let c = 0; c < 3; c++) s[c] += im.d[q * 4 + c] / im.d[q * 4 + 3] * z; w += z; break; } } }
    if (w) { const a = im.d[p * 4 + 3]; for (let c = 0; c < 3; c++) o.d[p * 4 + c] = s[c] / w * a; } }
  return o;
}
function recolorIris(im, c, p, cols) {                    // 描き方(線・影・光)は残し、色みと明るさだけを替える
  if (!p.colA && !p.colB) return im; const A = lab(p.colA ? EM.hex(p.colA) : cols.top), Bc = lab(p.colB ? EM.hex(p.colB) : p.colA ? shadeCol(EM.hex(p.colA), lab(cols.bot)[0] - lab(cols.top)[0], 1.05) : cols.bot), a0 = lab(cols.top), b0 = lab(cols.bot), W = im.w, d = im.d;
  for (let i = 0; i < d.length; i += 4) { const a = d[i + 3]; if (a < .004) continue; const y = Math.floor(i / 4 / W), t = smooth(-.6, .7, (y + .5 - c.cy) / c.ry), q = lab([d[i] / a, d[i + 1] / a, d[i + 2] / a]);
    const L0 = lerp(a0[0], b0[0], t), hl = smooth(.8, .92, q[0]) * smooth(.09, .04, Math.hypot(q[1], q[2])), dark = clamp(q[0] / Math.max(.05, L0), 0, 1), w = (1 - hl) * dark;
    const r = rgb([clamp(q[0] + (lerp(A[0], Bc[0], t) - L0) * w * .85, 0, 1), q[1] + (lerp(A[1], Bc[1], t) - lerp(a0[1], b0[1], t)) * w, q[2] + (lerp(A[2], Bc[2], t) - lerp(a0[2], b0[2], t)) * w]); d[i] = r[0] * a; d[i + 1] = r[1] * a; d[i + 2] = r[2] * a; }
  return im;
}

// ------------------------------------------------------------ 1つの目を作る
EM.renderSide = (base, p, opt) => {
  opt = opt || {}; let B = base;
  if (p.white.type === 'auto' && base.auto && base.auto.layers.white) B = Object.assign({}, base, { up: base.auto.up, lo: base.auto.lo, xa: base.auto.xa, xb: base.auto.xb }), B.inX = B.dir < 0 ? B.xb : B.xa, B.outX = B.dir < 0 ? B.xa : B.xb, B.U = B.xb - B.xa;
  const W = B.w, H = B.h, d = B.dir, m = warpMap(B, p.shape), out = { name: B.name, x: B.x, y: B.y, w: W, h: H, layers: {}, soft: m.soft, note: [] };
  let up = curveThrough(B, m, B.up), lo = curveThrough(B, m, B.lo); const U = Math.abs(m.dst[4][0] - m.dst[0][0]) || B.U, k0 = U / B.U;
  let xa = clamp(Math.round(Math.min(m.dst[0][0], m.dst[4][0])), 1, W - 3), xb = clamp(Math.round(Math.max(m.dst[0][0], m.dst[4][0])), xa + 2, W - 2);
  if (m.same) { xa = B.xa; xb = B.xb; }
  if (p.lash.type === 'draw' || p.white.type === 'paint') { const s = Math.max(.6, .03 * U); up = gauss(up, s); lo = gauss(lo, s); }
  if (p.lash.type === 'draw') {                           // 描いたまつ毛は目頭・目尻の点まで回り込む。まぶたの線も、端で1点に閉じる
    const g = .15 * U, inU = at(up, d < 0 ? xb : xa), ye = { [d < 0 ? xb : xa]: lerp(inU, m.dst[0][1], .4), [d < 0 ? xa : xb]: m.dst[4][1] };
    for (const e of [xa, xb]) for (let x = 0; x < W; x++) { const s = e === xa ? 1 : -1, t = clamp((x - e) * s / g, 0, 1), k = 1 - Math.sqrt(1 - (1 - t) * (1 - t)); if ((x - e) * s > g) continue; up[x] = lerp(up[x], ye[e] - .3, k); lo[x] = lerp(lo[x], ye[e] + .5, k); }
  }
  for (let x = 0; x < W; x++) lo[x] = Math.max(lo[x], up[x] + (m.same ? 0 : .5));
  const inX = d < 0 ? xb : xa, outX = d < 0 ? xa : xb, X = k => inX + (outX - inX) * k, K = x => (x - inX) / (outX - inX || 1), cols = B.cols, skin = cols.skin;
  const line = p.lash.color ? EM.hex(p.lash.color) : cols.line, own = (k, t) => t === 'auto' ? (base.auto && base.auto.layers[k]) || null : base.layers[k] || null;
  // ---- 白目
  const T = Math.max(1, B.thick * k0 * p.lash.thick / 100);
  if (p.white.type === 'paint') {
    const M = new Float32Array(W * H), c0 = EM.hex(p.white.color), c1 = EM.hex(p.white.shadeColor), sh = p.white.shade / 100, dv = Math.min(2.5, T * .6), hh = .2 * U, a = [], b = [];
    for (let x = xa; x <= xb; x++) { a.push([x + .5, up[x] - dv]); b.unshift([x + .5, lo[x] + .4]); } fillPoly(M, W, H, a.concat(b));
    out.layers.white = image(W, H); paint(out.layers.white, M, (x, y) => mix(c0, c1, sh * Math.pow(clamp(1 - (y + .5 - up[x]) / hh, 0, 1), 1.3)));
  } else {
    let w = own('white', p.white.type); if (!w && p.white.type === 'auto') { w = base.layers.white; out.note.push('白目は元絵から作れなかったので、元の部品を使っています'); }
    if (w) out.layers.white = warp(w, m, W, H);
  }
  // ---- 黒目
  const s = p.shape, T0 = s.tpl !== 'own' && s.amt > 0, open = (Q) => Math.max(1, Q[6][1] - Q[2][1]), grow = s.size / 100 * Math.pow(clamp((U / B.U / (s.size / 100)) * (open(m.dst) / open(targetPoints(B, Object.assign(EM.side().shape)).src) / (s.size / 100)), .4, 2.2), .42);
  const bi = B.iris, c0 = m.fwd(bi.cx, bi.cy), q = p.iris.size / 100, ic = { cx: c0[0] + d * p.iris.x * .003 * U, cy: c0[1] - p.iris.y * .003 * U, rx: bi.rx * grow * q * p.iris.w / 100, ry: bi.ry * grow * q * p.iris.h / 100 };
  if (T0 && p.iris.guard) { const cut = ic.cy + ic.ry - at(lo, ic.cx); if (cut > .05 * U) ic.cy -= .75 * (cut - .03 * U); }   // 型で目が低くなった時、黒目の下が平らに切れすぎない高さへ
  const sameIris = m.same && Math.abs(ic.rx - bi.rx) + Math.abs(ic.ry - bi.ry) + Math.abs(ic.cx - bi.cx) + Math.abs(ic.cy - bi.cy) < .01;
  let ir;
  if (p.iris.type === 'draw') ir = drawIris(W, H, ic, p.iris, cols);
  else {
    let src = B.layers.iris; if (!p.iris.keepHl) src = eraseHighlights(src, bi);
    if (sameIris) ir = { w: W, h: H, d: Float32Array.from(src.d) };
    else {                                                // 縮める時はちらつかないように細かく見る
      ir = image(W, H); const t = [0, 0, 0, 0], kx = bi.rx / ic.rx, ky = bi.ry / ic.ry, S = Math.max(kx, ky) > 1.15 ? 2 : 1;
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const o = (y * W + x) * 4; for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) { sample(src, bi.cx + (x + (i + .5) / S - ic.cx) * kx, bi.cy + (y + (j + .5) / S - ic.cy) * ky, t); for (let c = 0; c < 4; c++) ir.d[o + c] += t[c] / (S * S); } }
    }
    recolorIris(ir, ic, p.iris, cols);
  }
  if (p.iris.guard) {                                     // 黒目が目の端で斜めに欠けないように、下まぶたと白目を黒目の形まで広げる(まん中より下へは広げない)
    let top = -1e9; for (let x = Math.max(xa, Math.round(ic.cx - .35 * ic.rx)); x <= Math.min(xb, Math.round(ic.cx + .35 * ic.rx)); x++) top = Math.max(top, lo[x]); top = Math.max(top, Math.min(ic.cy + ic.ry + .6, top + .08 * U));   // 少しだけ下に出る黒目は、丸い下の縁まで見せる
    const w = out.layers.white, need = new Float32Array(W).fill(NaN); let l0 = 1e9, l1 = -1;
    for (let x = 0; x < W; x++) { let b = -1; for (let y = Math.min(H - 1, Math.floor(top)); y >= 0; y--) if (ir.d[(y * W + x) * 4 + 3] > .3) { b = y; break; } if (b < 0 || b + 1 < up[x]) continue; need[x] = Math.min(b + 1.5, top); l0 = Math.min(l0, x); l1 = Math.max(l1, x); }
    if (l1 > l0) {                                        // 視線を左右へ動かしても端で欠けにくいように、少しだけ(目の幅の8%まで)下まぶたの角を丸く広げる
      const nb = Float32Array.from(need), g = Math.round(.13 * U); for (let x = 0; x < W; x++) for (const dx of [-g, -(g >> 1), g >> 1, g]) { const X = x - dx; if (X < 0 || X >= W || isNaN(nb[X]) || x < xa || x > xb) continue; const v = Math.min(nb[X], lo[x] + .08 * U, top); if (isNaN(need[x]) || v > need[x]) { need[x] = v; l0 = Math.min(l0, x); l1 = Math.max(l1, x); } }
      const sm = gauss(Float32Array.from(need, (v, x) => isNaN(v) ? lo[x] : Math.max(v, lo[x])), 1); for (let x = l0; x <= l1; x++) need[x] = isNaN(nb[x]) ? sm[x] : Math.max(nb[x], sm[x]);
    }
    if (l1 > l0 && w) { let c = [cols.white[0], cols.white[1], cols.white[2]]; const nx = clamp(l0 - 1, 1, W - 2), px = clamp(l1 + 1, 1, W - 2); xa = Math.min(xa, nx); xb = Math.max(xb, px);
      for (let x = l0; x <= l1; x++) if (need[x] > lo[x]) lo[x] = need[x];
      for (let x = l0; x <= l1; x++) for (let y = Math.max(0, Math.floor(up[x]) - 1); y <= Math.min(H - 1, Math.ceil(lo[x])); y++) { const i = (y * W + x) * 4, a = clamp(lo[x] + .5 - y, 0, 1), A = w.d[i + 3]; if (A >= a) continue; const add = a - A; for (let k = 0; k < 3; k++) w.d[i + k] += c[k] * add; w.d[i + 3] = a; } }
  }
  if (p.hl.length) { const clip = new Float32Array(W * H); for (let i = 0; i < clip.length; i++) clip[i] = Math.min(1, ir.d[i * 4 + 3]);
    for (const h of p.hl) { const r = h.size / 100 * Math.min(ic.rx, ic.ry), hx = opt.hlMirror && d > 0 ? -h.x : h.x; drawShape(ir, h.shape, ic.cx + hx / 100 * ic.rx, ic.cy - h.y / 100 * ic.ry, h.shape === 'oval' ? r : r, r, EM.hex(h.color), h.alpha / 100, clip); } }
  out.layers.iris = ir; out.iris = ic;
  // ---- 上まつ毛
  const tint = (im, c) => { const a0 = lab(cols.line), c1 = lab(c); for (let i = 0; i < im.d.length; i += 4) { const a = im.d[i + 3]; if (a < .004) continue; const z = lab([im.d[i] / a, im.d[i + 1] / a, im.d[i + 2] / a]), w = smooth(.98, .6, z[0]), r = rgb([clamp(z[0] + (c1[0] - a0[0]) * w, 0, 1), z[1] + (c1[1] - a0[1]) * w, z[2] + (c1[2] - a0[2]) * w]); im.d[i] = r[0] * a; im.d[i + 1] = r[1] * a; im.d[i + 2] = r[2] * a; } return im; };
  const la = p.lash, prof = k => { k = clamp(k, 0, 1); return Math.max(.12, (1 - la.inner / 100 * .85 * smooth(.5, 0, k)) * (1 + la.outer / 100 * .8 * smooth(.35, .95, k))); };
  let topAt = null; const topY = x => topAt ? topAt(x) : at(up, x) - T * prof(K(x));
  if (la.type === 'draw') {
    const M = new Float32Array(W * H), lowP = [], upP = [], n = 40, dive = .9, P = k => [X(k) + .5, at(up, X(k)) + dive], Q = k => [X(k) + .5, at(up, X(k)) - T * prof(k)], wl = la.wing / 100 * .38 * U, wu = la.wingUp / 100 * .3 * U;
    const C = [X(1) + .5, at(up, X(1))], tip = [C[0] + d * (.015 * U + wl), C[1] - wu - .01 * U], st = [X(0) + .5 - d * .035 * U, at(up, X(0)) + .5];
    lowP.push(st); for (let i = 0; i <= n; i++) lowP.push(P(i / n * .94)); lowP.push(...bez(P(.94), [C[0] + d * .02 * U, C[1] + dive + .01 * U], tip, 10)); for (let i = n; i >= 0; i--) upP.push(Q(i / n * .9));
    fillPoly(M, W, H, lowP.concat(bez(tip, [C[0] + d * .03 * U, lerp(Q(1)[1], tip[1], .35)], Q(.9), 10), upP)); out.layers.lash = image(W, H);
    const edge = mix(line, skin, .22); paint(out.layers.lash, M, (x) => { const k = K(x); return mix(line, edge, clamp(smooth(.22, -.05, k) + smooth(.9, 1.25, k), 0, 1)); });
  } else {
    const t = la.thick / 100; out.layers.lash = warp(B.layers.lash, m, W, H, Math.abs(t - 1) < .005 ? null : (x, Y) => { const u = up[x]; return Y < u ? u + (Y - u) / t : Y; });
    if (la.color) tint(out.layers.lash, line);
  }
  if (la.type !== 'draw') {                               // 毛束と二重は、元の絵のまつ毛の実際の上の縁から出す
    const im = out.layers.lash, top = new Float32Array(W); for (let x = 0; x < W; x++) { let y = Math.round(up[x]), gap = 0; const s0 = y; while (y > 0 && y > s0 - 2.2 * T && gap < 2) { gap = im.d[(y * W + x) * 4 + 3] > .4 ? 0 : gap + 1; y--; } top[x] = Math.min(up[x] - .8, y + gap + 1); }
    const st = gauss(top, 1.2); topAt = x => at(st, x);
  }
  if (la.tufts > 0) { const M = new Float32Array(W * H), n = Math.round(la.tufts), f = la.tuftFrom / 100, len = (.04 + .26 * la.tuftLen / 100) * U;
    for (let i = 0; i < n; i++) { const k = n === 1 ? (f + 1) / 2 : lerp(f, 1.0, i / (n - 1)), x = X(Math.min(k, .985)), y0 = topY(x) + Math.min(1.2, T * .4), a = (la.tuftLean / 100 * lerp(.25, 1.25, k) + lerp(-.05, .25, k)), l = len * lerp(.62, 1, k) * (i % 2 ? .82 : 1), dx = d * Math.sin(a), dy = -Math.cos(a);
      hairStroke(M, W, H, [x + .5, y0], [x + .5 + dx * l * .62, y0 + dy * l * .3], [x + .5 + dx * l, y0 + dy * l], Math.max(1.5, .075 * U * Math.sqrt(la.thick / 100)), 1); }
    paint(out.layers.lash, M, line); }
  // ---- 下まぶた(線・下まつ毛・涙袋)
  const lw = p.lower, lowIm = image(W, H); let any = false;
  if (lw.type === 'own' && B.layers.lower) { any = true; const v = warp(B.layers.lower, m, W, H), a = lw.amount / 100; if (la.color) tint(v, line); if (a !== 1) for (let i = 0; i < v.d.length; i++) v.d[i] *= Math.min(1, a); EM.overImage(lowIm, v); }
  if (lw.type === 'draw') { any = true; const M = new Float32Array(W * H), t = Math.max(.7, .028 * U * lw.thick / 100), f = lw.from / 100, a = [], b = [], ls = gauss(lo, .06 * U); for (let i = 0; i <= 24; i++) { const k = lerp(f, .98, i / 24), x = X(k), g = t * Math.sin(Math.PI * clamp(.12 + .8 * i / 24, 0, 1)); a.push([x + .5, at(ls, x) - .2]); b.unshift([x + .5, at(ls, x) - .2 + g]); } fillPoly(M, W, H, a.concat(b), lw.amount / 100); paint(lowIm, M, mix(line, skin, .18)); }
  if (lw.tufts > 0) { any = true; const M = new Float32Array(W * H), n = Math.round(lw.tufts), len = (.03 + .17 * lw.tuftLen / 100) * U; for (let i = 0; i < n; i++) { const k = n === 1 ? .8 : lerp(.58, .95, i / (n - 1)), x = X(k), y0 = at(lo, x), a = lerp(.35, .95, k); hairStroke(M, W, H, [x + .5, y0 - .3], [x + .5 + d * Math.sin(a) * len * .3, y0 + Math.cos(a) * len * .6], [x + .5 + d * Math.sin(a) * len, y0 + Math.cos(a) * len], Math.max(1.1, .035 * U), .92); } paint(lowIm, M, mix(line, skin, .1)); }
  if (lw.bag > 0) { any = true; const M = new Float32Array(W * H), a = [], b = [], off = (.09 + .05 * lw.bag / 100) * U, t = Math.max(.9, .035 * U); for (let i = 0; i <= 24; i++) { const k = lerp(.16, .86, i / 24), e = Math.sin(Math.PI * i / 24), x = X(k), y = at(lo, x) + off * (.55 + .45 * e); a.push([x + .5, y - t * e * .5]); b.unshift([x + .5, y + t * e * .5]); } fillPoly(M, W, H, a.concat(b), .25 + .5 * lw.bag / 100); paint(lowIm, M, mix(shadeCol(skin, -.13, 1.6), line, .12)); }
  if (any) out.layers.lower = lowIm;
  // ---- 二重
  const cr = p.crease; let cs = cr.type === 'own' || cr.type === 'auto' ? own('crease', cr.type) : null;
  if (cr.type === 'auto' && !cs) { cs = B.layers.crease; out.note.push('二重は元絵から見つからなかったので、' + (cs ? '元の部品を使っています' : '付けていません')); }
  if (cs) { const dy = cr.y * .002 * U, v = warp(cs, m, W, H, dy ? (x, Y) => Y + dy : null), a = Math.min(1, cr.amount / 100); if (la.color) tint(v, line); if (a !== 1) for (let i = 0; i < v.d.length; i++) v.d[i] *= a; out.layers.crease = v; }
  if (cr.type === 'draw') { const M = new Float32Array(W * H), a = [], b = [], t = Math.max(.7, .03 * U * cr.thick / 100), g = (.115 + .0016 * cr.y) * U, f = cr.from / 100, e = cr.to / 100, sm = gauss(Float32Array.from({ length: W }, (_, x) => topY(x)), .05 * U);
    for (let i = 0; i <= 30; i++) { const z = i / 30, k = lerp(f, e, z), x = X(k), y = at(sm, x) - Math.max(1.6, g * (.72 + .28 * Math.sin(Math.PI * clamp(k, 0, 1)))), w = t * Math.pow(Math.sin(Math.PI * clamp(.06 + .88 * z, 0, 1)), .7); a.push([x + .5, y - w / 2]); b.unshift([x + .5, y + w / 2]); }
    fillPoly(M, W, H, a.concat(b), .9 * cr.amount / 100); out.layers.crease = image(W, H); paint(out.layers.crease, M, mix(line, skin, .3)); }
  Object.assign(out, { up, lo, xa, xb, dir: d, U, thick: T, points: m.dst, touch: touches(out) });
  const bc = p.close.type === 'auto' && base.auto && base.auto.closed ? base.auto.closed : p.close.type !== 'set' ? B.closed : null; out.closed = bc ? curveThrough(B, m, bc) : null;
  return out;
};
// 正面で、上まぶたより下にあるのに見えない黒目の割合(目の端や白目の形で切られている量)
EM.irisLoss = o => { const I = o.layers.iris, Wt = o.layers.white; let n = 0, c = 0; for (let y = 0; y < o.h; y++) for (let x = 0; x < o.w; x++) { const i = (y * o.w + x) * 4; if (I.d[i + 3] < .5 || y < o.up[x]) continue; n++; if (y > o.lo[x] || (Wt && Wt.d[i + 3] < .5)) c++; } return n ? c / n : 0; };
function touches(o) {                                     // 枠の端まで絵が来ている(切れる)部品
  const r = []; for (const k in o.layers) { const im = o.layers[k]; let t = false; for (let x = 0; x < im.w && !t; x++) t = im.d[x * 4 + 3] > .1 || im.d[((im.h - 1) * im.w + x) * 4 + 3] > .1; for (let y = 0; y < im.h && !t; y++) t = im.d[y * im.w * 4 + 3] > .1 || im.d[(y * im.w + im.w - 1) * 4 + 3] > .1; if (t) r.push(k); } return r;
}
// 両目。閉じ目の線は、左右の高さがずれないように両目で一緒に決める
EM.renderPair = (bases, design) => {
  const o = {}; for (const s of ['L', 'R']) o[s] = EM.renderSide(bases[s], design[s], { hlMirror: design.hlMirror });
  const on = s => design[s].close;
  if (on('L').type === 'set' || on('R').type === 'set') {
    const drop = {}; for (const s of ['L', 'R']) { const e = o[s], q = on(s), ya = (e.up[e.xa] + e.lo[e.xa]) / 2, yb = (e.up[e.xb] + e.lo[e.xb]) / 2, mid = Math.round((e.xa + e.xb) / 2), lowY = e.lo[mid], ch = Math.min((ya + yb) / 2, lerp(e.up[mid], lowY, .6)); drop[s] = ch + (lowY - ch) * q.depth / 100 - e.iris.cy; }
    if (on('L').depth === on('R').depth) drop.L = drop.R = (drop.L + drop.R) / 2;
    for (const s of ['L', 'R']) { const e = o[s], q = on(s), w = e.xb - e.xa, mid = (e.xa + e.xb) / 2, sl = clamp((e.lo[e.xb] + e.up[e.xb] - e.lo[e.xa] - e.up[e.xa]) / 2 / w, -.2, .2) * .5, mi = Math.round(mid), cy = clamp(e.iris.cy + drop[s], e.up[mi] + 1, e.lo[mi] - .5);
      e.closed = Float32Array.from({ length: e.w }, (_, x) => { const t = clamp((x - mid) / w, -.5, .5); return cy + w * (sl * t - 4 * q.arc / 1000 * t * t); }); }
  }
  return o;
};
// ============================================================ 眉
// 眉は「まん中の線」と「太さ」に分けて持つ。もとの絵は列ごとに動かし、描く眉は線と太さから塗る。長さは眉の長さに対する割合
EM.BROWS = {
  own:     { label: 'もとの眉' },
  natural: { label: '自然',     t: 1.05, tip: .18, head: .75 },
  thin:    { label: '細め',     t: .62,  tip: .3,  head: .7 },
  bold:    { label: '太め',     t: 1.75, tip: .22, head: .95 },
  flat:    { label: 'まっすぐ', t: 1.35, tip: .45, head: .95, slope: 0,    arch: .03 },
  arch:    { label: 'アーチ',   t: 1.0,  tip: .15, head: .7,  slope: .02,  arch: .17 },
  up:      { label: 'きりっと', t: 1.25, tip: .12, head: .85, slope: .2,   arch: .07 },
  down:    { label: '困り眉',   t: 1.15, tip: .25, head: .85, slope: -.24, arch: .06 },
  dot:     { label: 'まろ眉',   t: 1,    tip: 1,   head: 1,   slope: .04,  arch: .02, len: .34, abs: .15 },
};
// b: {name,x,y,w,h,inner,outer,im}
EM.prepareBrow = b => {
  const im = b.im, W = im.w, H = im.h, d = b.outer >= b.inner ? 1 : -1, a = Math.min(b.inner, b.outer), z = Math.max(b.inner, b.outer), U = Math.max(6, z - a + 1), c = new Float32Array(W).fill(NaN), th = [];
  for (let x = a; x <= z; x++) { let s = 0, m = 0; for (let y = 0; y < H; y++) { const v = im.d[(y * W + x) * 4 + 3]; s += v; m += v * (y + .5); } if (s > .4) { c[x] = m / s; th.push(s); } }
  let l = NaN; for (let x = 0; x < W; x++) { if (isNaN(c[x])) c[x] = l; else l = c[x]; } l = NaN; for (let x = W - 1; x >= 0; x--) { if (isNaN(c[x])) c[x] = l; else l = c[x]; }
  if (isNaN(c[a])) return null; const line = gauss(c, Math.max(1, .07 * U)), px = []; for (let p = 0; p < W * H; p++) { const A = im.d[p * 4 + 3]; if (A > .7) px.push([im.d[p * 4] / A, im.d[p * 4 + 1] / A, im.d[p * 4 + 2] / A]); }
  const g = EM.measureTone(px.length > 8 ? px : [[.25, .18, .16]]);
  return { name: b.name, x: b.x, y: b.y, w: W, h: H, inner: b.inner, outer: b.outer, dir: d, im, U, line, mid: at(line, (a + z) / 2), thick: Math.max(1.2, median(th)), tone: g };
};
// 太くする時は、線に沿って少しならす(元の絵の画素の段が、引き伸ばされてぎざぎざに見えるのを防ぐ)
const ONE = [[0, 1]], ALONG = [[-2, .12], [-1, .23], [0, .3], [1, .23], [2, .12]];
EM.renderBrow = (B, p, follow) => {
  const c0 = p.color ? lab(EM.hex(p.color)) : follow ? EM.browFollow(B, follow) : null, z = EM.side().brow, still = Object.keys(z).every(k => k === 'color' || k === 'tpl' ? true : p[k] === z[k]) && p.tpl === 'own';
  let out; if (still) out = { x: B.x, y: B.y, w: B.w, h: B.h, im: { w: B.w, h: B.h, d: Float32Array.from(B.im.d) }, inner: B.inner, outer: B.outer, ends: [B.inner, B.outer] };
  else {
    const T = EM.BROWS[p.tpl] || EM.BROWS.own, U = B.U, mx = Math.ceil(.45 * U) + 6, my = Math.ceil(.55 * U) + 10, W = B.w + 2 * mx, H = B.h + 2 * my, im = image(W, H), len = p.len / 100 * (T.len || 1), d = B.dir, cx = (B.inner + B.outer) / 2 + .5, X0 = cx + mx + d * p.x * .003 * U, sy = my - p.y * .003 * U, drawn = p.tpl !== 'own', tl = Math.sin(p.angle * .35 * Math.PI / 180);
    const src = k => T.slope === undefined ? at(B.line, cx - .5 + d * (k - .5) * U) : B.mid - T.slope * (k - .5) * U - T.arch * (4 * k * (1 - k) - .55) * U;
    const cy = k => { const q = clamp(k, -.1, 1.1); return src(q) + sy - tl * (q - .5) * U * len - (p.inY * (1 - q) * (1 - q) + p.outY * q * q) * .0035 * U - p.arch * .0032 * U * (4 * q * (1 - q) - .5); };
    const least = drawn ? 0 : Math.min(1, .95 / B.thick), tk = k => Math.max(least, p.thick / 100 * lerp(p.inW / 100, p.outW / 100, clamp(k, 0, 1)));   // 細くしても、途切れない太さは残す
    if (drawn) {
      const n = 48, a = [], b = [], M = new Float32Array(W * H), t0 = T.abs ? T.abs * U : T.t * Math.max(B.thick, .055 * U), x = k => X0 + d * (k - .5) * U * len;
      for (let i = 0; i <= n; i++) { const k = i / n, e = T.tip === 1 ? Math.sqrt(Math.max(0, 1 - (2 * k - 1) ** 2)) : Math.min(1, lerp(T.head, 1, smooth(0, .3, k))) * lerp(1, T.tip, smooth(.35, 1, k)) * Math.pow(smooth(-.02, .06, k), .5) * Math.pow(smooth(1.01, .93, k), .5), w = Math.max(k < .04 || k > .96 ? .2 : .9, t0 * tk(k) * e) / 2; a.push([x(k), cy(k) - w]); b.unshift([x(k), cy(k) + w]); }
      fillPoly(M, W, H, a.concat(b), p.amount / 100); paint(im, M, rgb(B.tone.main));
    } else {
      const t = [0, 0, 0, 0], S = len < .85 || p.thick * Math.min(p.inW, p.outW) < 8500 ? 3 : 1, am = p.amount / 100;
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) { const X = x + (i + .5) / S, k = .5 + d * (X - X0) / (U * len), sx = cx + d * (k - .5) * U; if (sx < -1 || sx > B.w + 1) continue; const T = Math.max(.05, tk(k)), Q = (y + (j + .5) / S - cy(k)) / T, o = (y * W + x) * 4, G = T > 1.12 ? ALONG : ONE; if (Math.abs(Q) > B.h) continue; for (const [h, g] of G) { sample(B.im, sx + h, at(B.line, sx + h - .5) + Q, t); for (let c = 0; c < 4; c++) im.d[o + c] += t[c] * am * g / (S * S); } }
    }
    let a = -1, b = -1; for (let x = 0; x < W; x++) for (let y = 0; y < H; y++) if (im.d[(y * W + x) * 4 + 3] > .3 * Math.min(1, p.amount / 100)) { if (a < 0) a = x; b = x; break; }
    if (a < 0) { a = Math.round(X0 - 3); b = a + 6; } out = { x: B.x - mx, y: B.y - my, w: W, h: H, im, ends: d > 0 ? [a, b] : [b, a] };
    const m = (a + b) / 2, half = Math.max((b - a) / 2, .4 * U); out.inner = Math.round(m - d * half); out.outer = Math.round(m + d * half);   // 短い眉は、動きの基準の幅だけ広く持つ(動かした時に急に傾かないように)
  }
  if (c0) toneImage(out.im, B.tone, c0); return Object.assign(out, { name: B.name, dir: B.dir, still: still && !c0 });
};
// 髪の色に合わせた眉の色: 色みは髪、明るさは髪が変わった分の半分だけ動かす
EM.browFollow = (B, f) => { const b = B.tone.main; return [clamp(b[0] + .55 * (f.to[0] - f.from[0]), .22, .82), f.to[1] * .85, f.to[2] * .85]; };

// ============================================================ 口
// 口の絵 13 種を、同じ中心・同じつまみでまとめて変える。「う」は形を変えず、大きさ・位置・色だけを合わせる
EM.MOUTHS = [['closed', '閉じ'], ['smile', '微笑み'], ['joy', '笑い'], ['a', 'あ'], ['i', 'い'], ['u', 'う'], ['e', 'え'], ['o', 'お'], ['flat', 'むっ'], ['frown', 'への字'], ['omega', 'ω'], ['chevron', 'へ'], ['smirk', 'にやり']];
const OPEN = { a: 1, i: 1, u: 1, e: 1, o: 1, joy: 1 }, FANG_LINE = { closed: 1, smile: 1, omega: 1, smirk: 1 }; EM.OPEN = OPEN;
EM.prepareMouth = (m, skin) => {                          // m: {x,y,w,h,layers:{closed:絵,...}}
  const L = m.layers, box = {}, W = m.w, H = m.h, info = {}; for (const k in L) { const b = alphaBox(L[k], .3); if (b) box[k] = b; } if (!box.closed) return null;
  const c = box.closed, a = box.a || c, cx = (c[0] + c[2] + 1) / 2, cy = (c[1] + c[3] + 1) / 2, U = Math.max(c[2] - c[0] + 1, .8 * (a[2] - a[0] + 1), 8), px = f => { const o = []; for (const k in L) for (let p = 0; p < W * H; p++) { const A = L[k].d[p * 4 + 3]; if (A < .9) continue; const v = [L[k].d[p * 4] / A, L[k].d[p * 4 + 1] / A, L[k].d[p * 4 + 2] / A]; if (f(k, lab(v))) o.push(v); } return o; };
  for (const k in box) { const b = box[k], cen = new Float32Array(W).fill(NaN); for (let x = 0; x < W; x++) { let s = 0, q = 0; for (let y = 0; y < H; y++) { const v = L[k].d[(y * W + x) * 4 + 3]; s += v; q += v * (y + .5); } if (s > .2) cen[x] = q / s; }
    let l = NaN; for (let x = 0; x < W; x++) { if (isNaN(cen[x])) cen[x] = l; else l = cen[x]; } l = NaN; for (let x = W - 1; x >= 0; x--) { if (isNaN(cen[x])) cen[x] = l; else l = cen[x]; } info[k] = { b, cx: (b[0] + b[2] + 1) / 2, hw: (b[2] - b[0] + 1) / 2, top: b[1], cen: gauss(cen, .8) }; }
  const lp = px((k, q) => !OPEN[k]), rd = px((k, q) => OPEN[k] && Math.hypot(q[1], q[2]) > .07 && q[0] > .3), wt = px((k, q) => OPEN[k] && q[0] > .9 && Math.hypot(q[1], q[2]) < .04), md = a => [0, 1, 2].map(i => median(a.map(v => v[i])));
  return { x: m.x, y: m.y, w: W, h: H, layers: L, info, cx, cy, U, skin: skin || [.99, .88, .8], line: lp.length ? md(lp) : [.35, .22, .18], red: rd.length > 20 ? EM.measureTone(rd) : null, tooth: wt.length > 5 ? md(wt) : [1, 1, 1] };
};
EM.lipColor = (M, skin) => { const s = skin ? skin.t : lab(M.skin); return rgb([s[0] - .17, s[1] + .085, s[2] + .012]); };
EM.sameMouth = p => { const z = EM.mouth(); return Object.keys(z).every(k => ['lipColor', 'lipAmount', 'fangSize', 'fangRest'].includes(k) || p[k] === z[k]); };
// 出力の枠: 13 種で同じ。絵の外へは出さない側(書き出し)で切る
const mouthPad = M => Math.ceil(.62 * M.U) + 8;
EM.renderMouth = (M, p, k, skin) => {                     // skin: 肌の色を変えた時の {g, t}。細い線は、新しい肌の上で見えるように一緒に変える
  const I = M.info[k]; if (!I) return null; if (EM.sameMouth(p) && !skin) return { x: M.x, y: M.y, w: M.w, h: M.h, im: { w: M.w, h: M.h, d: Float32Array.from(M.layers[k].d) } };
  const pad = mouthPad(M), W = M.w + 2 * pad, H = M.h + 2 * pad, im = image(W, H), S0 = p.size / 100, u = k === 'u', op = OPEN[k], sx = S0 * (u ? 1 : p.w / 100), sy = S0 * (u ? 1 : p.h / 100), kO = op && !u ? p.open / 100 : 1, U = M.U, X0 = M.cx + pad + p.x * .003 * U, Y0 = M.cy + pad - p.y * .003 * U;
  const A = u ? 0 : p.corner / 100 * .17 * U * (op ? .75 : 1) * S0, hw = I.hw * sx, ic = I.cx - M.cx, bend = X => { const v = (X - X0 - ic * sx) / hw; return -A * (Math.min(v * v, 1.35) - .3); }, tl = !op ? p.line / 100 : 1, ty = I.top - M.cy, SS = Math.min(sx, sy * kO, 1) < .85 || tl < .85 ? 3 : 2, t = [0, 0, 0, 0], src = M.layers[k];
  const back = (X, Y) => { const xs = M.cx + (X - X0) / sx; let y = (Y - Y0 - bend(X)) / sy; if (kO !== 1) y = ty + (y - ty) / kO; let ys = M.cy + y; if (tl !== 1) { const c = at(I.cen, xs - .5); ys = c + (ys - c) / tl; } return [xs, ys]; };
  const fwdY = (xs, ys) => { let y = ys - M.cy; if (kO !== 1) y = ty + (y - ty) * kO; const X = X0 + (xs - M.cx) * sx; return y * sy + Y0 + bend(X); };   // 線の太さは入れない(線のまん中の高さ用)
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const o = (y * W + x) * 4; for (let j = 0; j < SS; j++) for (let i = 0; i < SS; i++) { const q = back(x + (i + .5) / SS, y + (j + .5) / SS); if (q[0] < -1 || q[1] < -1 || q[0] > M.w + 1 || q[1] > M.h + 1) continue; for (const [h, g] of tl > 1.12 ? ALONG : ONE) { sample(src, q[0] + h, h ? q[1] + at(I.cen, q[0] + h - .5) - at(I.cen, q[0] - .5) : q[1], t); for (let c = 0; c < 4; c++) im.d[o + c] += t[c] * g / (SS * SS); } } }
  // ---- 色(口の中・線)
  if (p.inColor && M.red && op) { const c = lab(EM.hex(p.inColor)); eachPixel(im, q => { const w = smooth(.035, .075, Math.hypot(q[1], q[2])); return w > 0 ? [toneLab(q, M.red, c), w] : null; }); }
  if (p.lineColor) { const c = lab(EM.hex(p.lineColor)), l0 = lab(M.line); eachPixel(im, q => { const w = op ? smooth(.5, .34, q[0]) : 1; return w > 0 ? [[clamp(c[0] + (q[0] - l0[0]) * .6, 0, 1), c[1], c[2]], w] : null; }); }
  else if (skin && !op) toneImage(im, skin.g, skin.t);
  const ink = p.lineColor ? EM.hex(p.lineColor) : skin ? EM.tone(M.line, skin.g, skin.t) : M.line, cxo = X0 + ic * sx;
  // ---- 八重歯
  if (p.fang !== 'none' && !u && (op || (p.fangRest && FANG_LINE[k]))) {
    const side = p.fang === 'both' ? [-1, 1] : p.fang === 'L' ? [-1] : [1], fs = p.fangSize / 100, F = image(W, H), al = (x, y) => im.d[(y * W + x) * 4 + 3], tooth = mix(M.tooth, [1, 1, 1], .5), edge = mix(ink, tooth, op ? .3 : .12);
    for (const s of side) {
      const X = clamp(Math.round(cxo + s * (op ? .5 : .46) * hw - .5), 2, W - 3), fw = Math.max(2.6, (.075 + .075 * fs) * U * S0); let y0, len, only = false;
      if (op) { let a = 0, b = H - 1; while (a < H && al(X, a) < .5) a++; while (b > a && al(X, b) < .5) b--; if (b - a < 4) continue; let q = a; const L = y => { const o = (y * W + X) * 4, v = im.d[o + 3] || 1; return lab([im.d[o] / v, im.d[o + 1] / v, im.d[o + 2] / v]); };
        while (q < b && q < a + 4 && L(q)[0] < .6 && Math.hypot(L(q)[1], L(q)[2]) < .075) q++; const q1 = q; while (q < b) { const v = L(q); if (v[0] > .82 && Math.hypot(v[1], v[2]) < .055) q++; else break; } if (b - q < 3) { only = true; q = q1; } y0 = q - (only ? 0 : .6); len = Math.min((.09 + .15 * fs) * U * S0, (b - q) * (only ? .55 : .72)); if (len < 1.6) continue; }
      else { y0 = fwdY(M.cx + (X + .5 - X0) / sx, at(I.cen, M.cx + (X + .5 - X0) / sx - .5)); len = (.075 + .11 * fs) * U * S0; }
      const tri = g => [[X + .5 - fw / 2 - g, y0], [X + .5 + fw / 2 + g, y0], ...bez([X + .5 + fw / 2 + g, y0], [X + .5 + fw * .3 + g, y0 + len * .62], [X + .5 + s * fw * .06, y0 + len + g * 1.6], 6), ...bez([X + .5 + s * fw * .06, y0 + len + g * 1.6], [X + .5 - fw * .3 - g, y0 + len * .62], [X + .5 - fw / 2 - g, y0], 6)];
      const m0 = new Float32Array(W * H), m1 = new Float32Array(W * H), lw = Math.max(.55, .018 * U * S0); fillPoly(m1, W, H, tri(lw)); fillPoly(m0, W, H, tri(0)); if (op) for (let i = 0; i < m0.length; i++) { const v = Math.min(1, im.d[i * 4 + 3]); m0[i] *= v; m1[i] *= v; } if (only) for (let i = 0; i < m0.length; i++) m1[i] = Math.max(0, m1[i] - m0[i]); paint(F, m1, edge); if (!only) paint(F, m0, tooth);
    }
    if (op) EM.overImage(im, F); else im.d = EM.overImage(F, im).d;                  // 閉じた口では、線の後ろから歯が出る
  }
  // ---- 唇: 口の形のまわりに、上下別々の厚さの帯を敷く
  if (p.upper > 0 || p.lower > 0) {
    const col = p.lipColor ? EM.hex(p.lipColor) : EM.lipColor(M, skin), E = [], a = (x, y) => x < 0 || y < 0 || x >= W || y >= H ? 0 : im.d[(y * W + x) * 4 + 3], um = u ? .7 : 1, tU = p.upper / 100 * .12 * U * S0 * um, tL = p.lower / 100 * .17 * U * S0 * um, R = Math.max(tU, tL) + 2, lipW = hw * (op ? 1 : .74), midY = new Float32Array(W);
    let any = -1; for (let x = 0; x < W; x++) { let s = 0, q = 0; for (let y = 0; y < H; y++) { const v = a(x, y); s += v; q += v * (y + .5); const v1 = a(x + 1, y), v2 = a(x, y + 1); if ((v < .5) !== (v1 < .5)) E.push(x + .5 + (.5 - v) / (v1 - v), y + .5); if ((v < .5) !== (v2 < .5)) E.push(x + .5, y + .5 + (.5 - v) / (v2 - v)); } midY[x] = s > .3 ? q / s : any; if (s > .3) any = midY[x]; }
    const lip = image(W, H), M1 = new Float32Array(W * H), pts = [];
    for (let x = 0; x < W; x++) { const v = Math.abs(x + .5 - cxo) / (lipW + (op ? .02 * U : 0)); if (v >= 1 || midY[x] < 0) continue; const pf = Math.pow(1 - v * v, .6), bow = 1 - .28 * Math.exp(-Math.pow((x + .5 - cxo) / (.16 * hw), 2));
      for (let y = 0; y < H; y++) { if (a(x, y) > .98) continue; const up = y + .5 < midY[x], T = (up ? tU * bow : tL) * pf; if (T < .15) continue; let dm = 1e9; for (let i = 0; i < E.length; i += 2) { const dx = E[i] - x - .5, dy = E[i + 1] - y - .5, q = dx * dx + dy * dy; if (q < dm) dm = q; } const D = Math.sqrt(dm); if (D > R) { if (dm === 1e9) continue; } const c = a(x, y) >= .5 ? 1 : clamp(T - D + .5, 0, 1); if (c > 0) M1[y * W + x] = c; } }
    const la = lab(col), lo = rgb([la[0] - .045, la[1] * 1.08, la[2]]), hi = rgb([Math.min(.98, la[0] + .03), la[1] * .9, la[2]]); for (let i = 0; i < M1.length; i++) M1[i] *= p.lipAmount / 100; paint(lip, M1, (x, y) => mix(lo, hi, smooth(midY[x] - tU, midY[x] + tL * 1.1, y + .5))); im.d = EM.overImage(lip, im).d;
  }
  const o = { x: M.x - pad, y: M.y - pad, w: W, h: H, im }; let tc = false; for (let x = 0; x < W && !tc; x++) tc = im.d[x * 4 + 3] > .05 || im.d[((H - 1) * W + x) * 4 + 3] > .05; for (let y = 0; y < H && !tc; y++) tc = im.d[y * W * 4 + 3] > .05 || im.d[(y * W + W - 1) * 4 + 3] > .05; o.touch = tc; return o;
};
const eachPixel = (im, f) => { const d = im.d; for (let i = 0; i < d.length; i += 4) { const a = d[i + 3]; if (a < .004) continue; const c = [d[i] / a, d[i + 1] / a, d[i + 2] / a], r = f(lab(c)); if (!r) continue; const v = rgb(r[0]); for (let k = 0; k < 3; k++) d[i + k] = lerp(c[k], v[k], r[1]) * a; } return im; };

// ============================================================ 色(髪・肌・服)
// まとまりの見分け(どの画素が髪か、どの服の色か)は ld/eyemaker.py が作り、印の絵(R=まとまり, G=混ざっている相手, B=相手の割合)で渡す。
// 塗り替える式 toneLab は ld/eyemaker.py の tone と同じ。片方を直したら、もう片方も直す(check/color.js)
const interp = (v, X, Y) => { if (v <= X[0]) return Y[0]; for (let i = 1; i < X.length; i++) if (v <= X[i]) return Y[i - 1] + (Y[i] - Y[i - 1]) * (v - X[i - 1]) / (X[i] - X[i - 1]); return Y[Y.length - 1]; };
const rawRgb = c => { const l = Math.pow(c[0] + .3963377774 * c[1] + .2158037573 * c[2], 3), m = Math.pow(c[0] - .1055613458 * c[1] - .0638541728 * c[2], 3), s = Math.pow(c[0] - .0894841775 * c[1] - 1.291485548 * c[2], 3); return [4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l - .7034186147 * m + 1.707614701 * s].map(v => v <= .0031308 ? 12.92 * v : 1.055 * Math.pow(v, 1 / 2.4) - .055); };
// 色みは明るさに合わせて弱める(暗い影だけが濃い色にならないように)
// g: {main:[L,a,b], ls 影, lh 光, ll 線}。t: 目当ての色(OKLab)。明るい所・影・線の順番と段は残す
function toneCurve(g, t) {
  if (g.ct && g.ct.t === t) return g.ct; const m = g.main, D = m[0] - g.ls, H = g.lh - m[0], Dn = Math.max(.055, D * clamp((t[0] + .25) / (m[0] + .25), .8, 1.35)), b0 = Math.max(Math.min(t[0], .985 - Math.min(H, .05)), Dn + .13), s0 = b0 - Dn, h1 = Math.min(.995, b0 + H), l1 = Math.max(.02, Math.min(g.ll + .15 * (b0 - m[0]), s0 - Math.min(.5 * (g.ls - g.ll), .08) - .015)), c0 = Math.hypot(m[1], m[2]), ct = Math.hypot(t[1], t[2]);
  return g.ct = { t, X: [0, Math.max(.001, g.ll), g.ls, m[0], Math.max(g.lh, m[0] + .001), Math.max(1.001, g.lh + .002)], Y: [0, l1, s0, b0, h1, Math.min(1, h1 + (1 - Math.min(1, g.lh)) + .002)], c0, p: smooth(.012, .045, c0), gain: Math.min(1, .35 + .65 * ct / Math.max(c0, 1e-6)) };
}
function toneLab(q, g, t) {
  const c = toneCurve(g, t), m = g.main, L = interp(q[0], c.X, c.Y), pr = (q[1] * m[1] + q[2] * m[2]) / Math.max(c.c0 * c.c0, 1e-9), dk = L / c.Y[3], k = clamp(pr * m[0] / Math.max(q[0], .05), 0, 1.5) * dk, rs = c.gain * Math.min(1.2, L / Math.max(q[0], .05)), kn = (1 - .5 * clamp((q[0] - m[0]) / Math.max(1 - m[0], .01), 0, 1)) * Math.min(1, dk), w = .35 + .65 * smooth(g.ll, g.ls, q[0]), r = [L, 0, 0];
  for (let i = 1; i < 3; i++) { const v = c.p * (k * t[i] + (q[i] - pr * m[i]) * rs) + (1 - c.p) * (kn * t[i] + (q[i] - m[i]) * rs); r[i] = q[i] + (v - q[i]) * w; }
  const ok = f => rawRgb([L, r[1] * f, r[2] * f]).every(v => v >= -.002 && v <= 1.002); if (ok(1)) return r; let lo = 0, hi = 1; for (let i = 0; i < 8; i++) { const f = (lo + hi) / 2; if (ok(f)) lo = f; else hi = f; } return [L, r[1] * lo, r[2] * lo];
}
EM.toneLab = toneLab; EM.tone = (c, g, t) => rawRgb(toneLab(lab(c), g, t)).map(v => clamp(v, 0, 1));
EM.measureTone = px => { const q = px.map(lab).sort((a, b) => a[0] - b[0]), n = q.length, at_ = p => q[clamp(Math.round(p * (n - 1)), 0, n - 1)][0], z = q.slice(Math.floor(n * .5), Math.max(Math.floor(n * .85), Math.floor(n * .5) + 1)), main = [0, 1, 2].map(i => median(z.map(v => v[i]))), ls = Math.min(at_(.1), main[0] - .03); return { main, ls, lh: Math.max(at_(.98), main[0] + .005), ll: Math.max(0, Math.min(at_(.01), ls - .02)) }; };
const toneImage = (im, g, t) => eachPixel(im, q => [toneLab(q, g, t), 1]);
// 1枚の絵(重ね終わった絵)の塗り替え。色ごとにまとめて計算し、変えないまとまりの画素は1つも変えない
EM.colorizer = (u8, map, G) => {
  const N = u8.length / 4, by = {}, gs = {}, mixd = [], out = Uint8ClampedArray.from(u8); for (const g of G) gs[g.id] = Object.assign({ mid: rawRgb(g.main).map(v => clamp(v, 0, 1)) }, g);
  for (let p = 0; p < N; p++) { const i = p * 4, a = map[i], w = map[i + 2]; if (!u8[i + 3] || (!a && !w)) continue; if (w) { mixd.push(p); continue; } const b = by[a] || (by[a] = { key: new Map(), pal: [], px: [], ix: [] }), k = u8[i] << 16 | u8[i + 1] << 8 | u8[i + 2]; let n = b.key.get(k); if (n === undefined) { n = b.pal.length; b.key.set(k, n); b.pal.push(k); } b.px.push(p); b.ix.push(n); }
  for (const a in by) { by[a].key = null; by[a].px = Uint32Array.from(by[a].px); by[a].ix = Uint32Array.from(by[a].ix); } const cur = {}, T = {};
  const col = k => [(k >> 16) / 255, (k >> 8 & 255) / 255, (k & 255) / 255];
  return to => {                                          // to: {番号: '#rrggbb'}。変わった所が無ければ false
    let any = false; for (const id in gs) { const c = to[id] || null; if ((cur[id] || null) === c) continue; any = true; cur[id] = c; T[id] = c ? lab(EM.hex(c)) : null; const b = by[id]; if (!b) continue;
      const L = new Uint8ClampedArray(b.pal.length * 3); b.pal.forEach((k, n) => { const v = c ? EM.tone(col(k), gs[id], T[id]) : col(k); for (let j = 0; j < 3; j++) L[n * 3 + j] = Math.floor(v[j] * 255 + .5); }); const { px, ix } = b; for (let n = 0; n < px.length; n++) { const i = px[n] * 4, m = ix[n] * 3; out[i] = L[m]; out[i + 1] = L[m + 1]; out[i + 2] = L[m + 2]; } }
    if (any) for (const p of mixd) { const i = p * 4, a = map[i], b = map[i + 1], w = map[i + 2] / 255, c = [u8[i] / 255, u8[i + 1] / 255, u8[i + 2] / 255]; if (!T[a] && !T[b]) { out[i] = u8[i]; out[i + 1] = u8[i + 1]; out[i + 2] = u8[i + 2]; continue; }
      const ma = gs[a] && gs[a].mid, mb = gs[b] && gs[b].mid, v = ma && mb ? [0, 1, 2].map(j => mb[j] - ma[j]) : [0, 0, 0], ca = c.map((x, j) => clamp(x - w * v[j], 0, 1)), cb = c.map((x, j) => clamp(x + (1 - w) * v[j], 0, 1)), da = T[a] ? EM.tone(ca, gs[a], T[a]) : ca, db = T[b] ? EM.tone(cb, gs[b], T[b]) : cb; for (let j = 0; j < 3; j++) out[i + j] = Math.floor(clamp(c[j] + (1 - w) * (da[j] - ca[j]) + w * (db[j] - cb[j]), 0, 1) * 255 + .5); }
    return any ? out : false;
  };
};
const HAIR = 1, SKIN = 2, EAR = 3, CLOTH = 4; EM.GROUP = { HAIR, SKIN, EAR, CLOTH };
// 書き出し用: 同じ大きさで重なる絵の列を、絵のある所だけに切り、キャンバスの外を落とす
EM.trim = (L, canvas) => { let b = [1e9, 1e9, -1e9, -1e9]; for (const o of L) { const q = alphaBox(o.im, .004); if (q) b = [Math.min(b[0], q[0] + o.x), Math.min(b[1], q[1] + o.y), Math.max(b[2], q[2] + o.x), Math.max(b[3], q[3] + o.y)]; } const x = Math.max(0, b[0] - 2), y = Math.max(0, b[1] - 2), w = Math.max(1, Math.min(canvas[0], b[2] + 3) - x), h = Math.max(1, Math.min(canvas[1], b[3] + 3) - y);
  return { x, y, w, h, ims: L.map(o => { const r = image(w, h); for (let j = 0; j < h; j++) { const s = ((j + y - o.y) * o.im.w + x - o.x) * 4; for (let i = 0; i < w * 4; i++) { const X = x - o.x + (i >> 2); if (X >= 0 && X < o.im.w && j + y >= o.y && j + y < o.y + o.im.h) r.d[j * w * 4 + i] = o.im.d[s + i]; } } return r; }) }; };
// つまみの色を、このキャラのまとまりに当てる(ld/eyemaker.py の color_plan と同じ)
EM.colorPlan = (G, c) => {
  const to = {}, miss = [], has = i => G.some(g => g.id === i); if (isColor(c.hair) && has(HAIR)) { to[HAIR] = c.hair; if (c.ears && has(EAR)) to[EAR] = c.hair; } if (isColor(c.skin) && has(SKIN)) to[SKIN] = c.skin;
  for (const f in c.cloth) { if (!isColor(f) || !isColor(c.cloth[f])) continue; const q = lab(EM.hex(f)); let best = null, bd = .06; for (const g of G) { if (g.id < CLOTH) continue; const z = lab(EM.hex(g.hex)), d = Math.hypot(z[0] - q[0], z[1] - q[1], z[2] - q[2]); if (d < bd) { bd = d; best = g.id; } } if (best) to[best] = c.cloth[f]; else miss.push(f); }
  return { to, miss };
};
// 肌を変えた時に、目と口の細い線(二重・下まぶた・閉じた口)も合わせるための値。変えていなければ null
EM.skinLink = (G, c) => { const g = G.find(q => q.id === SKIN); return isColor(c.skin) && g ? { g, t: lab(EM.hex(c.skin)) } : null; };
EM.skinEye = (e, skin) => { if (skin) for (const k of ['crease', 'lower']) if (e.layers[k]) toneImage(e.layers[k], skin.g, skin.t); return e; };
EM.sameColor = c => !c.hair && !c.skin && !Object.values(c.cloth).some(Boolean);
// 髪を変えた時に、眉も合わせるための値。合わせない時は null
EM.browLink = (G, c) => { const h = G.find(g => g.id === HAIR); return c.brow && c.hair && h ? { from: h.main, to: lab(EM.hex(c.hair)) } : null; };
if (typeof module !== 'undefined' && module.exports) module.exports = EM; root.EM = EM;
})(typeof window !== 'undefined' ? window : globalThis);
