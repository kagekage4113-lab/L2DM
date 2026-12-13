// Inspector の項目名を日本語で出すための目印。
//   [LDLabel("日本語の名前")] public float x;
//   [LDLabel("日本語の名前", 0f, 1f)] public float y;   … スライダーで出す(Range の代わり)
using UnityEngine;

namespace Openeko
{
    public class LDLabelAttribute : PropertyAttribute
    {
        public readonly string label; public readonly float min, max; public readonly bool slider;
        public LDLabelAttribute(string label) { this.label = label; }
        public LDLabelAttribute(string label, float min, float max) { this.label = label; this.min = min; this.max = max; slider = true; }
    }
}
