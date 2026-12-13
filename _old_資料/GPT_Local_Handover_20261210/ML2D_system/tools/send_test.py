# Unityの Openeko に、Pythonと同じ形式で「声・感情・視線・字幕」を送るテスト。
# 使い方: Unityを再生してから  python Tools/send_test.py  (アマデウス本体は止めておく)
import json, socket, struct, sys, time, pathlib

PORT = 50007
AUDIO = pathlib.Path(__file__).resolve().parent.parent / "Assets" / "Openeko" / "TestAudio"

def send(index, emo, gaze, text, wav=b"", gesture=""):
    h = json.dumps({"index": index, "emoTag": emo, "gaze_target": gaze, "text": text, "gesture": gesture}).encode("utf-8")
    with socket.create_connection(("127.0.0.1", PORT), timeout=5) as s:
        s.sendall(struct.pack("!i", len(h)) + h + struct.pack("!i", len(wav)) + wav)

def wav(name):
    p = AUDIO / f"{name}.wav"
    return p.read_bytes() if p.exists() else b""

send(-100, "natural", "camera", "")
seq = [("Natural", "natural", "camera", "霊夢:こんにちは"), ("Joy", "joy", "camera", "霊夢:うれしいわ！"),
       ("Angry", "angry", "left", "霊夢:ちょっと、なにしてるのよ"), ("Sorrow", "sorrow", "down", "霊夢:ごめんなさい…")]
for i, (w, e, g, t) in enumerate(seq):
    send(i, e, g, t, wav(w), gesture="nod" if e == "joy" else "")
time.sleep(1)
print("送信しました。画面で 感情・視線・字幕 が順に変われば成功です。")
