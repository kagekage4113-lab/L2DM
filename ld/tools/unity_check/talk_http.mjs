// talk_check.sh 用: 本物の通信で、Python の見本・AITuber OnAir 用の部品(ld_talk.js)・断る相手を確かめる。
//   AITuber OnAir そのものは動かしていない。同じ呼び方(VoiceEngineAdapter.ts の onPlay、AITuberOnAirCore.ts の出来事)をする小さな代わりを使う。
// 使い方: node talk_http.mjs <serve の記録> <WAV>
import { readFileSync, copyFileSync, mkdtempSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { networkInterfaces, tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import http from 'node:http';
const here = dirname(fileURLToPath(import.meta.url)), log = process.argv[2], wavFile = process.argv[3], tmp = mkdtempSync(join(tmpdir(), 'ldtalk-'));
copyFileSync(join(here, '../talk/ld_talk.js'), join(tmp, 'ld_talk.mjs')); const { LDTalk, mouthOf } = await import(join(tmp, 'ld_talk.mjs'));
let bad = 0; const ok = (what, good, more = '') => { console.log(`   ${what}${more ? ': ' + more : ''}  ${good ? '合格' : '不合格'}`); if (!good) bad++; }; const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let url = ''; for (let i = 0; i < 100 && !url; i++) { url = /^address (.*)\/talk/m.exec(readFileSync(log, 'utf8'))?.[1] ?? ''; await sleep(100); } const port = +url.split(':')[2];
const lines = () => readFileSync(log, 'utf8').split('\n').filter((l) => l.includes(' now ')); const since = (n) => lines().slice(n); const get = (l, k) => new RegExp(` ${k}=(\\S*)`).exec(l)?.[1];
const ask = (o) => new Promise((done) => { const q = http.request({ host: '127.0.0.1', port, path: '/talk', method: 'POST', ...o }, (r) => { let b = ''; r.on('data', (x) => (b += x)); r.on('end', () => done({ code: r.statusCode, body: b, head: r.headers })); }); q.on('error', () => done({ code: 0, body: '', head: {} })); q.end(o.body ?? ''); });
const json = { 'Content-Type': 'application/json' }, body = '{"cmd":"gesture","gesture":"nod"}';

// 断る相手
let r = await ask({ method: 'OPTIONS', headers: { Origin: 'http://localhost:5173', 'Access-Control-Request-Method': 'POST', 'Access-Control-Request-Headers': 'content-type' } }); ok('localhost のアプリからの、始める前の確かめ', r.code === 204 && r.head['access-control-allow-origin'] === 'http://localhost:5173' && /content-type/i.test(r.head['access-control-allow-headers'] ?? ''), `${r.code}`);
r = await ask({ body, headers: { ...json, Origin: 'http://localhost:5173' } }); ok('localhost のアプリから', r.code === 200 && r.head['access-control-allow-origin'] === 'http://localhost:5173');
const no = []; for (const origin of ['https://example.com', 'http://localhost.example.com', 'http://127.0.0.1.example.com:5173', 'null', 'https://localhost@example.com']) no.push((await ask({ body, headers: { ...json, Origin: origin } })).code); ok('ほかのサイトからは断る', no.every((c) => c === 403), no.join(' ')); r = await ask({ body, headers: { ...json, Host: 'example.com:' + port } }); ok('名前をすり替えた呼び出しは断る', r.code !== 200, `${r.code}`);
const lan = Object.values(networkInterfaces()).flat().find((a) => a.family === 'IPv4' && !a.internal)?.address; if (lan) { r = await ask({ host: lan, body, headers: json }); ok('ほかのパソコンからは届かない', r.code === 0); }

// Python の見本
const py = join(tmp, 'ld_talk.py'); writeFileSync(py, readFileSync(join(here, '../talk/ld_talk.py'), 'utf8').replaceAll('http://127.0.0.1:50120', url)); let n = lines().length; execFileSync('python3', [py, wavFile, '[happy] Pythonから、あはは']); let s = since(n); ok('Python の見本: 声で口が開き、表情が変わる', s.some((l) => l.includes('speaking') && +get(l, 'gap') > 3) && s.some((l) => get(l, 'face') === 'Joy'), `口 最大 ${Math.max(...s.map((l) => +get(l, 'gap')))}px`);

// AITuber OnAir と同じ呼び方
const E = { PROCESSING_START: 'processingStart', ERROR: 'error', SPEECH_START: 'speechStart' }, wav = readFileSync(wavFile), buf = () => wav.buffer.slice(wav.byteOffset, wav.byteOffset + wav.length);
class Core { on(k, f) { (this[k] ??= []).push(f); } emit(k, d) { for (const f of this[k] ?? []) f(d); } } const ld = new LDTalk({ url });
const seconds = (wav.length - 44) / wav.readUInt32LE(28); const run = async (play, wrap) => { const core = new Core(); ld.connect(core, E); const n = lines().length; core.emit(E.PROCESSING_START, {}); await sleep(900); const s = { text: 'それはいいですね', emotion: 'happy' }; core.emit(E.SPEECH_START, wrap ? { screenplay: s, rawText: '' } : s); const t = Date.now(); await play(buf(), {}); return [since(n), (Date.now() - t) / 1000]; };
let [a, t] = await run(ld.onPlay, false); ok('AITuber OnAir の形: 考え中 → 話す(LD が鳴らす)', a.some((l) => l.includes('now thinking')) && a.some((l) => l.includes('speaking') && get(l, 'mood') === 'happy' && l.includes('sub=それはいいですね')) && Math.abs(t - seconds) < .6, `声 ${seconds.toFixed(2)}秒、待った ${t.toFixed(2)}秒`);
await sleep(300); [a, t] = await run(ld.beside(() => sleep(seconds * 1000)), true); const g = a.filter((l) => l.includes('speaking')).map((l) => +get(l, 'gap')); ok('AITuber OnAir の形: 声は相手が鳴らし、口だけ動かす', g.length > 5 && Math.max(...g) > 3 && Math.min(...g.slice(2)) < 1.5, `口 ${Math.min(...g)}〜${Math.max(...g)}px`);
const quiet = mouthOf(new Float32Array(2400), 24000); ok('無音では開かない(ld_talk.js)', quiet.length === 5 && quiet.every((x) => x === 0)); const off = new LDTalk({ url: 'http://127.0.0.1:9' }); ok('LD が動いていない時は、理由を返す', !(await off.think()).ok && off.error.includes('つながりません'));
process.exit(bad ? 1 : 0);
