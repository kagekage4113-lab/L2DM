"""Tキー用の自己紹介音声をローカルで生成する。DLL・キーはUnityにコピーしない。"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import re
import subprocess
import wave

LD = Path(__file__).resolve().parent
DEFAULT_OUT = LD.parent / 'unity_test/Assets/Resources/LDTestVoices'


def synthesize(lib, line, speed):
    fn = lib.AquesTalk_Synthe_Utf8
    fn.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
    fn.restype = ctypes.c_void_p
    lib.AquesTalk_FreeWave.argtypes = [ctypes.c_void_p]
    lib.AquesTalk_FreeWave.restype = None
    size = ctypes.c_int()
    ptr = fn(line.encode('utf8'), speed, ctypes.byref(size))
    if not ptr:
        raise ValueError(f'AquesTalk で音声記号を合成できません ({size.value})')
    try:
        return ctypes.string_at(ptr, size.value)
    finally:
        lib.AquesTalk_FreeWave(ptr)


def generate(args):
    profiles = json.loads((LD/'test_voices.json').read_text('utf-8-sig'))
    key = os.environ.get('AQUESTALK_DEV_KEY')
    if not key:
        print('評価版。ナ行とマ行の発音に制約があります。')
    args.out.mkdir(parents=True, exist_ok=True)
    dlls = {}
    for name in (args.names or profiles):
        p = profiles[name]
        voice = p['voice']
        if not re.fullmatch('[A-Za-z0-9_]+',name) or voice not in ('f1','f2','f3','dvd','imd1','jgr','m1','m2','r1'):
            raise ValueError(name)
        if not (50<=p['speed']<=300 and 50<=p['pitch']<=250):
            raise ValueError('速度または音程を確認してください')
        if voice not in dlls:
            dll = args.sdk / ('lib64' if ctypes.sizeof(ctypes.c_void_p)==8 else 'lib') / voice / 'AquesTalk.dll'
            lib = ctypes.WinDLL(str(dll.resolve()))
            if key:
                lib.AquesTalk_SetDevKey.argtypes = [ctypes.c_char_p]
                lib.AquesTalk_SetDevKey.restype = ctypes.c_int
                if lib.AquesTalk_SetDevKey(key.encode('ascii')) != 0:
                    raise ValueError('開発ライセンスキーを確認してください')
            dlls[voice] = lib
        audio = synthesize(dlls[voice], p['kana'], p['speed'])
        # 話速はAquesTalk、音程は長さを維持したまま独立に変更する。
        effect = 'aresample=24000'
        if p['pitch'] != 100:
            effect += f",rubberband=pitch={p['pitch']/100}:pitchq=quality"
        effect += ',alimiter=limit=0.95:level=false:latency=1'
        path = args.out / (name+'.wav')
        tmp = path.with_suffix('.wav.tmp')
        try:
            subprocess.run(['ffmpeg','-v','error','-y','-i','pipe:0','-af',effect,
                            '-ac','1','-c:a','pcm_s16le','-f','wav',str(tmp)],
                           input=audio,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
            with wave.open(str(tmp),'rb') as f:
                seconds = f.getnframes()/f.getframerate()
                if seconds<.25: raise ValueError('音声が短すぎます')
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
        print(name,voice,p['speed'],p['pitch'],round(seconds,2),flush=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('names',nargs='*',help='例 Cirno Reimu。省略時は全員')
    parser.add_argument('--sdk',type=Path,default=LD/'aqtk1_win')
    parser.add_argument('--out',type=Path,default=DEFAULT_OUT)
    generate(parser.parse_args())
