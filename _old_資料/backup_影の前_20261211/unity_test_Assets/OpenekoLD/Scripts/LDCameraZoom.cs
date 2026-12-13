// カメラのズーム: Play 中に、顔や上半身を大きく見る。絵を拡大するのではなく、カメラを寄せる。
//  ホイール = ズーム(マウスのある所へ寄る) / 右ドラッグ = 動かす / F7 = 全身 / F8 = 上半身 / F9 = 顔
using UnityEngine;

namespace Openeko
{
    [RequireComponent(typeof(Camera))]
    public class LDCameraZoom : MonoBehaviour
    {
        [LDLabel("アバター(Avatar_LD)")] public Transform avatar;
        [LDLabel("ホイールの効き", 0.02f, 0.5f)] public float wheelStep = 0.12f;
        [LDLabel("動きのなめらかさ(秒)", 0f, 1f)] public float smooth = 0.15f;
        [LDLabel("顔アップの余白(1=顔ぴったり)", 1f, 4f)] public float faceMargin = 1.8f;
        [LDLabel("キーで切り替える(F7 全身 / F8 上半身 / F9 顔)")] public bool keys = true;

        Camera cam; float targetSize, vSize; Vector3 targetPos, vPos; Vector3 dragFrom; bool drag;

        void Start()
        {
            cam = GetComponent<Camera>(); cam.orthographic = true;
            targetSize = cam.orthographicSize; targetPos = transform.position;
            if (avatar != null) Preset(1);
        }

        Bounds AllBounds()
        {
            var rs = avatar.GetComponentsInChildren<Renderer>(); var b = new Bounds(avatar.position, Vector3.zero); bool first = true;
            foreach (var r in rs) { if (!r.enabled || r.gameObject.name.StartsWith("参照_") || r is LineRenderer) continue; if (first) { b = r.bounds; first = false; } else b.Encapsulate(r.bounds); }
            return b;
        }
        Transform Find(string n) { foreach (var t in avatar.GetComponentsInChildren<Transform>(true)) if (t.name == n) return t; return null; }

        public void Preset(int k)
        {
            if (avatar == null) return;
            var all = AllBounds(); float aspect = Mathf.Max(0.1f, cam.aspect);
            var face = Find("face_base"); var fr = face != null ? face.GetComponentInChildren<Renderer>() : null;
            if (k == 3 && fr != null)
            {
                var fb = fr.bounds; targetPos = new Vector3(fb.center.x, fb.center.y, transform.position.z);
                targetSize = Mathf.Max(fb.extents.y, fb.extents.x / aspect) * faceMargin;
            }
            else if (k == 2)
            {
                float top = all.max.y, h = all.size.y * 0.5f;
                targetPos = new Vector3(all.center.x, top - h / 2f, transform.position.z); targetSize = h / 2f * 1.1f;
            }
            else { targetPos = new Vector3(all.center.x, all.center.y, transform.position.z); targetSize = Mathf.Max(all.extents.y, all.extents.x / aspect) * 1.08f; }
        }

        void Update()
        {
            if (cam == null) return;
            if (keys)
            {
                if (Input.GetKeyDown(KeyCode.F7)) Preset(1);
                if (Input.GetKeyDown(KeyCode.F8)) Preset(2);
                if (Input.GetKeyDown(KeyCode.F9)) Preset(3);
            }
            float w = Input.mouseScrollDelta.y;
            if (Mathf.Abs(w) > 0.01f)
            {
                var m = cam.ScreenToWorldPoint(Input.mousePosition);
                float ns = Mathf.Clamp(targetSize * (1f - w * wheelStep), 0.2f, 50f);
                float f = 1f - ns / targetSize;                       // マウスのある所へ寄る
                targetPos += new Vector3((m.x - targetPos.x) * f, (m.y - targetPos.y) * f, 0f); targetSize = ns;
            }
            if (Input.GetMouseButtonDown(1)) { drag = true; dragFrom = cam.ScreenToWorldPoint(Input.mousePosition); }
            if (Input.GetMouseButtonUp(1)) drag = false;
            if (drag) { var now = cam.ScreenToWorldPoint(Input.mousePosition); var d = dragFrom - now; targetPos += new Vector3(d.x, d.y, 0f); }
            cam.orthographicSize = Mathf.SmoothDamp(cam.orthographicSize, targetSize, ref vSize, smooth);
            transform.position = Vector3.SmoothDamp(transform.position, targetPos, ref vPos, smooth);
            if (drag) dragFrom = cam.ScreenToWorldPoint(Input.mousePosition);
        }
    }
}
