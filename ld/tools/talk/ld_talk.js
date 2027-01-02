// AITuber OnAir(https://github.com/shinshin86/aituber-onair)や、ブラウザ・Node の会話プログラムから、LD のキャラに話してもらう部品。追加で入れる物は無い。
//
//   AITuber OnAir では、このファイルをアプリの src に置いて:
//     import { AITuberOnAirCore, AITuberOnAirCoreEvent } from '@aituber-onair/core';
//     import { LDTalk } from './ld_talk.js';
//     const ld = new LDTalk();
//     const core = new AITuberOnAirCore({ ...今までの設定, voiceOptions: { ...今までの設定, onPlay: ld.onPlay } });   // 声は LD が鳴らす
//     ld.connect(core, AITuberOnAirCoreEvent);                                                                       // 考え中と、感情・字幕
//   声は今までどおり自分のアプリで鳴らし、口だけ LD を動かす時は、onPlay: ld.beside(今までの onPlay)
//   アプリを http://localhost で開いている時だけつながる(LD が、ほかのサイトからの呼び出しを断るため)。
export class LDTalk {
  constructor({ url = 'http://127.0.0.1:50120' } = {}) {
    this.url = url.replace(/\/$/, '');
    this.error = '';
    this.next = { text: '', emotion: '' };
    this.onPlay = this.onPlay.bind(this);
  }

  async send(cmd, values = {}) {
    try {
      const r = await (await fetch(this.url + '/talk', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...values, cmd }) })).json();
      if (!r.ok) this.error = r.error;
      return r;
    } catch (e) {
      this.error = `LD につながりません(${e.message})。Unity で再生していますか。`;
      return { ok: false, error: this.error };
    }
  }

  async state() {
    try { return await (await fetch(this.url + '/state')).json(); } catch { return null; }
  }

  /** 文を1つ話す。audio: 声の中身(ArrayBuffer)。無ければ字幕と表情だけ */
  async say(text, audio, more = {}) { return this.send('say', { text, voice: audio ? base64(await toWav(audio)) : '', ...more }); }
  think(on = true) { return this.send('state', { state: on ? 'thinking' : 'idle' }); }
  gaze(where, seconds = 2) { return this.send('gaze', { gaze: where, seconds }); }
  gesture(name) { return this.send('gesture', { gesture: name }); }
  stop() { return this.send('stop'); }

  /** 話し終わるまで待つ */
  async wait(limit = 120) {
    for (let t = 0; t < limit; t += 0.05) {
      await sleep(t ? 50 : 150);
      const s = await this.state();
      if (!s || (s.state !== 'speaking' && s.waiting === 0)) return;
    }
  }

  // ---------------------------------------------------------------- AITuber OnAir につなぐ
  connect(core, events) {
    core.on(events.PROCESSING_START, () => this.think());
    core.on(events.ERROR, () => this.think(false));
    core.on(events.SPEECH_START, (data) => {
      const s = data?.screenplay ?? data ?? {};
      this.next = { text: s.text ?? '', emotion: s.emotion ?? '' };
    });
    return this;
  }

  /** voiceOptions.onPlay に渡す。LD が声を鳴らし、話し終わるまで待つ */
  async onPlay(audio) {
    const { text, emotion } = this.take();
    const r = await this.say(text, audio, { emotion });
    if (!r.ok) throw new Error(this.error);
    await this.wait();
  }

  /** 声は play(今までの鳴らし方)に任せ、LD は口・表情・字幕だけ動かす */
  beside(play) {
    return async (audio, options) => {
      const { text, emotion } = this.take();
      const wav = decode(await toWav(audio.slice(0)));
      this.send('say', { text, emotion, mouth: mouthOf(wav.samples, wav.rate), fps: 50 });
      await play(audio, options);
    };
  }

  take() { const n = this.next; this.next = { text: '', emotion: '' }; return n; }
}

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

function base64(buffer) {
  const b = new Uint8Array(buffer);
  let s = '';
  for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768));
  return btoa(s);
}

const tag = (v, at) => String.fromCharCode(...new Uint8Array(v.buffer, v.byteOffset + at, 4));

