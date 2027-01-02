// つまんで揺らすテスト: Play 中に、マウスの左ボタンで髪・スカート・ネクタイ・胸をつまんで、ドラッグして離すと揺れる。
// 揺れの強さや戻り方を、自分の手で確かめるための道具。
// 網目の布(LDMeshCloth)は、押したところのいちばん近い点をつまんで、ドラッグで持ち上げる・引っぱる(離すと戻る)。Avatar_LD に付ける(LD メニュー「9 つまんで揺らす」)。
using UnityEngine;

namespace Openeko
{
    public class LDPoke : MonoBehaviour
    {
        [LDLabel("つまむ(オン/オフ)")] public bool on = true;
        [LDLabel("髪の強さ")] public float hairGain = 120f;
        [LDLabel("揺れもの(スカート・ネクタイ)の強さ")] public float swayGain = 400f;
        [LDLabel("胸の強さ")] public float chestGain = 12f;
        [LDLabel("つまめる範囲の広さ(絵の単位。1=100px)。近いほど強く、遠いほど弱く揺れる")] public float reach = 0.5f;
        [LDLabel("網目の布(スカートなど)をつまんで持ち上げる")] public bool pinchCloth = true;
        [LDLabel("網目の布をつまめる距離(絵の単位。1=100px)")] public float pinchReach = 0.3f;
        [LDLabel("ポインターを出す")] public bool showPointer = true;
        [LDLabel("ポインターの色")] public Color pointerColor = new Color(1f, 0.35f, 0.3f, 0.9f);

        Camera cam; Vector3 last; bool dragging;
        OpenekoHair[] hairs;
        OpenekoCloth[] clothes;
        LDMeshCloth[] meshCloths; LDMeshCloth held; LDSkirt heldSkirt;
        LDSwayBend[] sways; OpenekoMotion motion; OpenekoSoftBody soft; LineRenderer ring;

        void Start()
        {
            cam = Camera.main;
            hairs = GetComponentsInChildren<OpenekoHair>(true);
            clothes = GetComponentsInChildren<OpenekoCloth>(true);
            meshCloths = GetComponentsInChildren<LDMeshCloth>(true);
            sways = GetComponentsInChildren<LDSwayBend>(true);
            motion = GetComponent<OpenekoMotion>();
            soft = GetComponentInChildren<OpenekoSoftBody>(true);
            var g = new GameObject("LDPoke_pointer"); g.transform.SetParent(transform, false);
            ring = g.AddComponent<LineRenderer>();
            ring.useWorldSpace = true; ring.loop = true; ring.positionCount = 24; ring.widthMultiplier = 0.02f;
            ring.material = new Material(Shader.Find("Sprites/Default")); ring.sortingOrder = 2000; ring.enabled = false;
        }

        Vector3 Mouse() { var p = cam.ScreenToWorldPoint(Input.mousePosition); p.z = transform.position.z; return p; }

        // 近さ(1 = 絵の上 / 0 = 範囲の外)。範囲の中は、なめらかに弱くなる
        static float Weight(Renderer r, Vector3 p, float reach)
        {
            var b = r.bounds; var q = b.ClosestPoint(new Vector3(p.x, p.y, b.center.z));
            float d = Vector2.Distance(new Vector2(p.x, p.y), new Vector2(q.x, q.y));
            float t = Mathf.Clamp01(1f - d / Mathf.Max(0.01f, reach)); return t * t * (3f - 2f * t);
        }
        static float Weight(Transform root, Vector3 p, float reach)
        {
            float w = 0f; foreach (var r in root.GetComponentsInChildren<Renderer>()) if (r.enabled) w = Mathf.Max(w, Weight(r, p, reach)); return w;
        }

