// 体の絵から分けた脚の一覧(ld/rig/legs.py の legs.json)を読む。全身リグ(LDRigPlayer)が使う。Unity の型は使わない。
//   座標は元絵の画素(左上が原点、y 下向き)。leg_L・leg_R は画面の左右、骨の Left / Right はキャラ本人の左右。
using System;
using System.Collections.Generic;
using System.Globalization;

namespace Openeko
{
    public sealed class LDRigLegArt
    {
        public sealed class Leg
        {
            public string id; public int side;        // 0 = 骨の Left、1 = Right
            public float[] box; public int order;     // box: 左上 x・y、幅、高さ。order: 体の絵より何枚手前か
            public float hipMin, hipMax;              // 服の中が見えない範囲(度、外へ開くのが正)
        }
        public float[] body; public readonly List<Leg> legs = new List<Leg>();

        public static LDRigLegArt Read(string json)
        {
            var J = LDRigJson.Parse(json) as Dictionary<string, object>; var b = J != null ? Get(J, "body") as Dictionary<string, object> : null; var list = J != null ? Get(J, "legs") as List<object> : null;
            if (b == null || list == null) return null;
            var a = new LDRigLegArt { body = Nums(b["box"]) }; int at = (int)Num(b["order"]);
            foreach (Dictionary<string, object> q in list)
            {
                var h = Nums(((Dictionary<string, object>)q["limits"])["hip"]);
                a.legs.Add(new Leg { id = (string)q["id"], side = ((string)((List<object>)q["bones"])[0]).StartsWith("Left", StringComparison.Ordinal) ? 0 : 1, box = Nums(q["box"]), order = (int)Num(q["order"]) - at, hipMin = h[0], hipMax = h[1] });
            }
            return a;
        }
        static object Get(Dictionary<string, object> d, string k) { object v; return d.TryGetValue(k, out v) ? v : null; }
        static float Num(object o) { return Convert.ToSingle(o, CultureInfo.InvariantCulture); }
        static float[] Nums(object o) { var l = (List<object>)o; var r = new float[l.Count]; for (int i = 0; i < r.Length; i++) r[i] = Num(l[i]); return r; }
    }
}