/** WAV はそのまま。mp3 などは、ブラウザで読んで WAV にする */
async function toWav(audio) {
  const v = new DataView(audio);
  if (v.byteLength > 44 && tag(v, 0) === 'RIFF') return audio;
  const Context = globalThis.AudioContext ?? globalThis.webkitAudioContext;
  if (!Context) throw new Error('WAV ではない声は、ブラウザの中でだけ使えます。音声合成の形式を WAV にしてください。');
  const context = new Context();
  try {
    const a = await context.decodeAudioData(audio.slice(0));
    const out = new DataView(new ArrayBuffer(44 + a.length * 2));
    const put = (at, s) => [...s].forEach((c, i) => out.setUint8(at + i, c.charCodeAt(0)));
    put(0, 'RIFF'); out.setUint32(4, 36 + a.length * 2, true); put(8, 'WAVEfmt '); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
    out.setUint32(24, a.sampleRate, true); out.setUint32(28, a.sampleRate * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true); put(36, 'data'); out.setUint32(40, a.length * 2, true);
    const all = Array.from({ length: a.numberOfChannels }, (_, c) => a.getChannelData(c));
    for (let i = 0; i < a.length; i++) out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, all.reduce((t, c) => t + c[i], 0) / all.length)) * 32767, true);
    return out.buffer;
  } finally { context.close(); }
}

/** 16ビットの WAV を読む */
function decode(wav) {
  const v = new DataView(wav);
  let rate = 24000, channels = 1, bits = 16;
  for (let at = 12; at + 8 <= v.byteLength; ) {
    const name = tag(v, at), size = v.getUint32(at + 4, true), body = at + 8;
    if (name === 'fmt ') { channels = v.getUint16(body + 2, true); rate = v.getUint32(body + 4, true); bits = v.getUint16(body + 14, true); }
    if (name === 'data') {
      if (bits !== 16) throw new Error('16ビットの WAV にしてください。');
      const n = Math.floor(Math.min(size, v.byteLength - body) / 2 / channels), samples = new Float32Array(n);
      for (let i = 0; i < n; i++) { let t = 0; for (let c = 0; c < channels; c++) t += v.getInt16(body + (i * channels + c) * 2, true); samples[i] = t / channels / 32768; }
      return { samples, rate };
    }
    at = body + size + (size & 1);
  }
  throw new Error('WAV に音が入っていません。');
}

/** 声の大きさから、1音ごとに開いて閉じる口の開きを作る(1秒50個)。計算は AITuber OnAir の mouth.ts(MIT、(c) 2025 Yuki Shindo)から。LD の中の LDTalkVoice.cs と同じ */
export function mouthOf(samples, rate) {
  const hop = 0.01, e = [];
  for (let i = 0; i < (samples.length / rate) / hop; i++) {
    const a = Math.max(0, Math.round((i * hop - 0.005) * rate)), b = Math.min(samples.length, Math.round((i * hop + 0.015) * rate));
    let t = 0; for (let k = a; k < b; k++) t += samples[k] * samples[k];
    e.push(b > a ? Math.sqrt(t / (b - a)) : 0);
  }
  const peak = e.reduce((m, x) => Math.max(m, x), 0);
  if (peak <= 1e-5) return e.filter((_, i) => i % 2 === 0).map(() => 0);
  const voiced = e.filter((x) => x > peak * 0.08).sort((a, b) => a - b);
  const top = Math.max(voiced[Math.floor(0.9 * (voiced.length - 1))], peak * 0.2), floor = top * 0.08;
  const open = e.map((x, i) => {
    const near = e.slice(Math.max(0, i - 7), i + 8), lo = Math.min(...near), hi = Math.max(...near);
    const level = Math.min(1, Math.max(0, (hi - floor) / (top - floor)));
    return level * Math.sqrt(hi - lo <= 1e-9 || hi - lo < hi * 0.3 ? 1 : Math.max(0, (x - lo) / (hi - lo)));
  });
  return open.filter((_, i) => i % 2 === 0).map((x) => Math.round(x * 1000) / 1000);
}
