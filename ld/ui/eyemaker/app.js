// キャラメイクの画面。絵の計算は core.js、まばたき・視線・眉の動きは face.js、つまみの一覧は designs.js
// LD の画面(サーバー)から開いた時は組み立ての結果へ書き出し、1枚版ではファイルに保存する
(() => {
'use strict';
const $ = s => document.querySelector(s), EM = window.EM, FACE = window.FACE, FIT = window.FIT, MK = window.MAKER, LOCAL = window.EYEMAKER_DATA || null;
const el = (t, a, ...c) => { const e = document.createElement(t); for (const k in a || {}) { if (k.startsWith('on')) e[k] = a[k]; else if (a[k] !== false && a[k] != null) e.setAttribute(k, a[k] === true ? '' : a[k]); } for (const x of c.flat()) if (x != null) e.append(x); return e; };
const st = { char: null, D: null, S: null, design: MK.original(), side: 'both', cat: 'start', view: 'face', hair: 1, light: 'day', expr: 0, lid: 0, blink: true, follow: false, compare: false, hl: 0, pair: null, pair0: null, hist: [], fut: [], busy: false, dirty: false, mouth: 'auto', talk: false, dye: 0 };
window.EYEMAKER = { st, api: {} };
const act = () => st.side === 'R' ? 'R' : 'L', sides = () => st.side === 'both' ? ['L', 'R'] : [st.side], view = (d, a) => Object.assign({}, d[a], { mouth: d.mouth, color: d.color }), cur = () => view(st.design, act());
const WHOLE = { mouth: 1, color: 1 }, put = (d, a, v) => { for (const g in v) (WHOLE[g] ? d : d[a])[g] = v[g]; }, DEF = () => Object.assign(EM.side(), { mouth: EM.mouth(), color: EM.color() }), cat = () => MK.cats.find(q => q.id === st.cat);
const eyesOf = s => { const o = {}; for (const g of EM.EYES) o[g] = s[g]; return o; }, same = (a, b) => JSON.stringify(a) === JSON.stringify(b), ORIG = MK.original(), ownEyes = d => same(eyesOf(d.L), eyesOf(ORIG.L)) && same(eyesOf(d.R), eyesOf(ORIG.R));

// ---------------------------------------------------------------- 通信と絵の読み込み
async function api(path, body) { const r = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-LD': '1' }, body: JSON.stringify(body) }); const j = await r.json(); if (!r.ok) throw new Error(j.error || r.status); return j; }
const loadImg = src => new Promise((ok, ng) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ng(new Error('絵を読めませんでした')); i.src = src; });
const mk = (w, h) => { const c = document.createElement('canvas'); c.width = Math.max(1, w); c.height = Math.max(1, h); return c; };
async function pixels(src) { const i = await loadImg(src), c = mk(i.width, i.height), x = c.getContext('2d'); x.drawImage(i, 0, 0); const u8 = x.getImageData(0, 0, c.width, c.height).data; return { im: EM.fromU8(c.width, c.height, u8), cv: c, u8 }; }
const toCanvas = im => { const c = mk(im.w, im.h), x = c.getContext('2d'), d = x.createImageData(im.w, im.h); d.data.set(EM.toU8(im)); x.putImageData(d, 0, 0); return c; };
let toastT; const toast = m => { const t = $('#toast'); t.textContent = m; t.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('on'), 3200); };
const message = m => { const e = $('#msg'); e.hidden = !m; e.textContent = m || ''; };
const store = { get: (k, d) => { try { return JSON.parse(localStorage.getItem('ld-eyemaker:' + k)) || d; } catch (e) { return d; } }, set: (k, v) => { try { localStorage.setItem('ld-eyemaker:' + k, JSON.stringify(v)); } catch (e) { /* 保存できない環境でも画面は使える */ } } };

async function openChar(name) {
  st.char = name; st.S = null; st.pair = null; message('読み込んでいます…');
  let D; try { D = LOCAL ? LOCAL.find(d => d.name === name) : await api('/api/eyemaker/' + encodeURIComponent(name)); } catch (e) { message(e.message); paint(); return; }
  if (st.char !== name) return; const [u, o, um, om, r] = await Promise.all([D.under, D.over, D.under_map, D.over_map, D.ref].map(s => s ? pixels(s) : null)), W = u.im.w, H = u.im.h, S = { D, under: u, over: o, ref: null, map: { under: um.u8, over: om.u8 }, bases: {}, target: {}, brows: {}, mouth: null };
  try {
    if (r) { const c = mk(W, H); c.getContext('2d').drawImage(r.cv, D.facebox[0] - D.box[0], D.facebox[1] - D.box[1]); S.ref = { cv: c, im: EM.fromU8(W, H, c.getContext('2d').getImageData(0, 0, W, H).data) }; }
    const bc = mk(W, H), bx = bc.getContext('2d'); for (const b of D.brows) { const q = await pixels(b.im), B = EM.prepareBrow(Object.assign({}, b, { im: q.im })); bx.drawImage(q.cv, b.x - D.box[0], b.y - D.box[1]); if (B) S.brows[b.name] = B; } const brow = EM.fromU8(W, H, bx.getImageData(0, 0, W, H).data);
    for (const e of D.eyes) {
      const q = Object.assign({}, e, { layers: {} }); for (const k in e.layers) q.layers[k] = (await pixels(e.layers[k])).im;
      const B = EM.prepare(q, FIT.crop(u.im, e.x - D.box[0], e.y - D.box[1], e.w, e.h)); if (e.auto) { B.auto = Object.assign({}, e.auto, { layers: {} }); for (const k in e.auto.layers) B.auto.layers[k] = (await pixels(e.auto.layers[k])).im; }
      S.bases[e.name] = B; if (S.ref) S.target[e.name] = FIT.target(B, D.box, u.im, brow, o.im, S.ref.im);
    }
    if (D.mouth) { const m = Object.assign({}, D.mouth, { layers: {} }); for (const k in D.mouth.layers) m.layers[k] = (await pixels(D.mouth.layers[k])).im; S.mouth = EM.prepareMouth(m, S.bases.L.cols.skin); }
  } catch (e) { message('このキャラは、まだ画面で作れません。' + e.message); return; }
  if (st.char !== name) return;
  st.D = D; st.S = S; st.hist = []; st.fut = []; st.dirty = false; st.hl = 0; st.dye = 0; EYE.clear(); st.design = MK.original(); st.pair0 = make(st.design); st.pair0.rate = rates(st.pair0);
  const draft = store.get('draft:' + name + ':' + D.base, null), saved = D.design && D.design['使う'] !== false ? D.design : null;
  if (draft) { st.design = EM.normalize(draft); st.dirty = true; } else if (saved && saved.L) st.design = EM.normalize(saved);
  message(S.bases.L.broken || S.bases.R.broken ? 'このキャラは、組み立てた結果で黒目とまつ毛が離れています。先に目の素材を直して、もう一度「作る」を押してください。' : ''); base1(); renderNow(); panel(); buttons();
  if (draft) toast('前に作りかけた物を開きました');
}

// ---------------------------------------------------------------- 目を作り直す
// 目は、目のつまみが変わった時だけ作り直す。口は、見せる形だけをその時に作る
const EYE = new Map();
function make(d) {
  const S = st.S, G = st.D.groups, skin = EM.skinLink(G, d.color), hair = EM.browLink(G, d.color), key = JSON.stringify([eyesOf(d.L), eyesOf(d.R), d.hlMirror, skin && d.color.skin]); let e = EYE.get(key);
  if (!e) { e = FACE.gaze(EM.renderPair(S.bases, d), st.D.gaze_loss || 8); for (const s of ['L', 'R']) EM.skinEye(e[s], skin); if (EYE.size > 3) EYE.delete(EYE.keys().next().value); EYE.set(key, e); }
  const p = { L: e.L, R: e.R, brow: {}, mouths: {}, plan: EM.colorPlan(G, d.color) }, m = EM.clone(d.mouth); for (const s in S.brows) p.brow[s] = EM.renderBrow(S.brows[s], d[s].brow, hair);
  p.mouth = k => S.mouth && (p.mouths[k] || (p.mouths[k] = EM.renderMouth(S.mouth, m, k, skin) || (k === 'closed' ? null : p.mouth('closed')))); return p;
}
// 体と髪の色。塗り替えた絵は1組だけ持つ(見比べる時は、もとの絵を使う)
function colored(plan) {
  const S = st.S; if (!Object.keys(plan.to).length) return S; if (!S.tint) { S.tint = {}; S.col = {}; for (const k of ['under', 'over']) { S.tint[k] = EM.colorizer(S[k].u8, S.map[k], st.D.groups); const c = mk(S[k].cv.width, S[k].cv.height); c.getContext('2d').drawImage(S[k].cv, 0, 0); S.col[k] = { cv: c }; } }
  for (const k of ['under', 'over']) { const u = S.tint[k](plan.to); if (!u) continue; const c = S.col[k].cv, x = c.getContext('2d'), d = x.createImageData(c.width, c.height); d.data.set(u); x.putImageData(d, 0, 0); } return S.col;
}
const CV = new WeakMap(), canvasOf = im => { let c = CV.get(im); if (!c) CV.set(im, c = toCanvas(im)); return c; };
const shape = () => { const n = FACE.EXPR[st.expr][0]; if (st.say) return st.say; if (st.mouth !== 'auto') return st.mouth; const c = cat(); return c && c.mouth && st.expr === 0 ? c.mouth : FACE.REST[n] || 'closed'; };
const rates = p => { if (!st.S.ref) return null; const a = ['L', 'R'].map(s => FIT.score(p[s], st.S.target[s])); return (a[0].rate * st.S.target.L.n + a[1].rate * st.S.target.R.n) / (st.S.target.L.n + st.S.target.R.n); };
let pend = false; function render() { if (pend) return; pend = true; requestAnimationFrame(() => { pend = false; renderNow(); }); }
let slow; function renderNow() { if (!st.S) return; st.pair = make(st.design); paint(); clearTimeout(slow); slow = setTimeout(after, 140); }
function after() { if (!st.S || !st.pair) return; st.pair.rate = rates(st.pair); small(); const n = []; for (const s of ['L', 'R']) { const w = s === 'L' ? '画面左' : '画面右', p = st.pair[s]; p.note.forEach(t => n.push(w + ': ' + t)); if (p.touch.length) n.push(w + ': 大きすぎて、絵の枠の端で切れています。少し小さくしてください。'); if (p.soft < 1) n.push(w + ': 形をこれ以上曲げると絵が崩れるので、弱めています。'); } const G = Math.min(...['L', 'R'].flatMap(s => [-st.pair[s].gazeMin, st.pair[s].gazeMax])); if (G < 3) n.push('この目は、視線を左右に動かせる幅が狭めです。黒目を小さくするか、目の横幅を広げると広がります。'); if (st.S.mouth && Object.values(st.pair.mouths).some(m => m && m.touch)) n.push('口が大きすぎて、絵の枠の端で切れています。少し小さくしてください。'); if (st.pair.plan.miss.length) n.push('別のキャラの服の色が残っています。「色」の「服」で選び直してください。'); st.warn = n; const w = $('#warn'); if (w) w.textContent = n.join(' '); thumbs(); }

// 変える。link の時は、左右の違いを保ったまま同じだけ動かす
function change(f, commit) {
  const o = EM.clone(st.design), a = act(), v = view(st.design, a); f(v, a); put(st.design, a, v); const A = st.design[a]; touched(A, o[a], a);
  if (st.side === 'both') { const B = st.design.R; for (const g in A) { if (Array.isArray(A[g])) { if (JSON.stringify(A[g]) !== JSON.stringify(o.L[g])) B[g] = EM.clone(A[g]); continue; } for (const k in A[g]) if (A[g][k] !== o.L[g][k]) B[g][k] = typeof A[g][k] === 'number' ? o.R[g][k] + A[g][k] - o.L[g][k] : A[g][k]; } }
  if (commit) push(o); render();
}
// 目を何か変えたら、黒目が欠けない補正も入れる。もとの目に戻したら外す(書き出した時に、作る前と同じになるように)
function touched(n, o, a) { if (same(eyesOf(n), eyesOf(o))) return; const z = EM.clone(eyesOf(n)); z.iris.guard = false; if (same(z, eyesOf(ORIG[a]))) n.iris.guard = false; else if (!n.iris.guard && !o.iris.guard) n.iris.guard = true; }
let before = null; const begin = () => { if (!before) before = EM.clone(st.design); }, end = () => { if (before && JSON.stringify(before) !== JSON.stringify(st.design)) push(before); before = null; };
function push(o) { if (JSON.stringify(o) === JSON.stringify(st.design)) return; st.hist.push(o); if (st.hist.length > 100) st.hist.shift(); st.fut = []; st.dirty = true; store.set('draft:' + st.char + ':' + st.D.base, st.design); buttons(); }
function replaceDesign(d, msg) { const o = EM.clone(st.design); st.design = d; push(o); renderNow(); panel(); if (msg) toast(msg); }
function undo() { if (!st.hist.length) return; st.fut.push(EM.clone(st.design)); st.design = st.hist.pop(); store.set('draft:' + st.char + ':' + st.D.base, st.design); renderNow(); panel(); buttons(); }
function redo() { if (!st.fut.length) return; st.hist.push(EM.clone(st.design)); st.design = st.fut.pop(); store.set('draft:' + st.char + ':' + st.D.base, st.design); renderNow(); panel(); buttons(); }
function buttons() { const ct = cat(); $('#link').style.visibility = ct && ct.whole ? 'hidden' : ''; document.querySelectorAll('#mouths button').forEach(b => { const on = b.dataset.v === st.mouth; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); }); $('#undo').disabled = !st.hist.length; $('#redo').disabled = !st.fut.length; $('#save').disabled = !st.S || st.busy; for (const [id, v] of [['link', st.side], ['view', st.view], ['hair', String(st.hair)], ['light', st.light]]) document.querySelectorAll('#' + id + ' button').forEach(b => { const on = b.dataset.v === v; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); }); document.querySelectorAll('#cats [data-v]').forEach(b => { b.classList.toggle('on', b.dataset.v === st.cat); }); document.querySelectorAll('#cats [data-part]').forEach(b => { const on = !!ct && b.dataset.part === ct.part; if (b.className === 'sub') b.hidden = !on; else { b.classList.toggle('on', on); b.setAttribute('aria-expanded', on); } }); document.querySelectorAll('#expr button').forEach((b, i) => { b.classList.toggle('on', i === st.expr); b.setAttribute('aria-pressed', i === st.expr); }); }

