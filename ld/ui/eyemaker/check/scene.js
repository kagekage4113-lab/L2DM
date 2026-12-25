// 試験用: 画面へ渡す data(eyemaker.py data)を読み、作った目・眉・口・色を顔に重ねて絵にする
const fs = require('fs'), PNG = require('./node_png.js'), EM = require('../core.js'), FACE = require('../face.js'), FIT = require('../fit.js');
function load(file) {
  const d = typeof file === 'string' ? JSON.parse(fs.readFileSync(file, 'utf8')) : file, raw = s => s ? PNG.fromUrl(s) : null, im = s => { const p = raw(s); return p && EM.fromU8(p.w, p.h, p.u); }, W = d.box[2] - d.box[0], H = d.box[3] - d.box[1];
  const S = { d, bases: {}, brows: {}, raw: { under: raw(d.under), over: raw(d.over), under_map: raw(d.under_map), over_map: raw(d.over_map) } }; S.under = EM.fromU8(W, H, S.raw.under.u); S.over = EM.fromU8(W, H, S.raw.over.u);
  S.tint = { under: EM.colorizer(S.raw.under.u, S.raw.under_map.u, d.groups), over: EM.colorizer(S.raw.over.u, S.raw.over_map.u, d.groups) };
  S.ref = d.ref ? place(im(d.ref), d.facebox[0] - d.box[0], d.facebox[1] - d.box[1], W, H) : null;
  for (const e of d.eyes) { const q = Object.assign({}, e, { layers: {} }); for (const k in e.layers) q.layers[k] = im(e.layers[k]); const u = crop(S.under, e.x - d.box[0], e.y - d.box[1], e.w, e.h); const B = EM.prepare(q, u); if (e.auto) { B.auto = Object.assign({}, e.auto, { layers: {} }); for (const k in e.auto.layers) B.auto.layers[k] = im(e.auto.layers[k]); } S.bases[e.name] = B; }
  for (const b of d.brows) { const B = EM.prepareBrow(Object.assign({}, b, { im: im(b.im) })); if (B) S.brows[b.name] = B; }
  if (d.mouth) { const m = Object.assign({}, d.mouth, { layers: {} }); for (const k in d.mouth.layers) m.layers[k] = im(d.mouth.layers[k]); S.mouth = EM.prepareMouth(m, S.bases.L.cols.skin); }
  S.brow = EM.image(W, H); for (const s in S.brows) add(S.brow, S.brows[s].im, S.brows[s].x - d.box[0], S.brows[s].y - d.box[1]);
  S.target = {}; for (const s in S.bases) S.target[s] = FIT.target(S.bases[s], d.box, S.under, S.brow, S.over, S.ref);
  return S;
}
function crop(im, x, y, w, h) { const o = EM.image(w, h); for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) { const X = x + i, Y = y + j; if (X < 0 || Y < 0 || X >= im.w || Y >= im.h) continue; for (let c = 0; c < 4; c++) o.d[(j * w + i) * 4 + c] = im.d[(Y * im.w + X) * 4 + c]; } return o; }
function add(o, im, ox, oy) { for (let y = 0; y < im.h; y++) for (let x = 0; x < im.w; x++) { const X = x + ox, Y = y + oy; if (X < 0 || Y < 0 || X >= o.w || Y >= o.h) continue; const a = (y * im.w + x) * 4, p = (Y * o.w + X) * 4, k = 1 - im.d[a + 3]; for (let c = 0; c < 4; c++) o.d[p + c] = o.d[p + c] * k + im.d[a + c]; } return o; }
const place = (im, ox, oy, w, h) => add(EM.image(w, h), im, ox, oy);
// 作った物を全部: 目(pair)・眉・口・色
function make(S, design) {
  const pair = FACE.gaze(EM.renderPair(S.bases, design), S.d.gaze_loss || 8), c = design.color || EM.color(), link = EM.browLink(S.d.groups, c), skin = EM.skinLink(S.d.groups, c), brow = {}; for (const s in pair) EM.skinEye(pair[s], skin); for (const s in S.brows) brow[s] = EM.renderBrow(S.brows[s], design[s].brow, link);
  pair.brow = brow; pair.mouth = {}; if (S.mouth) for (const [k] of EM.MOUTHS) { const m = EM.renderMouth(S.mouth, design.mouth || EM.mouth(), k, skin); if (m) pair.mouth[k] = m; } pair.to = EM.colorPlan(S.d.groups, c).to; return pair;
}
function render(S, pair, st, scale, box, opt) {          // box: 絵の枠の中の [x0,y0,x1,y1]。opt.mouth: 口の形
  opt = opt || {}; box = box || faceBox(S); const w = Math.round((box[2] - box[0]) * scale), h = Math.round((box[3] - box[1]) * scale), o = EM.image(w, h), t = [0, 0, 0, 0], b = S.d.box;
  for (let i = 0; i < o.d.length; i += 4) { o.d[i] = o.d[i + 1] = o.d[i + 2] = .93; o.d[i + 3] = 1; }
  const put = (im, dx, dy) => { if (!im) return; for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const X = box[0] + (x + .5) / scale - (dx || 0), Y = box[1] + (y + .5) / scale - (dy || 0); if (X < 0 || Y < 0 || X > im.w || Y > im.h) continue; EM.sample(im, X, Y, t); if (!t[3]) continue; const p = (y * w + x) * 4, k = 1 - t[3]; for (let c = 0; c < 4; c++) o.d[p + c] = o.d[p + c] * k + t[c]; } };
  const to = pair && pair.to || {}, col = k => { const u = S.tint[k](to); return u ? EM.fromU8(S[k].w, S[k].h, u) : Object.keys(to).length ? S['last_' + k] : S[k]; }; const U = col('under'), O = col('over'); S.last_under = U; S.last_over = O;
  put(U);
  if (pair) for (const s of ['L', 'R']) { const e = pair[s], r = FACE.draw(e, FACE.sideState(st, s, opt.blink || 0), scale, opt.draw); add(o, r, Math.round((e.x - b[0] - box[0]) * scale), Math.round((e.y - b[1] - box[1]) * scale)); }
  const m = pair && pair.mouth && pair.mouth[opt.mouth || 'closed']; if (m) put(m.im, m.x - b[0], m.y - b[1]);
  if (pair && pair.brow) for (const s in pair.brow) { const q = pair.brow[s], r = FACE.drawBrow(q, st.brow, scale); add(o, r, Math.round((q.x - b[0] - box[0]) * scale), Math.round((q.y - b[1] - box[1]) * scale)); } else put(S.brow);
  if (!opt.noHair) put(O); return o;
}
const faceBox = S => { const f = S.d.facebox, b = S.d.box; return [f[0] - b[0], f[1] - b[1], f[2] - b[0], f[3] - b[1]]; };
function eyesBox(S, m) { const e = S.d.eyes, b = S.d.box; m = m || 0; return [Math.min(...e.map(q => q.x)) - b[0] - m, Math.min(...e.map(q => q.y)) - b[1] - m, Math.max(...e.map(q => q.x + q.w)) - b[0] + m, Math.max(...e.map(q => q.y + q.h)) - b[1] + m]; }
function mouthBox(S, m) { const M = S.mouth, b = S.d.box, r = m || 1; return [M.x + M.cx - r * M.U - b[0], M.y + M.cy - .7 * r * M.U - b[1], M.x + M.cx + r * M.U - b[0], M.y + M.cy + r * M.U - b[1]].map(Math.round); }
function sheet(tiles, cols, file) { const w = Math.max(...tiles.map(t => t.w)), h = Math.max(...tiles.map(t => t.h)), rows = Math.ceil(tiles.length / cols), o = EM.image(cols * (w + 4), rows * (h + 4)); for (let i = 0; i < o.d.length; i++) o.d[i] = 1; tiles.forEach((t, n) => { const ox = (n % cols) * (w + 4), oy = Math.floor(n / cols) * (h + 4); for (let y = 0; y < t.h; y++) for (let x = 0; x < t.w; x++) for (let c = 0; c < 4; c++) o.d[((y + oy) * o.w + x + ox) * 4 + c] = t.d[(y * t.w + x) * 4 + c]; }); PNG.write(file, o.w, o.h, EM.toU8(o)); }
module.exports = { load, crop, add, render, eyesBox, faceBox, mouthBox, sheet, make, EM, FACE, FIT, PNG };