        void Update()
        {
            if (cam == null) cam = Camera.main;
            if (!on || cam == null) { if (ring) ring.enabled = false; return; }
            var p = Mouse();
            if (Input.GetMouseButtonDown(0)) { dragging = true; last = p; held = pinchCloth ? GrabCloth(p) : null; heldSkirt = pinchCloth && !held ? GrabSkirt(p) : null; }
            if (Input.GetMouseButtonUp(0)) { dragging = false; if (held) held.Release(); held = null; if (heldSkirt) heldSkirt.Release(); heldSkirt = null; }
            if (held && dragging) held.MoveGrab(p);
            if (heldSkirt && dragging) heldSkirt.MoveGrab(p);
            if (ring)
            {
                ring.enabled = showPointer; ring.startColor = ring.endColor = dragging ? pointerColor : new Color(pointerColor.r, pointerColor.g, pointerColor.b, 0.35f);
                float r = reach * (dragging ? 1f : 0.8f);
                for (int i = 0; i < 24; i++) { float a = i / 24f * Mathf.PI * 2f; ring.SetPosition(i, p + new Vector3(Mathf.Cos(a) * r, Mathf.Sin(a) * r, 0f)); }
            }
            if (!dragging) return;
            Vector3 d = p - last; last = p;
            if (d.sqrMagnitude < 1e-8f) return;
            Drag(p, d, Mathf.Max(Time.deltaTime, .001f));
        }

        static Vector2 Impulse(Component part, Vector3 point, Vector3 delta, float reach, float gain, float length)
        {
            var sprite = part.GetComponent<SpriteRenderer>();
            if (!sprite || !sprite.enabled) return Vector2.zero;
            float weight = Weight(sprite, point, reach);
            // ドラッグ中は移動距離に比例した速度を加える。フレーム数で強さを変えない。
            return Vector2.ClampMagnitude((Vector2)delta * (weight * gain), length * 6f);
        }

        // いちばん近い網目の布をつまむ(近さが同じなら手前に描く方)
        LDMeshCloth GrabCloth(Vector3 p)
        {
            LDMeshCloth best = null; float bd = float.PositiveInfinity; int bo = int.MinValue;
            foreach (var c in meshCloths)
            {
                if (!c || !c.enabled || !c.IsRunning) continue;
                var r = c.GetComponent<SpriteRenderer>();
                if (!r || !r.enabled) continue;
                float d = c.DistanceTo(p);
                if (d > pinchReach) continue;
                int order = r.sortingOrder;
                if (d < bd - 1e-4f || (Mathf.Abs(d - bd) <= 1e-4f && order > bo)) { best = c; bd = d; bo = order; }
            }
            if (best && best.Grab(p, pinchReach)) return best;
            return null;
        }

        // 立体のスカート(LDSkirt。再生が始まってから付くので、つまむ時に探す)
        LDSkirt GrabSkirt(Vector3 p)
        {
            LDSkirt best = null; float bd = pinchReach; foreach (var s in GetComponentsInChildren<LDSkirt>()) { float d = s.DistanceTo(p); if (d <= bd) { best = s; bd = d; } }
            return best && best.Grab(p, pinchReach) ? best : null;
        }

        void Drag(Vector3 p, Vector3 d, float dt)
        {
            if (held || heldSkirt) return;    // 布をつまんでいる間は、ほかの揺れものを揺らさない
            foreach (var hair in hairs)
                if (hair && hair.IsRunning)
                    hair.Poke(Impulse(hair, p, d, reach, hairGain / 12f, hair.LengthWorld));
            foreach (var cloth in clothes)
                if (cloth && cloth.IsRunning)
                    cloth.Poke(Impulse(cloth, p, d, reach, swayGain / 40f, cloth.LengthWorld));

            // 揺れもの(スカート・ネクタイ)
            foreach (var s in sways)
            {
                if (s == null) continue;
                float w = Weight(s.transform, p, reach); if (w > 0.01f) s.Poke(-d.x / dt * swayGain * 0.01f * w);
            }
            // 髪
            if (motion != null && motion.hair != null)
                foreach (var h in motion.hair)
                {
                    if (h == null || h.pivot == null) continue;
                    float w = Weight(h.pivot, p, reach); if (w > 0.01f) h.angle = Mathf.Clamp(h.angle - d.x * hairGain * 0.1f * w, -25f, 25f);
                }
            // 胸(上下に動かすと、はずむ)
            if (soft != null && soft.chestL != null && soft.chestR != null)
            {
                float dc = Mathf.Min(Vector2.Distance(p, soft.chestL.position), Vector2.Distance(p, soft.chestR.position));
                float t = Mathf.Clamp01(1f - dc / (soft.radius + reach)); t = t * t * (3f - 2f * t);
                if (t > 0.01f) soft.Bounce(Mathf.Clamp(Mathf.Abs(d.y) / dt * chestGain * 0.01f * t, 0f, 3f));
            }
        }
    }
}