// ---------------------------------------------------------------- 顔を描く
const LIGHT = { day: null, dusk: 'rgb(255,214,178)', night: 'rgb(132,146,200)' };
const cv = $('#cv'), cx = cv.getContext('2d'); let geo = { z: 1, x: 0, y: 0, w: 1, h: 1 };
const faceBox = () => { const f = st.D.facebox, b = st.D.box; return [f[0] - b[0], f[1] - b[1], f[2] - b[0], f[3] - b[1]]; }, mouthBox = m => { const M = st.S.mouth, b = st.D.box; return [M.x + M.cx - m * M.U - b[0], M.y + M.cy - .75 * m * M.U - b[1], M.x + M.cx + m * M.U - b[0], M.y + M.cy + .95 * m * M.U - b[1]]; };
function viewBox() {
  const b = st.D.box, q = s => { const E = st.pair0[s], B = EM.alphaBox(E.layers.lash, .3), I = EM.alphaBox(E.layers.iris, .3); return [E.x + B[0], E.y + Math.min(B[1], I[1]), E.x + B[2], E.y + Math.max(B[3], I[3])]; }, L = q('L'), R = q('R'), U = st.S.bases.L.U;
  if (st.view === 'body') return [0, 0, b[2] - b[0], b[3] - b[1]]; if (st.view === 'mouth' && st.S.mouth) return mouthBox(1.35); if (st.view === 'face' || st.view === 'mouth') { const f = faceBox(); return [f[0], f[1] + (f[3] - f[1]) * .1, f[2], f[3]]; }
  let r = st.view === 'one' ? (act() === 'L' ? L : R) : [L[0], Math.min(L[1], R[1]), R[2], Math.max(L[3], R[3])]; const up = cat() && cat().thumb === 'brow' ? 1 : .6;
  r = [r[0] - .35 * U, r[1] - up * U, r[2] + .35 * U, r[3] + .4 * U]; return [r[0] - b[0], r[1] - b[1], r[2] - b[0], r[3] - b[1]];
}
const pose = s => { const x = st.pose ? FACE.EXPR.find(e => e[0] === st.pose)[1] : FACE.EXPR[st.expr][1], v = FACE.sideState(x, s, st.bl || 0); v.lid = v.lid + st.lid / 100 * (1 - v.lid); v.gx += st.gx || 0; v.gy += st.gy || 0; const m = Math.hypot(v.gx, v.gy); if (m > 7) { v.gx *= 7 / m; v.gy *= 7 / m; } return v; };
function drawFace(x, W, H, box, z, pair, o) {              // x の左上に box を z 倍で描く。順番: 体と顔 → 目 → 口 → 眉 → 髪など(Unity と同じ)
  const S = st.S, D = st.D, C = o.col || colored(pair.plan), im = (c, a) => { if (a <= 0) return; x.globalAlpha = a; x.drawImage(c, -box[0] * z, -box[1] * z, c.width * z, c.height * z); x.globalAlpha = 1; }, at = (c, e) => x.drawImage(c, (e.x - D.box[0] - box[0]) * z, (e.y - D.box[1] - box[1]) * z, e.w * z, e.h * z); x.imageSmoothingEnabled = true; x.imageSmoothingQuality = 'high'; im(C.under.cv, 1);
  for (const s of ['L', 'R']) at(toCanvas(FACE.draw(pair[s], o.pose(s), o.q)), pair[s]);
  const m = pair.mouth(o.mouth || 'closed'); if (m) at(canvasOf(m.im), m);
  const bw = o.brow || [0, 0, 0]; for (const s in pair.brow) { const b = pair.brow[s]; at(bw[0] || bw[1] || bw[2] ? toCanvas(FACE.drawBrow(b, bw, Math.max(2, o.q))) : canvasOf(b.im), b); }
  im(C.over.cv, o.hair); if (LIGHT[o.light]) { x.globalCompositeOperation = 'multiply'; x.fillStyle = LIGHT[o.light]; x.fillRect(0, 0, W, H); x.globalCompositeOperation = 'source-over'; }
}
function paint(fast) {
  const r = $('#stage').getBoundingClientRect(), dpr = Math.min(2, window.devicePixelRatio || 1), W = Math.round((r.width || 760) * dpr), H = Math.round((r.height || 460) * dpr); if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; } cx.setTransform(1, 0, 0, 1, 0, 0); cx.clearRect(0, 0, W, H); if (!st.S || !st.pair) return;
  const b = viewBox(), z = Math.min(W / (b[2] - b[0]), H / (b[3] - b[1])), bx = [b[0] - (W / z - (b[2] - b[0])) / 2, b[1] - (H / z - (b[3] - b[1])) / 2]; geo = { z, x: bx[0], y: bx[1], dpr }; const x = st.pose ? FACE.EXPR.find(e => e[0] === st.pose)[1] : FACE.EXPR[st.expr][1];
  drawFace(cx, W, H, bx, z, st.compare ? st.pair0 : st.pair, { q: EM.clamp(Math.round(z), 1, fast ? 2 : 3), pose, brow: x.brow, mouth: shape(), hair: st.hair, light: st.light }); if (!st.compare) handles(); else { cx.fillStyle = 'rgba(35,33,31,.8)'; cx.font = `${14 * dpr}px sans-serif`; cx.fillText('作る前', 14 * dpr, 24 * dpr); }
}
let baseSmall = null; const eyesBox = () => { const b = st.D.box, L = st.pair0.L, R = st.pair0.R, U = st.S.bases.L.U; return [L.x + L.xa - b[0] - .75 * U, Math.min(L.up[(L.xa + L.xb) >> 1] + L.y, R.up[(R.xa + R.xb) >> 1] + R.y) - b[1] - .75 * U, R.x + R.xb - b[0] + .75 * U, Math.max(L.lo[(L.xa + L.xb) >> 1] + L.y, R.lo[(R.xa + R.xb) >> 1] + R.y) - b[1] + .5 * U]; };
const still = s => FACE.sideState(FACE.EXPR[0][1], s, 0);
const miniBox = () => { const c = cat() || {}; return st.S.mouth && c.thumb === 'mouth' ? mouthBox(1) : c.part === '色' && c.id !== 'eyecol' ? faceBox() : eyesBox(); };
function mini(c, pair, ref) { const b = miniBox(), w = 440, z = w / (b[2] - b[0]), h = Math.round((b[3] - b[1]) * z); c.width = w; c.height = h; const x = c.getContext('2d'); if (ref) { if (!st.S.ref) return; x.drawImage(st.S.ref.cv, -b[0] * z, -b[1] * z, st.S.ref.cv.width * z, st.S.ref.cv.height * z); return; } drawFace(x, w, h, b, z, pair, { q: 2, pose: still, mouth: cat() && cat().thumb === 'mouth' ? shape() : 'closed', hair: 1, light: 'day' }); }
const pct = v => v == null || (cat() && cat().part && cat().part !== '目') ? '' : `目の一致 ${(v * 100).toFixed(1)}%`;
function base1() { mini($('#c0'), null, true); mini($('#c1'), st.pair0); $('#r1').textContent = pct(st.pair0.rate); }
function small() { mini($('#c2'), st.pair); $('#r2').textContent = pct(st.pair.rate); }

