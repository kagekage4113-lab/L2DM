# 目のシミュレーター(標準 = v24: Unity の今の LDFace.cs / LDFaceLayer.shader と同じ計算)
# python eyesim_run.py ../../chars/Reimu 目の確認.png
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eyesim as E, eyesim_v24
E.draw(sys.argv[1], 'v24', scale=3).save(sys.argv[2] if len(sys.argv) > 2 else '目の確認.png')
