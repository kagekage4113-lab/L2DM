using UnityEngine;

namespace Openeko
{
    // 別の位置・サイズで切り抜かれた影やスカートの裏にも、本体と同じ変位を適用する。
    // 本体の候補: つまめる網目の布(LDMeshCloth) > 布(OpenekoCloth) > 髪(OpenekoHair)。動いているものを毎フレーム選ぶ。
    // 自分の網の点を、毎フレーム「元の位置 + 本体のその場所の動き」にする(前のフレームに足していかない)。
    // つまめる布のときは、裾より下の点は真上の裾の動きについて行く(LDMeshCloth.DisplacementAt)。
    [DefaultExecutionOrder(10100)]   // LDMeshCloth(10000)が動いたあと
    [DisallowMultipleComponent, RequireComponent(typeof(SpriteRenderer))]
    public sealed class LDSwayFollow : MonoBehaviour
    {
        [LDLabel("まねする本体(スカートなど)")] public SpriteRenderer source;
        [LDLabel("つまめる布について行く時の網の細かさ(画素。小さいほど裾の折れ目に正確)", 2f, 64f)] public float meshClothCellPx = 7f;

        SpriteRenderer target;
        SpriteRenderer resolvedFrom;
        OpenekoHair hair;
        OpenekoCloth cloth;
        LDMeshCloth meshCloth;
        SwaySpriteMesh mesh;
        bool meshForCloth;   // 今の網が、つまめる布用の細かさで作られたか

        void OnEnable()
        {
            target = GetComponent<SpriteRenderer>();
            Resolve();
        }

        void OnDisable() => Release();

        void Resolve()
        {
            resolvedFrom = source;
            hair = source ? source.GetComponent<OpenekoHair>() : null;
            cloth = source ? source.GetComponent<OpenekoCloth>() : null;
            meshCloth = source ? source.GetComponent<LDMeshCloth>() : null;
        }

        void Release()
        {
            mesh?.DestroyRenderer();
            mesh = null;
        }

        void LateUpdate()
        {
            if (target == null) target = GetComponent<SpriteRenderer>();
            // 本体が差し替わった、または本体に揺れの部品が後から付いたとき
            if (source != resolvedFrom || (source && !hair && !cloth && !meshCloth)) Resolve();

            bool useMesh = meshCloth && meshCloth.enabled && meshCloth.IsRunning;
            SwaySpriteMesh driver = null;
            if (useMesh) driver = meshCloth.MeshInfo;
            else
            {
                if (hair && hair.IsRunning) driver = hair.MeshInfo;
                if (cloth && cloth.enabled && cloth.IsRunning) driver = cloth.MeshInfo;
            }
            if (!source || driver == null || !target.sprite)
            {
                Release();
                return;
            }

            int cols = driver.cols, rows = driver.rows;
            if (useMesh)
            {
                // つまめる布の裾は網より細かく折れるので、自分の網は画素の大きさで決める(本体の網より粗くはしない)
                Rect r = target.sprite.rect;
                float cell = Mathf.Max(2f, meshClothCellPx);
                cols = Mathf.Clamp(Mathf.CeilToInt(r.width / cell), driver.cols, 64);
                rows = Mathf.Clamp(Mathf.CeilToInt(r.height / cell), driver.rows, 64);
            }
            if (mesh == null || mesh.BuiltSprite != target.sprite || meshForCloth != useMesh ||
                mesh.rows != rows || mesh.cols != cols)
            {
                mesh?.DestroyRenderer();
                mesh = new SwaySpriteMesh();
                mesh.Analyze(target.sprite, target.flipX, target.flipY, cols, rows,
                             SwayRootSide.Top, false, .1f);
                mesh.CreateRenderer(target);
                meshForCloth = useMesh;
            }
            mesh.SyncRenderer();
            Matrix4x4 toSource = source.transform.worldToLocalMatrix * transform.localToWorldMatrix;
            Matrix4x4 toTarget = toSource.inverse;
            for (int i = 0; i < mesh.rest.Length; i++)
            {
                Vector3 p = toSource.MultiplyPoint3x4(mesh.rest[i]);
                Vector3 d = useMesh ? meshCloth.DisplacementAt(p) : driver.DisplacementAt(p);
                mesh.deformed[i] = mesh.rest[i] + toTarget.MultiplyVector(d);
            }
            mesh.ApplyDeformed();
        }
    }
}