// ---------------------------------------------------------------- 顔の上のつまみ(目頭・目尻・まぶた・黒目・光)
const PT = [['inX', 'inY'], null, [null, 'upMid'], null, ['outX', 'outY'], null, [null, 'loMid'], null]; let grab = null;
function handleList() {
  const c = MK.cats.find(q => q.id === st.cat), out = []; if (!c || !c.handles || (c.handles !== 'mouth' && (st.view === 'face' || st.view === 'mouth')) || st.view === 'body' || st.lid > 0 || st.expr || st.say) return out;
  if (c.handles === 'mouth') { const M = st.S.mouth, p = st.design.mouth, k = shape(), I = M && M.info[k]; if (!I || k === 'u') return out; const s = p.size / 100, X = M.x + M.cx - st.D.box[0] + p.x * .003 * M.U, Y = M.y + M.cy - st.D.box[1] - p.y * .003 * M.U, hw = I.hw * s * p.w / 100; out.push({ s: 'L', kind: 'mpos', x: X, y: Y + .55 * M.U * s }, { s: 'L', kind: 'mend', x: X + hw, y: Y - p.corner / 100 * .119 * M.U * s, hw: I.hw * s }); return out; }
  for (const s of ['L', 'R']) { if (st.side !== 'both' && s !== st.side) continue; const e = st.pair[s], ox = e.x - st.D.box[0], oy = e.y - st.D.box[1];
    if (c.handles === 'brow') { const b = st.pair.brow[s]; if (!b) continue; const y = x => { let m = 0, n = 0; for (let j = 0; j < b.h; j++) { const v = b.im.d[(j * b.w + x) * 4 + 3]; m += v; n += v * (j + .5); } return m > .1 ? n / m : NaN; }; for (const [kind, k] of [['bin', .04], ['bmid', .5], ['bout', .96]]) { let x = Math.round(b.ends[0] + (b.ends[1] - b.ends[0]) * k), t = 0; while (isNaN(y(x)) && t < 9) { t++; x += b.ends[1] > b.ends[0] === k < .5 ? 1 : -1; } if (!isNaN(y(x))) out.push({ s, kind, x: x + b.x - st.D.box[0], y: y(x) + b.y - st.D.box[1] }); } }
    if (c.handles === 'shape') PT.forEach((k, i) => { if (k) out.push({ s, kind: 'pt', i, x: e.points[i][0] + ox, y: e.points[i][1] + oy }); });
    if (c.handles === 'iris') { out.push({ s, kind: 'iris', x: e.iris.cx + ox, y: e.iris.cy + oy }); out.push({ s, kind: 'isize', x: e.iris.cx + ox + e.dir * e.iris.rx * .72, y: e.iris.cy + oy + e.iris.ry * .72 }); }
    if (c.handles === 'hl') st.design[s].hl.forEach((h, i) => out.push({ s, kind: 'hl', i, x: e.iris.cx + ox + (st.design.hlMirror && e.dir > 0 ? -1 : 1) * h.x / 100 * e.iris.rx, y: e.iris.cy + oy - h.y / 100 * e.iris.ry })); }
  return out;
}
function handles() { for (const h of handleList()) { const X = (h.x - geo.x) * geo.z, Y = (h.y - geo.y) * geo.z, r = (h.kind === 'hl' && h.i !== st.hl ? 5 : 7) * geo.dpr; cx.beginPath(); cx.arc(X, Y, r, 0, 7); cx.fillStyle = h.kind === 'isize' ? '#fff' : '#c94a35'; cx.fill(); cx.lineWidth = 2 * geo.dpr; cx.strokeStyle = h.kind === 'isize' ? '#c94a35' : '#fff'; cx.stroke(); } }
const evPos = e => { const r = cv.getBoundingClientRect(), k = cv.width / (r.width || cv.width); return [(e.clientX - r.left) * k / geo.z + geo.x, (e.clientY - r.top) * k / geo.z + geo.y]; };
cv.onpointerdown = e => { if (!st.S) return; const p = evPos(e), lim = 16 * geo.dpr / geo.z; let best = null, bd = lim; for (const h of handleList()) { const d = Math.hypot(h.x - p[0], h.y - p[1]); if (d < bd) { bd = d; best = h; } } if (!best) return; grab = { h: best, p, d: EM.clone(st.design) }; if (best.kind === 'hl') st.hl = best.i; begin(); if (cv.setPointerCapture) try { cv.setPointerCapture(e.pointerId); } catch (x) { /* 掴めなくても動かせる */ } };
cv.onpointermove = e => {
  if (!st.S) return; const p = evPos(e); if (st.follow && !grab) { const L = st.pair.L, R = st.pair.R, mx = (L.x + L.irisX + R.x + R.irisX) / 2 - st.D.box[0], my = (L.y + L.irisY + R.y + R.irisY) / 2 - st.D.box[1], k = (st.D.box[2] - st.D.box[0]) * .4; let gx = (p[0] - mx) / k, gy = (p[1] - my) / k; const m = Math.hypot(gx, gy); if (m > 1) { gx /= m; gy /= m; } st.gx = gx * 7; st.gy = -gy * 7; wake(); return; }
  if (!grab) return; const h = grab.h, e0 = st.pair[h.s], s0 = view(grab.d, act()), d = st.S.bases[h.s].dir, U = st.S.bases[h.s].U, sc = Math.max(.3, s0.shape.size / 100), dx = p[0] - grab.p[0], dy = p[1] - grab.p[1], u = v => Math.round(v);
  st.design = EM.clone(grab.d); const lim = (v, a) => EM.clamp(v, -a, a);
  change(q => {
    if (h.kind === 'pt') { const k = PT[h.i], f = .0025 * U * sc; if (k[0]) q.shape[k[0]] = lim(u(s0.shape[k[0]] + (h.i === 0 ? -1 : 1) * d * dx / (f * s0.shape.w / 100)), 60); q.shape[k[1]] = lim(u(s0.shape[k[1]] + (h.i === 6 ? 1 : -1) * dy / (f * s0.shape.h / 100)), 60); }
    if (h.kind[0] === 'b' && st.S.brows[h.s]) { const u0 = st.S.brows[h.s].U; if (h.kind === 'bin') q.brow.inY = lim(u(s0.brow.inY - dy / (.0035 * u0)), 60); if (h.kind === 'bmid') q.brow.arch = EM.clamp(u(s0.brow.arch - dy / (.0016 * u0)), -60, 100); if (h.kind === 'bout') { q.brow.outY = lim(u(s0.brow.outY - dy / (.0035 * u0)), 60); q.brow.len = EM.clamp(u(s0.brow.len + d * dx / (.005 * u0)), 50, 145); } }
    if (h.kind === 'mpos') { q.mouth.x = lim(u(s0.mouth.x + dx / (.003 * st.S.mouth.U)), 40); q.mouth.y = lim(u(s0.mouth.y - dy / (.003 * st.S.mouth.U)), 40); }
    if (h.kind === 'mend') { q.mouth.w = EM.clamp(u(s0.mouth.w + 100 * dx / h.hw), 60, 145); q.mouth.corner = lim(u(s0.mouth.corner - dy / (.00119 * st.S.mouth.U * s0.mouth.size / 100)), 100); }
    if (h.kind === 'iris') { q.iris.x = lim(u(s0.iris.x + d * dx / (.003 * e0.U)), 60); q.iris.y = lim(u(s0.iris.y - dy / (.003 * e0.U)), 60); }
    if (h.kind === 'isize') { const b = Math.hypot(h.x - (e0.iris.cx + e0.x - st.D.box[0]), h.y - (e0.iris.cy + e0.y - st.D.box[1])) || 1; grab.r0 = grab.r0 || { r: b, c: [e0.iris.cx + e0.x - st.D.box[0], e0.iris.cy + e0.y - st.D.box[1]] }; q.iris.size = EM.clamp(u(s0.iris.size * Math.hypot(p[0] - grab.r0.c[0], p[1] - grab.r0.c[1]) / grab.r0.r), 60, 140); }
    if (h.kind === 'hl' && q.hl[h.i]) { const m = st.design.hlMirror && d > 0 ? -1 : 1; q.hl[h.i].x = lim(u(s0.hl[h.i].x + m * dx / e0.iris.rx * 100), 95); q.hl[h.i].y = lim(u(s0.hl[h.i].y - dy / e0.iris.ry * 100), 95); }
  });
};
cv.onpointerup = cv.onpointercancel = () => { if (grab) { grab = null; end(); panel(); } };
cv.onpointerleave = () => { if (st.follow && !grab) { st.gx = st.gy = 0; wake(); } };

