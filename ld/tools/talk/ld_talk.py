#!/usr/bin/env python3
"""自作の Python の会話プログラムから、LD のキャラに話してもらう見本。追加で入れる物は無い(Python 3.8 以上だけ)。

  先に Unity で、scene_camera を開いて再生する(Console に「LD 会話: http://127.0.0.1:50120/talk で待っています」と出る)。
    python ld_talk.py                     見本のやりとりを流す(声なし。考え中 → 返事3つ)
    python ld_talk.py 声.wav "[happy] こんにちは"   その声で話す

  自分のプログラムでは、このファイルを隣に置いて:
    from ld_talk import LDTalk
    ld = LDTalk()
    ld.think()                            # 返事を考え始めた時
    ld.say("[happy] こんにちは", wav)      # 声(WAV の bytes)ができた文から、順に送る。LD が順番に鳴らす
    ld.wait()                             # 話し終わるまで待つ
"""
import base64
import json
import sys
import time
import urllib.request


class LDTalk:
    def __init__(self, url="http://127.0.0.1:50120", quiet=True):
        self.url = url.rstrip("/")
        self.quiet = quiet          # True: LD が動いていなくても、会話のプログラムを止めない
        self.error = ""             # 最後に失敗した理由
        self._web = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # ---- LD が声を鳴らす(おすすめ。口と声がずれない)
    def say(self, text, wav=None, emotion="", now=False, **more):
        """文を1つ話す。前の文が終わってから始まる。wav: WAV の bytes(無ければ字幕と表情だけ)。
        emotion を書かなければ、文の頭の [happy] のような印を使う。now=True で、今の話を止めてすぐ話す。"""
        return self.send("say", text=text, emotion=emotion, now=now, voice=base64.b64encode(wav).decode() if wav else "", **more)

    # ---- 声は自分で鳴らして、口だけ動かす
    def start(self, text="", emotion=""):
        return self.send("start", text=text, emotion=emotion)

    def mouth(self, open, vowel=""):
        """口の開き 0〜1。話している間、1秒に20〜60回送る。vowel は A I U E O(空なら、文のかなから順に選ぶ)。"""
        return self.send("mouth", open=float(open), vowel=vowel)

    def end(self):
        return self.send("end")

    # ---- そのほか
    def think(self, on=True):
        """考え中にする。次の say が来ると、自動で終わる。"""
        return self.send("state", state="thinking" if on else "idle")

    def feel(self, emotion, seconds=3.0):
        return self.send("emotion", emotion=emotion, seconds=seconds)

    def gaze(self, where, seconds=2.0):
        """left・right・up・down・comment(コメント欄)・camera(正面)"""
        return self.send("gaze", gaze=where, seconds=seconds)

    def gesture(self, name):
        """nod・nod2・tilt・hop、または姿勢・動きの名前(「手を振る」「くしゃみ」など。名前は state() の "poses" と "motions")"""
        return self.send("gesture", gesture=name)

    def stop(self):
        return self.send("stop")

    def state(self):
        """{"state": "idle"・"thinking"・"speaking", "waiting": 残りの文の数, ...}。つながらなければ None。"""
        return self._call("/state")

    def wait(self, timeout=120.0):
        """話し終わるまで待つ。"""
        end, first = time.time() + timeout, True
        while time.time() < end:
            time.sleep(0.15 if first else 0.05)
            first, s = False, self.state()
            if s is None or s["state"] != "speaking" and s["waiting"] == 0:
                return s is not None
        return False

    def send(self, cmd, **values):
        r = self._call("/talk", dict(values, cmd=cmd))
        if r is not None and not r.get("ok"):
            self._failed(r.get("error", ""))
        return r

    def _call(self, path, body=None):
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        try:
            with self._web.open(urllib.request.Request(self.url + path, data, {"Content-Type": "application/json"}), timeout=10) as f:
                return json.loads(f.read().decode("utf-8"))
        except (OSError, ValueError) as e:
            self._failed("LD につながりません(%s)。Unity で再生していますか。" % e)
            return None

    def _failed(self, why):
        self.error = why
        if not self.quiet:
            raise RuntimeError(why)


def main():
    sys.stdout.reconfigure(errors="replace")
    ld = LDTalk(quiet=False)
    try:
        if len(sys.argv) > 1:
            with open(sys.argv[1], "rb") as f:
                ld.say(sys.argv[2] if len(sys.argv) > 2 else "", f.read())
            ld.wait()
            return
        print("使える感情:", "、".join(ld.state()["emotions"]))
        ld.gaze("comment", 1.5)                 # コメントを読む
        time.sleep(1.5)
        ld.think()                              # ここで、返事を作る(自分のプログラムでは LLM と音声合成)
        time.sleep(5)
        for line in ("[surprised] えっ、ほんとうですか？", "[happy] あはは、それはおもしろいですね。", "[sad] でも、ちょっとさみしいです。"):
            print(line)
            ld.say(line)
        ld.wait()
    except (OSError, RuntimeError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
