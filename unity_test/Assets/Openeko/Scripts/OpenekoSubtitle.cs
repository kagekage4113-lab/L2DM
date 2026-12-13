// 字幕: 決めた時刻に、決めた文字を画面の下に出す。Tキーで声が鳴るのと同時に始まる(OpenekoLipSync から呼ばれる)。
// 画面の部品(Canvasと文字)は、実行時に自動で作る。シーンに置くものはこのスクリプトだけ。
// 台詞は Inspector の Lines で直せる(Start=出す秒 / End=消す秒 / Text=文字)。時刻は、声の再生を始めた時からの秒数。
using System;
using System.Collections;
using UnityEngine;
using UnityEngine.UI;

namespace Openeko
{
    public class OpenekoSubtitle : MonoBehaviour
    {
        [Serializable]
        public class Line
        {
            public float start;
            public float end;
            [TextArea] public string text;
            public Line() { }
            public Line(float s, float e, string t) { start = s; end = e; text = t; }
        }

        public bool showSubtitle = true;

        [Header("見た目")]
        public int fontSize = 54;                           // 1080pの画面での大きさ(画面の大きさに合わせて自動で拡大縮小)
        public Color textColor = Color.white;
        public Color outlineColor = new Color(0f, 0f, 0f, 0.95f);
        public float bottomMargin = 70f;                    // 画面の下からの距離

        [Header("台詞(声を鳴らし始めてからの秒数)")]
        public Line[] lines = new Line[]
        {
            new Line(0.74f, 2.6f,  "はじめまして、オペねこです。"),
            new Line(3.82f, 7.4f,  "いまの私は、一枚の立ち絵をパーツに分けて、"),
            new Line(8.04f, 9.9f,  "Unityで動かしてもらっています。"),
            new Line(10.92f, 14.4f, "口は、声から「あいうえお」を聞き分けて動いていて、"),
            new Line(14.9f, 19.6f, "まばたきも、視線も、髪のゆれも、ぜんぶ自動です。"),
            new Line(20.32f, 23.7f, "作ってくれたのは、作者さんと、Claude。"),
            new Line(24.48f, 27.5f, "二人三脚で、私に体をくれました。"),
        };

        Text label;
        Coroutine co;

        void Awake()
        {
            var cg = new GameObject("SubtitleCanvas");
            cg.transform.SetParent(transform, false);
            var canvas = cg.AddComponent<Canvas>();
            canvas.renderMode = RenderMode.ScreenSpaceOverlay;
            canvas.sortingOrder = 100;
            var scaler = cg.AddComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(1920, 1080);
            scaler.matchWidthOrHeight = 0.5f;

            var tg = new GameObject("SubtitleText");
            tg.transform.SetParent(cg.transform, false);
            label = tg.AddComponent<Text>();
            label.font = Font.CreateDynamicFontFromOSFont(new[] { "Yu Gothic UI", "Meiryo UI", "Meiryo", "MS UI Gothic" }, fontSize);
            label.fontSize = fontSize;
            label.fontStyle = FontStyle.Bold;
            label.alignment = TextAnchor.LowerCenter;
            label.color = textColor;
            label.horizontalOverflow = HorizontalWrapMode.Wrap;
            label.verticalOverflow = VerticalWrapMode.Overflow;
            label.raycastTarget = false;
            var ol = tg.AddComponent<Outline>();
            ol.effectColor = outlineColor;
            ol.effectDistance = new Vector2(3f, -3f);
            var rt = label.rectTransform;
            rt.anchorMin = new Vector2(0.05f, 0f);
            rt.anchorMax = new Vector2(0.95f, 0f);
            rt.pivot = new Vector2(0.5f, 0f);
            rt.anchoredPosition = new Vector2(0f, bottomMargin);
            rt.sizeDelta = new Vector2(0f, 200f);
            label.text = "";
        }

        // 外から: いま出す字幕をそのまま差し替える(空文字で消す)。Pythonからの受信用
        public void SetLine(string text)
        {
            if (co != null) { StopCoroutine(co); co = null; }
            if (label != null) label.text = showSubtitle ? (text ?? "") : "";
        }

        public void Play()
        {
            if (co != null) StopCoroutine(co);
            co = StartCoroutine(Run());
        }

        IEnumerator Run()
        {
            label.text = "";
            if (!showSubtitle || lines == null) yield break;
            float t0 = Time.time;
            foreach (var l in lines)
            {
                if (l == null) continue;
                while (Time.time - t0 < l.start) yield return null;
                label.text = l.text;
                while (Time.time - t0 < l.end) yield return null;
                label.text = "";
            }
            co = null;
        }
    }
}