// ---------------------------------------------------------------- まばたき
let run = false, last = 0, bt = -1, wait = 2.2; const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches; if (reduce) st.blink = false;
function wake() { if (!run) { run = true; last = 0; requestAnimationFrame(tick); } }
function tick(t) {
  const dt = last ? Math.min(.05, (t - last) / 1000) : 0; last = t; let need = false;
  if (st.blink && !grab && !st.compare && st.S) { if (bt < 0) { wait -= dt; if (wait <= 0) { bt = 0; wait = 2.5 + Math.random() * 3.5; } } else { bt += dt; st.bl = FACE.blink(bt); need = true; if (bt > .2) { bt = -1; st.bl = 0; } } } else { bt = -1; if (st.bl) { st.bl = 0; need = true; } }
  if (st.talk && st.S) { st.tt = (st.tt || 0) - dt; if (st.tt <= 0) { const L = ['a', 'i', 'u', 'e', 'o', 'a', 'o', 'i', 'closed']; st.ti = ((st.ti || 0) + 1) % L.length; st.say = L[st.ti]; st.tt = L[st.ti] === 'closed' ? .4 : .14; need = true; } } else if (st.say) { st.say = null; need = true; }
  const g = [st.gx || 0, st.gy || 0].join(); if (g !== st.gl) { st.gl = g; need = true; } if (need) paint(bt >= 0);
  if (st.blink || st.follow || st.talk) requestAnimationFrame(tick); else { run = false; }
}

// ---------------------------------------------------------------- 右の板
const vis = i => !i.when || i.when(cur(), st.D.groups);
function panel() {
  const c = MK.cats.find(q => q.id === st.cat), p = $('#panel'); st.pose = null; st.jobs = []; const top = p.scrollTop; p.replaceChildren(); if (!c) return;
  p.append(el('h2', {}, c.label, c.id === 'start' ? null : el('button', { onclick: () => resetCat(c) }, 'この項目を元に戻す'))); if (!st.S) return; st.pose = c.pose || null;
  if (st.side !== 'both' && !c.whole) p.append(el('p', { class: 'note' }, (st.side === 'L' ? '画面左' : '画面右') + 'だけを変えています。'));
  let pads = null; for (const i of c.items) { if (!vis(i)) continue; if (i.t !== 'pad') pads = null; if (i.t === 'pad') { if (!pads) p.append(pads = el('div', { class: 'pads' })); pads.append(pad(i)); } else p.append(MAKE[i.t](i)); }
  p.append(el('p', { class: 'note', id: 'warn' }, (st.warn || []).join(' '))); p.scrollTop = top; buttons(); paint(); thumbs();
}
function resetCat(c) { const o = DEF(), g = new Set(); for (const i of c.items) { if (i.g) { if (i.k) g.add(i.g + '.' + i.k); (i.keys || []).forEach(k => g.add(i.g + '.' + k)); } for (const a of ['x', 'y']) if (i.t === 'pad') g.add(i[a][0] + '.' + i[a][1]); (i.opts || []).forEach(q => { for (const G in q.set) for (const k in q.set[G]) g.add(G + '.' + k); }); if (i.t === 'highlights') g.add('hl.'); if (i.id === 'cloth') g.add('color.cloth'); }
  const was = EM.clone(st.design); for (const s of sides()) { for (const q of g) { const [a, k] = q.split('.'); if (a === 'hl') st.design[s].hl = []; else if (k && k !== 'guard') (WHOLE[a] ? st.design : st.design[s])[a][k] = o[a][k]; } const z = EM.clone(eyesOf(st.design[s])); z.iris.guard = false; if (same(z, eyesOf(ORIG[s]))) st.design[s].iris.guard = false; } push(was); renderNow(); panel(); toast(c.label + 'を元に戻しました'); }
