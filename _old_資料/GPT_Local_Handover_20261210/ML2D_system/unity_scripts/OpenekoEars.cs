// 耳の動き: ときどきぴくぴく / ふにゅんと倒れる / 頭の動きに遅れてついてくる。
// 「重み」つき: 耳の絵を細かい網(メッシュ)にして、根本はほとんど動かず、先端ほど大きく曲がる。
//   重みは画像で塗る: Assets/Openeko/Weights/ear_L_weight.png (黒=動かない=Blenderの青 / 白=よく動く=赤)。
//   塗ったら、メニュー「Openeko > Bake Ear Weights」で反映(プレビュー画像 *_preview.png も更新される)。
// セットアップ: メニュー「Openeko > Add Ears」。
// テスト: Eキー=ぴくぴく / Rキー=ふにゅん / Yキー=ぴんと立つ。
// 気持ち悪い動きになったら、このコンポーネントのチェックを外すだけで元に戻る(耳の絵も元に戻る)。
using System;
using UnityEngine;

namespace Openeko
{
    [DisallowMultipleComponent]
    public class OpenekoEars : MonoBehaviour
    {
        [Serializable]
        public class EarItem
        {
            public Transform pivot;                  // 耳の付け根(根本の位置。ここを中心に曲がる。Sceneで動かして合わせる)
            public SpriteRenderer sprite;            // 耳の絵
            public float outwardSign = 1f;           // 外側へ倒れる回転の向き(+1 / -1)。逆に動いたら符号を変える
            public float phase = 0f;                 // ゆれのタイミングをずらす
            public int weightGrid = 0;               // 重みの細かさ(自動)
            public float[] weights;                  // 頂点ごとの重み 0〜1(自動。メニュー Bake Ear Weights で更新)

            [NonSerialized] public float twitchStart = -100f, twitchAmp, twitchPulse;
            [NonSerialized] public int twitchCount;
            [NonSerialized] public float nextTwitchAt;
            [NonSerialized] public float angle, vel, droop, droopVel, perk, perkVel;
            [NonSerialized] public Vector3 baseScale;
            [NonSerialized] public Quaternion baseRot;
            [NonSerialized] public Mesh mesh;
            [NonSerialized] public GameObject meshObj;
            [NonSerialized] public Vector3[] baseVerts, verts;
            [NonSerialized] public Vector2 root;
        }

        [Header("耳(左右)")]
        public EarItem[] ears;
        public Transform headPivot;                  // 頭の動きに遅れてついてくるために使う(空でもよい)

        [Header("全体")]
        [Range(0f, 3f)] public float intensity = 1f;       // 耳の動き全体の大きさ(0で止まる / 1がふつう / 2で2倍)

        [Header("重み")]
        [Range(0.3f, 3f)] public float weightPower = 1f;   // 大きいほど、先端だけが動く(根本はもっと動かない)

        [Header("何もしないときのゆらぎ")]
        public float ambientDeg = 1.5f;

        [Header("ぴくぴく")]
        public bool randomTwitch = true;
        public Vector2 twitchInterval = new Vector2(3f, 9f);   // 次のぴくぴくまでの秒数(耳ごとにバラバラ)
        public float twitchDeg = 10f;                // ぴくっと動く角度(先端での角度)
        public Vector2Int twitchCountRange = new Vector2Int(1, 3);
        public float twitchPulseSeconds = 0.09f;     // 1回のぴくっの速さ
        [Range(0f, 1f)] public float bothEarsChance = 0.25f;   // 両耳が一緒に動く確率

        [Header("ふにゅん(倒れる)")]
        public bool randomDroop = false;             // ときどき自動でふにゅんとする
        public Vector2 droopInterval = new Vector2(12f, 25f);
        public float droopHold = 1.2f;
        public float droopDeg = 28f;                 // 倒れる角度(先端での角度。外側へ)
        public float droopSquash = 0.10f;            // 倒れるとき、先端ほど根本へ縮む割合(0で無効)
        public float droopSmooth = 0.22f;            // 倒れる/戻る速さ(大きいほどゆっくり)

        [Header("ぴんと立つ")]
        public float perkDeg = -8f;                  // ぴんと立つ角度(マイナス=内側へ寄せて立てる)
        public float perkSmooth = 0.08f;

        [Header("頭への追従")]
        public float inertiaGain = 0.05f;            // 頭が動いたとき、耳が遅れて振れる強さ
        public float smoothTime = 0.035f;
        public bool testKeys = true;

        float postureDroop, posturePerk;     // 感情などで「ずっと保つ」倒れ・立ち(0〜1)
        float droopTarget, droopReleaseAt, nextDroopAt;
        float perkTarget, perkReleaseAt;
        float prevHeadZ;
        bool ready;

