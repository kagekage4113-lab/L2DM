# -*- coding: utf-8 -*-
"""LD の操作画面(ブラウザ)。  python ld_ui.py  → http://127.0.0.1:8765 が開く。

やること: キャラを作る / 依頼文と緑背景の立ち絵をコピー / Gemini の画像を貼る(Ctrl+V・ドロップ) / その場で重ねて確認 /
         作る(ld.py build) / Unity に入れる(ld.py install)
自分のPCの中だけで動く(127.0.0.1)。外には何も送らない。
"""
import os, sys, json, base64, re, shutil, subprocess, threading, time, io, webbrowser, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                      # L2DM
CHARS = os.path.join(ROOT, 'chars')
SETTINGS = os.path.join(HERE, 'ui_settings.json')
PORT = 8765
sys.path.insert(0, HERE)
import ld_requests, ldfive, ldregions, ldsplit, ldfix
from pathlib import Path
import ldquality as quality

EXT = ('png', 'jpg', 'jpeg', 'webp')
NAME_OK = re.compile(r'^[A-Za-z0-9_\-]{1,40}$')
RID_OK = re.compile(r'^[A-Z][0-9]{1,2}$')
jobs = {}            # name -> {'running', 'log', 'ok', 'kind', 't'}
lock = threading.Lock()

def settings():
    try: return json.load(open(SETTINGS, encoding='utf-8'))
    except Exception: return {'unity_project': os.path.join(ROOT, 'unity_test')}

def cdir(name):
    if not NAME_OK.match(name or ''): raise ValueError('キャラ名は半角英数字と _ - だけにしてください')
    return os.path.join(CHARS, name)

def spec_of(name):
    return json.load(open(os.path.join(cdir(name), 'spec.json'), encoding='utf-8'))

def raw_files(name, rid):
    g = os.path.join(cdir(name), 'gemini')
    if not os.path.isdir(g): return []
    return [f for f in sorted(os.listdir(g)) if f.upper().startswith(rid.upper()) and f.lower().rsplit('.', 1)[-1] in EXT
            and not (len(f) > len(rid) and f[len(rid)].isdigit())]   # R1 と R10 を取り違えない

CHECK_LOCK = threading.Lock()
def checks_of(name):
    """届いた画像の点検の記録 {ファイル名: 点検の結果}(gemini/_点検.json)。画像が替わった物は捨てる"""
    g = os.path.join(cdir(name), 'gemini'); f = os.path.join(g, '_点検.json')
    try: d = json.load(open(f, encoding='utf-8'))
    except (OSError, ValueError): return {}
    return {k: v for k, v in d.items() if os.path.exists(os.path.join(g, k)) and abs(os.path.getmtime(os.path.join(g, k)) - v.get('時刻', 0)) < 1}

def check_images(name, want):
    """登録した画像を点検して記録する。点検だけが失敗しても、登録はそのまま使える"""
    import ldcheck
    with CHECK_LOCK:
        g = os.path.join(cdir(name), 'gemini')
        try: R = ldcheck.run(cdir(name), want)
        except (Exception, SystemExit) as e: return dict(判定='注意', 理由=[f'点検できませんでした({e})'])
        d = checks_of(name); last = None
        for r in R:
            r['時刻'] = os.path.getmtime(os.path.join(g, r['画像'])); d[r['画像']] = r
            if r['番号'] == want[0]: last = r
        with open(os.path.join(g, '_点検.json'), 'w', encoding='utf-8') as fp: json.dump(d, fp, ensure_ascii=False, indent=1)
        return last