const MAKE = {
  head: i => el('h3', {}, i.label), note: i => el('p', { class: 'note' }, i.label),
  slider: i => { const v = () => cur()[i.g][i.k], z = DEF()[i.g][i.k], n = el('input', { type: 'number', min: i.min, max: i.max, step: i.step || 1, 'aria-label': i.label + 'の数' }), r = el('input', { type: 'range', min: i.min, max: i.max, step: i.step || 1, 'aria-label': i.label }); n.value = r.value = v();
    const set = (x, c) => { x = EM.clamp(+x || 0, i.min, i.max); change(q => { q[i.g][i.k] = x; }, c); n.value = r.value = x; }; r.oninput = () => { begin(); set(r.value); }; r.onchange = () => { end(); refresh(i); }; n.onchange = () => { set(n.value, true); refresh(i); };
    return el('div', { class: 'sl' }, el('div', { class: 't' }, el('button', { title: '押すと元の数に戻ります', onclick: () => { set(z, true); refresh(i); } }, i.label), n), r, el('div', { class: 'e' }, el('span', {}, i.lo), el('span', {}, i.hi))); },
  tiles: i => { const w = el('div', { class: 'tiles' }); i.opts.forEach(o => { const c = mk(128, 84), on = matches(o.set); const t = el('button', { class: 'tile' + (on ? ' on' : ''), 'aria-pressed': on, onclick: () => { change(q => { Object.assign(q, MK.patch(q, o.set)); }, true); panel(); } }, c, el('span', {}, o.label)); w.append(t); job(c, () => MK.patch(cur(), o.set), i.pose); }); return el('div', {}, el('div', { class: 'lbl' }, i.label), w); },
  color: i => { const v = cur()[i.g][i.k], set = c => { change(q => { q[i.g][i.k] = c; }, true); panel(); }, P = el('input', { type: 'color', 'aria-label': i.label + 'を自由に選ぶ' }); P.value = v || own(i.k, i.g); P.oninput = () => { begin(); change(q => { q[i.g][i.k] = P.value; }); }; P.onchange = () => { end(); panel(); };
    return el('div', {}, el('div', { class: 'lbl' }, i.label), el('div', { class: 'sw' }, i.sets.map(([n, c]) => el('button', { title: n, 'aria-label': n, class: (v || null) === c ? 'on' : null, style: `background:${c || own(i.k, i.g)}`, onclick: () => set(c) }))), el('div', { class: 'pick' }, el('label', {}, '自由に選ぶ', P))); },
  colorset: i => { const q = cur()[i.g], [a, b] = i.keys, set = (x, y) => { change(s => { s[i.g][a] = x; s[i.g][b] = y; }, true); panel(); }, C = st.S.bases[act()].cols, dA = q[a] || EM.toHex(C.top), dB = q[b] || EM.toHex(C.bot), pk = (k, val, n) => { const P = el('input', { type: 'color', 'aria-label': n + 'の色' }); P.value = val; P.oninput = () => { begin(); change(s => { s[i.g][a] = s[i.g][a] || dA; s[i.g][b] = s[i.g][b] || dB; s[i.g][k] = P.value; }); }; P.onchange = () => { end(); panel(); }; return el('label', {}, n + 'の色', P); };
    return el('div', {}, el('div', { class: 'lbl' }, i.label), el('div', { class: 'sw' }, i.sets.map(([n, x, y]) => el('button', { title: n, 'aria-label': n, class: q[a] === x && q[b] === y ? 'on' : null, style: `background:linear-gradient(${x || EM.toHex(C.top)} 25%,${y || EM.toHex(C.bot)} 80%)`, onclick: () => set(x, y) }))), el('div', { class: 'pick' }, pk(a, dA, i.names[0]), pk(b, dB, i.names[1]))); },
  toggle: i => { const c = el('input', { type: 'checkbox' }); c.checked = !!cur()[i.g][i.k]; c.onchange = () => { const o = EM.clone(st.design); if (WHOLE[i.g]) st.design[i.g][i.k] = c.checked; else for (const s of sides()) st.design[s][i.g][i.k] = c.checked; push(o); render(); }; return el('div', { class: 'lbl' }, el('label', { class: 'chk' }, c, i.label)); },
  highlights: i => { const w = el('div', {}), L = cur().hl, n = Math.min(st.hl, L.length - 1), h = L[n];
    w.append(el('div', { class: 'lbl' }, '光を足す'), el('div', { class: 'tiles' }, i.shapes.map(([k, l]) => { const c = mk(128, 84), t = el('button', { class: 'tile', disabled: L.length >= 5, onclick: () => { change(q => { const a = q.hl.length; q.hl.push(MK.highlight(k, [-34, 36, 30, -40, 0][a], [40, -40, 30, -30, 0][a], [30, 16, 20, 12, 14][a])); }, true); st.hl = cur().hl.length - 1; panel(); } }, c, el('span', {}, l)); job(c, () => { const q = EM.clone(cur()); q.hl = [MK.highlight(k, 0, 0, 62)]; q.iris.keepHl = false; return q; }); return t; })));
    if (!L.length) { w.append(el('p', { class: 'note' }, '光は5つまで足せます。足した光は、顔の上でドラッグしても動かせます。')); return w; }
    w.append(el('div', { class: 'lbl' }, '足した光'), el('div', { class: 'hls' }, L.map((q, k) => el('button', { class: k === n ? 'on' : null, onclick: () => { st.hl = k; panel(); } }, `${k + 1} ${(i.shapes.find(z => z[0] === q.shape) || [0, '光'])[1]}`))));
    const num = (k, label, a, b, lo, hi) => { const r = el('input', { type: 'range', min: a, max: b, 'aria-label': label }), v = el('span', {}, String(h[k])); r.value = h[k]; r.oninput = () => { begin(); change(q => { q.hl[n][k] = +r.value; }); v.textContent = r.value; }; r.onchange = end; return el('div', { class: 'sl' }, el('div', { class: 't' }, label, v), r, el('div', { class: 'e' }, el('span', {}, lo), el('span', {}, hi))); };
    const col = el('input', { type: 'color', 'aria-label': '光の色' }); col.value = h.color; col.oninput = () => { begin(); change(q => { q.hl[n].color = col.value; }); }; col.onchange = end;
    w.append(el('div', { class: 'pads' }, padBox('位置', [-95, 95, '右'], [-95, 95, '上'], () => [cur().hl[n].x, cur().hl[n].y], (a, b) => change(q => { q.hl[n].x = a; q.hl[n].y = b; }), [0, 0])), num('size', '大きさ', 4, 80, '小さい', '大きい'), num('alpha', '濃さ', 10, 100, '薄い', '濃い'), el('div', { class: 'pick' }, el('label', {}, '光の色', col)), el('div', { class: 'row' }, el('button', { onclick: () => { change(q => { q.hl.splice(n, 1); }, true); st.hl = Math.max(0, n - 1); panel(); } }, 'この光を消す')));
    const m = el('input', { type: 'checkbox' }); m.checked = st.design.hlMirror; m.onchange = () => { const o = EM.clone(st.design); st.design.hlMirror = m.checked; push(o); render(); }; w.append(el('label', { class: 'chk' }, m, '左右の目で光の位置を反対にする')); return w; },
  wheel: i => { const g = st.D.groups.find(q => q.id === i.group); if (!g) return el('p', { class: 'note' }, 'このキャラの絵からは、' + i.label + 'を見分けられませんでした。'); return dyer(i.label, g.hex, () => cur()[i.g][i.k], v => q => { q[i.g][i.k] = v; }, i.sets); },
  custom: i => CUSTOM[i.id](i),
};
// ---- 色を選ぶ部品: 色相の輪と、中の四角(右ほどあざやか・上ほど明るい)、色の見本
const hsv = c => { const [r, g, b] = c, M = Math.max(r, g, b), d = M - Math.min(r, g, b); let h = 0; if (d) h = M === r ? ((g - b) / d + 6) % 6 : M === g ? (b - r) / d + 2 : (r - g) / d + 4; return [h / 6, M ? d / M : 0, M]; }, unhsv = (h, s, v) => [5, 3, 1].map(n => { const k = (n + h * 6) % 6; return v - v * s * Math.max(0, Math.min(k, 4 - k, 1)); });
function dyer(label, from, get, set, sets) {
  const N = 232, R = N / 2, r1 = R - 3, r0 = r1 - 24, q = (r0 - 7) / Math.SQRT2, c = mk(N, N), x = c.getContext('2d'); let [h, s, v] = hsv(EM.hex(get() || from)), hot = null; c.tabIndex = 0; c.setAttribute('role', 'application'); c.setAttribute('aria-label', label + '。左右の矢印で色合い、上下の矢印で明るさ、Shift と左右であざやかさ');
  const show = () => { const d = x.createImageData(N, N); for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) { const X = i + .5 - R, Y = j + .5 - R, D = Math.hypot(X, Y), p = (j * N + i) * 4; let k = null, a = 1; if (D > r0 - 1 && D < r1 + 1) { k = unhsv((Math.atan2(X, -Y) / (2 * Math.PI) + 1) % 1, .85, .95); a = Math.min(1, D - r0 + 1, r1 + 1 - D); } else if (Math.abs(X) <= q && Math.abs(Y) <= q) k = unhsv(h, (X + q) / (2 * q), 1 - (Y + q) / (2 * q)); if (!k) continue; for (let t = 0; t < 3; t++) d.data[p + t] = k[t] * 255; d.data[p + 3] = a * 255; } x.putImageData(d, 0, 0);
    const dot = (X, Y, f) => { x.beginPath(); x.arc(X, Y, 8, 0, 7); x.fillStyle = f; x.fill(); x.lineWidth = 3; x.strokeStyle = '#fff'; x.stroke(); x.lineWidth = 1; x.strokeStyle = '#23211f'; x.stroke(); }, t = h * 2 * Math.PI, m = (r0 + r1) / 2; dot(R + Math.sin(t) * m, R - Math.cos(t) * m, EM.toHex(unhsv(h, .85, .95))); dot(R - q + s * 2 * q, R - q + (1 - v) * 2 * q, EM.toHex(unhsv(h, s, v))); };
  const P = el('input', { type: 'color', 'aria-label': label + 'を自由に選ぶ' }); P.value = get() || from; const go = () => { const k = EM.toHex(unhsv(h, s, v)); P.value = k; change(set(k)); show(); }, done = () => { end(); panel(); };
  const mv = e => { const b = c.getBoundingClientRect(), X = (e.clientX - b.left) * N / (b.width || N) - R, Y = (e.clientY - b.top) * N / (b.height || N) - R; if (!hot) hot = Math.hypot(X, Y) > r0 - 4 ? 'h' : 's'; if (hot === 'h') h = (Math.atan2(X, -Y) / (2 * Math.PI) + 1) % 1; else { s = EM.clamp((X + q) / (2 * q), 0, 1); v = EM.clamp(1 - (Y + q) / (2 * q), 0, 1); } go(); };
  c.onpointerdown = e => { hot = null; begin(); if (c.setPointerCapture) try { c.setPointerCapture(e.pointerId); } catch (z) { /* そのまま動かせる */ } mv(e); c.onpointermove = mv; }; c.onpointerup = c.onpointercancel = () => { if (!c.onpointermove) return; c.onpointermove = null; done(); };
  c.onkeydown = e => { const k = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: 2, ArrowDown: -2 }[e.key]; if (!k) return; e.preventDefault(); begin(); if (Math.abs(k) === 2) v = EM.clamp(v + k * .015, 0, 1); else if (e.shiftKey) s = EM.clamp(s + k * .03, 0, 1); else h = (h + k / 72 + 1) % 1; go(); end(); };
  P.oninput = () => { begin(); [h, s, v] = hsv(EM.hex(P.value)); change(set(P.value)); show(); }; P.onchange = done; show();
  const w = v => () => { change(set(v), true); panel(); }, on = get() || null; return el('div', {}, el('div', { class: 'wheel' }, c, el('div', { class: 'pick' }, el('label', {}, '数字や別の道具で選ぶ', P))), el('div', { class: 'sw' }, el('button', { title: 'もとの色', 'aria-label': 'もとの色', class: on ? null : 'on', style: `background:${from}`, onclick: w(null) }, el('small', {}, '元')), sets.map(([n, k]) => el('button', { title: n, 'aria-label': n, class: on === k ? 'on' : null, style: `background:${k}`, onclick: w(k) }))));
}
const own = (k, g) => { const S = st.S, M = S.mouth, c = S.bases[act()].cols, H = v => EM.toHex(EM.rgb(v)); if (g === 'brow') return S.brows[act()] ? H(S.brows[act()].tone.main) : '#5a4038'; if (g === 'mouth') return !M ? '#5a4038' : k === 'lipColor' ? EM.toHex(EM.lipColor(M)) : k === 'inColor' ? (M.red ? H(M.red.main) : '#c84848') : EM.toHex(M.line); return EM.toHex(k === 'pupilColor' ? c.pupil : k === 'rimColor' ? c.rim : k === 'color' ? c.line : c.white); };
const matches = set => { const q = cur(); for (const g in set) for (const k of g === 'mouth' || g === 'brow' ? Object.keys(set[g]) : ['type', 'tpl', 'pattern', 'pupil', 'wing', 'thick', 'tufts']) if (k in set[g] && q[g][k] !== set[g][k]) return false; return true; };
function refresh(i) { if (['tufts', 'upper', 'lower'].includes(i.k)) panel(); else thumbs(); }
const pad = i => padBox(i.label, i.x.slice(2), i.y.slice(2), () => [cur()[i.x[0]][i.x[1]], cur()[i.y[0]][i.y[1]]], (a, b) => change(q => { q[i.x[0]][i.x[1]] = a; q[i.y[0]][i.y[1]] = b; }), [DEF()[i.x[0]][i.x[1]], DEF()[i.y[0]][i.y[1]]]);
function padBox(label, X, Y, get, set, zero) {            // 1つのます目で2つの数を一緒に動かす。元の数がます目のまん中
  const f = (v, [a, b], z) => v <= z ? .5 * (v - a) / ((z - a) || 1) : .5 + .5 * (v - z) / ((b - z) || 1), g = (t, [a, b], z) => Math.round(t <= .5 ? a + (z - a) * t * 2 : z + (b - z) * (t - .5) * 2), dot = el('i'), b = el('div', { class: 'pad', tabindex: 0, role: 'application', 'aria-label': `${label}。矢印キーで動かせます` }, dot, el('u', { class: 'a' }, X[2] + ' →'), el('u', { class: 'b' }, '↑ ' + Y[2]));
  const mid = [zero[0] <= X[0] ? (X[0] + X[1]) / 2 : zero[0], zero[1] <= Y[0] ? (Y[0] + Y[1]) / 2 : zero[1]], show = () => { const [x, y] = get(); dot.style.left = f(x, X, mid[0]) * 100 + '%'; dot.style.top = (1 - f(y, Y, mid[1])) * 100 + '%'; }; show();
  const mv = e => { const r = b.getBoundingClientRect(); let x = EM.clamp((e.clientX - r.left) / (r.width || 1), 0, 1), y = EM.clamp(1 - (e.clientY - r.top) / (r.height || 1), 0, 1); if (Math.abs(x - .5) < .03) x = .5; if (Math.abs(y - .5) < .03) y = .5; set(g(x, X, mid[0]), g(y, Y, mid[1])); show(); }; let on = false;
  b.onpointerdown = e => { on = true; begin(); if (b.setPointerCapture) try { b.setPointerCapture(e.pointerId); } catch (x) { /* そのまま動かせる */ } mv(e); }; b.onpointermove = e => { if (on) mv(e); }; b.onpointerup = b.onpointercancel = () => { on = false; end(); thumbs(); };
  b.onkeydown = e => { const d = { ArrowLeft: [-2, 0], ArrowRight: [2, 0], ArrowUp: [0, 2], ArrowDown: [0, -2] }[e.key]; if (!d) return; e.preventDefault(); begin(); const [x, y] = get(); set(EM.clamp(x + d[0], X[0], X[1]), EM.clamp(y + d[1], Y[0], Y[1])); show(); end(); };
  return el('div', { class: 'padw' }, el('div', { class: 't' }, label, el('button', { onclick: () => { begin(); set(zero[0], zero[1]); show(); end(); } }, '元に戻す')), b);
}
// ---- 型の見本。今のキャラの目で小さく描く(ひまな時に1つずつ)
const job = (c, f, pose) => st.jobs.push({ c, f, pose }); let tq = 0;
function thumbs() { const id = ++tq, list = (st.jobs || []).slice(); const step = () => { if (id !== tq || !st.S) return; const j = list.shift(); if (!j) return; try { thumb(j); } catch (e) { console.error(e); } setTimeout(step, 0); }; setTimeout(step, 30); }
function thumb({ c, f, pose }) {
  const kind = (cat() || {}).thumb, S = st.S, X = c.getContext('2d'), skin = EM.skinLink(st.D.groups, st.design.color), bg = skin ? st.design.color.skin : EM.toHex(S.bases.L.cols.skin);
  if (kind === 'mouth') { if (!S.mouth) return; const M = S.mouth, k = M.info[shape()] ? shape() : 'closed', m = EM.renderMouth(M, f().mouth, k, skin), z = c.width / (2.5 * M.U); X.fillStyle = bg; X.fillRect(0, 0, c.width, c.height); X.imageSmoothingQuality = 'high'; X.drawImage(toCanvas(m.im), (m.x - M.x - M.cx) * z + c.width / 2, (m.y - M.y - M.cy) * z + c.height * .42, m.w * z, m.h * z); return; }
  if (kind === 'brow') { const s = act(), B = S.brows[s]; if (!B) return; const b = EM.renderBrow(B, f().brow, EM.browLink(st.D.groups, st.design.color)), e = st.pair[s], z = c.width / (1.75 * B.U), x0 = B.x + (B.inner + B.outer) / 2 - .875 * B.U, y0 = B.y + B.mid - .5 * B.U; X.fillStyle = bg; X.fillRect(0, 0, c.width, c.height); X.imageSmoothingQuality = 'high'; X.drawImage(toCanvas(FACE.draw(e, still(s), 2)), (e.x - x0) * z, (e.y - y0) * z, e.w * z, e.h * z); X.drawImage(toCanvas(b.im), (b.x - x0) * z, (b.y - y0) * z, b.w * z, b.h * z); return; }
  const s = act(), B = st.S.bases[s], q = Object.assign(EM.side(), f()), d = EM.clone(st.design); d[s] = q; const e = FIT.center(d[s].close.type === 'set' ? EM.renderPair(st.S.bases, d)[s] : EM.renderSide(B, q, { hlMirror: d.hlMirror })), U = B.U, x = c.getContext('2d'), z = c.width / (2 * U), ox = (B.xa + B.xb) / 2 - U, oy = (B.up[(B.xa + B.xb) >> 1] + B.lo[(B.xa + B.xb) >> 1]) / 2 - c.height / z / 2, k = EM.clamp(Math.ceil(z), 1, 2), v = pose ? FACE.sideState(FACE.EXPR.find(w => w[0] === pose)[1], s, 0) : still(s);
  x.fillStyle = EM.toHex(B.cols.skin); x.fillRect(0, 0, c.width, c.height); x.imageSmoothingQuality = 'high'; x.drawImage(toCanvas(FACE.draw(e, v, k)), -ox * z, -oy * z, e.w * z, e.h * z); }

