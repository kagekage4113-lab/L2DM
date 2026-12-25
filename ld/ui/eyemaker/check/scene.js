// 試験用: 画面へ渡す data(eyemaker.py data)を読み、作った目を顔に重ねて絵にする
const fs = require('fs'), PNG = require('./node_png.js'), EM = require('../core.js'), FACE = require('../face.js'), FIT = require('../fit.js');
function load(file) {
  const d = typeof file === 'string' ? JSON.parse(fs.readFileSync(file, 'utf8')) : file, im = s => { if (!s) return null; const p = PNG.fromUrl(s); return EM.fromU8(p.w, p.h, p.u); };
  const S = { d, under: im(d.under), over: im(d.over), brow: im(d.brow), ref: im(d.ref), bases: {} };
  for (const e of d.eyes) { const q = Object.assign({}, e, { layers: {} }); for (const k in e.layers) q.layers[k] = im(e.layers[k]); const u = crop(S.under, e.x - d.box[0], e.y - d.box[1], e.w, e.h); const B = EM.prepare(q, u); if (e.auto) { B.auto = Object.assign({}, e.auto, { layers: {} }); for (const k in e.auto.layers) B.auto.layers[k] = im(e.auto.layers[k]); } S.bases[e.name] = B; }
  S.target = {}; for (const s in S.bases) S.target[s] = FIT.target(S.bases[s], d.box, S.under, S.brow, S.over, S.ref);
  return S;
}
function crop(im, x, y, w, h) { const o = EM.image(w, h); for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) { const X = x + i, Y = y + j; if (X < 0 || Y < 0 || X >= im.w || Y >= im.h) continue; for (let c = 0; c < 4; c++) o.d[(j * w + i) * 4 + c] = im.d[(Y * im.w + X) * 4 + c]; } return o; }
function render(S, pair, st, scale, box, opt) {          // box: 顔の枠の中の [x0,y0,x1,y1]
  opt = opt || {}; box = box || [0, 0, S.under.w, S.under.h]; const w = Math.round((box[2] - box[0]) * scale), h = Math.round((box[3] - box[1]) * scale), o = EM.image(w, h), t = [0, 0, 0, 0];
  for (let i = 0; i < o.d.length; i += 4) { o.d[i] = o.d[i + 1] = o.d[i + 2] = .93; o.d[i + 3] = 1; }
  const put = im => { if (!im) return; for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { EM.sample(im, box[0] + (x + .5) / scale, box[1] + (y + .5) / scale, t); if (!t[3]) continue; const p = (y * w + x) * 4, k = 1 - t[3]; for (let c = 0; c < 4; c++) o.d[p + c] = o.d[p + c] * k + t[c]; } };
  put(S.under);
  if (pair) for (const s of ['L', 'R']) { const e = pair[s], r = FACE.draw(e, FACE.sideState(st, s, opt.blink || 0), scale, opt.draw), ox = Math.round((e.x - S.d.box[0] - box[0]) * scale), oy = Math.round((e.y - S.d.box[1] - box[1]) * scale);
    for (let y = 0; y < r.h; y++) for (let x = 0; x < r.w; x++) { const X = x + ox, Y = y + oy; if (X < 0 || Y < 0 || X >= w || Y >= h) continue; const a = (y * r.w + x) * 4, p = (Y * w + X) * 4, k = 1 - r.d[a + 3]; for (let c = 0; c < 4; c++) o.d[p + c] = o.d[p + c] * k + r.d[a + c]; } }
  put(S.brow); if (!opt.noHair) put(S.over); return o;
}
function eyesBox(S, m) { const e = S.d.eyes, b = S.d.box; m = m || 0; return [Math.min(...e.map(q => q.x)) - b[0] - m, Math.min(...e.map(q => q.y)) - b[1] - m, Math.max(...e.map(q => q.x + q.w)) - b[0] + m, Math.max(...e.map(q => q.y + q.h)) - b[1] + m]; }
function sheet(tiles, cols, file) { const w = Math.max(...tiles.map(t => t.w)), h = Math.max(...tiles.map(t => t.h)), rows = Math.ceil(tiles.length / cols), o = EM.image(cols * (w + 4), rows * (h + 4)); for (let i = 0; i < o.d.length; i++) o.d[i] = 1; tiles.forEach((t, n) => { const ox = (n % cols) * (w + 4), oy = Math.floor(n / cols) * (h + 4); for (let y = 0; y < t.h; y++) for (let x = 0; x < t.w; x++) for (let c = 0; c < 4; c++) o.d[((y + oy) * o.w + x + ox) * 4 + c] = t.d[(y * t.w + x) * 4 + c]; }); PNG.write(file, o.w, o.h, EM.toU8(o)); }
const make = (S, design) => FACE.gaze(EM.renderPair(S.bases, design), S.d.gaze_loss || 8);
module.exports = { load, crop, render, eyesBox, sheet, make, EM, FACE, FIT, PNG };