def requests_info(name):
    spec = spec_of(name); out = []; seen = checks_of(name)
    for rid, title, purpose, body, check, *c in ld_requests.build(spec):
        common = c[0] if c else True
        text = (ld_requests.COMMON + "\n\n" if common else "") + body.strip()
        files = raw_files(name,rid)
        legacy = False
        if rid=='C2' and spec.get('five_images'):
            get=lambda r:[os.path.join(cdir(name),'gemini',f) for f in raw_files(name,r)]
            sheet=ldfive.active_sheet(spec,get)
            files=[os.path.basename(sheet)] if sheet else [os.path.basename(f) for f in ldfive.legacy(spec,get)]
            if files and not sheet:
                legacy=True
                purpose='旧素材が一式そろっています。新しいC2を登録すると、そちらを優先します。'
        if rid=='C3' and not files:
            files = ld_requests.legacy_cloth(spec, lambda x:raw_files(name,x))
            if files:
                legacy = True
                purpose = '以前の単品素材を使用中。再依頼は不要です。新しいC3を貼るとそちらを優先します。'
        if rid=='C1' and files:
            files = [fn for fn in files if not ld_requests.previous_body(spec, os.path.join(cdir(name),'gemini',fn))]
            if not files: purpose = '旧C1は衣装と一体のため保管中。新しいC1をここに貼ってください。' + purpose
        if rid=='C1' and len(files)>1 and spec.get('cloth_sheet'):
            purpose += ' 複数ある時は最新を使い、翼などが重複する時だけ前の画像も照合します。'
        out.append(dict(rid=rid, legacy=legacy, title=title, purpose=purpose, text=text, check=check, optional=ld_requests.optional_request(spec, rid), files=files, checked=next((seen[f] for f in reversed(files) if f in seen), None)))
    return spec, out