// ---------------------------------------------------------------- はじめに(おまかせ・プリセット・マイ目)
const runAuto = tick => FIT.auto(st.S.bases, st.S.target, tick);
const CUSTOM = {
  auto: () => { const b = el('button', { class: 'main' }, 'おまかせで目を整える'), p = el('div', { class: 'prog', hidden: true }, el('i')); b.onclick = async () => { if (st.busy) return; st.busy = true; b.disabled = true; p.hidden = false; buttons(); const r0 = st.pair.rate; let lastT = 0;
      try { const d = await runAuto(async t => { if (Date.now() - lastT > 60) { p.firstChild.style.width = t * 100 + '%'; await new Promise(r => setTimeout(r, 0)); lastT = Date.now(); } }); st.busy = false; const nd = EM.clone(st.design); for (const s of ['L', 'R']) for (const g of EM.EYES) nd[s][g] = d[s][g]; replaceDesign(nd); const r1 = st.pair.rate = rates(st.pair); small(); toast(r1 == null ? '目を整えました' : `元絵との一致 ${(st.pair0.rate * 100).toFixed(1)}% → ${(r1 * 100).toFixed(1)}%`); } catch (e) { st.busy = false; toast('おまかせに失敗しました。' + e.message); panel(); } buttons(); };
    const lg = (st.D.auto || {}).log || {}, bad = []; for (const s in lg) for (const k in lg[s]) if (lg[s][k] !== '作った') bad.push(`${s === 'L' ? '画面左' : '画面右'}の${k}は元絵から作れないので、元の部品を使います。`);
    return el('div', { class: 'auto' }, b, p, el('p', { class: 'note' }, '白目・二重・閉じ目の線を元絵から作り、位置と大きさを元絵に合わせます。'), bad.length ? el('p', { class: 'note' }, bad.join('')) : null); },
  presets: () => { const w = el('div', { class: 'tiles' }), add = (label, f) => { const c = mk(128, 84); w.append(el('button', { class: 'tile', onclick: () => { const was = EM.clone(st.design), d = f(); for (const s of sides()) for (const g of EM.EYES) st.design[s][g] = EM.clone(d[s][g]); push(was); renderNow(); panel(); toast('「' + label + '」にしました'); } }, c, el('span', {}, label))); job(c, () => f()[act()]); }; add('もとの目', MK.original); for (const p of MK.presets) add(p.label, () => { const d = EM.design(); d.L = MK.fromPreset(p.id); d.R = EM.clone(d.L); return d; }); return w; },
  mine: () => { const L = store.get('mine', []), w = el('div', {}), t = el('div', { class: 'tiles' }); L.forEach((m, n) => { const c = mk(128, 84), d = EM.normalize(m.design); t.append(el('div', { class: 'tile' }, el('button', { style: 'border:0;padding:0;background:none;width:100%', onclick: () => { replaceDesign(EM.clone(d), '「' + m.name + '」にしました'); } }, c, el('span', {}, m.name)), el('button', { class: 'x', 'aria-label': m.name + 'を消す', onclick: () => { L.splice(n, 1); store.set('mine', L); panel(); } }, '×'))); job(c, () => d[act()]); });
    if (L.length) w.append(t); w.append(el('div', { class: 'row' }, el('button', { onclick: () => { const name = 'マイキャラ ' + (L.reduce((a, m) => Math.max(a, +(/\d+$/.exec(m.name) || [0])[0]), 0) + 1); L.push({ name, design: EM.clone(st.design) }); store.set('mine', L); panel(); toast(name + ' に残しました'); } }, '今の姿を残す'), el('button', { onclick: recipe }, 'レシピ'), fileButton())); w.append(el('p', { class: 'note' }, 'レシピは、つまみの値だけを文字にした物です。別のキャラに同じ目・眉・口・色を入れる時に使います。服の色は、同じ色の服がある時だけ移ります。')); return w; },
  cloth: () => { const G = st.D.groups.filter(g => g.id >= EM.GROUP.CLOTH); if (!G.length) return el('p', { class: 'note' }, 'このキャラの絵からは、服の色を見分けられませんでした。'); const n = Math.min(st.dye, G.length - 1), g = G[n], C = () => st.design.color.cloth;
    return el('div', {}, el('p', { class: 'note' }, '服と小物を、もとの色ごとに分けてあります。変えたい色を選んでください。'), el('div', { class: 'dyes' }, G.map((q, k) => el('button', { class: k === n ? 'on' : null, 'aria-pressed': k === n, onclick: () => { st.dye = k; panel(); } }, el('i', {}, el('b', { style: `background:${q.hex}` }), el('b', { style: `background:${C()[q.hex] || q.hex}` })), q.name + (G.filter(z => z.name === q.name).length > 1 ? G.filter((z, t) => z.name === q.name && t <= k).length : '') + 'の所'))),
      dyer('服の色', g.hex, () => C()[g.hex] || null, v => q => { q.color = EM.clone(q.color); if (v) q.color.cloth[g.hex] = v; else delete q.color.cloth[g.hex]; }, MK.clothes)); },
  irisToDraw: () => el('div', {}, el('p', { class: 'note' }, '瞳孔の形は、黒目を「描く」型にすると選べます。'), el('button', { onclick: () => { change(q => { q.iris.type = 'draw'; if (!q.hl.length) q.hl = [MK.highlight('circle', -34, 40, 28), MK.highlight('circle', 36, -42, 14, 85)]; }, true); panel(); } }, '黒目を描く型にする')),
};
function dialog(...c) { const d = $('#dlg'); d.replaceChildren(...c); if (d.showModal) { if (!d.open) d.showModal(); } else d.setAttribute('open', ''); return d; }
const closeDlg = () => { const d = $('#dlg'); if (d.close) d.close(); else d.removeAttribute('open'); };
function recipe() { const t = el('textarea', { 'aria-label': 'レシピ', spellcheck: 'false' }); t.value = 'LDCHARA1:' + btoa(JSON.stringify(slim(st.design))); dialog(el('h2', {}, 'レシピ'), el('p', {}, 'この文字を写すと、ほかのキャラでも同じ姿を作れます。別のレシピを貼って「使う」を押すと、その姿になります。'), t, el('div', { class: 'row' }, el('button', { class: 'main', onclick: () => { try { const d = readRecipe(t.value); closeDlg(); replaceDesign(d, 'レシピの姿にしました'); } catch (e) { toast('レシピとして読めませんでした'); } } }, '使う'), el('button', { onclick: () => { t.select(); if (navigator.clipboard) navigator.clipboard.writeText(t.value).then(() => toast('写しました'), () => document.execCommand('copy')); else document.execCommand('copy'); } }, '写す'), el('button', { onclick: closeDlg }, '閉じる'))); }
const slim = d => { const z = EM.side(), o = { v: 2, hlMirror: d.hlMirror }; for (const s of ['L', 'R']) { o[s] = {}; for (const g in z) { if (Array.isArray(z[g])) { if (d[s][g].length) o[s][g] = d[s][g]; continue; } for (const k in z[g]) if (d[s][g][k] !== z[g][k]) (o[s][g] = o[s][g] || {})[k] = d[s][g][k]; } } const y = DEF(); for (const g in WHOLE) for (const k in y[g]) if (!same(d[g][k], y[g][k])) (o[g] = o[g] || {})[k] = d[g][k]; return o; };
const readRecipe = t => { const m = /^\s*LD(?:EYE|CHARA)1:([A-Za-z0-9+/=\s]+)$/.exec(t); if (!m) throw new Error('形が違います'); const d = JSON.parse(atob(m[1].replace(/\s/g, ''))); if (!d.L || !d.R) throw new Error('形が違います'); return EM.normalize(d); };