        void OnEnable()
        {
            if (ears != null)
                foreach (var e in ears)
                {
                    if (e == null || e.pivot == null) continue;
                    e.baseScale = e.pivot.localScale; e.baseRot = e.pivot.localRotation;
                    e.nextTwitchAt = Time.time + UnityEngine.Random.Range(twitchInterval.x, twitchInterval.y);
                    e.angle = 0f; e.vel = 0f; e.droop = 0f; e.droopVel = 0f; e.perk = 0f; e.perkVel = 0f;
                    BuildMesh(e);
                }
            nextDroopAt = Time.time + UnityEngine.Random.Range(droopInterval.x, droopInterval.y);
            if (headPivot != null) prevHeadZ = headPivot.localEulerAngles.z;
            ready = true;
        }

        void OnDisable()
        {
            ready = false;
            if (ears == null) return;
            foreach (var e in ears)
            {
                if (e == null) continue;
                if (e.meshObj != null) Destroy(e.meshObj);
                e.meshObj = null; e.mesh = null;
                if (e.sprite != null) e.sprite.enabled = true;
                if (e.pivot != null) { e.pivot.localRotation = e.baseRot; e.pivot.localScale = e.baseScale; }
            }
        }

        void BuildMesh(EarItem e)
        {
            e.mesh = null;
            if (e.sprite == null || e.sprite.sprite == null || e.weights == null || e.weightGrid < 2) return;
            int grid = e.weightGrid, n = grid + 1;
            if (e.weights.Length != n * n) { Debug.LogWarning("Openeko: 耳の重みの数が合いません。Openeko > Bake Ear Weights を押してください。"); return; }

            var sp = e.sprite.sprite; var tex = sp.texture; var rect = sp.textureRect; float ppu = sp.pixelsPerUnit; var pv = sp.pivot;
            e.baseVerts = new Vector3[n * n]; e.verts = new Vector3[n * n];
            var uvs = new Vector2[n * n];
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                {
                    float u = x / (float)grid, v = y / (float)grid;
                    e.baseVerts[y * n + x] = new Vector3((u * rect.width - pv.x) / ppu, (v * rect.height - pv.y) / ppu, 0f);
                    uvs[y * n + x] = new Vector2((rect.x + u * rect.width) / tex.width, (rect.y + v * rect.height) / tex.height);
                }
            var tris = new int[grid * grid * 6]; int t = 0;
            for (int y = 0; y < grid; y++)
                for (int x = 0; x < grid; x++)
                {
                    int i = y * n + x;
                    tris[t++] = i; tris[t++] = i + n; tris[t++] = i + 1;
                    tris[t++] = i + 1; tris[t++] = i + n; tris[t++] = i + n + 1;
                }
            e.mesh = new Mesh { name = e.sprite.name + "_soft" };
            e.mesh.MarkDynamic();
            e.mesh.vertices = e.baseVerts; e.mesh.uv = uvs; e.mesh.triangles = tris;
            e.mesh.RecalculateBounds();

            var g = new GameObject(e.sprite.name + "_soft");
            g.transform.SetParent(e.sprite.transform, false);
            g.AddComponent<MeshFilter>().sharedMesh = e.mesh;
            var mr = g.AddComponent<MeshRenderer>();
            mr.sharedMaterial = new Material(Shader.Find("Sprites/Default")) { mainTexture = tex };
            mr.sortingLayerID = e.sprite.sortingLayerID;
            mr.sortingOrder = e.sprite.sortingOrder;
            e.meshObj = g;
            e.sprite.enabled = false;

            // 根本の位置(耳の絵の中での座標)
            var rp = e.sprite.transform.InverseTransformPoint(e.pivot.position);
            e.root = new Vector2(rp.x, rp.y);
        }

        // ---- 外から呼べる ----
        // 耳の姿勢をずっと保つ(感情用)。 droop=倒れ具合 0〜1 / perk=立ち具合 0〜1。 (0,0) でふつうに戻る
        public void SetPosture(float droop, float perk)
        {
            postureDroop = Mathf.Clamp01(droop); posturePerk = Mathf.Clamp01(perk);
        }
        public void Twitch(int earIndex = -1)
        {
            if (ears == null) return;
            for (int i = 0; i < ears.Length; i++)
                if (earIndex < 0 || earIndex == i) StartTwitch(ears[i]);
        }
        public void Droop(float holdSeconds = -1f)
        {
            droopTarget = 1f; droopReleaseAt = Time.time + (holdSeconds >= 0f ? holdSeconds : droopHold);
        }
        public void Perk(float holdSeconds = 1.0f)
        {
            perkTarget = 1f; perkReleaseAt = Time.time + holdSeconds;
        }

        void StartTwitch(EarItem e)
        {
            if (e == null || e.pivot == null) return;
            e.twitchStart = Time.time;
            e.twitchCount = UnityEngine.Random.Range(twitchCountRange.x, twitchCountRange.y + 1);
            e.twitchAmp = twitchDeg * UnityEngine.Random.Range(0.7f, 1.2f);
            e.twitchPulse = twitchPulseSeconds * UnityEngine.Random.Range(0.85f, 1.2f);
        }