def run_py(args, script='ld.py'):
    p = subprocess.run([sys.executable, os.path.join(HERE, script)] + args, cwd=HERE, capture_output=True,
                       env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    return p.returncode == 0, (p.stdout + p.stderr).decode('utf-8', 'replace')

def start_job(name, kind, args):
    with lock:
        if jobs.get(name, {}).get('running'): return False
        jobs[name] = dict(running=True, log='', ok=None, kind=kind, t=time.time())
    def work():
        ok, log = run_py(args)
        # 目のキャラメイクで作った目は、ld.py build の中で入れ直す(ld.py の build の入口)
        with lock: jobs[name].update(running=False, ok=ok, log=log, sec=round(time.time() - jobs[name]['t'], 1))
    threading.Thread(target=work, daemon=True).start()
    return True

def quality_data(name):
    path = Path(cdir(name))/'out/quality.json'
    if not path.is_file(): return None
    try:
        result = quality.read(path)
        if 'error' in result: return result
        return quality.judge(result, quality.limits())
    except (OSError, ValueError, KeyError, TypeError):
        return dict(error='部位別の結果または判定基準を読み込めません。')

def quality_config():
    try:
        rules = quality.limits()
    except (OSError,ValueError,TypeError):
        rules = quality.DEFAULTS
    return dict(values=rules, defaults=quality.DEFAULTS, labels=quality.LABELS)

def save_limits(values):
    rules = quality.validate(values)
    with lock:
        if any(job['running'] for job in jobs.values()):
            raise ValueError('作成中のキャラがあります。完了後に保存してください。')
        quality.save(quality.LIMIT_FILE,rules)
        count, skipped = 0, []
        for folder in Path(CHARS).iterdir():
            if not NAME_OK.fullmatch(folder.name): continue
            out = folder/'out'
            if not (out/'quality.json').is_file(): continue
            try:
                data = quality.read(out/'quality.json')
                if 'error' in data:
                    skipped.append(folder.name)
                    continue
                quality.record(out,quality.judge(data,rules),(out/'report.md').read_text(encoding='utf8'))
                count += 1
            except (OSError,ValueError,TypeError,KeyError):
                skipped.append(folder.name)
        return dict(updated=count,skipped=skipped)

def decode_data_url(s):
    m = re.match(r'data:image/(png|jpeg|jpg|webp);base64,(.*)$', s, re.S)
    if not m: raise ValueError('画像(PNG/JPEG/WebP)ではありません')
    return ('jpg' if m.group(1) == 'jpeg' else m.group(1)), base64.b64decode(m.group(2))

# ---------------------------------------------------------------- 重ねて確認(1枚ずつ)
_ref_cache = {}
def sheet_state(d, kind):
    """画面に出す枠割りシートの状態: ひな形・依頼文・採用中・最近の候補"""
    P = ldsplit.paths(d, kind)
    ad = ldsplit.adopted(d, kind)
    cands = ldsplit.candidates(d, kind)[:8]
    slim = lambda r: r and {k: r.get(k) for k in ('id', 'version', '採用できる', 'blocks', 'problems', '採用した時刻', 'R00が違う', '素材のR08が優先')}
    return dict(made=os.path.exists(P['layout']),
                prompt=open(P['prompt'], encoding='utf-8').read() if os.path.exists(P['prompt']) else '',
                version=json.load(open(P['layout'], encoding='utf-8')).get('version') if os.path.exists(P['layout']) else None,
                adopted=slim(ad), candidates=[slim(r) for r in cands],
                face_split=bool(spec_of(os.path.basename(d)).get('face_split')) if kind == 'face' else None)


def preview_png(name, rid, fname):
    import numpy as np
    from PIL import Image
    import ldlib as L
    d = cdir(name)
    src = os.path.join(d, 'source', '立ち絵.png')
    if os.path.exists(src):
        key = (src, os.path.getmtime(src))
        if key not in _ref_cache: _ref_cache.clear(); _ref_cache[key] = L.load_rgba(src)
        ref = _ref_cache[key]; H, W = ref.shape[:2]
    strong = not spec_of(name).get('green_in_character', False)
    f = os.path.join(d, 'gemini', fname)
    if rid in ('R10', 'F01', 'H01', 'R00', 'M01') or (rid=='C2' and spec_of(name).get('five_images')) or not os.path.exists(src):      # シート・立ち絵そのものは、元絵と重ねない
        im = Image.open(f).convert('RGB'); W, H = im.size
        k = L.key(f, W, H, strong_despill=strong)
        bg = np.full((H, W, 3), .55, np.float32)
    else:
        k = L.key(f, W, H, strong_despill=strong)
        gray = ref[..., :3].mean(2, keepdims=True) * ref[..., 3:]
        bg = .92 - .35 * ref[..., 3:] + gray * .25            # 元絵をうすいグレーで下に敷く
        bg = np.repeat(bg, 3, 2) if bg.shape[2] == 1 else bg
    a = k[..., 3:]
    o = k[..., :3] * a + bg * (1 - a)
    im = Image.fromarray((np.clip(o, 0, 1) * 255).astype(np.uint8))
    if max(im.size) > 900: im.thumbnail((900, 900))
    b = io.BytesIO(); im.save(b, 'PNG'); return b.getvalue()

# ---------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, (dict, list)): body = json.dumps(body, ensure_ascii=False).encode('utf-8')
        elif isinstance(body, str): body = body.encode('utf-8')
        try:
            self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True  # 切替時にブラウザが画像の読込をキャンセルした
    def body(self):
        n = int(self.headers.get('Content-Length', 0)); return json.loads(self.rfile.read(n).decode('utf-8')) if n else {}
    def local_only(self):
        host = (self.headers.get('Host') or '').split(':')[0]
        return host in ('127.0.0.1', 'localhost')

    def do_GET(self):
        if not self.local_only(): return self.send(403, {'error': 'forbidden'})
        u = urllib.parse.urlparse(self.path); p = [urllib.parse.unquote(x) for x in u.path.split('/') if x]
        try:
            if not p:                                            # 元の画面。見出しに、キャラメイクへの道を足す
                h = open(os.path.join(HERE, 'ui', 'index.html'), encoding='utf-8').read()
                return self.send(200, h.replace('</header>', '<a class="btn" href="/eyemaker" style="margin-left:auto">キャラメイク</a></header>', 1), 'text/html; charset=utf-8')
            if p in (['eyemaker'], ['charamaker']):
                return self.send(200, open(os.path.join(HERE, 'ui', 'eyemaker.html'), 'rb').read(), 'text/html; charset=utf-8')
            if len(p) == 2 and p[0] == 'eyemaker' and p[1] in ('core.js', 'face.js', 'fit.js', 'designs.js', 'app.js', 'style.css'):
                return self.send(200, open(os.path.join(HERE, 'ui', 'eyemaker', p[1]), 'rb').read(), ('text/css' if p[1].endswith('.css') else 'text/javascript') + '; charset=utf-8')
            if len(p) == 3 and p[:2] == ['api', 'eyemaker']:     # キャラメイク: 今の目・眉・口と、色の印つきの絵
                import eyemaker
                if jobs.get(p[2], {}).get('running'): raise ValueError('組み立ての途中です。終わってから開いてください。')
                return self.send(200, eyemaker.data(cdir(p[2])))
            if p == ['api', 'carry']:
                import carry; return self.send(200, dict(chars=carry.chars(carry.SRC)))
            if p == ['api', 'chars']:
                os.makedirs(CHARS, exist_ok=True); L_ = []
                for n in sorted(os.listdir(CHARS)):
                    if os.path.exists(os.path.join(CHARS, n, 'spec.json')) and NAME_OK.match(n):
                        s, R = requests_info(n)
                        R = [r for r in R if not r['optional']]
                        result = quality_data(n)
                        L_.append(dict(name=n, review=len(result.get('warnings',[])) if result else 0, display=s.get('display', n), have=sum(1 for r in R if r['files']), need=len(R),
                                       built=os.path.exists(os.path.join(CHARS, n, 'out', 'report.md'))))
                return self.send(200, dict(chars=L_, settings=settings()))
            if len(p) == 3 and p[:2] == ['api', 'char']:
                s, R = requests_info(p[2]); d = cdir(p[2])
                rep = os.path.join(d, 'out', 'report.md')
                pending = s.get('separate_sway') and os.path.isfile(rep) and any(
                    os.path.getmtime(os.path.join(d,'gemini',fn)) > os.path.getmtime(rep)
                    for r in R for fn in r['files'])
                return self.send(200, dict(spec=s, requests=R, needsBuild=bool(pending), quality=quality_data(p[2]), qualityConfig=quality_config(), batch=ld_requests.batch_prompt(s, {r['rid'] for r in R if r['files']}), report=open(rep, encoding='utf-8').read() if os.path.exists(rep) else '',
                                           job=jobs.get(p[2]), checks=[f for f in ('check_全体.png', 'check_口.png', 'check_あご.png')
                                                                        if os.path.exists(os.path.join(d, 'out', f))]))
            if p == ['tune']:
                return self.send(200, open(os.path.join(HERE, 'ui', 'tune.html'), 'rb').read(), 'text/html; charset=utf-8')
            if len(p) == 3 and p[:2] == ['api', 'regions']:      # 範囲(無ければ R00 から推定して作る)
                d = cdir(p[2]); data = ldregions.current(d)
                sheets = {k: sheet_state(d, k) for k in ('face', 'hair', 'c2')}
                return self.send(200, dict(data=data, sheets=sheets, spec=spec_of(p[2])))
            if len(p) == 3 and p[:2] == ['api', 'layers']:       # 補正の画面: 補正をかける前の層と描く順、いまの補正
                d = cdir(p[2]); bd = os.path.join(d, 'out', '補正前'); ld_ = os.path.join(d, 'out', 'layers')
                oj = os.path.join(bd, 'order.json')
                fix = ldfix.load(d); L_ = []; note = ''
                if os.path.exists(oj): orders = json.load(open(oj, encoding='utf-8'))
                else:   # 古い出力(補正前の記録が無い): 補正が無ければ、書き出した層と描く順をそのまま使える
                    lj = os.path.join(d, 'out', 'unity', 'Layout', 'rough_layout.json')
                    items = json.load(open(lj, encoding='utf-8')).get('items', []) if os.path.exists(lj) else []
                    orders = {it.get('png') or it['name']: it.get('order', 0) / 10 for it in items}
                    if os.path.isdir(ld_):
                        for f in os.listdir(ld_):
                            if f.endswith('.png'): orders.setdefault(f[:-4], 50.0)
                    note = ('この出力は補正画面より前の組み立てです。描く順は書き出し時の値を使っています。' +
                            ('補正が保存されているので、正しく重ねて見るにはもう一度組み立ててください。' if fix['layers'] else '')) if orders else ''
                for n, o in sorted(orders.items(), key=lambda kv: kv[1]):
                    if n.startswith('mouth_') and n != 'mouth_closed': continue
                    for f in (os.path.join(bd, n + '.png'), os.path.join(ld_, n + '.png')):
                        if os.path.exists(f):
                            L_.append(dict(name=n, order=o, src='/file/' + urllib.parse.quote(p[2]) + '/' + urllib.parse.quote(os.path.relpath(f, d).replace(os.sep, '/')),
                                           fix=fix['layers'].get(n))); break
                return self.send(200, dict(layers=L_, fix=fix, built=bool(L_), note=note))
            if len(p) == 3 and p[:2] == ['api', 'job']:
                return self.send(200, jobs.get(p[2]) or {})
            if len(p) == 5 and p[:2] == ['api', 'preview']:
                if not RID_OK.match(p[3]) or os.path.basename(p[4]) != p[4]: raise ValueError('bad')
                return self.send(200, preview_png(p[2], p[3], p[4]), 'image/png')
            if len(p) >= 3 and p[0] == 'file':        # /file/<name>/<sub>/<file>
                d = os.path.realpath(cdir(p[1])); f = os.path.realpath(os.path.join(d, *p[2:]))
                if not f.startswith(d + os.sep) or not os.path.isfile(f): return self.send(404, {'error': 'not found'})
                ext = f.lower().rsplit('.', 1)[-1]
                ct = {'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'webp': 'image/webp', 'md': 'text/plain; charset=utf-8',
                      'txt': 'text/plain; charset=utf-8', 'json': 'application/json; charset=utf-8'}.get(ext, 'application/octet-stream')
                return self.send(200, open(f, 'rb').read(), ct)
            self.send(404, {'error': 'not found'})
        except Exception as e:
            self.send(400, {'error': str(e)})

    def do_POST(self):
        if not self.local_only() or self.headers.get('X-LD') != '1': return self.send(403, {'error': 'forbidden'})
        p = [urllib.parse.unquote(x) for x in urllib.parse.urlparse(self.path).path.split('/') if x]
        try:
            b = self.body()
            if len(p) == 3 and p[:2] == ['api', 'regions']:      # 範囲を保存(手で直した印 edited は画面が付ける)
                d = cdir(p[2]); data = ldregions.current(d)
                regs = []
                for r in b['regions']:
                    if not re.match(r'^[A-Za-z0-9_]{1,40}$', str(r.get('id', ''))): raise ValueError('範囲の名前は半角英数字と _ だけ')
                    box = [int(round(float(v))) for v in r['box']]
                    if box[2] <= box[0] or box[3] <= box[1]: raise ValueError(f"範囲 {r['id']} の大きさが0です")
                    regs.append({**{k: r[k] for k in ('id', 'label', 'group', 'note', 'conf', 'check', 'ask', 'root', 'tip', 'front', 'edited', 'manual') if k in r}, 'box': box})
                data['regions'] = regs; ldregions.save(d, data)
                return self.send(200, dict(ok=True, data=data))
            if len(p) == 4 and p[:2] == ['api', 'regions'] and p[3] == 'detect':
                d = cdir(p[2]); data = ldregions.update(d)
                return self.send(200, dict(ok=True, data=data))
            if len(p) == 4 and p[:2] == ['api', 'sheet'] and p[3] in ('face', 'hair', 'c2'):    # ひな形を作る
                d = cdir(p[2]); paths_, lay = ldsplit.make_for(d, p[3])
                rel = lambda f: os.path.relpath(f, d).replace(os.sep, '/')
                return self.send(200, dict(ok=True, sheet=rel(paths_['sheet']), guide=rel(paths_['guide']), prompt=open(paths_['prompt'], encoding='utf-8').read(), cells=len(lay['cells'])))
            if len(p) == 5 and p[:2] == ['api', 'sheet'] and p[3] in ('face', 'hair', 'c2') and p[4] == 'unpack':   # 返りを検査する(検査だけ。何も入れ替えない)
                d = cdir(p[2])
                try: ext, data = decode_data_url(b['image'])
                except Exception: raise ValueError('画像として読めませんでした')
                import tempfile
                with tempfile.TemporaryDirectory(prefix='ldui_') as td:
                    f = os.path.join(td, '返り.' + ext); open(f, 'wb').write(data)
                    rep = ldsplit.inspect(d, p[3], f)
                return self.send(200, dict(ok=True, report=rep, state=sheet_state(d, p[3])))
            if len(p) == 5 and p[:2] == ['api', 'sheet'] and p[3] in ('face', 'hair', 'c2') and p[4] == 'adopt':    # 明示した時だけ採用
                d = cdir(p[2]); ldsplit.adopt(d, p[3], str(b.get('id', '')))
                return self.send(200, dict(ok=True, state=sheet_state(d, p[3])))
            if len(p) == 5 and p[:2] == ['api', 'sheet'] and p[3] in ('face', 'hair', 'c2') and p[4] == 'unadopt':
                d = cdir(p[2]); ldsplit.unadopt(d, p[3])
                return self.send(200, dict(ok=True, state=sheet_state(d, p[3])))
            if len(p) == 3 and p[:2] == ['api', 'fix']:          # 層の補正を保存
                return self.send(200, dict(ok=True, fix=ldfix.save(cdir(p[2]), b)))
            if p[:2] == ['api', 'eyemaker'] and (len(p) == 3 or len(p) == 4 and p[3] == 'restore'):   # 作った物を組み立ての結果へ入れる / 作る前に戻す
                import eyemaker
                d = cdir(p[2])
                with lock:
                    if jobs.get(p[2], {}).get('running'): raise ValueError('組み立ての途中です。終わってから書き出してください。')
                    if len(p) == 4: return self.send(200, eyemaker.restore(d))
                    eyemaker.save(d, b)
                    return self.send(200, eyemaker.apply(d))
            if p == ['api', 'quality']:
                return self.send(200, save_limits(b.get('values')))
            if p == ['api', 'new']:                       # {name, display, image}
                d = cdir(b['name'])
                if os.path.exists(os.path.join(d, 'spec.json')): raise ValueError('その名前のキャラはもうあります')
                if b.get('five'):
                    spec=dict(name=b['name'],display=b.get('display') or b['name'],format='v2',
                              five_images=True,h01_back=True,normalize=True,reference_r00=ldfive.REF,
                              separate_sway=True,cloth_sheet=True,separate_accessories=True,chest_mark=False,
                              accessories=[],sway=[],side_hair=True,human_ears=True)
                    spec['r00_prompt']=ldfive.reference(spec)
                    for sub in ('source','gemini'):os.makedirs(os.path.join(d,sub),exist_ok=True)
                    with open(os.path.join(d,'spec.json'),'w',encoding='utf8') as fp:
                        json.dump(spec,fp,ensure_ascii=False,indent=2)
                    ld_requests.write(spec,os.path.join(d,'依頼'))
                    return self.send(200,dict(ok=True,log='参考絵から作るキャラを用意しました。'))
                ext, data = decode_data_url(b['image'])
                os.makedirs(os.path.join(d, 'source'), exist_ok=True)
                tmp = os.path.join(d, 'source', '_upload.' + ext); open(tmp, 'wb').write(data)
                from PIL import Image
                im = Image.open(tmp)
                if im.mode != 'RGBA' or im.getchannel('A').getextrema()[0] == 255:
                    os.remove(tmp); raise ValueError('背景が透明なPNGの立ち絵を使ってください(いまは透明な所がありません)')
                im.save(os.path.join(d, 'source', '立ち絵.png')); im.close(); os.remove(tmp)
                import ld
                spec = json.loads(json.dumps(ld.DEFAULT_SPEC)); spec['name'] = b['name']; spec['display'] = b.get('display') or b['name']
                spec['accessories'] = []; spec['format'] = 'v2'; spec['normalize'] = bool(b.get('normalize', True)); spec['sway'] = []
                json.dump(spec, open(os.path.join(d, 'spec.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
                ok, log = run_py(['init', d])
                return self.send(200 if ok else 500, dict(ok=ok, log=log))
            if len(p) == 3 and p[:2] == ['api', 'spec']:   # spec を保存して依頼文を作り直す
                d = cdir(p[2]); s = spec_of(p[2]); n = b['spec']
                for k in ('display', 'green_in_character', 'side_hair', 'human_ears', 'mouth_scale', 'format', 'normalize', 'chest_mark', 'h01_back', 'color_map'):
                    if k in n and (k != 'color_map' or n[k] or k in s): s[k] = n[k]
                # 既存の翼・帽子・スリット・振幅など、画面で編集しない設定も維持する。
                for key,prefix in [('accessories','A'), ('sway','S')]:
                    if key not in n: continue
                    old = {x['id']:x for x in s.get(key, [])}
                    rows = []
                    keep_ids = s.get('separate_sway') and (key=='sway' or s.get('separate_accessories'))
                    reserved = set(old)
                    for x in n[key]:
                        if not x.get('label'): continue
                        prev = old.get(x.get('id'), {})
                        row = dict(prev, id=prefix+str(len(rows)+1), label=x['label'], desc=x.get('desc',''))
                        if keep_ids:
                            row['id'] = prev.get('id') or next(prefix+str(i) for i in range(1,100) if prefix+str(i) not in reserved)
                            reserved.add(row['id'])
                        if key=='sway':
                            row['part'] = x.get('part') or 'tie'
                        else:
                            row['pair'] = bool(x.get('pair'))
                            row['part'] = prev.get('part') or x.get('part') or 'acc'
                            if s.get('five_images') and x.get('kind') in ('wings','hat','extra','primary'):
                                kind=x['kind']
                                row['part']=kind if kind in ('wings','hat') else 'acc_'+row['id']
                                row['sheet_right']=kind in ('wings','extra')
                                row.pop('kind',None)
                            if x.get('kind')=='kemomimi':
                                row.update(kind='kemomimi',part='ear')
                            elif row.get('kind')=='kemomimi':
                                row.pop('kind'); row['part']='acc'
                        rows.append(row)
                    if key=='sway' and len({x['part'] for x in rows})!=len(rows):
                        raise ValueError('同じ揺れ方の素材は同じレイヤーになるため、1種類にまとめてください。')
                    s[key]=rows
                if s.get('five_images'):
                    s.update(format='v2',h01_back=True,normalize=True)
                    for a in s['accessories']:
                        if a['part']=='acc': a['part']='acc_'+a['id']
                    def shape(cfg):
                        return [(x['id'],x['part'],bool(x.get('sheet_right'))) for k in ('accessories','sway') for x in cfg.get(k,[])]
                    if shape(s)!=shape(spec_of(p[2])):
                        s.pop('legacy_five',None)
                    s['r00_prompt']=ldfive.reference(s)
                json.dump(s, open(os.path.join(d, 'spec.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
                ok, log = run_py(['init', d])
                return self.send(200 if ok else 500, dict(ok=ok, log=log))
            if len(p) == 4 and p[:2] == ['api', 'upload']:  # /api/upload/<name>/<rid>  {image}
                if not RID_OK.match(p[3]): raise ValueError('bad rid')
                ext, data = decode_data_url(b['image'])
                g = os.path.join(cdir(p[2]), 'gemini'); os.makedirs(g, exist_ok=True)
                rid = p[3]; have = raw_files(p[2], rid)
                s=spec_of(p[2])
                if rid=='C2' and s.get('five_images'):
                    from PIL import Image
                    with Image.open(io.BytesIO(data)) as im:
                        if abs(im.width/im.height/(.75*max(1,len(ldfive.columns(s))))-1)>.15:
                            raise ValueError('C2の縦横比が違います。依頼文の列数と画像の向きを確認してください。')
                if not have: fn = rid + '.' + ext
                else:                                     # 2枚目からは R06a, R06b … (全部重ねて使う)
                    if len(have) == 1 and os.path.splitext(have[0])[0] == rid:
                        e0 = os.path.splitext(have[0])[1]
                        os.rename(os.path.join(g, have[0]), os.path.join(g, rid + 'a' + e0)); have = [rid + 'a' + e0]
                    stems = {os.path.splitext(f)[0] for f in have}
                    fn = next(rid + c for c in 'abcdefghijklmnopqrstuvwxyz' if rid + c not in stems) + '.' + ext
                open(os.path.join(g, fn), 'wb').write(data)
                if rid == 'R00':                          # 整えた立ち絵 → これを基準の立ち絵にする(元の絵は 元の絵.png に残す)
                    import numpy as np, ldlib as L
                    from PIL import Image
                    d = cdir(p[2]); src = os.path.join(d, 'source', '立ち絵.png'); keep = os.path.join(d, 'source', '元の絵.png')
                    if not os.path.exists(keep) and os.path.exists(src): shutil.copy(src, keep)
                    os.makedirs(os.path.dirname(src), exist_ok=True)
                    f = os.path.join(g, fn); W_, H_ = Image.open(f).size
                    k = L.key(f, W_, H_, strong_despill=not spec_of(p[2]).get('green_in_character', False))
                    L.save_rgba(k, src); run_py(['init', d])
                want = [rid] + (['C1'] if rid == 'M01' and raw_files(p[2], 'C1') else [])
                return self.send(200, dict(ok=True, file=fn, check=check_images(p[2], want) if rid in ('C1', 'M01', 'R04', 'H01', 'F01') else None))
            if len(p) == 3 and p[:2] == ['api', 'psd']:      # 組み立てた層を PSD に書き出す / {psd: dataURL} があれば、直した層を読み戻す
                import ldpsd
                d = cdir(p[2])
                if jobs.get(p[2], {}).get('running'): raise ValueError('組み立ての途中です。終わってからにしてください。')
                try:
                    if b.get('clear'): return self.send(200, dict(ok=True, cleared=ldpsd.clear(d)))
                    if not b.get('psd'):
                        f, n = ldpsd.export(d); return self.send(200, dict(ok=True, file=os.path.relpath(f, d).replace(os.sep, '/'), layers=n))
                    f = os.path.join(d, 'out', '_読み込み.psd')
                    with open(f, 'wb') as fp: fp.write(base64.b64decode(b['psd'].split(',', 1)[1]))
                    try: got, odd, lost = ldpsd.imp(d, f)
                    finally: os.remove(f)
                    return self.send(200, dict(ok=True, changed=got, unused=odd, missing=lost))
                except SystemExit as e: raise ValueError(str(e))
            if len(p) == 4 and p[:2] == ['api', 'remove']:  # 消さずに gemini/_使わない/ へ移す
                f = os.path.basename(p[3]); g = os.path.join(cdir(p[2]), 'gemini'); old = os.path.join(g, '_使わない'); os.makedirs(old, exist_ok=True)
                dst = os.path.join(old, time.strftime('%m%d_%H%M%S_') + f)
                shutil.move(os.path.join(g, f), dst)
                return self.send(200, dict(ok=True))
            if len(p) == 3 and p[:2] == ['api', 'build']:
                if not os.path.isfile(os.path.join(cdir(p[2]), 'source', '立ち絵.png')):
                    raise ValueError('先にR00に立ち絵を登録してください。')
                return self.send(200, dict(started=start_job(p[2], 'build', ['build', cdir(p[2])])))
            if p == ['api', 'carry']:      # できあがったキャラと、動かす仕組みの全部を、別の Unity プロジェクトへ
                import carry; proj = (b.get('project') or '').strip().strip('"'); names = b.get('chars') or []
                if not os.path.isdir(os.path.join(proj, 'Assets')): raise ValueError('別の Unity プロジェクトのフォルダ(Assets が入っている所)を入れてください')
                if not names or any(n not in carry.chars(carry.SRC) for n in names): raise ValueError('持っていくキャラを選んでください')
                ok, log = run_py([proj] + names, 'carry.py'); return self.send(200, dict(ok=ok, log=log))
            if len(p) == 3 and p[:2] == ['api', 'install']:
                proj = b.get('project') or settings()['unity_project']
                if not os.path.isdir(os.path.join(proj, 'Assets')): raise ValueError('Unity プロジェクトのフォルダ(Assets が入っている所)を指定してください')
                st = settings(); st['unity_project'] = proj; json.dump(st, open(SETTINGS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
                ok, log = run_py(['install', cdir(p[2]), proj])
                return self.send(200 if ok else 500, dict(ok=ok, log=log))
            self.send(404, {'error': 'not found'})
        except Exception as e:
            self.send(400, {'error': str(e)})

if __name__ == '__main__':
    srv = ThreadingHTTPServer(('127.0.0.1', PORT), H)
    url = f'http://127.0.0.1:{PORT}/'
    print('LD の画面:', url, '(このウィンドウを閉じると止まります)')
    if '--no-browser' not in sys.argv: threading.Timer(.8, lambda: webbrowser.open(url)).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