// ---------------------------------------------------------------- 書き出し
// 変えた部位だけを入れる。何も変えていなければ、組み立ての結果は作る前と同じになる
function exportBody() {
  const d = st.design, p = make(d), D = st.D, r = v => Array.from(v, t => Math.round(t * 100) / 100), url = im => toCanvas(im).toDataURL('image/png'), body = { format: 'ld-eyemaker', v: 2, char: D.name, canvas: D.canvas, base: D.base, design: EM.clone(d), eyes: [], brows: [], mouth: null };
  if (!ownEyes(d) || EM.skinLink(D.groups, d.color)) body.eyes = ['L', 'R'].map(s => { const e = p[s], L = {}; for (const k in e.layers) if (e.layers[k] && EM.alphaBox(e.layers[k], .02)) L[k] = url(e.layers[k]); return { name: s, x: e.x, y: e.y, w: e.w, h: e.h, xa: e.xa, xb: e.xb, up: r(e.up), lo: r(e.lo), closed: e.closed ? r(e.closed) : null, layers: L }; });
  for (const s in p.brow) if (!p.brow[s].still) { const b = EM.trim([p.brow[s]], D.canvas); body.brows.push({ name: s, x: b.x, y: b.y, w: b.w, h: b.h, inner: p.brow[s].x + p.brow[s].inner - b.x, outer: p.brow[s].x + p.brow[s].outer - b.x, im: url(b.ims[0]) }); }
  if (st.S.mouth && (!EM.sameMouth(d.mouth) || EM.skinLink(D.groups, d.color))) { const K = Object.keys(st.S.mouth.info), m = EM.trim(K.map(k => p.mouth(k)), D.canvas); body.mouth = { x: m.x, y: m.y, w: m.w, h: m.h, layers: Object.fromEntries(K.map((k, i) => [k, url(m.ims[i])])) }; }
  return body;
}
const download = (name, blob) => { const u = URL.createObjectURL(blob), a = el('a', { href: u, download: name }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 4000); };
async function saveOut() {
  if (!st.S || st.busy) return; const body = exportBody(), P = (t) => el('p', {}, t), done = el('button', { onclick: closeDlg }, '閉じる');
  if (LOCAL) { const f = `キャラメイク_${st.char}.json`; download(f, new Blob([JSON.stringify(body)], { type: 'application/json' })); dialog(el('h2', {}, 'ファイルに保存しました'), P(`「${f}」がダウンロードに入りました。`), P('LD の画面(LD.bat)で「キャラメイク」を開き、「はじめに」の「ファイルを開く」で選んで、「書き出す」を押すと、組み立ての結果に入ります。'), el('div', { class: 'row' }, done)); return; }
  st.busy = true; buttons(); dialog(el('h2', {}, '書き出しています'), P('作った物を、組み立ての結果に入れています。数秒かかります。'));
  try { const r = await api('/api/eyemaker/' + encodeURIComponent(st.char), body); result(r); st.dirty = false; store.set('draft:' + st.char + ':' + st.D.base, null); st.D.design = Object.assign({}, body.design, { 使う: true }); } catch (e) { dialog(el('h2', {}, '書き出せませんでした'), P(e.message), el('div', { class: 'row' }, done)); } st.busy = false; buttons();
}
function result(r) { const n = encodeURIComponent(st.char);
  dialog(el('h2', {}, '書き出しました'), r.same ? null : el('p', {}, `絵全体の元絵との一致は ${pc(r.before)} → ${pc(r.after)} です。元絵と違う形や色にした時は下がります。`), (r.notes || []).map(t => el('p', {}, t)), el('img', { alt: '左が元絵、まん中が今の組み立て', src: `/file/${n}/out/${encodeURIComponent('check_全体.png')}?${Date.now()}` }), el('p', { class: 'note' }, 'Unity に入れるには、元の画面で「Unity に入れる」を押します。'),
    el('div', { class: 'row' }, el('button', { onclick: restore }, '作る前に戻す'), el('button', { onclick: closeDlg }, '閉じる'))); }
