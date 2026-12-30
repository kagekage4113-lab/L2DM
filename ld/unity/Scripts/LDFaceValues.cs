// 顔と上半身の動きを表す14個の数字と、それを重ねる決まり。カメラ・録画した演技・キャラを動かす部品(LDFaceDrive)が、同じ並びで受け渡す。
//   数字はキャラの大きさに関係しない(度と 0〜1)ので、1つの録画をどのキャラにも使える。
//   向きはすべて「画面で見た」左右。angleX: 顔が画面の右を向くのが正(度)、angleY: 上を向くのが正(度)、angleZ・bodyZ: 画面の左へ傾くのが正(度、Unity の Z 回転と同じ)。
//   eyeL・eyeR: 画面の左・右の目の開き(0 閉じ・1 ふつう・1.25 見開き)。gazeX・gazeY: 視線(-1〜1、右・上が正)。mouthOpen: 口の開き(0〜1)。mouthForm: 横に引く・笑うのが正、すぼめるのが負(-1〜1)。browY: 眉の上げ下げ(-1〜1)。eyeSmile: 笑った時の下まぶた(0〜1)。
//
// 重ね方(足す・掛ける・置き換える の分け方)は、次のプログラムの web/live2d-face.js を LD 用に書き直した物です。
//   live2d-add-motion-sample-web-ui  Copyright (c) 2026 Yuki Shindo  MIT License
//   全文: unity_test/Assets/StreamingAssets/LDCamera/web/LICENSE
using UnityEngine;

namespace Openeko
{
    public static class LDFaceValues
    {
        public const int AngleX = 0, AngleY = 1, AngleZ = 2, BodyX = 3, BodyY = 4, BodyZ = 5, EyeL = 6, EyeR = 7, GazeX = 8, GazeY = 9, MouthOpen = 10, MouthForm = 11, BrowY = 12, EyeSmile = 13, Count = 14;
        public static readonly string[] Names = { "angleX", "angleY", "angleZ", "bodyX", "bodyY", "bodyZ", "eyeL", "eyeR", "gazeX", "gazeY", "mouthOpen", "mouthForm", "browY", "eyeSmile" };
        static readonly float[] Low = { -45, -30, -30, -30, -30, -30, 0, 0, -1, -1, 0, -1, -1, 0 }, High = { 45, 30, 30, 30, 30, 30, 1.25f, 1.25f, 1, 1, 1, 1, 1, 1 };

        /// <summary>正面を向いた、力の抜けた顔の値。目だけが 1、ほかは 0。</summary>
        public static float Neutral(int i) { return i == EyeL || i == EyeR ? 1f : 0f; }
        public static float[] New() { var v = new float[Count]; Reset(v); return v; }
        public static void Reset(float[] v) { for (int i = 0; i < Count; i++) v[i] = Neutral(i); }
        /// <summary>数字でない物・範囲の外を直す。</summary>
        public static float Clean(int i, float x) { return float.IsNaN(x) || float.IsInfinity(x) ? Neutral(i) : Mathf.Clamp(x, Low[i], High[i]); }

        /// <summary>into の上に、from を強さ w で重ねる。角度・眉・口の形は足す、目の開きは掛ける(まばたきが必ず残る)、視線と口の開きは置き換える。</summary>
        public static void Layer(float[] into, float[] from, float w)
        {
            if (w <= 0f) return;
            for (int i = 0; i < Count; i++)
            {
                float x = into[i], y = from[i];
                if (i == EyeL || i == EyeR) x *= 1f - w + w * y;
                else if (i == GazeX || i == GazeY || i == MouthOpen) x += (y - x) * w;
                else x += y * w;
                into[i] = Clean(i, x);
            }
        }

        /// <summary>口の開きと形から、口の絵(A/I/U/E/O)を選ぶ。閉じている時は ""。now: 今の絵。境目で行き来しないように、少しだけ今の絵をひいきする。</summary>
        public static string Vowel(float open, float form, string now)
        {
            float shut = string.IsNullOrEmpty(now) ? .1f : .06f; if (open < shut) return "";
            float f = form + (now == "U" || now == "O" ? -.06f : now == "I" || now == "E" ? .06f : 0f), o = open + (now == "O" || now == "E" || now == "A" ? .04f : 0f);
            if (f < -.25f) return o > .4f ? "O" : "U";
            if (f > .35f && o < .6f) return o > .3f ? "E" : "I";
            return "A";
        }
    }
}