        void LateUpdate()
        {
            if (!ready || ears == null) return;
            float dt = Mathf.Max(Time.deltaTime, 0.0001f);
            float t = Time.time;

            if (testKeys)
            {
                if (Input.GetKeyDown(KeyCode.E)) Twitch();
                if (Input.GetKeyDown(KeyCode.R)) Droop(1.5f);
                if (Input.GetKeyDown(KeyCode.Y)) Perk(1.2f);
            }

            // 頭の傾きの速さ
            float headAngVel = 0f;
            if (headPivot != null)
            {
                float hz = headPivot.localEulerAngles.z;
                headAngVel = Mathf.DeltaAngle(prevHeadZ, hz) / dt;
                prevHeadZ = hz;
            }

            // 自動のふにゅん
            if (randomDroop && t >= nextDroopAt)
            {
                Droop();
                nextDroopAt = t + droopHold + UnityEngine.Random.Range(droopInterval.x, droopInterval.y);
            }
            if (droopTarget > 0f && t >= droopReleaseAt) droopTarget = 0f;
            if (perkTarget > 0f && t >= perkReleaseAt) perkTarget = 0f;

            // 自動のぴくぴく
            if (randomTwitch)
            {
                bool both = UnityEngine.Random.value < bothEarsChance;
                for (int i = 0; i < ears.Length; i++)
                {
                    var e = ears[i];
                    if (e == null || e.pivot == null || t < e.nextTwitchAt) continue;
                    StartTwitch(e);
                    e.nextTwitchAt = t + UnityEngine.Random.Range(twitchInterval.x, twitchInterval.y);
                    if (both)
                        for (int j = 0; j < ears.Length; j++)
                            if (j != i && ears[j] != null && ears[j].pivot != null)
                            {
                                StartTwitch(ears[j]);
                                ears[j].nextTwitchAt = t + UnityEngine.Random.Range(twitchInterval.x, twitchInterval.y);
                            }
                }
            }

            for (int i = 0; i < ears.Length; i++)
            {
                var e = ears[i];
                if (e == null || e.pivot == null) continue;

                float ambient = Mathf.Sin(t * 1.3f + e.phase) * ambientDeg
                              + Mathf.Sin(t * 0.7f + e.phase * 1.9f) * ambientDeg * 0.5f;

                // ぴくっ: 外側へ素早く動いて戻る(回数ぶん繰り返し)
                float twitch = 0f;
                if (e.twitchCount > 0)
                {
                    float x = (t - e.twitchStart) / Mathf.Max(0.02f, e.twitchPulse);
                    if (x >= 0f && x < e.twitchCount)
                    {
                        int k = Mathf.FloorToInt(x);
                        float f = x - k;
                        twitch = Mathf.Sin(f * Mathf.PI) * e.twitchAmp * (1f - 0.2f * k);
                    }
                }

                e.droop = Mathf.SmoothDamp(e.droop, Mathf.Max(droopTarget, postureDroop), ref e.droopVel, Mathf.Max(0.02f, droopSmooth));
                e.perk = Mathf.SmoothDamp(e.perk, Mathf.Max(perkTarget, posturePerk), ref e.perkVel, Mathf.Max(0.02f, perkSmooth));

                float target = (twitch + ambient + e.droop * droopDeg + e.perk * perkDeg) * e.outwardSign * intensity
                             - headAngVel * inertiaGain * intensity;
                e.angle = Mathf.SmoothDamp(e.angle, target, ref e.vel, Mathf.Max(0.01f, smoothTime));

                if (e.mesh != null)
                {
                    // 重みつきの曲げ: 根本(重み0)は動かず、先端(重み1)ほど大きく回る
                    float shrink = e.droop * droopSquash;
                    for (int v = 0; v < e.baseVerts.Length; v++)
                    {
                        float w = Mathf.Pow(Mathf.Clamp01(e.weights[v]), weightPower);
                        var b = e.baseVerts[v];
                        float rx = b.x - e.root.x, ry = b.y - e.root.y;
                        float a = e.angle * w * Mathf.Deg2Rad;
                        float c = Mathf.Cos(a), s = Mathf.Sin(a);
                        float k = 1f - shrink * w;
                        e.verts[v] = new Vector3(e.root.x + (rx * c - ry * s) * k, e.root.y + (rx * s + ry * c) * k, 0f);
                    }
                    e.mesh.vertices = e.verts;
                    e.mesh.RecalculateBounds();
                }
                else
                {
                    // 重みがないときは、耳ぜんたいを根本を軸に回す(予備)
                    e.pivot.localRotation = e.baseRot * Quaternion.Euler(0f, 0f, e.angle);
                    float sq = e.droop * droopSquash;
                    e.pivot.localScale = new Vector3(e.baseScale.x * (1f + sq * 0.5f), e.baseScale.y * (1f - sq), e.baseScale.z);
                }
            }
        }
    }
}