const fileButton = () => { const f = el('input', { type: 'file', accept: '.json,application/json', hidden: true }); f.onchange = () => importFile(f.files[0]); return el('span', {}, f, el('button', { onclick: () => f.click() }, 'ファイルを開く')); };
const pc = v => v == null ? '不明' : (v * 100).toFixed(1) + '%';
async function restore() { try { await api('/api/eyemaker/' + encodeURIComponent(st.char) + '/restore', {}); closeDlg(); toast('組み立ての結果を、作る前に戻しました'); } catch (e) { toast(e.message); } }
async function importFile(f) { if (!f) return; try { const b = JSON.parse(await f.text()); if (b.format !== 'ld-eyemaker') throw new Error('キャラメイクの書き出しではありません'); if (b.char && b.char !== st.char) throw new Error(`これは ${b.char} の書き出しです。キャラを切り替えてから入れてください`); closeDlg(); replaceDesign(EM.normalize(b.design), 'ファイルを開きました。「書き出す」で入ります'); } catch (e) { toast(e.message); } }

// ---------------------------------------------------------------- はじめる
document.querySelectorAll('#link button').forEach(b => b.onclick = () => { st.side = b.dataset.v; panel(); buttons(); });
document.querySelectorAll('#view button').forEach(b => b.onclick = () => { st.view = b.dataset.v; buttons(); paint(); });
document.querySelectorAll('#hair button').forEach(b => b.onclick = () => { st.hair = +b.dataset.v; buttons(); paint(); });
document.querySelectorAll('#light button').forEach(b => b.onclick = () => { st.light = b.dataset.v; buttons(); paint(); });
// 左の列: 部位(目・眉・口・色)を選ぶと、その中の項目が開く
{ let part = null, box = $('#cats'); for (const c of MK.cats) { if (c.part && c.part !== part) { box = el('div', { class: 'sub', 'data-part': c.part }); $('#cats').append(el('button', { class: 'part', 'data-part': c.part, onclick: () => openCat(c.id) }, c.part), box); } part = c.part; box.append(el('button', { 'data-v': c.id, onclick: () => openCat(c.id) }, c.label, el('small', {}, c.sub))); } }
function openCat(id) { st.cat = id; const c = cat(); if (c.view && !(c.view === 'eyes' && st.view === 'one')) st.view = c.view; $('#panel').scrollTop = 0; panel(); buttons(); if (st.S && st.pair) { base1(); small(); } }
[['auto', '表情に合わせる'], ...EM.MOUTHS].forEach(([k, n]) => $('#mouths').append(el('button', { 'data-v': k, onclick: () => { st.mouth = k; buttons(); paint(); if (cat() && cat().thumb === 'mouth') { base1(); small(); thumbs(); } } }, n)));
FACE.EXPR.forEach(([n], i) => $('#expr').append(el('button', { onclick: () => { st.expr = i; st.pose = null; buttons(); paint(); } }, n)));
$('#undo').onclick = undo; $('#redo').onclick = redo; $('#save').onclick = saveOut; $('#save').oncontextmenu = null;
const cmp = $('#compare'), hold = v => () => { st.compare = v; paint(); }; cmp.onpointerdown = hold(true); cmp.onpointerup = cmp.onpointerleave = cmp.onpointercancel = hold(false); cmp.onkeydown = e => { if ((e.key === ' ' || e.key === 'Enter') && !st.compare) hold(true)(); }; cmp.onkeyup = hold(false);
$('#blink').checked = st.blink; $('#blink').onchange = e => { st.blink = e.target.checked; wake(); }; $('#talk').onchange = e => { st.talk = e.target.checked; st.tt = 0; wake(); }; $('#follow').onchange = e => { st.follow = e.target.checked; if (!st.follow) st.gx = st.gy = 0; wake(); }; $('#lid').oninput = e => { st.lid = +e.target.value; paint(); };
document.addEventListener('keydown', e => { if (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) && e.target.type !== 'range') return; const k = e.key.toLowerCase(); if ((e.ctrlKey || e.metaKey) && k === 'z') { e.preventDefault(); e.shiftKey ? redo() : undo(); } else if ((e.ctrlKey || e.metaKey) && k === 'y') { e.preventDefault(); redo(); } });
window.addEventListener('resize', () => paint()); $('#char').onchange = e => { if (!LOCAL) history.replaceState(null, '', '?c=' + encodeURIComponent(e.target.value)); openChar(e.target.value); };
Object.assign(window.EYEMAKER.api, { openChar, openCat, change, panel, renderNow, runAuto, exportBody, replaceDesign, undo, redo, readRecipe, slim, paint, after, buttons });
(async () => {
  if (LOCAL) { $('#home').hidden = true; $('#save').textContent = '保存する'; }
  try {
    const L = LOCAL ? LOCAL.map(d => ({ name: d.name, display: d.display, built: true })) : (await api('/api/chars')).chars; $('#char').replaceChildren(...L.map(c => { const o = el('option', { value: c.name }, c.display + (c.built ? '' : '(未組み立て)')); return o; }));
    const w = new URLSearchParams(location.search).get('c'), f = L.find(c => c.name === w) || L.find(c => c.built) || L[0]; buttons(); if (!f) { message('キャラがまだありません。元の画面で作ってください。'); return; } $('#char').value = f.name; await openChar(f.name); wake();
  } catch (e) { message('画面を開けませんでした。' + e.message); }
  window.EYEMAKER.ready = true;
})();
})();
