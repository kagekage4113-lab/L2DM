// ちょっと横を向く(擬似)。奥行きごとに、部品を動かす量を変えて、平らな絵でも少しだけ顔と体が横を向いたように見せる。
//  - 手前の部品(目・眉・口)ほど大きく動かし、奥の部品(後ろ髪・リボン)は逆向きに少し動かす。顔・体は少し細くなる。
//  - 追加の絵は要らない。向きは10〜15度くらいまで(それ以上は、横向きの絵が必要)。
//  - 向きは「向き」の数字で決める。視線(OpenekoGaze)に連動させると、目を向けた方へ自然に顔も少し向く。
//  - テスト: , (カンマ)=左向き / . (ピリオド)=右向き / / (スラッシュ)=正面
//  - 外すとき: Openeko Head Turn のチェックを外す(絵は元の位置・大きさに戻る)。
using System;
using UnityEngine;

namespace Openeko
{
    [DefaultExecutionOrder(120)]
    public class OpenekoHeadTurn : MonoBehaviour
    {
        [Serializable]
        public class Part
        {
            public Transform part;                       // 動かす部品
            [Tooltip("向きが最大(1)のとき、横にずれる量(ワールド単位。0.01 = 元絵で1px)。プラス=向いた方向へ、マイナス=逆向きへ")]
            public float 横ずれ = 0f;
            [Tooltip("向きが最大のとき、横幅が縮む割合(0.05 = 5%細くなる)")]
            public float 横の細り = 0f;
            [Tooltip("ONなら、円柱の表面に貼ってあるように動かす(端に行くほど動きが小さく、横に細くなる)。目・眉・口・頬向け。顔の外にはみ出さない")]
            public bool 円柱 = false;
            [NonSerialized] public Vector3 applied;
            [NonSerialized] public float scaleApplied = 1f;
        }

        [Header("向き(Playしたまま触れる)")]
        [Range(-1f, 1f)] public float 向き = 0f;          // -1=画面の左を向く / 0=正面 / 1=画面の右を向く
        public float なめらかさ = 0.18f;                  // 大きいほどゆっくり向く(秒)

        [Header("視線に連動(目を向けた方へ、顔も少し向く)")]
        public bool 視線に連動 = true;
        [Range(0f, 1f)] public float 視線からの向き = 0.6f;   // 視線(-1〜1)のうち、何割を向きにするか
        public OpenekoGaze gaze;

        [Header("テストキー(, . /)")]
        public bool テストキー = true;
        public float キーでの向き = 0.8f;

        [Header("円柱で回す(目・眉・口が、顔の端でつぶれて、はみ出さない)")]
        public Transform 顔の土台;                         // 顔の輪郭の基準にする絵(face_base)。空なら円柱は使わない
        [Range(0.3f, 1f)] public float 顔の幅の割合 = 0.83f;   // 絵の幅のうち、肌の部分の割合(耳の分を除く)
        [Range(0f, 15f)] public float 最大の角度 = 3.7f;      // 向き=1のときに円柱を回す角度(度)。小さいほど動きが小さい。口の横ずれ ≒ 半幅 × sin(角度)

        [Header("動かす部品(メニュー Openeko > Add Head Turn で自動設定。数字は手で直してよい)")]
        public Part[] 部品;

        [NonSerialized] public float drive;                // カメラや録画した演技が足す向き(LDFaceDrive が毎コマ入れる。なめらかさは付いているので、そのまま足す)

        float cur, vel, keyTurn;
        bool cylReady; float cylCenter, cylRadius;

        void CacheCylinder()
        {
            cylReady = true;
            if (顔の土台 == null) return;
            var sr = 顔の土台.GetComponent<SpriteRenderer>();
            if (sr == null || sr.sprite == null) return;
            var b = sr.sprite.bounds;
            float sx = Mathf.Abs(顔の土台.localScale.x);
            cylCenter = 顔の土台.localPosition.x + b.center.x * sx;   // 動かす前の位置で一度だけ測る
            cylRadius = b.extents.x * sx * 顔の幅の割合;
        }

        void Update()
        {
            if (!テストキー) return;
            if (Input.GetKeyDown(KeyCode.Comma)) keyTurn = -キーでの向き;
            if (Input.GetKeyDown(KeyCode.Period)) keyTurn = キーでの向き;
            if (Input.GetKeyDown(KeyCode.Slash)) keyTurn = 0f;
        }

        void LateUpdate()
        {
            float goal = 向き + keyTurn;
            if (視線に連動 && gaze != null) goal += gaze.FaceGaze.x * 視線からの向き;
            goal = Mathf.Clamp(goal, -1f, 1f);
            cur = Mathf.SmoothDamp(cur, goal, ref vel, Mathf.Max(0.001f, なめらかさ));
            Apply(drive == 0f ? cur : Mathf.Clamp(cur + drive, -1f, 1f));
        }

        void OnDisable() { Apply(0f); }   // 外したら、元の位置・大きさに戻す

        void Apply(float t)
        {
            if (部品 == null) return;
            if (!cylReady && t != 0f) { }                       // 向きが0のうちに測りたいので、下で最初に測る
            if (!cylReady) CacheCylinder();
            foreach (var p in 部品)
            {
                if (p == null || p.part == null) continue;
                var want = new Vector3(t * p.横ずれ, 0f, 0f);
                float k = 1f - p.横の細り * Mathf.Abs(t);
                if (p.円柱 && 顔の土台 != null && cylRadius > 0.001f)
                {
                    // 顔の土台の親の座標で測った中心・半径を、この部品の親の座標へ直す(親が違っても合う)
                    var fbp = 顔の土台.parent; var pp = p.part.parent;
                    float xc = cylCenter, R = cylRadius;
                    if (fbp != pp)
                    {
                        Vector3 wc = (fbp != null) ? fbp.TransformPoint(new Vector3(cylCenter, 0f, 0f)) : new Vector3(cylCenter, 0f, 0f);
                        xc = (pp != null) ? pp.InverseTransformPoint(wc).x : wc.x;
                        float fs = (fbp != null) ? Mathf.Abs(fbp.lossyScale.x) : 1f;
                        float ps = (pp != null) ? Mathf.Max(0.0001f, Mathf.Abs(pp.lossyScale.x)) : 1f;
                        R = cylRadius * fs / ps;
                    }
                    float u = p.part.localPosition.x - p.applied.x - xc;   // 顔の中心からの横位置(自分の分を除く)
                    float sinPhi = Mathf.Clamp(u / R, -0.97f, 0.97f);
                    float phi = Mathf.Asin(sinPhi);
                    float th = t * 最大の角度 * Mathf.Deg2Rad;
                    want.x = R * (Mathf.Sin(phi + th) - sinPhi);
                    k = Mathf.Max(0.3f, Mathf.Cos(phi + th) / Mathf.Cos(phi));
                }
                p.part.localPosition += want - p.applied;      // 差分だけ動かす(うなずき・視線など、他の動きを邪魔しない)
                p.applied = want;
                var sc = p.part.localScale;
                sc.x *= k / p.scaleApplied;
                p.part.localScale = sc;
                p.scaleApplied = k;
            }
        }
    }
}
